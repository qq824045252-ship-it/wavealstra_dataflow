# production/ - 生产监控模块

> **P4**：业务逻辑在 `_shared/ProductionLinePage.vue`；各产线目录仅为薄包装（props 传 `lineName` / `thresholdKey` 等）。加线用仓库根目录 `uv run python tools/scaffold_line_page.py`。

## 目录索引

```
production/
├── _shared/
│   ├── ProductionLinePage.vue            # 共享产线页（props 参数化）
│   └── _template_cp5_1.vue               # 重生共享页用的完整模板
└── space-pouch/                          # 产线详情（薄包装 index.vue）
    ├── cp3/                              # CP3#
    ├── cp5-1/ … cp5-3/
    ├── pbp/                              # PBP# 纸袋
    ├── ssp1/ ssp2/
    ├── thf/                              # THF# 灌装
    └── bbpm-1/                           # 尚未切到共享页（可按需 scaffold）
```

## 产线对比表

| 产线 | 子表 | 阈值路径 | 类型 | 累计重量字段 | 特殊处理 |
|------|------|----------|------|--------------|----------|
| CP3# | `CP3#` | `cp3` | 太空包 | `合计重量(kg)` | - |
| CP5-1# | `CP5-1#` | `cp5_1` | 太空包 | `合计重量(kg)` | 智能分析硬编码 |
| CP5-2# | `CP5-2#` | `cp5_2` | 太空包 | `合计重量(kg)` | - |
| CP5-3# | `CP5-3#` | `cp5_3` | 太空包 | `合计重量(kg)` | - |
| PBP# | `PBP#` | `pbp` | 纸袋 | `合计质量(kg)` | 字段名不同 |
| SSP1# | `SSP1#` | `ssp1` | 太空包 | `合计重量(kg)` | - |
| SSP2# | `SSP2#` | `ssp2` | 太空包 | `合计重量(kg)` | - |
| THF# | `THF#` | `thf` | 灌充 | `合计重量(kg)` | 4个包装机测试字段 |
| BBPM-1# | `BBPM-1#` | `bbpm_1` | - | 双字段 | 新增 |

## 跨页面依赖

```
智能分析 (analytics/intelligent-analysis/)
  → 硬编码 CP5-1# (index.vue:34, 113, 169, 192-194, 210)
  → 硬编码子表名 d_127_0_0_1_5020-5025 (index.vue:303-310)

系统概览 (dashboard/overview/)
  → fallbackLines (200-207)
  → routeMap (326-335)
  → lineNameMapping (140-157)
  → loadLineStatus 过滤 (227-234)

告警中心 (dashboard/alert-center/)
  → LINE_NAME_TO_SUB_TABLE 来自 #/config/production-lines
```

## ⚠️ 已知 Bug 汇总（所有产线页面）

| Bug | 严重度 | 位置 | 修复 |
|-----|--------|------|------|
| visibility handler 变量名错 | 中 | 各产线 `index.vue:1013, 1024-1029` | 改为当前产线 key |
| 图表 DOM ID 写死 | 低 | ~~各产线~~ → P4 已用 `chartId` prop | 已缓解 |
| PBP 字段名可能错 | 高 | `pbp/index.vue` grep `合计重量` / `合计质量` | 核对数据库实际字段 |
| THF 包装机测试字段未参与告警 | 中 | `thf/index.vue:177-286` | 在 `getAlarmLevel` 中加入 |
| BBPM-1 未在概览页注册 | 中 | `dashboard/overview/index.vue:200-335` | 添加 fallbackLines/routeMap/lineNameMapping |

## 修改影响范围

修改任意产线页面时**应同时检查**：

1. `dashboard/overview/index.vue` - 产线列表/路由/映射
2. `dashboard/alert-center/index.vue` - 产线名称映射
3. `analytics/intelligent-analysis/index.vue` - 是否有硬编码
4. `analytics/data-statistics/index.vue` - `lineGroups` 和 `findWeightColumn`
5. `analytics/statistics-export/index.vue` - `lineGroups`
6. `#/config/production-lines` - 全局产线配置
7. 后端 `Fastapi/services/threshold_utils.py` - 阈值配置

## 调试速查

| 现象 | 排查 |
|------|------|
| 产线页面打不开 | `router/routes` 是否注册 |
| 产线数据为空 | `sub_table` 名是否正确 |
| 阈值不生效 | 后端 `/api/threshold/config/{key}` 路径 |
| 告警颜色不对 | `getAlarmLevel` 的逻辑 |
| 30秒刷新不工作 | 定时器是否启动/清理 |
| 图表不显示 | DOM id 是否能找到 |
| visibility listener 残留 | `__visibilityHandler_xxx` 命名 |

## 复制产线创建新产线

参见 [space-pouch/README.md 复制新产线章节](./space-pouch/README.md)。
