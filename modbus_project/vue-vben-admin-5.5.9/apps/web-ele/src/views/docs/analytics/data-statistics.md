# Data Statistics Component Documentation

## 1. 组件基本信息

| 属性 | 值 |
| --- | --- |
| **组件名称** | DataStatistics |
| **文件路径** | `src/views/analytics/data-statistics/index.vue` |
| **功能描述** | 生产数据统计报表生成与预览页面 - 支持多产线数据汇总、日期范围筛选、HTML 报表预览 |
| **代码行数** | 1412 行 |
| **技术栈** | Vue 3 + TypeScript + Composition API |
| **创建日期** | 2026-03-18 |

---

## 2. 目录结构

```
src/views/analytics/data-statistics/
├── index.vue                    # 主组件文件 (本文档目标)
└── components/                  # 子组件目录 (如存在)

依赖的外部模块:
├── src/#/api/production.ts      # 生产数据 API
├── src/#/api/config.ts          # API 配置
├── src/#/config/production-lines.ts  # 产线配置
```

---

## 3. Import 依赖列表

### 3.1 Vue 核心 API

| 模块        | 来源  | 用途                                |
| ----------- | ----- | ----------------------------------- |
| `onMounted` | `vue` | 生命周期钩子 - 页面挂载时执行初始化 |
| `ref`       | `vue` | 创建响应式引用                      |

### 3.2 类型定义

| 模块             | 来源               | 用途             |
| ---------------- | ------------------ | ---------------- |
| `ProductionData` | `#/api/production` | 生产数据类型定义 |

### 3.3 API 函数

| 模块                | 来源                        | 用途         |
| ------------------- | --------------------------- | ------------ |
| `getProductionData` | `#/api/production`          | 获取生产数据 |
| `buildApiUrl`       | `#/api/config`              | 构建 API URL |
| `PRODUCTION_LINES`  | `#/config/production-lines` | 产线配置常量 |

---

## 4. 响应式变量 (ref/reactive)

### 4.1 UI 状态变量

| 名称          | 类型           | 初始值    | 描述                         |
| ------------- | -------------- | --------- | ---------------------------- |
| `showApiInfo` | `Ref<boolean>` | `false`   | 控制 API 信息面板的显示/隐藏 |
| `activeRange` | `Ref<string>`  | `'today'` | 当前激活的快捷日期范围       |
| `apiBaseUrl`  | `Ref<string>`  | `'/api'`  | API 基础 URL                 |
| `startDate`   | `Ref<string>`  | 当前日期  | 开始日期 (YYYY-MM-DD 格式)   |
| `endDate`     | `Ref<string>`  | 当前日期  | 结束日期 (YYYY-MM-DD 格式)   |

### 4.2 预览状态变量

| 名称 | 类型 | 初始值 | 描述 |
| --- | --- | --- | --- |
| `previewing` | `Ref<boolean>` | `false` | 是否正在生成预览 |
| `previewStatus` | `Ref<string>` | `''` | 预览状态文本 |
| `previewProgress` | `Ref<number>` | `0` | 预览进度 (0-100) |
| `previewData` | `Ref<PreviewData \| null>` | `null` | 预览数据 (包含 HTML 内容) |
| `previewError` | `Ref<string>` | `''` | 预览错误信息 |

### 4.3 API 状态变量

| 名称 | 类型 | 初始值 | 描述 |
| --- | --- | --- | --- |
| `apiConnected` | `Ref<boolean>` | `false` | API 连接状态 |
| `thresholdCache` | `Map<string, ThresholdRule[]>` | `new Map()` | 阈值配置缓存 (非响应式) |

### 4.4 选择状态变量

| 名称           | 类型          | 初始值  | 描述           |
| -------------- | ------------- | ------- | -------------- |
| `selectedLine` | `Ref<string>` | `'all'` | 选中的产线标识 |

### 4.5 常量数据

| 名称 | 类型 | 值 | 描述 |
| --- | --- | --- | --- |
| `quickRanges` | `Array<{value, label}>` | 4 项 | 快捷日期范围选项 |
| `lineGroups` | `Array<{label, value, lines}>` | 3 组 | 产线分组配置 |
| `defaultSelected` | `string[]` | 8 个产线 ID | 默认选中的产线列表 |

