# CLAUDE.md

本文件用于指导 Claude Code / AI 编程助手在本仓库中工作。内容汇总自：

- **`系统完整数据流.md`**（跨系统实时链路与契约 — **必读，优先于零散会话记忆**）
- `analog_data/README.md`
- `ModbusToDB/README.md`
- `Fastapi/README.md`
- `vue-vben-admin-5.5.9/维护手册.md`

目标不是重复全部文档，而是让 AI 在修改 bug、增加功能、排查运行问题时，快速判断应该看哪个目录、改哪个文件、保持哪些约束。

## 0. 必记：整套是实时对接，不是三个独立项目

```text
PLC / 模拟器 → ModbusToDB（写 TDengine）→ Fastapi（读库 /api）→ web-ele 网页看板
```

- **对接面**：同一 TDengine 库表 + 产线名/子表名/中文字段约定 + HTTP `/api`。
- **三端必须对齐**：`ModbusToDB/modbus_config.json`、`Fastapi/db_query_config.json`（含 `line_to_sub_table_mapping`）、`vue-vben-admin-5.5.9/apps/web-ele/src/config/production-lines.ts` 与产线页面/路由。
- **前端不直连** PLC 或 TDengine；只调 FastAPI。开发：`web-ele` 端口 5777，`/api` 代理到 `127.0.0.1:8000`。
- **改产线/表名/字段/库地址**：模拟、采集、后端、前端、告警、报表、总览要一起查。
- 细节、命名表、联调步骤、风险分层：见仓库根目录 **`系统完整数据流.md`**。
- 现场约束备忘：生产 JSON 结构与库表勿轻改；0.1s 采样为极限压测；业务算法高风险；FastAPI GUI 体积大/打开偏慢多为打包与 import 策略，功能正常可不强行优化。
- **规模化痛点**：产线/点位一多，「多份 JSON 对齐 + 现场改显示名」会迫使采集/FastAPI/网页一起大改。根因是契约复制多、显示名与技术 ID 绑死。方向：子表/字段键保持稳定，显示名配置化，映射以后端为出口 + 对齐检查脚本。详见 `系统完整数据流.md` §10。
- **改产线/字段后必跑**：`uv run python tools/check_system_contract.py -v` 或 `一键检查契约.bat`（只读；ERROR 则勿发版）。图形界面：`uv run python tools/contract_check_gui.py` / `契约对齐检查GUI.bat`（可导入 JSON、看寄存器备注与差异）。
- **产线元数据**：`GET /api/production/lines`；前端 `ensureProductionLinesLoaded()`（`apps/web-ele/src/config/production-lines.ts`）。加线/改 mapping 以 `db_query_config.json` 为准，勿再在前端维护第二份完整产线硬编码表。
- **列显示名（P2）**：表头优先 `/api/production/columns` 的 `custom_name`；业务取值用 `utils/production-fields.ts` 的角色候选（`getRecordOutput` 等），少在页面写死中文字段串。
- **字段命名（P3）**：`name`/入库列=稳定技术键；`description`/`custom_name`=显示名可改。约定见 `ModbusToDB/配置与字段命名约定.md`。对齐脚本：技术键缺失为 ERROR，仅显示名不同为 INFO。
- **产线页模板（P4）**：共享页 `apps/web-ele/src/views/production/_shared/ProductionLinePage.vue`；各线 `space-pouch/*/index.vue` 薄包装传 props。加线脚手架：`uv run python tools/scaffold_line_page.py --help`。勿再复制 2000 行整页。
- **Catalog（P5）**：可选单一源 `config/line_catalog.json`。`uv run python tools/catalog_tool.py export|validate|sync`；写回必须 `sync --apply`（先备份）。说明见 `config/README.md`。
- **前端名称收口**：路由由 `buildLineRouteChildren` + `LinePageHost`；统计 role 见 `utils/production-fields.ts`；总览 path 见 `getLineDetailPathByName`；勿再在页面写死 `CP5-1#` 路由表。
- **新建产线 / 改名 SOP**：仓库根目录 **`产线新建与改名流程_给AI.md`**（类型 A/B/C/D、输入表、命令、验收；给 AI 直接按文档执行）。


## 1. 项目概览

