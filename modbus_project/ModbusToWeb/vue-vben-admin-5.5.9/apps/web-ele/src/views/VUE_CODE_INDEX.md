# Vue 代码索引文档

> 本文件为 `views` 目录下所有 Vue 组件的详细代码索引
> 生成时间：2026-03-18

## 📁 文件清单总览

共 **35** 个 Vue 文件，**34** 个文档文件，分布在以下目录：

```
views/
├── analytics/                    # 数据分析模块
│   ├── data-statistics/          # 数据统计
│   ├── intelligent-analysis/     # 智能分析
│   └── statistics-export/        # 报表导出
├── dashboard/                    # 仪表板模块
│   ├── alert-center/             # 告警中心
│   ├── analytics/                # 分析图表
│   ├── overview/                 # 系统概览
│   ├── performance-analysis/     # 性能分析
│   ├── system-health/            # 系统健康
│   └── workspace/                # 工作台
├── demos/                        # 演示模块
│   ├── element/                  # Element Plus演示
│   └── form/                     # 表单演示
├── production/                   # 生产监控模块
│   └── space-pouch/              # 产线详情
│       ├── cp3/                  # CP3#
│       ├── cp5-1/                # CP5-1#
│       ├── cp5-2/                # CP5-2#
│       ├── cp5-3/                # CP5-3#
│       ├── pbp/                  # PBP纸袋
│       ├── ssp1/                 # SSP1#
│       ├── ssp2/                 # SSP2#
│       └── thf/                  # THF灌充
├── docs/                         # 文档目录
│   ├── _core/                    # 核心页面文档
│   │   ├── about.md
│   │   ├── code-login.md
│   │   ├── coming-soon.md
│   │   ├── fallback.md
│   │   ├── forbidden.md
│   │   ├── forget-password.md
│   │   ├── internal-error.md
│   │   ├── login.md
│   │   ├── not-found.md
│   │   ├── offline.md
│   │   ├── qrcode-login.md
│   │   └── register.md
│   ├── analytics/                # 数据分析文档
│   │   ├── data-statistics.md
│   │   ├── intelligent-analysis.md
│   │   └── statistics-export.md
│   ├── dashboard/                # 仪表板文档
│   │   ├── alert-center/
│   │   │   └── index.md
│   │   ├── analytics/
│   │   │   ├── analytics-trends.md
│   │   │   ├── analytics-visits-data.md
│   │   │   ├── analytics-visits-sales.md
│   │   │   ├── analytics-visits-source.md
│   │   │   ├── analytics-visits.md
│   │   │   └── index.md
│   │   ├── overview/
│   │   │   └── index.md
│   │   ├── performance-analysis/
│   │   │   └── index.md
│   │   ├── system-health/
│   │   │   └── index.md
│   │   └── workspace/
│   │       └── index.md
│   ├── demos/                    # 演示模块文档
│   │   ├── element.md
│   │   └── form-basic.md
│   ├── production/               # 生产监控文档
│   │   ├── _template.md
│   │   ├── cp3.md
│   │   ├── cp5-1.md
│   │   ├── cp5-2.md
│   │   ├── cp5-3.md
│   │   ├── pbp.md
│   │   ├── ssp1.md
│   │   ├── ssp2.md
│   │   └── thf.md
│   └── README.md
└── _core/                        # 核心页面
    ├── about/                    # 关于页面
    ├── authentication/           # 认证页面
    │   ├── code-login.vue
    │   ├── forget-password.vue
    │   ├── login.vue
    │   ├── qrcode-login.vue
    │   └── register.vue
    └── fallback/                 # 错误页面
        ├── coming-soon.vue
        ├── forbidden.vue
        ├── internal-error.vue
        ├── not-found.vue
        └── offline.vue
```

---

## 🔍 详细代码索引

### 一、数据分析模块 (analytics)

#### 1. data-statistics/index.vue

**文件路径**: `analytics/data-statistics/index.vue`
**代码行数**: ~1412 行  
**功能描述**: 生产数据统计报表生成与预览页面

**核心功能**:

