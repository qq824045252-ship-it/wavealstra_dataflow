# AGENTS.md

供 Cursor / Claude / 其它 AI 代理在本仓库工作时的入口备忘。

## 必读

1. **`系统完整数据流.md`** — 整套实时对接：采集 → TDengine → FastAPI → 网页；产线/子表契约；联调与改动影响面。  
2. **`CLAUDE.md`** — 各目录职责、命令、不变量、任务定位。  
3. **`产线新建与改名流程_给AI.md`** — **新建 PLC/产线或改名时按此流程执行**（含输入表与提示词模板）。

## 核心事实（勿忘）

- `ModbusToDB`、`Fastapi`、`vue-vben-admin-5.5.9/apps/web-ele` 是**一条实时业务链**。
- 对接：TDengine 共享库 + 产线名（如 `CP5-1#`）↔ 子表（如 `cp5_1`）+ HTTP `/api`。
- 网页不直连 PLC/TDengine；开发前端 `5777`，API 默认 `8000`。
- 改产线/表/字段/库地址必须三端（及告警/报表）一起核对。
- 改完配置后运行：`uv run python tools/check_system_contract.py -v`（或 `一键检查契约.bat`）。
- 字段命名：`ModbusToDB/配置与字段命名约定.md`（技术键 vs 显示名）。
- 产线页（P4）：共享 `apps/web-ele/src/views/production/_shared/ProductionLinePage.vue`；加线脚手架 `uv run python tools/scaffold_line_page.py`。
- Catalog（P5）：`config/line_catalog.json`；`uv run python tools/catalog_tool.py export|validate|sync`（写回需 `--apply`）。
- 前端名称收口：路由 `buildLineRouteChildren` + `LinePageHost`；字段 role 用 `production-fields.ts`；总览 `getLineDetailPathByName`。

开始任务前先打开上述两篇文档，再改代码。
