# SSP1# 产线组件代码索引

## 1. 组件基本信息

| 属性         | 值                                                            |
| ------------ | ------------------------------------------------------------- |
| **文件路径** | `src/views/production/space-pouch/ssp1/index.vue`             |
| **产线名称** | SSP1#                                                         |
| **产线类型** | 太空包                                                        |
| **产线代码** | ssp1                                                          |
| **组件类型** | Vue 3 Single File Component (SFC)                             |
| **使用技术** | Vue 3 (Composition API) + TypeScript + ECharts + Element Plus |

### 1.1 组件功能概述

SSP1# 产线监控组件是一个完整的数据可视化和监控页面，主要功能包括：

- **实时数据监测**: 通过 WebSocket/HTTP 轮询获取产线实时数据
- **数据可视化**: 使用 ECharts 绘制累计重量趋势图
- **阈值告警**: 支持配置数值字段的警告/严重告警范围
- **历史查询**: 支持按日期范围和字段值查询历史记录
- **数据导出**: 支持导出 Excel 和 PDF 格式的历史数据报表
- **列趋势图**: 点击表头趋势按钮可查看任意数值列的趋势图

---

## 2. 产线专属配置

### 2.1 基础配置常量

```typescript
// API 子表参数
const sub_table = 'SSP1#';

// 阈值配置文件路径
const threshold_config_path = 'threshold/config/ssp1';

// 趋势图标题
const trend_chart_title = 'SSP1# 累计总量趋势图';

// 页面可见性处理器（用于清理事件监听）
const visibility_handler_name = '__visibilityHandler_ssp1';

// 自动刷新间隔（毫秒）
const refresh_interval = 30000; // 30秒

// 数据超时判定时间（分钟）
const offline_timeout_minutes = 5;
```

### 2.2 状态变量

| 变量名 | 类型 | 说明 |
| --- | --- | --- |
| `productionData` | `Ref<ProductionData[]>` | 原始产线数据（按时间倒序） |
| `tableColumns` | `Ref<any[]>` | 动态表格列定义 |
| `thresholdConfigs` | `Ref<ThresholdConfig[]>` | 阈值配置数组 |
| `loading` | `Ref<boolean>` | 数据加载状态 |
| `refreshTimer` | `Ref<NodeJS.Timeout \| null>` | 自动刷新定时器 |
| `chartInstance` | `echarts.ECharts \| null` | 主图表实例 |
| `trendChartInstance` | `echarts.ECharts \| null` | 列趋势图实例 |

### 2.3 模态框控制变量

| 变量名               | 类型           | 说明                     |
| -------------------- | -------------- | ------------------------ |
| `showHistoryModal`   | `Ref<boolean>` | 历史记录查询模态框       |
| `showThresholdModal` | `Ref<boolean>` | 报警值设定模态框         |
| `showTrendModal`     | `Ref<boolean>` | 列趋势图模态框           |
| `isMaximized`        | `Ref<boolean>` | 历史记录模态框是否最大化 |

---

## 3. 数据结构定义

### 3.1 阈值配置接口

```typescript
interface ThresholdConfig {
  field: string; // 字段名
  name: string; // 显示名称
  // 固定阈值模式
  warningMin: number | undefined; // 警告下限
  warningMax: number | undefined; // 警告上限
  criticalMin: number | undefined; // 严重下限
  criticalMax: number | undefined; // 严重上限
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}
```

### 3.2 表格列定义结构

```typescript
interface TableColumn {
  prop: string; // 字段属性名
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽
}
```

### 3.3 统计数据计算属性

```typescript
interface Statistics {
  productionSpeed: string; // 生产速度（件/小时）
  deviceStatus: string; // 设备状态（离线/异常/正常运行）
  currentBatchWeight: string; // 当前批次合计重量
  deviceTemp: string; // 设备温度
}
```

### 3.4 图表数据结构

