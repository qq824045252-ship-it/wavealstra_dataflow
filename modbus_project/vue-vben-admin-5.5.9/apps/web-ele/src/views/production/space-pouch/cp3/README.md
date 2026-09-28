# cp3/ - CP3# 太空包产线

> CP3# 产线实时数据监控详情页。**与 cp5-1/cp5-2/cp5-3/ssp1/ssp2 结构完全一致**，主要差异在子表名和阈值路径。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 2012 | CP3# 产线实时数据监控详情页 |

## 产线特定配置

| 项 | 值 | 文件位置 |
|------|------|------|
| API 子表 | `CP3#` | `index.vue:24` |
| 阈值路径 | `threshold/config/cp3` | `index.vue:104, 155` |
| 累计重量字段 | `合计重量(kg)` | `index.vue:358, 459, 485, 525` |
| 批号字段 | `批号` | `index.vue:439, 766` |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:1-20` | imports | ECharts + Element Plus 表格 + API |
| `index.vue:22-25` | `apiDataDisplay` | API 端点显示（带 sub_table 参数） |
| `index.vue:27-49` | 状态变量 | `showHistoryModal` / `showThresholdModal` / `showTrendModal` 等 |
| `index.vue:51-54` | `trendDialogTitle` | 趋势图标题（computed） |
| `index.vue:57-61` | `getFieldLabel()` | 字段名映射 |
| `index.vue:64-66` | `getItemTimestamp()` | **时间戳兼容**（`日期时间` / `ts` / `timestamp`） |
| `index.vue:69` | `tableColumns` | 动态列定义 |
| `index.vue:71-88` | `ThresholdConfig` 接口 | 阈值配置（支持固定/动态） |
| `index.vue:90` | `thresholdConfigs` | 阈值配置数组 |
| `index.vue:93-98` | `filteredThresholdConfigs` | 只显示启用的阈值（默认） |
| `index.vue:101-122` | `initThresholdConfigs()` | **从 API 加载阈值** |
| `index.vue:125-129` | `getAvailableRefFields()` | 动态阈值参考字段 |
| `index.vue:133-137` | `watch(showThresholdModal)` | 打开弹窗时刷新配置 |
| `index.vue:140-150` | `watch(showHistoryModal)` | 打开历史时默认今日 |
| `index.vue:153-174` | `saveThresholds()` | **保存阈值到后端** |
| `index.vue:177-286` | `getAlarmLevel()` | **核心告警判断**（含 zeroGuardAbs 零值保护） |
| `index.vue:289` | `productionData` | 原始数据 |
| `index.vue:292-366` | `statistics` computed | 4 个 KPI 卡片数据 |
| `index.vue:369-423` | `formatTimestamp()` | **时间格式化**（兼容 ISO + 自定义格式 + 时区） |
| `index.vue:426-432` | `formatNumber()` | 数字格式化（整数/2位小数） |
| `index.vue:435-487` | `chartData` computed | 图表数据（按批号过滤） |
| `index.vue:490` | `chartInstance` | ECharts 实例 |
| `index.vue:492-574` | `drawTrendChart()` | **列趋势图绘制** |
| `index.vue:576-593` | `openColumnTrend()` | 打开列趋势图弹窗 |
| `index.vue:603-750` | `drawChart()` | **主图表绘制**（累计总量） |
| `index.vue:752-761` | `watch(chartData)` | 数据变化重绘 |
| `index.vue:762-799+` | `currentTableData` | 表格数据（按批号过滤 + 格式化） |
| `index.vue:849-971` | `fetchProductionData()` | **核心：拉取生产数据** |
| `index.vue:978-982` | `startAutoRefresh()` | **30秒自动刷新** |
| `index.vue:984-989` | `stopAutoRefresh()` | 停止刷新 |
| `index.vue:992-1014` | `onMounted` | **挂载**（注意：包含 `__visibilityHandler_ssp1` 的命名 bug） ⚠️ |
| `index.vue:1017-1031` | `onUnmounted` | 清理（注意清理 visibility listener） |
| `index.vue:1158-1230` | `queryHistory()` | 历史查询 |
| `index.vue:1232+` | `exportToExcel()` | 导出 Excel |

## 关键 Bug 与代码陷阱

### ⚠️ 严重 Bug：visibilitychange 监听器变量名错误

**问题**：所有产线页面的 `onMounted` 中使用了**错误的变量名**：

```typescript
// index.vue:1013 - 错误！应该是当前产线名
(window as any).__visibilityHandler_ssp1 = handleVisibilityChange;
```

| 产线 | 实际值 | 应该改为 |
|------|--------|----------|
| cp3 | `ssp1` | `cp3` |
| cp5-1 | `ssp1` | `cp5_1` |
| cp5-2 | `ssp1` | `cp5_2` |
| cp5-3 | `ssp1` | `cp5_3` |
| pbp | `PBP` | `pbp`（小写） |
| ssp1 | `ssp1` ✅ | ssp1 |
| ssp2 | `ssp2` ✅ | ssp2 |
| thf | `THF` | `thf`（小写） |
| bbpm-1 | `ssp1` | `bbpm_1` |

**影响**：
- **未加载的产线**：会清理不到自己的 listener（因为变量名错），但因为根本没设置，所以无影响
- **已加载并切换的产线**：可能在某些情况下会残留 listener

**修复**：
```typescript
// 在 onMounted 和 onUnmounted 中替换所有 `__visibilityHandler_ssp1`
// cp3: __visibilityHandler_cp3
// cp5-1: __visibilityHandler_cp5_1
// thf: __visibilityHandler_thf
// 等
```

### ⚠️ 图表 ID 冲突

所有 9 个产线页面都用 `document.querySelector('#cp5-cumulative-chart')` 查 DOM ID（`index.vue:604`）。

由于每个时刻只有一个产线页面在 DOM 中，**实际不会冲突**，但命名不合理。

修复建议：改为 `#${subTable}-cumulative-chart` 动态 ID。

