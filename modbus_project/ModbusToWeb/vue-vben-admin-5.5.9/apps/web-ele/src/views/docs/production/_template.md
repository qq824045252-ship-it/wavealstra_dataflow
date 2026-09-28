# 产线详情页面组件模板文档

## 1. 组件基本信息

### 1.1 概述

本文档是产线详情页面的**模板文档**，描述了所有产线详情页面的通用结构、数据结构、功能函数和配置。实际产线页面基于此模板实现，并根据具体产线特点进行调整。

### 1.2 适用产线列表

以下 8 条产线均使用此模板结构：

| 序号 | 产线名称 | 产线标识 | 文件路径                                       |
| ---- | -------- | -------- | ---------------------------------------------- |
| 1    | CP3      | CP3#     | `views/production/space-pouch/cp3/index.vue`   |
| 2    | CP5-1    | CP5-1#   | `views/production/space-pouch/cp5-1/index.vue` |
| 3    | CP5-2    | CP5-2#   | `views/production/space-pouch/cp5-2/index.vue` |
| 4    | CP5-3    | CP5-3#   | `views/production/space-pouch/cp5-3/index.vue` |
| 5    | PBP      | PBP#     | `views/production/space-pouch/pbp/index.vue`   |
| 6    | SSP1     | SSP1#    | `views/production/space-pouch/ssp1/index.vue`  |
| 7    | SSP2     | SSP2#    | `views/production/space-pouch/ssp2/index.vue`  |
| 8    | THF      | THF#     | `views/production/space-pouch/thf/index.vue`   |

### 1.3 代码规模

- **代码行数**: 约 1700-1800 行
- **Script 部分**: 约 1100-1200 行
- **Template 部分**: 约 480-500 行
- **样式部分**: 使用 scoped 样式，通常为空（依赖全局样式）

---

## 2. 目录结构

```
views/production/space-pouch/
├── cp3/
│   └── index.vue          # CP3产线详情页
├── cp5-1/
│   └── index.vue          # CP5-1产线详情页
├── cp5-2/
│   └── index.vue          # CP5-2产线详情页
├── cp5-3/
│   └── index.vue          # CP5-3产线详情页
├── pbp/
│   └── index.vue          # PBP产线详情页
├── ssp1/
│   └── index.vue          # SSP1产线详情页
├── ssp2/
│   └── index.vue          # SSP2产线详情页
├── thf/
│   └── index.vue          # THF产线详情页
└── docs/
    └── _template.md       # 本模板文档
```

---

## 3. Import 依赖

### 3.1 Vue 核心

```typescript
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
```

| 导入 | 用途 |
| --- | --- |
| `computed` | 计算属性：statistics, chartData, currentTableData, apiDataDisplay |
| `nextTick` | DOM 更新后执行图表渲染 |
| `onMounted` | 组件挂载时初始化数据、定时器、事件监听 |
| `onUnmounted` | 组件卸载时清理定时器、图表实例、事件监听 |
| `ref` | 响应式变量定义 |
| `watch` | 监听数据变化重绘图表、监听模态框打开 |

### 3.2 ECharts

```typescript
import * as echarts from 'echarts';
```

用于绘制累计总量趋势图和列趋势图。

### 3.3 Element Plus 组件

```typescript
import {
  ElButton,
  ElDialog,
  ElInputNumber,
  ElMessage,
  ElTable,
  ElTableColumn,
} from 'element-plus';
```

| 组件            | 用途                           |
| --------------- | ------------------------------ |
| `ElButton`      | 阈值模态框的关闭/确定按钮      |
| `ElDialog`      | 阈值配置模态框、列趋势图模态框 |
| `ElInputNumber` | 阈值配置的数值输入框           |
| `ElMessage`     | 操作成功/失败的消息提示        |
| `ElTable`       | 实时数据表格、阈值配置表格     |
| `ElTableColumn` | 表格列定义                     |

### 3.4 API 和配置

```typescript
import type { ProductionData } from '#/api/production';
import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';
```

| 导入                | 用途             |
| ------------------- | ---------------- |
| `ProductionData`    | 生产数据类型定义 |
| `getProductionData` | 获取生产数据 API |
| `getApiUrl`         | 获取相对 API URL |
| `getFullApiUrl`     | 获取完整 API URL |

---

## 4. 通用数据结构详解

### 4.1 ThresholdConfig（阈值配置）

```typescript
interface ThresholdConfig {
  field: string; // 字段名（数据库列名）
  name: string; // 显示名称（中文）
  warningMin?: number; // 警告下限（可选）
  warningMax?: number; // 警告上限（可选）
  criticalMin?: number; // 严重下限（可选）
  criticalMax?: number; // 严重上限（可选）
}
```

**说明**: 用于配置各字段的告警阈值，支持警告和严重两个级别。

### 4.2 ProductionData（生产数据）

