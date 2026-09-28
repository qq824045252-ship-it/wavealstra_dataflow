"""系统监控 API"""

import logging
import random
import time
from datetime import datetime, timedelta
from typing import List
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse

from api import system_router
from models.system import SystemMetricPoint, ModbusMonitorPoint, LineStatus
from models.config import AppConfig
from services.config import load_config
from services.database import get_tdengine_connection

logger = logging.getLogger(__name__)

# 数据库连接日志限流（避免频繁输出连接日志）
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


def generate_metrics_html(data: list, title: str, metric_type: str) -> str:
    """生成系统监控指标的 HTML 页面"""
    if not data:
        table_html = '<div class="empty-state">暂无数据</div>'
    else:
        # 获取所有字段
        if metric_type == "system":
            fields = [
                ("ts", "时间"),
                ("cpu_usage", "CPU使用率"),
                ("memory_usage", "内存使用率"),
                ("memory_used_gb", "内存使用(GB)"),
                ("disk_usage", "磁盘使用率"),
                ("load_1min", "负载(1min)"),
                ("network_sent_mbps", "网络发送(Mbps)"),
                ("network_recv_mbps", "网络接收(Mbps)"),
            ]
        else:  # modbus
            fields = [
                ("ts", "时间"),
                ("data_buffer_size", "缓冲区大小"),
                ("collection_cycles", "采集周期"),
                ("active_devices", "活跃设备"),
                ("devices_online", "在线设备"),
                ("db_insert_success", "插入成功"),
                ("db_insert_failures", "插入失败"),
                ("deduplication_skip_rate", "去重跳过率"),
            ]
        
        # 生成表头
        thead = "".join([f"<th>{label}</th>" for _, label in fields])
        
        # 生成表格行
        rows = ""
        for item in data[-50:]:  # 只显示最近50条
            row_html = ""
            for field, _ in fields:
                value = getattr(item, field, "")
                if field == "ts":
                    value = str(value)[:19] if value else ""
                elif isinstance(value, float):
                    value = f"{value:.2f}"
                row_html += f"<td>{value}</td>"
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
            padding: 10px 12px;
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
            <div class="meta">共 {len(data)} 条记录 (显示最近 50 条)</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="card">
            {table_html}
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


def query_system_metrics(cfg: AppConfig) -> List[SystemMetricPoint]:
    """查询系统监控指标"""
    # 查找 system_monitor 表配置
    system_monitor_cfg = None
    for table in cfg.tables:
        if table.sub_table == "system_monitor":
            system_monitor_cfg = table
            break
    
    if not system_monitor_cfg:
        logger.error("system_monitor table not found in configuration")
        raise HTTPException(status_code=404, detail="system_monitor table not found in configuration")
    
    _throttled_conn_log(cfg.database.ip, cfg.database.port)
    conn = get_tdengine_connection(cfg.database)
    
    try:
        required_cols = ['ts', 'cpu_usage', 'memory_usage', 'memory_used_gb', 'swap_usage',
                        'disk_usage', 'uptime_hours', 'process_count', 'load_1min',
                        'network_sent_mbps', 'network_recv_mbps']
        
        query = f"""
        SELECT {', '.join(required_cols)}
        FROM {system_monitor_cfg.database_name}.{system_monitor_cfg.sub_table}
        ORDER BY {system_monitor_cfg.timestamp_column} DESC
        LIMIT {system_monitor_cfg.limit}
        """
        
        logger.info(f"Executing query: {query.strip()}")
        cursor = conn.cursor()
        cursor.execute(query)
        rows = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Query returned {len(rows)} rows")
        
        if not rows:
            logger.warning("No data found in system_monitor table")
            return []
        
        result = []
        for row in rows:
            result.append(SystemMetricPoint(
                ts=row[0].isoformat() + "Z" if hasattr(row[0], 'isoformat') else str(row[0]),
                cpu_usage=float(row[1]) if row[1] is not None else 0.0,
                memory_usage=float(row[2]) if row[2] is not None else 0.0,
                memory_used_gb=float(row[3]) if row[3] is not None else 0.0,
                swap_usage=float(row[4]) if row[4] is not None else 0.0,
                disk_usage=float(row[5]) if row[5] is not None else 0.0,
                uptime_hours=float(row[6]) if row[6] is not None else 0.0,
                process_count=int(row[7]) if row[7] is not None else 0,
                load_1min=float(row[8]) if row[8] is not None else 0.0,
                network_sent_mbps=float(row[9]) if row[9] is not None else 0.0,
                network_recv_mbps=float(row[10]) if row[10] is not None else 0.0,
            ))
        
        logger.info(f"Successfully converted {len(result)} data points")
        return result[::-1]
        
    except Exception as e:
        logger.error(f"ERROR querying system metrics: {type(e).__name__}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to query system metrics: {str(e)}")
    finally:
        conn.close()