```typescript
interface ChartData {
  times: string[]; // 时间轴数据
  values: number[]; // 累计重量值
}
```

### 3.5 已知数值字段列表

```typescript
const knownNumericFields = [
  'mbxh', // 膜包型号
  'bzb', // 包重比
  'bzzl', // 包装重量
  'lzs', // 粒子数
  'bzzl_cumulative', // 包装重量累计
  'zbyl', // 重包余量
  'fcz', // 反差值
  'pczsd', // 批次准时度
  'lzscf', // 粒子生产率
  'cal_zl', // 计算重量
  'cal', // 计算值
];
```

### 3.6 非数值字段列表（排除字段）

```typescript
const excludeFields = [
  'batch_id',
  'created_at',
  'group_name',
  'id',
  'lot',
  'pj',
  'silo',
  'timestamp',
  'ts',
  '日期时间',
];
```

---

## 4. 主要函数说明

### 4.1 数据获取与处理

#### `fetchProductionData()`

```typescript
async function fetchProductionData(): Promise<void>;
```

- **功能**: 从 API 获取 SSP1# 产线数据
- **API 调用**: `getProductionData('SSP1#')`
- **数据处理**:
  - 按时间戳倒序排列（最新数据在前）
  - 动态生成表格列定义
  - 初始化阈值配置
  - 绘制趋势图
- **错误处理**: 显示错误提示并清空数据

#### `getItemTimestamp(item: any): string`

```typescript
function getItemTimestamp(item: any): string;
```

- **功能**: 从数据项中提取时间戳（兼容 `ts` 和 `日期时间` 字段）
- **返回值**: 时间戳字符串

#### `currentTableData` (Computed)

```typescript
const currentTableData = computed(() => ProductionData[])
```

- **功能**: 计算属性，返回当前表格显示的数据
- **筛选逻辑**: 只显示与最新记录相同批号的数据
- **格式化**: 对数值列进行格式化，时间戳统一格式化显示

#### `chartData` (Computed)

```typescript
const chartData = computed(() => { times: string[], values: number[] })
```

- **功能**: 计算属性，生成趋势图所需的数据
- **筛选逻辑**: 只使用与最新记录相同批号的数据
- **排序**: 按时间正序排列

### 4.2 图表相关函数

#### `drawChart()`

```typescript
function drawChart(): void;
```

- **功能**: 绘制主趋势图（累计总量趋势）
- **图表 ID**: `cp5-cumulative-chart`
- **图表配置**:
  - 标题: "SSP1# 累计总量趋势图"
  - 平滑曲线 + 渐变填充
  - 响应式 ResizeObserver

#### `drawTrendChart()`

```typescript
function drawTrendChart(): void;
```

- **功能**: 绘制列趋势图（点击表头趋势按钮触发）
- **数据来源**: `trendColumn` 指定的列
- **限制**: 最多显示 200 个数据点

#### `openColumnTrend(col: TableColumn)`

```typescript
function openColumnTrend(col: TableColumn): void;
```

- **功能**: 打开列趋势图模态框
- **参数**: 列定义对象
- **校验**: 仅数值列可查看趋势

### 4.3 阈值管理函数

#### `initThresholdConfigs()`

```typescript
async function initThresholdConfigs(): Promise<void>;
```

- **功能**: 从 API 加载阈值配置
- **API 调用**: `GET threshold/config/ssp1`
- **回退**: 加载失败时使用空数组

#### `saveThresholds()`

```typescript
async function saveThresholds(): Promise<void>;
```

- **功能**: 保存阈值配置到服务器
- **API 调用**: `POST threshold/config/ssp1`
- **成功提示**: 显示保存成功的文件路径

#### `getAlarmLevel(field: string, value: number | string): 'normal' | 'warning' | 'critical'`

```typescript
function getAlarmLevel(field: string, value: number | string): AlarmLevel;
```

