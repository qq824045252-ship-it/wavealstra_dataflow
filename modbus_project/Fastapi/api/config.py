"""配置管理 API"""

import logging
from typing import List, Optional
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse

from api import config_router
from models.config import AppConfig
from services.config import load_config
from services.database import get_tdengine_connection
from api.production import query_config_table_data, is_browser_request as prod_is_browser_request

logger = logging.getLogger(__name__)


def is_browser_request(request: Request) -> bool:
    """检查请求是否来自浏览器"""
    accept = request.headers.get("accept", "")
    user_agent = request.headers.get("user-agent", "").lower()
    return "text/html" in accept or "mozilla" in user_agent or "chrome" in user_agent or "safari" in user_agent


def generate_db_status_html(data: dict) -> str:
    """生成数据库状态的 HTML 页面"""
    connected = data.get("database_connected", False)
    db_name = data.get("database", "")
    host = data.get("host", "")
    tables = data.get("tables", [])
    error = data.get("error", "")
    
    status_color = "#4caf50" if connected else "#f44336"
    status_text = "已连接" if connected else "未连接"
    
    rows = ""
    for t in tables:
        if "error" in t:
            rows += f'''
            <tr class="error">
                <td>{t.get("table", "")}</td>
                <td colspan="2" style="color:#f44336">{t.get("error", "")}</td>
            </tr>'''
        else:
            has_data = t.get("has_data", False)
            count_color = "#4caf50" if has_data else "#ff9800"
            rows += f'''
            <tr>
                <td>{t.get("table", "")}</td>
                <td style="color:{count_color};font-weight:bold">{t.get("count", 0)}</td>
                <td>{t.get("last_timestamp", "-")}</td>
            </tr>'''
    
    if not rows:
        rows = '<tr><td colspan="3" class="empty-msg">暂无表配置</td></tr>'
    
    error_section = f'''
    <div class="alert alert-error">
        <strong>连接错误:</strong> {error}
    </div>
    ''' if error else ""
    
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>数据库状态</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 900px;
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
            margin-bottom: 15px;
        }}
        .status-badge {{
            display: inline-block;
            padding: 8px 20px;
            border-radius: 20px;
            font-weight: 600;
            color: white;
            background: {status_color};
        }}
        .info-row {{
            margin-top: 15px;
            color: #666;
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
        .empty-msg {{
            text-align: center;
            padding: 40px;
            color: #888;
        }}
        .alert {{
            padding: 15px 20px;
            border-radius: 8px;
            margin-bottom: 20px;
        }}
        .alert-error {{
            background: #ffebee;
            color: #c62828;
            border-left: 4px solid #f44336;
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
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🗄️ 数据库状态</h1>
            <span class="status-badge">{status_text}</span>
            <div class="info-row">数据库: {db_name} | 主机: {host}</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        {error_section}
        <div class="card">
            <table>
                <thead>
                    <tr>
                        <th>表名</th>
                        <th>记录数</th>
                        <th>最后更新时间</th>
                    </tr>
                </thead>
                <tbody>{rows}</tbody>
            </table>
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


def generate_config_info_html(data: dict) -> str:
    """生成配置信息的 HTML 页面"""
    db_info = data.get("database", {})
    tables_info = data.get("tables", {})
    merged_tables = data.get("merged_tables", {})
    total = data.get("total_configurations", 0)
    
    # 数据库信息卡片
    db_card = f'''
    <div class="info-card">
        <h3>🗄️ 数据库配置</h3>
        <div class="info-row">
            <span class="info-label">IP:</span>
            <span class="info-value">{db_info.get("ip", "")}</span>
        </div>
        <div class="info-row">
            <span class="info-label">端口:</span>
            <span class="info-value">{db_info.get("port", "")}</span>
        </div>
        <div class="info-row">
            <span class="info-label">数据库名:</span>
            <span class="info-value">{db_info.get("database_name", "")}</span>
        </div>
    </div>
    '''
    
    # 普通表列表
    tables = tables_info.get("items", [])
    table_rows = ""
    for t in tables:
        type_badge = '<span class="badge badge-merged">合并</span>' if t.get("type") == "merged" else '<span class="badge badge-normal">普通</span>'
        table_rows += f'''
        <tr>
            <td>{type_badge}</td>
            <td><strong>{t.get("sub_table", "")}</strong></td>
            <td>{t.get("super_table", "")}</td>
            <td>{t.get("database_name", "")}</td>
            <td>{t.get("total_columns", 0)}</td>
            <td>{t.get("visible_columns", [])}</td>
        </tr>'''
    
    if not table_rows:
        table_rows = '<tr><td colspan="6" class="empty-msg">暂无配置表</td></tr>'
    
    # 合并表列表
    merged = merged_tables.get("items", [])
    merged_rows = ""
    for m in merged:
        sub_tables = ", ".join(m.get("sub_tables", []))
        merged_rows += f'''
        <tr>
            <td><strong>{m.get("name", "")}</strong></td>
            <td>{m.get("database_name", "")}</td>
            <td>{m.get("super_table", "")}</td>
            <td>{m.get("sub_tables_count", 0)}</td>
            <td>{m.get("total_columns", 0)}</td>
            <td>{sub_tables}</td>
        </tr>'''
    
    if not merged_rows:
        merged_rows = '<tr><td colspan="6" class="empty-msg">暂无合并表</td></tr>'
    
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>配置信息</title>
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
        .stats {{
            display: flex;
            gap: 20px;
            margin-top: 20px;
        }}
        .stat-item {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 15px 25px;
            border-radius: 12px;
            text-align: center;
        }}
        .stat-value {{
            font-size: 1.8em;
            font-weight: bold;
        }}
        .stat-label {{
            font-size: 0.85em;
            opacity: 0.9;
        }}
        .content-grid {{
            display: grid;
            grid-template-columns: 300px 1fr;
            gap: 20px;
        }}
        .info-card {{
            background: white;
            border-radius: 16px;
            padding: 25px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
            height: fit-content;
        }}
        .info-card h3 {{
            color: #667eea;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
        }}
        .info-row {{
            display: flex;
            justify-content: space-between;
            padding: 10px 0;
            border-bottom: 1px solid #f5f5f5;
        }}
        .info-label {{
            color: #888;
        }}
        .info-value {{
            font-weight: 500;
            color: #333;
        }}
        .tables-section {{
            display: flex;
            flex-direction: column;
            gap: 20px;
        }}
        .table-card {{
            background: white;
            border-radius: 16px;
            padding: 25px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .table-card h3 {{
            color: #667eea;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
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
        }}
        tr:hover {{ background: #f8f9fa; }}
        .badge {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 10px;
            font-size: 0.75em;
            font-weight: 500;
        }}
        .badge-normal {{ background: #e3f2fd; color: #1976d2; }}
        .badge-merged {{ background: #f3e5f5; color: #7b1fa2; }}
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
            .header, .info-card, .table-card {{ padding: 20px; }}
            .content-grid {{ grid-template-columns: 1fr; }}
            th, td {{ padding: 8px 10px; font-size: 0.85em; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>⚙️ 配置信息</h1>
            <div class="meta">系统配置总览</div>
            <div class="stats">
                <div class="stat-item">
                    <div class="stat-value">{tables_info.get("count", 0)}</div>
                    <div class="stat-label">普通表</div>
                </div>
                <div class="stat-item">
                    <div class="stat-value">{merged_tables.get("count", 0)}</div>
                    <div class="stat-label">合并表</div>
                </div>
                <div class="stat-item">
                    <div class="stat-value">{total}</div>
                    <div class="stat-label">总配置数</div>
                </div>
            </div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        
        <div class="content-grid">
            {db_card}
            
            <div class="tables-section">
                <div class="table-card">
                    <h3>📊 普通表配置 ({tables_info.get("count", 0)})</h3>
                    <table>
                        <thead>
                            <tr>
                                <th>类型</th>
                                <th>子表名</th>
                                <th>超级表</th>
                                <th>数据库</th>
                                <th>列数</th>
                                <th>可见列</th>
                            </tr>
                        </thead>
                        <tbody>{table_rows}</tbody>
                    </table>
                </div>
                
                <div class="table-card">
                    <h3>📑 合并表配置 ({merged_tables.get("count", 0)})</h3>
                    <table>
                        <thead>
                            <tr>
                                <th>表名</th>
                                <th>数据库</th>
                                <th>超级表</th>
                                <th>子表数</th>
                                <th>列数</th>
                                <th>子表列表</th>
                            </tr>
                        </thead>
                        <tbody>{merged_rows}</tbody>
                    </table>
                </div>
            </div>
        </div>
        
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


@config_router.get("/config/info")
async def get_config_info(request: Request, format: str = None):
    """获取完整配置信息 - 浏览器访问显示 HTML"""
    cfg = load_config()

    result = {
        "database": {
            "ip": cfg.database.ip,
            "port": cfg.database.port,
            "database_name": cfg.database.database_name
        },
        "tables": {
            "count": len(cfg.tables),
            "items": [
                {
                    "type": table.type if hasattr(table, 'type') else "normal",
                    "database_name": table.database_name,
                    "super_table": table.super_table,
                    "sub_table": table.sub_table,
                    "timestamp_column": table.timestamp_column,
                    "limit": table.limit,
                    "visible_columns": [
                        col.get('name') if isinstance(col, dict) else col.name
                        for col in table.columns
                        if (col.get('visible', True) if isinstance(col, dict) else col.visible)
                    ],
                    "total_columns": len(table.columns)
                }
                for table in cfg.tables
            ]
        },
        "merged_tables": {
            "count": len(cfg.merged_tables) if cfg.merged_tables else 0,
            "items": [
                {
                    "type": "merged",
                    "name": mt.name,
                    "database_name": mt.database_name,
                    "super_table": mt.super_table,
                    "sub_tables": mt.sub_tables,
                    "sub_tables_count": len(mt.sub_tables),
                    "timestamp_column": mt.timestamp_column,
                    "limit": mt.limit,
                    "visible_columns": [
                        col.get('name') if isinstance(col, dict) else col.name
                        for col in mt.columns
                        if (col.get('visible', True) if isinstance(col, dict) else col.visible)
                    ],
                    "total_columns": len(mt.columns)
                }
                for mt in (cfg.merged_tables or [])
            ]
        },
        "total_configurations": len(cfg.tables) + (len(cfg.merged_tables) if cfg.merged_tables else 0)
    }
    
    # 如果是浏览器请求且未指定 JSON 格式，返回 HTML
    if format != "json" and is_browser_request(request):
        html_content = generate_config_info_html(result)
        return HTMLResponse(content=html_content)
    
    return result


@config_router.get("/config/tables")
async def list_all_config_tables():
    """列出所有配置的表"""
    cfg = load_config()

    return {
        "count": len(cfg.tables),
        "tables": [
            {
                "database_name": t.database_name,
                "super_table": t.super_table,
                "sub_table": t.sub_table,
                "timestamp_column": t.timestamp_column,
                "limit": t.limit,
                "visible_columns": [
                    col.get('name') if isinstance(col, dict) else col.name
                    for col in t.columns
                    if (col.get('visible', True) if isinstance(col, dict) else col.visible)
                ],
                "column_metadata": [
                    (
                        {
                            "name": col.get('name'),
                            "display_name": col.get('custom_name') or col.get('name'),
                            "custom_name": col.get('custom_name'),
                            "visible": col.get('visible', True),
                        }
                        if isinstance(col, dict)
                        else {
                            "name": col.name,
                            "display_name": col.custom_name or col.name,
                            "custom_name": col.custom_name,
                            "visible": col.visible,
                        }
                    )
                    for col in t.columns
                ],
            }
            for t in cfg.tables
        ],
    }


@config_router.get("/config/table-data")
async def get_config_table_data(table: str, limit: Optional[int] = None):
    """通用数据接口：查询指定子表的数据"""
    cfg = load_config()
    return query_config_table_data(cfg, table, limit)


@config_router.get("/config/app-settings")
async def get_app_settings():
    """
    获取应用配置（公开接口，无需认证）
    前端可以通过此接口获取 API 服务器地址等配置
    """
    cfg = load_config()
    
    # 获取 api_server 配置，如果没有则使用默认值
    api_server = getattr(cfg, 'api_server', None)
    if api_server:
        api_ip = api_server.ip
        api_port = api_server.port
    else:
        api_ip = "localhost"
        api_port = 8000
    
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "api_server": {
                "ip": api_ip,
                "port": api_port,
                "base_url": f"http://{api_ip}:{api_port}"
            },
            "database": {
                "ip": cfg.database.ip,
                "port": cfg.database.port
            }
        }
    }


@config_router.get("/config/table-data/batch")
async def get_config_table_data_batch(tables: str, limit: Optional[int] = None):
    """批量查询多个子表的数据"""
    cfg = load_config()
    table_list = [t.strip() for t in tables.split(",") if t.strip()]

    if not table_list:
        raise HTTPException(status_code=400, detail="tables 参数不能为空，例如 tables=a,b,c")

    results: List[dict] = []
    errors: dict[str, str] = {}

    for t in table_list:
        try:
            data = query_config_table_data(cfg, t, limit)
            results.append({"table": t, "rows": data})
        except HTTPException as e:
            errors[t] = str(e.detail)
        except Exception as e:
            errors[t] = str(e)

    return {
        "tables": table_list,
        "results": results,
        "errors": errors,
    }


@config_router.get("/db/status")
async def db_status(request: Request, format: str = None):
    """检查数据库连接和各表的数据情况 - 浏览器访问显示 HTML"""
    cfg = load_config()
    
    try:
        conn = get_tdengine_connection(cfg.database)
        
        tables_status = []
        for table_cfg in cfg.tables:
            try:
                cursor = conn.cursor()
                cursor.execute(f"SELECT COUNT(*) FROM {table_cfg.sub_table}")
                count = cursor.fetchone()[0]
                
                last_ts = None
                if count > 0:
                    cursor.execute(f"SELECT {table_cfg.timestamp_column} FROM {table_cfg.sub_table} ORDER BY {table_cfg.timestamp_column} DESC LIMIT 1")
                    last_ts = str(cursor.fetchone()[0])
                
                cursor.close()
                
                tables_status.append({
                    "table": table_cfg.sub_table,
                    "count": count,
                    "last_timestamp": last_ts,
                    "has_data": count > 0
                })
            except Exception as e:
                tables_status.append({
                    "table": table_cfg.sub_table,
                    "error": str(e)
                })
        
        conn.close()
        
        result = {
            "database_connected": True,
            "database": cfg.database.database_name,
            "host": f"{cfg.database.ip}:{cfg.database.port}",
            "tables": tables_status
        }
    except Exception as e:
        result = {
            "database_connected": False,
            "error": str(e)
        }
    
    # 如果是浏览器请求且未指定 JSON 格式，返回 HTML
    if format != "json" and is_browser_request(request):
        html_content = generate_db_status_html(result)
        return HTMLResponse(content=html_content)
    
    return result
