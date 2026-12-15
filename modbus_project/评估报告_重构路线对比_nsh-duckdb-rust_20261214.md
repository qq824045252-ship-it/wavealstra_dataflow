# wavealstra_dataflow 重构路线评估：维持现状 / nsh + DuckDB / Rust

> 修订（2026-12-14，客户约束）：现场为 Windows 实体机（宿主）+ 其中唯一一台 Ubuntu 虚拟机（仅跑 TDengine）；客户不接受 Linux 实体机，断电后 TDengine 难以恢复，且网页看板常被关闭。据此新增《评估报告_单机一体化修订_20261214.md》：单机单进程方向成立，但存储应为“追加段 + 可重建 DuckDB 查询层”，并建议先做 Python 单进程（64–91 人日）而非直接重写。本文的 nsh/DuckDB/Rust 技术结论不变。

- 评估对象：`modbus_project`（ModbusToDB 采集 → TDengine → FastAPI → web-ele）
- 评估日期：2026-12-14
- 本轮新增：按 Google `migrate-to-rust` skill 的 Stage 0 → 1 → 2 流程评估 Rust 路线
- 关联文档：`评估报告_nsh_duckdb重构可行性_20261214.md`（nsh + DuckDB 详版，结论不变，本文整合其要点）
- 证据口径：仓库代码与配置为原文；DuckDB 与 Rust 工具链为本机实测；现场 TDengine 不可达，行数未取得

---

## 0. 三方案对比与推荐

### 0.1 一页对比

| 维度 | 维持现状（TDengine + Python + Vue） | nsh + DuckDB | Rust 重写（migrate-to-rust） |
|------|--------------------------------------|--------------|------------------------------|
| 交付形态 | 浏览器多端 + nginx | 原生桌面应用（Win32/移动），或仅客户端 | 后端/采集二进制 + 保留现有 Vue |
| 改动面 | 0 | 全栈或存储层 | 可选：内核 → 写库层 → 采集 → API |
| 性能收益 | 基线 | 查询快、写入需批量化；保留策略自建 | **IO 密集，端到端收益低**（CPU 仅占单周期约 1–10%） |
| 主要风险 | 报表慢、契约复制、TDengine 运维 | 单写多读、十年保留、nsh 生态新 | 业务状态机对拍、TDengine 连接器停更、团队技能 |
| 工作量 | 0 | A0 旁路 8–12；A1 替换 40–59；B 全栈 100–160 人日 | 试点 15–20；含采集 33–46；全后端 90–140 人日 |
| 团队要求 | Python | TSX/Rust + DuckDB | Rust + 异步 IO + 测试工程 |
| 结论 | **主线不动** | 有条件可行，**只建议 A0 或客户端 PoC** | 有条件可行，**只建议内核/写库层试点** |

### 0.2 推荐排序

1. **维持现状 + 定点优化**（0 人日，风险最低）。现有链路正确，痛点集中在报表、契约复制与运维，不在数据库本身。
2. **Rust 纯函数内核 + 写库层试点**（15–20 人日）。命中 skill 的能力区（确定性对拍、测试覆盖），不改主链路、可随时回退。
3. **nsh + DuckDB 旁路分析 A0**（8–12 人日）。若报表/统计导出确实是当前最痛的点，性价比最高。
4. **nsh + DuckDB 存储替换 A1**（40–59 人日）。需先用现场行数证明容量可控，再谈拓扑改造。
5. **全栈重写**（nsh 100–160 人日；Rust 全后端 90–140 人日）。现阶段都不建议，理由见第 2、3 节。

### 0.3 决策树

| 你的真实痛点 | 选什么 | 理由 |
|--------------|--------|------|
| 月报/统计导出慢、历史查询卡 | A0 旁路分析（DuckDB 只读副本） | 不改链路，DuckDB 扫描快，2 周见效 |
| 采集进程不稳、逻辑难测、部署包大 | Rust 内核 + 写库层试点 | 可确定性对拍，风险可控 |
| 想看板变桌面端/离线 | nsh 客户端 PoC（R2） | 不碰采集与库 |
| TDengine 运维/授权/单机部署 | A1 存储替换 | 但必须先测行数与保留 |
| 只是"想统一技术栈" | 先不做 | 三端契约会全断，收益无法量化 |