```typescript
interface ProductionData {
  [key: string]: any; // 动态字段
  日期时间?: string; // 中文时间戳字段
  ts?: string; // 英文时间戳字段
  timestamp?: string; // 标准时间戳字段
  批号?: string; // 批次号
}
```

**说明**: 生产数据为动态结构，根据数据库返回的字段自动适应。常见字段包括：

| 字段                 | 说明            | 类型   |
| -------------------- | --------------- | ------ |
| `日期时间` / `ts`    | 数据时间戳      | string |
| `批号`               | 生产批次号      | string |
| `合计重量(kg)`       | 累计重量        | number |
| `合计质量(kg)`       | PBP产线累计质量 | number |
| `包装机测试值(kg)1#` | THF产线测试值1  | number |
| `包装机测试值(kg)2#` | THF产线测试值2  | number |
| `bzzl`               | 包装总量        | number |
| `bzb`                | 包装包数        | number |

### 4.3 TableColumn（表格列定义）

```typescript
interface TableColumn {
  prop: string; // 属性名
  label: string; // 显示标签
  isNumeric: boolean; // 是否为数值列
  width: number; // 列宽
}
```

---

## 5. Ref/Reactive 变量表格

### 5.1 API 相关

| 变量名            | 类型          | 初始值 | 说明         |
| ----------------- | ------------- | ------ | ------------ |
| `apiDataEndpoint` | `Ref<string>` | `''`   | API 端点 URL |

### 5.2 历史查询模态框相关

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `showHistoryModal` | `Ref<boolean>` | `false` | 是否显示历史记录模态框 |
| `queryStartDate` | `Ref<string>` | `''` | 查询开始日期 |
| `queryEndDate` | `Ref<string>` | `''` | 查询结束日期 |
| `selectedQueryField` | `Ref<string>` | `''` | 选中的查询字段 |
| `queryValue` | `Ref<string>` | `''` | 查询字段值 |
| `fieldValueOptions` | `Ref<string[]>` | `[]` | 字段可选值列表 |
| `historyResults` | `Ref<ProductionData[]>` | `[]` | 历史查询结果 |
| `hasQueried` | `Ref<boolean>` | `false` | 是否已执行查询 |
| `isMaximized` | `Ref<boolean>` | `false` | 模态框是否最大化 |
| `modalMaxHeight` | `Ref<number>` | `70` | 模态框最大高度(vh) |
| `modalWidth` | `Ref<number>` | `50` | 模态框宽度(%) |

### 5.3 加载和刷新相关

| 变量名         | 类型                          | 初始值  | 说明           |
| -------------- | ----------------------------- | ------- | -------------- |
| `loading`      | `Ref<boolean>`                | `false` | 数据加载状态   |
| `refreshTimer` | `Ref<NodeJS.Timeout \| null>` | `null`  | 自动刷新定时器 |

### 5.4 阈值配置相关

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `showThresholdModal` | `Ref<boolean>` | `false` | 是否显示阈值配置模态框 |
| `thresholdConfigs` | `Ref<ThresholdConfig[]>` | `[]` | 阈值配置列表 |

### 5.5 趋势图相关

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `showTrendModal` | `Ref<boolean>` | `false` | 是否显示趋势图模态框 |
| `trendColumn` | `Ref<{label: string, prop: string} \| null>` | `null` | 当前趋势图列 |
| `trendChartEl` | `Ref<HTMLElement \| null>` | `null` | 趋势图容器元素 |
| `trendChartInstance` | `echarts.ECharts \| null` | `null` | 趋势图实例（非响应式） |

### 5.6 表格和图表相关

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `tableColumns` | `Ref<any[]>` | `[]` | 表格列定义 |
| `productionData` | `Ref<ProductionData[]>` | `[]` | 原始生产数据 |
| `chartInstance` | `echarts.ECharts \| null` | `null` | 累计总量图表实例（非响应式） |

### 5.7 CP5-1 特有变量

| 变量名                   | 类型           | 初始值  | 说明                   |
| ------------------------ | -------------- | ------- | ---------------------- |
| `selectedQuickDate`      | `Ref<string>`  | `''`    | 当前选中的快捷日期类型 |
| `isUpdatingFromShortcut` | `Ref<boolean>` | `false` | 是否从快捷按钮更新日期 |

---

## 6. Computed 计算属性详解

### 6.1 apiDataDisplay

