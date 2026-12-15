# wavealstra_dataflow 用「nsh + DuckDB」重构可行性评估

> 后续版本：`评估报告_重构路线对比_nsh-duckdb-rust_20261214.md`（新增 Rust 路线与三方案对比，本文保留作 nsh + DuckDB 详版）

- 评估对象：`modbus_project`（ModbusToDB 采集 → TDengine → FastAPI → web-ele 看板）
- 评估日期：2026-12-14
- 结论口径：可行 / 有条件可行 / 不建议，按"能否替换现网实时链路"判定，不看单点 Demo
- 证据级别：代码与配置为仓库原文；性能数字为本机同规格实测（DuckDB 2.0.1）；现场库行数**未取得**（见第 9 节）

---

## 0. 结论

**有条件可行。** 但"用 nsh 重写整套应用"和"用 DuckDB 顶掉 TDengine"是两件事，风险差一个数量级，必须分开决策。

三句话版本：

1. **DuckDB 可以承担这个系统的存储与查询**，前提是写入改成批量、采集与查询收敛到同一写者进程、保留策略从 `KEEP 3650` 改为"月分区 + 汇总 + 滚动删除"。本机实测 1,000 万行 / 4.5 GB 时，最近 500 行查询 37 ms、单日聚合 4 ms，性能不是瓶颈。
2. **现网不能一次性替换**。现在是"采集进程 + API 进程 + TDengine 服务端"三体结构；DuckDB 在 Windows 上**同一文件只允许一个进程打开**（实测：写进程持有时，另一个只读进程也打不开）。拓扑必须改，这是最大的架构成本。
3. **nsh 核实为 Native Shell（nsh.dev）原生应用框架 0.9.0，不是 shell**，本机已安装、仓库内零使用。用它重写意味着把 26,205 行 Python 后端 + 22,979 行采集 + 18,934 行 Vue 前端改写成 TSX/Rust，并失去浏览器多端访问。**现阶段不建议**；建议只做单产线桌面客户端 PoC。

推荐路径（按风险从低到高）：

| 方案 | 内容 | 结论 | 估算 |
|------|------|------|------|
| **A0 旁路分析** | TDengine 不动，夜间/准实时同步一份 DuckDB（Parquet 或月分区库），只服务报表与统计导出 | **推荐先做**，风险最低、见效最快 | 8–12 人日 |
| **A1 存储替换** | DuckDB 取代 TDengine，保留 Python 采集 + FastAPI + Web 前端 | **有条件可行**，需先改拓扑与保留策略 | 40–59 人日 |
| **B 全栈重写** | nsh 原生应用（TSX/Rust）+ 内嵌 DuckDB，替代 Python 三端 | **现阶段不建议**，产品形态与工作量都不成立 | 100–160 人日 |

决策分水岭只有一句：**要不要继续让多人用浏览器看板、无人值守长期跑**。要，则 nsh 全栈重写直接出局；不要、且能接受"每台电脑一个桌面程序"，B 才有讨论价值。

---

## 1. 现有链路事实底稿

### 1.1 拓扑与职责

```mermaid
flowchart LR
    A[PLC / Modbus TCP<br/>9 台设备] -->|0.1s 轮询| B[ModbusToDB<br/>Modbus_Tool / run_collector]
    B -->|事件去重后 INSERT| C[(TDengine<br/>modbusdb :6030)]
    B -->|每 1s 合并| C
    D[FastAPI :8000<br/>32 个 /api] -->|SELECT 原始行| C
    E[web-ele :5777/nginx :80] -->|HTTP /api| D
    F[告警线程 10s] --> D
    G[APScheduler 报表] --> D
```

| 层 | 目录 | 关键事实 |
|----|------|----------|
| 采集 | `ModbusToDB/` | `sample_interval=0.1`（9 台设备），异步 `asyncio.gather`，一设备一 INSERT |
| 存储 | TDengine | `PRECISION 'ms'`、`KEEP 3650`、超级表 + 子表 + 11 个 TAG |
| 查询 | `Fastapi/` | 每请求新建连接，`SELECT 可见列 ... ORDER BY ts DESC LIMIT 500` |
| 展示 | `vue-vben-admin-5.5.9/apps/web-ele` | 30s 轮询，图表在浏览器端算，不请求聚合接口 |
| 部署 | `modbus_test_single/` | nginx :80 反代 `fastapi_backend`，NSSM/看门狗拉起进程 |

### 1.2 采集侧（ModbusToDB）