---

## 5. Computed 计算属性

> **注意**: 本组件未使用 `computed` 计算属性，所有数据通过函数直接计算。

---

## 6. Function 详细说明

### 6.1 日期处理函数

#### `formatDateLocal(date: Date): string`

| 属性         | 说明                                            |
| ------------ | ----------------------------------------------- |
| **功能**     | 将 Date 对象格式化为本地日期字符串 (YYYY-MM-DD) |
| **参数**     | `date: Date` - 日期对象                         |
| **返回值**   | `string` - 格式化的日期字符串                   |
| **调用关系** | 被 `startDate`、`endDate` 初始化调用            |

**代码实现**:

```typescript
function formatDateLocal(date: Date) {
  const y = date.getFullYear();
  const m = `${date.getMonth() + 1}`.padStart(2, '0');
  const d = `${date.getDate()}`.padStart(2, '0');
  return `${y}-${m}-${d}`;
}
```

#### `formatCnDate(value: string): string`

| 属性         | 说明                                     |
| ------------ | ---------------------------------------- |
| **功能**     | 将 YYYY-MM-DD 格式转换为中文日期格式     |
| **参数**     | `value: string` - 日期字符串             |
| **返回值**   | `string` - 中文格式日期 (YYYY年MM月DD日) |
| **调用关系** | 被 `handlePreview` 调用生成报表标题      |

---

### 6.2 产线选择函数

#### `getSelectedLines(): string[]`

| 属性         | 说明                      |
| ------------ | ------------------------- |
| **功能**     | 获取当前选中的产线列表    |
| **参数**     | 无                        |
| **返回值**   | `string[]` - 产线 ID 数组 |
| **调用关系** | 被 `handlePreview` 调用   |

**逻辑说明**:

- 当 `selectedLine === 'all'` 时返回全部默认产线
- 否则返回单个选中产线

#### `setQuickRange(type: string): void`

| 属性 | 说明 |
| --- | --- |
| **功能** | 设置快捷日期范围 |
| **参数** | `type: string` - 范围类型 ('today' \| 'yesterday' \| 'week' \| 'month') |
| **返回值** | `void` |
| **调用关系** | 被快捷按钮点击事件调用 |

**逻辑说明**: | 类型 | 行为 | |------|------| | `today` | 今天到今天 | | `yesterday` | 昨天到昨天 | | `week` | 本周第一天到今天 | | `month` | 本月第一天到今天 |

---

### 6.3 API 连接函数

#### `checkApiConnection(): Promise<void>`

| 属性         | 说明                                |
| ------------ | ----------------------------------- |
| **功能**     | 检测后端 API 连接状态               |
| **参数**     | 无                                  |
| **返回值**   | `Promise<void>`                     |
| **调用关系** | 被 `onMounted` 和检测按钮调用       |
| **副作用**   | 更新 `apiConnected` 和 `apiBaseUrl` |

**实现细节**:

- 使用 `AbortController` 设置 3 秒超时
- 发送 HEAD 请求到 `/docs` 端点
- 更新 `apiBaseUrl` 为检测到的 URL

---

### 6.4 数据解析函数

#### `getItemTimestamp(item: ProductionData): string`

| 属性         | 说明                                |
| ------------ | ----------------------------------- |
| **功能**     | 从生产数据项中提取时间戳            |
| **参数**     | `item: ProductionData` - 生产数据项 |
| **返回值**   | `string` - 时间戳字符串             |
| **调用关系** | 被 `isInRange` 调用                 |

**支持的字段**: `日期时间`, `ts`, `timestamp`

#### `getDatePart(ts: string): string`

| 属性         | 说明                             |
| ------------ | -------------------------------- |
| **功能**     | 从时间戳中提取日期部分           |
| **参数**     | `ts: string` - 时间戳字符串      |
| **返回值**   | `string` - 日期部分 (YYYY-MM-DD) |
| **调用关系** | 被 `isInRange` 调用              |

**支持格式**: ISO 格式 (T分隔), 标准格式 (空格分隔), 纯日期

#### `isInRange(ts: string): boolean`

