# Fastapi：Modbus Dashboard API 维护手册

本文档的目标不是宣传功能，而是让 AI 或开发者在修改 bug、增减功能、排查运行问题时，能快速判断应该看哪个文件、改哪个函数、注意哪些约束。

## 1. 这个目录实际做什么

`Fastapi/` 是 Modbus 数据看板的后端与配置工具目录，主要负责从 TDengine 查询生产数据，向前端提供 API，管理阈值告警，生成 CSV/PDF 报表，并提供 PyQt6 图形配置工具。

当前目录同时包含几类能力：

- **API 服务**：`run_fastapi.py`，FastAPI 主应用，注册路由、启动生命周期任务、动态注册生产表快捷接口。
- **服务层**：`services/`，负责配置加载、数据库连接、告警监控、报表调度、阈值工具、PDF 导出。
- **API 路由层**：`api/`，按系统、生产数据、配置、阈值、告警、报表、分析、认证拆分接口。
- **数据模型**：`models/`，定义 Pydantic 配置模型、生产数据模型、告警模型、系统模型。
- **GUI 配置工具**：`fastapi_gui.py`、`config_tool/`、`report_config_tool/`，用于编辑数据库查询配置、报表配置、阈值配置和启动/停止 API 服务。
- **配置与输出**：`db_query_config.json`、`report_config.json`、`threshold_configs/`、`reports/`、`reports1/`。

## 2. 文件地图

| 文件/目录 | 真实职责 | 修改建议 |
|---|---|---|
| `run_fastapi.py` | FastAPI 主入口。创建 `app`，注册路由，启动告警监控和报表调度，动态注册生产表路由。 | 改服务启动、生命周期、首页、动态路由时看这里。 |
| `api/__init__.py` | 创建并导出各模块 `APIRouter`。 | 新增 API 模块时需要在这里注册。 |
| `api/production.py` | 生产数据查询、列信息、表列表、合并表查询。 | 改生产数据接口、字段展示、查询 SQL 时优先看这里。 |
| `api/config.py` | 配置查询、表数据通用接口、数据库状态检查、应用配置公开接口。 | 改配置接口或前端读取配置逻辑时看这里。 |
| `api/threshold.py` | 阈值配置读写接口。 | 改阈值 JSON 保存格式时看这里和 `models/config.py`。 |
| `api/alerts.py` | 告警中心接口。 | 改告警查询、已读、统计、清理逻辑时看这里。 |
| `api/reports.py` | 报表导出、任务状态、下载、删除、手动生成日报/周报/月报/年报。 | 改报表 API、异步导出、下载行为时看这里。 |
| `api/analytics.py` | 统计分析导出接口，包含同步/后台导出任务。 | 改统计导出或大数据量导出时看这里。 |
| `api/auth.py` | 登录、刷新 token、退出、权限码、用户信息。 | 改认证逻辑、JWT、Cookie 行为时看这里。 |
| `api/system.py` | 服务器信息、系统指标、Modbus 监控指标、缓存清理。 | 改监控页面、Prometheus/HTML 指标时看这里。 |
| `services/config.py` | 应用配置路径、默认配置、加载配置、配置变更后缓存失效。 | 改配置文件位置、默认配置、打包路径兼容时看这里。 |
| `services/database.py` | TDengine 连接。`6030` 走原生驱动，其他端口走 REST。 | 改数据库连接方式、超时、账号密码、错误提示时看这里。 |
| `services/alert_monitor.py` | 后台告警监控线程、告警表初始化、阈值配置读取、失败告警重试。 | 改告警判断、告警写入、后台轮询频率时看这里。 |
| `services/report_scheduler.py` | 报表调度器。读取 `report_config.json`，定时/手动生成 CSV/PDF。 | 改日报/周报/月报/年报生成规则、调度任务、输出目录时看这里。 |
| `services/production_pdf.py` | 生产报表 PDF 导出实现。 | 改 PDF 样式、字体、分页、表格渲染时看这里。 |
| `services/threshold_utils.py` | 阈值告警等级计算工具。 | 改固定阈值/动态阈值/零值保护规则时看这里。 |
| `models/config.py` | 配置模型：API、数据库、表、合并表、阈值配置。 | 改配置字段、默认值、校验时必须同步这里。 |
| `fastapi_gui.py` | 统一 PyQt6 配置工具。包含数据库配置、报表配置、阈值配置、数据配置和 API 子进程管理。 | 改 GUI 主工具、按钮、配置保存、API 启停时看这里。 |
| `fastapi_process.py` | GUI 启动/管理 FastAPI 子进程相关逻辑。 | 改 GUI 拉起 API 服务、进程检测、停止逻辑时看这里。 |
| `config_tool/` | 数据库查询配置工具模块化代码。 | 改 DB 查询配置 GUI 时看这里。 |
| `report_config_tool/` | 报表配置工具模块化代码和对话框。 | 改报表配置 GUI、预览、手动生成对话框时看这里。 |
| `db_query_config.json` | API 查询配置。包含 API 地址、TDengine 地址、表配置、字段可见性、产线映射。 | 改生产表、字段名、显示名、查询限制、产线映射时改这里或通过 GUI 保存。 |
| `report_config.json` | 报表配置。包含输出目录、启用 CSV/PDF、产线、报表列、页面配置。 | 改报表输出、列顺序、日报/周报/月报/年报配置时改这里或通过 GUI 保存。 |
| `threshold_configs/` | 每个设备/产线的阈值配置 JSON。 | 改告警阈值时看这里。 |
| `reports/` / `reports1/` | 生成的报表输出目录。 | 不要把它们当成源代码。 |

