# cp5-2/ - CP5-2# 太空包产线

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2004 | CP5-2# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `CP5-2#` | `index.vue:24` |
| 阈值路径 | `threshold/config/cp5_2` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` | 全文 grep |
| 告警中心子表名 | `cp5_2`（来自 `LINE_NAME_TO_SUB_TABLE`） | `#/config/production-lines` |

## 代码结构

与 `cp3/` **完全一致**。关键函数行号差异：~2-3行（注释/空白）。

关键函数位置：
- `getAlarmLevel()` - ~177
- `formatTimestamp()` - ~369
- `formatNumber()` - ~426
- `drawChart()` - ~603
- `fetchProductionData()` - ~849
- `startAutoRefresh()` - ~978
- `onMounted` - ~992

## 关键 Bug

### ⚠️ visibility handler 变量名错误

**`index.vue:1013, 1024-1029`** 写的是 `__visibilityHandler_ssp1`，**应该是 `__visibilityHandler_cp5_2`**。

### ⚠️ 图表 DOM ID 不一致

**`index.vue:604`** 写死 `#cp5-cumulative-chart`。

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table=CP5-2#` | GET | 实时数据 |
| `/api/threshold/config/cp5_2` | GET/POST | 阈值配置 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 修改子表名 | `index.vue:24` |
| 修改阈值路径 | `index.vue:104, 155` |
| 修改 `getProductionData` 调用 | `index.vue:1111, 1164` 改 'CP5-2#' |
| 修复 visibility handler | `index.vue:1013, 1024-1029` |

## 详情

完整代码结构说明、复制新产线指南：参见 [cp3/README.md](../cp3/README.md)