- **功能**: 根据字段值判断告警等级
- **优先级**: critical > warning > normal
- **返回值**: `'normal'` / `'warning'` / `'critical'`

### 4.4 历史查询函数

#### `queryHistory()`

```typescript
async function queryHistory(): Promise<void>;
```

- **功能**: 查询历史数据
- **API 调用**: `getProductionData('SSP1#', 10000)`
- **过滤条件**:
  - 日期范围: `queryStartDate` ~ `queryEndDate`
  - 字段匹配: `selectedQueryField` = `queryValue`

#### `loadFieldValueOptions(field: string)`

```typescript
async function loadFieldValueOptions(field: string): Promise<void>;
```

- **功能**: 加载指定字段的唯一值列表（用于下拉选择）
- **过滤**: 根据当前日期范围过滤

#### `selectQuickDate(type: string)`

```typescript
function selectQuickDate(
  type: 'today' | 'yesterday' | 'thisWeek' | 'thisMonth',
): void;
```

- **功能**: 快捷设置日期范围
- **类型**: today(今天) / yesterday(昨天) / thisWeek(本周) / thisMonth(本月)

### 4.5 导出函数

#### `exportToExcel()`

```typescript
function exportToExcel(): void;
```

- **功能**: 导出历史数据为 Excel 文件
- **格式**: HTML 表格 (.xls)
- **特性**: 包含阈值告警颜色样式
- **文件名**: `SSP1_历史数据_${timestamp}.xls`

#### `exportToPDF()`

```typescript
function exportToPDF(): void;
```

- **功能**: 导出历史数据为 PDF（使用浏览器打印）
- **布局**: A4 横向
- **特性**: 包含阈值告警颜色样式

### 4.6 格式化函数

#### `formatTimestamp(value: unknown): string`

```typescript
function formatTimestamp(value: unknown): string;
```

- **功能**: 格式化时间戳为中文本地化字符串
- **支持格式**: ISO 8601、Date 对象、时间戳数字
- **输出格式**: `YYYY/MM/DD HH:mm:ss`

#### `formatNumber(value: any): string`

```typescript
function formatNumber(value: any): string;
```

- **功能**: 格式化数值显示
- **规则**: 整数直接显示，小数保留两位

### 4.7 生命周期与工具函数

#### `startAutoRefresh()` / `stopAutoRefresh()`

```typescript
function startAutoRefresh(): void;
function stopAutoRefresh(): void;
```

- **功能**: 启动/停止自动刷新定时器
- **间隔**: 30 秒

#### `toggleModalSize()`

```typescript
function toggleModalSize(): void;
```

- **功能**: 切换历史记录模态框的最大化/还原状态
- **最大化**: 90vh / 95% 宽度
- **还原**: 70vh / 50% 宽度

#### `handleVisibilityChange()` (页面可见性监听)

```typescript
function handleVisibilityChange(): void;
```

- **功能**: 页面变为可见时立即刷新数据
- **事件**: `visibilitychange`
- **存储位置**: `window.__visibilityHandler_ssp1`

---

## 5. Template 结构

### 5.1 页面布局概览

```
┌─────────────────────────────────────────────────────────────┐
│  SSP1#                                    [报警值] [历史记录] │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────────────┐  ┌─────────────────────┐          │
│  │ 设备状态: 正常运行   │  │ 当前批次合计重量     │          │
│  └─────────────────────┘  └─────────────────────┘          │
├─────────────────────────────────────────────────────────────┤
│  实时数据监测 - SSP1#                    数据来源: ... [刷新]│
│  ┌───────────────────────────────────────────────────────┐ │
│  │  时间戳 │ 批号 │ 重量 │ ... │                        │ │
│  ├─────────┼──────┼──────┼─────┤                        │ │
│  │ ...     │ ...  │ ...  │ ... │                        │ │
│  └───────────────────────────────────────────────────────┘ │
├─────────────────────────────────────────────────────────────┤
│  共 X 条数据                                    自动刷新: 30秒│
└─────────────────────────────────────────────────────────────┘
```