---

## 1. 现状基线（三方案共用）

### 1.1 链路与契约

```mermaid
flowchart LR
    A[PLC 9 台] -->|0.1s 轮询| B[ModbusToDB]
    B -->|事件去重后 INSERT| C[(TDengine :6030)]
    B -->|1s 合并 pbp1+pbp2| C
    D[FastAPI :8000<br/>32 个 /api] -->|SELECT 原始行| C
    E[web-ele / nginx :80] -->|HTTP| D
```

| 项 | 现状 | 出处 |
|----|------|------|
| 采样 | 9 设备 × 0.1 s，事件去重（触发寄存器变化才写），`max_interval=0` | `modbus_config.json`；`global_dedup.py:62-121` |
| 写入 | 每设备每周期一条 `INSERT`，单语句多行 | `database.py:1314` |
| 存储 | `PRECISION 'ms'`、`KEEP 3650`、超级表 + 子表 + 11 TAG | `database.py:293-347,532` |
| 查询 | 每请求建连，取 500 行原始数据，无后端聚合 | `production.py:525-573` |
| 报表 | APScheduler + pandas + reportlab/openpyxl | `report_scheduler.py`、`reports.py` |
| 前端 | 30 s 轮询，ECharts 客户端聚合 | `ProductionLinePage.vue:1006` |

### 1.2 代码体量（skill 自带扫描器实测）

用 `telemetry.py scan-codebase --phase before` 扫描，排除 `build/dist/.venv`：

| 指标 | Fastapi | ModbusToDB |
|------|---------|------------|
| 文件数 / 代码行 | 42 / 20,589 | 40 / 17,877 |
| 注释占比 | 7.8% | 9.0% |
| 最大单文件（代码行） | 4,266（`fastapi_gui.py`） | 4,260（`Modbus_Tool.py`） |
| ≤400 行文件占比 | 64.3% | 60.0% |
| 最大嵌套深度 | 15 | 12 |
| 平均函数长度 | 33 行 | 24 行 |
| doc test | 0 | 0 |

补充：Vue/TS 18,934 行、44 个 `.vue`；`Fastapi` 原始行数 26,205，`ModbusToDB` 22,979（含空行/注释）；两处 4,000+ 行的文件都是 PyQt GUI，不是业务核心。

扫描器提示：`hazards_count` 的正则面向 C/C++（`->` 会命中 Python 类型注解），本项目的 16/6 不能当作真实内存风险，仅作参考。

### 1.3 数据量推算

实测单行宽度约 445 B（DuckDB，77 列，随机数据）：

| 场景 | 行/天 | 年增 | 10 年 |
|------|-------|------|-------|
| 每 5 s 触发一次 | 155,520 | 25 GB | 252 GB |
| 每 1 s | 777,600 | 126 GB | 1.26 TB |
| 每 0.1 s（压测上限） | 7,776,000 | 1.26 TB | 12.6 TB |

现场真实行数**未取得**（`192.0.2.128:6030` 超时），这也决定了 DuckDB 与 Rust 两条路线的容量前提。

### 1.4 维持现状：理由、风险、工作量

| 项 | 内容 |
|----|------|
| 理由 | 实时链路已验证；TDengine 的保留、并发、备份都有现成方案；团队与文档齐全 |
| 风险 | 报表全量拉取依赖 pandas（内存与耗时随历史增长）；契约复制在三端；TDengine 单点运维 |
| 阶段路线 | 只做局部优化：报表预聚合、契约检查进 CI、告警/监控补全 |
| 工作量 | 0（局部优化另计，5–10 人日） |

---

## 2. 方案 A：nsh + DuckDB（原结论保留）

