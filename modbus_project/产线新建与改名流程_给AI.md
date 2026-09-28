# 产线新建 / 改名流程（给 AI 与人共用）

> **用法**：下次让 AI 新建 PLC/产线或改名时，先说「按 `产线新建与改名流程_给AI.md` 执行」，并填好下方 **输入表**。  
> **权威背景**：`系统完整数据流.md`、`ModbusToDB/配置与字段命名约定.md`、`CLAUDE.md` / `AGENTS.md`。

---

## 0. AI 必读约束（先于任何改动）

1. **一条实时链**：PLC/模拟 → ModbusToDB → TDengine → FastAPI → web-ele；**前端不直连库/PLC**。  
2. **两类名字**  
   - **技术键**（稳定）：子表 `cp5_1`、寄存器 `name`、FastAPI `columns[].name` → **尽量不改**（已有历史数据）。  
   - **显示名**（可改）：`description` / `custom_name` / 产线标题 → **只改配置，少改代码**。  
3. **禁止**  
   - 复制整份 `cp5-1/index.vue`（~2000 行）当新线页。  
   - 把中文直接当寄存器 `name` / 入库列名。  
   - 无用户明确要求时：改算法、迁库表、删 `batch_state.json`、改 lockfile。  
   - 把 PBP 的 **pbp1/pbp2** 再挂成 FastAPI 查询产线（查询只暴露合并表 **`pbp`**）。  
4. **改完必跑**（仓库根目录）：  
   ```powershell
   uv run python tools/check_system_contract.py -v
   ```  
   **有 ERROR 不得当完成**。可选：  
   ```powershell
   uv run python tools/catalog_tool.py export
   uv run python tools/catalog_tool.py validate
   ```  
5. **Python 命令**用 `uv run python ...`；前端在 `vue-vben-admin-5.5.9` 用 `pnpm`。

---

## 1. 任务类型（AI 先判定，只走对应章节）

| 类型 | 用户说法示例 | 走哪一章 | 风险 |
|------|--------------|----------|------|
| **A. 新建产线/PLC** | 加一条线、新 PLC、新设备 | §2 | 中 |
| **B. 只改显示名** | 改中文表头、产线显示名、现场牌子 | §3 | 低 |
| **C. 改技术键/子表名** | 改库列名、改 sub_table、改设备派生表名 | §4 | **高** |
| **D. 合并线（如 PBP）** | 两台合成一条查询 | §5 | 中高 |

用户说不清时：**先问清类型与输入表，再改文件**。

---

## 2. 类型 A — 新建产线 / 新 PLC

### 2.1 用户须提供的输入表（缺则 AI 先问）

复制填空：

```text
【新建产线输入表】
- 产线 API 名 line_name（带#建议）: 例 CP6-1#
- 显示名 display_name: 例 CP6-1 或 一车间1#
- 子表/技术 ID sub_table（小写字母数字下划线）: 例 cp6_1
- 分组 group: space-pouch | paper-bag | filling | other
- 分组中文 group_label: 太空包 | 纸袋 | 灌装
- 设备 device_name（采集，影响派生子表）: 例 CP6_1#  → 通常 clean 后约 cp6_1
- IP / 端口: 
- 采样周期 sample_interval（秒）: 例 1.0
- 是否模拟器: 是/否；模拟端口若本机: 
- 寄存器清单: 另附（每点：address, type, name=技术键, description=中文）
- 是否多设备合并到本线: 否 / 是（源表1、源表2、目标表）
- 阈值: 新建空桩 / 从哪条线复制
- 报表: 是否加入 report_config
```

**命名规格（强制）：**

| 项 | 规则 | 好例子 | 坏例子 |
|----|------|--------|--------|
| sub_table | `^[a-z][a-z0-9_]*$` | `cp6_1` | `CP6-1`、中文 |
| line_name | 与 mapping 一致，常带 `#` | `CP6-1#` | 与 sub 混用且三端不一致 |
| 寄存器 name | 英文/拼音/下划线，稳定 | `bzzl_cn` | `包装重量(kg)` 当 name |
| 显示 | description / custom_name | `包装重量(kg)` | 写进 name 又当显示 |

### 2.2 AI 执行步骤（按序打勾）

#### 阶段 1 — 采集（ModbusToDB）

- [ ] 在 `ModbusToDB/modbus_config.json`（或用户指定的本地配置）的 `devices[]` **追加**设备，勿覆盖无关设备。  
- [ ] 填写：`device_name`、`ip`、`port`、`sample_interval`、`registers[]`。  
- [ ] 每个寄存器：`name`=技术键，`description`=中文，`type`/`address` 正确；地址映射约定 `address - 40001`。  
- [ ] 若多设备合并：配置 `table_merger.merges`（`source_table1/2` → `target_table`，`enabled: true`）。  
- [ ] **不要**为合并源在 FastAPI 再挂查询产线（见 §5）。

#### 阶段 2 — 后端（Fastapi）

