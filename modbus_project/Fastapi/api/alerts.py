"""告警中心 API"""

import json
import logging
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, List, Optional

try:
    import taos
except ImportError:
    taos = None

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse

from api import alert_router
from models.alert import AlertCreate, AlertQuery, AlertReadBatch
from services.config import load_config
from services.database import get_tdengine_connection

logger = logging.getLogger(__name__)

ALERTS_TABLE = 'alerts'
ALERT_READ_ARCHIVE_TABLE = 'alert_read_archive'


def _sanitize_sql_str(value: str) -> str:
    """对字符串值进行转义，防止 SQL 注入"""
    if value is None:
        return ''
    return str(value).replace("'", "\\'")


def _read_archive_create_sql() -> str:
    return f"""
    CREATE TABLE IF NOT EXISTS {ALERT_READ_ARCHIVE_TABLE} (
        ts TIMESTAMP,
        alert_id NCHAR(64),
        read_at NCHAR(30)
    )
    """


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute(f"SHOW TABLES LIKE '{table_name}'")
    tables = cursor.fetchall()
    return bool(tables and any(table_name in str(table) for table in tables))


def _ensure_alert_tables(cursor) -> bool:
    """Ensure archive table exists and report whether the base alerts table is available."""
    cursor.execute(_read_archive_create_sql())
    return _table_exists(cursor, ALERTS_TABLE)


def _to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == 'true'


def _build_base_where_clause(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    production_line: Optional[str] = None,
    alert_type: Optional[str] = None,
) -> str:
    where_clauses = []

    if start_date:
        where_clauses.append(f"ts >= '{_sanitize_sql_str(start_date)} 00:00:00'")
    if end_date:
        where_clauses.append(f"ts <= '{_sanitize_sql_str(end_date)} 23:59:59'")
    if production_line:
        where_clauses.append(
            f"production_line = '{_sanitize_sql_str(production_line)}'",
        )
    if alert_type:
        where_clauses.append(f"alert_type = '{_sanitize_sql_str(alert_type)}'")

    return ' AND '.join(where_clauses) if where_clauses else '1=1'


def _fetch_read_alert_ids(cursor, alert_ids: List[str]) -> set[str]:
    if not alert_ids:
        return set()

    read_ids: set[str] = set()
    unique_ids = list(dict.fromkeys(alert_ids))

    for chunk_start in range(0, len(unique_ids), 200):
        chunk = unique_ids[chunk_start : chunk_start + 200]
        in_clause = ', '.join(f"'{_sanitize_sql_str(alert_id)}'" for alert_id in chunk)
        query_sql = (
            f"SELECT alert_id FROM {ALERT_READ_ARCHIVE_TABLE} "
            f"WHERE alert_id IN ({in_clause})"
        )
        cursor.execute(query_sql)
        read_ids.update(str(row[0]) for row in cursor.fetchall())

    return read_ids


def _serialize_alert_rows(rows, read_ids: set[str]) -> list[dict]:
    alerts = []

    for row in rows:
        try:
            threshold_config = json.loads(row[8]) if row[8] else None
        except Exception:
            threshold_config = None

        is_read = _to_bool(row[9]) or row[1] in read_ids

        alerts.append(
            {
                'timestamp': str(row[0]),
                'id': row[1],
                'productionLine': row[2],
                'type': row[3],
                'title': row[4],
                'message': row[5],
                'fieldName': row[6],
                'fieldValue': row[7],
                'thresholdConfig': threshold_config,
                'isRead': is_read,
                'date': row[10],
            },
        )

    return alerts