### 2.1 结论

**有条件可行**：DuckDB 能承担存储与查询，nsh 不适合全栈重写。

| 子方案 | 内容 | 结论 | 人日 |
|--------|------|------|------|
| A0 旁路分析 | TDengine 不动，同步一份 DuckDB 只读副本给报表 | **推荐先做** | 8–12 |
| A1 存储替换 | DuckDB 取代 TDengine，保留 Python + FastAPI + Vue | 有条件可行 | 40–59 |
| B 全栈重写 | nsh 原生应用 + 内嵌 DuckDB | **现阶段不建议** | 100–160 |

### 2.2 关键证据（本机 DuckDB 2.0.1 实测）

| 项目 | 实测 |
|------|------|
| 批量导入 | 269k–279k 行/s |
| 单行自动提交 | 244 行/s（现网 90 次/s 占 37%） |
| 10.13M 行 / 4.5 GB 查询 | 最近 500 行 37 ms；单日聚合 4 ms；`count(*)` 0.8 ms |
| 同进程 1 写 + 3 读 | p50 11.8 ms / p95 24.5 ms，零冲突 |
| 跨进程只读（写进程持有） | **打不开**（Windows 文件锁） |
| 删除 100 万行 | <0.1 s，文件不缩（`VACUUM` 无效） |
| 方言 | 中文标识符、反引号、`db.table`、`DESCRIBE/SHOW` 均可用 |

### 2.3 nsh 核实

- 本机 `nsh 0.9.0`：Native Shell（nsh.dev）原生应用框架，TSX/QuickJS + Rust，**不是 shell**。
- 仓库内 0 处 nsh 痕迹、0 处 Nushell；无 `nsh.json`、无 `.nu`。
- 目标形态是桌面/移动安装包，替代浏览器多端需产品决策。
- 待你确认：你说的 nsh 是否就是这套框架（若是别的工具，本节结论需重算）。

### 2.4 风险与阶段

| 优先级 | 风险 | 缓解 |
|--------|------|------|
| P0 | 单写多读：现网 5 个连接所有者（采集、合并、告警、报表、API） | T1 单进程/T4 Parquet+汇总/Quack 三选一 |
| P0 | 十年保留无 TTL | 月分区 + rollup + 滚动删除 |
| P0 | 历史迁移量未知 | 先 `COUNT(*)` 与抽样导出 |
| P1 | 写入仍单行、导出 OFFSET 分页 | 批量化、keyset 分页 |
| P1 | nsh 生态新、Windows 打包组件未装 | 只做客户端 PoC |

阶段：P0 事实核对（3–5 人日）→ P1 旁路分析（8–12）→ P2 影子读库（10–14）→ P3 写入切换（10–15）→ P4 下线/桌面端（可选 10–15）。

### 2.5 工作量

A0 8–12；A1 40–59；B 100–160 人日。依据见详版：FastAPI 26,205 行、32 个 `/api`、报表 3,244 + 1,605 行、采集 22,979 行、前端 18,934 行。

---

## 3. 方案 B：Rust 重写（按 `google/skills` migrate-to-rust）

### 3.1 skill 事实与获取状态

| 项 | 结果 |
|----|------|
| 仓库 | `google/skills`（26,063 stars，2026-12-14 仍在更新） |
| 路径 | `skills/developers/migrate-to-rust` |
| 版本 | `migrate-to-rust` 1.0.1，publisher google |
| 文件 | `SKILL.md` 12,556 B；`references/pgo_and_telemetry_guide.md` 17,673 B；`references/infographic_template.html` 63,070 B；`scripts/telemetry.py` 42,399 B |
| 安装尝试 | `npx -y skills@latest add google/skills --skill migrate-to-rust --yes` 运行 120 s **无输出、无落盘**（项目内未生成 `.claude/skills`），判定为不可用 |
| 替代做法 | 直接 `curl` 上游四个文件到临时目录，按 SKILL.md 流程手工执行（符合你"装不上就手工"的要求） |
| 工具验证 | `python scripts/telemetry.py --help`、`init`、`scan-codebase` 在 Windows + Python 3.14.5 **实测可用**，本文 1.2 节数据即由其产出 |