| 项目 | 现状 | 出处 |
|------|------|------|
| 采样周期 | 配置 0.1 s/设备，9 台 → 理论上限 90 次/s | `ModbusToDB/modbus_config.json` 各设备 `sample_interval` |
| 采样循环 | 单事件循环，按设备计时器判断到期，`asyncio.gather` 并发读 | `modbus_collector/main.py:605-625` |
| 写库方式 | 每个设备每次采样拼一条 `INSERT INTO <子表> VALUES (...)`，单语句多行 | `modbus_collector/database.py:1314` |
| 写库频率闸门 | **全局去重：触发寄存器变化才写**，`logic=or`，`max_interval=0`（不强制补点） | `processing/global_dedup.py:62-121`；配置 CP5-1 触发寄存器 `43001`，THF `40037`，PBP2 `40001` |
| 合并表 | `pbp1 + pbp2 → pbp`，每 1 s 执行，100 ms 时间窗 | `processing/table_merger.py:460-492`；`modbus_config.json.table_merger` |
| 旁路监控 | `modbus_monitor`、`system_monitor` 写监控表；Prometheus 指标 | `monitoring/`、`main.py:1022` |
| 打包 | PyInstaller → `dist/ModbusTool/ModbusTool.exe` | `ModbusTool.spec` |

关键判断：**实际入库行数不等于 90 行/s**。去重闸门按"触发寄存器变化"放行，且不强制补点，所以行数由产线节拍决定，不由采样频率决定。这一点直接决定 DuckDB 是否够用，但现场变化频率**尚未测量**（第 9 节）。

### 1.3 存储侧（TDengine）

| 项目 | 现状 | 出处 |
|------|------|------|
| 库/精度/保留 | `modbusdb`，`PRECISION 'ms'`，`KEEP 3650`（天，约 10 年） | `database.py:293` |
| 超级表 | 按寄存器模板生成 `template_<sha1前8位>`，如 `template_2309d485`、`template_960c2a39`；告警/监控另有超级表 | `database.py:300-316`、`362-379` |
| 子表 | 一设备一子表：`cp5_1/cp5_2/cp5_3/cp3/ssp1/ssp2/pbp1/pbp2/thf`，另有 `pbp` 合并表 | `database.py:391-400`；`db_query_config.json` |
| TAG | 11 个：`device_id/ip_addr/port_num/device_name/device_type/location/description/manufacturer/model/protocol/group_name` | `database.py:532-547` |
| 字段 | 生产表 77 列（CP5 系）、41 列（THF）、61 列（PBP），多数中文显示名映射到英文列名 | `Fastapi/db_query_config.json` |
| 时间列 | 统一 `ts`，查询按 `ORDER BY ts DESC` | `production.py:573` |
| 表清单（后端视角） | 11 张：8 张生产 + `alerts` + `system_monitor` + `modbus_monitor` | `db_query_config.json.tables` |
| 合并表 | `pbp` 由 `pbp1+pbp2` 每秒合并生成，前后端只认 `pbp` | `系统完整数据流.md` 3.1；`table_merger.py` |

### 1.4 查询侧（FastAPI）

| 项目 | 现状 | 出处 |
|------|------|------|
| 代码量 | `Fastapi/` 26,205 行 Python（含 5,061 行 PyQt GUI、3,244 行报表调度） | 仓库统计 |
| 连接 | **每请求新建 TDengine 连接，用完即关**，无连接池 | `production.py:528,595`；`services/database.py` |
| 默认返回 | 500 行（`alerts`/监控 100 行）；带时间范围时默认不限行 | `production.py:525`；`db_query_config.json` 各表 `limit` |
| 查询形态 | 纯 `SELECT 列 FROM db.table WHERE ts BETWEEN ... ORDER BY ts DESC LIMIT n`；**无 `INTERVAL`/`GROUP BY` 下采样** | `production.py:570-575` |
| 聚合位置 | **浏览器端**：接口只给原始行，图表由前端算 | `production.ts`、`ProductionLinePage.vue` |
| 列发现 | `DESCRIBE <db>.<table>`，9 处 | `api/*.py` |
| 元信息 | `SHOW ...` 3 处、`SELECT SERVER_VERSION` 3 处、`information_schema` 6 处 | `api/*.py` |
| 告警 | 后台线程 10 s 轮询每线最新行，命中阈值写 `alerts` 表，60 s 冷却 | `services/alert_monitor.py:54`、`759-798` |
| 报表 | APScheduler 定时 + pandas 处理 + reportlab/openpyxl 出 PDF/Excel | `services/report_scheduler.py`、`api/reports.py` |
| 统计导出 | CSV 流式导出，`LIMIT 5000 OFFSET n` 分批 | `api/analytics.py:287,517` |
| 认证 | JWT HS256，密钥硬编码在源码 | `api/auth.py:14` |
| 端点 | 32 个 `/api/*` 路径（含参数化） | 源码统计 |

### 1.5 前端

| 项目 | 现状 | 出处 |
|------|------|------|
| 代码量 | 18,934 行 Vue/TS，44 个 `.vue` | 仓库统计 |
| 刷新 | 单产线页 30 s 轮询；告警中心 30 s | `ProductionLinePage.vue:1006`、`services/alertMonitor.ts:100` |
| 行数 | 默认 500 行/次 | `production.ts:96-108` |
| 图表 | ECharts 在前端聚合，不依赖后端聚合接口 | 各产线页 |
| 契约 | 依赖中文列名做展示；列名来自 API 的 `custom_name` | `production.ts`、`db_query_config.json.columns` |