### 5.2 主要 DOM 区域

| 区域 | 元素类型 | 说明 |
| --- | --- | --- |
| **标题栏** | `div` | 产线名称 + 操作按钮（报警值设定、历史记录） |
| **统计卡片** | `div.grid` | 设备状态、当前批次合计重量 |
| **数据表格** | `ElTable` | 实时数据展示，支持告警颜色 |
| **报警值模态框** | `ElDialog` | 阈值配置表单 |
| **列趋势图模态框** | `ElDialog` | 单字段趋势图展示 |
| **历史记录模态框** | `div` (自定义) | 历史查询、导出功能 |

### 5.3 表格列特性

```vue
<ElTableColumn
  v-for="col in tableColumns"
  :key="col.prop"
  :prop="col.prop"
  :label="col.label"
  :width="col.width"
  :align="col.isNumeric ? 'right' : 'left'"
  :fixed="col.prop === 'timestamp'"
></ElTableColumn>
```

- **时间戳列**: 固定在左侧，宽度 180px
- **数值列**: 右对齐，根据告警等级显示红色/橙色
- **趋势按钮**: 表头右侧显示 📈 按钮，点击打开趋势图

### 5.4 告警样式规则

```vue
<span
  v-if="col.isNumeric"
  :class="{
    'font-bold text-red-600':
      getAlarmLevel(col.prop, scope.row[col.prop]) === 'critical',
    'font-bold text-orange-500':
      getAlarmLevel(col.prop, scope.row[col.prop]) === 'warning',
  }"
></span>
```

| 告警等级        | CSS 类                      |
| --------------- | --------------------------- |
| 严重 (critical) | `font-bold text-red-600`    |
| 警告 (warning)  | `font-bold text-orange-500` |
| 正常 (normal)   | 默认样式                    |

---

## 6. API 调用列表

### 6.1 生产数据 API

| 方法 | 端点 | 参数 | 说明 |
| --- | --- | --- | --- |
| `GET` | `/api/production/data` | `sub_table=SSP1#` | 获取实时数据（自动刷新） |
| `GET` | `/api/production/data` | `sub_table=SSP1#&limit=10000` | 获取历史数据（大量） |

**函数调用位置**:

```typescript
// 实时数据
await getProductionData('SSP1#');

// 历史数据（查询时）
await getProductionData('SSP1#', 10000);
```

### 6.2 阈值配置 API

| 方法   | 端点                         | 参数/Body           | 说明         |
| ------ | ---------------------------- | ------------------- | ------------ |
| `GET`  | `/api/threshold/config/ssp1` | -                   | 加载阈值配置 |
| `POST` | `/api/threshold/config/ssp1` | `ThresholdConfig[]` | 保存阈值配置 |

**函数调用位置**:

```typescript
// 加载配置
const response = await fetch(getApiUrl('threshold/config/ssp1'));

// 保存配置
await fetch(getApiUrl('threshold/config/ssp1'), {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(thresholdConfigs.value),
});
```

### 6.3 API 配置辅助函数

| 函数 | 路径 | 说明 |
| --- | --- | --- |
| `getFullApiUrl('api/production/data')` | `src/config/api.config.ts` | 获取完整 API URL |
| `getApiUrl('threshold/config/ssp1')` | `src/config/api.config.ts` | 获取相对 API URL |

### 6.4 API 响应处理

```typescript
// 生产数据结构 (ProductionData)
interface ProductionData {
  // 基础字段
  id: number;
  ts: string; // 时间戳
  batch_id?: string; // 批号

  // 业务字段（动态）
  批号?: string;
  日期时间?: string;
  合计重量?: number;
  '合计重量(kg)'?: number;

  // 数值字段
  mbxh?: number;
  bzb?: number;
  bzzl?: number;
  lzs?: number;
  bzzl_cumulative?: number;

  // 状态字段
  '异常/无异常'?: string;
  ycwyc?: string;

  // 其他字段...
}
```