skill 的硬性交付标准（原文归纳）：`#![forbid(unsafe_code)]` 编译通过、`cargo clippy` 0 警告、单元/集成/doc/`proptest` 测试 ≥95% 分支覆盖、A/B 差分在 N 个确定性种子与 epsilon 内一致、4 个基准阶段（`legacy_baseline`/`safe_rust`/`soa_simd`/`pgo_lto`）全部记录、最后产出 `migration_telemetry.json` 与 `migration_infographic.html`。

### 3.2 Stage 0：旧程序基线（Golden Output、耗时、峰值内存）

| 要求 | 本次完成情况 | 说明 |
|------|--------------|------|
| 确认旧程序构建/运行命令 | 已确认，未执行整机 | `uv run python ModbusToDB/run_collector.py`、`uv run python Fastapi/run_fastapi.py`（`CLAUDE.md:66-104`） |
| Golden Output（确定性种子） | **未完成** | 需"冻结时钟 + analog_data 模拟器 + 行级 NDJSON 落盘"三件套 |
| 耗时基线（写库路径） | **已完成** | 真实 `write_to_tdengine_sync` + 桩连接，2,000 周期，40 寄存器 |
| 峰值内存 | **已完成（局部）** | RSS 43.3 → 43.5 MB，仅写库路径，不含 pandas/GUI |
| 整机耗时/内存 | **未完成** | 缺 TDengine 与 PLC，无法跑端到端 |

写库路径实测（本机，`modbus_config.json` 的 CP5_1，40 寄存器，DB 调用打桩只统计 SQL）：

| 指标 | 值 |
|------|-----|
| 每周期耗时 p50 / p95 | **0.263 ms / 0.627 ms** |
| 单线程吞吐 | 3,800 周期/s |
| 每周期 SQL | 0.3 KB |
| 进程 RSS | 43.3 → 43.5 MB |

这组数字是 Rust 路线最重要的判断依据：**CPU 侧写库成本只有 0.26 ms/周期**。现场单次 Modbus 读通常 2–20 ms、一次 DB 写入 1–5 ms，CPU 占比约 1–10%。即使 Rust 把这段做到 10 倍快，端到端也只省 0.24 ms/周期，收益约 1–8%（典型场景 <2%）。

Stage 0 未完成部分的补测方案（建议 2–3 天）：

1. 给 `read_modbus_device` 注入可替换时钟（`now_ms()`），模拟器按固定种子产出寄存器序列；
2. 采集侧把"待写行"序列化为 NDJSON（`ts, table, field, value`），作为 golden 文件；
3. 同一输入分别喂 Python 采集与 Rust 内核，逐行对比；
4. 用 `psutil` 在稳定运行 10 分钟后采样 RSS 峰值。

### 3.3 Stage 1：依赖审计与架构蓝图

#### 依赖审计

| Python 依赖 | 用途 | Rust 对应 | 状态 |
|-------------|------|-----------|------|
| `pymodbus` | Modbus TCP | `tokio-modbus` 0.17.0（2025-10-22） | 可用 |
| `taospy` | TDengine 原生/REST | `taos` 0.12.3（**2024-06-06 停更**）或 REST/reqwest | **风险** |
| `duckdb`（拟引入） | 内嵌分析库 | `duckdb` crate 1.20001.0（2026-11-20） | 可用 |
| `fastapi/uvicorn` | HTTP API | `axum` 0.8.9 + `tokio` 1.54.2 | 可用 |
| `pandas` | 报表聚合 | `polars` / DuckDB SQL | 可用 |
| `reportlab/fpdf2` | PDF | `genpdf`/`printpdf` | 需重写版式 |
| `openpyxl` | Excel | `rust_xlsxwriter` | 可用 |
| `apscheduler` | 定时报表 | `tokio-cron-scheduler` | 可用 |
| `pyjwt` | 认证 | `jsonwebtoken` | 可用 |
| `PyQt6`（GUI） | 配置工具 | 不迁移 | **不建议** |