### 1.6 部署

- nginx 监听 :80，`upstream fastapi_backend` → `proxy_pass /api/`（`modbus_test_single/nginx-1.26.3/conf/nginx.conf:48-76`）。
- 采集与 API 由 NSSM/看门狗脚本拉起，`watch_apps.cmd`、`services_manager.bat`。
- 现场 TDengine：`192.0.2.128:6030`（本机评估时不可达，超时）。

### 1.7 数据量推算（关键未知项）

实测单行宽度（DuckDB，77 列，随机数、无压缩红利）：**约 445 B/行**（1M 行 = 442 MB；10.13M 行 = 4.5 GB）。以此推三种场景：

| 场景 | 触发寄存器变化频率 | 行/天 | 日增（445 B/行） | 年增 | 10 年（当前 KEEP 3650） |
|------|--------------------|-------|------------------|------|--------------------------|
| A 产线节拍型（大概率） | 每 5 s | 155,520 | 69 MB | 25 GB | 252 GB |
| B 每 1 s | 1 s | 777,600 | 346 MB | 126 GB | 1.26 TB |
| C 压测上限（每周期都变） | 0.1 s | 7,776,000 | 3.46 GB | 1.26 TB | 12.6 TB |

结论很直接：

- A/B 场景，DuckDB 单文件 + 月分区完全够用；
- C 场景，任何单文件方案都不成立，必须"分区文件 + 汇总层 + 滚动删除"；
- **当前 `KEEP 3650` 的十年保留，在 DuckDB 里没有对应物**，必须自己实现，这是硬改造项。

---

## 2. nsh 核实结果（单列，需你确认）

### 2.1 核实到的证据

| 检查项 | 结果 |
|--------|------|
| `nsh` 可执行文件 | `C:\Users/user\AppData\Local\nsh\bin\nsh.exe`（约 99 MB 本体 + 旧版 updater 文件） |
| 版本 | `nsh 0.9.0 (24aaed6)` |
| 帮助文本 | `init/build/test/check/dev/package/run/keygen/upgrade/add/component/publish` 等，自称 "Build and run nsh apps" |
| 初始化模板 | `--template ts`（TSX，跑在 QuickJS）/ `rust`（纯 Rust）/ `mixed`（TSX + 自建 Rust crate） |
| 运行时组件 | `nsh component list`：`android / web / gpui / tui / windows-linker` **均未安装** |
| 官方文档 | nsh.dev：CLI 把 `App.tsx` 编译为字节码，引擎线程跑 QuickJS，主线程应用原生视图；支持 Rust 全原生应用 |
| 仓库内 nsh 痕迹 | **0 处**：无 `nsh.json`、无 `.tsx` 入口、无 nsh 依赖、无相关脚本 |
| 仓库内 Nushell 痕迹 | **0 处**：无 `*.nu`、无 `nu -c`；本机 PATH 无 `nu` |
| DuckDB 依赖 | 无（`pyproject.toml` 无 duckdb，本机也未安装） |

### 2.2 nsh 是什么（结论）

**nsh = Native Shell（nsh.dev），一个原生应用框架，不是一个 shell，也不是脚本层。**

- 应用用 TSX 写，业务跑在 QuickJS，UI 走原生控件；需要性能/系统能力时加 Rust crate（`nshm`）。
- 目标平台：Win32 / macOS(AppKit) / Linux(GTK) / GPUI / TUI / 浏览器 / 移动端。
- 交付物是**安装包**（`nsh package`），不是网站。
- 没有 Python 运行时；CLI 未见 HTTP 服务端命令；未见内置数据库模块（要 DuckDB 得走 mixed 模式的 Rust crate，未验证）。

因此"用 Nushell 一类结构化 shell 替代 Python 采集层"这个假设**不成立**，实际含义只能是"用 nsh 原生应用框架重写前端/整应用"。

### 2.3 nsh 在方案中的三种角色

| 角色 | 做法 | 收益 | 代价 | 建议 |
|------|------|------|------|------|
| R1 只做桌面客户端 | nsh 应用调现有 FastAPI | 桌面端体验、可离线缓存 | 前端重写一遍，后端不动 | 可作为 PoC |
| R2 客户端 + 内嵌只读 DuckDB | nsh Rust crate 直接打开只读副本/Parquet | 离线看板、报表不依赖 API | 需解决副本同步与新鲜度 | **推荐试点** |
| R3 全栈重写 | 采集线程 + DuckDB + UI 同进程 | 单机单进程最"干净" | 重写 6.8 万行代码、失去浏览器多端 | 现阶段不建议 |

### 2.4 需要你确认的一个问题

