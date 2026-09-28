# analytics/ - 仪表板分析图表

> 仪表板中的 ECharts 图表组件集合（演示用，无真实数据）。

## 文件清单

| 文件 | 行数 | 图表类型 | DOM ID/选择器 | 用途 |
|------|------|----------|---------------|------|
| `index.vue` | ~96 | - | - | 主页面，组合下方子组件 |
| `analytics-trends.vue` | ~100 | 双折线面积图 | `#trend-chart` 或类似 | 流量趋势对比 |
| `analytics-visits.vue` | ~57 | 柱状图 | `barMaxWidth: 80` | 月访问量 |
| `analytics-visits-source.vue` | ~65 | 环形图 | 内径40%/外径65% | 访问来源 |
| `analytics-visits-sales.vue` | ~46 | 玫瑰图 | `roseType: 'radius'` | 销售构成 |
| `analytics-visits-data.vue` | ~82 | 雷达图 | 6 维指标 | 多平台访问 |

## 主页面结构 (index.vue)

```
┌──────────────────────────────────┐
│  AnalysisOverview (4 KPI 卡片)   │  用户量/访问量/下载量/使用量
├──────────────────────────────────┤
│  AnalysisChartsTabs (选项卡)      │  流量趋势 | 月访问量
├──────────┬──────────┬────────────┤
│访问数量  │访问来源  │访问来源    │  雷达图 | 环形图 | 玫瑰图
│(visits-  │(visits-  │(visits-    │
│ data)    │ source)  │ sales)     │
└──────────┴──────────┴────────────┘
```

## index.vue 关键代码

| 行号 | 内容 |
|------|------|
| `index.vue:1-21` | imports（包括5个子组件） |
| `index.vue:23-52` | `overviewItems` 静态 KPI 数据 |
| `index.vue:54-63` | `chartTabs` 选项卡配置 |
| `index.vue:67-95` | 模板布局 |

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 某个图表不显示 | 子组件 import 路径错 | `index.vue:17-21` |
| 模板 slot 名不匹配 | `#trends` / `#visits` 与 tabs value 不一致 | `index.vue:54-63` + `index.vue:70-75` |
| 共享组件找不到 | `@vben/common-ui` 未安装 | 重新 pnpm install |

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加新 KPI 卡片 | `overviewItems` `index.vue:23-52` |
| 添加新选项卡 | `chartTabs` + 模板 `<template #xxx>` |
| 替换图表组件 | 修改 `index.vue:17-21` 的 import + 模板使用 |
| 修改图标 | `index.vue:11-15` 从 `@vben/icons` 选择 |

## 子组件说明

各子图表组件相对独立，**数据全部硬编码**（演示用）。如需接入真实数据：
- 修改对应子组件的 `onMounted` 钩子
- 替换静态数据为 API 调用结果

## 共享依赖

```typescript
import { AnalysisChartCard, AnalysisChartsTabs, AnalysisOverview } from '@vben/common-ui';
import { SvgBellIcon, SvgCakeIcon, SvgCardIcon, SvgDownloadIcon } from '@vben/icons';
```
