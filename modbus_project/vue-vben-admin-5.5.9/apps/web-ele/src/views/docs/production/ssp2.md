# SSP2# 产线组件代码索引文档

> **源文件路径**: `src/views/production/space-pouch/ssp2/index.vue`

---

## 1. 组件基本信息

| 项目     | 内容                                              |
| -------- | ------------------------------------------------- |
| 产线名称 | SSP2#                                             |
| 产线类型 | 太空包                                            |
| 产线代码 | ssp2                                              |
| 组件路径 | `src/views/production/space-pouch/ssp2/index.vue` |
| 组件框架 | Vue 3 (Composition API) + TypeScript              |
| UI 框架  | Element Plus                                      |
| 图表库   | ECharts                                           |

---

## 2. 产线专属配置

### 2.1 API 配置

```typescript
// API 参数
const apiDataEndpoint = ref('');
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=SSP2#` : '',
);

// 调用生产数据 API
const data = await getProductionData('SSP2#');
```

### 2.2 阈值配置

| 配置项       | 值                           |
| ------------ | ---------------------------- |
| 阈值配置文件 | `threshold/config/ssp2`      |
| 保存接口     | `POST threshold/config/ssp2` |

### 2.3 趋势图标题

```typescript
// 主趋势图
const option: echarts.EChartsOption = {
  title: {
    text: 'SSP2# 累计总量趋势图',
    // ...
  },
};
```

### 2.4 Visibility Handler

```typescript
// 页面可见性变化处理器（注意大小写与 ssp1 不同）
(window as any).__visibilityHandler_ssp2 = handleVisibilityChange;

// 组件卸载时清理
if ((window as any).__visibilityHandler_SSP2) {
  document.removeEventListener(
    'visibilitychange',
    (window as any).__visibilityHandler_SSP2,
  );
  delete (window as any).__visibilityHandler_SSP2;
}
```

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

### 3.2 表格列定义

```typescript
interface TableColumn {
  prop: string; // 字段属性名
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽
}
```

### 3.3 统计数据结构

```typescript
const statistics = computed(() => ({
  productionSpeed: string;      // 生产速度 (件/小时)
  deviceStatus: string;         // 设备状态 (离线/异常/正常运行)
  currentBatchWeight: string;   // 当前批次合计重量 (kg)
  deviceTemp: string;           // 设备温度
}));
```

### 3.4 图表数据结构

```typescript
const chartData = computed(() => ({
  times: string[],   // 时间数组
  values: number[],  // 数值数组
}));
```

### 3.5 状态变量

```typescript
// 模态框状态
const showHistoryModal = ref(false); // 历史记录模态框
const showThresholdModal = ref(false); // 报警值设定模态框
const showTrendModal = ref(false); // 列趋势图模态框

// 加载状态
const loading = ref(false);

// 模态框尺寸控制
const isMaximized = ref(false);
const modalMaxHeight = ref(70); // vh
const modalWidth = ref(50); // %

// 历史查询相关
const queryStartDate = ref('');
const queryEndDate = ref('');
const selectedQueryField = ref('');
const queryValue = ref('');
const fieldValueOptions = ref<string[]>([]);
const historyResults = ref<ProductionData[]>([]);
const hasQueried = ref(false);