#### SoA/SIMD 蓝图：判定为"不适用"

skill 的 Stage 1 要求给出 Struct-of-Arrays 与 SIMD 内存布局。本项目的实际情况：

- 单周期计算量：40 个寄存器 × 解码/缩放/去重判断，实测 0.263 ms；
- 真正的耗时在等 PLC 响应、等 DB 写入、等 HTTP；
- 累加/批号是**有状态标量逻辑**，无法向量化；
- 宽表 77 列、单行写出，SoA 改造没有批量数组可对齐。

结论：蓝图第 2 节可以写，但必须明确标注 **"SoA/SIMD 对本项目端到端收益 ≈ 0"**，把精力放在状态机等价与错误语义上。这不是偷工减料，而是 skill 的适用边界。

#### 真正值得移植的部分

| 对象 | 现状问题 | 移植价值 |
|------|----------|----------|
| `processing/deduplication.py`、`global_dedup.py` | 全局可变状态、LRU 淘汰会静默丢历史 | 强类型状态机 + 单元测试，正确性可证 |
| `processing/batch.py`（910 行） | 批号生成/重置条件复杂，事故高发 | 纯函数 + 属性测试（proptest） |
| `processing/accumulation.py` | 跨设备重置、外部批号依赖 | 显式输入输出，去掉隐式全局 |
| `database.py` 的 schema 生成 | 由配置推导 DDL，易与 FastAPI 列错位 | 一处生成、可快照测试 |
| 错误处理 | 异常吞掉/重试分支多 | `Result` + 明确错误枚举 |

### 3.4 Stage 2：安全 Rust 与验证

| skill 要求 | 本项目可行性 | 备注 |
|------------|--------------|------|
| `#![forbid(unsafe_code)]` | **可行**（自研 crate 级） | 依赖内部 unsafe 不受影响 |
| 单文件 ≤400 行（硬顶 600） | 内核/写库层可行；GUI/报表不可行 | 4,000+ 行 PyQt 文件不宜硬拆 |
| `clippy` 0 警告 | 可行 | 需固定 toolchain |
| ≥95% 分支覆盖 | 需 `cargo-llvm-cov`（本机未装） | IO 代码需 trait 抽象后才可测 |
| 最多 5 轮自愈 | 单 crate 可行；全应用不现实 | 建议按 crate 分批 |
| A/B 差分（N 种子 + epsilon） | **需先做时钟注入**；浮点 1e-9，整数/字符串/批号 bit-exact | 本项目最大的准备工作 |
| 4 阶段基准 + PGO | PGO 需 `llvm-profdata`（本机缺失，可装 `llvm-tools-preview` 或用 `target-cpu` 回退） | 预计端到端 <5% |
| 产出 infographic | telemetry.py 已验证可运行 | 试点规模下有意义 |

关键判断：skill 的验证模型假设"纯函数 + 确定性种子"。本项目的采集链路含网络、时钟、DB 三个不确定性源，**必须先做确定性改造（时钟注入 + 模拟器 + sink）**，否则 A/B 对拍会在时间戳上全部失败。这项工作 2–3 天，是整个 Rust 路线的前置门槛。

顺序约束：PGO 必须放在 A/B 对拍通过之后（skill 的 Step 4），不能先调优再验证；否则测速结论会被"尚未对齐"的实现污染。

### 3.5 适配性边界