- 生产日报表生成与预览
- 支持按日期范围筛选（今日/昨日/本周/本月）
- 支持多产线数据汇总（太空包、纸袋、灌充）
- 数据统计指标计算（总包数、不良率、平均值、标准差）
- HTML 报表预览与打印

**主要接口**: | 接口 | 方法 | 用途 | |------|------|------| | `/api/production/data` | GET | 获取生产数据 | | `/api/threshold/config/{device}` | GET | 获取阈值配置 |

**关键数据结构**:

```typescript
interface ThresholdConfig {
  field: string;
  name: string;
  // 固定阈值模式
  warningMin?: number;
  warningMax?: number;
  criticalMin?: number;
  criticalMax?: number;
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}

interface PreviewData {
  html: string;
}
```

**主要函数**:

- `handlePreview()` - 生成报表预览
- `calculateDailyStats()` - 计算每日统计数据
- `loadThresholdRules()` - 加载阈值规则
- `setQuickRange()` - 设置快捷日期范围
- `checkThresholdLevel()` - 检查阈值告警级别

---

#### 2. intelligent-analysis/index.vue

**文件路径**: `analytics/intelligent-analysis/index.vue`
**代码行数**: ~1067 行  
**功能描述**: 基于 ECharts 的智能生产数据分析页面

**核心功能**:

- CP5-1# 产线累计总量趋势图（折线图）
- 生产效率分析（柱状图）
- 设备性能对比（雷达图）
- 实时状态监控（仪表盘）
- 异常检测与智能优化建议
- 报表导出（Excel）

**图表类型**:

- 折线图 - 累计总量趋势
- 柱状图 - 效率分析
- 雷达图 - 设备对比（产量、效率、质量、能耗、稳定性）
- 仪表盘 - 实时监控

**主要函数**:

- `initTrendChart()` - 初始化趋势图
- `initEfficiencyChart()` - 初始化效率图
- `initCompareChart()` - 初始化对比雷达图
- `initRealtimeChart()` - 初始化实时监控图
- `switchChart()` - 切换图表类型
- `handleExportReport()` - 导出报表

---

#### 3. statistics-export/index.vue

**文件路径**: `analytics/statistics-export/index.vue`
**代码行数**: ~926 行
**状态**: 已实现  
**功能描述**: 生产统计报表导出中心

**核心功能**:

- 多格式导出支持（CSV、PDF）
- 日期范围选择（快捷选择/自定义）
- 多产线选择（太空包、纸袋、灌充分组）
- 异步导出任务管理
- 导出进度实时显示
- 日报表/周报表/月报表导出

**主要接口**: | 接口 | 方法 | 用途 | |------|------|------| | `/api/reports/export` | POST | 创建导出任务 | | `/api/reports/export/status/{taskId}` | GET | 查询导出进度 | | `/api/reports/generate/daily` | POST | 生成日报表 | | `/api/reports/generate/weekly` | POST | 生成周报表 | | `/api/reports/generate/monthly` | POST | 生成月报表 | | `/api/reports/download/*` | GET | 下载报表文件 |

**主要函数**:

- `handleExport()` - 处理导出请求
- `handleStreamExport()` - 流式导出 CSV
- `handleBackgroundExport()` - 后台异步导出
- `handleDailyReportExport()` - 日报表导出
- `handleWeeklyReportExport()` - 周报表导出
- `handleMonthlyReportExport()` - 月报表导出
- `pollExportProgress()` - 轮询导出进度

---

### 二、仪表板模块 (dashboard)

#### 4. alert-center/index.vue

**文件路径**: `dashboard/alert-center/index.vue`
**代码行数**: ~1004 行  
**功能描述**: 告警中心 - 实时监控和历史告警管理

**核心功能**:

- 实时告警列表（自动刷新，30秒间隔）
- 历史告警查询与筛选
- 告警统计分析（严重/警告/信息）
- 告警详情查看（关联产线数据）
- 分页显示

**主要接口**: | 接口 | 方法 | 用途 | |------|------|------| | `/api/alerts` | GET | 查询告警列表 | | `/api/production/data` | GET | 获取产线详细数据 |

**关键数据结构**:

```typescript
interface Alert {
  id: string;
  title: string;
  message: string;
  date: string;
  type: 'error' | 'warning' | 'info';
  isRead: boolean;
  productionLine: string;
}
```

**主要函数**:

- `fetchRealtimeAlertsFromBackend()` - 获取实时告警
- `loadHistoryFromBackend()` - 加载历史告警
- `viewDetail()` - 查看告警详情
- `filterByType()` - 按类型筛选
- `startAutoRefresh()` - 启动自动刷新

---

#### 5. analytics/analytics-trends.vue

**文件路径**: `dashboard/analytics/analytics-trends.vue`  
**代码行数**: ~100 行  
**功能描述**: 流量趋势折线图组件

**图表配置**:

- 双折线（对比数据）
- 平滑曲线
- 面积渐变填充
- X轴时间刻度

---

#### 6. analytics/analytics-visits-data.vue

**文件路径**: `dashboard/analytics/analytics-visits-data.vue`  
**代码行数**: ~82 行  
**功能描述**: 访问数据雷达图组件

**图表配置**:

- 多维度指标（网页、移动端、iPad、客户端、第三方、其它）
- 双数据集对比
- 面积填充

---

#### 7. analytics/analytics-visits-sales.vue

**文件路径**: `dashboard/analytics/analytics-visits-sales.vue`  
**代码行数**: ~46 行  
**功能描述**: 访问销售玫瑰图组件

**图表配置**:

- 玫瑰图（南丁格尔图）
- 按数值大小排序
- 动画效果

---

#### 8. analytics/analytics-visits-source.vue

**文件路径**: `dashboard/analytics/analytics-visits-source.vue`  
**代码行数**: ~65 行  
**功能描述**: 访问来源环形图组件

**图表配置**:

- 环形图（内半径40%，外半径65%）
- 中心标签显示
- 强调效果

---

#### 9. analytics/analytics-visits.vue

**文件路径**: `dashboard/analytics/analytics-visits.vue`  
**代码行数**: ~57 行  
**功能描述**: 月访问量柱状图组件

**图表配置**:

- 柱状图
- 最大宽度80px
- 月份X轴标签

---

#### 10. analytics/index.vue

**文件路径**: `dashboard/analytics/index.vue`  
**代码行数**: ~96 行  
**功能描述**: 分析仪表板主页面

**页面结构**:

- 概览统计卡片（用户量、访问量、下载量、使用量）
- 图表选项卡（流量趋势/月访问量）
- 三列图表卡片（访问数量、访问来源）

**使用组件**:

- `AnalysisOverview`
- `AnalysisChartsTabs`
- `AnalysisChartCard`
- `AnalyticsTrends`
- `AnalyticsVisits`
- `AnalyticsVisitsData`
- `AnalyticsVisitsSource`
- `AnalyticsVisitsSales`

---

#### 11. overview/index.vue

**文件路径**: `dashboard/overview/index.vue`
**代码行数**: ~626 行  
**功能描述**: 系统概览 - 产线实时监控总览

**核心功能**:

- 设备统计（总数、在线数、告警数）
- 系统运行时间监控
- 产线状态卡片（太空包、纸袋、灌充）
- 实时数据刷新（30秒间隔）
- 告警状态标记
- 点击跳转产线详情

**主要接口**: | 接口 | 方法 | 用途 | |------|------|------| | `/api/metrics/system` | GET | 系统指标 | | `/api/production/status` | GET | 产线状态 | | `/api/alerts` | GET | 告警统计 |

**数据结构**:

```typescript
interface LineStatus {
  name: string;
  status: 'running' | 'warning' | 'down';
  statusLabel: string;
  uptime: number;
  output: number;
  batchNumber?: string;
  serialNumber?: string;
  lotNo?: string;
  hasAlert?: boolean;
}

interface SystemMetricPoint {
  cpu_usage: number;
  memory_usage: number;
  memory_used_gb: number;
  disk_usage: number;
  uptime_hours: number;
  network_sent_mbps: number;
  network_recv_mbps: number;
  ts: string;
}
```

**主要函数**:

