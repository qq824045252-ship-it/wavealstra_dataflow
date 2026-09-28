# bbpm-1/ - BBPM-1# 产线

> BBPM-1# 产线详情页。**后续新增产线，代码结构与 cp3 一致**。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2036 | BBPM-1# 产线详情页 |

## 产线特定配置

| 项 | 值 | 位置 |
|------|------|------|
| API 子表 | `BBPM-1#` | `index.vue:24` |
| 阈值路径 | `threshold/config/bbpm_1` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` 和 `合计质量(kg)`（两字段都在） | grep 全文 |
| 告警中心子表名 | `bbpm_1` | `#/config/production-lines` |

## 与其他产线的差异

BBPM-1 同时包含 `合计重量(kg)` 和 `合计质量(kg)` 字段，说明此产线可能支持两种重量计算方式。**需要检查实际数据使用哪个字段**。

## 关键 Bug

### ⚠️ visibility handler 变量名错误

**`index.vue:1013, 1024-1029`** 写的是 `__visibilityHandler_ssp1`，**应该是 `__visibilityHandler_bbpm_1`**。

### ⚠️ 图表 DOM ID 不一致

**`index.vue:604`** 写死 `#cp5-cumulative-chart`（应为 `bbpm-1-cumulative-chart`）。

## 路由配置

**未在 `dashboard/overview/index.vue` 的 `routeMap` 中** ⚠️

参见：`dashboard/overview/README.md` 的"产线路由映射"表，BBPM-1 不在列表中。

需要在以下位置同步：
1. `overview/index.vue:200-207` `fallbackLines` 添加
2. `overview/index.vue:326-335` `routeMap` 添加
3. `overview/index.vue:140-157` `lineNameMapping` 添加
4. `overview/index.vue:227` `loadLineStatus` 过滤添加
5. `router/routes` 中添加路由

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/production/data?sub_table=BBPM-1#` | GET | 实时数据 |
| `/api/threshold/config/bbpm_1` | GET/POST | 阈值配置 |

## 详情

完整代码结构、复制新产线指南：参见 [cp3/README.md](../cp3/README.md)
