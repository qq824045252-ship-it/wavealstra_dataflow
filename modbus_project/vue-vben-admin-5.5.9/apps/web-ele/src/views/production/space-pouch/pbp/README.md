# pbp/ - PBP# 纸袋产线

> PBP# 纸袋产线详情页。**与其他产线有两点关键差异**。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2000 | PBP# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `PBP#` | `index.vue:24` |
| 阈值路径 | `threshold/config/pbp` | `index.vue:104, 155` |
| **累计重量字段** | **`合计质量(kg)`** ⚠️ | grep 全文 |
| 告警中心子表名 | `pbp` | `#/config/production-lines` |

## 与其他产线的差异

### 1. 重量字段名不同 ⚠️

PBP 产线数据库使用 **`合计质量(kg)`**，而其他太空包产线用 `合计重量(kg)`。

```
合计质量(kg) ← PBP#（纸袋）
合计重量(kg) ← CP5-1/CP5-2/CP5-3/CP3/SSP1/SSP2（太空包）
```

`index.vue` 中**两处**涉及重量字段：
- `statistics` computed 中的 `合计重量(kg)` ⚠️
- `chartData` computed 中的 `合计重量(kg)` ⚠️

**可能存在的问题**：
- 如果 PBP 产线数据库返回的字段是 `合计质量(kg)`，但代码读 `合计重量(kg)`，**图表会显示为 0** ⚠️
- 实际 PBP 文件**同时包含两个字段**（"Has '合计质量(kg)': True"），说明可能在某些地方用了正确字段，但需全文核对

### 2. visibility handler 命名

**`index.vue:1013, 1024-1029`** 使用 `__visibilityHandler_PBP`（**大写 PBP**），应统一为小写 `__visibilityHandler_pbp`。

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
| 图表显示 0 / 不显示数据 | 字段名错（读 `合计重量(kg)` 但 PBP 用 `合计质量(kg)`） | grep `合计重量` / `合计质量` |
| visibility listener 残留 | 大小写不一致 | `index.vue:1013, 1024-1029` |

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table=PBP#` | GET | 实时数据 |
| `/api/threshold/config/pbp` | GET/POST | 阈值配置 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 修改重量字段 | grep `合计重量(kg)` 全文 → 改为 `合计质量(kg)` 或根据实际数据库字段调整 |
| 修改子表名 | `index.vue:24` |
| 修改阈值路径 | `index.vue:104, 155` |
| 修复 visibility handler 大小写 | `index.vue:1013, 1024-1029` 改为小写 `pbp` |

## 详情

完整代码结构、复制新产线指南：参见 [cp3/README.md](../cp3/README.md)
