# workspace/ - 工作台

> 工作台首页，展示项目列表、快捷导航、待办事项和最新动态。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~266 | 工作台主页面 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:1-7` | imports | 4 个 Workbench 类型 |
| `index.vue:9` | `import { ref } from 'vue'` | |
| `index.vue:10-22` | imports | `useRouter` + Workbench 共享组件 + `openWindow` 工具 |
| `index.vue:24` | `import AnalyticsVisitsSource from '../analytics/analytics-visits-source.vue'` | **跨目录引用** |
| `index.vue:26` | `userStore` | 当前用户 |
| `index.vue:31-86` | `projectItems` | **项目列表**（6项：Github/Vue/Html5/Angular/React/Js） |
| `index.vue:89-126` | `quickNavItems` | **快捷导航**（6项：首页/仪表盘/组件/系统管理/权限管理/图表） |
| `index.vue:128-159` | `todoItems` | **待办事项**（5项） |
| `index.vue:160-200+` | `trendItems` | **最新动态**（6项） |
| `index.vue:200+` | `<template>` | 模板（5个 Workbench 组件 + AnalyticsVisitsSource） |

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 访问来源图不显示 | 跨目录引用路径错 | `index.vue:24` 检查 `'../analytics/analytics-visits-source.vue'` |
| 路由跳转失败 | `url` 配置错误 | `quickNavItems.url` 字段 |
| 外部链接打不开 | `openWindow` 调用 | 检查 `@vben/utils` 工具实现 |
| 项目卡片不渲染 | 数据类型不匹配 | `index.vue:31` `WorkbenchProjectItem[]` 类型 |

## 静态数据 vs 动态数据

**所有数据当前都是静态数组**（hardcoded in `index.vue:31-200+`），如需从 API 加载：
1. 改用 `ref` + `onMounted` 中调用 API
2. 替换数组字面量

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加项目 | `projectItems` `index.vue:31-86` |
| 添加快捷导航 | `quickNavItems` `index.vue:89-126` |
| 添加待办 | `todoItems` `index.vue:128-159` |
| 添加最新动态 | `trendItems` `index.vue:160-200+` |
| 接入真实 API | 将数组改为 `ref([])` + onMounted 加载 |
| 改用其他图表组件 | `index.vue:24` 替换 import |

## 依赖的共享组件（来自 `@vben/common-ui`）

| 组件 | 位置 | 用途 |
|------|------|------|
| `WorkbenchHeader` | 模板顶部 | 头部欢迎 |
| `WorkbenchProject` | 项目卡片 | 项目列表 |
| `WorkbenchQuickNav` | 导航卡片 | 快捷导航 |
| `WorkbenchTodo` | 待办列表 | 待办事项 |
| `WorkbenchTrends` | 动态列表 | 最新动态 |
| `AnalysisChartCard` | 图表容器 | 包裹 AnalyticsVisitsSource |

## 注意事项

- `url` 字段支持两种格式：以 `http` 开头 = 外部链接，否则 = 内部路由
- 头像类型：`svg:avatar-1` 等使用内置 SVG，其他可用 URL
- 数据全部硬编码，**生产环境建议从后端 API 加载**