def _query_alerts_with_read_archive(
    cursor,
    *,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    production_line: Optional[str] = None,
    alert_type: Optional[str] = None,
    is_read: Optional[bool] = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[dict]]:
    where_clause = _build_base_where_clause(
        start_date=start_date,
        end_date=end_date,
        production_line=production_line,
        alert_type=alert_type,
    )

    query_sql = f"""
    SELECT
        ts, alert_id, production_line, alert_type, title, message,
        field_name, field_value, threshold_config, is_read, created_at
    FROM {ALERTS_TABLE}
    WHERE {where_clause}
    ORDER BY ts DESC
    """
    cursor.execute(query_sql)
    rows = cursor.fetchall()

    read_ids = _fetch_read_alert_ids(cursor, [str(row[1]) for row in rows])
    alerts = _serialize_alert_rows(rows, read_ids)

    if is_read is not None:
        alerts = [alert for alert in alerts if alert['isRead'] is is_read]

    total = len(alerts)
    page_data = alerts[offset : offset + limit]
    return total, page_data


def _insert_read_archive_records(cursor, alert_ids: List[str]) -> int:
    unique_ids = [alert_id for alert_id in dict.fromkeys(alert_ids) if alert_id]
    if not unique_ids:
        return 0

    existing_ids = _fetch_read_alert_ids(cursor, unique_ids)
    pending_ids = [alert_id for alert_id in unique_ids if alert_id not in existing_ids]

    for alert_id in pending_ids:
        now = datetime.now()
        ts = now.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        read_at = now.isoformat()
        insert_sql = f"""
        INSERT INTO {ALERT_READ_ARCHIVE_TABLE} VALUES (
            '{ts}',
            '{_sanitize_sql_str(alert_id)}',
            '{read_at}'
        )
        """
        cursor.execute(insert_sql)

    return len(pending_ids)


def _extract_alert_ids(payload: Any) -> list[str]:
    if payload is None:
        return []

    if isinstance(payload, dict):
        payload = payload.get('alert_ids')

    if isinstance(payload, Sequence) and not isinstance(payload, (str, bytes, bytearray)):
        return [str(alert_id) for alert_id in payload if alert_id not in (None, '')]

    return []


def _delete_rows_by_alert_ids(cursor, table_name: str, alert_ids: List[str]) -> int:
    unique_ids = [alert_id for alert_id in dict.fromkeys(alert_ids) if alert_id]
    if not unique_ids:
        return 0

    if not _table_exists(cursor, table_name):
        return 0

    deleted_rows = 0

    for alert_id in unique_ids:
        safe_id = _sanitize_sql_str(alert_id)
        cursor.execute(
            f"SELECT ts, alert_id FROM {table_name} WHERE alert_id = '{safe_id}' ORDER BY ts DESC",
        )

        for row in cursor.fetchall() or []:
            if len(row) < 2:
                continue

            ts_value = str(row[0])
            cursor.execute(
                f"DELETE FROM {table_name} "
                f"WHERE ts >= '{ts_value}' AND ts <= '{ts_value}'",
            )
            deleted_rows += 1

    return deleted_rows


def is_browser_request(request: Request) -> bool:
    """检查请求是否来自浏览器"""
    accept = request.headers.get("accept", "")
    user_agent = request.headers.get("user-agent", "").lower()
    return "text/html" in accept or "mozilla" in user_agent or "chrome" in user_agent or "safari" in user_agent


