# alert-center/ - 告警中心

> 实时告警与历史告警管理页面（双 Tab + 详情弹窗 + 批量操作）。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~1289 | 告警中心主页面 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:1-15` | imports | `queryAlerts` / `markAlertAsRead` / `markAlertsAsReadBatch` / `deleteAlertsInBatch` + `useAlertStore` |
| `index.vue:16-19` | 核心状态 | `activeTab` / `activeFilter` / `autoRefreshTimer` |
| `index.vue:22-26` | 详情模态框 | `showDetailModal` / `detailData` / `currentAlertDetail` |
| `index.vue:28-32` | 操作状态 | `realtimeAlertsFromBackend` / `readingAlertIds` / `batchReadLoading` |
| `index.vue:34-39` | `formatAlertDate()` | 告警时间格式化（中文） |
| `index.vue:41-50` | `mapBackendAlert()` | **后端→前端类型映射**（`critical` → `error`） |
| `index.vue:52-54` | `isAlertReading` / `isHistoryAlertSelected` | 选中状态检查 |
| `index.vue:57-94` | `fetchRealtimeAlertsFromBackend()` | **加载当天未读告警** |
| `index.vue:96-99` | `refreshAlertLists()` | 刷新实时+历史 |
| `index.vue:101-117` | `markRealtimeAlertAsRead(alertId)` | 单条标记已读 |
| `index.vue:119-137` | `clearRealtimeAlerts()` | **批量标记已读** |
| `index.vue:140-150` | `startAutoRefresh()` | **30秒自动刷新** |
| `index.vue:153-159` | `stopAutoRefresh()` | 停止刷新 |
| `index.vue:162-171` | `onMounted` / `onUnmounted` | 生命周期（启动/停止刷新） |
| `index.vue:174-198` | `realtimeAlerts` computed | 实时告警（含类型筛选） |
| `index.vue:201-213` | `errorCount` / `warningCount` / `infoCount` | 统计 computed |
| `index.vue:216-308` | `viewDetail(alertId)` | **查看告警详情**（容差60秒匹配数据点） |
| `index.vue:311-325` | `getFieldLabel()` | 字段名→中文标签 |
| `index.vue:328-349` | `formatValue()` | 字段值格式化（时间特殊处理） |
| `index.vue:352-358` | `historyFilter` | 历史筛选条件 |
| `index.vue:361-362` | `backendHistoryAlerts` | 历史告警列表 |
| `index.vue:365-416` | `loadHistoryFromBackend()` | **历史告警加载**（含类型映射 `error` → `critical`） |
| `index.vue:418-450` | `filteredHistory` computed | 应用筛选 + 时间倒序 |
| `index.vue:452-462` | `currentPage` / `paginatedHistory` | 分页 |
| `index.vue:464-468` | `allPaginatedHistorySelected` | 全选状态 |
| `index.vue:472-481` | `toggleHistorySelection()` | 单条切换 |
| `index.vue:483-496` | `toggleSelectAllPaginatedHistory()` | 全选切换 |
| `index.vue:498-522` | `deleteSelectedHistoryAlerts()` | **批量删除历史告警** |
| `index.vue:524-528` | `searchHistory()` | 历史搜索（重置页码+重新加载） |
| `index.vue:531-602` | `exportToExcel()` | **导出 Excel**（HTML表格blob） |
| `index.vue:605-610` | `watch(activeTab)` | 切换到历史时重新加载 |
| `index.vue:612-617` | `filterByType(type)` | **统计卡片点击筛选**（再次点击取消） |
| `index.vue:620+` | `<template>` | 模板（KPI卡片 + Tabs + 表格 + 详情弹窗） |

## 告警类型映射（重要！）

后端 → 前端 映射在两处：

1. **mapBackendAlert** `index.vue:46`：`critical` → `error`
2. **loadHistoryFromBackend** `index.vue:385-390`：
   - 前端 `error` → 后端 `critical`
   - 前端 `warning` → 后端 `warning`

**修改告警类型时需同时改这两处** ⚠️

## 自动刷新机制

```
onMounted (162)
  → startAutoRefresh() (140)
    → 立即 fetchRealtimeAlertsFromBackend()
    → setInterval 30秒后重复
onUnmounted (169)
  → stopAutoRefresh() (153)
    → clearInterval
```

## 详情匹配逻辑

`viewDetail()` `index.vue:216` 的核心：
1. 根据告警的 `productionLine` 查找子表名（`LINE_NAME_TO_SUB_TABLE` 来自 `#/config/production-lines`）
2. 调用 `/api/production/data?sub_table=xxx` 获取数据
3. 遍历数据，查找时间戳与告警时间差最小的行（**容差 60 秒**）
4. 显示该行的完整数据作为详情

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 告警类型不显示 | `mapBackendAlert` 映射错 | `index.vue:46` |
| 实时告警不自动刷新 | `setInterval` 未启动或未清理 | `index.vue:140-159` |
| 详情显示"未找到对应时间点的数据" | 时间容差超过 60 秒 | `index.vue:294` 调整 `minDiff < 60_000` |
| 历史告警筛选无效 | `historyFilter.type` 映射错 | `index.vue:385-390` |
| 批量删除失败 | `deleteAlertsInBatch` API 问题 | 后端 `Fastapi/api/alerts.py` |
| 切换 Tab 不加载 | `watch(activeTab)` 未触发 | `index.vue:605-610` |
| 导出 Excel 文件名乱码 | `download` 属性 | `index.vue:597` |
| 产线名称不匹配 | `LINE_NAME_TO_SUB_TABLE` 配置 | `#/config/production-lines` |
| "清除筛选"按钮不显示 | `activeFilter` 已清空 | `index.vue:634` `v-if="activeFilter"` |

## 修改指南

| 任务 | 位置 |
|------|------|
| 修改自动刷新间隔 | `index.vue:147` `30_000`（毫秒） |
| 调整详情匹配容差 | `index.vue:294` `60_000`（1分钟） |
| 添加新告警类型 | 修改两处映射 `index.vue:46` 和 `index.vue:385-390` |
| 修历史筛选字段 | `historyFilter` `index.vue:352-358` |
| 修改分页大小 | `pageSize` `index.vue:454`（当前10） |
| 修 Excel 导出格式 | `index.vue:531-602` `exportToExcel` |
| 修改标签页 | `index.vue:16` `activeTab` ref |

## 修改影响范围

| 修改 | 影响 |
|------|------|
| 改 `activeTab` 默认值 | 进入页面的默认 tab |
| 改 `mapBackendAlert` | 所有告警的显示类型 |
| 改告警时间容差 | 详情匹配成功率 |
| 改 `queryAlerts` 参数 | 后端查询条件 |
| 改 `REFRESH_INTERVAL` | 30秒刷新的频率 |