| 属性         | 说明                             |
| ------------ | -------------------------------- |
| **功能**     | 检查时间戳是否在选定的日期范围内 |
| **参数**     | `ts: string` - 时间戳字符串      |
| **返回值**   | `boolean` - 是否在范围内         |
| **调用关系** | 被 `handlePreview` 调用过滤数据  |

---

### 6.5 产线信息函数

#### `resolveLineInfo(subTable: string): LineInfo`

| 属性         | 说明                                      |
| ------------ | ----------------------------------------- |
| **功能**     | 解析产线信息                              |
| **参数**     | `subTable: string` - 产线标识             |
| **返回值**   | `{ lineName, displayName, thresholdKey }` |
| **调用关系** | 被 `handlePreview` 调用                   |

#### `getLineType(items: ProductionData[], lineName: string): string`

| 属性 | 说明 |
| --- | --- |
| **功能** | 判断产线类型 |
| **参数** | `items: ProductionData[]` - 数据项, `lineName: string` - 产线名 |
| **返回值** | `'pbp' \| 'thf' \| 'fibc' \| 'unknown'` |
| **调用关系** | 被 `handlePreview` 和 `calculateDailyStats` 调用 |

**产线类型映射**: | 类型 | 产线标识 | |------|----------| | PBP (纸袋) | `pbp`, `pbp_merged` | | THF (灌充) | `thf` | | FIBC (太空包) | `cp5_1`, `cp5_2`, `cp5_3`, `cp3`, `ssp1`, `ssp2` |

#### `findWeightColumn(items: ProductionData[], lineType: string): string \| null`

| 属性         | 说明                                          |
| ------------ | --------------------------------------------- |
| **功能**     | 查找重量列名                                  |
| **参数**     | `items: ProductionData[]`, `lineType: string` |
| **返回值**   | `string \| null` - 列名或 null                |
| **调用关系** | 被 `calculateDailyStats` 调用                 |

**列名映射** (按优先级):

- PBP: `ab_cumulative`, `合计质量(kg)`, `zdsjzl1`, `A称实际重量(kg)`
- THF: `bclz`, `磅秤量值(kg)`
- FIBC: `包装重量(KG)`, `bzzl`, `bzzl_cn`, `包装重量`, `weight`, `包装重量(kg)`

#### `findBatchColumn(items: ProductionData[]): string \| null`

| 属性         | 说明                                             |
| ------------ | ------------------------------------------------ |
| **功能**     | 查找批次号列名                                   |
| **参数**     | `items: ProductionData[]`                        |
| **返回值**   | `string \| null` - 列名或 null                   |
| **调用关系** | 被 `calculateDailyStats` 和 `handlePreview` 调用 |

**列名映射**: `batch_id`, `批号`, `batch`, `lot_no`, `LOT NO.`, `Lot no.`

---

### 6.6 数值处理函数

#### `parseNumber(value: any): number \| null`

| 属性         | 说明                                   |
| ------------ | -------------------------------------- |
| **功能**     | 安全解析数值                           |
| **参数**     | `value: any` - 任意值                  |
| **返回值**   | `number \| null` - 解析后的数值或 null |
| **调用关系** | 多处调用                               |

#### `formatNumber(value: number \| null, decimals: number): string`

| 属性         | 说明                                                   |
| ------------ | ------------------------------------------------------ |
| **功能**     | 格式化数值为指定小数位                                 |
| **参数**     | `value: number \| null`, `decimals: number` - 小数位数 |
| **返回值**   | `string` - 格式化后的字符串                            |
| **调用关系** | 多处调用                                               |

**特殊处理**: `null` 或 `NaN` 返回 `'N/A'`

---

### 6.7 阈值管理函数

#### `loadThresholdRules(device: string): Promise<ThresholdRule[]>`

| 属性         | 说明                                      |
| ------------ | ----------------------------------------- |
| **功能**     | 加载设备的阈值规则配置                    |
| **参数**     | `device: string` - 设备标识               |
| **返回值**   | `Promise<ThresholdRule[]>` - 阈值规则数组 |
| **调用关系** | 被 `handlePreview` 调用                   |
| **缓存机制** | 使用 `thresholdCache` Map 缓存结果        |

**API 端点**: `GET /api/threshold/config/{device}`

#### `checkThresholdLevel(value: any, rule: ThresholdRule): string`

