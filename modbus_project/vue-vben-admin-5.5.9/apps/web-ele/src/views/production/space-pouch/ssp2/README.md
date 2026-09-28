# ssp2/ - SSP2# 太空包产线

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2001 | SSP2# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `SSP2#` | `index.vue:24` |
| 阈值路径 | `threshold/config/ssp2` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` | grep 全文 |
| 告警中心子表名 | `ssp2` | `#/config/production-lines` |

## 代码结构

与 `cp3/` **完全一致**。

## 关键 Bug

### ⚠️ 图表 DOM ID 不一致

**`index.vue:604`** 写死 `#cp5-cumulative-chart`（应为 `ssp2-cumulative-chart`）。

### ✅ visibility handler 正确

**`index.vue:1013, 1024-1029`** 使用 `__visibilityHandler_ssp2`，**命名正确**。

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table=SSP2#` | GET | 实时数据 |
| `/api/threshold/config/ssp2` | GET/POST | 阈值配置 |

## 详情

完整代码结构、复制新产线指南：参见 [cp3/README.md](../cp3/README.md)