## 3. 依赖与运行环境

项目根目录 `pyproject.toml` 声明：

- **Python**：`>=3.10`
- **API 依赖**：`fastapi`、`uvicorn[standard]`、`starlette`、`pydantic`
- **数据库依赖**：`taospy`
- **数据处理依赖**：`pandas`、`numpy`、`openpyxl`
- **报表依赖**：`apscheduler`、`reportlab`、`fpdf2`、`pillow`
- **认证依赖**：`pyjwt`
- **GUI 依赖**：`pyqt6`
- **监控/系统依赖**：`prometheus-client`、`psutil`
- **打包依赖**：`pyinstaller`

在 Windows 当前环境中，不要假设裸 `python` 命令可用；优先从项目根目录使用：

```powershell
uv run python Fastapi/run_fastapi.py
uv run python Fastapi/fastapi_gui.py
```

## 4. 快速运行

从项目根目录 `c:\Users/user\Desktop\modbus_project` 执行：

```powershell
uv sync
uv run python Fastapi/run_fastapi.py
```

服务启动时会读取 `Fastapi/db_query_config.json` 中的 `api_server.ip` 和 `api_server.port`。

当前配置示例：

```json
{
  "api_server": {
    "ip": "127.0.0.1",
    "port": 8000
  },
  "database": {
    "ip": "192.0.2.206",
    "port": 6030
  }
}
```

GUI 配置工具：

```powershell
uv run python Fastapi/fastapi_gui.py
```