def query_modbus_monitor(cfg: AppConfig) -> List[ModbusMonitorPoint]:
    """查询 Modbus 监控指标"""
    modbus_monitor_cfg = None
    for table in cfg.tables:
        if table.sub_table == "modbus_monitor":
            modbus_monitor_cfg = table
            break
    
    if not modbus_monitor_cfg:
        logger.error("modbus_monitor table not found in configuration")
        raise HTTPException(status_code=404, detail="modbus_monitor table not found in configuration")
    
    _throttled_conn_log(cfg.database.ip, cfg.database.port)
    conn = get_tdengine_connection(cfg.database)
    
    try:
        visible_columns = [col["name"] for col in modbus_monitor_cfg.columns if col.get("visible", True)]
        
        query = f"""
        SELECT {', '.join(visible_columns)}
        FROM {modbus_monitor_cfg.database_name}.{modbus_monitor_cfg.sub_table}
        ORDER BY {modbus_monitor_cfg.timestamp_column} DESC
        LIMIT {modbus_monitor_cfg.limit}
        """
        
        logger.info(f"Executing query: {query.strip()}")
        cursor = conn.cursor()
        cursor.execute(query)
        rows = cursor.fetchall()
        cursor.close()
        
        logger.info(f"Query returned {len(rows)} rows")
        
        if not rows:
            logger.warning("No data found in modbus_monitor table")
            return []
        
        result = []
        for row in rows:
            result.append(ModbusMonitorPoint(
                ts=row[0].isoformat() + "Z" if hasattr(row[0], 'isoformat') else str(row[0]),
                data_buffer_size=int(row[1]) if row[1] is not None else 0,
                collection_cycles=int(row[2]) if row[2] is not None else 0,
                data_points_total=int(row[3]) if row[3] is not None else 0,
                device_read_errors=int(row[4]) if row[4] is not None else 0,
                db_insert_success=int(row[5]) if row[5] is not None else 0,
                db_insert_failures=int(row[6]) if row[6] is not None else 0,
                active_devices=int(row[7]) if row[7] is not None else 0,
                buffer_full_alerts=int(row[8]) if row[8] is not None else 0,
                devices_online=int(row[9]) if row[9] is not None else 0,
                avg_collection_time=float(row[10]) if row[10] is not None else 0.0,
                data_insert_rate=float(row[11]) if row[11] is not None else 0.0,
                deduplication_skip_rate=float(row[12]) if row[12] is not None else 0.0,
                deduplication_skipped=int(row[13]) if row[13] is not None else 0,
                deduplication_stored=int(row[14]) if row[14] is not None else 0,
                deduplication_cache_size=int(row[15]) if row[15] is not None else 0,
                global_deduplication_skip_rate=float(row[16]) if row[16] is not None else 0.0,
                global_deduplication_skipped=int(row[17]) if row[17] is not None else 0,
                global_deduplication_stored=int(row[18]) if row[18] is not None else 0,
                global_deduplication_device_count=int(row[19]) if row[19] is not None else 0,
            ))
        
        logger.info(f"Successfully converted {len(result)} data points")
        return result[::-1]
        
    except Exception as e:
        logger.error(f"ERROR querying modbus monitor: {type(e).__name__}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to query modbus monitor: {str(e)}")
    finally:
        conn.close()


def build_mock_line_status() -> List[LineStatus]:
    """构建模拟产线状态"""
    return [
        LineStatus(name="CP5_1#", status="running", uptime=92, output=1280),
        LineStatus(name="CP5-2#", status="warning", uptime=76, output=1030),
        LineStatus(name="cp5-3#", status="running", uptime=88, output=1190),
        LineStatus(name="cp3", status="down", uptime=35, output=420),
    ]


@system_router.get("/server-info")
async def get_server_info():
    """获取服务器配置信息（供前端动态获取API地址）"""
    cfg = load_config()

    return {
        "code": 0,
        "message": "success",
        "data": {
            "server": {
                "base_url": f"http://{cfg.api_server.ip}:{cfg.api_server.port}/api",
                "ip": cfg.api_server.ip,
                "port": cfg.api_server.port
            },
            "api_server": {
                "ip": cfg.api_server.ip,
                "port": cfg.api_server.port
            },
            "database": {
                "ip": cfg.database.ip,
                "port": cfg.database.port
            },
            "line_to_sub_table_mapping": cfg.line_to_sub_table_mapping if hasattr(cfg, 'line_to_sub_table_mapping') else {}
        }
    }


@system_router.get("/metrics/system")
async def get_system_metrics(request: Request, format: str = None):
    """获取系统性能指标 - 浏览器访问显示 HTML 表格"""
    cfg = load_config()
    data = query_system_metrics(cfg)
    
    # 如果指定了 format=json 或不是浏览器请求，返回 JSON
    if format == "json" or not is_browser_request(request):
        return data
    
    # 返回 HTML 页面
    html_content = generate_metrics_html(data, "系统性能指标", "system")
    return HTMLResponse(content=html_content)


@system_router.get("/metrics/modbus")
async def get_modbus_monitor(request: Request, format: str = None):
    """获取 Modbus 监控指标 - 浏览器访问显示 HTML 表格"""
    cfg = load_config()
    data = query_modbus_monitor(cfg)
    
    # 如果指定了 format=json 或不是浏览器请求，返回 JSON
    if format == "json" or not is_browser_request(request):
        return data
    
    # 返回 HTML 页面
    html_content = generate_metrics_html(data, "Modbus 监控指标", "modbus")
    return HTMLResponse(content=html_content)


@system_router.post("/cache/invalidate")
async def invalidate_monitor_cache():
    """手动清除后台监控的表存在性缓存
    
    当数据库表被创建或删除后，可以调用此接口立即刷新缓存。
    不影响正常功能，只是让系统立即检测到表的存在性变化。
    """
    from services.alert_monitor import invalidate_table_cache
    
    try:
        invalidate_table_cache()
        logger.info("[系统API] 已手动清除表存在性缓存")
        return {"success": True, "message": "表存在性缓存已清除"}
    except Exception as e:
        logger.error(f"[系统API] 清除缓存失败: {e}")
        raise HTTPException(status_code=500, detail=f"清除缓存失败: {str(e)}")