def generate_alerts_html(data: dict, title: str) -> str:
    """生成告警列表的 HTML 页面"""
    alerts = data.get("data", [])
    total = data.get("total", 0)
    page = data.get("page", 1)
    page_size = data.get("pageSize", 100)
    
    rows = ""
    for alert in alerts:
        alert_type = alert.get("type", "")
        type_class = "type-critical" if alert_type == "critical" else "type-warning"
        is_read = alert.get("isRead", False)
        read_class = "read" if is_read else "unread"
        
        rows += f'''
        <tr class="{read_class}">
            <td><span class="badge {type_class}">{alert_type}</span></td>
            <td>{alert.get("productionLine", "")}</td>
            <td>{alert.get("title", "")}</td>
            <td>{alert.get("message", "")}</td>
            <td>{alert.get("fieldName", "")}: {alert.get("fieldValue", "")}</td>
            <td>{alert.get("timestamp", "")}</td>
            <td>{"已读" if is_read else "未读"}</td>
        </tr>'''
    
    if not rows:
        rows = '<tr><td colspan="7" class="empty-msg">暂无告警记录</td></tr>'
    
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .header h1 {{
            font-size: 1.8em;
            color: #333;
            margin-bottom: 10px;
        }}
        .header .meta {{
            color: #888;
            font-size: 0.9em;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .table-container {{
            overflow-x: auto;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9em;
        }}
        th, td {{
            padding: 12px 15px;
            text-align: left;
            border-bottom: 1px solid #eee;
        }}
        th {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            font-weight: 600;
            position: sticky;
            top: 0;
        }}
        tr:hover {{ background: #f8f9fa; }}
        tr.unread {{ background: #fff8e1; }}
        tr.unread:hover {{ background: #ffecb3; }}
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 0.85em;
            font-weight: 500;
        }}
        .type-critical {{ background: #ffebee; color: #c62828; }}
        .type-warning {{ background: #fff8e1; color: #f57c00; }}
        .empty-msg {{
            text-align: center;
            padding: 40px;
            color: #888;
        }}
        .back-link {{
            display: inline-block;
            margin-top: 20px;
            color: #667eea;
            text-decoration: none;
        }}
        .back-link:hover {{ text-decoration: underline; }}
        .json-link {{
            float: right;
            padding: 8px 16px;
            background: #f0f0f0;
            border-radius: 20px;
            color: #666;
            text-decoration: none;
            font-size: 0.85em;
        }}
        .json-link:hover {{ background: #e0e0e0; }}
        @media (max-width: 768px) {{
            body {{ padding: 10px; }}
            .header, .card {{ padding: 20px; }}
            th, td {{ padding: 8px 10px; font-size: 0.85em; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🚨 {title}</h1>
            <div class="meta">共 {total} 条记录 | 第 {page} 页 | 每页 {page_size} 条</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="card">
            <div class="table-container">
                <table>
                    <thead>
                        <tr>
                            <th>类型</th>
                            <th>产线</th>
                            <th>标题</th>
                            <th>消息</th>
                            <th>字段</th>
                            <th>时间</th>
                            <th>状态</th>
                        </tr>
                    </thead>
                    <tbody>{rows}</tbody>
                </table>
            </div>
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


@alert_router.post("")
async def create_alert(alert: AlertCreate):
    """创建新告警"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")
    
    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        
        # 生成告警ID
        alert_id = str(uuid.uuid4())
        now = datetime.now()
        ts = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        created_at = now.isoformat()
        
        # 转换 threshold_config 为字符串
        threshold_str = json.dumps(alert.threshold_config) if alert.threshold_config else "{}"
        
        # 插入数据（对用户输入进行转义防止SQL注入）
        insert_sql = f"""
        INSERT INTO alerts VALUES (
            '{ts}',
            '{alert_id}',
            '{_sanitize_sql_str(alert.production_line)}',
            '{_sanitize_sql_str(alert.alert_type)}',
            '{_sanitize_sql_str(alert.title)}',
            '{_sanitize_sql_str(alert.message)}',
            '{_sanitize_sql_str(alert.field_name)}',
            '{_sanitize_sql_str(str(alert.field_value))}',
            '{_sanitize_sql_str(threshold_str)}',
            false,
            '{created_at}'
        )
        """
        cursor.execute(insert_sql)
        
        cursor.close()
        conn.close()
        conn = None
        
        logger.info(f"Created alert {alert_id} for {alert.production_line}")
        return {
            "success": True,
            "alert_id": alert_id,
            "message": "Alert created successfully"
        }
    except Exception as e:
        logger.error(f"Error creating alert: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to create alert: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.post("/query")
async def query_alerts(query: AlertQuery):
    """查询告警列表（支持分页和过滤）"""
    if not taos:
        # 如果TDengine不可用，返回空结果而不是错误
        logger.warning("TDengine not available, returning empty alerts")
        return {
            "success": True,
            "total": 0,
            "data": [],
            "page": 1,
            "pageSize": query.limit
        }

    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()

        try:
            if not _ensure_alert_tables(cursor):
                logger.warning("alerts table does not exist, returning empty result")
                cursor.close()
                conn.close()
                conn = None
                return {
                    "success": True,
                    "total": 0,
                    "data": [],
                    "page": 1,
                    "pageSize": query.limit
                }
        except Exception as table_check_error:
            logger.error(f"Error checking alerts table: {table_check_error}")
            cursor.close()
            conn.close()
            conn = None
            return {
                "success": True,
                "total": 0,
                "data": [],
                "page": 1,
                "pageSize": query.limit
            }

        total, alerts = _query_alerts_with_read_archive(
            cursor,
            start_date=query.start_date,
            end_date=query.end_date,
            production_line=query.production_line,
            alert_type=query.alert_type,
            is_read=query.is_read,
            limit=query.limit,
            offset=query.offset,
        )

        cursor.close()
        conn.close()
        conn = None

        return {
            "success": True,
            "total": total,
            "data": alerts,
            "page": query.offset // query.limit + 1,
            "pageSize": query.limit
        }
    except Exception as e:
        logger.error(f"Error querying alerts: {e}")
        # 返回空结果而不是抛出错误
        return {
            "success": True,
            "total": 0,
            "data": [],
            "page": 1,
            "pageSize": query.limit
        }
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.get("")
async def get_alerts(
    request: Request,
    production_line: Optional[str] = None,
    alert_type: Optional[str] = None,
    is_read: Optional[bool] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    format: str = None
):
    """
    获取告警列表（GET方式，方便网页直接调用）

    参数说明：
    - production_line: 产线名称，如 CP5_1#, CP5-2# 等
    - alert_type: 告警类型，warning 或 critical
    - is_read: 是否已读，true/false
    - start_date: 开始日期，格式：YYYY-MM-DD
    - end_date: 结束日期，格式：YYYY-MM-DD
    - limit: 每页数量，默认100
    - offset: 偏移量，默认0

    示例：
    - 获取所有未读告警：/api/alerts?is_read=false
    - 获取CP5_1#的所有告警：/api/alerts?production_line=CP5_1#
    - 获取最近10条告警：/api/alerts?limit=10
    """
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")

    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()

        try:
            if not _ensure_alert_tables(cursor):
                logger.warning("alerts table does not exist, returning empty result")
                cursor.close()
                conn.close()
                conn = None
                return {
                    "success": True,
                    "total": 0,
                    "data": [],
                    "page": 1,
                    "pageSize": limit
                }
        except Exception as table_check_error:
            logger.error(f"Error checking alerts table: {table_check_error}")
            cursor.close()
            conn.close()
            conn = None
            return {
                "success": True,
                "total": 0,
                "data": [],
                "page": 1,
                "pageSize": limit
            }

        total, alerts = _query_alerts_with_read_archive(
            cursor,
            start_date=start_date,
            end_date=end_date,
            production_line=production_line,
            alert_type=alert_type,
            is_read=is_read,
            limit=limit,
            offset=offset,
        )
        
        cursor.close()
        conn.close()
        conn = None
        
        result = {
            "success": True,
            "total": total,
            "data": alerts,
            "page": offset // limit + 1 if limit > 0 else 1,
            "pageSize": limit
        }
        
        # 如果是浏览器请求且未指定 JSON 格式，返回 HTML
        if format != "json" and is_browser_request(request):
            html_content = generate_alerts_html(result, "告警列表")
            return HTMLResponse(content=html_content)
        
        return result
    except Exception as e:
        logger.error(f"Error getting alerts: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get alerts: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.delete("/{alert_id}")
async def delete_alert(alert_id: str):
    """删除单个告警"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")
    
    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        if not _ensure_alert_tables(cursor):
            raise HTTPException(status_code=404, detail="alerts table does not exist")
        
        deleted_count = _delete_rows_by_alert_ids(cursor, ALERTS_TABLE, [alert_id])
        _delete_rows_by_alert_ids(cursor, ALERT_READ_ARCHIVE_TABLE, [alert_id])
        
        cursor.close()
        conn.close()
        conn = None
        
        logger.info(f"Deleted alert {alert_id}")
        return {
            "success": True,
            "message": "Alert deleted successfully",
            "count": deleted_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting alert: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete alert: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.put("/read/batch")
async def mark_alerts_as_read_batch(payload: AlertReadBatch):
    """批量标记告警为已读（追加写入已读归档表）"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")

    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()

        if not _ensure_alert_tables(cursor):
            raise HTTPException(status_code=404, detail="alerts table does not exist")

        inserted_count = _insert_read_archive_records(cursor, payload.alert_ids)

        cursor.close()
        conn.close()
        conn = None

        logger.info(
            "Marked %s alerts as read via archive table",
            inserted_count,
        )
        return {
            'success': True,
            'message': f'Marked {inserted_count} alerts as read',
            'count': inserted_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error marking alerts as read in batch: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to mark alerts as read: {str(e)}",
        )
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.put("/{alert_id}/read")
async def mark_alert_as_read(alert_id: str):
    """标记告警为已读"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")
    
    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()

        if not _ensure_alert_tables(cursor):
            raise HTTPException(status_code=404, detail="alerts table does not exist")

        inserted_count = _insert_read_archive_records(cursor, [alert_id])
        
        cursor.close()
        conn.close()
        conn = None
        
        logger.info(f"Marked alert {alert_id} as read")
        return {
            "success": True,
            "message": "Alert marked as read",
            "count": inserted_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error marking alert as read: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to mark alert as read: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.delete("/batch")
async def delete_alerts_batch(request: Request):
    """批量删除告警"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")

    conn = None
    try:
        try:
            request_payload = await request.json()
        except Exception:
            request_payload = None

        alert_ids = _extract_alert_ids(request_payload)
        if not alert_ids:
            raise HTTPException(status_code=400, detail="alert_ids is required")

        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        if not _ensure_alert_tables(cursor):
            raise HTTPException(status_code=404, detail="alerts table does not exist")

        deleted_count = _delete_rows_by_alert_ids(cursor, ALERTS_TABLE, alert_ids)
        _delete_rows_by_alert_ids(cursor, ALERT_READ_ARCHIVE_TABLE, alert_ids)
        
        cursor.close()
        conn.close()
        conn = None
        
        logger.info(f"Deleted {deleted_count} alerts")
        return {
            "success": True,
            "message": f"Deleted {deleted_count} alerts successfully",
            "count": deleted_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting alerts batch: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete alerts: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


@alert_router.post("/normalize-production-lines")
async def normalize_production_lines():
    """标准化产线名称格式"""
    if not taos:
        raise HTTPException(status_code=503, detail="TDengine not available")
    
    conn = None
    try:
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        
        # 产线名称映射表（硬编码的内部映射，无外部输入）
        name_mapping = {
            'CP5_1#': 'BBPM-1#',
            'CP5-1#': 'BBPM-1#',
            'cp5-3#': 'CP5-3#',
            'cp3': 'CP3#'
        }
        
        updated_count = 0
        for old_name, new_name in name_mapping.items():
            safe_old = _sanitize_sql_str(old_name)
            safe_new = _sanitize_sql_str(new_name)
            check_sql = f"SELECT COUNT(*) FROM alerts WHERE production_line = '{safe_old}'"
            cursor.execute(check_sql)
            count = cursor.fetchone()[0]
            
            if count > 0:
                update_sql = f"UPDATE alerts SET production_line = '{safe_new}' WHERE production_line = '{safe_old}'"
                cursor.execute(update_sql)
                updated_count += count
                logger.info(f"Updated {count} alerts from '{old_name}' to '{new_name}'")
        
        cursor.close()
        conn.close()
        conn = None
        
        return {
            "success": True,
            "message": f"Normalized {updated_count} alert records",
            "updated_count": updated_count
        }
    except Exception as e:
        logger.error(f"Error normalizing production lines: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to normalize production lines: {str(e)}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