// 趋势图相关
const trendColumn = ref<null | { label: string; prop: string }>(null);
const trendChartEl = ref<HTMLElement | null>(null);
```

---

## 4. 主要函数说明

### 4.1 数据获取与处理

#### `fetchProductionData()`

- **作用**: 获取 SSP2# 产线的生产数据
- **API**: `getProductionData('SSP2#')`
- **功能**:
  - 调用 API 获取原始数据
  - 按时间戳倒序排列
  - 动态生成表格列定义
  - 初始化阈值配置
  - 自动重绘图表

#### `getItemTimestamp(item: any)`

- **作用**: 从数据项中获取时间戳字段
- **优先级**: `日期时间` > `ts` > `timestamp`

### 4.2 阈值管理

#### `initThresholdConfigs()`

- **作用**: 初始化阈值配置
- **API**: `GET threshold/config/ssp2`
- **返回值**: `ThresholdConfig[]`

#### `saveThresholds()`

- **作用**: 保存阈值配置
- **API**: `POST threshold/config/ssp2`
- **请求体**: `JSON.stringify(thresholdConfigs.value)`

#### `getAlarmLevel(field: string, value: number | string)`

- **作用**: 获取字段值的报警等级
- **返回值**: `'normal' | 'warning' | 'critical'`
- **逻辑**: 先检查严重告警（优先级更高），再检查警告告警

### 4.3 图表绘制

#### `drawChart()`

- **作用**: 绘制主趋势图（累计总量趋势图）
- **图表 ID**: `cp5-cumulative-chart`
- **标题**: `SSP2# 累计总量趋势图`
- **数据筛选**: 按最新批号过滤

#### `drawTrendChart()`

- **作用**: 绘制单列趋势图
- **触发条件**: 列头点击趋势图标
- **数据限制**: 最多显示 200 个数据点

#### `openColumnTrend(col)`

- **作用**: 打开指定列的趋势图模态框
- **参数**: `col: { label: string, prop: string, isNumeric?: boolean }`

### 4.4 历史数据查询

#### `queryHistory()`

- **作用**: 查询历史数据
- **API**: `getProductionData('SSP2#', 10000)`
- **筛选条件**:
  - 日期范围 (`queryStartDate` ~ `queryEndDate`)
  - 字段值匹配 (`selectedQueryField` + `queryValue`)

#### `loadFieldValueOptions(field: string)`

- **作用**: 加载字段的唯一值选项
- **用途**: 用于历史查询时的字段值下拉选择

#### `selectQuickDate(type: string)`

- **作用**: 快捷日期选择
- **类型**: `'thisMonth' | 'thisWeek' | 'today' | 'yesterday'`

### 4.5 数据导出

#### `exportToExcel()`

- **作用**: 导出历史数据为 Excel 格式
- **文件名**: `SSP2_历史数据_${Date.now()}.xls`
- **特性**: 支持按阈值着色（红色-严重告警，橙色-警告告警）

#### `exportToPDF()`

- **作用**: 导出历史数据为 PDF 格式
- **布局**: A4 横向
- **特性**: 支持按阈值着色

### 4.6 工具函数

#### `formatTimestamp(value: unknown)`

- **作用**: 格式化时间戳为本地化字符串
- **输出格式**: `zh-CN` 本地化格式

#### `formatNumber(value: any)`

- **作用**: 格式化数字
- **规则**: 整数直接显示，小数保留两位

#### `getFieldLabel(key: string)`

- **作用**: 获取字段显示标签
- **逻辑**: 直接返回原始列名（后端已处理 custom_name 映射）

#### `toggleModalSize()`

- **作用**: 切换历史记录模态框大小
- **尺寸**: 默认 (70vh, 50%) ↔ 最大化 (90vh, 95%)

### 4.7 生命周期钩子

#### `onMounted()`

- 获取 API 端点地址
- 获取生产数据
- 启动自动刷新 (30秒)
- 绘制图表
- 注册页面可见性监听器

#### `onUnmounted()`

- 停止自动刷新
- 销毁图表实例
- 移除可见性监听器

---

## 5. Template 结构