启动后常用访问地址：

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/docs
```

## 5. 配置文件格式

### 5.1 `db_query_config.json`

入口字段主要包括：

| 字段 | 类型 | 代码位置 | 说明 |
|---|---:|---|---|
| `api_server` | object | `models.config.ApiServerConfig` | API 绑定地址和端口。 |
| `database` | object | `models.config.DatabaseConfig` | TDengine 地址、端口和数据库名。 |
| `tables` | array | `models.config.TableConfig` | 普通子表查询配置。 |
| `merged_tables` | array | `models.config.MergedTableConfig` | 合并表查询配置。 |
| `line_to_sub_table_mapping` | object | `run_fastapi.register_dynamic_table_routes` / `api.production` | 前端产线名到 TDengine 子表名的映射。 |

最小示例：

```json
{
  "api_server": {
    "ip": "127.0.0.1",
    "port": 8000
  },
  "database": {
    "ip": "192.0.2.206",
    "port": 6030,
    "database_name": "modbusdb"
  },
  "tables": [],
  "merged_tables": [],
  "line_to_sub_table_mapping": {}
}
```

### 5.2 `tables` 单表字段

| 字段 | 类型 | 代码位置 | 说明 |
|---|---:|---|---|
| `database_name` | string | `TableConfig` | TDengine 数据库名。 |
| `super_table` | string | `TableConfig` | 超级表名。 |
| `sub_table` | string | `TableConfig` | 子表名，常用于接口查询参数。 |
| `timestamp_column` | string | `TableConfig` | 时间列名，通常是 `ts`。 |
| `limit` | int | `TableConfig` | 默认查询条数限制。 |
| `columns` | array | `TableConfig` | 字段配置，包含 `name`、`visible`、`custom_name` 等。 |
| `type` | string | `TableConfig` | 默认 `normal`。 |

### 5.3 `report_config.json`

入口字段主要包括：

| 字段 | 类型 | 代码位置 | 说明 |
|---|---:|---|---|
| `version` | string | `ReportScheduler._load_config` | 报表配置版本。 |
| `updated_at` | string | GUI/配置工具 | 配置更新时间。 |
| `basic.output_dirs` | array | `ReportScheduler` | 报表输出目录，支持多个目录。 |
| `basic.enable_csv` | bool | `ReportScheduler` | 是否生成 CSV。 |
| `basic.enable_pdf` | bool | `ReportScheduler` | 是否生成 PDF。 |
| `production_lines` | array | `ReportScheduler` | 启用报表的产线子表名。 |
| `report_contents` | object | `ReportScheduler` | 每个产线的 CSV/PDF 页面、列、计算项配置。 |

当前配置中常见产线：

- `cp3`
- `cp5_1`
- `cp5_2`
- `cp5_3`
- `pbp`
- `ssp1`
- `ssp2`
- `thf`

### 5.4 阈值配置

阈值配置文件位于：

```text
Fastapi/threshold_configs/{device_id}_threshold.json
```

模型位置：`models/config.py` 的 `ThresholdConfig`。

关键字段：

| 字段 | 类型 | 说明 |
|---|---:|---|
| `field` | string | 字段名。 |
| `name` | string | 显示名称。 |
| `warningMin` / `warningMax` | number/null | 固定阈值警告范围。 |
| `criticalMin` / `criticalMax` | number/null | 固定阈值严重范围。 |
| `thresholdMode` | string | `fixed` 或 `dynamic`。 |
| `refField` | string/null | 动态阈值基准字段。 |
| `warningOffsetMin` / `warningOffsetMax` | number/null | 动态阈值警告偏移。 |
| `criticalOffsetMin` / `criticalOffsetMax` | number/null | 动态阈值严重偏移。 |
| `zeroGuardAbs` | number/null | 零值保护绝对阈值。 |
| `enabled` | bool | 是否启用。 |

## 6. 核心运行流程

API 服务入口：

```text
run_fastapi.py
├─ 创建 FastAPI(app)
├─ 添加 CORS 中间件
├─ include_router 注册静态路由
├─ lifespan 启动生命周期
│  ├─ 后台初始化告警表 init_alert_table
│  ├─ 启动后台告警监控 start_alert_monitor
│  ├─ 启动报表调度 start_report_scheduler
│  └─ 注册动态生产表路由 register_dynamic_table_routes
└─ uvicorn.run("run_fastapi:app", host, port)
```

关闭流程：

```text
lifespan shutdown
├─ stop_alert_monitor()
├─ stop_report_scheduler()
└─ 取消 alert_table_init_task
```

动态路由规则：

```text
对 db_query_config.json 中每个 tables[].sub_table 注册：
/api/production/data/{sub_table}
/api/production/columns/{sub_table}