| 属性         | 说明                                |
| ------------ | ----------------------------------- |
| **功能**     | 检查数值是否超出阈值                |
| **参数**     | `value: any`, `rule: ThresholdRule` |
| **返回值**   | `'' \| 'warning' \| 'critical'`     |
| **调用关系** | 被 `calculateDailyStats` 调用       |

**阈值级别**: | 级别 | 条件 | |------|------| | `critical` | 超出严重阈值 (criticalMin/Max) | | `warning` | 超出警告阈值 (warningMin/Max) | | `''` | 正常范围内 |

#### `buildColMatchList(weightCol: string \| null, col: string): string[]`

| 属性         | 说明                                       |
| ------------ | ------------------------------------------ |
| **功能**     | 构建列匹配列表                             |
| **参数**     | `weightCol: string \| null`, `col: string` |
| **返回值**   | `string[]` - 列名候选列表                  |
| **调用关系** | 被 `calculateDailyStats` 调用              |

---

### 6.8 统计计算函数

#### `calculateDailyStats(items, lineType, rules): DailyStats`

| 属性 | 说明 |
| --- | --- |
| **功能** | 计算每日生产统计数据 |
| **参数** | `items: ProductionData[]`, `lineType: string`, `rules: ThresholdRule[]` |
| **返回值** | `DailyStats` 对象 |
| **调用关系** | 被 `handlePreview` 调用 |

**返回值结构**:

```typescript
{
  totalPackages: number;      // 总包数/桶数
  maxWeight: number | null;   // 最大重量
  minWeight: number | null;   // 最小重量
  defectCount: number;        // 不良数量
  defectRate: number;         // 不良率 (%)
  avgWeight: number | null;   // 平均重量
  weightStd: number | null;   // 重量标准差
  batches: string[];          // 批次列表
  avgWeightA?: number | null; // A称平均 (PBP)
  avgWeightB?: number | null; // B称平均 (PBP)
  avgStaticValue?: number | null; // 静电值平均 (THF)
}
```

**计算逻辑**:

1. 查找重量列和批次列
2. 计算基础统计 (最大值、最小值、平均值)
3. 计算标准差 (样本标准差，分母 n-1)
4. 按产线类型计算特殊指标
5. 检测不良品数量

---

### 6.9 HTML 生成函数

#### `buildSummaryTableHtml(labels, values, headerColor, rowBg): string`

| 属性 | 说明 |
| --- | --- |
| **功能** | 构建汇总表格 HTML |
| **参数** | `labels: string[]`, `values: string[]`, `headerColor: string`, `rowBg: string` |
| **返回值** | `string` - HTML 字符串 |
| **调用关系** | 被 `handlePreview` 调用 |

#### `buildBatchTableHtml(headers, rows, headerColor): string`

| 属性 | 说明 |
| --- | --- |
| **功能** | 构建批次明细表格 HTML |
| **参数** | `headers: string[]`, `rows: string[][]`, `headerColor: string` |
| **返回值** | `string` - HTML 字符串 |
| **调用关系** | 被 `handlePreview` 调用 |

---

### 6.10 核心处理函数

#### `handlePreview(): Promise<void>`

| 属性 | 说明 |
| --- | --- |
| **功能** | 生成生产日报表预览 |
| **参数** | 无 |
| **返回值** | `Promise<void>` |
| **调用关系** | 被表单提交调用 |
| **状态更新** | 更新 `previewing`, `previewStatus`, `previewProgress`, `previewData`, `previewError` |

**处理流程**:

```
1. 检查 API 连接状态
2. 初始化预览状态 (进度 30%)
3. 遍历选中的产线
   - 加载生产数据
   - 按日期范围过滤
   - 加载阈值规则
   - 计算统计数据
   - 生成产线 HTML (进度 45-90%)
4. 计算总体统计数据
5. 组装完整报表 HTML
6. 完成预览 (进度 100%)
7. 延迟重置状态
```

**产线支持**:

- 太空包产线: CP5-1#, CP5-2#, CP5-3#, CP3#, SSP1#, SSP2#
- 纸袋产线: PBP
- 灌充产线: THF

---

## 7. Watch 监听器

> **注意**: 本组件未使用 `watch` 监听器。

---

## 8. 生命周期钩子

