# analytics/ - 数据分析模块

> 生产数据的统计分析、智能图表分析和报表导出。

## 子目录

| 子目录 | Vue文件 | 行数 | 关键功能 | README |
|--------|---------|------|----------|--------|
| `data-statistics/` | `index.vue` | ~1543 | 日报表生成 + 预览 + 阈值统计 | [详细](./data-statistics/README.md) |
| `intelligent-analysis/` | `index.vue` | ~1067 | ECharts 多维图表（趋势/效率/对比/实时） | [详细](./intelligent-analysis/README.md) |
| `statistics-export/` | `index.vue` | ~926 | CSV/PDF/Excel 多格式导出中心 | [详细](./statistics-export/README.md) |

## 子模块依赖关系

```
data-statistics ──┐
                  ├──> 后端 /api/production/data
intelligent-analysis
statistics-export ──┘
```

所有子模块都通过 `#/api/production` / `#/api/config` / `#/config/production-lines` 访问后端。

## 产线配置

`#/config/production-lines` 定义了所有产线信息：
- CP5-1#, CP5-2#, CP5-3#, CP3#, SSP1#, SSP2# (太空包)
- PBP# (纸袋)
- THF# (灌充)

## 调试速查

| 现象 | 排查位置 |
|------|----------|
| 数据为空 | 后端 `/api/production/data` 是否正常 |
| 图表不显示 | `document.querySelector('#xxx-chart')` 是否能找到 DOM |
| 导出失败 | `buildApiUrl()` 返回的 URL 是否正确（参考 `#/api/config`） |
| 阈值不生效 | 后端 `/api/threshold/config/{device}` 返回值 |
| 报表下载文件名乱码 | 检查 `encodeURIComponent` |

## 修改影响

| 修改 | 同步影响 |
|------|----------|
| 改 `PRODUCTION_LINES` 配置 | 3 个子模块的产线列表全部变化 |
| 改后端 API 路径 | 3 个子模块的 `buildApiUrl()` 调用 |
| 改阈值规则结构 | 需同时检查 3 个子模块的 `ThresholdConfig` 接口 |

## 注意事项

1. **三个子模块都有 `checkApiConnection()` 重复代码** —— 后续可抽取
2. **`lineGroups` 在 data-statistics 和 statistics-export 中重复定义** —— 应统一从 `PRODUCTION_LINES` 派生
3. **阈值告警由后端统一处理** —— 前端只做展示，不要重复实现
4. **CSV 导出是流式的**（同步），Excel/PDF 是异步的（任务队列）—— 后端实现不同