- `loadLineStatus()` - 加载产线状态
- `loadMetrics()` - 加载系统指标
- `loadAlertStats()` - 加载告警统计
- `updateLineAlertStatus()` - 更新产线告警状态
- `goToLineDetail()` - 跳转产线详情
- `goToAlertCenter()` - 跳转告警中心

---

#### 12. performance-analysis/index.vue

**文件路径**: `dashboard/performance-analysis/index.vue`  
**代码行数**: ~15 行  
**功能描述**: 性能分析页面（占位）

**状态**: 待实现

---

#### 13. system-health/index.vue

**文件路径**: `dashboard/system-health/index.vue`  
**代码行数**: ~296 行  
**功能描述**: 系统健康监控页面

**核心功能**:

- CPU 使用率趋势图
- 内存使用率趋势图
- 磁盘使用率趋势图
- 网络吞吐量趋势图（发送/接收）
- 数据异常回退到示例数据

**主要接口**: | 接口 | 方法 | 用途 | |------|------|------| | `/api/metrics/system` | GET | 系统指标数据 |

**数据结构**:

```typescript
interface SystemMetricPoint {
  ts: string;
  cpu_usage: number;
  memory_usage: number;
  memory_used_gb: number;
  swap_usage: number;
  disk_usage: number;
  uptime_hours: number;
  process_count: number;
  load_1min: number;
  network_sent_mbps: number;
  network_recv_mbps: number;
}
```

**主要函数**:

- `loadMetrics()` - 加载指标数据
- `renderCharts()` - 渲染所有图表
- `formatTimeLabel()` - 格式化时间标签
- `buildMockMetrics()` - 构建模拟数据

---

#### 14. workspace/index.vue

**文件路径**: `dashboard/workspace/index.vue`  
**代码行数**: ~266 行  
**功能描述**: 工作台首页

**核心功能**:

- 欢迎信息（根据时间显示问候语）
- 项目列表展示
- 快捷导航
- 待办事项
- 最新动态
- 访问来源图表

**数据结构**:

```typescript
interface WorkbenchProjectItem {
  title: string;
  content: string;
  date: string;
  group: string;
  icon: string;
  color?: string;
  url?: string;
}

interface WorkbenchQuickNavItem {
  title: string;
  icon: string;
  color: string;
  url?: string;
}

interface WorkbenchTodoItem {
  title: string;
  content: string;
  date: string;
  completed: boolean;
}

interface WorkbenchTrendItem {
  title: string;
  avatar: string;
  content: string;
  date: string;
}
```

**使用组件**:

- `WorkbenchHeader`
- `WorkbenchProject`
- `WorkbenchQuickNav`
- `WorkbenchTodo`
- `WorkbenchTrends`
- `AnalyticsVisitsSource`

---

### 三、演示模块 (demos)

#### 15. element/index.vue

**文件路径**: `demos/element/index.vue`  
**代码行数**: ~117 行  
**功能描述**: Element Plus 组件演示

**演示组件**:

- ElButton（按钮样式）
- ElMessage（消息提示）
- ElNotification（通知）
- ElSegmented（分段控制器）
- V-Loading（加载状态）
- ElTable（表格）

---

#### 16. form/basic.vue

**文件路径**: `demos/form/basic.vue`  
**代码行数**: ~191 行  
**功能描述**: 基础表单演示

**表单组件**:

- IconPicker（图标选择器）
- ApiSelect（API选择器）
- ApiTreeSelect（API树选择器）
- Input/InputNumber（输入框）
- RadioGroup/RadioButton（单选）
- CheckboxGroup/CheckBotton（多选）
- DatePicker（日期选择）
- Select（下拉选择）

**使用方式**:

- 抽屉式表单
- useVbenForm 组合式API

---

### 四、生产监控模块 (production)

#### 产线详情页面通用结构

所有产线详情页面（CP3、CP5-1、CP5-2、CP5-3、PBP、SSP1、SSP2、THF）具有相似的代码结构：

**核心功能**:

- 实时数据展示
- 累计总量趋势图（ECharts 折线图）
- 历史数据查询
- 阈值配置管理
- 列趋势图查看
- 自动刷新（30秒间隔）

**通用数据结构**:

```typescript
interface ThresholdConfig {
  field: string;
  name: string;
  // 固定阈值模式
  warningMin?: number;
  warningMax?: number;
  criticalMin?: number;
  criticalMax?: number;
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}

interface ProductionData {
  [key: string]: any;
  日期时间?: string;
  ts?: string;
  timestamp?: string;
  批号?: string;
}
```

**通用函数**:

- `fetchProductionData()` - 获取生产数据
- `drawChart()` - 绘制趋势图
- `drawTrendChart()` - 绘制列趋势图
- `initThresholdConfigs()` - 初始化阈值配置
- `saveThresholds()` - 保存阈值配置
- `getAlarmLevel()` - 获取告警级别
- `formatTimestamp()` - 格式化时间戳
- `formatNumber()` - 格式化数字
- `startAutoRefresh()` - 启动自动刷新

---

#### 17. production/space-pouch/cp3/index.vue

**文件路径**: `production/space-pouch/cp3/index.vue`
**代码行数**: ~1916 行  
**功能描述**: CP3# 太空包产线详情

**产线标识**: `CP3#`  
**阈值配置**: `threshold/config/cp3`

---

#### 18. production/space-pouch/cp5-1/index.vue

**文件路径**: `production/space-pouch/cp5-1/index.vue`
**代码行数**: ~1970 行  
**功能描述**: CP5-1# 太空包产线详情

**产线标识**: `CP5-1#`  
**阈值配置**: `threshold/config/cp5_1`

---

#### 19. production/space-pouch/cp5-2/index.vue

**文件路径**: `production/space-pouch/cp5-2/index.vue`
**代码行数**: ~1908 行  
**功能描述**: CP5-2# 太空包产线详情

**产线标识**: `CP5-2#`  
**阈值配置**: `threshold/config/cp5_2`

---

#### 20. production/space-pouch/cp5-3/index.vue

**文件路径**: `production/space-pouch/cp5-3/index.vue`
**代码行数**: ~1907 行  
**功能描述**: CP5-3# 太空包产线详情

**产线标识**: `CP5-3#`  
**阈值配置**: `threshold/config/cp5_3`

---

#### 21. production/space-pouch/pbp/index.vue

**文件路径**: `production/space-pouch/pbp/index.vue`
**代码行数**: ~1904 行  
**功能描述**: PBP 纸袋产线详情

**产线标识**: `PBP#`  
**阈值配置**: `threshold/config/pbp`  
**特殊字段**: `合计质量(kg)`（纸袋使用不同的累计重量字段）

---

#### 22. production/space-pouch/ssp1/index.vue

**文件路径**: `production/space-pouch/ssp1/index.vue`
**代码行数**: ~1905 行  
**功能描述**: SSP1# 太空包产线详情

**产线标识**: `SSP1#`  
**阈值配置**: `threshold/config/ssp1`

---

#### 23. production/space-pouch/ssp2/index.vue

**文件路径**: `production/space-pouch/ssp2/index.vue`
**代码行数**: ~1905 行  
**功能描述**: SSP2# 太空包产线详情

**产线标识**: `SSP2#`  
**阈值配置**: `threshold/config/ssp2`

---

#### 24. production/space-pouch/thf/index.vue

**文件路径**: `production/space-pouch/thf/index.vue`
**代码行数**: ~1939 行  
**功能描述**: THF 灌充产线详情

**产线标识**: `THF#`  
**阈值配置**: `threshold/config/thf`  
**特殊字段**:

- `包装机测试值(kg)1#`
- `包装机测试值(kg)2#`
- `包装机测试值(kg)3#`
- `包装机测试值(kg)4#`

---

### 五、核心页面模块 (\_core)

#### 25. about/index.vue

**文件路径**: `_core/about/index.vue`  
**代码行数**: ~9 行  
**功能描述**: 关于页面

**使用组件**: `About` (来自 @vben/common-ui)

---

#### 26. authentication/code-login.vue

**文件路径**: `_core/authentication/code-login.vue`  
**代码行数**: ~69 行  
**功能描述**: 手机验证码登录

**表单字段**:

- phoneNumber（手机号）
- code（验证码，6位数字）

**验证规则**:

- 手机号：11位数字
- 验证码：固定6位长度

