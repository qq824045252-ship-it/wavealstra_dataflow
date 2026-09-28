"""
FastAPI 主应用 - 模块化版本
"""
import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, HTMLResponse

# 导入路由
from api import (
    system_router,
    production_router,
    config_router,
    threshold_router,
    alert_router,
    reports_router,
    analytics_router,
    auth_router
)

# 导入服务
from services import (
    load_config, 
    init_alert_table, 
    start_alert_monitor, 
    stop_alert_monitor,
    start_report_scheduler,
    stop_report_scheduler
)
import api.production as production_api
from typing import Optional

# 配置日志 - 启用 DEBUG 级别以显示详细调试信息
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


async def _initialize_alert_table_in_background() -> None:
    """Initialize alert tables without blocking FastAPI startup."""
    try:
        initialized = await asyncio.to_thread(init_alert_table)
        if initialized:
            logger.info("Alert table initialization completed in background")
        else:
            logger.warning("Alert table initialization did not complete successfully; continuing startup")
    except Exception as exc:
        logger.exception("Background alert table initialization failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    logger.info("Initializing alert table...")
    app.state.alert_table_init_task = asyncio.create_task(_initialize_alert_table_in_background())
    
    logger.info("Starting background alert monitor...")
    start_alert_monitor()
    
    logger.info("Starting report scheduler...")
    start_report_scheduler()
    logger.info("Report scheduler started successfully!")
    
    # 注册动态路由
    register_dynamic_table_routes(app)
    
    yield
    
    # 关闭时
    logger.info("Shutting down background alert monitor...")
    stop_alert_monitor()
    
    logger.info("Shutting down report scheduler...")
    stop_report_scheduler()

    alert_task = getattr(app.state, "alert_table_init_task", None)
    if alert_task and not alert_task.done():
        alert_task.cancel()


# 创建 FastAPI 应用
app = FastAPI(title="Modbus Dashboard API", version="2.0.0", lifespan=lifespan)

# 添加 CORS 支持
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def aiops_slow_request_logger(request: Request, call_next):
    """慢请求结构化日志（默认 >1000ms），供 AI 运维分析；不记录健康检查噪音。"""
    path = request.url.path or ""
    if path in ("/health", "/favicon.ico", "/docs", "/openapi.json", "/redoc"):
        return await call_next(request)
    t0 = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = getattr(response, "status_code", 200) or 200
        return response
    finally:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if elapsed_ms >= 1000.0 or status_code >= 500:
            try:
                logger.info(
                    "[AIOPS] slow_request - %s",
                    {
                        "path": path[:200],
                        "method": request.method,
                        "status": status_code,
                        "latency_ms": round(elapsed_ms, 1),
                        "event": "slow_request" if elapsed_ms >= 1000.0 else "http_error",
                    },
                )
            except Exception:
                pass

# 注册路由
app.include_router(system_router)
app.include_router(production_router)
app.include_router(config_router)
app.include_router(threshold_router)
app.include_router(alert_router)
app.include_router(reports_router)
app.include_router(analytics_router)
app.include_router(auth_router)


# Favicon 路由 - 防止 404 错误日志
@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """返回空的 favicon，避免浏览器 404 错误"""
    return Response(content=b"", media_type="image/x-icon")


# 动态注册每个子表的便捷路由（例如: /api/production/data/cp5_1, /api/production/columns/cp5_1）
def register_dynamic_table_routes(application: FastAPI):
    try:
        cfg = load_config()
    except Exception:
        # 无法加载配置时跳过动态注册
        logger.warning("Could not load config, skipping dynamic route registration")
        return

    # 清除现有的映射路由（如果有的话）
    existing_routes = [route for route in application.routes 
                       if '/api/production/data/' in str(route) or '/api/production/columns/' in str(route)]
    for route in existing_routes:
        application.routes.remove(route)

    # 为所有配置的表注册路由
    for table in getattr(cfg, 'tables', []) or []:
        name = table.sub_table

        def make_data_handler(table_name: str):
            async def handler(limit: Optional[int] = None):
                cfg_inner = load_config()
                return production_api.query_config_table_data(cfg_inner, sub_table_name=table_name, limit=limit)
            handler.__name__ = f"get_production_data_{table_name}"
            return handler

        application.get(f"/api/production/data/{name}")(make_data_handler(name))

        def make_columns_handler(table_name: str):
            async def handler():
                # 直接调用生产线模块中已存在的列元数据函数
                return production_api.get_production_columns(cfg=load_config(), sub_table_name=table_name)
            handler.__name__ = f"get_production_columns_{table_name}"
            return handler

        application.get(f"/api/production/columns/{name}")(make_columns_handler(name))
    
    # 为映射中的产线名称注册路由
    for line_name, sub_table_name in getattr(cfg, 'line_to_sub_table_mapping', {}).items():
        # 确保子表配置存在
        table_exists = any(table.sub_table == sub_table_name for table in getattr(cfg, 'tables', []))
        if table_exists:
            def make_mapped_data_handler(mapped_name: str, actual_name: str):
                async def handler(limit: Optional[int] = None):
                    cfg_inner = load_config()
                    return production_api.query_config_table_data(cfg_inner, sub_table_name=actual_name, limit=limit)
                handler.__name__ = f"get_mapped_production_data_{mapped_name}"
                return handler

            application.get(f"/api/production/data/{line_name}")(make_mapped_data_handler(line_name, sub_table_name))

            def make_mapped_columns_handler(mapped_name: str, actual_name: str):
                async def handler():
                    return production_api.get_production_columns(cfg=load_config(), sub_table_name=actual_name)
                handler.__name__ = f"get_mapped_production_columns_{mapped_name}"
                return handler

            application.get(f"/api/production/columns/{line_name}")(make_mapped_columns_handler(line_name, sub_table_name))
    
    logger.info(f"Registered {len(getattr(cfg, 'tables', []))} table routes and {len(getattr(cfg, 'line_to_sub_table_mapping', {}))} mapped routes")


def generate_html_page(request: Request, cfg, base: str) -> str:
    """生成美观的 HTML 首页"""
    
    # 获取所有生产线子表
    production_tables = [table.sub_table for table in cfg.tables if table.super_table.startswith("template_56ab44e2")]
    merged_tables = [mt.name for mt in (cfg.merged_tables or [])]
    
    # 构建映射产线链接
    mapped_data_links = []
    for line_name, sub_table_name in getattr(cfg, 'line_to_sub_table_mapping', {}).items():
        table_exists = any(table.sub_table == sub_table_name for table in cfg.tables)
        if table_exists:
            mapped_data_links.append({
                "line_name": line_name,
                "sub_table": sub_table_name,
                "data_url": f"{base}/api/production/data?sub_table={line_name}",
                "columns_url": f"{base}/api/production/columns?sub_table={line_name}"
            })
    
    # 生成生产线数据表格行
    production_rows = ""
    for table in production_tables:
        production_rows += f'''
        <tr>
            <td><span class="badge badge-table">{table}</span></td>
            <td><a href="{base}/api/production/data?sub_table={table}" class="link" target="_blank">查看数据</a></td>
            <td><a href="{base}/api/production/columns?sub_table={table}" class="link" target="_blank">查看列信息</a></td>
        </tr>'''
    
    # 生成映射产线表格行
    mapped_rows = ""
    for link in mapped_data_links:
        mapped_rows += f'''
        <tr>
            <td><span class="badge badge-line">{link['line_name']}</span></td>
            <td><span class="badge badge-table">{link['sub_table']}</span></td>
            <td><a href="{link['data_url']}" class="link" target="_blank">查看数据</a></td>
        </tr>'''
    
    # 生成合并表表格行
    merged_rows = ""
    for name in merged_tables:
        merged_rows += f'''
        <tr>
            <td><span class="badge badge-merged">{name}</span></td>
            <td><a href="{base}/api/production/merged?name={name}" class="link" target="_blank">查看数据</a></td>
        </tr>'''
    
    # 如果没有数据，显示提示
    if not production_rows:
        production_rows = '<tr><td colspan="3" class="empty-msg">暂无生产线数据表</td></tr>'
    if not mapped_rows:
        mapped_rows = '<tr><td colspan="3" class="empty-msg">暂无映射产线</td></tr>'
    if not merged_rows:
        merged_rows = '<tr><td colspan="2" class="empty-msg">暂无合并表</td></tr>'
    
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Modbus Dashboard API</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
            color: #333;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        .header {{
            background: white;
            border-radius: 16px;
            padding: 40px;
            margin-bottom: 30px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
            text-align: center;
        }}
        .header h1 {{
            font-size: 2.5em;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 10px;
        }}
        .header .version {{
            display: inline-block;
            background: #f0f0f0;
            padding: 5px 15px;
            border-radius: 20px;
            font-size: 0.9em;
            color: #666;
            margin-bottom: 15px;
        }}
        .header p {{
            color: #666;
            font-size: 1.1em;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .stat-card {{
            background: white;
            border-radius: 12px;
            padding: 25px;
            text-align: center;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
            transition: transform 0.3s;
        }}
        .stat-card:hover {{ transform: translateY(-5px); }}
        .stat-card .number {{
            font-size: 2.5em;
            font-weight: bold;
            color: #667eea;
        }}
        .stat-card .label {{
            color: #888;
            margin-top: 5px;
        }}
        .card {{
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 30px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .card h2 {{
            font-size: 1.5em;
            margin-bottom: 20px;
            padding-bottom: 15px;
            border-bottom: 2px solid #f0f0f0;
            color: #333;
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
            background: #f8f9fa;
            font-weight: 600;
            color: #555;
        }}
        tr:hover {{ background: #f8f9fa; }}
        .badge {{
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 0.85em;
            font-weight: 500;
        }}
        .badge-table {{ background: #e3f2fd; color: #1976d2; }}
        .badge-line {{ background: #f3e5f5; color: #7b1fa2; }}
        .badge-merged {{ background: #e8f5e9; color: #388e3c; }}
        .link {{
            color: #667eea;
            text-decoration: none;
            font-weight: 500;
        }}
        .link:hover {{ text-decoration: underline; }}
        .btn {{
            display: inline-block;
            padding: 12px 30px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            text-decoration: none;
            border-radius: 25px;
            font-weight: 500;
            transition: transform 0.3s, box-shadow 0.3s;
        }}
        .btn:hover {{
            transform: translateY(-2px);
            box-shadow: 0 5px 20px rgba(102, 126, 234, 0.4);
        }}
        .api-section {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
        }}
        .api-category {{
            background: #f8f9fa;
            border-radius: 12px;
            padding: 20px;
        }}
        .api-category h3 {{
            color: #667eea;
            margin-bottom: 15px;
            font-size: 1.1em;
        }}
        .api-item {{
            background: white;
            padding: 12px;
            border-radius: 8px;
            margin-bottom: 10px;
            border-left: 3px solid #667eea;
        }}
        .api-item .method {{
            display: inline-block;
            padding: 2px 8px;
            background: #667eea;
            color: white;
            border-radius: 4px;
            font-size: 0.75em;
            margin-right: 8px;
        }}
        .api-item a {{
            color: #333;
            text-decoration: none;
            font-weight: 500;
        }}
        .api-item a:hover {{ color: #667eea; }}
        .api-item .desc {{
            font-size: 0.85em;
            color: #888;
            margin-top: 5px;
        }}
        .empty-msg {{
            color: #999;
            text-align: center;
            padding: 30px;
            font-style: italic;
        }}
        .footer {{
            text-align: center;
            padding: 20px;
            color: rgba(255,255,255,0.8);
        }}
        @media (max-width: 768px) {{
            .header h1 {{ font-size: 1.8em; }}
            .stats-grid {{ grid-template-columns: repeat(2, 1fr); }}
            .api-section {{ grid-template-columns: 1fr; }}
            th, td {{ padding: 8px 10px; font-size: 0.9em; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔧 Modbus Dashboard API</h1>
            <span class="version">v2.0.0</span>
            <p>实时数据监控接口服务</p>
            <br>
            <a href="{base}/docs" class="btn" target="_blank">📚 查看 API 文档</a>
        </div>
        
        <div class="stats-grid">
            <div class="stat-card">
                <div class="number">{len(production_tables)}</div>
                <div class="label">生产线子表</div>
            </div>
            <div class="stat-card">
                <div class="number">{len(mapped_data_links)}</div>
                <div class="label">映射产线</div>
            </div>
            <div class="stat-card">
                <div class="number">{len(merged_tables)}</div>
                <div class="label">合并表</div>
            </div>
            <div class="stat-card">
                <div class="number">{len(cfg.tables)}</div>
                <div class="label">总配置表</div>
            </div>
        </div>
        
        <div class="card">
            <h2>📊 生产线数据表</h2>
            <table>
                <thead>
                    <tr>
                        <th>表名</th>
                        <th>数据</th>
                        <th>列信息</th>
                    </tr>
                </thead>
                <tbody>{production_rows}</tbody>
            </table>
        </div>
        
        <div class="card">
            <h2>🔗 映射产线</h2>
            <table>
                <thead>
                    <tr>
                        <th>产线名称</th>
                        <th>子表</th>
                        <th>数据</th>
                    </tr>
                </thead>
                <tbody>{mapped_rows}</tbody>
            </table>
        </div>
        
        <div class="card">
            <h2>📑 合并表</h2>
            <table>
                <thead>
                    <tr>
                        <th>表名</th>
                        <th>数据</th>
                    </tr>
                </thead>
                <tbody>{merged_rows}</tbody>
            </table>
        </div>
        
        <div class="card">
            <h2>🔌 API 接口列表</h2>
            <div class="api-section">
                <div class="api-category">
                    <h3>⚙️ 配置信息</h3>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/config/info" target="_blank">/api/config/info</a>
                        <div class="desc">获取所有数据库配置信息</div>
                    </div>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/db/status" target="_blank">/api/db/status</a>
                        <div class="desc">检查数据库连接状态</div>
                    </div>
                </div>
                
                <div class="api-category">
                    <h3>📈 系统监控</h3>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/metrics/system" target="_blank">/api/metrics/system</a>
                        <div class="desc">CPU、内存、磁盘等系统性能</div>
                    </div>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/metrics/modbus" target="_blank">/api/metrics/modbus</a>
                        <div class="desc">Modbus数据采集状态</div>
                    </div>
                </div>
                
                <div class="api-category">
                    <h3>🏭 生产线数据</h3>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/production/tables" target="_blank">/api/production/tables</a>
                        <div class="desc">获取所有生产线子表配置</div>
                    </div>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/routes" target="_blank">/api/routes</a>
                        <div class="desc">列出所有API端点</div>
                    </div>
                </div>
                
                <div class="api-category">
                    <h3>🚨 告警中心</h3>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <a href="{base}/api/alerts/list" target="_blank">/api/alerts/list</a>
                        <div class="desc">获取所有告警记录</div>
                    </div>
                    <div class="api-item">
                        <span class="method">POST</span>
                        <span>/api/alerts/create</span>
                        <div class="desc">手动创建告警记录</div>
                    </div>
                </div>
                
                <div class="api-category">
                    <h3>⚡ 阈值配置</h3>
                    <div class="api-item">
                        <span class="method">GET</span>
                        <span>/api/threshold/config/&#123;device&#125;</span>
                        <div class="desc">获取设备阈值配置</div>
                    </div>
                    <div class="api-item">
                        <span class="method">POST</span>
                        <span>/api/threshold/config/&#123;device&#125;</span>
                        <div class="desc">保存设备阈值配置</div>
                    </div>
                </div>
            </div>
        </div>
        
        <div class="footer">
            <p>Modbus Dashboard API v2.0.0 | 实时数据监控服务</p>
        </div>
    </div>
</body>
</html>'''


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """API 首页 - 显示所有可用的数据接口（HTML页面）"""
    cfg = load_config()
    base = str(request.base_url).rstrip("/")
    html_content = generate_html_page(request, cfg, base)
    return HTMLResponse(content=html_content)


@app.get("/health")
async def health():
    """健康检查（含 DB 粗探，供运维宠物 / AI 分析）。"""
    payload = {
        "status": "ok",
        "service": "fastapi",
        "ts": time.time(),
        "db_ok": None,
        "db_error": None,
    }
    try:
        from services.config import load_config as _load_cfg
        from services.database import get_tdengine_connection

        cfg = _load_cfg()
        db_cfg = getattr(cfg, "database", cfg)
        conn = None
        try:
            conn = get_tdengine_connection(db_cfg)
            cur = conn.cursor()
            cur.execute("SHOW DATABASES")
            cur.fetchall()
            cur.close()
            payload["db_ok"] = True
        except Exception as db_exc:  # noqa: BLE001
            payload["db_ok"] = False
            payload["db_error"] = str(db_exc)[:200]
            payload["status"] = "degraded"
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    except Exception as exc:  # noqa: BLE001
        payload["db_ok"] = False
        payload["db_error"] = str(exc)[:200]
        payload["status"] = "degraded"
    return payload


def generate_routes_html(data: dict, title: str) -> str:
    """生成路由列表的 HTML 页面"""
    routes = data.get("routes", [])
    total = data.get("total", 0)
    base_url = data.get("base_url", "")
    
    # 按类别分组
    categories = {}
    for route in routes:
        path = route.get("path", "")
        parts = path.strip("/").split("/")
        category = parts[1] if len(parts) > 1 else "other"
        
        if category not in categories:
            categories[category] = []
        categories[category].append(route)
    
    # 生成分类卡片
    cards = ""
    for category, cat_routes in sorted(categories.items()):
        routes_html = ""
        for route in cat_routes:
            methods = route.get("methods", ["GET"])
            method = methods[0] if methods else "GET"
            method_class = method.lower()
            path = route.get("path", "")
            url = route.get("url", "")
            name = route.get("name", "")
            summary = route.get("summary", "")
            
            routes_html += f'''
            <div class="route-item">
                <div class="route-header">
                    <span class="method-badge method-{method_class}">{method}</span>
                    <code class="route-path">{path}</code>
                </div>
                <div class="route-meta">
                    <span class="route-name">{name}</span>
                    {f'<span class="route-summary">{summary}</span>' if summary else ''}
                </div>
                <a href="{url}" class="route-link" target="_blank">测试接口 →</a>
            </div>'''
        
        category_icon = {
            "api": "🔌",
            "production": "🏭",
            "alerts": "🚨",
            "metrics": "📊",
            "config": "⚙️",
            "system": "🖥️",
            "auth": "🔐",
            "threshold": "⚡",
            "reports": "📄",
            "analytics": "📈"
        }.get(category, "📁")
        
        cards += f'''
        <div class="category-card">
            <h3>{category_icon} {category.upper()}</h3>
            <div class="routes-list">
                {routes_html}
            </div>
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
        .routes-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(400px, 1fr));
            gap: 20px;
        }}
        .category-card {{
            background: white;
            border-radius: 16px;
            padding: 25px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }}
        .category-card h3 {{
            color: #667eea;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
            font-size: 1.1em;
        }}
        .route-item {{
            background: #f8f9fa;
            border-radius: 10px;
            padding: 15px;
            margin-bottom: 12px;
            border-left: 3px solid #667eea;
            transition: transform 0.2s;
        }}
        .route-item:hover {{ transform: translateX(5px); }}
        .route-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 8px;
        }}
        .method-badge {{
            display: inline-block;
            padding: 3px 10px;
            border-radius: 4px;
            font-size: 0.75em;
            font-weight: 600;
            color: white;
        }}
        .method-get {{ background: #4caf50; }}
        .method-post {{ background: #2196f3; }}
        .method-put {{ background: #ff9800; }}
        .method-delete {{ background: #f44336; }}
        .method-patch {{ background: #9c27b0; }}
        .route-path {{
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
            color: #333;
            background: #e3f2fd;
            padding: 2px 8px;
            border-radius: 4px;
        }}
        .route-meta {{
            font-size: 0.85em;
            color: #666;
            margin-bottom: 8px;
        }}
        .route-name {{
            font-weight: 500;
            color: #333;
        }}
        .route-summary {{
            color: #888;
            margin-left: 8px;
        }}
        .route-link {{
            display: inline-block;
            color: #667eea;
            text-decoration: none;
            font-size: 0.85em;
            font-weight: 500;
        }}
        .route-link:hover {{ text-decoration: underline; }}
        .back-link {{
            display: inline-block;
            margin-top: 20px;
            color: white;
            text-decoration: none;
            background: rgba(255,255,255,0.2);
            padding: 10px 20px;
            border-radius: 25px;
        }}
        .back-link:hover {{ background: rgba(255,255,255,0.3); }}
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
            .header {{ padding: 20px; }}
            .routes-grid {{ grid-template-columns: 1fr; }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔌 API 路由列表</h1>
            <div class="meta">共 {total} 个端点 | 基础URL: {base_url}</div>
            <a href="?format=json" class="json-link">查看 JSON</a>
        </div>
        <div class="routes-grid">
            {cards}
        </div>
        <a href="/" class="back-link">← 返回首页</a>
    </div>
</body>
</html>'''


def is_browser_request(request: Request) -> bool:
    """检查请求是否来自浏览器"""
    accept = request.headers.get("accept", "")
    user_agent = request.headers.get("user-agent", "").lower()
    return "text/html" in accept or "mozilla" in user_agent or "chrome" in user_agent or "safari" in user_agent


@app.get("/api/routes")
async def list_routes(request: Request, format: str = None):
    """自动列出所有API端点 - 浏览器访问显示 HTML"""
    base = str(request.base_url).rstrip("/")
    routes = []
    
    for route in app.routes:
        if hasattr(route, 'path') and hasattr(route, 'methods'):
            # 排除内部路由和文档路由
            if route.path.startswith("/openapi") or route.path in ("/", "/docs", "/redoc"):
                continue
            
            methods = [m for m in route.methods if m not in ("HEAD", "OPTIONS")]
            if methods:
                routes.append({
                    "path": route.path,
                    "methods": methods,
                    "url": f"{base}{route.path}",
                    "name": route.name,
                    "summary": getattr(route, 'summary', '') or ''
                })
    
    # 按路径排序
    routes.sort(key=lambda x: x['path'])
    
    result = {
        "total": len(routes),
        "base_url": base,
        "routes": routes
    }
    
    # 如果是浏览器请求且未指定 JSON 格式，返回 HTML
    if format != "json" and is_browser_request(request):
        html_content = generate_routes_html(result, "API 路由列表")
        return HTMLResponse(content=html_content)
    
    return result


@app.get("/api/data-endpoints")
async def get_data_endpoints(request: Request):
    """
    根据 db_query_config.json 自动生成所有数据表的 API 链接
    供前端网页动态读取和调用
    """
    import datetime
    cfg = load_config()
    base = str(request.base_url).rstrip("/")

    endpoints = {
        "message": "自动生成的数据 API 端点列表",
        "base_url": base,
        "generated_at": datetime.datetime.now().isoformat(),
        "database": {
            "ip": cfg.database.ip,
            "port": cfg.database.port
        },
        "tables": [],
        "merged_tables": [],
        "quick_access": {}
    }

    # 按超级表分组
    super_table_groups = {}

    # 处理普通表
    for table in cfg.tables:
        table_info = {
            "name": table.sub_table,
            "super_table": table.super_table,
            "database": table.database_name,
            "type": getattr(table, 'type', 'normal'),
            "timestamp_column": table.timestamp_column,
            "default_limit": table.limit,
            "columns": {
                "total": len(table.columns),
                "visible": len([c for c in table.columns if c.get('visible')]),
                "list": [
                    {
                        "name": col.get('name'),
                        "display_name": col.get('custom_name') or col.get('name'),
                        "visible": col.get('visible')
                    }
                    for col in table.columns
                ]
            },
            "api": {
                "data": f"{base}/api/config/table-data?table={table.sub_table}",
                "data_with_limit": f"{base}/api/config/table-data?table={table.sub_table}&limit=50",
                "columns": f"{base}/api/production/columns?sub_table={table.sub_table}"
            }
        }

        endpoints["tables"].append(table_info)

        # 分组
        st = table.super_table
        if st not in super_table_groups:
            super_table_groups[st] = []
        super_table_groups[st].append(table.sub_table)

    # 处理合并表
    if cfg.merged_tables:
        for mt in cfg.merged_tables:
            merged_info = {
                "name": mt.name,
                "database": mt.database_name,
                "type": "merged",
                "sub_tables": mt.sub_tables,
                "sub_tables_count": len(mt.sub_tables),
                "timestamp_column": mt.timestamp_column,
                "default_limit": mt.limit,
                "columns": {
                    "total": len(mt.columns),
                    "visible": len([c for c in mt.columns if c.get('visible')]),
                },
                "api": {
                    "data": f"{base}/api/production/merged?name={mt.name}",
                    "data_with_limit": f"{base}/api/production/merged?name={mt.name}&limit=50"
                }
            }
            endpoints["merged_tables"].append(merged_info)
    
    # 快速访问链接 - 按超级表分组
    endpoints["quick_access"] = {
        "by_super_table": {
            st: {
                "count": len(super_table_groups[st]),
                "tables": [
                    {
                        "name": t,
                        "url": f"{base}/api/config/table-data?table={t}"
                    }
                    for t in super_table_groups[st]
                ]
            }
            for st in super_table_groups.keys()
        },
        "system_apis": {
            "system_metrics": f"{base}/api/metrics/system",
            "modbus_metrics": f"{base}/api/metrics/modbus",
            "alerts": f"{base}/api/alerts",
            "config_info": f"{base}/api/config/info",
            "all_routes": f"{base}/api/routes"
        }
    }
    
    # 统计信息
    endpoints["statistics"] = {
        "total_tables": len(cfg.tables),
        "total_merged_tables": len(cfg.merged_tables) if cfg.merged_tables else 0,
        "super_table_groups": len(super_table_groups),
        "production_tables": len([t for t in cfg.tables if t.super_table.startswith("template_56ab44e2")])
    }
    
    return endpoints


if __name__ == "__main__":
    import uvicorn

    # 从配置文件读取 API 服务器地址
    try:
        cfg = load_config()
        api_config = cfg.api_server

        host = api_config.ip
        port = api_config.port

        logger.info(f"Loading API server config from db_query_config.json")
        logger.info(f"Starting FastAPI server on {host}:{port}")
        logger.info(f"Access URLs:")
        logger.info(f"  - Local:   http://127.0.0.1:{port}")
        logger.info(f"  - Network: http://{host}:{port}")
        logger.info(f"  - Docs:    http://127.0.0.1:{port}/docs")

    except Exception as e:
        logger.warning(f"Failed to load API config from db_query_config.json: {e}")
        logger.info("Using default configuration: 0.0.0.0:8000")
        host = "0.0.0.0"
        port = 8000

    # 启动服务器 - 启用 DEBUG 日志级别
    uvicorn.run(
        "run_fastapi:app",
        host=host,
        port=port,
        reload=False,
        log_level="debug",
        access_log=True
    )