```typescript
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value
    ? `${apiDataEndpoint.value}?sub_table={LINE_NAME}#`
    : '',
);
```

**说明**: 显示当前产线的 API 数据源地址。

**产线差异**: `{LINE_NAME}` 根据产线不同而变化：

- CP3: `CP3`
- CP5-1: `CP5-1`
- PBP: `PBP`
- THF: `THF`
- SSP1: `SSP1`

### 6.2 trendDialogTitle

```typescript
const trendDialogTitle = computed(() => {
  if (!trendColumn.value) return '趋势图';
  return `${trendColumn.value.label} 趋势`;
});
```

**说明**: 趋势图模态框标题，显示当前列的名称。

### 6.3 statistics

```typescript
const statistics = computed(() => {
  // 返回统计数据对象
});
```

**说明**: 计算统计数据，包括设备状态、当前批次重量等。

**产线差异**:

| 产线                   | 特殊字段                            |
| ---------------------- | ----------------------------------- |
| CP3, CP5-1, SSP1, SSP2 | `currentBatchWeight` (合计重量(kg)) |
| PBP                    | `currentBatchWeight` (合计质量(kg)) |
| THF                    | `testValue1-4` (包装机测试值1#-4#)  |

**返回值示例**:

```typescript
{
  productionSpeed: '1200 件/小时',  // 包装总量
  deviceStatus: '正常运行',          // 设备状态
  currentBatchWeight: '50000',       // 当前批次重量
  deviceTemp: '36.5°C',              // 设备温度（固定值）
  // THF特有
  testValue1: '25.5',
  testValue2: '26.0',
  testValue3: '25.8',
  testValue4: '26.2',
}
```

### 6.4 chartData

```typescript
const chartData = computed(() => {
  if (productionData.value.length === 0) return { times: [], values: [] };
  // 按批号筛选并排序数据
});
```

**说明**: 计算图表所需的数据，按最新批号筛选并按时间正序排列。

**返回结构**:

```typescript
{
  times: string[],   // 时间戳数组
  values: number[]   // 累计重量数组
}
```

### 6.5 currentTableData

```typescript
const currentTableData = computed(() => {
  // 按批号筛选并格式化数据
});
```

**说明**: 计算表格显示的数据，按最新批号筛选，格式化数值和时间戳。

**处理逻辑**:

1. 获取最新记录的批号
2. 筛选相同批号的数据
3. 格式化时间戳（`日期时间`/`ts` → `timestamp`）
4. 格式化数值（保留两位小数）
5. 处理空值（显示 `--`）

---

## 7. Function 详细说明

### 7.1 数据获取类

#### fetchProductionData

```typescript
const fetchProductionData = async () => {
  // 获取生产数据，动态生成表格列，初始化阈值配置
};
```

**功能**:

1. 设置 `loading` 状态
2. 调用 `getProductionData('{LINE_NAME}#')` 获取数据
3. 按时间戳倒序排序（最新数据在前）
4. 动态生成表格列定义
5. 初始化阈值配置
6. 绘制图表

**产线差异**: `getProductionData` 的参数根据产线不同：

- CP3: `getProductionData('CP3#')`
- CP5-1: `getProductionData('CP5-1#')`
- PBP: `getProductionData('PBP#')`
- THF: `getProductionData('THF#')`
- SSP1: `getProductionData('SSP1#')`

#### startAutoRefresh

```typescript
const startAutoRefresh = () => {
  refreshTimer.value = setInterval(() => {
    fetchProductionData();
  }, 30_000); // 30秒刷新
};
```

#### stopAutoRefresh

```typescript
const stopAutoRefresh = () => {
  if (refreshTimer.value) {
    clearInterval(refreshTimer.value);
    refreshTimer.value = null;
  }
};
```

### 7.2 图表渲染类

#### drawChart

```typescript
const drawChart = () => {
  // 绘制累计总量趋势图
};
```

**功能**:

1. 获取图表容器元素（`cp5-cumulative-chart`）
2. 销毁已有图表实例
3. 初始化 ECharts 实例
4. 配置图表选项（标题、提示框、坐标轴、系列）
5. 设置图表数据
6. 添加 ResizeObserver 自适应

**图表配置**:

- 类型: 折线图
- 标题: `{LINE_NAME}# 累计总量趋势图`
- X轴: 时间（只显示时分秒）
- Y轴: 累计总量 (kg)
- 系列: 平滑曲线、面积渐变填充

#### drawTrendChart

```typescript
const drawTrendChart = () => {
  // 绘制列趋势图
};
```

**功能**:

1. 获取趋势图容器元素
2. 筛选当前批号数据
3. 限制最大数据点（200个）
4. 初始化 ECharts 实例
5. 配置简单折线图

#### openColumnTrend

```typescript
const openColumnTrend = (col: {
  isNumeric?: boolean;
  label: string;
  prop: string;
}) => {
  // 打开列趋势图模态框
};
```

**功能**:

1. 检查是否为数值列
2. 检查是否有数据
3. 设置当前趋势列
4. 打开趋势图模态框

### 7.3 阈值管理类

#### initThresholdConfigs

```typescript
const initThresholdConfigs = async () => {
  // 从API加载阈值配置
};
```

**功能**:

1. 调用 API 获取阈值配置
2. 产线差异 API 路径:
   - CP3: `threshold/config/cp3`
   - CP5-1: `threshold/config/cp5_1`
   - PBP: `threshold/config/pbp`
   - THF: `threshold/config/thf`
   - SSP1: `threshold/config/ssp1`

#### saveThresholds

```typescript
const saveThresholds = async () => {
  // 保存阈值配置到服务器
};
```

**功能**:

1. POST 阈值配置到 API
2. 显示成功/失败消息
3. 关闭模态框

#### getAlarmLevel

```typescript
const getAlarmLevel = (
  field: string,
  value: number | string,
): 'normal' | 'warning' | 'critical' => {
  // 判断告警级别
};
```

**功能**:

1. 检查数值是否为空或无效
2. 查找字段的阈值配置
3. 检查警告范围
4. 检查严重范围（优先级更高）
5. 返回告警级别

**返回值**:

- `'normal'`: 正常
- `'warning'`: 警告（橙色）
- `'critical'`: 严重（红色）

### 7.4 工具函数类

#### formatTimestamp

```typescript
const formatTimestamp = (value: unknown): string => {
  // 格式化时间戳为中文格式
};
```

**支持的格式**:

- Date 对象
- 数字（毫秒时间戳）
- ISO 8601 字符串
- 自定义格式 `yyyy-MM-dd HH:mm:ss`

**输出格式**: `2024/01/15 14:30:25`

#### formatNumber

```typescript
const formatNumber = (value: any): string => {
  // 格式化数字
};
```

**规则**:

- 空值返回 `'--'`
- 整数直接显示
- 小数保留两位

#### formatDate

```typescript
const formatDate = (date: Date): string => {
  // 格式化为 yyyy-MM-dd
};
```

#### getItemTimestamp

```typescript
const getItemTimestamp = (item: any): string => {
  return item['日期时间'] || item.ts || item.timestamp || '';
};
```

**说明**: 兼容多种时间戳字段名

#### getFieldLabel

```typescript
const getFieldLabel = (key: string): string => {
  // 直接返回原始列名
};
```

**说明**: 后端已处理 custom_name 映射，前端直接返回原值

### 7.5 历史查询类

#### selectQuickDate

```typescript
const selectQuickDate = (type: string) => {
  // 快捷日期选择
};
```

**支持的类型**:

- `'today'`: 今天
- `'yesterday'`: 昨天
- `'thisWeek'`: 本周
- `'thisMonth'`: 本月

#### toggleModalSize

```typescript
const toggleModalSize = () => {
  // 切换历史模态框大小
};
```

**规格**:

- 默认: 宽度 50%, 高度 70vh
- 最大化: 宽度 95%, 高度 90vh

#### loadFieldValueOptions

```typescript
const loadFieldValueOptions = async (field: string) => {
  // 加载字段的唯一值列表
};
```

**功能**:

1. 根据日期范围筛选数据
2. 提取字段的唯一值
3. 排序（数值升序或字符串字典序）

#### queryHistory

```typescript
const queryHistory = async () => {
  // 查询历史数据
};
```

**功能**:

1. 根据日期范围筛选
2. 根据字段和值精确匹配
3. 显示结果数量

#### exportToExcel

```typescript
const exportToExcel = () => {
  // 导出历史数据为 Excel
};
```

**说明**: 生成 HTML 表格格式的 .xls 文件，支持告警颜色

#### exportToPDF

```typescript
const exportToPDF = () => {
  // 导出历史数据为 PDF
};
```

**说明**: 打开打印窗口，用户可打印为 PDF

---

## 8. Watch 监听器

### 8.1 showThresholdModal

```typescript
watch(showThresholdModal, (val) => {
  if (val) {
    initThresholdConfigs();
  }
});
```

**说明**: 打开阈值模态框时重新加载配置

### 8.2 showHistoryModal

```typescript
watch(showHistoryModal, (val) => {
  if (val) {
    // 设置默认日期为今天
  }
});
```

**说明**: 打开历史模态框时设置默认日期

### 8.3 showTrendModal

```typescript
watch(showTrendModal, (val) => {
  if (!val && trendChartInstance) {
    trendChartInstance.dispose();
    trendChartInstance = null;
  }
});
```

**说明**: 关闭趋势图模态框时销毁图表实例

### 8.4 chartData

```typescript
watch(
  [chartData],
  () => {
    nextTick(() => {
      drawChart();
    });
  },
  { deep: true },
);
```

**说明**: 数据变化时重绘图表

### 8.5 selectedQueryField

```typescript
watch(selectedQueryField, async (newField) => {
  await loadFieldValueOptions(newField);
});
```

**说明**: 切换查询字段时加载可选值

### 8.6 queryStartDate / queryEndDate

```typescript
watch([queryStartDate, queryEndDate], async () => {
  if (selectedQueryField.value) {
    await loadFieldValueOptions(selectedQueryField.value);
  }
});
```

