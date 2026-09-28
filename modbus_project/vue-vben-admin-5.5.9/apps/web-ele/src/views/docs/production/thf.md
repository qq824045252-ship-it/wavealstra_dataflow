# THF# 产线组件代码索引

## 1. 组件基本信息

| 项目                   | 内容                                             |
| ---------------------- | ------------------------------------------------ |
| **产线名称**           | THF#                                             |
| **产线类型**           | 灌充（与太空包、纸袋不同）                       |
| **产线代码**           | thf                                              |
| **组件路径**           | `src/views/production/space-pouch/thf/index.vue` |
| **阈值配置**           | `threshold/config/thf`                           |
| **API 参数**           | `sub_table=THF#`                                 |
| **Visibility Handler** | `__visibilityHandler_THF`                        |

---

## 2. 产线专属配置

### 2.1 API 端点配置

```typescript
// API 端点（带 sub_table 参数）
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=THF#` : '',
);

// 数据获取
const fetchProductionData = async () => {
  const data = await getProductionData('THF#');
  // ...
};
```

### 2.2 阈值配置接口

```typescript
// 阈值配置加载
const initThresholdConfigs = async () => {
  const response = await fetch(getApiUrl('threshold/config/thf'));
  // ...
};

// 阈值配置保存
const saveThresholds = async () => {
  const response = await fetch(getApiUrl('threshold/config/thf'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(thresholdConfigs.value),
  });
  // ...
};
```

---

## 3. 与其他产线的关键差异（灌充特有）

### 3.1 灌充产线特有的测试值字段

**THF# 产线（灌充）使用包装机测试值字段，而非累计重量：**

| 字段名                                  | 说明             | 类型   |
| --------------------------------------- | ---------------- | ------ |
| `包装机测试值(kg)1#` / `包装机测试值1#` | 包装机测试值 1号 | number |
| `包装机测试值(kg)2#` / `包装机测试值2#` | 包装机测试值 2号 | number |
| `包装机测试值(kg)3#` / `包装机测试值3#` | 包装机测试值 3号 | number |
| `包装机测试值(kg)4#` / `包装机测试值4#` | 包装机测试值 4号 | number |

### 3.2 统计卡片差异对比

**太空包/纸袋产线（使用累计重量）：**

```vue
<!-- 标准产线显示 -->
<div>累计重量: {{ statistics.totalWeight }} kg</div>
<div>当前批重: {{ statistics.currentBatchWeight }} kg</div>
```

**THF# 灌充产线（使用4个测试值）：**

```vue
<!-- 灌充产线特有的4个测试值显示 -->
<div class="text-xl font-bold">
  {{ statistics.testValue1 }}
  <span class="text-sm">kg</span>
</div>
<div class="text-xl font-bold">
  {{ statistics.testValue2 }}
  <span class="text-sm">kg</span>
</div>
<div class="text-xl font-bold">
  {{ statistics.testValue3 }}
  <span class="text-sm">kg</span>
</div>
<div class="text-xl font-bold">
  {{ statistics.testValue4 }}
  <span class="text-sm">kg</span>
</div>
```

### 3.3 统计数据计算差异

**灌充产线 statistics 计算的特有逻辑：**

```typescript
const statistics = computed(() => {
  // ... 设备状态计算（与其他产线相同）...

  // 灌充特有：获取包装机测试值（支持两种字段名格式）
  const testValue1 =
    latestRow?.['包装机测试值(kg)1#'] ?? latestRow?.['包装机测试值1#'] ?? '--';
  const testValue2 =
    latestRow?.['包装机测试值(kg)2#'] ?? latestRow?.['包装机测试值2#'] ?? '--';
  const testValue3 =
    latestRow?.['包装机测试值(kg)3#'] ?? latestRow?.['包装机测试值3#'] ?? '--';
  const testValue4 =
    latestRow?.['包装机测试值(kg)4#'] ?? latestRow?.['包装机测试值4#'] ?? '--';

  return {
    productionSpeed: `${formatNumber(latest?.bzzl || 0)} 件/小时`,
    deviceStatus,
    // 灌充特有：4个测试值
    testValue1:
      typeof testValue1 === 'number' ? formatNumber(testValue1) : testValue1,
    testValue2:
      typeof testValue2 === 'number' ? formatNumber(testValue2) : testValue2,
    testValue3:
      typeof testValue3 === 'number' ? formatNumber(testValue3) : testValue3,
    testValue4:
      typeof testValue4 === 'number' ? formatNumber(testValue4) : testValue4,
    deviceTemp: '36.5°C',
  };
});
```