---

#### 27. authentication/forget-password.vue

**文件路径**: `_core/authentication/forget-password.vue`  
**代码行数**: ~43 行  
**功能描述**: 忘记密码页面

**表单字段**:

- email（邮箱地址）

**验证规则**:

- 必填
- 邮箱格式验证

---

#### 28. authentication/login.vue

**文件路径**: `_core/authentication/login.vue`  
**代码行数**: ~102 行  
**功能描述**: 用户登录页面

**表单字段**:

- selectAccount（选择账号）
- username（用户名）
- password（密码）
- captcha（滑块验证码）

**模拟用户**: | 用户名 | 角色 | |--------|------| | vben | Super | | admin | Admin | | jack | User |

**默认密码**: `123456`

---

#### 29. authentication/qrcode-login.vue

**文件路径**: `_core/authentication/qrcode-login.vue`  
**代码行数**: ~10 行  
**功能描述**: 二维码登录

**使用组件**: `AuthenticationQrCodeLogin`

---

#### 30. authentication/register.vue

**文件路径**: `_core/authentication/register.vue`  
**代码行数**: ~96 行  
**功能描述**: 用户注册页面

**表单字段**:

- username（用户名）
- password（密码，带强度检测）
- confirmPassword（确认密码）
- agreePolicy（同意隐私政策）

**验证规则**:

- 用户名：必填
- 密码：必填，显示强度
- 确认密码：必须与密码一致
- 同意政策：必须勾选

---

#### 31. fallback/coming-soon.vue

**文件路径**: `_core/fallback/coming-soon.vue`  
**代码行数**: ~7 行  
**功能描述**: 即将上线页面

**状态码**: `coming-soon`

---

#### 32. fallback/forbidden.vue

**文件路径**: `_core/fallback/forbidden.vue`  
**代码行数**: ~9 行  
**功能描述**: 403 禁止访问页面

**状态码**: `403`

---

#### 33. fallback/internal-error.vue

**文件路径**: `_core/fallback/internal-error.vue`  
**代码行数**: ~9 行  
**功能描述**: 500 服务器错误页面

**状态码**: `500`

---

#### 34. fallback/not-found.vue

**文件路径**: `_core/fallback/not-found.vue`  
**代码行数**: ~9 行  
**功能描述**: 404 页面不存在

**状态码**: `404`

---

#### 35. fallback/offline.vue

**文件路径**: `_core/fallback/offline.vue`  
**代码行数**: ~9 行  
**功能描述**: 离线状态页面

**状态码**: `offline`

---

### 五、文档模块 (docs)

#### 1. docs/README.md

**文件路径**: `docs/README.md`  
**功能描述**: 文档目录说明文件

---

#### 2. docs/\_core/ 核心页面文档

**文件路径**: `docs/_core/`  
**包含文件**: 12 个 Markdown 文档文件

- about.md
- code-login.md
- coming-soon.md
- fallback.md
- forbidden.md
- forget-password.md
- internal-error.md
- login.md
- not-found.md
- offline.md
- qrcode-login.md
- register.md

---

#### 3. docs/analytics/ 数据分析文档

**文件路径**: `docs/analytics/`  
**包含文件**: 3 个 Markdown 文档文件

- data-statistics.md
- intelligent-analysis.md
- statistics-export.md

---

#### 4. docs/dashboard/ 仪表板文档

**文件路径**: `docs/dashboard/`  
**包含文件**: 11 个 Markdown 文档文件

- alert-center/index.md
- analytics/analytics-trends.md
- analytics/analytics-visits-data.md
- analytics/analytics-visits-sales.md
- analytics/analytics-visits-source.md
- analytics/analytics-visits.md
- analytics/index.md
- overview/index.md
- performance-analysis/index.md
- system-health/index.md
- workspace/index.md

---

#### 5. docs/demos/ 演示模块文档

**文件路径**: `docs/demos/`  
**包含文件**: 2 个 Markdown 文档文件

- element.md
- form-basic.md

---

#### 6. docs/production/ 生产监控文档

**文件路径**: `docs/production/`  
**包含文件**: 9 个 Markdown 文档文件