这是一个面向生产线场景的 Modbus 数据平台 monorepo，覆盖：

- **模拟**：Modbus TCP 从站模拟器持续生成多产线寄存器数据。
- **采集**：从 Modbus TCP 设备读取 Holding Register，经过去重、转换、计算、累加、批号生成等处理后写入 TDengine。
- **后端**：FastAPI 查询 TDengine，提供生产数据、告警、报表、配置和认证接口。
- **前端**：Vue 3 + Vben Admin + Element Plus 生产数据看板（`apps/web-ele`）。
- **桌面工具**：多个 PyQt6 GUI，用于模拟器、采集器、API/报表/阈值配置。

Python 部分使用 `uv` 管理依赖，前端使用 `pnpm` workspace。Windows 当前环境中不要假设裸 `python` 命令可用，优先使用 `uv run python ...`。

## 2. 仓库结构

```text
modbus_project/
├── analog_data/                  # Modbus TCP 模拟器
├── ModbusToDB/                   # Modbus 采集与 TDengine 入库
├── Fastapi/                      # FastAPI 后端、报表、告警、配置 GUI
├── vue-vben-admin-5.5.9/         # 当前主要前端开发目录
├── ModbusToWeb/                  # 前端半干净副本
├── ModbusToWeb_single/           # 前端分发副本
├── pyproject.toml                # Python 依赖声明
├── uv.lock                       # uv 锁文件
├── 一键打包.bat                  # 打包 FastAPIGUI + ModbusTool
├── 系统完整数据流.md             # 跨系统实时数据流与命名契约（必读）
├── CLAUDE.md                     # 本文件
└── AGENTS.md                     # 指向数据流与本文件，供多工具加载
```

## 3. 常用命令

从仓库根目录 `c:\Users/user\Desktop\modbus_project` 执行：

```powershell
uv sync

uv run python analog_data/Modbus_Simulator.py
uv run python analog_data/modbus_simulator_core.py
uv run python analog_data/test_core.py
uv run python analog_data/performance_test.py

uv run python ModbusToDB/Modbus_Tool.py
uv run python ModbusToDB/run_collector.py
uv run python ModbusToDB/tests/test_regressions.py

uv run python Fastapi/run_fastapi.py
uv run python Fastapi/fastapi_gui.py
uv run python -m Fastapi.report_config_tool
```

前端从 `vue-vben-admin-5.5.9` 目录执行：

```powershell
pnpm install
pnpm dev:ele
pnpm -F @vben/web-ele run typecheck
pnpm build:ele
```

打包：

```powershell
uv run pyinstaller ModbusSimulator.spec --clean --noconfirm
uv run pyinstaller ModbusTool.spec --clean --noconfirm
uv run pyinstaller FastAPIGUI.spec --clean --noconfirm
```

`一键打包.bat` 主要构建 `FastAPIGUI` 和 `ModbusTool`，不默认构建模拟器。

## 4. 全局技术栈与约定

- **Python**：`>=3.10`
- **Python 包管理**：`uv`
- **桌面 UI**：PyQt6
- **Modbus**：`pymodbus>=3.12.0,<3.13.0`
- **数据库**：TDengine，通过 `taospy` 访问
- **后端**：FastAPI、Uvicorn、Pydantic、APScheduler
- **前端**：Vue 3、Vite、TypeScript、Pinia、Vue Router、Element Plus、ECharts、Vben Admin 5.5.9
- **前端包管理**：pnpm workspace，不要改用 npm/yarn
- **测试**：Python 主要使用 `unittest`，没有统一 pytest/linter
- **配置格式**：主要是 JSON；`alert_rules.yml` 是少数 YAML 配置
- **语言**：代码中的 UI 文案、日志和配置说明大量使用简体中文

## 5. `analog_data/`：Modbus TCP 模拟器

`analog_data/` 用 JSON 配置模拟多条产线。每条产线绑定一个 `ip:port`，持续更新 Holding Register 值。常见产线包括 `CP5_1#`、`CP5_2#`、`CP5_3#`、`CP3`、`SSP1#`、`SSP2#`、`PBP`、`THF`、`PBP2`。