对 line_to_sub_table_mapping 中每个产线名注册：
/api/production/data/{line_name}
/api/production/columns/{line_name}
```

## 7. API 路由概览

| 模块 | 路由前缀 | 代表接口 | 职责 |
|---|---|---|---|
| `api.system` | `/api` | `/server-info`、`/metrics/system`、`/metrics/modbus`、`/cache/invalidate` | 系统信息和监控。 |
| `api.production` | `/api/production` | `/data`、`/columns`、`/tables` | 生产数据查询。 |
| `api.config` | `/api` | `/config/info`、`/config/tables`、`/config/table-data`、`/db/status` | 配置与数据库状态。 |
| `api.threshold` | `/api/threshold` | `/config/{device_id}` | 阈值配置读写。 |
| `api.alerts` | `/api/alerts` | 告警查询、已读、统计相关接口 | 告警中心。 |
| `api.reports` | `/api/reports` | `/export`、`/list`、`/download/...`、`/generate/daily` | 报表导出和生成。 |
| `api.analytics` | `/api/analytics` | `/statistics-export`、`/statistics-export/background` | 统计分析导出。 |
| `api.auth` | `/api` | `/auth/login`、`/auth/refresh`、`/auth/logout`、`/user/info` | 认证和用户信息。 |

## 8. 数据库连接规则

定义位置：`services/database.py`。

连接逻辑：

| 端口 | 驱动 | 说明 |
|---:|---|---|
| `6030` | `taos` / `TaosConnection` | TDengine 原生连接。 |
| 其他端口 | `taosrest` | REST 连接，URL 形如 `http://ip:port`。 |

连接前会先通过 `_check_tcp_reachable(host, port, timeout=3.0)` 探测端口，避免底层驱动长时间阻塞。

默认账号密码在 `services/database.py` 中：

```text
user = root
password = CHANGE_ME
```

如果要改数据库认证，不要只改 GUI 或 JSON，也要检查 `get_tdengine_connection`。

## 9. 告警链路

后台告警入口：`services/alert_monitor.py`。

启动链路：

```text
run_fastapi.lifespan
├─ init_alert_table()
└─ start_alert_monitor()
   └─ background_alert_monitor()
      ├─ load_config()
      ├─ get_production_lines()
      ├─ check_line_alerts_sync(line, cfg)
      ├─ 失败告警缓存重试
      └─ 定期 invalidate_table_cache()
```

告警表初始化会创建：

```text
alerts
alert_read_archive
```

常见修改点：

- **阈值文件读取**：`load_threshold_config_sync`、`load_threshold_config_bundle_sync`
- **告警等级计算**：`services/threshold_utils.py`
- **后台轮询频率**：`MONITOR_INTERVAL_SECONDS`
- **失败告警重试**：`failed_alerts_cache` 和 `_retry_failed_alerts`
- **表存在性缓存**：`invalidate_table_cache`

## 10. 报表链路

报表调度入口：`services/report_scheduler.py`。

启动链路：

```text
run_fastapi.lifespan
└─ start_report_scheduler()
   ├─ get_scheduler()
   ├─ ReportScheduler()
   │  ├─ 读取 report_config.json
   │  ├─ 创建 Fastapi/reports 输出目录
   │  └─ 创建 BackgroundScheduler(timezone='Asia/Shanghai')
   ├─ reload_config(rebuild_jobs=True)
   ├─ 每 30 秒执行 sync_config_if_changed
   └─ scheduler.start()
```

手动生成接口：

| 接口 | 代码位置 | 说明 |
|---|---|---|
| `POST /api/reports/generate/daily` | `api/reports.py` | 立即生成日报表。 |
| `POST /api/reports/generate/weekly` | `api/reports.py` | 立即生成周报表。 |
| `POST /api/reports/generate/monthly` | `api/reports.py` | 立即生成月报表。 |
| `POST /api/reports/generate/yearly` | `api/reports.py` | 立即生成年报表。 |
| `POST /api/reports/export` | `api/reports.py` | 按时间范围导出 CSV/PDF。 |

调度器核心方法：

| 方法 | 说明 |
|---|---|
| `generate_daily_report` | 生成日报表。 |
| `generate_weekly_report` | 生成周报表。 |
| `generate_monthly_report` | 生成月报表。 |
| `generate_yearly_report` | 生成年报表。 |
| `generate_custom_report` | 按自定义时间范围生成报表。 |
| `sync_config_if_changed` | 检测 `report_config.json` 变更并重建任务。 |
| `reload_config` | 重新加载报表配置。 |

PDF 生成同时涉及：