---

## 4. 数据结构与类型定义

### 4.1 阈值配置接口

```typescript
interface ThresholdConfig {
  field: string; // 字段名
  name: string; // 字段显示名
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
  prop: string; // 字段属性名（ts/日期时间 映射为 timestamp）
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽
}
```

### 4.3 统计数据结构

```typescript
interface Statistics {
  productionSpeed: string; // 生产速度
  deviceStatus: string; // 设备状态
  testValue1: string | number; // 包装机测试值 1#
  testValue2: string | number; // 包装机测试值 2#
  testValue3: string | number; // 包装机测试值 3#
  testValue4: string | number; // 包装机测试值 4#
  deviceTemp: string; // 设备温度
}
```

### 4.4 图表数据结构

```typescript
interface ChartData {
  times: string[]; // 时间轴数据
  values: number[]; // 数值数据（合计重量）
}
```

---

## 5. 完整函数说明

### 5.1 数据获取与初始化

#### `fetchProductionData()`

获取生产线数据并动态生成表格列。

```typescript
const fetchProductionData = async () => {
  // 1. 调用 API 获取数据（带 'THF#' 参数）
  const data = await getProductionData('THF#');

  // 2. 按时间戳倒序排列
  const sortedData = data.sort((a, b) => {
    const tsA = getItemTimestamp(a);
    const tsB = getItemTimestamp(b);
    return new Date(tsB).getTime() - new Date(tsA).getTime();
  });

  // 3. 动态生成表格列
  if (sortedData.length > 0) {
    const columns = Object.keys(firstItem).map((key) => {
      // 判断是否为数值列
      const isNumeric =
        !excludedFields.includes(key) &&
        (knownNumericFields.includes(key) || typeof value === 'number');

      return {
        prop: key === 'ts' || key === '日期时间' ? 'timestamp' : key,
        label: getFieldLabel(key),
        isNumeric,
        width: key === 'ts' || key === '日期时间' ? 180 : isNumeric ? 120 : 150,
      };
    });

    // 时间戳列置顶
    columns.sort((a, b) => {
      if (a.prop === 'timestamp') return -1;
      if (b.prop === 'timestamp') return 1;
      return 0;
    });

    tableColumns.value = columns;
    await initThresholdConfigs();
  }
};
```

#### `initThresholdConfigs()`

从 API 加载阈值配置。

```typescript
const initThresholdConfigs = async () => {
  const response = await fetch(getApiUrl('threshold/config/thf'));
  if (response.ok) {
    const data = await response.json();
    thresholdConfigs.value = data.configs || [];
  }
};
```

### 5.2 数据处理与格式化

#### `getItemTimestamp(item)`

从数据项中获取时间戳（兼容 `ts` 和 `日期时间` 字段）。

```typescript
const getItemTimestamp = (item: any) => {
  return item['日期时间'] || item.ts || item.timestamp || '';
};
```

#### `formatTimestamp(value)`

时间格式化函数，支持多种输入格式。

```typescript
const formatTimestamp = (value: unknown) => {
  // 支持 Date 对象、数字时间戳、ISO 字符串等
  // 输出格式: '2024/01/15 14:30:45'
};
```

#### `formatNumber(value)`