| 文件 | 职责 | 修改建议 |
|---|---|---|
| `models.py` | 定义 `DataType`、`UpdateMode`、`RegisterConfig`、`ProductionLine` 和校验规则。 | 改配置字段、数据类型、地址映射、校验规则时优先看这里。 |
| `modbus_simulator_core.py` | 无 GUI 核心引擎，负责加载配置、启动 TCP server、初始化寄存器、刷新寄存器、配置热重载。 | 改 Modbus 行为、编码、刷新调度、无头运行时看这里。 |
| `Modbus_Simulator.py` | PyQt6 GUI，继承核心引擎并增加 Qt 信号、界面、托盘、通知。 | 改界面、按钮、弹窗、GUI 保存/加载、托盘时看这里。 |
| `modbus_config.json` | 默认模拟配置。 | 改模拟产线、寄存器地址、刷新率和值域时改这里或通过 GUI。 |
| `test_core.py` | 非网络单元测试。 | 改模型、地址映射、调度器、日志采样器后运行。 |
| `performance_test.py` | 性能和时序测试。 | 改刷新调度或性能时运行。 |

核心流程：

```text
ModbusSimulatorCore().start_all_servers()
├─ start_config_watcher()
├─ _start_servers()
│  ├─ load_config()
│  └─ 为每条 enabled 产线创建 run_server(line) task
└─ 等待 server task

run_server(line)
├─ 创建 ModbusSequentialDataBlock
├─ initialize_registers(line, context)
├─ 创建 updating_task(line, context)
└─ StartAsyncTcpServer(context, identity, address=(line.ip, line.port))
```

地址映射：

```text
address >= 40000 -> pymodbus_address = address - 40001
address <  40000 -> pymodbus_address = address

40001 -> 0
43001 -> 3000
```

模拟器不变量：

- 核心配置入口只认 `production_lines`。
- 只有 `enabled=true` 的产线会启动。
- 寄存器运行状态 key 是 `{line.name}.{reg.name}`，同一产线内寄存器重名会覆盖状态。
- 产线和寄存器刷新率都必须大于 0。
- `address=40000` 非法，应被拒绝。
- 不要吞掉 `asyncio.CancelledError` 导致线程退出卡死。
- GUI 线程外不要直接操作 Qt 控件，使用 Qt signal。
- 改 `models.py` 会同时影响无头模式和 GUI。
- GUI 模式下配置文件变化会刷新界面，但运行中的 server 不一定立即应用新配置，通常需要重启。

## 6. `ModbusToDB/`：采集与 TDengine 入库

`ModbusToDB/` 从 `modbus_config.json` 读取多个 Modbus TCP 设备，按设备采样周期读取 Holding Register，将数据经过去重、转换、计算、累加、批号生成、表合并等处理后写入 TDengine。

| 文件/目录 | 职责 | 修改建议 |
|---|---|---|
| `Modbus_Tool.py` | GUI 总入口，集成配置工具、STRING 映射、采集启停、数据库管理、备份、托盘。 | 改 GUI 集成、采集按钮、线程停止、数据库操作面板时看这里。 |
| `run_collector.py` | 命令行采集入口。 | 改无 GUI 启动提示或默认入口时看这里。 |
| `modbus_collector/main.py` | 采集主循环、配置加载、TDengine 初始化、预热读取、调度、热加载、监控、表合并、安全关闭。 | 改生命周期、调度、热加载、停止顺序时优先看这里。 |
| `modbus_collector/modbus_client.py` | Modbus TCP 异步读取、连接池、地址映射、类型解码。 | 改读取协议、数据类型解码、连接复用、超时/重试时看这里。 |
| `modbus_collector/database.py` | TDengine 客户端、建库建表、字段映射、SQL 写入。 | 改入库表结构、字段顺序、SQL、安全校验、重连时看这里。 |
| `modbus_collector/processing/` | 转换、计算、累加、去重、全局去重、批号、表合并。 | 改业务处理规则时优先改对应模块。 |
| `modbus_config_tool/` | PyQt6 配置编辑器。 | 改配置保存/加载、设备/寄存器操作、高级配置 UI 时看这里。 |
| `tdengine_backup_manager.py` | TDengine 备份/恢复。 | 改备份、恢复、诊断、服务重启相关功能时看这里。 |
| `tests/test_regressions.py` | 回归测试。 | 改生命周期、数据库、停止逻辑、SQL 安全后必须运行。 |