| 维度 | skill 强项 | 本项目 | 适配度 |
|------|-----------|--------|--------|
| 负载类型 | 计算密集（数值/循环/数组） | 外部 IO 密集（Modbus/DB/HTTP） | **低** |
| 优化手段 | SoA、SIMD、PGO、LTO | 主要瓶颈是网络与磁盘等待 | **低** |
| 对拍方式 | 确定性种子 + epsilon | 需时钟注入与状态重置 | 中（需改造） |
| 正确性收益 | 内存安全、无 UB | 业务状态机可测性 | **高** |
| 代码组织 | ≤400 行/文件、rustdoc | 现状 60% 文件 ≤400 行、注释 8–9% | 中高 |
| 前端 | 不涉及 | Vue 18,934 行 | **不适用** |
| 报表版式 | 不涉及 | PDF/Excel 版式 | 不适用 |

结论：**这个 skill 适合"采集业务内核 + 写库层"，不适合整机、更不适合前端。** 把 Vue/nsh 塞进这个流程只会得到一份好看但无意义的 infographic。

### 3.6 切入模块建议

| 候选模块 | 代码量 | 外部 IO | 对拍可行性 | skill 契合 | 人日 | 结论 |
|----------|--------|---------|------------|------------|------|------|
| `processing/` 内核（解码/转换/去重/批号/累加） | ~1,100 行 | 无 | 高（纯函数） | 高 | 10–14 | **首选** |
| `database.py` 写库层（schema + 行编码 + 批量写） | 1,405 行 | 可打桩 | 高（sink trait） | 中高 | 6–9 | **同批做** |
| 采集进程（main + modbus_client + watcher） | 2,190 行 | Modbus TCP | 中（需时钟注入） | 中 | 18–26 | 二期 |
| 查询 API（production/alerts/analytics） | ~4,000 行 | DB | 中（JSON 对拍） | 中 | 30–45 | 三期/可不做 |
| 报表 PDF/Excel | 4,849 行 | 文件 | 低（版式差异） | 低 | 25–35 | 不做 |
| `fastapi_gui.py`（PyQt） | 5,061 行 | Qt | 低 | 不适用 | — | 不做 |
| Vue 前端 | 18,934 行 | HTTP | 不适用 | 不适用 | — | 不做 |

推荐试点组合：**`processing/` + `database.py`**，理由：

1. 完全可在本地确定性复现，不需要 PLC/TDengine；
2. 覆盖最易出生产事故的业务逻辑（去重、批号、累加、列映射）；
3. 1,500 行 Python → 预计 4,000–6,000 行 Rust，2–3 周可交付；
4. 产出是库 + CLI（JSONL over stdio），现有 Python 采集器可先"旁路调用"，不必立刻换主进程；
5. 失败可回退：删掉旁路调用即可，零生产影响。

不建议首期动 `Modbus_Tool.py` / `fastapi_gui.py`：两个 4,000–5,000 行 PyQt 文件是 GUI，不是性能或正确性瓶颈，重写只会消耗预算。

### 3.7 前置环境要求

| 项 | 要求 | 本机状态（2026-12-14） |
|----|------|------------------------|
| 旧项目编译环境 | `uv` + Python ≥3.10 + `uv sync`（含 taospy） | uv 已装；Python 3.14.5；`.venv` **缺 taospy**，需联网 `uv sync` |
| 旧项目运行依赖 | TDengine :6030/:6041、`analog_data` 模拟器、NO_PROXY | TDengine 未装且现场不可达；模拟器在仓库 |
| Rust 工具链 | rustc/cargo（≥1.85） | rustc 1.97.1、cargo 1.102.0（第三方构建，建议换 rustup 官方） |
| 静态检查 | clippy、rustfmt | 已装（clippy 0.1.97） |
| PGO | `llvm-profdata` | **缺失**（无 `llvm-tools-preview`） |
| 覆盖率 | `cargo-llvm-cov` 或 tarpaulin | **缺失**，需 `cargo install` |
| 测试框架 | `proptest`（crates.io） | 需联网拉取 |
| telemetry.py | Python 3 | 3.14.5 实测通过（init + scan） |
| 磁盘/时间 | PGO 需 3–5 次代表负载；cargo 缓存 | SSD 237 GB 可用，满足 |