**说明**: 日期范围变化时重新加载字段值选项

---

## 9. 生命周期钩子

### 9.1 onMounted

```typescript
onMounted(async () => {
  // 1. 获取API端点
  apiDataEndpoint.value = await getFullApiUrl('api/production/data');

  // 2. 获取生产数据
  fetchProductionData();

  // 3. 启动自动刷新
  startAutoRefresh();

  // 4. 绘制图表
  nextTick(() => {
    drawChart();
  });

  // 5. 添加页面可见性监听
  const handleVisibilityChange = () => {
    if (!document.hidden) {
      fetchProductionData();
    }
  };
  document.addEventListener('visibilitychange', handleVisibilityChange);
  (window as any).__visibilityHandler_{LINE} = handleVisibilityChange;
});
```

**产线差异**: `__visibilityHandler_{LINE}` 的 `{LINE}` 部分：

- CP3: `ssp1`
- CP5-1: `ssp1`
- PBP: `PBP`
- THF: `THF`
- SSP1: `ssp1`

### 9.2 onUnmounted

```typescript
onUnmounted(() => {
  // 1. 停止自动刷新
  stopAutoRefresh();

  // 2. 销毁图表实例
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }

  // 3. 移除事件监听
  if ((window as any).__visibilityHandler_{LINE}) {
    document.removeEventListener(
      'visibilitychange',
      (window as any).__visibilityHandler_{LINE}
    );
    delete (window as any).__visibilityHandler_{LINE};
  }
});
```

---

## 10. Template 结构

### 10.1 页面头部

```vue
<template>
  <div class="relative p-6">
    <!-- 标题和操作按钮 -->
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-2xl font-bold">{LINE_NAME}#</h1>
      <div class="flex gap-3">
        <button @click="showThresholdModal = true">报警值设定</button>
        <button @click="showHistoryModal = true">历史记录</button>
      </div>
    </div>
  </div>
</template>
```

### 10.2 统计卡片

```vue
    <!-- 统计卡片 -->
    <div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2">
      <!-- 设备状态 -->
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground mb-2 text-sm">设备状态</div>
        <div class="text-xl font-bold" :class="statusColor">
          {{ statistics.deviceStatus }}
        </div>
      </div>
      <!-- 当前批次重量 -->
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground mb-2 text-sm">当前批次合计重量</div>
        <div class="text-xl font-bold">{{ statistics.currentBatchWeight }} kg</div>
      </div>
      <!-- THF特有：包装机测试值 -->
    </div>
```

### 10.3 数据表格区域

```vue
    <!-- 表格区域 -->
    <div class="bg-card overflow-hidden rounded-lg shadow">
      <!-- 表头 -->
      <div class="border-border bg-muted/30 flex items-center justify-between border-b p-4">
        <h2>实时数据监测 - {LINE_NAME}#</h2>
        <div>
          <span>数据来源: {{ apiDataDisplay }}</span>
          <button @click="fetchProductionData">刷新</button>
        </div>
      </div>

      <!-- 加载状态 -->
      <div v-if="loading && productionData.length === 0">正在加载...</div>

      <!-- 空状态 -->
      <div v-else-if="currentTableData.length === 0">暂无数据</div>

      <!-- 数据表格 -->
      <ElTable :data="currentTableData" border stripe height="500">
        <ElTableColumn
          v-for="col in tableColumns"
          :key="col.prop"
          :prop="col.prop"
          :label="col.label"
          :width="col.width"
          :fixed="col.prop === 'timestamp'"
        >
          <!-- 表头：趋势图按钮 -->
          <template #header>
            <div>
              <span>{{ col.label }}</span>
              <button @click.stop="openColumnTrend(col)">📈</button>
            </div>
          </template>
          <!-- 单元格：告警颜色 -->
          <template #default="scope">
            <span :class="alarmClass(col.prop, scope.row[col.prop])">
              {{ scope.row[col.prop] }}
            </span>
          </template>
        </ElTableColumn>
      </ElTable>
    </div>
```

### 10.4 阈值配置模态框

```vue
<!-- 报警值设定模态框 -->
<ElDialog v-model="showThresholdModal" title="报警值设定" width="800px">
      <div class="mb-4 text-sm text-gray-500">
        <!-- 说明文字 -->
      </div>
      <ElTable :data="thresholdConfigs" border>
        <ElTableColumn prop="name" label="字段名称" width="120" />
        <ElTableColumn label="警告告警范围">
          <ElTableColumn label="下限">
            <template #default="scope">
              <ElInputNumber v-model="scope.row.warningMin" :controls="false" />
            </template>
          </ElTableColumn>
          <ElTableColumn label="上限">
            <template #default="scope">
              <ElInputNumber v-model="scope.row.warningMax" :controls="false" />
            </template>
          </ElTableColumn>
        </ElTableColumn>
        <ElTableColumn label="严重告警范围">
          <!-- 类似警告范围 -->
        </ElTableColumn>
      </ElTable>
      <template #footer>
        <ElButton @click="showThresholdModal = false">关闭</ElButton>
        <ElButton type="primary" @click="saveThresholds">确定</ElButton>
      </template>
    </ElDialog>
```