数字格式化函数，整数直接显示，小数保留两位。

```typescript
const formatNumber = (value: any) => {
  if (value === null || value === undefined || value === '') return '--';
  const num = Number(value);
  if (isNaN(num)) return value;
  return num % 1 === 0 ? num.toString() : num.toFixed(2);
};
```

### 5.3 报警等级判断

#### `getAlarmLevel(field, value)`

根据阈值配置判断报警等级。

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
      config.criticalMax !== null &&
      num > config.criticalMax);

  if (isCritical) return 'critical';
  if (isWarning) return 'warning';
  return 'normal';
};
```

### 5.4 数据筛选（按批号）

#### `currentTableData` (Computed)

根据最新批号筛选表格数据。

```typescript
const currentTableData = computed(() => {
  if (productionData.value.length === 0) return [];

  // 获取最新批号
  const latestBatchNumber = productionData.value[0]?.批号;

  // 批号无效时显示所有数据
  if (!latestBatchNumber) {
    return productionData.value.map(formatItem);
  }

  // 只显示相同批号的数据
  const filteredData = productionData.value.filter(
    (item) => item.批号 === latestBatchNumber,
  );

  return filteredData.map(formatItem);
});
```

### 5.5 图表相关

#### `drawChart()`

绘制累计总量趋势图（使用 `合计重量(kg)` 字段）。

```typescript
const drawChart = () => {
  const chartElement = document.getElementById('cp5-cumulative-chart');
  // 使用 echarts 初始化图表
  // 配置项包含渐变线、面积填充等样式
};
```

#### `drawTrendChart()`

绘制单列趋势图。

```typescript
const drawTrendChart = () => {
  // 按批号筛选数据
  const source = productionData.value.filter(
    (item: any) => item?.批号 === latestBatchNumber,
  );

  // 限制最大数据点（200个）
  const sliced =
    sorted.length > maxPoints
      ? sorted.slice(sorted.length - maxPoints)
      : sorted;
};
```

### 5.6 历史记录查询

#### `queryHistory()`

根据日期范围和字段值查询历史数据。

```typescript
const queryHistory = async () => {
  const data = await getProductionData('THF#', 10_000);

  const filtered = data.filter((item) => {
    const itemDate = getItemTimestamp(item).split('T')[0];
    const isDateInRange =
      itemDate >= queryStartDate.value && itemDate <= queryEndDate.value;
    const isFieldMatch =
      !selectedQueryField.value ||
      !queryValue.value ||
      item[selectedQueryField.value] === queryValue.value;
    return isDateInRange && isFieldMatch;
  });

  historyResults.value = filtered;
};
```

### 5.7 导出功能

#### `exportToExcel()`

导出历史记录为 Excel（带报警颜色标记）。

```typescript
const exportToExcel = () => {
  // 生成 HTML 表格格式的 .xls 文件
  // 根据报警等级设置单元格颜色
  // critical -> 红色 (#dc2626)
  // warning -> 橙色 (#f97316)
};
```

#### `exportToPDF()`

导出历史记录为 PDF（使用 window.print）。

```typescript
const exportToPDF = () => {
  // 创建打印窗口，输出横向 A4 格式表格
  // 包含报警颜色标记
};
```

### 5.8 自动刷新与生命周期

```typescript
// 启动自动刷新（30秒间隔）
const startAutoRefresh = () => {
  refreshTimer.value = setInterval(() => {
    fetchProductionData();
  }, 30_000);
};

// 组件挂载
onMounted(async () => {
  apiDataEndpoint.value = await getFullApiUrl('api/production/data');
  fetchProductionData();
  startAutoRefresh();

  // 注册页面可见性监听器
  const handleVisibilityChange = () => {
    if (!document.hidden) {
      fetchProductionData();
    }
  };
  document.addEventListener('visibilitychange', handleVisibilityChange);
  (window as any).__visibilityHandler_THF = handleVisibilityChange;
});

