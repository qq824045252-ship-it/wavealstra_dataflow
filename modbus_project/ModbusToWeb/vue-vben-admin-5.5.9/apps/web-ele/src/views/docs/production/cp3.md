# CP3# 产线 Vue 组件文档

## 1. 组件基本信息

| 属性          | 值                                               |
| ------------- | ------------------------------------------------ |
| **产线名称**  | CP3#                                             |
| **产线类型**  | 太空包 (space-pouch)                             |
| **产线代码**  | cp3                                              |
| **文件路径**  | `src/views/production/space-pouch/cp3/index.vue` |
| **代码行数**  | 约 1,916 行                                      |
| **框架**      | Vue 3 + TypeScript                               |
| **UI 组件库** | Element Plus                                     |
| **图表库**    | ECharts                                          |

---

## 2. 产线专属配置

### 2.1 API 配置

```typescript
// API 参数
const apiDataEndpoint = ref('');
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=CP3#` : '',
);

// 获取数据时使用的产线标识
const data = await getProductionData('CP3#');
```

### 2.2 阈值配置文件

| 配置项            | 值                           |
| ----------------- | ---------------------------- |
| **阈值 API 端点** | `threshold/config/cp3`       |
| **配置文件路径**  | `threshold_configs/cp3.json` |
| **加载函数**      | `initThresholdConfigs()`     |
| **保存函数**      | `saveThresholds()`           |

### 2.3 趋势图配置

```typescript
// 累计总量趋势图标题
title: {
  text: 'CP3# 累计总量趋势图',
  left: 'center',
  textStyle: {
    fontSize: 16,
    fontWeight: 'bold',
    color: '#333',
  },
}
```

### 2.4 数据导出配置

| 导出类型     | 文件名格式                       |
| ------------ | -------------------------------- |
| Excel        | `CP3_历史数据_${Date.now()}.xls` |
| PDF 报表标题 | `太空包/CP3# 产线状态数据报表`   |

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

### 3.2 统计数据结构

```typescript
const statistics = computed(() => ({
  productionSpeed: string, // 生产速度 (件/小时)
  deviceStatus: string, // 设备状态 (离线/异常/正常运行)
  currentBatchWeight: string, // 当前批次合计重量 (kg)
  deviceTemp: string, // 设备温度 (°C)
}));
```

### 3.3 表格列定义

```typescript
interface TableColumn {
  prop: string; // 字段属性名
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽度
}

// 时间戳列宽度: 180px
// 数值列宽度: 120px
// 其他列宽度: 150px
```

### 3.4 图表数据结构

```typescript
const chartData = computed(() => ({
  times: string[],   // 时间数组
  values: number[],  // 累计重量数组
}));
```

---

## 4. 主要功能模块

### 4.1 数据获取与刷新

| 函数名                  | 说明             | 触发条件                     |
| ----------------------- | ---------------- | ---------------------------- |
| `fetchProductionData()` | 获取产线实时数据 | 组件挂载、手动刷新、定时刷新 |
| `startAutoRefresh()`    | 启动自动刷新     | 组件挂载时                   |
| `stopAutoRefresh()`     | 停止自动刷新     | 组件卸载时                   |
| **刷新间隔**            | 30 秒            | -                            |

### 4.2 阈值管理

| 函数名 | 说明 | 返回值 |
| --- | --- | --- |
| `initThresholdConfigs()` | 从 API 加载阈值配置 | `Promise<void>` |
| `saveThresholds()` | 保存阈值配置到文件 | `Promise<void>` |
| `getAlarmLevel(field, value)` | 获取字段报警等级 | `'normal' \| 'warning' \| 'critical'` |

**报警等级判断逻辑：**

1. 严重告警优先级最高
2. 其次为警告告警
3. 正常状态为默认

### 4.3 数据格式化

| 函数名                   | 说明             | 示例                         |
| ------------------------ | ---------------- | ---------------------------- |
| `formatTimestamp(value)` | 格式化时间戳     | `2024-01-15 08:30:00`        |
| `formatNumber(value)`    | 格式化数字       | 整数直接显示，小数保留两位   |
| `getFieldLabel(key)`     | 获取字段显示标签 | 直接返回后端列名             |
| `getItemTimestamp(item)` | 获取数据项时间戳 | 兼容 `ts` 和 `日期时间` 字段 |

### 4.4 图表绘制

| 函数名                 | 说明               | 触发时机               |
| ---------------------- | ------------------ | ---------------------- |
| `drawChart()`          | 绘制累计总量趋势图 | 数据更新、窗口大小变化 |
| `drawTrendChart()`     | 绘制单列趋势图     | 点击列头趋势图标       |
| `openColumnTrend(col)` | 打开列趋势图模态框 | 用户点击               |

### 4.5 历史记录查询

| 函数名                         | 说明                               |
| ------------------------------ | ---------------------------------- |
| `queryHistory()`               | 根据日期范围和字段条件查询历史数据 |
| `loadFieldValueOptions(field)` | 加载字段唯一值选项                 |
| `selectQuickDate(type)`        | 快捷日期选择 (今天/昨天/本周/本月) |
| `toggleModalSize()`            | 切换历史记录模态框大小             |

### 4.6 数据导出

| 函数名            | 导出格式   | 特性                      |
| ----------------- | ---------- | ------------------------- |
| `exportToExcel()` | .xls       | 支持阈值着色（红/橙）     |
| `exportToPDF()`   | PDF (打印) | A4 横向布局，支持阈值着色 |

---

## 5. Reactive 状态变量

