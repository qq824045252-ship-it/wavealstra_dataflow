# dashboard/ - 仪表板模块

> 系统监控仪表板（系统概览、告警中心、系统健康、图表分析、工作台）。

## 子目录索引

| 子目录 | 主文件 | 行数 | 自动刷新 | 关键功能 | README |
|--------|--------|------|----------|----------|--------|
| `overview/` | `index.vue` | ~640 | 30秒 | 产线状态总览 + 告警统计 | [详细](./overview/README.md) |
| `alert-center/` | `index.vue` | ~1289 | 30秒 | 实时/历史告警 + 详情 + 批量操作 | [详细](./alert-center/README.md) |
| `system-health/` | `index.vue` | ~296 | 无 | CPU/内存/磁盘/网络 ECharts | [详细](./system-health/README.md) |
| `analytics/` | 5 文件 | ~390 | 无 | 演示图表（KPI+趋势+对比） | [详细](./analytics/README.md) |
| `workspace/` | `index.vue` | ~266 | 无 | 工作台首页 | [详细](./workspace/README.md) |
| `performance-analysis/` | `index.vue` | 15 | 无 | **占位页面** | [详细](./performance-analysis/README.md) |

## 关键依赖

- `#/api/production` - `getAllLineStatus` / `getSystemMetrics` / `getProductionData`
- `#/config/production-lines` - 产线配置
- `#/store/alert` - `useAlertStore` 全局告警状态
- `@vben/common-ui` - 共享组件
- `@vben/plugins/echarts` - ECharts 包装

## 调试速查

| 现象 | 排查起点 |
|------|----------|
| 概览页 PBP/THF 跳转 404 | `overview/index.vue:333-334` 路由路径不一致 |
| 告警中心类型不显示 | `alert-center/index.vue:46, 385-390` 两处映射 |
| 系统健康回退 mock | `system-health/index.vue:53-55` API 失败 |
| 工作台访问来源图缺失 | `workspace/index.vue:24` 跨目录引用 |
| 30秒刷新不工作 | 页面 `onUnmounted` 中是否 `clearInterval` |

## 共同模式

```typescript
// 30秒自动刷新模板
onMounted(() => {
  startAutoRefresh();  // 立即执行 + setInterval
});
onUnmounted(() => {
  stopAutoRefresh();   // clearInterval
});
```

## 真实数据流概览

```
浏览器
  ↓ 30秒轮询
前端组件 (overview / alert-center)
  ↓ fetch
后端 FastAPI (http://localhost:8000)
  ↓ 查询
TDengine 时序数据库
```

## 修改影响

| 修改 | 同步影响 |
|------|----------|
| 后端 `/api/alerts` 字段变更 | `alert-center` + `overview` 告警统计 |
| 后端 `/api/production/status` 字段变更 | `overview` 产线状态 |
| 后端 `/api/metrics/system` 字段变更 | `system-health` |
| 新增产线 | `overview` 的 `fallbackLines` / `routeMap` / `lineNameMapping` / `loadLineStatus` 过滤 |
| `@vben/common-ui` 组件升级 | 多个页面（`workspace` / `analytics`） |