采集流程：

```text
run_collector.py
└─ modbus_collector.main.main()
   ├─ load_config()
   ├─ TDengineClient.connect()
   ├─ 初始化去重、批号、累加、监控、表合并
   ├─ ConfigWatcher.start()
   ├─ 预热读取所有设备，恢复去重状态
   └─ while not stop_event.is_set()
      ├─ 按设备 sample_interval 找到待采样设备
      ├─ asyncio.gather(read_modbus_device(...))
      ├─ 更新批号生成器外部寄存器值
      ├─ run_in_executor(write_to_tdengine_sync(...))
      └─ 定期清理 Modbus 连接池空闲连接
```

采集器地址规则：

```text
modbus_addr = address - 40001

40001 -> 0
43001 -> 3000
```

当前读取使用 `read_holding_registers(..., device_id=1)`，不要把配置中的 `protocol` 理解为已经支持多协议或多从站读取。

采集器不变量：

- 主配置以 `database`、`devices`、`table_merger` 为核心。
- 设备采样周期 `sample_interval` 是按设备独立调度，不是全局固定 sleep。
- 字段名由 `clean_field_name` 清洗，SQL 标识符必须通过 `validate_sql_identifier` 或清洗逻辑。
- 转换失败应写入 `NULL`，不要伪装成 `0`。
- 批号生成先于去重执行。
- 启动时会预热读取以恢复去重状态，避免重启首轮重复写入。
- 表合并器使用自己的 TDengine 连接，关闭时必须先停表合并任务，再关数据库连接。
- `modbus_collector/batch_state.json` 是批号本地状态，不要随意删除。
- 停止后不要再创建新的采样任务或提交新的 executor 写库任务。
- GUI 通过 `CollectorThread` 在 `QThread` 中运行异步采集器，不要从采集线程直接操作 Qt 控件。
- 改去重、转换、计算、累加、批号时优先改 `modbus_collector/processing/`，不要塞进主循环。

## 7. `Fastapi/`：后端、报表、告警与配置工具

`Fastapi/` 从 TDengine 查询生产数据，向前端提供 API，管理阈值告警，生成 CSV/PDF 报表，并提供 PyQt6 图形配置工具。

| 文件/目录 | 职责 | 修改建议 |
|---|---|---|
| `run_fastapi.py` | FastAPI 主入口，注册路由、生命周期任务、动态生产表路由。 | 改服务启动、生命周期、首页、动态路由时看这里。 |
| `api/production.py` | 生产数据查询、列信息、表列表、合并表查询。 | 改生产数据接口、字段展示、查询 SQL 时优先看这里。 |
| `api/config.py` | 配置查询、通用表数据接口、数据库状态、应用配置公开接口。 | 改配置接口或前端读取配置逻辑时看这里。 |
| `api/threshold.py` | 阈值配置读写接口。 | 改阈值 JSON 保存格式时看这里和 `models/config.py`。 |
| `api/alerts.py` | 告警中心接口。 | 改告警查询、已读、统计、清理逻辑时看这里。 |
| `api/reports.py` | 报表导出、任务状态、下载、删除、手动生成。 | 改报表 API、异步导出、下载行为时看这里。 |
| `api/auth.py` | 登录、刷新 token、退出、权限码、用户信息。 | 改认证、JWT、Cookie 行为时看这里。 |
| `services/config.py` | 配置路径、默认配置、缓存失效。 | 改配置位置、默认配置、打包路径兼容时看这里。 |
| `services/database.py` | TDengine 连接。 | 改数据库连接方式、超时、账号密码、错误提示时看这里。 |
| `services/alert_monitor.py` | 后台告警监控线程、告警表初始化、阈值读取、失败告警重试。 | 改告警判断、写入、轮询频率时看这里。 |
| `services/report_scheduler.py` | 报表调度器，读取配置并生成 CSV/PDF。 | 改日报/周报/月报/年报生成规则时看这里。 |
| `services/production_pdf.py` | 生产报表 PDF 导出。 | 改 PDF 样式、字体、分页、表格渲染时看这里。 |
| `fastapi_gui.py` | 统一 PyQt6 配置工具和 API 子进程管理。 | 改 GUI 主工具、按钮、配置保存、API 启停时看这里。 |

