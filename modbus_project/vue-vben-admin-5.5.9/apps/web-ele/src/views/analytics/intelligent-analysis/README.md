# intelligent-analysis/ - 智能分析

> 基于 ECharts 的智能生产数据分析页面（4个图表：趋势/效率/对比/实时）。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~1067 | 智能分析仪表板（图表 + KPI 卡片） |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:4` | `import * as echarts from 'echarts'` | ECharts 全量引入 |
| `index.vue:6-9` | 4个 chart 变量 | `trendChart` / `efficiencyChart` / `compareChart` / `realtimeChart`（**模块级**） |
| `index.vue:12-102` | `initTrendChart()` | **趋势图**：CP5-1# 24小时累计总量 |
| `index.vue:105-157` | `initEfficiencyChart()` | **效率图**：柱状图（00/04/08/12/16/20时段） |
| `index.vue:160-199` | `initCompareChart()` | **对比图**：雷达图（产量/效率/质量/能耗/稳定性/维护） |
| `index.vue:202-242` | `initRealtimeChart()` | **实时图**：双仪表盘（生产速度/设备温度） |
| `index.vue:245-280` | `switchChart(chartType)` | **选项卡切换**（含 setTimeout 100ms 延迟初始化） |
| `index.vue:283-346` | `handleExportReport()` | **Excel 报表导出** |
| `index.vue:348-366` | `onMounted` | 页面挂载（setTimeout 100ms 后初始化图表 + 绑定tab事件） |
| `index.vue:371+` | `<template>` | 模板（KPI卡片 + 4个图表） |
| `index.vue:458-464` | 趋势时间范围下拉 | "本周/本月/本季度" 静态选项（**未联动**）⚠️ |

## 图表 DOM ID 与初始化对应

| DOM ID | 初始化函数 | 模板位置 |
|--------|-----------|----------|
| `#cp5-trend-chart` | `initTrendChart()` | 趋势预测卡片 |
| `#cp5-efficiency-chart` | `initEfficiencyChart()` | 效率分析卡片 |
| `#cp5-compare-chart` | `initCompareChart()` | 设备对比卡片 |
| `#cp5-realtime-chart` | `initRealtimeChart()` | 实时监控卡片 |

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 图表不显示 | DOM 元素未找到（页面渲染时序问题） | `index.vue:14/107/162/204` 的 `if (!chartDom) return` |
| 切换Tab后图表不显示 | 图表实例未创建 | `index.vue:275-279` 的 `setTimeout 100ms` |
| 趋势图随机数据 | **当前使用模拟数据 `Math.random()`** ⚠️ | `index.vue:34` `values.push(Math.round(i * 110 + Math.random() * 40 + i * 20))` |
| 导出报 404 | 后端 `/api/reports/export` 未实现 | 后端 `Fastapi/api/reports.py` |
| 雷达图指标不符 | indicator 配置问题 | `index.vue:176-183` |
| 仪表盘数值不变 | 硬编码 125/45 | `index.vue:225,236` 需改为 API 实时数据 |

## 已知问题（待优化）

1. **趋势图当前用 `Math.random()` 模拟数据** (`index.vue:34`)，需要改为 API 调用 `getProductionData`
2. **效率图数据硬编码** (`index.vue:140`)，需要对接实时数据
3. **对比图数据硬编码** (`index.vue:192-194`)，需要动态计算多产线对比
4. **实时仪表盘硬编码** (`index.vue:225,236`)，需要对接设备实时状态
5. **趋势时间下拉不联动** (`index.vue:458-464`)，切换选项不重新加载数据

## 修改指南

| 任务 | 位置 |
|------|------|
| 接入真实趋势数据 | `index.vue:21-35`，替换随机数据，调用 `#/api/production` |
| 接入效率数据 | `index.vue:136-156`，按产线分组计算效率 |
| 接入设备对比数据 | `index.vue:188-198`，动态填充 5-6 个产线 |
| 修改雷达指标维度 | `index.vue:176-183` `indicator` 数组 |
| 修改颜色主题 | 搜索 `color: '#1890ff'` 等（多处） |
| 调整选项卡切换动画 | `index.vue:245-280` |
| 修改导出格式 | `index.vue:283-346` `handleExportReport()` 改 format 字段 |
| 修改默认产线 | **当前硬编码 CP5-1#**，全局搜索 `CP5-1` 替换 |

## 数据流（待实现）

```
API 真实数据流（需修改）：
getProductionData() → 计算每小时累计 → setOption
```