- `services/report_scheduler.py`
- `services/production_pdf.py`
- `PDF_DEFECT_COUNT_RULE.md`
- `PDF_HARDCODED_REFERENCE.md`
- `MONTHLY_YEARLY_NO_DETAIL.md`
- `WEEKLY_REPORT_UPDATE.md`

## 11. GUI 与 API 的关系

`fastapi_gui.py` 是统一配置工具，不是 API 服务本身。

主要类：

| 类 | 职责 |
|---|---|
| `UnifiedConfigTool` | 主窗口。 |
| `DBQueryTab` | 数据库查询配置，包含 API 子进程启动/停止。 |
| `ReportConfigTab` | 报表配置。 |
| `ThresholdConfigTab` | 阈值配置。 |
| `DataConfigTab` | 产线字段小数位等数据配置。 |
| `FastAPISignals` | 线程安全 GUI 信号。 |
| `FastAPIStopWorker` | 停止 FastAPI 子进程的后台线程。 |

GUI 配置修改通常最终落到这些文件：

- `db_query_config.json`
- `report_config.json`
- `threshold_configs/*.json`
- `data_analysis_config.json`

重要差异：

- **API 服务**：运行时读取 JSON 配置，并启动后台告警与报表调度。
- **GUI 工具**：用于编辑配置和管理 API 子进程。不要把 GUI 状态当成 API 的唯一真实状态。

## 12. 常见修改任务应该改哪里

### 12.1 新增一个 API 模块

必须同步修改：

1. 新建或修改 `api/xxx.py`。
2. 在 `api/__init__.py` 中创建/导入 router。
3. 在 `run_fastapi.py` 中 `app.include_router(...)`。
4. 如需前端调用，确认前端路径与认证要求。

### 12.2 新增或修改生产数据字段

优先修改：

- `db_query_config.json` 的 `tables[].columns`
- `api/production.py` 的查询和展示逻辑
- `api/config.py` 的通用表数据接口
- `report_config.json` 中对应产线的 `report_contents`

同时检查：

- 字段是否真实存在于 TDengine 子表。
- `visible` 和 `custom_name` 是否符合前端展示。
- PDF/CSV 是否也需要新增字段。

### 12.3 改数据库连接

优先修改：

- `db_query_config.json` 的 `database.ip`、`database.port`、`database_name`
- `services/database.py` 的 `get_tdengine_connection`

注意：

- `6030` 默认走原生 TDengine 驱动。
- 其他端口默认走 REST。
- 如果只是本地排查，先确认端口可达，不要直接改大量业务代码。

### 12.4 改阈值告警规则

优先修改：

- `models/config.py` 的 `ThresholdConfig`
- `services/threshold_utils.py`
- `services/alert_monitor.py`
- `api/threshold.py`
- `threshold_configs/*.json`

如果新增字段，必须确认 GUI 的 `ThresholdConfigTab` 是否需要同步展示和保存。

### 12.5 改报表生成规则

优先修改：

- `services/report_scheduler.py`
- `services/production_pdf.py`
- `api/reports.py`
- `report_config.json`
- `report_config_tool/`

按影响范围选择验证：

- CSV 导出问题：先看 `api/reports.py` 和 `ReportScheduler` 的 CSV 生成方法。
- PDF 样式问题：先看 `production_pdf.py` 和 `report_scheduler.py` 中 PDF 相关方法。
- 定时报表问题：先看 `start_report_scheduler`、`sync_config_if_changed`、任务 ID。
- 多目录输出问题：先看 `report_config.json` 的 `basic.output_dirs` 和调度器输出目录处理。

### 12.6 改 GUI 启停 FastAPI

重点看：

- `fastapi_gui.py` 的 `DBQueryTab`
- `fastapi_process.py`
- `FastAPIStopWorker`
- `FastAPISignals`

不要只改按钮文字，还要确认子进程是否真正启动、停止，以及端口是否释放。

## 13. 常见故障与定位

### 13.1 API 启动失败

常见原因：

- `db_query_config.json` 不是合法 JSON。
- `api_server.ip` 不是本机可绑定地址。
- 端口已被占用。
- 依赖未安装。
- 导入某个路由或服务时报错。

定位文件：