API 启动流程：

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

动态路由：

```text
对 db_query_config.json 中每个 tables[].sub_table 注册：
/api/production/data/{sub_table}
/api/production/columns/{sub_table}

对 line_to_sub_table_mapping 中每个产线名注册：
/api/production/data/{line_name}
/api/production/columns/{line_name}
```

后端不变量：

- `services/config.py` 的 `get_app_dir()` 同时兼容源码运行和 PyInstaller 打包，改路径时要考虑 `sys.frozen`。
- `services/database.py` 中端口 `6030` 走 TDengine 原生驱动，其他端口走 REST。
- `db_query_config.json` 通常每次接口调用会重新读取，但动态路由只在启动时注册；新增表或产线映射后建议重启 API。
- 告警后台线程从 `run_fastapi.lifespan` 启动，不要改成阻塞 FastAPI 启动的循环。
- 报表调度器使用 `Asia/Shanghai` 时区。
- 报表配置默认读取 `Fastapi/report_config.json`。
- 阈值配置默认在 `Fastapi/threshold_configs/`。
- `reports/`、`reports1/` 是输出目录，不是业务配置源。
- GUI 保存配置不等于运行中的 API 已完整重载所有动态状态。
- 改 JSON 字段时，同步检查 Pydantic 模型、GUI 保存、API 读取、前端调用。
- 不要在 FastAPI 请求处理里直接执行长时间报表生成；数据量大时使用后台任务或异步导出。

## 8. `vue-vben-admin-5.5.9/`：前端项目

该目录是 Vue 3、Vite、TypeScript、pnpm workspace、Turbo、Vben Admin 5.5.9 前端 monorepo。实际业务前端主要在 `apps/web-ele`，开发环境默认代理 `/api -> http://127.0.0.1:8000`。

| 路径 | 职责 | 修改建议 |
|---|---|---|
| `package.json` | monorepo 根脚本、Node/pnpm 版本约束、Turbo 调度。 | 改全局运行命令、构建命令、依赖策略时看这里。 |
| `pnpm-workspace.yaml` | workspace 包范围和 catalog 依赖版本。 | 改依赖版本或包范围时看这里。 |
| `apps/web-ele/.env.development` | 开发端口、API 代理目标、mock 开关。 | 改本地前端端口或 FastAPI 地址时看这里。 |
| `apps/web-ele/vite.config.mts` | Vite 配置，重点是 `/api` proxy。 | 开发环境接口不通时优先看这里。 |
| `apps/web-ele/src/main.ts` | 应用初始化入口。 | 改偏好设置初始化、namespace、启动流程时看这里。 |
| `apps/web-ele/src/bootstrap.ts` | Vue app 创建、插件、Pinia、i18n、路由、权限指令挂载。 | 改全局插件或启动挂载顺序时看这里。 |
| `apps/web-ele/src/router/` | 路由实例、守卫、动态路由加载。 | 页面打不开、菜单不显示、权限跳转异常时看这里。 |
| `apps/web-ele/src/router/routes/modules/iot-monitor.ts` | 生产监控、数据分析菜单与页面路由。 | 新增/移动业务页面时重点改这里。 |
| `apps/web-ele/src/api/request.ts` | 请求客户端、token、响应拦截、动态 API 地址初始化。 | 改通用请求、鉴权、错误处理时看这里。 |
| `apps/web-ele/src/api/config.ts` | 从 `/api/server-info` 获取后端地址并构建 API URL。 | 生产环境接口地址异常时看这里。 |
| `apps/web-ele/src/api/production.ts` | 生产数据、产线状态、指标、告警 API 封装。 | 改生产业务接口字段、状态计算、告警接口时看这里。 |
| `apps/web-ele/src/views/production/` | 各产线详情页。 | 改单条产线页面、图表、刷新、告警展示时看这里。 |
| `apps/web-ele/src/views/analytics/` | 数据统计和统计导出页面。 | 改分析、导出、统计口径时看这里。 |
| `apps/web-ele/src/views/dashboard/` | 概览、告警中心等页面。 | 改首页卡片、告警中心、产线跳转映射时看这里。 |