- [ ] `Fastapi/db_query_config.json`：  
  - `line_to_sub_table_mapping` 增加 `"LINE_NAME#": "sub_table"`  
  - `tables[]` 增加一条：`sub_table`、`columns[]`（`name`+`custom_name`+`visible`）  
- [ ] 列集合与采集技术键对齐（可用同结构线作模板，改名而非凭空发明键）。  
- [ ] `Fastapi/threshold_configs/{sub_table}_threshold.json`：空桩或从同类线复制后改 field 技术键。  
- [ ] 按需：`report_config.json` 增加该线。  
- [ ] **动态路由多在启动注册** → 提醒用户 **重启 FastAPI**。

#### 阶段 3 — 前端（web-ele）

- [ ] **优先**：在 `apps/web-ele/src/config/production-lines.ts` 的 `FALLBACK_PRODUCTION_LINES` 增加一项（API 失败兜底）：  
  `displayName, lineName, subTable, lineId, group, order`（可选 devicePort）。  
- [ ] 路由：由 `buildLineRouteChildren(FALLBACK)` 生成；确认 slug=`sub_table` 下划线改横线（`cp6_1`→`cp6-1`），分组 path 正确。  
- [ ] **不要**复制整页；若需薄包装：  
  ```powershell
  uv run python tools/scaffold_line_page.py --line-name "CP6-1#" --threshold-key cp6_1 --slug cp6-1 --group-label 太空包 --group-dir space-pouch
  ```  
  当前主路由已走 `LinePageHost`，脚手架多为兼容/文档。  
- [ ] **不要**再写死 `extractLineName` 大表、总览 `routeMap` 手写 path（用 `getLineDetailPathByName`）。  
- [ ] 特殊 KPI 字段：优先扩 `utils/production-fields.ts` 的 **role 候选**，勿在每个页面写死中文列名。

#### 阶段 4 — Catalog（可选）

- [ ] `uv run python tools/catalog_tool.py export`  
- [ ] 或手改 `config/line_catalog.json` 后 `validate`；写回需用户确认再 `sync --apply`。

#### 阶段 5 — 校验与验收

- [ ] `uv run python tools/check_system_contract.py -v` → **ERROR=0**  
- [ ] （可选）`uv run python tools/catalog_tool.py validate`  
- [ ] 用户环境验收清单（AI 可代测若服务已起）：  
  - `GET /api/production/lines` 含新线  
  - `GET /api/production/data?sub_table=新line_name` 有数据或可解释为空  
  - `GET /api/production/columns?sub_table=...` 表头为 custom_name  
  - 网页：总览可点进详情；阈值接口 `/api/threshold/config/{sub}`  
- [ ] 交付说明：改了哪些文件、需重启哪些进程、输入表回显。

### 2.3 新建时 AI 输出模板

```text
【新建完成摘要】
- 类型: A 新建
- 技术 ID: sub_table= / line_name=
- 修改文件: ...
- 契约: ERROR=x WARN=x
- 需重启: 采集 / FastAPI / 前端
- 未做/风险: ...
```

---

## 3. 类型 B — 只改显示名（推荐日常）

### 3.1 适用

- 改产线牌子：`display_name` / 菜单标题  
- 改列表表头：`custom_name`  
- 改采集 GUI 备注：`description` / `note`  
- **不改** 子表名、不改寄存器 `name`、不改库物理列  

### 3.2 输入表

```text
【改显示名输入表】
- 目标 sub_table 或 line_name:
- 产线显示名新值（若改）:
- 列改名列表: 技术键 name → 新 custom_name（可多行）
- 是否同步采集 description: 是/否
```

### 3.3 AI 步骤

- [ ] **只改** `db_query_config.json` 中对应 `columns[].custom_name` 和/或 mapping 侧展示相关字段（若有独立 display 配置则改那）。  
- [ ] 产线标题：mapping 的 key（`line_name`）若也要变 → 属 **半技术**，需同步前端 FALLBACK 的 `lineName`、阈值无影响；**优先保留 line_name 技术稳定，只改 display**。  
  - 推荐：API `display_name` / 前端 `displayName` 可变；`line_name` 与 sub_table 尽量不动。  
- [ ] 可选：同步 `modbus_config` 里对应寄存器 `description`（不碰 `name`）。  
- [ ] 跑契约脚本（显示名差异多为 INFO，技术键缺失才是 ERROR）。  
- [ ] 提醒：**重启或热更 FastAPI 配置**；前端刷新即可（表头走 columns API）。  
- [ ] **禁止**为改表头去改 vue 里写死的中文（应走 API）；发现硬编码可改为 role/列元数据并说明。

---

## 4. 类型 C — 改技术键 / 子表名（高风险）

### 4.1 默认策略

- AI **先拒绝直接改**，说明影响：TDengine 历史列/表、采集入库、阈值 field、报表、前端 role 候选。  
- 必须用户明确：「确认改技术键，接受历史数据/迁移后果」。  

