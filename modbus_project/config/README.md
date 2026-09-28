# config/ — 跨系统可选单一源

## `line_catalog.json`（P5）

产线 / 点位 **元数据目录**。可选作为单一源，用于：

| 命令 | 作用 |
|------|------|
| `uv run python tools/catalog_tool.py export` | 从现网 `modbus_config` + `db_query_config` + 前端 FALLBACK **生成** catalog |
| `uv run python tools/catalog_tool.py validate` | 校验 schema，并对照三端差异；顺带跑契约检查摘要 |
| `uv run python tools/catalog_tool.py sync` | **dry-run**：列出将写入 mapping / 阈值桩 / fallback 快照等 |
| `uv run python tools/catalog_tool.py sync --apply` | 显式写回（自动 `.bak.<时间戳>`） |
| `… sync --apply --with-columns` | 额外把 catalog 中列的 `custom_name`/`visible` 写回 FastAPI tables |

### 原则

1. **默认不写现场文件**；必须 `--apply`。
2. **不自动删除** FastAPI mapping 里 catalog 没有的键（只提示）。
3. **不改 TDengine 物理表/列名**；只动配置里的映射与显示名。
4. 前端 `production-lines.ts` **不会被自动改写**；`sync --apply` 会生成  
   `apps/web-ele/src/config/line-catalog.fallback.json` 供对照。
5. 缺页面时给出 `scaffold_line_page.py` 命令提示。

### Schema 要点（`line_catalog/v1`）

每条 `lines[]`：

- **必填**：`line_id`、`sub_table`、`line_name`
- **常用**：`display_name`、`group`、`group_label`、`order`、`enabled`、`threshold_key`
- **route**：`{ group_dir, slug }` — 对应前端目录与路由 path
- **device**（export 填充）：采集设备名 / IP / 派生子表
- **columns[]**（可选）：`name`、`custom_name`、`visible`、`role`

技术 ID（`sub_table` / 列 `name`）应稳定；显示名用 `display_name` / `custom_name`。