```vue
<template>
  <div class="relative p-6">
    <!-- 1. 标题栏 -->
    <div class="mb-6 flex items-center justify-between">
      <h1>SSP2#</h1>
      <div class="flex gap-3">
        <!-- 报警值设定按钮 -->
        <!-- 历史记录按钮 -->
      </div>
    </div>

    <!-- 2. 统计卡片 -->
    <div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2">
      <!-- 设备状态卡片 -->
      <!-- 当前批次合计重量卡片 -->
    </div>

    <!-- 3. 实时数据表格 -->
    <div class="bg-card overflow-hidden rounded-lg shadow">
      <!-- 表格头部：标题 + 刷新按钮 -->
      <!-- 加载状态 -->
      <!-- ElTable: 动态列 + 报警着色 + 趋势图入口 -->
      <!-- 表格底部：数据条数 + 刷新间隔提示 -->
    </div>

    <!-- 4. 报警值设定模态框 (ElDialog) -->
    <ElDialog v-model="showThresholdModal">
      <!-- 阈值配置表格 -->
      <!-- 警告/严重告警范围输入 -->
    </ElDialog>

    <!-- 5. 列趋势图模态框 (ElDialog) -->
    <ElDialog v-model="showTrendModal">
      <!-- 趋势图容器 (ref="trendChartEl") -->
    </ElDialog>

    <!-- 6. 历史记录模态框 (自定义) -->
    <div v-if="showHistoryModal">
      <!-- 模态框头部：标题 + 缩放/关闭按钮 -->
      <!-- 查询条件：日期范围 + 快捷选择 + 字段筛选 -->
      <!-- 操作按钮：关闭/查询 + Excel/PDF 导出 -->
      <!-- 查询结果表格 -->
    </div>
  </div>
</template>
```

### 5.1 表格列特性

| 特性       | 说明                                 |
| ---------- | ------------------------------------ |
| 时间戳列   | `fixed` 固定左侧，宽度 180px         |
| 数值列     | 右对齐，宽度 120px                   |
| 非数值列   | 左对齐，宽度 150px                   |
| 趋势图入口 | 列头右侧显示 📈 图标（时间戳列除外） |
| 报警着色   | 数值单元格根据阈值显示红色/橙色      |

---

## 6. API 调用列表

### 6.1 生产数据 API

```typescript
// 获取实时数据
GET api/production/data?sub_table=SSP2#

// 函数调用
import { getProductionData } from '#/api/production';
const data = await getProductionData('SSP2#');
const data = await getProductionData('SSP2#', 10000); // 带限制条数
```

### 6.2 阈值配置 API

```typescript
// 获取阈值配置
GET threshold/config/ssp2

// 保存阈值配置
POST threshold/config/ssp2
Content-Type: application/json

Request Body: ThresholdConfig[]
```

### 6.3 API 配置工具

```typescript
import { getApiUrl, getFullApiUrl } from '#/config/api.config';

// 获取相对 API URL
const url = getApiUrl('threshold/config/ssp2');

// 获取完整 API URL
const fullUrl = await getFullApiUrl('api/production/data');
```

---

## 7. 已知数值字段

用于表格列的数值类型判断：

```typescript
const knownNumericFields = [
  'mbxh', // 膜卷型号
  'bzb', // 包装比
  'bzzl', // 包装重量
  'lzs', // 粒子数
  'bzzl_cumulative', // 包装重量累计
  'zbyl', // 报表余量
  'fcz', // 废重
  'pczsd', // 批次准确度
  'lzscf', // 粒子损耗
  'cal_zl', // 计算重量
  'cal', // 计算值
];
```

---

## 8. 自动刷新配置

| 配置项   | 值                                        |
| -------- | ----------------------------------------- |
| 刷新间隔 | 30 秒                                     |
| 超时判定 | 5 分钟无数据则判定为离线                  |
| 触发条件 | `setInterval(fetchProductionData, 30000)` |

---

## 9. 设备状态判定逻辑

```
1. 获取最新数据的时间戳
2. 计算与当前时间的时间差
3. 如果 diffMinutes > 5 → 离线
4. 如果 异常/无异常 === '异常' 或 ycwyc === '异常' → 异常
5. 否则 → 正常运行
```

---

## 10. 数据筛选逻辑

### 10.1 表格数据筛选

- 只显示与最新记录相同批号的数据
- 按时间戳倒序排列

### 10.2 图表数据筛选

- 只显示与最新记录相同批号的数据
- 按时间戳正序排列（图表需要）

### 10.3 历史数据筛选

- 按日期范围过滤
- 按选定字段值过滤（可选）

---

_文档生成时间: 2026-03-18_ _代码行数: 约 1,905 行_