### 3.8 分阶段路线

| 阶段 | 内容 | Gate | 人日 |
|------|------|------|------|
| R0 基线工程 | 时钟注入、模拟器固定种子、golden NDJSON、RSS 采样；补 llvm-tools 与 cargo-llvm-cov | 同一输入两次运行 golden 完全一致 | 4–6 |
| R1 内核移植 | `df-core` crate：解码/转换/去重/批号/累加；`#![forbid(unsafe_code)]`；proptest | 0 clippy、≥95% 覆盖、10 个种子 A/B 全等 | 10–14 |
| R2 写库层 | `df-writer`：schema 生成、行编码、批量写 sink（NDJSON/TDengine/DuckDB） | 行级 bit-exact；1,000 行/批吞吐 ≥ Python 5 倍 | 6–9 |
| R3 旁路接入 | CLI JSONL 或 PyO3；单条产线灰度 | 连跑 72 h 无差异、可一键关闭 | 3–5 |
| R4 采集进程（可选） | tokio-modbus 版采集器，替换 ModbusToDB | 72 h 对拍 + 断网/重启演练 | 18–26 |
| R5 查询服务（可选） | axum 只读 API | 32 端点契约回归 | 30–45 |

硬性顺序：R0 的 golden 对拍没跑通，不要写业务代码——否则无法证明"新旧一致"。

### 3.9 风险清单

| 优先级 | 风险 | 影响 | 缓解 |
|--------|------|------|------|
| P0 | 状态机对拍不完整（去重/批号/累加） | 数据静默出错，最难发现 | 逐事件状态快照 + 双跑 2 周 + 差异告警 |
| P0 | TDengine Rust 连接器 `taos` 0.12.3 停更（2024-06） | 版本兼容/安全 | 先做 DuckDB/NDJSON sink；保留 REST 通道 |
| P0 | 缺少 Stage 0 整机基线 | "更快"无法量化 | 先补 R0，再谈优化 |
| P1 | 95% 覆盖 + 0 clippy 在 IO 代码难达成 | 验收卡壳 | trait 抽象 + 集成测试 + 记录例外 |
| P1 | 5 轮自愈预算不够跨模块问题 | 流程反复 | 按 crate 拆分，缩小单次范围 |
| P1 | PyO3/FFI 引入不安全边界 | 违背安全目标 | 优先 sidecar CLI（stdio JSONL） |
| P2 | 团队无 Rust 经验 | 交付质量波动 | 试点期结对评审 + 固定 toolchain |
| P2 | 中文列名/子表名契约漂移 | 三端错位 | 由配置生成 schema，快照测试 |

### 3.10 工作量

| 范围 | 人日 | 说明 |
|------|------|------|
| 试点（processing + writer，含 harness） | **15–20** | 推荐 |
| 试点 + 采集进程 | 33–46 | 可选 |
| 全后端（不含 GUI、不含前端） | 90–140 | 4.5–7 人月 |
| 前端 | 不适用本 skill | 若用 nsh 另计 30–45 |

估算依据：内核 1,100 行 + 写库 1,405 行 Python，按 3–4 倍膨胀为 Rust（含测试），加 R0 harness；采集进程 2,190 行、查询 API 约 4,000 行按 1.5–2 倍工作量估。团队无 Rust 经验时上浮 30–50%。

---

## 4. 三方案横向结论

| 判断 | 维持现状 | nsh + DuckDB | Rust |
|------|----------|--------------|------|
| 能否解决"报表慢" | 局部 | **能**（A0） | 能，但成本更高 |
| 能否解决"采集不稳/难测" | 局部 | 不能 | **能**（试点） |
| 能否改善"多端访问" | 保持 | **会变差**（桌面化） | 保持（保留 Vue） |
| 最大不确定性 | 历史数据增长 | 行数与保留 | 对拍完整性 |
| 建议 | 主线 | A0 / 客户端 PoC | 内核+写库试点 |

