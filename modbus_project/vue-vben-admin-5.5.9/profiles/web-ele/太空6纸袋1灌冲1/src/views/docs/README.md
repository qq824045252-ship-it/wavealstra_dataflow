# Vue 组件代码索引文档汇总

> 本目录包含 `views` 目录下所有 Vue 组件的详细代码索引文档生成时间：2026-03-18

## 📚 文档清单

共创建 **31** 个详细的代码索引文档，覆盖所有 30 个 Vue 文件。

### 📊 Analytics 模块 (数据分析)

| 文档 | 对应 Vue 文件 | 功能描述 |
| --- | --- | --- |
| [data-statistics.md](./analytics/data-statistics.md) | `analytics/data-statistics/index.vue` | 生产数据统计报表生成与预览 |
| [intelligent-analysis.md](./analytics/intelligent-analysis.md) | `analytics/intelligent-analysis/index.vue` | 智能生产数据分析（ECharts） |
| [statistics-export.md](./analytics/statistics-export.md) | `analytics/statistics-export/index.vue` | 统计报表导出中心 |

### 📈 Dashboard 模块 (仪表板)

#### 主页面

| 文档 | 对应 Vue 文件 | 功能描述 |
| --- | --- | --- |
| [alert-center/index.md](./dashboard/alert-center/index.md) | `dashboard/alert-center/index.vue` | 告警中心 - 实时/历史告警管理 |
| [analytics/index.md](./dashboard/analytics/index.md) | `dashboard/analytics/index.vue` | 分析仪表板主页面 |
| [overview/index.md](./dashboard/overview/index.md) | `dashboard/overview/index.vue` | 系统概览 - 产线监控总览 |
| [performance-analysis/index.md](./dashboard/performance-analysis/index.md) | `dashboard/performance-analysis/index.vue` | 性能分析页面（占位） |
| [system-health/index.md](./dashboard/system-health/index.md) | `dashboard/system-health/index.vue` | 系统健康监控 |
| [workspace/index.md](./dashboard/workspace/index.md) | `dashboard/workspace/index.vue` | 工作台首页 |

#### 图表组件

| 文档 | 对应 Vue 文件 | 功能描述 |
| --- | --- | --- |
| [analytics/analytics-trends.md](./dashboard/analytics/analytics-trends.md) | `dashboard/analytics/analytics-trends.vue` | 流量趋势折线图 |
| [analytics/analytics-visits-data.md](./dashboard/analytics/analytics-visits-data.md) | `dashboard/analytics/analytics-visits-data.vue` | 访问数据雷达图 |
| [analytics/analytics-visits-sales.md](./dashboard/analytics/analytics-visits-sales.md) | `dashboard/analytics/analytics-visits-sales.vue` | 访问销售玫瑰图 |
| [analytics/analytics-visits-source.md](./dashboard/analytics/analytics-visits-source.md) | `dashboard/analytics/analytics-visits-source.vue` | 访问来源环形图 |
| [analytics/analytics-visits.md](./dashboard/analytics/analytics-visits.md) | `dashboard/analytics/analytics-visits.vue` | 月访问量柱状图 |

### 🎨 Demos 模块 (演示)

| 文档 | 对应 Vue 文件 | 功能描述 |
| --- | --- | --- |
| [element.md](./demos/element.md) | `demos/element/index.vue` | Element Plus 组件演示 |
| [form-basic.md](./demos/form-basic.md) | `demos/form/basic.vue` | 基础表单演示 |

### 🏭 Production 模块 (生产监控)

| 文档 | 对应 Vue 文件 | 产线名称 | 产线类型 |
| --- | --- | --- | --- |
| [\_template.md](./production/_template.md) | - | 产线详情页模板 | 通用模板 |
| [cp3.md](./production/cp3.md) | `production/space-pouch/cp3/index.vue` | CP3# | 太空包 |
| [cp5-1.md](./production/cp5-1.md) | `production/space-pouch/cp5-1/index.vue` | CP5-1# | 太空包 |
| [cp5-2.md](./production/cp5-2.md) | `production/space-pouch/cp5-2/index.vue` | CP5-2# | 太空包 |
| [cp5-3.md](./production/cp5-3.md) | `production/space-pouch/cp5-3/index.vue` | CP5-3# | 太空包 |
| [pbp.md](./production/pbp.md) | `production/space-pouch/pbp/index.vue` | PBP# | 纸袋 |
| [ssp1.md](./production/ssp1.md) | `production/space-pouch/ssp1/index.vue` | SSP1# | 太空包 |
| [ssp2.md](./production/ssp2.md) | `production/space-pouch/ssp2/index.vue` | SSP2# | 太空包 |
| [thf.md](./production/thf.md) | `production/space-pouch/thf/index.vue` | THF# | 灌充 |

