# cp5-1/ - CP5-1# 太空包产线

> CP5-1# 产线实时数据监控详情页。代码结构与 `cp3/` **完全一致**（行数差异是因为空格/注释）。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2066 | CP5-1# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `CP5-1#` | `index.vue:24` |
| 阈值路径 | `threshold/config/cp5_1` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` | 全文 grep |
| 告警中心子表名 | `cp5_1`（来自 `LINE_NAME_TO_SUB_TABLE`） | `#/config/production-lines` |

## 关键代码位置（与 cp3 一致）

> 完整代码结构与 `cp3/README.md` 完全一致。关键函数行号：

| 函数 | 行号 |
|------|------|
| `getItemTimestamp()` | `index.vue:64-66` |
| `getAlarmLevel()` | `index.vue:177-286` |
| `formatTimestamp()` | `index.vue:369-423` |
| `formatNumber()` | `index.vue:426-432` |
| `chartData` | `index.vue:435-487` |
| `drawTrendChart()` | `index.vue:492-574` |
| `drawChart()` | `index.vue:603-750` |
| `fetchProductionData()` | `index.vue:849+` |
| `startAutoRefresh()` | `index.vue:978-982` |
| `onMounted` | `index.vue:992-1014` |
| `onUnmounted` | `index.vue:1017-1031` |

## 关键 Bug

### ⚠️ visibility handler 变量名错误

**`index.vue:1013, 1024-1029`** 使用了 `__visibilityHandler_ssp1`，应该是 `__visibilityHandler_cp5_1`。

详见 [cp3/README.md 关键 Bug 章节](../cp3/README.md)。

### ⚠️ 图表 DOM ID 不一致

**`index.vue:604`** 写死 `#cp5-cumulative-chart` —— CP5-1 页面用这个 ID 是正确的（因为页面名匹配），但其他产线页面也都用这个 ID。

## 智能分析中的引用

`analytics/intelligent-analysis/index.vue` 中多个图表硬编码了 `CP5-1#`：
- 趋势图 `index.vue:34` 的随机数据
- 效率图 `index.vue:113` `text: 'CP5-1# 生产效率分析'`
- 对比图 `index.vue:169, 192-194` `CP5-1# vs CP5-2# vs CP5-3#`
- 实时图 `index.vue:210` `text: 'CP5-1# 实时状态监控'`

**修改 CP5-1 产线页面时考虑是否同步修改智能分析中的硬编码**。

## API 接口

| 接口 | 方法 | 用途 | 位置 |
|------|------|------|------|
| `/api/production/data?sub_table=CP5-1#` | GET | 实时数据 | `index.vue:849` |
| `/api/threshold/config/cp5_1` | GET | 阈值配置 | `index.vue:104` |
| `/api/threshold/config/cp5_1` | POST | 保存阈值 | `index.vue:155` |

## 复制本产线页面创建新产线

参见 [cp3/README.md 复制章节](../cp3/README.md)，注意：
- 子表名：改为新产线名
- 阈值路径：改为新阈值 key
- visibility handler 名：改为新产线 key
- 图表 DOM ID：建议改为动态 `${subTable}-cumulative-chart`