### 10.5 趋势图模态框

```vue
<!-- 列趋势图模态框 -->
<ElDialog
  v-model="showTrendModal"
  :title="trendDialogTitle"
  width="900px"
  @opened="drawTrendChart"
>
      <div ref="trendChartEl" style="height: 420px;"></div>
      <template #footer>
        <ElButton @click="showTrendModal = false">关闭</ElButton>
      </template>
    </ElDialog>
```

### 10.6 历史记录模态框

```vue
    <!-- 历史记录模态框 -->
    <div v-if="showHistoryModal" class="fixed inset-0 z-50 bg-black/50">
      <div :style="{ width: modalWidth + '%', maxHeight: modalMaxHeight + 'vh' }">
        <!-- 模态框头部 -->
        <div>
          <h2>历史记录查询</h2>
          <button @click="toggleModalSize">最大化/还原</button>
          <button @click="showHistoryModal = false">关闭</button>
        </div>

        <!-- 查询条件 -->
        <div>
          <!-- 日期范围 -->
          <input v-model="queryStartDate" type="date" />
          <input v-model="queryEndDate" type="date" />

          <!-- 快捷选择 -->
          <button @click="selectQuickDate('today')">今天</button>
          <button @click="selectQuickDate('yesterday')">昨天</button>
          <button @click="selectQuickDate('thisWeek')">本周</button>
          <button @click="selectQuickDate('thisMonth')">本月</button>

          <!-- 字段选择 -->
          <select v-model="selectedQueryField">
            <option value="">-- 全部字段 --</option>
            <option v-for="col in tableColumns" :value="col.prop">{{ col.label }}</option>
          </select>

          <!-- 值选择 -->
          <select v-model="queryValue">
            <option v-for="opt in fieldValueOptions" :value="opt">{{ opt }}</option>
          </select>

          <!-- 操作按钮 -->
          <button @click="queryHistory">查询</button>
          <button @click="exportToExcel">导出Excel</button>
          <button @click="exportToPDF">导出PDF</button>
        </div>

        <!-- 查询结果 -->
        <table>
          <!-- 动态列 -->
        </table>
      </div>
    </div>
  </div>
</template>
```

---

## 11. ECharts 配置详解

### 11.1 累计总量趋势图配置

```typescript
const option: echarts.EChartsOption = {
  title: {
    text: '{LINE_NAME}# 累计总量趋势图',
    left: 'center',
    textStyle: { fontSize: 16, fontWeight: 'bold', color: '#333' },
  },
  tooltip: {
    trigger: 'axis',
    backgroundColor: 'rgba(255, 255, 255, 0.95)',
    borderColor: '#ccc',
    borderWidth: 1,
    formatter: (params: any) => {
      // 自定义提示框内容
    },
  },
  grid: {
    left: '2%',
    right: '2%',
    bottom: '1%',
    top: '20%',
    containLabel: true,
  },
  xAxis: {
    type: 'category',
    data: times,
    axisLabel: {
      rotate: -45,
      formatter: (value: string) => value.split(' ')[1], // 只显示时间
    },
    boundaryGap: false,
  },
  yAxis: {
    type: 'value',
    name: '累计总量 (kg)',
    axisLabel: {
      formatter: (value: number) => {
        if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
        return value.toFixed(1);
      },
    },
    splitLine: { lineStyle: { type: 'dashed' } },
  },
  series: [
    {
      name: '累计总量',
      type: 'line',
      data: values,
      smooth: true,
      lineStyle: {
        width: 3,
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: '#60a5fa' },
          { offset: 1, color: '#3b82f6' },
        ]),
      },
      areaStyle: {
        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(96, 165, 250, 0.3)' },
          { offset: 1, color: 'rgba(59, 130, 246, 0.1)' },
        ]),
      },
      symbol: 'circle',
      symbolSize: 6,
      itemStyle: {
        color: '#3b82f6',
        borderColor: '#ffffff',
        borderWidth: 2,
      },
    },
  ],
  animation: true,
  animationDuration: 1000,
  animationEasing: 'cubicOut',
};
```

### 11.2 列趋势图配置

```typescript
const option: echarts.EChartsOption = {
  title: {
    text: trendDialogTitle.value,
    left: 'center',
  },
  tooltip: { trigger: 'axis' },
  grid: { left: '3%', right: '4%', bottom: '8%', containLabel: true },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: times,
    axisLabel: { rotate: 30 },
  },
  yAxis: { type: 'value' },
  series: [
    {
      name: trendColumn.value.label,
      type: 'line',
      data: values,
      smooth: true,
      lineStyle: { width: 3, color: '#3b82f6' },
      areaStyle: { color: 'rgba(59, 130, 246, 0.12)' },
    },
  ],
};
```