- \_template.md
- cp3.md
- cp5-1.md
- cp5-2.md
- cp5-3.md
- pbp.md
- ssp1.md
- ssp2.md
- thf.md

---

## 🔄 通用工具函数

### 时间格式化

```typescript
const formatTimestamp = (value: unknown): string
```

支持格式：

- ISO 8601 (带Z后缀)
- 自定义格式 `YYYY-MM-DD HH:mm:ss`
- Date 对象
- Unix 时间戳

### 数字格式化

```typescript
const formatNumber = (value: any): string
```

- 整数直接显示
- 小数保留两位
- null/undefined 显示 `--`

### 日期格式化

```typescript
const formatDate = (date: Date): string  // YYYY-MM-DD
const formatDateLocal = (date: Date): string  // YYYY-MM-DD
```

### 时间戳获取

```typescript
const getItemTimestamp = (item: any): string
```

兼容字段：`日期时间`、`ts`、`timestamp`

---

## 📊 图表配置参考

### ECharts 通用配置

#### 折线图（趋势图）

```typescript
{
  type: 'line',
  smooth: true,
  areaStyle: {
    color: new echarts.graphic.LinearGradient(...)
  },
  lineStyle: { width: 3 },
  symbol: 'circle',
  symbolSize: 6
}
```

#### 柱状图

```typescript
{
  type: 'bar',
  barMaxWidth: 80
}
```

#### 饼图/环形图

```typescript
{
  type: 'pie',
  radius: ['40%', '65%'],  // 环形
  radius: '80%',           // 实心
  roseType: 'radius'       // 玫瑰图
}
```

#### 雷达图

```typescript
{
  type: 'radar',
  indicator: [
    { name: '指标1', max: 100 },
    { name: '指标2', max: 100 }
  ]
}
```

---

## 🔌 API 接口汇总

### 生产数据接口

| 接口                     | 方法 | 描述         |
| ------------------------ | ---- | ------------ |
| `/api/production/data`   | GET  | 获取生产数据 |
| `/api/production/tables` | GET  | 获取产线列表 |
| `/api/production/status` | GET  | 获取产线状态 |

### 告警接口

| 接口          | 方法 | 描述         |
| ------------- | ---- | ------------ |
| `/api/alerts` | GET  | 查询告警列表 |

### 报表接口

| 接口                                  | 方法 | 描述         |
| ------------------------------------- | ---- | ------------ |
| `/api/reports/export`                 | POST | 创建导出任务 |
| `/api/reports/export/status/{taskId}` | GET  | 查询导出进度 |
| `/api/reports/generate/daily`         | POST | 生成日报表   |
| `/api/reports/generate/weekly`        | POST | 生成周报表   |
| `/api/reports/generate/monthly`       | POST | 生成月报表   |
| `/api/reports/download/*`             | GET  | 下载报表     |

### 阈值配置接口

| 接口                             | 方法 | 描述         |
| -------------------------------- | ---- | ------------ |
| `/api/threshold/config/{device}` | GET  | 获取阈值配置 |
| `/api/threshold/config/{device}` | POST | 保存阈值配置 |

### 系统监控接口

| 接口                  | 方法 | 描述              |
| --------------------- | ---- | ----------------- |
| `/api/metrics/system` | GET  | 系统健康指标      |
| `/api/docs`           | HEAD | API 文档/健康检查 |

---

## 📝 注意事项

1. **自动刷新机制**: 产线详情页和告警中心使用 30 秒间隔自动刷新
2. **页面可见性**: 使用 `visibilitychange` 事件优化后台性能
3. **阈值告警**: 由后端统一处理，前端仅展示（避免重复告警）
4. **数据缓存**: 阈值配置使用内存缓存（Map）减少请求
5. **错误处理**: 网络异常时回退到模拟数据
6. **图表销毁**: 组件卸载时销毁 ECharts 实例防止内存泄漏

---

## 🏷️ 版本信息

- **框架**: Vue 3 + TypeScript
- **UI 库**: Element Plus + Vben Admin
- **图表**: ECharts 5
- **构建工具**: Vite

---

_文档由 Claude Code CLI 自动生成_