一句话：**这三个方案解决的是不同问题**。把 nsh 当"新前端"、DuckDB 当"新存储"、Rust 当"新后端"打包成一次重构，是当前最贵的选项，也是最难回退的选项。

---

## 5. 未验证项

| 项 | 状态 | 补法 |
|----|------|------|
| 现场 TDengine 行数/日增 | 未取得（连接超时） | 现场 `COUNT(*)`、数据目录大小 |
| 触发寄存器变化频率 | 未测 | 采集日志 `global_store_count`/跳过率 |
| 整机 Stage 0 基线（耗时/峰值内存） | 未测 | R0 harness + 模拟器 |
| Golden Output 一致性 | 未做 | 时钟注入 + NDJSON 对拍 |
| nsh 全栈 / duckdb-rs | 未做 spike | 2 天 mixed crate 试验 |
| `taos` crate 与新版本 TDengine 兼容 | 未测 | 试验环境验证或走 REST |
| PGO 实际收益 | 未测 | R2 后按 skill 跑 4 阶段 |
| 断电/杀进程恢复 | 未演练 | 测试机演练 |

---

## 6. 证据索引

### 6.1 仓库

| 事实 | 位置 |
|------|------|
| `KEEP 3650`、超级表/子表/TAG | `ModbusToDB/modbus_collector/database.py:293-347,532` |
| 单语句多行 INSERT | `database.py:1314` |
| 全局去重与 `max_interval` | `processing/global_dedup.py:62-121` |
| 合并表 1 s / 100 ms | `processing/table_merger.py:460-492` |
| 采样 0.1 s、9 设备、触发寄存器 | `ModbusToDB/modbus_config.json` |
| 11 张表、77 列、500 行默认 | `Fastapi/db_query_config.json` |
| 每请求建连、原始行查询 | `Fastapi/api/production.py:525-573` |
| 告警 10 s / 60 s 冷却 | `Fastapi/services/alert_monitor.py:45,54` |
| 报表全量 + pandas | `Fastapi/services/report_scheduler.py:2707-2750` |
| 构建/运行命令 | `CLAUDE.md:66-104` |
| 前端 30 s 刷新 | `ProductionLinePage.vue:1006` |

### 6.2 skill 与外部依据

| 主题 | 来源 |
|------|------|
| skill 主文件 | https://raw.githubusercontent.com/google/skills/main/skills/developers/migrate-to-rust/SKILL.md |
| 标准/蓝图/PGO/遥测规范 | https://raw.githubusercontent.com/google/skills/main/skills/developers/migrate-to-rust/references/pgo_and_telemetry_guide.md |
| 遥测 CLI | https://raw.githubusercontent.com/google/skills/main/skills/developers/migrate-to-rust/scripts/telemetry.py |
| 仓库信息 | https://api.github.com/repos/google/skills（26,063 stars，2026-12-14 更新） |
| DuckDB 并发模型 | https://duckdb.org/docs/stable/connect/concurrency |
| DuckDB 崩溃恢复 | https://duckdb.org/docs/stable/guides/troubleshooting/crashes |

### 6.3 本机环境

| 项 | 值 |
|----|-----|
| CPU / 内存 / 磁盘 | Ultra 9 285H（16C/16T）/ 31.4 GB / NVMe SSD |
| DuckDB | 2.0.1（Python wheel） |
| Rust | rustc 1.97.1、cargo 1.102.0、clippy 0.1.97 |
| Python | 3.14.5（telemetry.py 与 Stage 0 探针均在此版本运行） |
| 缺失组件 | `llvm-tools-preview`（无 `llvm-profdata`）、`cargo-llvm-cov`、`taospy` |

---

**给决策者的一句话**：nsh + DuckDB 能改善查询与桌面体验，Rust 能改善采集内核的可测性与部署形态，但两者都不解决"报表慢"和"契约复制"这两个真痛点——前者用 A0 旁路（2 周），后者用 Rust 内核试点（3 周）；全栈重写留到前两步给出数据之后。
