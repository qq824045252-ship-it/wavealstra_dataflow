# PBP# 产线组件代码索引

## 1. 组件基本信息

| 属性         | 值                                           |
| ------------ | -------------------------------------------- |
| **产线名称** | PBP#                                         |
| **产线类型** | 纸袋（与太空包不同）                         |
| **产线代码** | `pbp`                                        |
| **组件路径** | `views/production/space-pouch/pbp/index.vue` |
| **文档路径** | `views/docs/production/pbp.md`               |
| **阈值配置** | `threshold/config/pbp`                       |

---

## 2. 产线专属配置

### 2.1 API 配置

```typescript
// API 端点配置
const apiDataEndpoint = ref('');
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=PBP#` : '',
);

// API 调用参数
await getProductionData('PBP#'); // 获取实时数据
await getProductionData('PBP#', 10_000); // 获取历史数据（10000条）
```

### 2.2 阈值配置路径

```typescript
// 初始化阈值配置 - 纸袋产线专用配置
const initThresholdConfigs = async () => {
  const response = await fetch(getApiUrl('threshold/config/pbp'));
  // ...
};

// 保存阈值配置
await fetch(getApiUrl('threshold/config/pbp'), {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(thresholdConfigs.value),
});
```

### 2.3 Visibility Handler

```typescript
// PBP 产线专用的页面可见性处理器
(window as any).__visibilityHandler_PBP = handleVisibilityChange;