前端关键规则：

- 动态路由从 `apps/web-ele/src/router/routes/modules/**/*.ts` 加载。
- 生产监控和数据分析路由主要在 `apps/web-ele/src/router/routes/modules/iot-monitor.ts`。
- `src/api/production.ts` 混用了 `fetch` 和 `requestClient`，排查时看具体函数。
- 修改 `.env.development` 后通常需要重启 Vite dev server。
- PBP 和 THF 的组件仍放在 `views/production/space-pouch/` 下，路由分组不完全等同于文件目录。
- `extractLineName` 硬编码了常见子表到产线名映射，例如 `cp5_1 -> CP5-1#`、`pbp/pbp_merged -> PBP`、`thf -> THF`。

前端不变量：

- 不要在 `apps/web-ele` 中单独生成另一套 lockfile。
- 不要使用 npm/yarn 替代 pnpm。
- 当前主要业务在 `apps/web-ele`，不要误改 `web-antd`、`web-naive`。
- 开发环境 API 前缀通过 `/api` 代理到 FastAPI。
- `/api/server-info` 返回结构会影响生产环境动态请求地址。
- 非 core 路由默认要经过 token 和权限路由生成。
- 生产数据中有大量中文字段，前后端必须一致，不要随意改成英文。
- 新增产线时同步路由、首页、告警、统计、导出和后端配置。
- 业务问题不要优先大改 `packages/` 和 `internal/` 框架层代码。

## 9. 跨系统数据流

**完整说明（命名表、配置落点、联调、风险分层）见：`系统完整数据流.md`。**

```text
analog_data 模拟器
  └─ 提供 Modbus TCP Holding Register
      ↓
ModbusToDB 采集器
  └─ 读取寄存器，转换/计算/去重/累加/批号，写入 TDengine
      ↓
Fastapi 后端
  └─ 查询 TDengine，提供生产数据、告警、报表、配置 API
      ↓
vue-vben-admin-5.5.9/apps/web-ele 前端
  └─ 展示生产监控、告警中心、数据统计和导出（只调 /api，不直连库）
```

跨系统修改时优先检查字段、表名、产线名、地址映射是否一致。  
前端产线映射权威：`apps/web-ele/src/config/production-lines.ts`；路由：`router/routes/modules/iot-monitor.ts`。

## 10. 常见任务定位

### 10.1 改 Modbus 模拟行为

优先看：

- `analog_data/models.py`
- `analog_data/modbus_simulator_core.py`
- `analog_data/test_core.py`

验证：

```powershell
uv run python analog_data/test_core.py
uv run python analog_data/performance_test.py
```

### 10.2 改采集读取或入库

优先看：

- `ModbusToDB/modbus_collector/modbus_client.py`
- `ModbusToDB/modbus_collector/database.py`
- `ModbusToDB/modbus_collector/processing/`
- `ModbusToDB/tests/test_regressions.py`

验证：

```powershell
uv run python ModbusToDB/tests/test_regressions.py
```

### 10.3 改 FastAPI 接口

优先看：

- `Fastapi/run_fastapi.py`
- `Fastapi/api/`
- `Fastapi/services/`
- `Fastapi/models/`

新增 API 模块时通常需要同步：

1. 新建或修改 `api/xxx.py`
2. 在 `api/__init__.py` 创建/导入 router
3. 在 `run_fastapi.py` 中 `app.include_router(...)`
4. 如需前端调用，确认前端路径、类型和认证要求

验证：

```powershell
uv run python Fastapi/run_fastapi.py
```

并访问：

```text
http://127.0.0.1:8000/docs
http://127.0.0.1:8000/api/server-info
http://127.0.0.1:8000/api/db/status
```

### 10.4 改报表

优先看：

- `Fastapi/services/report_scheduler.py`
- `Fastapi/services/production_pdf.py`
- `Fastapi/api/reports.py`
- `Fastapi/report_config.json`
- `Fastapi/report_config_tool/`

注意同时检查 CSV、PDF、配置工具和前端展示。

### 10.5 改前端页面或接口字段

优先看：