### 其他常见 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 图表不显示 | DOM id 冲突（同上） | `index.vue:604` |
| 30秒刷新不工作 | 定时器被清理/未启动 | `index.vue:978-989` |
| 告警判断不对 | `getAlarmLevel` 中零值保护 | `index.vue:195-207` 调整 `zeroGuardAbs` |
| 时间显示 -1 偏差 | `formatTimestamp` 时区处理 | `index.vue:382-403`（ISO 带 Z 后缀特殊处理） |
| 阈值不保存 | 后端 `POST` 失败 | `index.vue:163-168` 检查 `response.ok` |
| 表格空白 | `tableColumns` 未动态生成 | `index.vue:69` |
| 批号筛选不对 | 字符串严格相等 | `index.vue:464-471` 严格 `===` |

## 产线类型判断逻辑

`statistics` computed (`index.vue:313-346`) 判断设备状态：
- < 5 分钟 → "生产中"
- 5-15 分钟 → "告警"
- \> 15 分钟 → "待机"

时间基于 `最新数据时间戳` 与 `当前时间` 的差值。

## API 接口

| 接口 | 方法 | 用途 | 位置 |
|------|------|------|------|
| `/api/production/data?sub_table=CP3#` | GET | 实时数据 | `index.vue:849` |
| `/api/threshold/config/cp3` | GET | 阈值配置 | `index.vue:104` |
| `/api/threshold/config/cp3` | POST | 保存阈值 | `index.vue:155` |

## 修改指南

| 任务 | 位置 |
|------|------|
| 修改刷新间隔 | `index.vue:981` `30_000`（毫秒） |
| 修改状态判断阈值 | `index.vue:340-345`（5/15分钟） |
| 修改累计重量字段名 | `index.vue:358, 459, 485, 525`（需要 grep 全文） |
| 修改子表名 | `index.vue:24` `apiDataDisplay` + `index.vue:1111, 1164` `getProductionData('CP3#', ...)` |
| 修改阈值路径 | `index.vue:104, 155` |
| 修复 visibility handler bug | `index.vue:1013, 1024-1029` |
| 修图表 DOM ID | `index.vue:604` |
| 调整零值保护 | `index.vue:195-207, 228-234` `zeroGuardAbs` |

## 修改影响范围

| 修改 | 影响 |
|------|------|
| 改子表名 | 所有 API 调用 + URL 显示 |
| 改阈值路径 | 加载/保存阈值失败 |
| 改 `getAlarmLevel` 逻辑 | 所有告警显示颜色 |
| 改 30秒刷新 | 数据更新频率 |
| 改 `formatTimestamp` | 表格时间显示 |
| 改 `formatNumber` | 表格数字显示 |

## 复制本产线页面创建新产线

1. 复制整个 `cp3/` 目录
2. 修改：
   - `index.vue:24` 子表名（如 `'BBPM-1#'`）
   - `index.vue:104, 155` 阈值路径（如 `bbpm_1`）
   - `index.vue:1013, 1024-1029` visibility handler 名
   - `index.vue:604` 图表 DOM ID
   - `index.vue:1111, 1164` `getProductionData` 子表参数
   - `index.vue:534, 540-543` KPI 卡片中的字段名（如果新产线字段不同）
3. 在 `router/routes` 中添加新路由
4. 在 `dashboard/overview/index.vue` 的 `fallbackLines` / `routeMap` / `lineNameMapping` 同步添加