> 你说的 **nsh**，是指本机已装的 **Native Shell（nsh.dev）原生应用框架**，还是别的工具（比如 Nushell、或某个内部叫 nsh 的采集脚本）？

这决定报告第 8 节的工作量是否需要重算：若是"结构化脚本层"，评估对象只剩采集层，工作量会从"人月起"降到"人周级"，结论也会变成"低风险可行"。

---

## 3. 逐维度评估

| # | 维度 | 现状基线 | DuckDB 表现 | 判定 | 必须的改造 |
|---|------|----------|-------------|------|------------|
| 1 | 写入吞吐与并发 | 理论 90 次 INSERT/s；实测单行自动提交 244 行/s | 批量 100 行 1,855 行/s；向量化 269k 行/s | **够用，但不能沿用单行写** | 采集侧改 1 s 批量写；禁止每点一次 INSERT |
| 2 | 数据量增长与保留 | `KEEP 3650` 自动过期 | 无 TTL，删除不缩文件（实测 1M 行删除后仍 4.5 GB） | **需自建** | 月分区文件 + 汇总表 + 定时轮换/重建 |
| 3 | 时间范围聚合 | 后端不下采样，全量行给前端 | 1 天窗口 86,400 行聚合 4 ms；10M 行 count 0.8 ms | **明显更强** | 借机把下采样移到后端，减少传输 |
| 4 | Web 多客户端并发读 | nginx + 单 API 进程，8 条线 30 s 轮询 ≈ 0.3 req/s | 同进程 3 读 + 1 写：p50 11.8 ms / p95 24.5 ms，零冲突 | **够用** | 读连接池；避免长事务持锁 |
| 5 | 单写多读归属 | 采集、API 两进程各连 TDengine | 跨进程读写被文件锁拒绝（Windows 实测）；2.0 的 Quack 才支持多进程写 | **架构级冲突** | 见第 5 节 T1–T4 拓扑选型 |
| 6 | 崩溃/断电完整性 | TDengine WAL + 服务端 + 备份 SOP | WAL 可回放；无副本、无 HA，单文件损坏=全量风险 | **弱于现状** | UPS + 定期 checkpoint 副本 + 恢复演练 |
| 7 | 历史数据迁移 | 十年历史，行数未知 | 中文标识符、两段式 `db.table`、反引号、`DESCRIBE/SHOW` 均可用（实测） | **可做，量未知** | taosdump/CSV → Parquet → DuckDB；先抽样 |
| 8 | 备份与运维 | `tdengine_backup_manager.py`、备份恢复 SOP、服务化 | 文件级复制/`EXPORT DATABASE`，无增量、无服务端 | **更简单也更脆** | 重写备份脚本；固定维护窗口 |
| 9 | 生态与可维护性 | Python 全家桶（pandas/reportlab/openpyxl/APScheduler/PyQt） | SQL 强、生态薄；无 Python 库 | **替换成本高** | 报表/PDF/Excel/调度需重写或保留 Python |

### 3.1 写入吞吐

- 现网写入是"一次采样一条 `INSERT`"，9 台设备在 0.1 s 周期下就是 90 次/s。
- 实测 DuckDB 单行自动提交只有 **244 行/s**（每次约 4 ms），90 次/s 已占用约 37% 写入能力，且会与查询抢锁。
- 改成每设备每 1 s 批量写（一次 1–100 行），实测 1,855 行/s；用 `INSERT ... SELECT`/Appender 可到 269k 行/s。
- **结论**：吞吐不是问题，写入模式是问题。这一项改造成本很低（采集侧 `write_to_tdengine_sync` 一个函数），收益是避免"越跑越卡"。

### 3.2 数据量增长与保留

- TDengine 靠 `KEEP 3650` 自动过期，运维零成本；DuckDB 没有等价能力。
- 实测：删 100 万行耗时 <0.1 s，但文件仍是 4.5 GB，`VACUUM` 也不回收（DuckDB 的删除只标记，空间靠重写）。
- 可行形态：`month=2026-12.duckdb` 一月一文件 + `rollup_1m` / `rollup_1h` 汇总表 + 到期删文件。查询用视图 `UNION ALL` 或 `ATTACH` 多库。
- 保留十年在 A 场景是 252 GB / 120 个文件，可运维；C 场景不可行，必须缩短保留或只留汇总。

### 3.3 时间范围聚合

- 现网后端**根本不做聚合**：接口返回 500 行原始数据，图表在前端算。所以"聚合性能"目前不是瓶颈，换 DuckDB 也不会立刻变快。
- 但一旦把统计导出、月报、年报搬到后端（现在走 pandas 全量拉取），DuckDB 的列存优势明显：10M 行单日聚合 4 ms。
- 建议借这次改造把"前端算图"改成"后端给 1m/1h 聚合"，行数降 2–3 个数量级，弱网现场也会更稳。

### 3.4 Web 多客户端并发读