- `vue-vben-admin-5.5.9/apps/web-ele/src/views/...`
- `vue-vben-admin-5.5.9/apps/web-ele/src/router/routes/modules/iot-monitor.ts`
- `vue-vben-admin-5.5.9/apps/web-ele/src/api/production.ts`
- `vue-vben-admin-5.5.9/apps/web-ele/src/config/`

验证：

```powershell
pnpm -F @vben/web-ele run typecheck
pnpm dev:ele
```

### 10.6 新增产线

通常需要同步：

- 模拟器配置：`analog_data/modbus_config.json`
- 采集配置：`ModbusToDB/modbus_config.json`
- 后端查询配置：`Fastapi/db_query_config.json`
- 后端阈值配置：`Fastapi/threshold_configs/*.json`
- 后端报表配置：`Fastapi/report_config.json`
- 前端路由：`apps/web-ele/src/router/routes/modules/iot-monitor.ts`
- 前端页面：`apps/web-ele/src/views/production/...`
- 前端产线/表名映射：`apps/web-ele/src/api/production.ts` 和 `apps/web-ele/src/config/`
- 首页、告警中心、数据统计、统计导出页面

## 11. 常见故障排查入口

### 11.1 模拟器启动失败

优先检查：

- `modbus_config.json` 里的 `ip` 是否是本机可绑定 IP。
- 多条产线是否用了同一个 `ip:port`。
- 端口是否被占用。
- 低端口如 `502` 是否有权限问题。

相关文件：

- `analog_data/modbus_simulator_core.py`
- `analog_data/Modbus_Simulator.py`

### 11.2 采集器连接失败或无数据

优先检查：

- Modbus 设备 IP/端口是否可达。
- 设备是否支持 Holding Register。
- 地址是否应该使用 `address - 40001`。
- 读取长度和字符串 `length` 是否正确。
- TDengine 地址、端口、账号密码是否正确。

相关文件：

- `ModbusToDB/modbus_collector/modbus_client.py`
- `ModbusToDB/modbus_collector/database.py`
- `ModbusToDB/modbus_config.json`

### 11.3 FastAPI 启动失败

优先检查：

- `Fastapi/db_query_config.json` 是否合法。
- `api_server.ip` 是否是本机可绑定地址。
- 端口是否被占用。
- 导入某个路由或服务是否报错。
- TDengine 是否可达。

相关文件：

- `Fastapi/run_fastapi.py`
- `Fastapi/services/config.py`
- `Fastapi/api/__init__.py`
- `Fastapi/services/database.py`

### 11.4 前端接口 404、跨域或请求到自身

优先检查：

- FastAPI 是否已启动。
- 开发环境是否使用 `/api` 前缀。
- `apps/web-ele/.env.development` 的 `VITE_API_PROXY_TARGET`。
- `apps/web-ele/vite.config.mts` 的 proxy 是否生效。
- 修改 `.env.development` 后是否重启 Vite。
- 具体函数是用 `fetch(buildApiUrl(...))` 还是 `requestClient`。

### 11.5 页面能打开但数据为空

优先检查：

1. FastAPI 是否启动。
2. `/api/production/tables` 是否成功。
3. `getProductionTables` 返回的子表名是否符合前端映射。
4. `getProductionData` 的 `sub_table` 是否正确。
5. TDengine 中是否有最新数据。
6. 页面字段名是否与后端一致。

## 12. 默认配置风险

多个默认配置依赖现场网络：

- `analog_data/modbus_config.json` 中很多产线绑定 `192.168.0.xxx:502`。
- `ModbusToDB/modbus_config.json` 中很多设备绑定 `192.168.0.xxx:502`，数据库可能指向 `192.0.2.32:6030/modbusdb`。
- `Fastapi/db_query_config.json` 中数据库地址可能是 `192.0.2.206:6030`。

在开发机上连接失败不一定是代码 bug。需要本地调试时，建议复制本地配置，使用：

```json
"ip": "127.0.0.1",
"port": 1502
```

多台本地模拟设备同时运行时端口必须不同，例如 `1502`、`1503`、`1504`。

TDengine 建议使用测试库，例如：

```json
{
  "ip": "127.0.0.1",
  "port": 6030,
  "database": "modbusdb_test",
  "user": "root",
  "password": "CHANGE_ME"
}
```

## 13. AI 工作准则

### 13.1 先判断任务类型