---

## 7. 事件监听与生命周期

### 7.1 生命周期钩子

| 钩子          | 功能                                     |
| ------------- | ---------------------------------------- |
| `onMounted`   | 初始化数据、启动自动刷新、绑定可见性监听 |
| `onUnmounted` | 清除定时器、销毁图表、移除事件监听       |

### 7.2 Watch 监听器

| 监听对象                         | 功能                     |
| -------------------------------- | ------------------------ |
| `showThresholdModal`             | 打开时重新初始化阈值配置 |
| `showHistoryModal`               | 打开时默认设置日期为今天 |
| `showTrendModal`                 | 关闭时销毁趋势图实例     |
| `chartData` (deep)               | 数据变化时重绘图表       |
| `selectedQueryField`             | 字段变化时加载可选值列表 |
| `[queryStartDate, queryEndDate]` | 日期变化时刷新字段值选项 |

### 7.3 全局事件

| 事件               | 处理器                     | 说明                     |
| ------------------ | -------------------------- | ------------------------ |
| `visibilitychange` | `__visibilityHandler_ssp1` | 页面可见性变化时刷新数据 |

---

## 8. 样式与主题

### 8.1 使用的 UI 库

- **Element Plus**: 表格 (`ElTable`, `ElTableColumn`)、对话框 (`ElDialog`)、输入框 (`ElInputNumber`)、按钮 (`ElButton`)、消息 (`ElMessage`)
- **Tailwind CSS**: 布局工具类 (`flex`, `grid`, `p-6`, `mb-6` 等)
- **Font Awesome**: 图标 (`fas fa-history`, `fas fa-sync-alt` 等)

### 8.2 颜色规范

| 用途     | 颜色值    | Tailwind 类       |
| -------- | --------- | ----------------- |
| 主按钮   | `#2563eb` | `bg-blue-600`     |
| 警告按钮 | `#f97316` | `bg-orange-500`   |
| 严重告警 | `#dc2626` | `text-red-600`    |
| 警告告警 | `#f97316` | `text-orange-500` |
| 成功状态 | `#16a34a` | `text-green-600`  |
| 边框     | `#e5e7eb` | `border-gray-200` |

---

## 9. 注意事项

### 9.1 数据筛选逻辑

- **表格数据**: 默认只显示最新批号的数据
- **图表数据**: 与表格使用相同的批号筛选逻辑
- **批号判空**: 当批号为 `null` / `undefined` / `''` 时显示所有数据

### 9.2 告警机制

- 告警检查由**后端统一处理**（每 1 秒检查一次）
- 前端仅负责显示告警颜色，不创建告警记录
- 后端具有 60 秒冷却去重机制

### 9.3 性能优化

- 趋势图最多显示 200 个数据点
- 历史查询限制 10000 条数据
- 使用 `ResizeObserver` 实现图表自适应
- 定时器在组件卸载时清理

### 9.4 兼容性

- 时间戳字段兼容 `ts` 和 `日期时间` 两种格式
- 数值判断支持已知字段列表 + 类型检测双重校验
- 支持 ISO 8601 和多种日期格式解析

---

## 10. 文件依赖关系

```
index.vue
├── api/production.ts          # getProductionData 函数
├── config/api.config.ts       # getApiUrl, getFullApiUrl 函数
├── element-plus               # UI 组件库
│   ├── ElButton
│   ├── ElDialog
│   ├── ElInputNumber
│   ├── ElMessage
│   ├── ElTable
│   └── ElTableColumn
└── echarts                    # 图表库
```

---

_文档生成时间: 2026-03-18_ _代码行数: 约 1,905 行_ _组件版本: 基于 index.vue 完整代码分析_