- 规模：8 条产线 × 30 s 刷新 ≈ 0.3 请求/s，加上告警 10 s、报表偶发，压力极小。
- 实测同进程 3 个读线程 + 1 个写线程：读 p50 11.8 ms、p95 24.5 ms，3877 次读零失败。
- **结论**：只要"一个进程内多连接"就够，不需要服务端。真正的限制来自第 5 项（跨进程），不是并发量。

### 3.5 单写多读归属（最关键）

- DuckDB 官方并发模型：单进程读写 + 进程内 MVCC；只读模式下可多进程，但**有写进程时不行**；多进程写要走 Quack 远程协议（1.5.3 首发，2.0 打磨为客户端-服务器形态）。
- 本机实测（Windows）：写连接持有时，另一个进程**即使 `read_only=True`** 也打不开，报"另一个程序正在使用此文件"；写进程关闭后只读打开正常，能读到 113.2 万行。
- 现网正是"采集进程写 + API 进程读"，**直接照搬会起不来**。必须选第 5 节的拓扑。
- 更麻烦的是现在有 **5 个独立连接所有者**：采集主连接（`database.py`）、表合并器（`table_merger.py:116` 自建 taos 连接）、告警线程（`alert_monitor.py:526,667`）、报表调度（`report_scheduler.py`）、API 每请求（`production.py:528`）。DuckDB 下必须收敛成"一个写者 + 多读连接"，否则第二个写者直接报锁。

### 3.6 崩溃与断电完整性

- DuckDB 有 WAL，崩溃后重开会回放并 checkpoint（官方文档），不会出现"半个事务"。
- 但有三个现实缺口：
  1. 单文件、无副本，磁盘坏块/误删 = 全量丢失；
  2. 断电时未落盘的最后若干事务可能丢（可用性语义弱于"服务端 + 副本"）；
  3. 文件锁意味着"边写边备份"必须先停写或 `EXPORT DATABASE`，备份窗口会打断采集。
- 现场是产线环境，断电不是假设。**没有 UPS + 每日副本，不建议把唯一数据源换成 DuckDB。**

### 3.7 历史数据迁移

- 好消息：现有 SQL 几乎全是标准 `SELECT/WHERE/ORDER BY/LIMIT`，没有 `INTERVAL`、`LAST_ROW`、`PARTITION BY` 这类 TDengine 专有聚合（全仓扫描 0 命中）。
- 方言实测可用：中文表名/列名（`"包装重量(kg)"`）、反引号、两段式 `modbusdb.cp5_1`、`date_trunc`、`strftime`、`SHOW TABLES`、`DESCRIBE`。
- 需要改的点：`taos` 驱动调用 39 处、`DESCRIBE` 9 处、`SHOW` 3 处、`SERVER_VERSION` 3 处、`information_schema` 6 处，以及 `NCHAR→VARCHAR` 类型映射。
- 真正的未知是**数据量**：现场库不可达，无法估算导出时长与目标库大小。这是阶段 0 的第一件事。

### 3.8 备份与运维

- 变简单的部分：没有 6030 端口、没有服务端进程、没有 taosdump 版本兼容问题；备份就是"停写 + 复制文件"，恢复就是"换文件"。
- 变复杂的部分：
  - 没有增量备份与时间点恢复；
  - 删除不回收空间，需要周期性重建；
  - 单写意味着"重建/压缩"必须停机或切副本；
  - 现有 `tdengine_backup_manager.py`（22 KB）、`备份恢复SOP.md`、监控脚本全部要重写。

### 3.9 生态与可维护性

- 保留 Python：只需替换 SQL 层，pandas/reportlab/openpyxl/APScheduler/PyQt 全部可留。
- 改用 nsh：这些库全部不可用，PDF/Excel/调度/JWT/配置 GUI 都要在 Rust/TSX 里重做，且团队需要新技能栈。
- 这一项是方案 B 的主要成本来源，也是"技术上能做"与"工程上划算"的分界。

---

## 4. 本机实测（DuckDB 2.0.1）

环境：Intel Core Ultra 9 285H（16C/16T）、31.4 GB RAM、NVMe SSD、Windows、Python 3.14.5、DuckDB 2.0.1。表结构：`ts TIMESTAMP` + 76 列（60 DOUBLE / 10 BIGINT / 6 VARCHAR），贴近生产 77 列宽表。

### 4.1 写入

| 测试 | 结果 | 说明 |
|------|------|------|
| 向量化导入 100 万行 | 3.58 s（279,132 行/s） | `INSERT ... SELECT FROM range()` |
| 再导入 900 万行 | 33.4 s（269,223 行/s） | 累计 10.13M 行 |
| 单行自动提交 | **244 行/s** | 每次 4.1 ms；现网 90 次/s 占 37% |
| 批量 100 行/语句 | 1,855 行/s | Python 参数绑定开销为主 |
| CHECKPOINT（4.5 GB） | 1.16 s | 停机/维护窗口成本可接受 |