- `run_fastapi.py`
- `services/config.py`
- `api/__init__.py`

最小验证命令：

```powershell
uv run python Fastapi/run_fastapi.py
```

### 13.2 数据库连接失败

常见原因：

- TDengine 服务未启动。
- `database.ip` 或 `database.port` 错误。
- `6030` 原生端口和 `6041` REST 端口混用。
- `taospy` 不可用或版本不兼容。
- 防火墙或网络不可达。

定位文件：

- `services/database.py`
- `api/config.py` 的 `/api/db/status`
- `db_query_config.json`

优先看错误信息中的：

- `TDengine 地址不可达`
- `taos library not installed`
- `taosrest library not installed`
- `Failed to connect to TDengine`

### 13.3 生产数据接口没有数据

检查顺序：

1. `db_query_config.json` 中是否配置了目标 `sub_table`。
2. TDengine 中该子表是否存在。
3. `columns` 中字段名是否真实存在。
4. `limit` 是否过小或查询排序不符合预期。
5. 访问的是 `/api/production/data?sub_table=xxx` 还是动态路由 `/api/production/data/xxx`。
6. 如果用中文产线名，检查 `line_to_sub_table_mapping`。

定位文件：

- `api/production.py`
- `api/config.py`
- `db_query_config.json`

### 13.4 修改配置后没有生效

先区分配置类型：

- **数据库查询配置**：`db_query_config.json` 通常每次接口调用会重新 `load_config()`，但动态路由只在启动时注册。
- **报表配置**：`ReportScheduler` 每 30 秒通过 `sync_config_if_changed` 检测变更。
- **阈值配置**：后台告警循环会读取阈值配置，但仍需确认缓存和轮询间隔。
- **GUI 配置**：保存 JSON 后，运行中的 API 子进程不一定自动重建动态路由。

如果新增了 `tables[].sub_table` 或 `line_to_sub_table_mapping`，建议重启 API 服务。

### 13.5 报表没有生成或输出目录不对

检查顺序：

1. `report_config.json` 是否合法。
2. `basic.enable_csv` / `basic.enable_pdf` 是否启用。
3. `production_lines` 是否包含目标产线。
4. `report_contents` 中目标产线是否有对应 `csv` 或 `pdf` 配置。
5. `basic.output_dirs` 路径是否存在或可创建。
6. TDengine 是否能查询到时间范围内的数据。

定位文件：

- `services/report_scheduler.py`
- `api/reports.py`
- `report_config.json`
- `reports/`、`reports1/`

### 13.6 告警没有产生

检查顺序：

1. API 生命周期是否启动了 `start_alert_monitor()`。
2. `threshold_configs/{device_id}_threshold.json` 是否存在。
3. 阈值配置中 `enabled` 是否为 `true`。
4. `field` 是否存在于查询数据。
5. 动态阈值 `refField` 是否存在。
6. `zeroGuardAbs` 是否把小值过滤掉。
7. 告警表 `alerts` 是否创建成功。

定位文件：

- `services/alert_monitor.py`
- `services/threshold_utils.py`
- `api/alerts.py`
- `threshold_configs/`

## 14. 代码不变量

修改时必须保持这些约束，否则容易引入隐蔽 bug：

- **配置路径**：`services/config.py` 的 `get_app_dir()` 同时兼容源码运行和 PyInstaller 打包，改路径时要考虑 `sys.frozen`。
- **主配置文件**：API 查询配置默认是 `Fastapi/db_query_config.json`。
- **报表配置文件**：报表调度默认读取 `Fastapi/report_config.json`。
- **阈值配置目录**：阈值文件默认在 `Fastapi/threshold_configs/`。
- **动态路由**：`tables` 和 `line_to_sub_table_mapping` 的动态路由只在 `register_dynamic_table_routes` 执行时注册。
- **数据库端口语义**：`6030` 走原生 TDengine，其他端口走 REST。
- **后台线程**：告警监控使用 daemon thread 和 stop event，不要改成阻塞 FastAPI 启动的循环。
- **调度器时区**：报表调度器使用 `Asia/Shanghai`。
- **报表输出**：不要把 `reports/` 当作配置源，它只是输出目录。
- **GUI 与 API 分离**：GUI 保存配置不等于运行中的 API 已经完整重载所有动态状态。
- **认证接口**：改 `api/auth.py` 时要同时考虑前端 Cookie、Bearer Token 和刷新 token 行为。

