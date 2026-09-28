# thf/ - THF# 灌充产线

> THF# 灌充产线详情页。**包含 4 个包装机测试字段**。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2035 | THF# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `THF#` | `index.vue:24` |
| 阈值路径 | `threshold/config/thf` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` | grep 全文 |
| **包装机测试字段** | **`包装机测试值(kg)1#-4#`** | grep 全文 |
| 告警中心子表名 | `thf` | `#/config/production-lines` |

## 与其他产线的差异

### 包装机测试字段 ⚠️

THF 灌充产线数据库有 4 个包装机测试值字段：
- `包装机测试值(kg)1#`
- `包装机测试值(kg)2#`
- `包装机测试值(kg)3#`
- `包装机测试值(kg)4#`

这些字段在 `data-statistics` 的 `calculateDailyStats` 中有特殊处理（`index.vue:661-676`），但 **当前产线页面（thf/index.vue）的 `getAlarmLevel` 没有针对这4个字段做特殊处理**。

### visibility handler 命名

**`index.vue:1013, 1024-1029`** 使用 `__visibilityHandler_THF`（**大写 THF**），应统一为小写 `__visibilityHandler_thf`。

## 关键代码位置

| 函数 | 行号 |
|------|------|
| `getAlarmLevel()` | ~177 |
| `formatTimestamp()` | ~369 |
| `formatNumber()` | ~426 |
| `drawChart()` | ~603 |
| `fetchProductionData()` | ~849 |
| `startAutoRefresh()` | ~978 |
| `onMounted` | ~992 |

## 关键 Bug

| 现象 | 原因 | 排查 |
|------|------|------|
| 包装机测试值不报警 | `getAlarmLevel` 未对这4个字段做特殊处理 | `index.vue:177-286` 需在 `colsToCheck` 中加入 |
| visibility listener 残留 | 大小写不一致 | `index.vue:1013, 1024-1029` 改为小写 `thf` |

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table=THF#` | GET | 实时数据 |
| `/api/threshold/config/thf` | GET/POST | 阈值配置 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加包装机测试字段告警 | `index.vue:177-286` `getAlarmLevel` 中针对 `包装机测试值(kg)1#-4#` |
| 修改子表名 | `index.vue:24` |
| 修改阈值路径 | `index.vue:104, 155` |
| 修复 visibility handler 大小写 | `index.vue:1013, 1024-1029` 改为小写 `thf` |

## 详情

完整代码结构、复制新产线指南：参见 [cp3/README.md](../cp3/README.md)