// 组件卸载时清理
document.removeEventListener(
  'visibilitychange',
  (window as any).__visibilityHandler_PBP,
);
delete (window as any).__visibilityHandler_PBP;
```

---

## 3. 与太空包产线的关键差异

### 3.1 累计重量字段差异（核心差异）

| 产线类型     | 累计重量字段   | 代码位置                    |
| ------------ | -------------- | --------------------------- |
| **太空包**   | `合计重量(kg)` | `space-pouch/*/index.vue`   |
| **PBP 纸袋** | `合计质量(kg)` | `space-pouch/pbp/index.vue` |

```typescript
// PBP 纸袋产线使用 合计质量(kg) 字段作为累计重量
const latestCumulativeWeight =
  tableData.length > 0
    ? tableData[0]?.['合计质量(kg)'] || latest?.['合计质量(kg)'] || 0
    : 0;
```

### 3.2 统计数据差异

```typescript
// PBP 纸袋产线 statistics 计算属性
const statistics = computed(() => {
  // ...
  return {
    productionSpeed: `${formatNumber(latest?.bzzl || 0)} 件/小时`,
    deviceStatus,
    currentBatchWeight: formatNumber(latestCumulativeWeight), // 使用合计质量(kg)
    deviceTemp: '36.5°C',
  };
});
```

### 3.3 图表数据字段

```typescript
// chartData 计算属性
const chartData = computed(() => {
  // ...
  return {
    times: sortedData.map((item) => formatTimestamp(getItemTimestamp(item))),
    values: sortedData.map((item) => Number(item['合计重量(kg)']) || 0), // 注意：图表仍使用合计重量(kg)
  };
});
```

> **注意**: `chartData` 中使用的字段是 `合计重量(kg)`，而 `statistics` 中使用的是 `合计质量(kg)`，这是根据实际业务需求处理的。

---

## 4. 数据结构定义

### 4.1 阈值配置接口

```typescript
interface ThresholdConfig {
  field: string; // 字段名
  name: string; // 字段显示名称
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

### 4.2 表格列定义

```typescript
interface TableColumn {
  prop: string; // 属性名（ts/日期时间 映射为 timestamp）
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽
}
```

### 4.3 统计数据结构

```typescript
interface Statistics {
  productionSpeed: string; // 生产速度（件/小时）
  deviceStatus: string; // 设备状态（离线/异常/正常运行）
  currentBatchWeight: string; // 当前批次合计重量（使用 合计质量(kg)）
  deviceTemp: string; // 设备温度
}
```

### 4.4 图表数据结构

```typescript
interface ChartData {
  times: string[]; // 时间轴数据
  values: number[]; // 累计总量数值
}
```

---

## 5. 函数说明

### 5.1 数据获取函数

#### `fetchProductionData()`

获取生产线数据并更新表格列定义。

```typescript
const fetchProductionData = async () => {
  loading.value = true;
  const data = await getProductionData('PBP#');

  // 按时间戳倒序排列
  const sortedData = data.sort((a, b) => {
    const tsA = getItemTimestamp(a);
    const tsB = getItemTimestamp(b);
    return new Date(tsB).getTime() - new Date(tsA).getTime();
  });

  productionData.value = sortedData;

  // 动态生成表格列
  if (sortedData.length > 0) {
    const columns = Object.keys(firstItem).map((key) => {
      // 判断是否数值列
      const isNumeric = !['batch_id', 'created_at', ...].includes(key) &&
        (knownNumericFields.includes(key) || typeof firstItem[key] === 'number');

      return {
        prop: key === 'ts' || key === '日期时间' ? 'timestamp' : key,
        label: getFieldLabel(key),
        isNumeric,
        width: key === 'ts' || key === '日期时间' ? 180 : isNumeric ? 120 : 150,
      };
    });

    tableColumns.value = columns;
    await initThresholdConfigs();
  }
};
```

### 5.2 报警相关函数

#### `getAlarmLevel(field, value)`

根据字段和数值判断报警等级。

```typescript
const getAlarmLevel = (field: string, value: number | string) => {
  if (value === '--' || value === undefined || value === null) return 'normal';
  const num = Number(value);
  if (isNaN(num)) return 'normal';

  const config = thresholdConfigs.value.find((c) => c.field === field);
  if (!config) return 'normal';

  // 检查警告告警
  const isWarning =
    (config.warningMin !== undefined &&
      config.warningMin !== null &&
      num < config.warningMin) ||
    (config.warningMax !== undefined &&
      config.warningMax !== null &&
      num > config.warningMax);

  // 检查严重告警（优先级更高）
  const isCritical =
    (config.criticalMin !== undefined &&
      config.criticalMin !== null &&
      num < config.criticalMin) ||
    (config.criticalMax !== undefined &&
      criticalMax !== null &&
      num > config.criticalMax);

  if (isCritical) return 'critical';
  if (isWarning) return 'warning';
  return 'normal';
};
```

#### `initThresholdConfigs()` / `saveThresholds()`

初始化/保存阈值配置。

```typescript
const initThresholdConfigs = async () => {
  const response = await fetch(getApiUrl('threshold/config/pbp'));
  if (response.ok) {
    const data = await response.json();
    thresholdConfigs.value = data.configs || [];
  }
};

const saveThresholds = async () => {
  const response = await fetch(getApiUrl('threshold/config/pbp'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(thresholdConfigs.value),
  });
  // ...
};
```

### 5.3 历史查询函数

#### `queryHistory()`

查询历史数据。

```typescript
const queryHistory = async () => {
  hasQueried.value = true;
  loading.value = true;

  // 获取大量历史数据
  const data = await getProductionData('PBP#', 10_000);

  // 根据日期范围和字段值过滤
  const filtered = data.filter((item) => {
    const timestamp = getItemTimestamp(item);
    const itemDate = timestamp.split('T')[0] || '';

    const isDateInRange =
      (!queryStartDate.value || itemDate >= queryStartDate.value) &&
      (!queryEndDate.value || itemDate <= queryEndDate.value);

    const isFieldMatch =
      !selectedQueryField.value ||
      !queryValue.value ||
      String(item[selectedQueryField.value]) === queryValue.value;

    return isDateInRange && isFieldMatch;
  });

  historyResults.value = filtered;
};
```

#### `loadFieldValueOptions(field)`

加载字段唯一值列表（用于查询下拉选择）。

```typescript
const loadFieldValueOptions = async (field: string) => {
  const data = await getProductionData('PBP#', 10_000);

  // 根据日期范围过滤
  const filteredByDate = data.filter((item) => {
    const timestamp = getItemTimestamp(item);
    const itemDate = timestamp.split('T')[0] || '';
    return (!start || itemDate >= start) && (!end || itemDate <= end);
  });

  // 提取唯一值
  const uniqueValues = new Set<string>();
  filteredByDate.forEach((item) => {
    const value = item[field];
    if (value !== null && value !== undefined && value !== '') {
      uniqueValues.add(String(value));
    }
  });

  fieldValueOptions.value = [...uniqueValues].sort();
};
```

### 5.4 导出函数

#### `exportToExcel()`

导出历史数据为 Excel 格式（带报警颜色）。

```typescript
const exportToExcel = () => {
  const getCellCss = (colProp: string, value: any) => {
    const level = getAlarmLevel(colProp, value);
    if (level === 'critical') return 'color:#dc2626;font-weight:700;';
    if (level === 'warning') return 'color:#f97316;font-weight:700;';
    return '';
  };

  // 生成 HTML 表格并导出为 .xls
  const html = `...`;
  const blob = new Blob([html], {
    type: 'application/vnd.ms-excel;charset=utf-8;',
  });
  // ...
};
```

#### `exportToPDF()`

导出历史数据为 PDF 格式。

```typescript
const exportToPDF = () => {
  // 创建打印友好的 HTML
  const tableHTML = `...`;
  const printWindow = window.open('', '', 'width=1200,height=800');
  printWindow.document.write(tableHTML);
  printWindow.print();
};
```

### 5.5 图表函数

#### `drawChart()`

绘制累计总量趋势图。

```typescript
const drawChart = () => {
  const chartElement = document.getElementById('cp5-cumulative-chart');
  if (!chartElement || chartData.value.times.length === 0) return;

  chartInstance = echarts.init(chartElement as HTMLElement);

  const option: echarts.EChartsOption = {
    title: { text: 'PBP# 累计总量趋势图', ... },
    tooltip: { ... },
    xAxis: { type: 'category', data: times, ... },
    yAxis: { type: 'value', name: '累计总量 (kg)', ... },
    series: [{
      name: '累计总量',
      type: 'line',
      data: values,
      smooth: true,
      areaStyle: { ... },
    }],
  };

  chartInstance.setOption(option);
};
```

#### `drawTrendChart()` / `openColumnTrend(col)`

绘制单列趋势图。

```typescript
const openColumnTrend = (col) => {
  if (!col.isNumeric) {
    ElMessage.warning('该列不是数值列，无法查看趋势');
    return;
  }
  trendColumn.value = { prop: col.prop, label: col.label };
  showTrendModal.value = true;
};

const drawTrendChart = () => {
  // 筛选当前批次数据
  const latestBatchNumber = productionData.value[0]?.批号;
  const source = latestBatchNumber
    ? productionData.value.filter((item) => item.批号 === latestBatchNumber)
    : productionData.value;

  // 按时间排序，最多显示 200 个点
  const sorted = [...source].sort((a, b) => ...);
  const sliced = sorted.length > 200 ? sorted.slice(sorted.length - 200) : sorted;

  // 初始化趋势图表
  trendChartInstance = echarts.init(trendChartEl.value);
  trendChartInstance.setOption(option);
};
```

### 5.6 辅助函数

#### `formatTimestamp(value)`

格式化时间戳为本地时间字符串。

```typescript
const formatTimestamp = (value: unknown) => {
  if (value === null || value === undefined || value === '') return '--';

  // 处理 ISO 格式、数字时间戳、字符串日期等多种格式
  let date: Date | null = null;

  if (value instanceof Date) {
    date = value;
  } else if (typeof value === 'number') {
    date = new Date(value);
  } else if (typeof value === 'string') {
    // 处理带 Z 的 UTC 时间
    // 处理 YYYY-MM-DD HH:mm:ss 格式
    // ...
  }

  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  });
};
```

#### `formatNumber(value)`

格式化数字显示。

```typescript
const formatNumber = (value: any) => {
  if (value === null || value === undefined || value === '') return '--';
  const num = Number(value);
  if (isNaN(num)) return value;
  // 整数直接显示，小数保留两位
  return num % 1 === 0 ? num.toString() : num.toFixed(2);
};
```

#### `getItemTimestamp(item)`

从数据项中获取时间戳（兼容 `ts` 和 `日期时间` 字段）。

```typescript
const getItemTimestamp = (item: any) => {
  return item['日期时间'] || item.ts || item.timestamp || '';
};
```

#### `getFieldLabel(key)`

获取字段显示标签（直接使用后端返回的列名）。

```typescript
const getFieldLabel = (key: string) => {
  if (!key) return '';
  // 直接返回原始列名，后端已处理 custom_name 映射
  return key;
};
```

---

## 6. 纸袋产线特殊处理逻辑

### 6.1 重量字段处理

```typescript
// 在 statistics 计算属性中
// PBP 纸袋产线使用 合计质量(kg) 字段作为累计重量
const latestCumulativeWeight =
  tableData.length > 0
    ? tableData[0]?.['合计质量(kg)'] || latest?.['合计质量(kg)'] || 0
    : 0;

return {
  // ...
  currentBatchWeight: formatNumber(latestCumulativeWeight),
  // ...
};
```

### 6.2 设备状态判断逻辑

```typescript
const statistics = computed(() => {
  // ...
  let deviceStatus = '离线';

  // 获取时间戳字段
  const timestampField = '日期时间' in latest ? '日期时间' : 'ts';
  const latestTimestamp = latest[timestampField];

  if (latestTimestamp) {
    // 解析时间戳
    const lastUpdateTime = new Date(latestTimestamp.replace('T', ' '));
    const now = new Date();
    const diffMinutes = (now.getTime() - lastUpdateTime.getTime()) / 60_000;

    // 判断逻辑：
    // 1. 数据超时 5 分钟 -> 离线
    // 2. 有异常标记 -> 异常
    // 3. 正常运行
    if (diffMinutes > 5) {
      deviceStatus = '离线';
    } else if (latest['异常/无异常'] === '异常' || latest.ycwyc === '异常') {
      deviceStatus = '异常';
    } else {
      deviceStatus = '正常运行';
    }
  }
  // ...
});
```

### 6.3 数据筛选逻辑

```typescript
// 当前表格数据（按最新批号筛选）
const currentTableData = computed(() => {
  if (productionData.value.length === 0) return [];

  // 获取最新一条记录的批号
  const latestBatchNumber = productionData.value[0]?.批号;

  // 如果批号无效，显示所有数据
  if (
    latestBatchNumber === null ||
    latestBatchNumber === undefined ||
    latestBatchNumber === ''
  ) {
    return productionData.value.map((item) => formatItem(item));
  }

  // 只显示与最新记录相同批号的数据
  const filteredData = productionData.value.filter((item) => {
    return item.批号 === latestBatchNumber;
  });

  return filteredData.map((item) => formatItem(item));
});
```

---

## 7. 响应式数据

| 变量名 | 类型 | 说明 |
| --- | --- | --- |
| `productionData` | `Ref<ProductionData[]>` | 原始生产线数据 |
| `tableColumns` | `Ref<TableColumn[]>` | 动态表格列定义 |
| `thresholdConfigs` | `Ref<ThresholdConfig[]>` | 阈值配置列表 |
| `loading` | `Ref<boolean>` | 加载状态 |
| `showHistoryModal` | `Ref<boolean>` | 历史记录模态框显示状态 |
| `showThresholdModal` | `Ref<boolean>` | 报警值设定模态框显示状态 |
| `showTrendModal` | `Ref<boolean>` | 趋势图模态框显示状态 |
| `queryStartDate` / `queryEndDate` | `Ref<string>` | 查询日期范围 |
| `selectedQueryField` | `Ref<string>` | 选中的查询字段 |
| `queryValue` | `Ref<string>` | 查询字段值 |
| `historyResults` | `Ref<ProductionData[]>` | 历史查询结果 |
| `fieldValueOptions` | `Ref<string[]>` | 字段值选项列表 |
| `statistics` | `Computed<Statistics>` | 统计数据 |
| `chartData` | `Computed<ChartData>` | 图表数据 |
| `currentTableData` | `Computed<any[]>` | 当前表格显示数据（已格式化） |
| `trendDialogTitle` | `Computed<string>` | 趋势图对话框标题 |
| `apiDataDisplay` | `Computed<string>` | API 数据显示 |

---

## 8. 生命周期钩子

```typescript
onMounted(async () => {
  apiDataEndpoint.value = await getFullApiUrl('api/production/data');
  fetchProductionData();
  startAutoRefresh();

  nextTick(() => {
    drawChart();
  });

  // 注册页面可见性监听器
  document.addEventListener('visibilitychange', handleVisibilityChange);
  (window as any).__visibilityHandler_PBP = handleVisibilityChange;
});

onUnmounted(() => {
  stopAutoRefresh();
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  // 清理页面可见性监听器
  if ((window as any).__visibilityHandler_PBP) {
    document.removeEventListener(
      'visibilitychange',
      (window as any).__visibilityHandler_PBP,
    );
    delete (window as any).__visibilityHandler_PBP;
  }
});
```

---

## 9. 模板结构

```vue
<template>
  <div class="relative p-6">
    <!-- 标题栏 -->
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-2xl font-bold">PBP#</h1>
      <div class="flex gap-3">
        <button @click="showThresholdModal = true">报警值设定</button>
        <button @click="showHistoryModal = true">历史记录</button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2">
      <div>设备状态: {{ statistics.deviceStatus }}</div>
      <div>当前批次合计重量: {{ statistics.currentBatchWeight }} kg</div>
    </div>

    <!-- 实时数据表格 -->
    <div>
      <ElTable :data="currentTableData" ...>
        <ElTableColumn v-for="col in tableColumns" :key="col.prop" ...>
          <!-- 表头包含趋势图按钮 -->
          <!-- 单元格根据报警等级着色 -->
        </ElTableColumn>
      </ElTable>
    </div>

    <!-- 报警值设定模态框 -->
    <ElDialog v-model="showThresholdModal" title="报警值设定">
      <ElTable :data="thresholdConfigs">
        <!-- 警告/严重告警范围输入 -->
      </ElTable>
    </ElDialog>

    <!-- 列趋势图模态框 -->
    <ElDialog v-model="showTrendModal" :title="trendDialogTitle">
      <div ref="trendChartEl"></div>
    </ElDialog>

    <!-- 历史记录模态框 -->
    <div v-if="showHistoryModal">
      <!-- 日期选择、字段筛选、导出按钮 -->
      <!-- 历史数据表格 -->
    </div>
  </div>
</template>
```

---

## 10. 依赖引用

```typescript
// Vue
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';

// ECharts
import * as echarts from 'echarts';

// Element Plus
import {
  ElButton,
  ElDialog,
  ElInputNumber,
  ElMessage,
  ElTable,
  ElTableColumn,
} from 'element-plus';

// API
import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';

// 类型
import type { ProductionData } from '#/api/production';
```

---

## 11. 文件关联

```
views/production/space-pouch/pbp/
├── index.vue          # 当前组件
└── ...

views/docs/production/
└── pbp.md             # 本文档

阈值配置文件（后端）
└── threshold/config/pbp
```

---

## 12. 注意事项

1. **重量字段差异**: PBP 纸袋产线使用 `合计质量(kg)`，而太空包产线使用 `合计重量(kg)`，在统计数据中需特别注意。

2. **图表数据**: `chartData` 中使用的字段是 `合计重量(kg)`，而 `statistics` 中使用的是 `合计质量(kg)`，这是根据实际业务需求处理的。

3. **批号筛选**: 表格和图表数据都按最新批号进行筛选，确保只显示当前批次的数据。

4. **自动刷新**: 数据每 30 秒自动刷新一次，页面可见性变化时会立即刷新。

5. **告警处理**: 告警功能已移至后端统一处理，前端仅负责显示。

---

_文档生成时间: 2026-03-18_ _代码行数: 约 1,904 行_