// 组件卸载
onUnmounted(() => {
  stopAutoRefresh();
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  // 清理页面可见性监听器
  if ((window as any).__visibilityHandler_THF) {
    document.removeEventListener(
      'visibilitychange',
      (window as any).__visibilityHandler_THF,
    );
    delete (window as any).__visibilityHandler_THF;
  }
});
```

---

## 6. 灌充产线特殊处理逻辑

### 6.1 测试值字段的兼容性处理

THF# 产线支持两种字段名格式，确保数据兼容性：

```typescript
// 带单位格式
latestRow?.['包装机测试值(kg)1#'];
// 简洁格式
latestRow?.['包装机测试值1#'];
```

### 6.2 UI 布局差异

**统计卡片布局：**

- 标准产线：设备状态 + 累计重量 + 当前批重 + 生产速度 + 设备温度
- THF# 灌充：设备状态 + 测试值1~4（共5个卡片，设备状态单独一列）

```vue
<!-- THF# 灌充产线统计卡片（5列布局） -->
<div class="grid grid-cols-1 gap-4 md:grid-cols-3 lg:grid-cols-5">
  <div>设备状态</div>
  <div>包装机测试值 1#</div>
  <div>包装机测试值 2#</div>
  <div>包装机测试值 3#</div>
  <div>包装机测试值 4#</div>
</div>
```

### 6.3 图表数据源

虽然统计卡片显示测试值，但趋势图仍使用 `合计重量(kg)` 字段：

```typescript
const chartData = computed(() => {
  return {
    times: sortedData.map((item) => formatTimestamp(getItemTimestamp(item))),
    values: sortedData.map((item) => Number(item['合计重量(kg)']) || 0),
  };
});
```

### 6.4 批号筛选逻辑

所有产线共用相同的批号筛选逻辑，确保同一批次数据的一致性：

```typescript
// 获取最新批号作为筛选条件
const latestBatchNumber = productionData.value[0]?.批号;

// 严格相等匹配（区分 null/undefined/空字符串）
const filteredData = productionData.value.filter(
  (item) => item.批号 === latestBatchNumber,
);
```

---

## 7. 常量与配置

### 7.1 自动刷新间隔

```typescript
const REFRESH_INTERVAL = 30_000; // 30秒
```

### 7.2 设备状态超时时间

```typescript
const OFFLINE_TIMEOUT = 5; // 5分钟无数据视为离线
```

### 7.3 图表最大数据点

```typescript
const MAX_CHART_POINTS = 200; // 趋势图最多显示200个数据点
```

### 7.4 已知数值字段列表

```typescript
const knownNumericFields = [
  'mbxh',
  'bzb',
  'bzzl',
  'lzs',
  'bzzl_cumulative',
  'zbyl',
  'fcz',
  'pczsd',
  'lzscf',
  'cal_zl',
  'cal',
];
```

### 7.5 排除字段列表（非数值）

```typescript
const excludedFields = [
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

## 8. 依赖与引用

### 8.1 外部依赖

| 依赖 | 用途 |
| --- | --- |
| `echarts` | 图表绘制 |
| `element-plus` | UI 组件（ElButton, ElDialog, ElInputNumber, ElTable, ElTableColumn, ElMessage） |

### 8.2 项目内引用

```typescript
import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';
import type { ProductionData } from '#/api/production';
```

---

## 9. 注意事项

1. **告警处理**：告警功能已移至后端统一处理（每1秒检查，60秒冷却去重），前端仅显示不再创建
2. **时间戳兼容**：支持 `ts`、`日期时间`、ISO 字符串、Date 对象等多种格式
3. **字段名兼容**：测试值字段支持带单位和不带单位两种格式
4. **页面可见性**：组件使用 `__visibilityHandler_THF` 处理页面切换时的数据刷新

---

_文档生成时间: 2026-03-18_ _代码行数: 约 1,939 行_
