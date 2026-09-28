"""生产线数据 API"""

import logging
import time
from typing import Any, List, Optional
from fastapi import HTTPException
from fastapi import Body, Request
from fastapi.responses import StreamingResponse, HTMLResponse
import io
import csv
from datetime import datetime

from api import production_router
from models.config import AppConfig
from services.config import load_config, get_app_dir
from services.database import get_tdengine_connection
import json
import pathlib
from services import alert_monitor

logger = logging.getLogger(__name__)

# 数据库连接日志限流（避免每秒输出连接日志）
_last_conn_log_time = 0
_CONN_LOG_THROTTLE_SECONDS = 60  # 每60秒最多输出一次连接日志


def _throttled_conn_log(ip: str, port: int):
    """限流的数据库连接日志输出"""
    global _last_conn_log_time
    now = time.time()
    if now - _last_conn_log_time >= _CONN_LOG_THROTTLE_SECONDS:
        _last_conn_log_time = now
        logger.info(f"Connecting to TDengine at {ip}:{port}")


def is_browser_request(request: Request) -> bool:
    """检查请求是否来自浏览器"""
    accept = request.headers.get("accept", "")
    user_agent = request.headers.get("user-agent", "").lower()
    return "text/html" in accept or "mozilla" in user_agent or "chrome" in user_agent or "safari" in user_agent