- 配置问题：先看对应 JSON 和配置工具保存/读取逻辑。
- Modbus 模拟问题：看 `analog_data/models.py`、`modbus_simulator_core.py`。
- 采集读取问题：看 `ModbusToDB/modbus_collector/modbus_client.py`。
- 入库问题：看 `ModbusToDB/modbus_collector/database.py`。
- 后端 API 问题：看 `Fastapi/api/` 和 `run_fastapi.py`。
- 报表问题：看 `Fastapi/services/report_scheduler.py`、`production_pdf.py`。
- 前端页面问题：看 `apps/web-ele/src/views/...`。
- 前端路由/菜单问题：看 `apps/web-ele/src/router/routes/modules/iot-monitor.ts`。
- 前端接口问题：看 `apps/web-ele/src/api/...`。

### 13.2 定位权威逻辑

- 不要以 README 为唯一依据，以代码为准。
- 模拟器数据类型、字段默认值、校验规则以 `analog_data/models.py` 为准。
- 模拟器寄存器写入规则以 `_update_register_with_cache` 为准。
- 采集器地址映射和类型解码以 `modbus_client.py` 为准。
- 采集器字段名、模板和 SQL 写入以 `database.py` 为准。
- FastAPI 配置字段以 `models/config.py` 为准。
- FastAPI 数据库连接以 `services/database.py` 为准。
- FastAPI 后台启动/关闭以 `run_fastapi.py` 的 `lifespan` 为准。
- 前端路由以 `router/routes/modules` 为准。
- 前端 API 地址以 `request.ts`、`config.ts`、`vite.config.mts` 为准。

### 13.3 最小修改

- 不要顺手重构大型 PyQt6 GUI 文件。
- 不要把 GUI 逻辑塞进核心采集或 API 路由。
- 不要把业务处理规则塞进采集主循环。
- 不要绕过 SQL 标识符校验拼接 SQL。
- 不要为单个页面 bug 重构 Vben 框架层。
- 不要改包管理器、lockfile 或依赖策略，除非任务明确要求。

### 13.4 同步影响范围

- 改配置格式时，同步读取、保存、模型、样例和测试。
- 改寄存器数据类型时，同步解析、读写编码、GUI 类型选项和测试。
- 改数据库字段时，同步采集入库、FastAPI 查询、报表、前端类型和页面引用。
- 改产线名或表名时，同步模拟器、采集器、FastAPI、前端路由、首页、告警、统计和导出。
- 改报表规则时，同步 CSV、PDF、配置工具、API 和前端入口。

### 13.5 验证优先级

根据改动范围选择最小验证：

```powershell
uv run python analog_data/test_core.py
uv run python analog_data/performance_test.py
uv run python ModbusToDB/tests/test_regressions.py
uv run python Fastapi/run_fastapi.py
```

前端：

```powershell
pnpm -F @vben/web-ele run typecheck
pnpm dev:ele
pnpm build:ele
```

涉及真实设备或数据库时，先复制本地调试配置，避免直接连接生产 IP 或写入生产库。

## 14. 明确不要做的事

- 不要把 `local_modbus_config*.json` 当作唯一真实配置。
- 不要在没有确认本机 IP、端口和网络环境的情况下直接启动生产配置。
- 不要删除 `CancelledError`、停止事件、生命周期关闭、表合并停止等关键关闭逻辑。
- 不要删除采集器启动预热读取逻辑。
- 不要随意删除或重置 `ModbusToDB/modbus_collector/batch_state.json`。
- 不要把转换失败值写成 `0` 掩盖错误。
- 不要把 `reports/`、`reports1/` 的输出文件当作业务配置源。
- 不要忽略 TDengine `6030` 原生驱动和 REST 端口的差异。
- 不要在 FastAPI 请求处理里直接执行长时间报表生成。
- 不要把 GUI 子进程状态当作 API 真实健康状态，必要时访问 `/docs` 或 `/api/server-info`。
- 不要在前端 `apps/web-ele` 中单独安装依赖或生成独立 lockfile。
- 不要把生产数据中文字段随意改名。
- 不要新增页面后忘记注册路由和 i18n 文案。
- 不要新增产线后忘记同步首页、告警中心、统计和导出页面。
