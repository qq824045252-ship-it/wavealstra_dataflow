# space-pouch/ - 产线详情页

> 9 个产线的实时数据监控详情页。所有产线页面**代码结构高度相似**（约 2000 行/页），主要差异在配置（子表名/阈值路径）和少量字段名。

## 目录索引

| 产线 | 子表 | 阈值路径 | 特殊字段 | 文档 |
|------|------|----------|----------|------|
| CP3# | `CP3#` | `cp3` | 标准 | [README](./cp3/README.md) |
| CP5-1# | `CP5-1#` | `cp5_1` | 标准 | [README](./cp5-1/README.md) |
| CP5-2# | `CP5-2#` | `cp5_2` | 标准 | [README](./cp5-2/README.md) |
| CP5-3# | `CP5-3#` | `cp5_3` | 标准 | [README](./cp5-3/README.md) |
| PBP# | `PBP#` | `pbp` | `合计质量(kg)` 字段 | [README](./pbp/README.md) |
| SSP1# | `SSP1#` | `ssp1` | 标准 | [README](./ssp1/README.md) |
| SSP2# | `SSP2#` | `ssp2` | 标准 | [README](./ssp2/README.md) |
| THF# | `THF#` | `thf` | `包装机测试值(kg)1#-4#` | [README](./thf/README.md) |
| BBPM-1# | `BBPM-1#` | `bbpm_1` | 两个重量字段 | [README](./bbpm-1/README.md) |

## ⚠️ 关键 Bug（所有产线都有）

### 1. visibility handler 变量名错误

**`index.vue:1013, 1024-1029`** —— 所有产线都用错误的变量名（大多数写 `ssp1`），应该是当前产线名。

| 产线 | 实际值 | 应该改为 |
|------|--------|----------|
| cp3 | `ssp1` | `cp3` |
| cp5-1 | `ssp1` | `cp5_1` |
| cp5-2 | `ssp1` | `cp5_2` |
| cp5-3 | `ssp1` | `cp5_3` |
| pbp | `PBP` | `pbp`（小写） |
| ssp1 | `ssp1` ✅ | （正确） |
| ssp2 | `ssp2` ✅ | （正确） |
| thf | `THF` | `thf`（小写） |
| bbpm-1 | `ssp1` | `bbpm_1` |

### 2. 图表 DOM ID 全部写死 `#cp5-cumulative-chart`

**所有 9 个产线页面都用 `index.vue:604` 的 `document.querySelector('#cp5-cumulative-chart')`** —— 这只是命名不一致，**实际不会冲突**（因为每个时刻只有一个产线页面在 DOM 中）。

修复建议：改为 `#${subTable}-cumulative-chart` 动态 ID。

## 通用代码结构（所有产线）

每个 `index.vue` 都包含以下函数（行号因文件略有差异）：

| 函数 | 大约行号 | 用途 |
|------|----------|------|
| `getItemTimestamp()` | ~64-66 | 时间戳兼容 |
| `getAlarmLevel()` | ~177-286 | 告警级别判断（含零值保护 + 动态阈值） |
| `formatTimestamp()` | ~369-423 | 时间格式化（ISO + 自定义 + 时区） |
| `formatNumber()` | ~426-432 | 数字格式化 |
| `chartData` | ~435-487 | 图表数据（按批号过滤） |
| `drawTrendChart()` | ~492-574 | 列趋势图绘制 |
| `drawChart()` | ~603-750 | 主图绘制（累计总量） |
| `currentTableData` | ~762+ | 表格数据（按批号过滤 + 格式化） |
| `fetchProductionData()` | ~849+ | **拉取生产数据** |
| `startAutoRefresh()` | ~978-982 | **30秒自动刷新** |
| `onMounted` | ~992-1014 | 挂载 |
| `onUnmounted` | ~1017-1031 | 清理 |
| `queryHistory()` | ~1158+ | 历史查询 |
| `exportToExcel()` | ~1232+ | 导出 Excel |

## 通用 API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table={xxx}#` | GET | 实时数据 |
| `/api/threshold/config/{device_key}` | GET/POST | 阈值配置 |

## 通用修改指南

| 任务 | 步骤 |
|------|------|
| 修改自动刷新间隔 | 各产线 `index.vue:981`（30秒） |
| 修改状态判断阈值 | 各产线 `index.vue:340-345`（5/15分钟） |
| 修改累计重量字段名 | 各产线 grep `合计重量(kg)` 或 `合计质量(kg)` |
| 修改子表名 | 各产线 `index.vue:24` + `index.vue:1111, 1164` |
| 修复 visibility handler | 各产线 `index.vue:1013, 1024-1029` |
| 修图表 DOM ID | 各产线 `index.vue:604` |

## 复制本目录创建新产线

参见 [cp3/README.md 复制新产线章节](./cp3/README.md)：

1. 复制整个 `cp3/` 目录
2. 修改 5 个关键位置：
   - `index.vue:24` 子表名
   - `index.vue:104, 155` 阈值路径
   - `index.vue:1013, 1024-1029` visibility handler 名
   - `index.vue:604` 图表 DOM ID
   - `index.vue:1111, 1164` `getProductionData` 子表参数
3. 在 `router/routes` 中添加路由
4. 在 `dashboard/overview/index.vue` 的 `fallbackLines` / `routeMap` / `lineNameMapping` / `loadLineStatus` 过滤中同步添加
