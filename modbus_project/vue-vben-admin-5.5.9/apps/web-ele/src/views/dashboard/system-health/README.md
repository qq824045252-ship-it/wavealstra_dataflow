# system-health/ - 系统健康监控

> 服务器系统健康指标可视化（CPU/内存/磁盘/网络 4 个 ECharts 趋势图）。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~296 | 系统健康监控页面 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:2-9` | imports | `EchartsUI` / `useEcharts`（**使用 Vben 插件，不是直接 echarts**）+ `getApiUrl` |
| `index.vue:10-22` | `SystemMetricPoint` 类型 | 11 字段指标数据 |
| `index.vue:24-32` | 4 个 chart ref | `cpuChartRef` / `memChartRef` / `diskChartRef` / `netChartRef` |
| `index.vue:29-32` | `useEcharts(ref)` | **4 个渲染函数**：`renderCpuChart` / `renderMemChart` / `renderDiskChart` / `renderNetChart` |
| `index.vue:34-38` | 状态 | `metrics` / `errorMsg` / `API_BASE` |
| `index.vue:40-42` | `onMounted` | 页面挂载时 `loadMetrics()` |
| `index.vue:44-63` | `loadMetrics()` | **加载指标**（3秒超时？无） |
| `index.vue:65-` | `renderCharts()` | **核心：渲染4个图表** |
| `index.vue:71-101` | CPU 图表配置 | 蓝色线 (`#3b82f6`) |
| `index.vue:104-134` | 内存图表配置 | 橙色线 (`#f59e0b`) |
| `index.vue:137-167` | 磁盘图表配置 | 紫色线 (`#8b5cf6`) |
| `index.vue:169-` | 网络图表配置 | 双线（发送/接收） |
| `index.vue:210+` | `formatTimeLabel()` / `buildMockMetrics()` | 辅助函数 |

## 图表配置速查

| 图表 | DOM ref | 颜色 | 字段 |
|------|---------|------|------|
| CPU | `cpuChartRef` | `#3b82f6` (蓝) | `cpu_usage` |
| 内存 | `memChartRef` | `#f59e0b` (橙) | `memory_usage` |
| 磁盘 | `diskChartRef` | `#8b5cf6` (紫) | `disk_usage` |
| 网络 | `netChartRef` | `#6366f1` (蓝紫) | `network_sent_mbps` / `network_recv_mbps` |

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 图表不显示 | `EchartsUI` 组件未在模板中注册 | 模板中的 `<EchartsUI ref="xxxChartRef" />` |
| 图表数据为空 | API 返回值不是数组 | `index.vue:52` `Array.isArray(data)` |
| 页面一直回退到 mock | API 报错或无数据 | `index.vue:53-55` 抛出 `接口无数据` |
| 图表显示时间轴不对 | `formatTimeLabel` 处理出错 | `index.vue:210+` |
| 4个图表同时不渲染 | `renderCharts()` 异常 | `index.vue:65`（任何一个 chart 失败都会中断后续）⚠️ |

## API 接口

| 接口 | 方法 | 用途 |
|------|------|------|
| `/api/metrics/system?format=json` | GET | 获取系统指标时间序列 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加新指标图表 | 1) `template` 中添加 `<EchartsUI ref="xxxChartRef" />` 2) 添加 `useEcharts` 3) `renderCharts` 中添加配置 |
| 修改图表颜色 | `lineStyle.color` 各图表配置 |
| 修改 Y 轴范围 | `yAxis.min/max`（当前固定 0-100） |
| 接入实时刷新 | `index.vue:40-42` `onMounted` 中添加 `setInterval` |
| 修改 mock 数据 | `buildMockMetrics()` |
| 修改时间标签格式 | `formatTimeLabel()` |

## 已知问题

1. **`renderCharts()` 没有独立的 try-catch** - 一个图表失败会导致后续图表不渲染
2. **没有自动刷新** - 仅在 onMounted 加载一次
3. **API URL 拼接**: `getApiUrl('api/metrics/system?format=json')` - 注意 `api` 前缀没有 `/`，需看 `getApiUrl` 实现

## 调试步骤

1. 打开浏览器控制台，查看 `loadMetrics` 是否成功
2. 检查 `metrics.value` 是否有数据
3. 手动调用 `renderCharts()` 看图表是否绘制
4. 检查 `EchartsUI` 组件是否在模板正确使用