---

## 12. API 调用列表

### 12.1 生产数据 API

| 方法 | 路径                  | 参数                          | 说明         |
| ---- | --------------------- | ----------------------------- | ------------ |
| GET  | `api/production/data` | `line={LINE_NAME}#`, `limit?` | 获取生产数据 |

**产线参数对照**:

- CP3: `line=CP3#`
- CP5-1: `line=CP5-1#`
- CP5-2: `line=CP5-2#`
- CP5-3: `line=CP5-3#`
- PBP: `line=PBP#`
- SSP1: `line=SSP1#`
- SSP2: `line=SSP2#`
- THF: `line=THF#`

### 12.2 阈值配置 API

| 方法 | 路径                          | 说明         |
| ---- | ----------------------------- | ------------ |
| GET  | `api/threshold/config/{line}` | 获取阈值配置 |
| POST | `api/threshold/config/{line}` | 保存阈值配置 |

**产线路径对照**: | 产线 | GET 路径 | POST 路径 | |------|----------|-----------| | CP3 | `threshold/config/cp3` | `threshold/config/cp3` | | CP5-1 | `threshold/config/cp5_1` | `threshold/config/cp5_1` | | CP5-2 | `threshold/config/cp5_2` | `threshold/config/cp5_2` | | CP5-3 | `threshold/config/cp5_3` | `threshold/config/cp5_3` | | PBP | `threshold/config/pbp` | `threshold/config/pbp` | | SSP1 | `threshold/config/ssp1` | `threshold/config/ssp1` | | SSP2 | `threshold/config/ssp2` | `threshold/config/ssp2` | | THF | `threshold/config/thf` | `threshold/config/thf` |

---

## 13. 产线差异说明

### 13.1 产线标识差异

| 产线  | 标识   | API 参数 | 阈值配置名 |
| ----- | ------ | -------- | ---------- |
| CP3   | CP3#   | CP3#     | cp3        |
| CP5-1 | CP5-1# | CP5-1#   | cp5_1      |
| CP5-2 | CP5-2# | CP5-2#   | cp5_2      |
| CP5-3 | CP5-3# | CP5-3#   | cp5_3      |
| PBP   | PBP#   | PBP#     | pbp        |
| SSP1  | SSP1#  | SSP1#    | ssp1       |
| SSP2  | SSP2#  | SSP2#    | ssp2       |
| THF   | THF#   | THF#     | thf        |

### 13.2 数据结构差异

#### CP3 / CP5-1 / CP5-2 / CP5-3 / SSP1 / SSP2

**统计数据**: 使用 `合计重量(kg)` 字段

```typescript
const latestCumulativeWeight = tableData[0]?.['合计重量(kg)'] || 0;
```

#### PBP（纸袋产线）

**统计数据**: 使用 `合计质量(kg)` 字段

```typescript
const latestCumulativeWeight =
  tableData[0]?.['合计质量(kg)'] || latest?.['合计质量(kg)'] || 0;
```

#### THF（特殊产线）

**统计数据**: 显示 4 个包装机测试值

```typescript
return {
  productionSpeed: `${formatNumber(latest?.bzzl || 0)} 件/小时`,
  deviceStatus,
  testValue1: formatNumber(latestRow?.['包装机测试值(kg)1#'] ?? '--'),
  testValue2: formatNumber(latestRow?.['包装机测试值(kg)2#'] ?? '--'),
  testValue3: formatNumber(latestRow?.['包装机测试值(kg)3#'] ?? '--'),
  testValue4: formatNumber(latestRow?.['包装机测试值(kg)4#'] ?? '--'),
  deviceTemp: '36.5°C',
};
```

**模板差异**: THF 的统计卡片区域显示 4 个测试值而非重量

### 13.3 图表数据字段差异

| 产线                                      | 图表使用字段    |
| ----------------------------------------- | --------------- |
| CP3, CP5-1, CP5-2, CP5-3, SSP1, SSP2, THF | `合计重量(kg)`  |
| PBP                                       | `hj_cumulative` |

### 13.4 CP5-1 特有功能

CP5-1 产线有两个额外变量用于处理快捷日期选择：

```typescript
const selectedQuickDate = ref<string>('');
const isUpdatingFromShortcut = ref<boolean>(false);
```

`selectQuickDate` 函数增加了状态标记逻辑：

```typescript
const selectQuickDate = (type: string) => {
  selectedQuickDate.value = type;
  isUpdatingFromShortcut.value = true;
  // ... 日期计算逻辑
  setTimeout(() => {
    isUpdatingFromShortcut.value = false;
  }, 0);
};
```