def generate_data_html(data: list, title: str, sub_table: str = None) -> str:
    """生成数据表格的 HTML 页面"""
    if not data:
        table_html = '<div class="empty-state">暂无数据</div>'
    else:
        # 获取所有列
        columns = list(data[0].keys()) if data else []
        
        # 生成表头
        thead = "".join([f"<th>{col}</th>" for col in columns])
        
        # 生成表格行
        rows = ""
        for row in data:
            row_html = "".join([f"<td>{row.get(col, '')}</td>" for col in columns])
            rows += f"<tr>{row_html}</tr>"
        
        table_html = f'''
        <div class="table-container">
            <table>
                <thead><tr>{thead}</tr></thead>
                <tbody>{rows}</tbody>
            </table>
        </div>'''
    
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
        .empty-state {{
            text-align: center;
            padding: 60px 20px;
            color: #888;
            font-size: 1.1em;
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
            <h1>📊 {title}</h1>
            <div class="meta">共 {len(data)} 条记录 {f"- 表: {sub_table}" if sub_table else ""}</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="card">
            {table_html}
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


def generate_columns_html(data: dict, title: str) -> str:
    """生成列信息展示的 HTML 页面"""
    columns = data.get("columns", [])
    sub_table = data.get("sub_table", "")
    table_type = data.get("table_type", "normal")
    
    # 生成列卡片
    cards = ""
    for col in columns:
        if isinstance(col, dict):
            name = col.get("name", "")
            custom_name = col.get("custom_name", "")
            visible = col.get("visible", True)
            data_type = col.get("type", "")
        else:
            name = getattr(col, "name", "")
            custom_name = getattr(col, "custom_name", "")
            visible = getattr(col, "visible", True)
            data_type = getattr(col, "type", "")
        
        display_name = custom_name or name
        visibility_class = "visible" if visible else "hidden"
        visibility_text = "显示" if visible else "隐藏"
        
        cards += f'''
        <div class="column-card {visibility_class}">
            <div class="col-name">{display_name}</div>
            <div class="col-meta">
                <span class="badge badge-name">{name}</span>
                {f'<span class="badge badge-type">{data_type}</span>' if data_type else ''}
                <span class="badge badge-{visibility_class}">{visibility_text}</span>
            </div>
        </div>'''
    
    if not cards:
        cards = '<div class="empty-state">暂无列配置</div>'
    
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
            max-width: 1200px;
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
        .columns-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
            gap: 15px;
        }}
        .column-card {{
            background: #f8f9fa;
            border-radius: 12px;
            padding: 20px;
            border-left: 4px solid #667eea;
            transition: transform 0.2s;
        }}
        .column-card:hover {{ transform: translateY(-3px); box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
        .column-card.hidden {{ border-left-color: #ccc; opacity: 0.7; }}
        .col-name {{
            font-size: 1.1em;
            font-weight: 600;
            color: #333;
            margin-bottom: 10px;
        }}
        .col-meta {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }}
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 0.8em;
        }}
        .badge-name {{ background: #e3f2fd; color: #1976d2; }}
        .badge-type {{ background: #f3e5f5; color: #7b1fa2; }}
        .badge-visible {{ background: #e8f5e9; color: #388e3c; }}
        .badge-hidden {{ background: #ffebee; color: #c62828; }}
        .empty-state {{
            text-align: center;
            padding: 60px 20px;
            color: #888;
            font-size: 1.1em;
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
            .columns-grid {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📋 {title}</h1>
            <div class="meta">表: {sub_table} | 类型: {table_type} | 共 {len(columns)} 列</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="card">
            <div class="columns-grid">
                {cards}
            </div>
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


def format_value(value):
    """格式化数值，浮点数保留两位小数"""
    if isinstance(value, float):
        return round(value, 2)
    return value


def _table_exists(cursor, database_name: str, table_name: str) -> bool:
    """检查数据库表是否存在
    
    Args:
        cursor: 数据库游标
        database_name: 数据库名称
        table_name: 表名
        
    Returns:
        bool: 表是否存在
    """
    try:
        cursor.execute(f"DESCRIBE {database_name}.{table_name}")
        cursor.fetchall()  # 消费结果
        return True
    except Exception as e:
        logger.debug(f"Table {database_name}.{table_name} does not exist or is not accessible: {e}")
        return False


def _escape_sql_literal(value: str) -> str:
    """简单转义 SQL 字面量中的单引号。"""
    return value.replace("'", "''")


def _build_query_clauses(
    timestamp_column: str,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
):
    """构建按时间过滤的 WHERE 和 LIMIT 子句。"""
    where_parts = []

    if start_time:
        where_parts.append(
            f"{timestamp_column} >= '{_escape_sql_literal(start_time)}'"
        )
    if end_time:
        where_parts.append(
            f"{timestamp_column} <= '{_escape_sql_literal(end_time)}'"
        )

    where_clause = ""
    if where_parts:
        where_clause = f"\n        WHERE {' AND '.join(where_parts)}"

    limit_clause = ""
    if limit is not None:
        limit_clause = f"\n        LIMIT {limit}"

    return where_clause, limit_clause


def query_production_data(
    cfg: AppConfig,
    sub_table_name: Optional[str] = None,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
):
    """查询生产线数据

    如果指定了 sub_table_name，则查询该表的数据
    支持普通子表和合并表
    """
    # 获取产线到子表的映射
    line_to_sub_table_mapping = getattr(cfg, 'line_to_sub_table_mapping', {})

    # 如果传入的sub_table_name在映射中，转换为实际的子表名
    actual_sub_table_name = line_to_sub_table_mapping.get(sub_table_name, sub_table_name)

    # 查找普通表
    def find_table_by_name(name: str):
        for table in cfg.tables:
            if table.sub_table == name:
                return table
        return None

    # 查找合并表
    def find_merged_table_by_name(name: str):
        merged_tables = getattr(cfg, 'merged_tables', [])
        if not merged_tables:
            return None
        for merged_table in merged_tables:
            # 兼容 Pydantic 模型和字典两种格式
            if isinstance(merged_table, dict):
                mt_name = merged_table.get('name')
            else:
                mt_name = getattr(merged_table, 'name', None)

            if mt_name == name:
                # 转换为字典格式（如果是 Pydantic 模型）
                if isinstance(merged_table, dict):
                    return merged_table
                else:
                    return merged_table.dict()
        return None

    if actual_sub_table_name:
        # 先尝试查找普通表
        target_table = find_table_by_name(actual_sub_table_name)

        # 如果没找到普通表，尝试查找合并表
        if not target_table:
            target_merged_table = find_merged_table_by_name(actual_sub_table_name)
            if target_merged_table:
                # 查询合并表数据
                return query_merged_table_data(
                    cfg,
                    target_merged_table,
                    limit,
                    start_time,
                    end_time,
                )

        if not target_table:
            # 尝试通过 report_config.json 将物理表名映射到 config_key，再查找配置表
            try:
                rc_path = get_app_dir() / "report_config.json"
                if rc_path.exists():
                    with open(rc_path, 'r', encoding='utf-8') as f:
                        rc = json.load(f)
                        line_map = rc.get('line_mapping', {})
                        # 物理名 -> 报表名
                        inv = {v: k for k, v in line_map.items()}
                        if actual_sub_table_name in inv:
                            display_name = inv[actual_sub_table_name]
                            # 在 alert_monitor 的产线配置中查找对应的 config_key
                            for ln in getattr(alert_monitor, 'PRODUCTION_LINES', []):
                                if ln.get('name') == display_name:
                                    cfg_key = ln.get('config_key')
                                    if cfg_key:
                                        target_table = find_table_by_name(cfg_key)
                                        if target_table:
                                            break
            except Exception:
                target_table = None

            # 如果还没找到，尝试在合并表中查找
            if not target_table:
                target_merged_table = find_merged_table_by_name(actual_sub_table_name)
                if target_merged_table:
                    return query_merged_table_data(
                        cfg,
                        target_merged_table,
                        limit,
                        start_time,
                        end_time,
                    )

        if not target_table:
            # 如果没找到映射后的子表，尝试使用原始名称
            if actual_sub_table_name != sub_table_name:
                target_table = find_table_by_name(sub_table_name)
            if not target_table:
                target_merged_table = find_merged_table_by_name(sub_table_name)
                if target_merged_table:
                    return query_merged_table_data(
                        cfg,
                        target_merged_table,
                        limit,
                        start_time,
                        end_time,
                    )

            if not target_table:
                raise HTTPException(status_code=404, detail=f"Sub-table {sub_table_name} not found")
    else:
        # 未指定子表时，查找生产线表（支持多种超级表名称格式）
        production_tables = [
            table for table in cfg.tables
            if table.super_table.startswith("template_")  # 包含所有 template 开头的超级表
        ]

        if not production_tables:
            logger.error("No production tables found in configuration")
            raise HTTPException(status_code=404, detail="No production tables found in configuration")

        target_table = production_tables[0]

    # 传入时间范围时，默认返回该范围内的全部数据，避免被“最近 N 条”截断。
    query_limit = limit if limit is not None else None if (start_time or end_time) else target_table.limit

    _throttled_conn_log(cfg.database.ip, cfg.database.port)
    conn = get_tdengine_connection(cfg.database)

    try:
        cursor = conn.cursor()
        
        # 检查表是否存在，如果不存在则返回空列表（避免 HTTP 500 错误）
        if not _table_exists(cursor, target_table.database_name, target_table.sub_table):
            logger.warning(f"Table {target_table.database_name}.{target_table.sub_table} does not exist, returning empty list")
            return []
        
        # 构建列列表和映射
        visible_columns = []
        column_mapping = {}

        for col in target_table.columns:
            # 兼容字典和对象两种格式
            if isinstance(col, dict):
                is_visible = col.get('visible', True)
                col_name = col.get('name')
                display_name = col.get('custom_name') or col_name
            else:
                is_visible = getattr(col, 'visible', True)
                col_name = col.name
                display_name = col.custom_name if col.custom_name else col_name

            if is_visible:
                visible_columns.append(col_name)
                column_mapping[col_name] = display_name

        # 如果没有可见列，返回错误
        if not visible_columns:
            logger.error(f"No visible columns in table {target_table.sub_table}")
            raise HTTPException(status_code=400, detail=f"No visible columns in table {target_table.sub_table}")

        where_clause, limit_clause = _build_query_clauses(
            target_table.timestamp_column,
            query_limit,
            start_time,
            end_time,
        )

        query = f"""
        SELECT {', '.join(visible_columns)}
        FROM {target_table.database_name}.{target_table.sub_table}
        {where_clause}
        ORDER BY {target_table.timestamp_column} DESC{limit_clause}
        """
        logger.debug(f"Executing query: {query}")
        cursor.execute(query)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]

        # 应用列映射
        mapped_rows = []
        for row in rows:
            mapped_row = {}
            for i, value in enumerate(row):
                col_name = columns[i]
                display_name = column_mapping.get(col_name, col_name)
                mapped_row[display_name] = format_value(value)
            mapped_rows.append(mapped_row)

        return mapped_rows

    except Exception as e:
        logger.error(f"Database query failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Database query failed: {str(e)}")
    finally:
        conn.close()


def query_merged_table_data(
    cfg: AppConfig,
    merged_table: dict,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
):
    """查询合并表数据"""
    sub_tables = merged_table.get('sub_tables', [])
    if not sub_tables:
        raise HTTPException(status_code=400, detail=f"Merged table {merged_table.get('name')} has no sub-tables")

    query_limit = limit if limit is not None else None if (start_time or end_time) else merged_table.get('limit', 100)

    _throttled_conn_log(cfg.database.ip, cfg.database.port)
    conn = get_tdengine_connection(cfg.database)

    try:
        # 构建列列表和映射
        visible_columns = []
        column_mapping = {}

        columns = merged_table.get('columns', [])
        for col in columns:
            # 兼容字典和对象两种格式
            if isinstance(col, dict):
                is_visible = col.get('visible', True)
                col_name = col.get('name')
                display_name = col.get('custom_name') or col_name
            else:
                is_visible = getattr(col, 'visible', True)
                col_name = col.name
                display_name = col.custom_name if col.custom_name else col_name

            if is_visible:
                visible_columns.append(col_name)
                column_mapping[col_name] = display_name

        if not visible_columns:
            logger.error(f"No visible columns in merged table {merged_table.get('name')}")
            raise HTTPException(status_code=400, detail=f"No visible columns in merged table")

        # 构建合并查询 - 分别查询每个子表,然后合并结果
        timestamp_column = merged_table.get('timestamp_column', 'ts')
        database_name = merged_table.get('database_name', 'modbusdb')

        # 创建 cursor
        cursor = conn.cursor()

        # 检查是否是pbp合并表，如果是则需要特殊处理
        if merged_table.get('name') == 'pbp':
            pbp1_data = []
            pbp2_data = []

            # 分别获取pbp1和pbp2的数据
            for sub_table in sub_tables:
                try:
                    # 先获取表结构
                    cursor.execute(f"DESCRIBE {database_name}.{sub_table}")
                    table_columns = set(row[0] for row in cursor.fetchall())

                    # 只选择当前表中实际存在的列
                    available_columns = [col for col in visible_columns if col in table_columns]

                    if not available_columns:
                        logger.warning(f"No matching columns found in table {sub_table}")
                        continue

                    # 查询当前子表的数据
                    where_clause, limit_clause = _build_query_clauses(
                        timestamp_column,
                        query_limit,
                        start_time,
                        end_time,
                    )

                    query = f"""
                    SELECT {', '.join(available_columns)}
                    FROM {database_name}.{sub_table}
                    {where_clause}
                    ORDER BY {timestamp_column} DESC{limit_clause}
                    """

                    logger.debug(f"Querying sub-table {sub_table} with columns: {available_columns}")
                    cursor.execute(query)
                    rows = cursor.fetchall()

                    # 将结果转换为字典列表，使用列映射
                    table_data = []
                    for row in rows:
                        mapped_row = {}
                        for i, value in enumerate(row):
                            col_name = available_columns[i]
                            display_name = column_mapping.get(col_name, col_name)
                            mapped_row[display_name] = format_value(value)
                        table_data.append(mapped_row)

                    # 根据子表名保存数据
                    if sub_table == 'pbp1':
                        pbp1_data = table_data
                    elif sub_table == 'pbp2':
                        pbp2_data = table_data

                except Exception as e:
                    logger.error(f"Error querying sub-table {sub_table}: {str(e)}")
                    continue

            # 将pbp1和pbp2的数据按照时间戳进行合并
            merged_result = []
            
            # 行数据中的键是显示名称，需要用显示名称来查找时间戳
            ts_display_name = column_mapping.get(timestamp_column, timestamp_column)
            
            # 使用pbp1为主表，尝试匹配pbp2的数据
            for pbp1_row in pbp1_data:
                merged_row = pbp1_row.copy()
                
                # 获取pbp1的时间戳
                ts1 = pbp1_row.get(ts_display_name)
                if ts1 is None:
                    merged_result.append(pbp1_row)
                    continue

                # 寻找pbp2中时间最接近的行（时间差在3秒内）
                closest_pbp2_row = None
                min_time_diff = float('inf')

                for pbp2_row in pbp2_data:
                    ts2 = pbp2_row.get(ts_display_name)
                    if ts2 is None:
                        continue

                    # 计算时间差（假设时间戳格式为字符串 "YYYY-MM-DD HH:MM:SS.mmm"）
                    try:
                        # 解析时间戳
                        dt1 = datetime.fromisoformat(str(ts1).replace('Z', '+00:00')) if 'Z' in str(ts1) else datetime.fromisoformat(str(ts1).replace('T', ' ').split('.')[0])
                        dt2 = datetime.fromisoformat(str(ts2).replace('Z', '+00:00')) if 'Z' in str(ts2) else datetime.fromisoformat(str(ts2).replace('T', ' ').split('.')[0])

                        time_diff = abs((dt1 - dt2).total_seconds())
                        if time_diff < min_time_diff and time_diff <= 3:  # 3秒内的认为是同一时间的数据
                            min_time_diff = time_diff
                            closest_pbp2_row = pbp2_row
                    except ValueError:
                        # 如果时间戳不是标准格式，尝试直接比较字符串
                        if str(ts1) == str(ts2):
                            closest_pbp2_row = pbp2_row
                            break

                # 如果找到了匹配的pbp2行，将其数据合并到结果中
                if closest_pbp2_row:
                    for key, value in closest_pbp2_row.items():
                        if key != ts_display_name:  # 不覆盖时间戳列
                            # 为了避免列名冲突，在pbp2的列名前加上前缀
                            new_key = f"pbp2_{key}" if key != ts_display_name else key
                            if new_key not in merged_row:
                                merged_row[new_key] = value
                    
                    # 从pbp2_data中移除已使用的行，避免重复匹配
                    pbp2_data.remove(closest_pbp2_row)

                merged_result.append(merged_row)

            # 添加pbp2中未匹配到pbp1的剩余数据
            for pbp2_row in pbp2_data:
                # 为pbp2的列添加前缀
                prefixed_row = {}
                for key, value in pbp2_row.items():
                    new_key = f"pbp2_{key}" if key != ts_display_name else key
                    prefixed_row[new_key] = value
                merged_result.append(prefixed_row)

            # 按时间戳排序
            merged_result.sort(key=lambda x: x.get(ts_display_name, ''), reverse=True)
            # 限制返回的行数
            if query_limit is not None:
                merged_result = merged_result[:query_limit]

            logger.info(f"Merged pbp1 and pbp2 data into {len(merged_result)} rows")
            return merged_result
        else:
            # 对于其他合并表，使用原有的逻辑
            all_rows = []
            for sub_table in sub_tables:
                # 为当前子表查找实际存在的列
                try:
                    # 先获取表结构
                    cursor.execute(f"DESCRIBE {database_name}.{sub_table}")
                    table_columns = set(row[0] for row in cursor.fetchall())

                    # 只选择当前表中实际存在的列
                    available_columns = [col for col in visible_columns if col in table_columns]

                    if not available_columns:
                        logger.warning(f"No matching columns found in table {sub_table}")
                        continue

                    # 查询当前子表的数据
                    where_clause, limit_clause = _build_query_clauses(
                        timestamp_column,
                        query_limit,
                        start_time,
                        end_time,
                    )

                    query = f"""
                    SELECT {', '.join(available_columns)}
                    FROM {database_name}.{sub_table}
                    {where_clause}
                    ORDER BY {timestamp_column} DESC{limit_clause}
                    """

                    logger.debug(f"Querying sub-table {sub_table} with columns: {available_columns}")
                    cursor.execute(query)
                    rows = cursor.fetchall()

                    # 将结果转换为字典,使用列映射
                    for row in rows:
                        mapped_row = {}
                        for i, value in enumerate(row):
                            col_name = available_columns[i]
                            display_name = column_mapping.get(col_name, col_name)
                            mapped_row[display_name] = format_value(value)
                        all_rows.append(mapped_row)

                except Exception as e:
                    logger.error(f"Error querying sub-table {sub_table}: {str(e)}")
                    continue

            # 按时间戳排序所有结果
            all_rows.sort(key=lambda x: x.get(timestamp_column, ''), reverse=True)

            # 限制返回的行数
            if query_limit is not None:
                all_rows = all_rows[:query_limit]

            logger.info(f"Merged {len(all_rows)} rows from {len(sub_tables)} sub-tables")
            return all_rows

    except Exception as e:
        logger.error(f"Database query failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Database query failed: {str(e)}")
    finally:
        conn.close()


def get_production_columns(cfg: AppConfig, sub_table_name: Optional[str] = None):
    """获取指定子表的列元数据，支持普通表和合并表"""
    # 获取产线到子表的映射
    line_to_sub_table_mapping = getattr(cfg, 'line_to_sub_table_mapping', {})

    # 如果传入的sub_table_name在映射中，转换为实际的子表名
    actual_sub_table_name = line_to_sub_table_mapping.get(sub_table_name, sub_table_name)

    def find_table_by_name(name: str):
        for table in cfg.tables:
            if table.sub_table == name:
                return table
        return None

    def find_merged_table_by_name(name: str):
        merged_tables = getattr(cfg, 'merged_tables', [])
        if not merged_tables:
            return None
        for merged_table in merged_tables:
            # 兼容 Pydantic 模型和字典两种格式
            if isinstance(merged_table, dict):
                mt_name = merged_table.get('name')
            else:
                mt_name = getattr(merged_table, 'name', None)

            if mt_name == name:
                # 转换为字典格式（如果是 Pydantic 模型）
                if isinstance(merged_table, dict):
                    return merged_table
                else:
                    return merged_table.dict()
        return None

    if actual_sub_table_name:
        # 先尝试查找普通表
        target_table = find_table_by_name(actual_sub_table_name)

        # 如果没找到普通表，尝试查找合并表
        if not target_table:
            target_merged_table = find_merged_table_by_name(actual_sub_table_name)
            if target_merged_table:
                # 返回合并表的列配置信息
                return {
                    "sub_table": target_merged_table.get('name'),
                    "table_type": "merged",
                    "columns": target_merged_table.get('columns', [])
                }

        if not target_table:
            # 如果没找到映射后的子表，尝试使用原始名称
            if actual_sub_table_name != sub_table_name:
                target_table = find_table_by_name(sub_table_name)
            if not target_table:
                target_merged_table = find_merged_table_by_name(sub_table_name)
                if target_merged_table:
                    return {
                        "sub_table": target_merged_table.get('name'),
                        "table_type": "merged",
                        "columns": target_merged_table.get('columns', [])
                    }

            if not target_table:
                raise HTTPException(status_code=404, detail=f"Sub-table {sub_table_name} not found")
    else:
        # 未指定子表时，查找生产线表（支持多种超级表名称格式）
        production_tables = [
            table for table in cfg.tables
            if table.super_table.startswith("template_")  # 包含所有 template 开头的超级表
        ]

        if not production_tables:
            logger.error("No production tables found in configuration")
            raise HTTPException(status_code=404, detail="No production tables found in configuration")

        target_table = production_tables[0]

    # 返回列配置信息
    return {
        "sub_table": target_table.sub_table,
        "table_type": "normal",
        "columns": target_table.columns
    }


# 产线展示顺序（sub_table）；未列出的 mapping 项排在后面
_PRODUCTION_LINE_ORDER = (
    "cp5_1",
    "cp5_2",
    "cp5_3",
    "cp3",
    "ssp1",
    "ssp2",
    "pbp",
    "thf",
)


def _infer_line_group(sub_table: str) -> str:
    st = (sub_table or "").lower()
    if st.startswith("cp") or st.startswith("ssp"):
        return "space-pouch"
    if "pbp" in st:
        return "paper-bag"
    if st == "thf":
        return "filling"
    return "other"


def get_production_lines(cfg: AppConfig) -> List[dict]:
    """产线元数据列表：以后端 line_to_sub_table_mapping 为唯一来源。

    供前端菜单/总览/映射使用，避免网页硬编码产线表。
    返回字段：
      line_id, sub_table, line_name, display_name, order, group, enabled
    """
    mapping = getattr(cfg, "line_to_sub_table_mapping", None) or {}
    if not isinstance(mapping, dict):
        mapping = {}

    order_index = {name: i for i, name in enumerate(_PRODUCTION_LINE_ORDER)}
    lines: List[dict] = []
    for line_name, sub_table in mapping.items():
        if not line_name or not sub_table:
            continue
        st = str(sub_table)
        ln = str(line_name)
        display = ln.rstrip("#") if ln.endswith("#") else ln
        lines.append(
            {
                "line_id": st,
                "sub_table": st,
                "line_name": ln,
                "display_name": display,
                "order": order_index.get(st, 1000 + len(lines)),
                "group": _infer_line_group(st),
                "enabled": True,
            }
        )

    lines.sort(key=lambda x: (x.get("order", 9999), x.get("line_name", "")))
    # 规范化 order 为 1..n
    for i, item in enumerate(lines, start=1):
        item["order"] = i
    return lines


def get_all_production_tables(cfg: AppConfig):
    """获取所有生产线子表的配置信息，包括普通表和合并表"""
    # 获取普通表（包括 template_ 开头的表、pbp/thf等专用表和 super_table 为空的合并表）
    production_tables = [
        {
            "database_name": table.database_name,
            "super_table": table.super_table,
            "sub_table": table.sub_table,
            "timestamp_column": table.timestamp_column,
            "limit": table.limit,
            "type": "merged" if not table.super_table else "normal"
        }
        for table in cfg.tables
        # 包含: template开头的表 / pbp/thf等专用表 / super_table为空的合并表
        # 排除: alerts/system_monitor/modbus_monitor等系统表
        if (table.super_table.startswith("template_") or
            table.super_table in ["pbp", "template_3c7c9b08"] or  # pbp和thf表
            not table.super_table)  # super_table 为空的合并表
    ]

    # 获取合并表
    merged_tables = getattr(cfg, 'merged_tables', [])
    for merged_table in merged_tables:
        # 兼容 Pydantic 模型和字典两种格式
        if isinstance(merged_table, dict):
            mt_dict = merged_table
        else:
            mt_dict = merged_table.dict()

        production_tables.append({
            "database_name": mt_dict.get('database_name', 'modbusdb'),
            "super_table": mt_dict.get('super_table', ''),
            "sub_table": mt_dict.get('name', ''),
            "timestamp_column": mt_dict.get('timestamp_column', 'ts'),
            "limit": mt_dict.get('limit', 100),
            "type": "merged"
        })

    return production_tables


def query_config_table_data(cfg: AppConfig, sub_table_name: Optional[str] = None, limit: Optional[int] = None):
    """根据配置查询表数据 - 用于动态路由"""
    return query_production_data(cfg, sub_table_name, limit)


@production_router.get("/lines")
async def get_production_lines_endpoint(request: Request, format: str = None):
    """产线元数据列表（line_name ↔ sub_table 等），JSON 优先供前端消费。

    数据来自 db_query_config.json 的 line_to_sub_table_mapping，不硬编码产线名单。
    """
    cfg = load_config()
    data = get_production_lines(cfg)
    if format == "json" or not is_browser_request(request):
        return data
    # 浏览器简单 HTML
    rows = "".join(
        f"<tr><td>{i.get('order')}</td><td>{i.get('line_name')}</td>"
        f"<td>{i.get('display_name')}</td><td>{i.get('sub_table')}</td>"
        f"<td>{i.get('group')}</td></tr>"
        for i in data
    )
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>产线列表</title>
    <style>body{{font-family:sans-serif;padding:16px}} table{{border-collapse:collapse}}
    th,td{{border:1px solid #ccc;padding:6px 10px}}</style></head><body>
    <h2>产线元数据 /api/production/lines</h2>
    <table><thead><tr><th>order</th><th>line_name</th><th>display_name</th>
    <th>sub_table</th><th>group</th></tr></thead><tbody>{rows or '<tr><td colspan=5>无数据</td></tr>'}
    </tbody></table></body></html>"""
    return HTMLResponse(content=html)


@production_router.get("/data")
async def get_production_data(
    request: Request,
    sub_table: str = None,
    limit: int = None,
    start_time: str = None,
    end_time: str = None,
    format: str = None,
):
    """获取生产线数据（按子表）- 浏览器访问显示 HTML 表格"""
    cfg = load_config()
    data = query_production_data(cfg, sub_table, limit, start_time, end_time)
    
    # 如果指定了 format=json 或不是浏览器请求，返回 JSON
    if format == "json" or not is_browser_request(request):
        return data
    
    # 返回 HTML 页面
    title = f"生产线数据 - {sub_table}" if sub_table else "生产线数据"
    html_content = generate_data_html(data, title, sub_table)
    return HTMLResponse(content=html_content)


@production_router.get("/columns")
async def get_production_columns_endpoint(request: Request, sub_table: str = None, format: str = None):
    """获取生产线列元数据（按子表）- 浏览器访问显示 HTML 卡片"""
    cfg = load_config()
    data = get_production_columns(cfg, sub_table)
    
    # 如果指定了 format=json 或不是浏览器请求，返回 JSON
    if format == "json" or not is_browser_request(request):
        return data
    
    # 返回 HTML 页面
    title = f"列信息 - {sub_table}" if sub_table else "列信息"
    html_content = generate_columns_html(data, title)
    return HTMLResponse(content=html_content)


def generate_tables_html(data: list, title: str) -> str:
    """生成表列表的 HTML 页面"""
    rows = ""
    for table in data:
        sub_table = table.get("sub_table", "")
        super_table = table.get("super_table", "")
        db_name = table.get("database_name", "")
        table_type = table.get("type", "normal")
        limit = table.get("limit", 100)
        
        type_class = "type-merged" if table_type == "merged" else "type-normal"
        
        rows += f'''
        <tr>
            <td><span class="badge {type_class}">{table_type}</span></td>
            <td><strong>{sub_table}</strong></td>
            <td>{super_table}</td>
            <td>{db_name}</td>
            <td>{limit}</td>
            <td>
                <a href="/api/production/data?sub_table={sub_table}" class="link">数据</a>
                <a href="/api/production/columns?sub_table={sub_table}" class="link">列</a>
            </td>
        </tr>'''
    
    if not rows:
        rows = '<tr><td colspan="6" class="empty-msg">暂无数据表</td></tr>'
    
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
            max-width: 1200px;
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
        table {{
            width: 100%;
            border-collapse: collapse;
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
        }}
        tr:hover {{ background: #f8f9fa; }}
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 0.85em;
            font-weight: 500;
        }}
        .type-normal {{ background: #e3f2fd; color: #1976d2; }}
        .type-merged {{ background: #f3e5f5; color: #7b1fa2; }}
        .link {{
            color: #667eea;
            text-decoration: none;
            margin-right: 15px;
            font-weight: 500;
        }}
        .link:hover {{ text-decoration: underline; }}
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
            <h1>🏭 {title}</h1>
            <div class="meta">共 {len(data)} 个数据表</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="card">
            <table>
                <thead>
                    <tr>
                        <th>类型</th>
                        <th>子表名</th>
                        <th>超级表</th>
                        <th>数据库</th>
                        <th>默认限制</th>
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>{rows}</tbody>
            </table>
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


@production_router.get("/tables")
async def get_production_tables_list(request: Request, format: str = None):
    """获取所有生产线子表的配置信息 - 浏览器访问显示 HTML"""
    cfg = load_config()
    data = get_all_production_tables(cfg)
    
    # 如果指定了 format=json 或不是浏览器请求，返回 JSON
    if format == "json" or not is_browser_request(request):
        return data
    
    # 返回 HTML 页面
    html_content = generate_tables_html(data, "生产线数据表列表")
    return HTMLResponse(content=html_content)