### 5.1 数据状态

```typescript
const productionData = ref<ProductionData[]>([]);     // 原始生产数据
const tableColumns = ref<any[]>([]);                   // 动态表格列
const thresholdConfigs = ref<ThresholdConfig[]>([]);   // 阈值配置
const currentTableData = computed(() => {...});        // 当前表格数据（按批号过滤）
```

### 5.2 UI 状态

```typescript
const loading = ref(false); // 加载状态
const showHistoryModal = ref(false); // 历史记录模态框显示
const showThresholdModal = ref(false); // 阈值设定模态框显示
const showTrendModal = ref(false); // 趋势图模态框显示
const isMaximized = ref(false); // 模态框最大化状态
```

### 5.3 历史查询状态

```typescript
const queryStartDate = ref(''); // 查询开始日期
const queryEndDate = ref(''); // 查询结束日期
const selectedQueryField = ref(''); // 选中的查询字段
const queryValue = ref(''); // 查询值
const fieldValueOptions = ref<string[]>([]); // 字段值选项
const historyResults = ref<ProductionData[]>([]); // 历史查询结果
const hasQueried = ref(false); // 是否已执行查询
```

### 5.4 趋势图状态

```typescript
const trendColumn = ref<null | { label: string; prop: string }>(null);  // 当前趋势列
const trendChartEl = ref<HTMLElement | null>(null);                     // 趋势图 DOM 元素
const trendDialogTitle = computed(() => {...});                         // 趋势图标题
```

---

## 6. Watch 监听器

| 监听对象                         | 说明                             |
| -------------------------------- | -------------------------------- |
| `showThresholdModal`             | 模态框打开时重新初始化阈值配置   |
| `showHistoryModal`               | 模态框打开时默认日期为今天       |
| `showTrendModal`                 | 关闭时销毁图表实例               |
| `chartData`                      | 数据变化时重绘图表               |
| `selectedQueryField`             | 字段选择变化时加载唯一值选项     |
| `[queryStartDate, queryEndDate]` | 日期范围变化时重新加载字段值选项 |

---

## 7. 生命周期钩子

### 7.1 onMounted

1. 获取完整 API URL
2. 获取生产数据
3. 启动自动刷新 (30秒间隔)
4. 绘制图表
5. 添加页面可见性监听器

### 7.2 onUnmounted

1. 停止自动刷新
2. 销毁图表实例
3. 移除页面可见性监听器

---

## 8. 与其他产线的差异

### 8.1 路径和标识差异

| 配置项         | CP3#                        | 其他产线示例                |
| -------------- | --------------------------- | --------------------------- |
| **文件路径**   | `space-pouch/cp3/index.vue` | `space-pouch/cp1/index.vue` |
| **API 参数**   | `sub_table=CP3#`            | `sub_table=CP1#`            |
| **阈值配置**   | `threshold/config/cp3`      | `threshold/config/cp1`      |
| **图表标题**   | `CP3# 累计总量趋势图`       | `CP1# 累计总量趋势图`       |
| **页面标题**   | `CP3#`                      | `CP1#`                      |
| **导出文件名** | `CP3_历史数据_*.xls`        | `CP1_历史数据_*.xls`        |

### 8.2 统计卡片配置

CP3# 使用 **2 列布局**的统计卡片：

- 设备状态
- 当前批次合计重量

### 8.3 数据过滤逻辑

CP3# 支持按 **批号** 自动过滤数据：

- 获取最新记录的批号
- 图表和表格只显示相同批号的数据
- 批号无效时显示所有数据

---

## 9. 已知数值字段

```typescript
const knownNumericFields = [
  'mbxh', // 膜包序号
  'bzb', // 包装比
  'bzzl', // 包装重量
  'lzs', // 轮子数
  'bzzl_cumulative', // 包装重量累计
  'zbyl', // 折边余量
  'fcz', // 风称值
  'pczsd', // 批次总设定度
  'lzscf', // 轮子首产分
  'cal_zl', // 计算重量
  'cal', // 计算值
];
```

---

## 10. 样式和主题

### 10.1 颜色配置

| 用途         | 颜色值           |
| ------------ | ---------------- |
| **主色调**   | `#3b82f6` (蓝色) |
| **警告色**   | `#f97316` (橙色) |
| **严重色**   | `#dc2626` (红色) |
| **正常状态** | `#22c55e` (绿色) |
| **离线状态** | `#6b7280` (灰色) |

### 10.2 图表样式

- 渐变线条：浅蓝到深蓝
- 区域填充：透明度渐变
- 数据点：圆形，带白色边框
- 坐标轴：灰色

---

## 11. 注意事项

1. **告警功能已移至后端**：前端不再重复创建告警，由后端统一处理（1秒检查间隔，60秒冷却去重）

2. **时间戳字段兼容**：支持 `ts`、`日期时间`、`timestamp` 等多种字段名

3. **字段标签直接使用后端返回**：不进行前端翻译，依赖后端的 `custom_name` 映射

4. **图表元素 ID**：`cp5-cumulative-chart`（注意与其他产线保持唯一性）

5. **自动刷新间隔**：30 秒，页面不可见时会暂停

---

## 12. 依赖导入

```typescript
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import * as echarts from 'echarts';
import {
  ElButton,
  ElDialog,
  ElInputNumber,
  ElMessage,
  ElTable,
  ElTableColumn,
} from 'element-plus';
import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';
```

---

_文档生成时间: 2026-03-18_ _组件版本: 基于 vue-vben-admin 5.5.9_