### 13.5 Visibility Handler 命名差异

| 产线  | Handler 名称                |
| ----- | --------------------------- |
| CP3   | `__visibilityHandler_ssp1`  |
| CP5-1 | `__visibilityHandler_ssp1`  |
| CP5-2 | `__visibilityHandler_cp5_2` |
| CP5-3 | `__visibilityHandler_cp5_3` |
| PBP   | `__visibilityHandler_PBP`   |
| SSP1  | `__visibilityHandler_ssp1`  |
| SSP2  | `__visibilityHandler_ssp2`  |
| THF   | `__visibilityHandler_THF`   |

---

## 14. 依赖关系图

```
┌─────────────────────────────────────────────────────────────────┐
│                     Production Line Page                         │
│                    (产线详情页面组件)                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐       │
│  │  Vue Core    │    │  Element Plus│    │   ECharts    │       │
│  │  - ref       │    │  - ElTable   │    │  - echarts   │       │
│  │  - computed  │    │  - ElDialog  │    │  - init      │       │
│  │  - watch     │    │  - ElButton  │    │  - setOption │       │
│  │  - lifecycle │    │  - ElMessage │    │  - dispose   │       │
│  └──────────────┘    └──────────────┘    └──────────────┘       │
│          │                  │                  │                 │
│          └──────────────────┼──────────────────┘                 │
│                             │                                    │
│                             ▼                                    │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                     Core Functions                        │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │  fetchProductionData()  →  getProductionData(API)        │   │
│  │  drawChart()            →  echarts.init()                │   │
│  │  initThresholdConfigs() →  fetch(API)                    │   │
│  └──────────────────────────────────────────────────────────┘   │
│                             │                                    │
│                             ▼                                    │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                     State/Data Flow                       │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │  productionData (raw)                                    │   │
│  │      ↓                                                   │   │
│  │  currentTableData (computed, filtered by batch)          │   │
│  │      ↓                                                   │   │
│  │  ElTable (display)                                       │   │
│  │      ↓                                                   │   │
│  │  chartData (computed, times/values)                      │   │
│  │      ↓                                                   │   │
│  │  drawChart() → echarts                                   │   │
│  └──────────────────────────────────────────────────────────┘   │
│                             │                                    │
│                             ▼                                    │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │                     Modal Components                      │   │
│  ├──────────────────────────────────────────────────────────┤   │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────┐  │   │
│  │  │ThresholdModal│  │ TrendModal  │  │  HistoryModal   │  │   │
│  │  │ - ElDialog  │  │ - ElDialog  │  │ - Custom Div    │  │   │
│  │  │ - ElTable   │  │ - drawTrend │  │ - Date filters  │  │   │
│  │  │ - save/load │  │ - openColumn│  │ - Export Excel  │  │   │
│  │  └─────────────┘  └─────────────┘  └─────────────────┘  │   │
│  └──────────────────────────────────────────────────────────┘   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 15. 注意事项

### 15.1 告警处理

> **重要**: 告警功能已移至后端统一处理。后端监控服务每 1 秒检查所有产线，具有 60 秒冷却去重机制。前端不再创建告警，避免与后端重复。

### 15.2 批号筛选逻辑

表格和图表数据均按**最新批号**筛选显示：

1. 获取最新一条记录的批号
2. 筛选相同批号的数据
3. 时间戳统一映射为 `timestamp` 字段

### 15.3 数值字段识别

以下字段被识别为非数值字段：

```typescript
[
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

### 15.4 设备状态判断

| 条件                                           | 状态     |
| ---------------------------------------------- | -------- |
| 数据超时 5 分钟                                | 离线     |
| `异常/无异常 === '异常'` 或 `ycwyc === '异常'` | 异常     |
| 其他                                           | 正常运行 |

---

## 16. 扩展指南

### 16.1 新增产线页面步骤

1. **创建文件**: `views/production/space-pouch/{line}/index.vue`

2. **修改产线标识**:
   - 页面标题: `<h1>{LINE_NAME}#</h1>`
   - API 参数: `getProductionData('{LINE_NAME}#')`
   - 阈值配置: `threshold/config/{config_name}`

3. **调整统计数据**:
   - 根据产线数据结构修改 `statistics` computed
   - 调整统计卡片显示内容

4. **修改图表标题**:
   - `drawChart` 中的 `title.text`: `'{LINE_NAME}# 累计总量趋势图'`

5. **更新 visibility handler**:
   - `__visibilityHandler_{LINE}`: 使用唯一名称

6. **调整 PDF 导出标题**:
   - `exportToPDF` 中的报表标题

---

**文档版本**: 1.0  
**创建日期**: 2024年  
**适用范围**: 太空包产线详情页面（CP3, CP5-1, CP5-2, CP5-3, PBP, SSP1, SSP2, THF）