### `onMounted`

| 属性         | 说明                                             |
| ------------ | ------------------------------------------------ |
| **触发时机** | 组件挂载完成后                                   |
| **执行逻辑** | 1. 检查 API 连接<br>2. 设置默认日期范围为今日    |
| **调用函数** | `checkApiConnection()`, `setQuickRange('today')` |

---

## 9. Template 结构说明

### 9.1 DOM 层级结构

```
.container (space-y-4)
├── Page Header
│   ├── h1: 标题 "数据统计"
│   └── p: 描述 "生成和预览详细的生产统计报表"
│
├── Main Content (grid)
│   └── Form Section
│       ├── API 状态面板
│       │   ├── 状态指示器 (在线/离线)
│       │   ├── 检测按钮
│       │   └── API 信息折叠面板
│       │
│       └── form (@submit.prevent="handlePreview")
│           ├── Date Range (开始/结束日期)
│           ├── Quick Date Range (快捷选择按钮)
│           ├── Product Line Selection (产线下拉框)
│           ├── Progress Display (进度条)
│           └── Action Buttons (预览按钮)
│
├── Error Display (条件渲染: v-if="previewError")
│
└── Preview Result (条件渲染: v-if="previewData")
    └── HTML 预览区域 (v-html)
```

### 9.2 条件渲染说明

| 条件                         | 元素         | 说明           |
| ---------------------------- | ------------ | -------------- |
| `v-if="showApiInfo"`         | API 信息面板 | 点击展开/折叠  |
| `v-if="previewing"`          | 进度显示区域 | 预览过程中显示 |
| `v-if="previewProgress > 0"` | 进度条       | 有进度时显示   |
| `v-if="previewError"`        | 错误提示     | 出错时显示     |
| `v-if="previewData"`         | 预览结果     | 有数据时显示   |

### 9.3 循环渲染说明

| 循环                            | 数据源       | 用途             |
| ------------------------------- | ------------ | ---------------- |
| `v-for="option in quickRanges"` | 快捷日期选项 | 生成快捷选择按钮 |
| `v-for="group in lineGroups"`   | 产线分组     | 产线下拉框分组   |
| `v-for="line in group.lines"`   | 分组内产线   | 产线选项         |

### 9.4 样式类说明

| 类名           | 来源               | 用途             |
| -------------- | ------------------ | ---------------- |
| `dark:` 前缀类 | Tailwind Dark Mode | 暗黑模式适配     |
| `pdf-preview`  | Scoped Style       | PDF 预览容器样式 |

---

## 10. 接口定义 (TypeScript Interfaces)

### 10.1 组件内部接口

```typescript
// 阈值配置 (来自 API)
interface ThresholdConfig {
  field: string;
  name: string;
  // 固定阈值模式
  warningMin: number | undefined;
  warningMax: number | undefined;
  criticalMin: number | undefined;
  criticalMax: number | undefined;
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}

// 阈值规则 (内部使用)
interface ThresholdRule {
  column: string;
  warningMin?: number | null;
  warningMax?: number | null;
  criticalMin?: number | null;
  criticalMax?: number | null;
}

// 预览数据
interface PreviewData {
  html: string;
}

// 产线信息
interface LineInfo {
  lineName: string;
  displayName: string;
  thresholdKey: string;
}

// 每日统计
interface DailyStats {
  totalPackages: number;
  maxWeight: number | null;
  minWeight: number | null;
  defectCount: number;
  defectRate: number;
  avgWeight: number | null;
  weightStd: number | null;
  batches: string[];
  avgWeightA?: number | null;
  avgWeightB?: number | null;
  avgStaticValue?: number | null;
}
```

### 10.2 外部类型依赖

```typescript
// 来自 #/api/production
interface ProductionData {
  // 动态字段结构
  [key: string]: any;
}
```

---

## 11. API 调用列表

### 11.1 生产数据 API

| 端点 | 方法 | 参数 | 返回 | 用途 |
| --- | --- | --- | --- | --- |
| `/api/production/data` | GET | `lineName: string`, `limit: number` | `ProductionData[]` | 获取产线生产数据 |

**调用代码**:

```typescript
import { getProductionData } from '#/api/production';
const data = await getProductionData(lineName, 10_000);
```

