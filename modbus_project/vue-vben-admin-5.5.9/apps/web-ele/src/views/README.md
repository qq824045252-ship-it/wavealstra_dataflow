# views/ - Vue 页面视图目录

> Modbus 生产监控系统的 Vue 前端页面视图层。每个子目录都有详细的 README 文档，**包含代码行号、bug 排查和修改指南**。

## 目录结构

```
views/
├── README.md               # 本文件
├── VUE_CODE_INDEX.md       # 全量代码索引（旧版）
├── _core/                  # 核心页面（认证/错误/关于）
├── analytics/              # 数据分析模块
├── dashboard/              # 仪表板模块
├── demos/                  # 演示模块
├── production/             # 生产监控模块（9个产线）
└── docs/                   # 组件文档索引（旧版）
```

## 子目录索引（带详细 README）

### [_core/ - 核心页面](./_core/README.md)
登录、注册、忘记密码、错误页面（404/403/500/offline/coming-soon）、关于页面。

### [analytics/ - 数据分析模块](./analytics/README.md)
- [data-statistics/](./analytics/data-statistics/README.md) - 生产日报表生成与预览（**含重量列自动发现、阈值统计**）
- [intelligent-analysis/](./analytics/intelligent-analysis/README.md) - ECharts 4图表（**注意：当前用模拟数据**）
- [statistics-export/](./analytics/statistics-export/README.md) - CSV/PDF/Excel 多格式导出

### [dashboard/ - 仪表板模块](./dashboard/README.md)
- [overview/](./dashboard/overview/README.md) - 产线状态总览（**PBP/THF 路由 bug**）
- [alert-center/](./dashboard/alert-center/README.md) - 实时/历史告警（**类型映射在两处**）
- [system-health/](./dashboard/system-health/README.md) - 系统健康 4图表
- [analytics/](./dashboard/analytics/README.md) - 演示图表（5文件）
- [workspace/](./dashboard/workspace/README.md) - 工作台首页
- [performance-analysis/](./dashboard/performance-analysis/README.md) - **占位页面**

### [demos/ - 演示模块](./demos/README.md)
- [element/](./demos/element/README.md) - Element Plus 组件演示
- [form/](./demos/form/README.md) - useVbenForm 演示

### [production/ - 生产监控模块](./production/README.md)
9 个产线详情页（**所有产线都有 visibility handler 命名 bug**）：
- [space-pouch/](./production/space-pouch/README.md) - 9个产线索引
  - [cp3/](./production/space-pouch/cp3/README.md) - CP3# 太空包
  - [cp5-1/](./production/space-pouch/cp5-1/README.md) - CP5-1#（**被智能分析硬编码**）
  - [cp5-2/](./production/space-pouch/cp5-2/README.md) - CP5-2#
  - [cp5-3/](./production/space-pouch/cp5-3/README.md) - CP5-3#
  - [pbp/](./production/space-pouch/pbp/README.md) - PBP# 纸袋（**字段名不同**）
  - [ssp1/](./production/space-pouch/ssp1/README.md) - SSP1#（**唯一命名正确**）
  - [ssp2/](./production/space-pouch/ssp2/README.md) - SSP2#（**命名正确**）
  - [thf/](./production/space-pouch/thf/README.md) - THF#（**4个包装机字段**）
  - [bbpm-1/](./production/space-pouch/bbpm-1/README.md) - BBPM-1#（**未在概览注册**）

## 🚨 关键 Bug 速查

修改或调试前必看：

| Bug | 位置 | 影响 |
|-----|------|------|
| **visibility handler 命名错** | 所有产线 `index.vue:1013, 1024-1029`（除 ssp1/ssp2） | 切换产线时 listener 残留 |
| **图表 DOM ID 写死** | 所有产线 `index.vue:604` | 命名不一致（实际无冲突） |
| **PBP 字段名差异** | `pbp/index.vue` | PBP 数据库用 `合计质量(kg)` 而非 `合计重量(kg)` |
| **THF 字段未告警** | `thf/index.vue:177-286` | `包装机测试值(kg)1#-4#` 未参与告警判断 |
| **PBP/THF 路由不一致** | `dashboard/overview/index.vue:333-334` | 点击跳转 404（路径应为 `space-pouch/pbp/thf`） |
| **BBPM-1 未注册** | `dashboard/overview/index.vue:200-335` | BBPM-1 不在概览页的列表/路由/映射中 |
| **告警类型映射两处** | `dashboard/alert-center/index.vue:46 + 385-390` | 修改需同步两处 |
| **`code-login.vue` 无发送验证码** | `_core/authentication/code-login.vue:57-60` | `handleLogin` 是占位 console.log |
| **注册/忘记密码/验证码登录 handleSubmit 是占位** | `_core/authentication/register.vue:84, code-login.vue:57, forget-password.vue:31` | 这三个未接真实 API |
| **概览/告警中心是顶层 API 检测** | `analytics/statistics-export/index.vue:146` | 应改为 onMounted |
| **智能分析图表用 mock** | `analytics/intelligent-analysis/index.vue:34, 140, 192-194, 225-236` | 趋势/效率/对比/实时都是硬编码 |
| **intelligent-analysis 中产线写死 CP5-1#** | `analytics/intelligent-analysis/index.vue` 多处 | 改 CP5-1 时需同步 |

## 技术栈

- **框架**: Vue 3 (Composition API + `<script setup>`)
- **UI 库**: Element Plus + @vben/common-ui
- **图表**: ECharts 5
- **路由**: Vue Router
- **状态管理**: Pinia
- **路径别名**: `#/` = `apps/web-ele/src/`

## 通用后端 API 路径

所有 API 请求发往 FastAPI 后端（默认 `http://localhost:8000`）：

| 接口 | 用途 | 调用方 |
|------|------|--------|
| `/api/production/data?sub_table=xxx` | 生产数据 | analytics/*, production/*, alert-center |
| `/api/production/status` | 产线状态 | overview |
| `/api/production/tables` | 产线列表 | intelligent-analysis |
| `/api/alerts` | 告警查询 | overview, alert-center |
| `/api/threshold/config/{device}` | 阈值配置 | production/*, data-statistics |
| `/api/metrics/system` | 系统指标 | overview, system-health |
| `/api/reports/export` | 异步导出 | statistics-export |
| `/api/reports/generate/{daily\|weekly\|monthly}` | 报表生成 | statistics-export |
| `/api/reports/download/*` | 报表下载 | statistics-export |

## 修改影响范围速查

修改任何产线时**应同步检查**：

1. `dashboard/overview/index.vue:200-335` - fallbackLines / routeMap / lineNameMapping
2. `dashboard/alert-center/index.vue:240` - `LINE_NAME_TO_SUB_TABLE`（来自 `#/config/production-lines`）
3. `analytics/intelligent-analysis/index.vue` - 是否有硬编码 `CP5-1#`
4. `analytics/data-statistics/index.vue:65-88, 256-305` - `lineGroups` + `findWeightColumn`
5. `analytics/statistics-export/index.vue:42-65` - `lineGroups`
6. 后端 `Fastapi/services/threshold_utils.py`
