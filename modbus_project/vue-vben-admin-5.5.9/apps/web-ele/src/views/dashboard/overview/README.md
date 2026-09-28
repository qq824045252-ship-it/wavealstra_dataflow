# overview/ - 系统概览

> 系统总览页面，显示产线状态、系统指标、告警统计。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~640 | 系统概览主页面 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:2` | `import type { LineStatus } from '#/api/production'` | 产线状态类型 |
| `index.vue:4-8` | 关键 import | `getAllLineStatus` / `getSystemMetrics` API |
| `index.vue:9` | `const router = useRouter()` | 用于页面跳转 |
| `index.vue:11-21` | 告警统计 ref | `alertStats` / `totalAlerts` / `errorCount` / `warningCount` |
| `index.vue:24` | `todayAlerts` | 当日告警列表（用于产线卡片告警标记） |
| `index.vue:26-38` | `SystemMetricPoint` 类型 | 系统指标数据形状（11字段） |
| `index.vue:40-44` | 状态 | `metrics` / `REFRESH_INTERVAL = 30_000`（30秒） |
| `index.vue:47-53` | `uptimeText` | 运行时间格式（天/小时） |
| `index.vue:55-69` | `totalDevices` / `producingDevices` | 设备数（计算属性） |
| `index.vue:71-82` | `onMounted` | **启动3个加载 + 30秒定时刷新** |
| `index.vue:84-90` | `onUnmounted` | **清理定时器**（防内存泄漏） |
| `index.vue:93-134` | `loadAlertStats()` | 加载今日告警（**注意：用 `format=json` 参数**） |
| `index.vue:137-181` | `updateLineAlertStatus()` | **产线告警状态映射**（注意 `lineNameMapping` 表） |
| `index.vue:183-197` | `loadMetrics()` | 加载系统指标 |
| `index.vue:200-217` | `fallbackLines` / `paperBagLines` / `fillingLines` | 默认产线（API失败时用） |
| `index.vue:219-299` | `loadLineStatus()` | **核心：加载产线状态**（按产线分类过滤） |
| `index.vue:301-308` | `statusBadgeClass()` | 状态徽章样式（running/warning/down） |
| `index.vue:310-316` | `formatWeight()` | 重量显示（kg + 吨） |
| `index.vue:319-321` | `goToAlertCenter()` | 跳转到 `/dashboard/alert-center` |
| `index.vue:324-343` | `goToLineDetail()` | **产线路由映射**（点击卡片跳转） |
| `index.vue:348-368` | `buildMockMetrics()` | **系统指标模拟数据**（API失败时用） |
| `index.vue:371+` | `<template>` | 页面布局 |

## 产线状态过滤逻辑

`loadLineStatus()` (`index.vue:219`) 根据产线名称分到3个数组：
- `lineStatus`: CP5-1#, CP5-2#, CP5-3#, CP3#, SSP1#, SSP2#（太空包）
- `paperBagLines`: PBP（纸袋）
- `fillingLines`: THF（灌充）

`index.vue:227-234` 的 `filter` 是硬编码的，**新增产线需要修改**。

## 产线路由映射

`goToLineDetail()` `index.vue:326-335` 的 `routeMap`：

| 产线 | 路由 |
|------|------|
| CP5-1# | `/production/space-pouch/cp5-1` |
| CP5-2# | `/production/space-pouch/cp5-2` |
| CP5-3# | `/production/space-pouch/cp5-3` |
| CP3# | `/production/space-pouch/cp3` |
| SSP1# | `/production/space-pouch/ssp1` |
| SSP2# | `/production/space-pouch/ssp2` |
| PBP | `/production/paper-bag/pbp` ⚠️ |
| THF | `/production/filling/thf` ⚠️ |

**注意：PBP/THF 路由路径与实际目录（`/production/space-pouch/pbp/thf`）不一致** —— 可能是历史遗留

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 页面不刷新数据 | `refreshTimer` 未启动 | `index.vue:77-82` `onMounted` 中的 `setInterval` |
| 跳转到 PBP/THF 报 404 | 路由路径与目录不一致 | `index.vue:333-334` 修正为 `space-pouch/pbp/thf` |
| 告警标记不显示 | 产线名称不匹配 | `index.vue:140-157` `lineNameMapping` 表 |
| 告警统计为 0 | API 返回 `format` 不是 json | `index.vue:104` `format=json` 参数 |
| 设备数不对 | 产线过滤写死 | `index.vue:227-234` |
| running 状态误判 | 后端 status 字段值不一致 | 检查后端 `/api/production/status` 返回 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 新增产线 | 1) `fallbackLines` `index.vue:200` 2) `loadLineStatus` 过滤 `index.vue:227` 3) `routeMap` `index.vue:326-335` 4) `lineNameMapping` `index.vue:140-157` |
| 修改刷新间隔 | `REFRESH_INTERVAL` `index.vue:44`（毫秒） |
| 修改告警筛选条件 | `loadAlertStats` `index.vue:104` 调整 `format=json` 等参数 |
| 修复 PBP/THF 路由 | `index.vue:333-334` 改为 `space-pouch/pbp/thf` |
| 添加新的统计指标卡片 | `<template>` 区块（`index.vue:371+`）和计算属性 |

## 修改影响范围

| 修改 | 影响 |
|------|------|
| 改 `routeMap` | 点击产线卡片的跳转 |
| 改 `lineNameMapping` | 告警与产线卡片的关联 |
| 改 `REFRESH_INTERVAL` | 全部3个数据加载的频率 |
| 改 `loadLineStatus` 过滤 | 哪些产线显示在系统概览中 |
| 改 `fallbackLines` | API失败时的兜底显示 |