### 4.2 查询

| 查询 | 1.15M 行 | 10.13M 行（4.5 GB） |
|------|----------|---------------------|
| 最近 500 行（`ORDER BY ts DESC LIMIT 500`） | 26.7 ms | 37.3 ms |
| 单日聚合（86,400 行，count+avg） | 1.5 ms | 4.0 ms |
| 1 小时窗口 500 行 | 9.0 ms | 14.6 ms |
| `count(*)` 全表 | — | 0.8 ms |

注：`ts` 无索引时"最近 500 行"是列扫描，随行数缓慢增长；实测 10 倍数据只涨 40%，可接受。若要求稳定 <20 ms，可加 `ts` 索引或按时间分区。

### 4.3 并发与锁

| 测试 | 结果 |
|------|------|
| 同进程 1 写 + 3 读 | 读 p50 11.8 ms、p95 24.5 ms，3,877 次读，写入 0 错误 |
| 跨进程只读（写进程持有文件） | **失败**：`IO Error: Cannot open file ... 另一个程序正在使用此文件` |
| 写进程关闭后再只读打开 | 成功，读到 1,132,000 行 |

### 4.4 保留与删除

| 测试 | 结果 |
|------|------|
| `DELETE` 约 100 万行 | <0.1 s |
| 删除后文件大小 | 4.5 GB → 4.5 GB（不变） |
| `VACUUM` | 0.0 s，文件仍 4.5 GB |

结论：删除便宜、回收不自动，保留策略必须做成"按月分文件 + 整文件淘汰"。

### 4.5 方言兼容（针对现有代码）

| 语法 | 结果 |
|------|------|
| 中文表名/列名 `"包装重量(kg)"` | 可用 |
| 反引号 `` `ts` `` | 可用（现有代码少数位置用反引号，可少改） |
| 两段式 `modbusdb.cp5_1` | 可用（ATTACH 后） |
| `SHOW TABLES` / `DESCRIBE t` / `version()` | 可用 |
| `date_trunc` / `strftime` / `LIMIT ... OFFSET` | 可用 |

---

## 5. 单写多读：四种拓扑

| 拓扑 | 结构 | 优点 | 缺点 | 适用 |
|------|------|------|------|------|
| **T1 单进程合并** | FastAPI 进程内起采集线程，采集与查询共用一个 DuckDB | 最简单，天然满足单写；进程内 MVCC，读不阻塞 | API 崩溃=采集中断；采集与 Web 生命周期绑定 | 单机、可接受短暂停采 |
| **T2 写进程 + 只读副本** | 采集写主库；API 读 `EXPORT DATABASE`/Parquet 副本 | 两进程解耦，采集独立 | 副本有延迟（分钟级）；导出本身耗 IO | 看板允许分钟级延迟 |
| **T3 Quack 服务端** | 一个 DuckDB 进程开 Quack，采集与 API 都当客户端 | 保留两进程、真并发 | 引入服务端（运维复杂度回到 TDengine 水平）；Quack 2026 新特性，成熟度未知 | 需要多写者时 |
| **T4 采集写 Parquet + 查询层** | 采集按小时/设备追加 Parquet；API 用 DuckDB 读 Parquet + 写自己的汇总库 | 追加天然单写；Parquet 可直接备份/迁移；查询与写入物理分离 | 小文件管理、schema 演进、无更新语义 | **生产推荐**（配合 T1 做汇总） |

推荐组合：**T4 存原始数据 + T1 管汇总/告警**。原始数据只追加，谁写谁负责；汇总、告警、配置这些小表放一个可写 DuckDB，由单一进程持有。

---

## 6. 关键风险清单

### P0（不解决就不能上线）

| 风险 | 触发条件 | 影响 | 缓解 | 验证 |
|------|----------|------|------|------|
| 单写多读冲突 | 采集与 API 分属两进程；现有 5 个连接所有者 | 第二个进程打不开库，看板全黑 | 选 T1/T2/T4；把表合并、告警、报表写入收敛到同一写者 | 双进程启动演练 |
| 保留策略缺失 | 沿用 `KEEP 3650` 思路 | 单文件涨到 TB 级，checkpoint/备份不可用 | 月分区 + 汇总 + 滚动删除 | 12 个月数据演练 |
| 历史迁移量未知 | 现场十年数据 | 迁移窗口失控、磁盘不足 | 阶段 0 先 `COUNT(*)`、抽样导出 | 现场只读查询 |
| 断电/单文件损坏 | 无 UPS、无副本 | 全量数据丢失 | UPS + 每日 checkpoint 副本 + 异地拷贝 | 拔电/杀进程演练 |
| nsh 全栈重写范围失控 | 直接按 B 方案开工 | 半年不上线，现网无人维护 | 只做 R2 PoC，不碰主链路 | PoC 验收 |

### P1（影响体验或可维护性）