## 15. 建议的 AI 修改流程

当 AI 接到这个目录的任务时，按下面流程做，不要盲改：

1. **先判断任务类型**
   - API 路由问题：看 `api/` 和 `run_fastapi.py`。
   - 数据查询问题：看 `api/production.py`、`api/config.py`、`services/database.py`、`db_query_config.json`。
   - 告警问题：看 `services/alert_monitor.py`、`services/threshold_utils.py`、`threshold_configs/`。
   - 报表问题：看 `api/reports.py`、`services/report_scheduler.py`、`services/production_pdf.py`、`report_config.json`。
   - GUI 问题：看 `fastapi_gui.py`、`config_tool/`、`report_config_tool/`。
2. **定位权威逻辑**
   - 配置字段以 `models/config.py` 为准。
   - 数据库连接以 `services/database.py` 为准。
   - 后台启动/关闭以 `run_fastapi.py` 的 `lifespan` 为准。
   - 报表调度以 `ReportScheduler` 为准。
3. **最小修改**
   - 不要顺手重构大型 GUI 文件。
   - 不要把 GUI 状态逻辑塞进 API 路由。
   - 不要把后台调度改成请求线程里的长阻塞任务。
4. **同步配置和模型**
   - 改 JSON 字段时，同步检查 Pydantic 模型、GUI 保存、API 读取。
   - 改报表字段时，同步检查 CSV、PDF、配置工具和前端展示。
5. **运行验证**
   - 至少启动 API 并访问 `/docs` 或 `/api/server-info`。
   - 数据库相关改动要访问 `/api/db/status`。
   - 报表相关改动要调用一个手动生成接口或导出接口。

## 16. 当前配置的风险点

`db_query_config.json` 当前数据库地址是：

```text
192.0.2.206:6030
```

这通常依赖现场网络和 TDengine 服务。如果在开发机上排查问题，连接失败不一定是代码 bug，优先确认：

- 本机是否能访问 `192.0.2.206`。
- TDengine 原生端口 `6030` 是否开放。
- 数据库名是否是 `modbusdb`。
- 子表名如 `cp5_1`、`cp5_2`、`cp5_3`、`cp3`、`ssp1`、`ssp2`、`pbp`、`thf` 是否存在。

`report_config.json` 中 `basic.output_dirs` 支持多个输出目录，其中可能包含绝对路径。如果换机器运行，绝对路径可能不存在或不可写。

## 17. 最小排错命令

从项目根目录执行：

```powershell
uv run python Fastapi/run_fastapi.py
```

如果要启动 GUI 配置工具：

```powershell
uv run python Fastapi/fastapi_gui.py
```

启动后访问：

```text
http://127.0.0.1:8000/docs
http://127.0.0.1:8000/api/server-info
http://127.0.0.1:8000/api/db/status
```

如果启动失败，优先检查日志里的：

- `Failed to load API config from db_query_config.json`
- `Could not load config`
- `TDengine 地址不可达`
- `Failed to connect to TDengine`
- `address already in use`
- `报表调度器已启动` 前后的异常
- `后台告警监控` 前后的异常

## 18. 不要做的事

- 不要把 `reports/`、`reports1/` 里的输出文件当作业务配置源。
- 不要只改 `db_query_config.json` 而不检查 `models/config.py` 是否支持字段。
- 不要只改报表 API 而不检查 `ReportScheduler`。
- 不要只改 PDF 渲染而不检查 CSV/报表配置是否也受影响。
- 不要在 FastAPI 请求处理里直接执行长时间报表生成，数据量大时应使用后台任务或异步导出。
- 不要删除 `lifespan` 中的后台服务停止逻辑。
- 不要忽略 `6030` 原生驱动和 REST 端口的差异。
- 不要把 GUI 子进程状态当作 API 真实健康状态，必要时访问 `/api/server-info` 或 `/docs` 验证。