### ⚙️ Core 模块 (核心页面)

| 文档 | 对应 Vue 文件 | 功能描述 |
| --- | --- | --- |
| [about.md](./_core/about.md) | `_core/about/index.vue` | 关于页面 |
| [login.md](./_core/login.md) | `_core/authentication/login.vue` | 用户登录 |
| [code-login.md](./_core/code-login.md) | `_core/authentication/code-login.vue` | 手机验证码登录 |
| [forget-password.md](./_core/forget-password.md) | `_core/authentication/forget-password.vue` | 忘记密码 |
| [qrcode-login.md](./_core/qrcode-login.md) | `_core/authentication/qrcode-login.vue` | 二维码登录 |
| [register.md](./_core/register.md) | `_core/authentication/register.vue` | 用户注册 |
| [fallback.md](./_core/fallback.md) | `_core/fallback/*.vue` | 错误页面集合（403/404/500/离线/即将上线） |

---

## 📁 目录结构

```
docs/
├── README.md                          # 本文档
├── analytics/                         # 数据分析模块文档
│   ├── data-statistics.md
│   ├── intelligent-analysis.md
│   └── statistics-export.md
├── dashboard/                         # 仪表板模块文档
│   ├── analytics/                     # 图表组件
│   │   ├── analytics-trends.md
│   │   ├── analytics-visits-data.md
│   │   ├── analytics-visits-sales.md
│   │   ├── analytics-visits-source.md
│   │   └── analytics-visits.md
│   ├── alert-center/
│   │   └── index.md
│   ├── analytics/
│   │   └── index.md
│   ├── overview/
│   │   └── index.md
│   ├── performance-analysis/
│   │   └── index.md
│   ├── system-health/
│   │   └── index.md
│   └── workspace/
│       └── index.md
├── demos/                             # 演示模块文档
│   ├── element.md
│   └── form-basic.md
├── production/                        # 生产监控模块文档
│   ├── _template.md                   # 产线页面模板
│   ├── cp3.md
│   ├── cp5-1.md
│   ├── cp5-2.md
│   ├── cp5-3.md
│   ├── pbp.md
│   ├── ssp1.md
│   ├── ssp2.md
│   └── thf.md
└── _core/                             # 核心页面文档
    ├── about.md
    ├── code-login.md
    ├── fallback.md
    ├── forget-password.md
    ├── login.md
    ├── qrcode-login.md
    └── register.md
```

---

## 📖 文档内容说明

每个代码索引文档包含以下章节：

1. **组件基本信息** - 名称、路径、功能描述、代码行数、技术栈
2. **目录结构** - 文件层级关系
3. **Import 依赖** - 所有导入的模块和组件
4. **响应式变量** - ref/reactive 定义的变量表格
5. **计算属性** - computed 定义的属性
6. **函数说明** - 所有函数的详细说明（参数、返回值、功能）
7. **监听器** - watch 监听器的说明
8. **生命周期** - 生命周期钩子的说明
9. **Template 结构** - 模板 DOM 结构说明
10. **接口定义** - TypeScript 接口定义
11. **API 调用** - 所有 API 端点说明
12. **依赖关系图** - 模块依赖可视化
13. **注意事项** - 实现细节和开发建议

---

## 🔧 产线页面特殊说明

产线详情页面（CP3/CP5-1/CP5-2/CP5-3/PBP/SSP1/SSP2/THF）具有相似的代码结构，主要差异：

| 产线 | 类型 | 特殊字段 | 阈值配置路径 |
| --- | --- | --- | --- |
| CP3/CP5-1/CP5-2/CP5-3/SSP1/SSP2 | 太空包 | 合计重量(kg) | threshold/config/{code} |
| PBP | 纸袋 | 合计质量(kg) | threshold/config/pbp |
| THF | 灌充 | 包装机测试值(kg)1#-4# | threshold/config/thf |

详细差异请参考 [production/\_template.md](./production/_template.md) 和各产线专属文档。

---

## 📌 使用建议

1. **查找组件** - 先查看本文档的清单表格，定位到对应模块
2. **阅读文档** - 每个文档都包含详细的代码结构和功能说明
3. **产线开发** - 参考 `_template.md` 和现有产线文档进行新产线开发
4. **问题排查** - 查看文档中的"注意事项"章节了解常见问题

---

## 📝 更新记录

| 日期       | 版本 | 说明                                        |
| ---------- | ---- | ------------------------------------------- |
| 2026-03-18 | v1.0 | 初始版本，完成所有 30 个 Vue 文件的代码索引 |

---

_文档由 Kimi Code CLI 自动生成_