| 风险 | 说明 | 缓解 |
|------|------|------|
| 单行写入模式 | 90 次/s 占 37% 写能力，查询被拖慢 | 采集侧改 1 s 批量 |
| 告警写入归属 | `alerts` 表由 API 线程写，若采集另进程写原始表则两写者 | 统一写者或用 T4 |
| 导出分页退化 | CSV 导出用 `LIMIT/OFFSET`，大表越翻越慢 | 改 keyset 分页或 `COPY TO` |
| 列发现适配 | `DESCRIBE`/`SHOW`/`SERVER_VERSION`/`information_schema` 共 21 处 | 适配层 + 回归用例 |
| 宽表 DDL 维护 | 77 列 × 多产线，DDL 靠配置生成 | 复用现有 `build_tdengine_fields` 逻辑生成 DuckDB DDL |

### P2（长期）

| 风险 | 说明 |
|------|------|
| nsh 0.9.0 生态新 | 无数据库模块、无服务端、Windows 打包组件未安装 |
| 团队技能栈 | TSX/Rust 无现成经验，交接风险高 |
| 工具链绑定 TDengine | 契约检查、备份、监控、PyQt 配置工具均需改 |
| 运维文档失效 | `系统完整数据流.md`、`运维手册.md`、`备份恢复SOP.md` 需重写 |

---

## 7. 分阶段改造路线

| 阶段 | 目标 | 主要产出 | 验收 Gate | 回滚 |
|------|------|----------|-----------|------|
| **P0 事实核对（3–5 人日）** | 把未知量测出来 | 现场各表行数/日增、触发寄存器变化频率、DuckDB 真实 schema 压测、nsh+duckdb-rs spike | 有日增行数与年增 GB 的实测值；nsh 能打开 DuckDB 文件 | 无（只读） |
| **P1 旁路分析（8–12 人日）** | 不动主链路，先让 DuckDB 产生价值 | 夜间 ETL/TDengine→Parquet→DuckDB；报表与统计导出走 DuckDB；对账脚本 | 7 天对账 0 差异；月报生成时间下降 ≥50% | 删除旁路任务即可 |
| **P2 影子读库（10–14 人日）** | 验证查询层可替换 | SQL 方言适配层、连接管理、只读看板灰度 | 32 个 `/api` 契约回归通过；8 线并发 P95 <300 ms | 切回 TDengine 连接串 |
| **P3 写入切换（10–15 人日）** | 采集改批量、选拓扑落地 | T4/T1 实现、保留与轮换、备份脚本 | 连续 72 h 无丢点；断电演练可恢复 | 保留 TDengine 双写 2 周 |
| **P4 下线与桌面端（可选，10–15 人日）** | 去 TDengine；nsh 客户端 PoC | 迁移历史、停双写、nsh 单页客户端 | 历史可查、看板一致、安装包可分发 | 保留冷备库 1 个月 |

硬性顺序：**P0 不做完，不要开工 P3**。现在连"一天多少行"都不知道，任何容量结论都是猜的。

---

## 8. 工作量估算

### 8.1 分方案估算

| 方案 | 范围 | 人日 | 折合（1 人） | 主要不确定性 |
|------|------|------|--------------|--------------|
| A0 旁路分析 | ETL + 报表切换 + 对账 | 8–12 | 2–3 周 | 历史导出耗时 |
| A1 存储替换 | A0 + 方言适配 + 拓扑改造 + 保留/备份 + 回归 | 40–59 | 2–3 个月 | 现场行数、断电演练 |
| B 全栈重写 | A1 + nsh 前端/后端重写（6.8 万行） | 100–160 | 5–8 个月 | 团队 Rust/TSX 熟练度 |
| C 仅 nsh 客户端 | 单页 + 总览 + 告警 | 10–15 | 2–3 周 | duckdb-rs 在 nsh 内可用性 |

### 8.2 估算依据

| 工作包 | 依据 | 人日 |
|--------|------|------|
| 采集侧改造 | `database.py` 1,405 行中写库路径 + 去重/合并逻辑 | 8–12 |
| 查询层适配 | FastAPI 26,205 行、32 个 `/api`、21 处元信息 SQL | 12–18 |
| 报表/导出 | `report_scheduler.py` 3,244 行 + `reports.py` 1,605 行 + pandas/PDF/Excel | 8–12 |
| 保留与备份 | 月分区、rollup、备份脚本、恢复演练 | 6–9 |
| 前端契约回归 | 18,934 行、44 个 `.vue`、中文列名依赖 | 6–8 |
| nsh PoC | 单页 + 打包 + 读副本 | 10–15 |

估算口径：熟悉本仓库的 1 名后端 + 1 名前端并行；若由不熟悉 TSX/Rust 的团队做 B 方案，上浮 50%。

### 8.3 不建议做的事

