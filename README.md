# wavealstra_dataflow

生产数据平台（Modbus 采集 → 存储 → 查询/告警/报表 → 看板）的 Python + Vue 实现，整理自现场使用的一套 Modbus 数据采集与生产报表系统。

> 说明：本仓库为脱敏后的公开版本——真实的内网地址、账号口令、员工姓名、供应商名称与客户信息已替换为占位值；`ssh.json`、`modbus_project.git.bundle` 等本机文件不入库。配置中的 `REDACTED` / `CHANGE_ME` / `user@example.com` 等均为占位符，请按现场实际填写。

## 目录

| 路径 | 内容 |
|------|------|
| `modbus_project/` | 主工程（Python + Vue monorepo） |
| `modbus_project/analog_data/` | Modbus TCP 从站模拟器（生成多产线寄存器数据） |
| `modbus_project/ModbusToDB/` | 采集与加工（去重、批号、计算、累加）+ 写 TDengine，含配置工具 |
| `modbus_project/Fastapi/` | FastAPI 后端：查询、告警、报表、阈值与配置工具（PyQt6） |
| `modbus_project/vue-vben-admin-5.5.9/apps/web-ele/` | 前端看板（Vue3 + Vben Admin + Element Plus + ECharts） |
| `modbus_project/ModbusToWeb/`、`modbus_project/ModbusToWeb_single/` | 前端副本（半干净 / 单机分发） |
| `modbus_project/ops_pet/` | 运维宠物（桌面探测与日志统计） |
| `modbus_project/tools/` | 契约检查、产线脚手架、Catalog 等脚本 |
| `modbus_project/config/`、`modbus_project/configuration/` | 产线目录与配置快照 |
| `modbus_project/CLAUDE.md`、`AGENTS.md`、`系统完整数据流.md` | 工程说明与数据流契约 |
| `modbus_project/评估报告_*.md` | 重构可行性评估（nsh/DuckDB/Rust 路线） |
| `modbus_test_single/`、`modebus_teest/` | 单机部署的配置与启动脚本（Windows） |
| `代码审查说明-五子系统.html` | 代码审查报告（易读版） |

## 链路

```
PLC / analog_data 模拟器 → ModbusToDB（采集/加工/写库） → TDengine → Fastapi（查询/告警/报表 API） → web-ele 看板
```

- 采集：Modbus TCP (FC03)，按设备 `sample_interval` 轮询；全局去重（触发寄存器变化才落库）、批号生成（日期+序号）、计算列、累加列。
- 存储：TDengine（超表 + 每设备子表；`PRECISION 'ms'`、`KEEP 3650`）。
- 后端：FastAPI + APScheduler；告警（固定/动态阈值 + 零值保护 + 冷却）、报表（CSV/PDF/Excel）、统计导出。
- 前端：Vue3 + Vben Admin；系统概览、产线详情、告警中心、系统健康、数据统计、统计报表导出。

## 运行（概要）

- Python：`uv sync`（依赖见 `modbus_project/pyproject.toml`、`uv.lock`），
  - 模拟器 `uv run python analog_data/Modbus_Simulator.py`
  - 采集 `uv run python ModbusToDB/run_collector.py`
  - 后端 `uv run python Fastapi/run_fastapi.py`
- 前端：`cd modbus_project/vue-vben-admin-5.5.9 && pnpm install && pnpm dev`
- 契约检查：`uv run python tools/check_system_contract.py -v`
- 修改产线/字段后请先跑契约检查；细节见 `modbus_project/CLAUDE.md` 与 `系统完整数据流.md`。

## 许可

[MIT](LICENSE)