### 11.2 阈值配置 API

| 端点 | 方法 | 参数 | 返回 | 用途 |
| --- | --- | --- | --- | --- |
| `/api/threshold/config/{device}` | GET | `device: string` | `ThresholdConfig[]` | 获取设备阈值配置 |

**调用代码**:

```typescript
const apiUrl = await buildApiUrl(`/api/threshold/config/${device}`);
const response = await fetch(apiUrl);
```

### 11.3 API 检测端点

| 端点    | 方法 | 用途                 |
| ------- | ---- | -------------------- |
| `/docs` | HEAD | 检测后端服务是否在线 |

---

## 12. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    DataStatistics (index.vue)                 │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────┐ │
│  │  Vue Core   │    │  Types      │    │  API Modules    │ │
│  │             │    │             │    │                 │ │
│  │ • onMounted │    │ • Production│    │ • getProduction │ │
│  │ • ref       │    │   Data      │    │   Data          │ │
│  │             │    │             │    │ • buildApiUrl   │ │
│  └─────────────┘    └─────────────┘    │ • PRODUCTION_   │ │
│                                        │   LINES         │ │
│                                        └─────────────────┘ │
│                                                             │
│  ┌─────────────────────────────────────────────────────────┐│
│  │                    External APIs                        ││
│  │                                                         ││
│  │  GET /api/production/data?lineName={}&limit=10000       ││
│  │  GET /api/threshold/config/{device}                     ││
│  │  HEAD /docs                                             ││
│  └─────────────────────────────────────────────────────────┘│
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 13. 注意事项和实现细节

### 13.1 性能优化

| 优化点   | 说明                                          |
| -------- | --------------------------------------------- |
| 阈值缓存 | 使用 `Map` 缓存已加载的阈值配置，避免重复请求 |
| 数据限制 | 每次请求最多 10,000 条数据，防止内存溢出      |
| 进度反馈 | 实时更新进度条，提升用户体验                  |

### 13.2 错误处理

| 场景         | 处理方式                       |
| ------------ | ------------------------------ |
| API 连接失败 | 显示警告弹窗，提示启动后端服务 |
| 数据获取失败 | 捕获错误，显示错误信息         |
| 阈值加载失败 | 静默处理，继续生成报表         |
| 网络超时     | `AbortController` 3秒超时机制  |

### 13.3 数据兼容性

| 场景         | 处理方式                        |
| ------------ | ------------------------------- |
| 多列名映射   | 支持中英文列名、缩写等多种形式  |
| 产线类型识别 | 通过字段存在性判断产线类型      |
| 日期格式     | 支持 ISO 格式、标准格式、纯日期 |

### 13.4 特殊字段映射

**PBP 产线 (纸袋)**:

- 重量: `zdsjzl1`, `A称实际重量(kg)`, `ab_cumulative`, `合计质量(kg)`
- A称: `zdsjzl1`, `A称实际重量(kg)`
- B称: `zdsjzl2`, `B称实际重量(kg)`

**THF 产线 (灌充)**:

- 重量: `bclz`, `磅秤量值(kg)`
- 静电值: `gcjdz`, `灌冲静电值`

**FIBC 产线 (太空包)**:

- 重量: `包装重量(KG)`, `bzzl`, `bzzl_cn`, `weight`

### 13.5 样式细节

- 使用 Tailwind CSS 进行样式定义
- 支持暗黑模式 (dark: 前缀类)
- 报表 HTML 内嵌样式，确保预览一致性
- 响应式布局适配移动端

### 13.6 开发建议

1. **添加新产线**: 更新 `lineGroups` 和 `PRODUCTION_LINES` 配置
2. **修改阈值逻辑**: 调整 `checkThresholdLevel` 函数
3. **新增统计指标**: 扩展 `calculateDailyStats` 返回值
4. **自定义报表样式**: 修改 `handlePreview` 中的 HTML 模板

---

## 14. 版本历史

| 版本 | 日期       | 变更                             |
| ---- | ---------- | -------------------------------- |
| 1.0  | 2026-03-18 | 初始版本，支持多产线数据统计报表 |

---

## 15. 维护者

- **前端开发**: Frontend Team
- **后端 API**: Backend Team
- **业务逻辑**: Production Team