### 4.2 若用户确认，检查清单

- [ ] 列出旧键 → 新键、旧 sub_table → 新 sub_table  
- [ ] 采集 `name` / conversion 列名  
- [ ] FastAPI `columns[].name` + mapping value  
- [ ] 阈值 JSON 内 field  
- [ ] 报表配置  
- [ ] 前端 FALLBACK `subTable`/`lineId`、role 候选若写死旧技术键  
- [ ] **库表迁移或双写方案**（无方案则只改配置会导致空数据）— AI 不擅自迁生产库  
- [ ] 契约 ERROR=0；联调 data 非空  

无迁移方案时：**建议新建 sub_table 产线，旧线只读保留**，而不是改名。

---

## 5. 类型 D — 合并线（PBP 模式）

### 5.1 固定约定

```text
采集源设备 A → 派生表 source_a（如 pbp1）
采集源设备 B → 派生表 source_b（如 pbp2）
table_merger: source_a + source_b → target（如 pbp）
FastAPI / 网页: 只 mapping 到 target（PBP# → pbp）
不要: tables[] 再挂 pbp1、pbp2 当产线查询表
```

### 5.2 AI 步骤

- [ ] 两台设备写入 `modbus_config`（name 技术键）  
- [ ] `table_merger.merges` 增加 enabled 规则  
- [ ] FastAPI **仅** target 的 tables + mapping  
- [ ] 契约：合并源别名到 target（内置 `pbp1/pbp2→pbp`）；新合并对需在 `check_field_consistency.DEFAULT_SUB_TABLE_ALIASES` / `MERGE_SOURCE_SUB_TABLES` 登记  
- [ ] 前端只有一条产线（target）  

---

## 6. 文件触达地图（AI 按图索骥）

| 目的 | 路径 |
|------|------|
| 采集设备/寄存器 | `ModbusToDB/modbus_config.json` |
| 表合并 | 同上 `table_merger` |
| 命名约定 | `ModbusToDB/配置与字段命名约定.md` |
| 查询/映射/列 | `Fastapi/db_query_config.json` |
| 阈值 | `Fastapi/threshold_configs/*_threshold.json` |
| 报表 | `Fastapi/report_config.json` |
| 前端产线兜底 | `vue-vben-admin-5.5.9/apps/web-ele/src/config/production-lines.ts` |
| 共享产线页 | `.../views/production/_shared/ProductionLinePage.vue` + `LinePageHost.vue` |
| 路由生成 | `.../router/routes/modules/iot-monitor.ts`（由 FALLBACK 生成） |
| 字段 role | `.../utils/production-fields.ts` |
| 契约检查 | `tools/check_system_contract.py` |
| Catalog | `config/line_catalog.json`，`tools/catalog_tool.py` |
| 脚手架 | `tools/scaffold_line_page.py` |
| 数据流总览 | `系统完整数据流.md` |

---

## 7. 给用户的提示词模板（复制即用）

### 7.1 新建

```text
按仓库根目录「产线新建与改名流程_给AI.md」类型 A 执行新建产线。
【新建产线输入表】
- line_name: 
- display_name: 
- sub_table: 
- group: 
- group_label: 
- device_name: 
- IP/端口: 
- sample_interval: 
- 是否模拟: 
- 寄存器: （贴 JSON 片段或「从 xx 线复制寄存器结构并改地址」）
- 合并: 否
- 阈值: 从 cp5_1 复制空业务阈值 / 新建空桩
改完必须跑 check_system_contract.py -v，ERROR≠0 继续修。
不要复制整页 vue，不要改算法/迁库。
```

### 7.2 只改显示名

```text
按「产线新建与改名流程_给AI.md」类型 B 只改显示名。
目标线: 
列: name=xxx 的 custom_name 改为「……」
产线 display_name 改为「……」（不要改 sub_table / line_name）
跑契约检查，说明要不要重启 API。
```

### 7.3 改技术键（慎用）

```text
按「产线新建与改名流程_给AI.md」类型 C。
我确认接受历史数据风险。
旧键→新键: 
旧 sub→新 sub: 
请先列影响面，再改配置；无迁库方案则不要动生产库。
```

---

## 8. 验收速查（新建完成后）

| 检查 | 期望 |
|------|------|
| 契约脚本 | ERROR=0 |
| `/api/production/lines` | 有新 line_name / sub_table |
| `/api/production/data?sub_table=...` | 有数或采集未起时可解释 |
| `/api/production/columns?...` | 表头为 custom_name |
| 网页详情 | 路由可进，表头正确，阈值能开 |
| 总览 | 能跳到详情 path |
| PBP 类 | 查询只有合并表，无源表产线菜单 |

---

## 9. 变更记录

| 日期 | 说明 |
|------|------|
| 2026-08-03 | 初版：对齐 P0–P5、命名规格、PBP 合并约定、AI 提示词模板 |