- 不建议一次性把十年历史全量迁到单文件 DuckDB。
- 不建议在 nsh 里重写 PyQt 配置工具（现场管理员已习惯，收益为零）。
- 不建议为了"技术统一"改中文列名或子表名（三端契约会全断）。

---

## 9. 未验证项与阻塞

| 项 | 状态 | 影响 | 怎么补 |
|----|------|------|--------|
| 现场 TDengine 行数/表大小 | **未取得**（`192.0.2.128:6030` 超时） | 容量、迁移窗口、保留策略全部依赖它 | 现场执行 `SELECT COUNT(*)`、`SHOW TABLE DISTRIBUTED`/数据目录大小 |
| 触发寄存器真实变化频率 | 未测量 | 决定日增行数是 15 万还是 780 万 | 采集日志统计 `global_store_count`/跳过率，或查库按天计数 |
| 生产数据压缩比 | 未测（实测用随机数，压缩最差） | 磁盘占用可能高估 2–4 倍 | 用一周真实数据导出后测 |
| nsh + duckdb-rs 可行性 | 未做 spike | R2 方案成立与否 | 2 天内做 mixed crate 编译 + 读文件 |
| nsh Windows 打包 | 组件未安装 | 分发方式未定 | `nsh component add windows-linker` 后试打包 |
| Quack 协议成熟度 | 未评估 | T3 拓扑风险 | 只在小规模试验环境验证 |
| 断电/杀进程恢复 | 未演练 | 数据完整性结论未闭环 | 测试机拔电 + WAL 回放验证 |
| 现有 SQL 全量兼容 | 未逐条跑 | 可能漏改方言 | 阶段 P2 建 32 个端点的回归集 |

---

## 10. 附录：证据索引

### 10.1 仓库文件

| 事实 | 位置 |
|------|------|
| 库精度与保留 `KEEP 3650` | `ModbusToDB/modbus_collector/database.py:293` |
| 超级表/子表/TAG 生成 | `database.py:300-347`、`532-547` |
| 单语句多行 `INSERT` | `database.py:1314` |
| 采样循环与设备计时 | `modbus_collector/main.py:605-625` |
| 全局去重与强制间隔 | `processing/global_dedup.py:62-121` |
| 合并表 1 s / 100 ms | `processing/table_merger.py:460-492` |
| 采样 0.1 s、9 设备、触发寄存器 | `ModbusToDB/modbus_config.json` |
| 11 张表、77 列、默认 500 行 | `Fastapi/db_query_config.json` |
| 每请求建连、原始行查询 | `Fastapi/api/production.py:525-573` |
| 导出 5000 行/批 | `Fastapi/api/analytics.py:287,517` |
| 告警 10 s 轮询、60 s 冷却 | `Fastapi/services/alert_monitor.py:45,54` |
| 表合并器自建连接 / 告警线程由 lifespan 启动 | `processing/table_merger.py:116`、`run_fastapi.py:59-66`、`CLAUDE.md:225,283` |
| 报表全量查询 + pandas | `Fastapi/services/report_scheduler.py:2707-2750` |
| JWT 硬编码密钥 | `Fastapi/api/auth.py:14` |
| 前端 30 s 刷新 | `apps/web-ele/src/views/production/_shared/ProductionLinePage.vue:1006` |
| 依赖清单（无 duckdb） | `pyproject.toml` |
| nginx 反代 | `modbus_test_single/nginx-1.26.3/conf/nginx.conf:48-76` |

### 10.2 外部依据

| 主题 | 来源 |
|------|------|
| DuckDB 并发模型（单进程 MVCC；只读多进程；2.0 Quack 支持多进程写） | https://duckdb.org/docs/stable/connect/concurrency |
| DuckDB 崩溃恢复与 WAL 回放 | https://duckdb.org/docs/stable/guides/troubleshooting/crashes |
| nsh 架构（TSX→字节码、QuickJS、Rust 原生） | https://nsh.dev/docs/architecture |
| nsh 应用结构（`nsh.json`、Rust crate） | https://nsh.dev/docs/project-structure |
| nsh CLI 版本与命令 | 本机 `nsh --version` / `nsh --help` / `nsh component list` |

### 10.3 本机实测环境

| 项 | 值 |
|----|-----|
| DuckDB | 2.0.1（Python wheel） |
| CPU / 内存 / 磁盘 | Ultra 9 285H（16C/16T）/ 31.4 GB / NVMe SSD |
| 系统 | Windows，Python 3.14.5 |
| 表结构 | 1 时间列 + 76 业务列（60 DOUBLE / 10 BIGINT / 6 VARCHAR） |
| 数据规模 | 1.15M 行（473 MB）、10.13M 行（4.5 GB） |

---

**一句话给决策者**：DuckDB 能接住这个系统的读写量，但接不住"两进程 + 十年保留 + 无人值守"这三件事；nsh 是原生应用框架，不是脚本层，用它重写等于换产品形态。先做旁路分析（2 周），再决定是否换存储；nsh 只做桌面客户端试点。
