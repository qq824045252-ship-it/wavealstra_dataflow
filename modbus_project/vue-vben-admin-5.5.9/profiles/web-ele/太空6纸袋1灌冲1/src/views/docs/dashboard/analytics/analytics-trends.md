# AnalyticsTrends 组件文档

## 1. 组件基本信息

| 属性         | 值                                                         |
| ------------ | ---------------------------------------------------------- |
| **组件名称** | AnalyticsTrends                                            |
| **文件路径** | `src/views/dashboard/analytics/analytics-trends.vue`       |
| **功能描述** | 流量趋势折线图组件，展示双折线对比数据，带面积渐变填充效果 |
| **代码行数** | 100 行                                                     |
| **技术栈**   | Vue 3 + TypeScript + ECharts                               |
| **UI 框架**  | @vben/plugins/echarts                                      |

---

## 2. 目录结构

```
src/views/dashboard/analytics/
├── analytics-trends.vue          # 当前组件文件
├── analytics-trends.md           # 组件文档（本文件）
├── analytics-visits.vue          # 访问量统计组件
├── analytics-visits-source.vue   # 访问来源组件
├── index.vue                     # 分析页主入口
└── ...                           # 其他分析组件
```

---

## 3. Import 依赖

```typescript
// Vue 核心
import { onMounted, ref } from 'vue';

// Vben ECharts 插件
import type { EchartsUIType } from '@vben/plugins/echarts';
import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
```

### 依赖说明

| 模块            | 来源                  | 用途                              |
| --------------- | --------------------- | --------------------------------- |
| `onMounted`     | vue                   | 生命周期钩子，DOM挂载后初始化图表 |
| `ref`           | vue                   | 创建响应式引用，绑定图表DOM       |
| `EchartsUIType` | @vben/plugins/echarts | ECharts UI组件类型定义            |
| `EchartsUI`     | @vben/plugins/echarts | ECharts UI组件                    |
| `useEcharts`    | @vben/plugins/echarts | ECharts 组合式API钩子             |

---

## 4. ref/reactive 变量

### 4.1 chartRef

```typescript
const chartRef = ref<EchartsUIType>();
```

| 属性       | 说明                              |
| ---------- | --------------------------------- |
| **类型**   | `Ref<EchartsUIType \| undefined>` |
| **用途**   | 绑定 ECharts UI 组件实例的引用    |
| **初始化** | `undefined`（模板渲染后自动绑定） |

### 4.2 renderEcharts

```typescript
const { renderEcharts } = useEcharts(chartRef);
```

| 属性     | 说明                               |
| -------- | ---------------------------------- |
| **类型** | `(options: EChartsOption) => void` |
| **来源** | useEcharts 组合式函数              |
| **用途** | 渲染/更新 ECharts 图表配置         |
| **参数** | `options` - ECharts 完整配置对象   |

---

## 5. Function 详细说明

### 5.1 renderEcharts (onMounted 中调用)

**函数签名：**

```typescript
renderEcharts(options: EChartsOption): void
```

**调用位置：** `onMounted` 生命周期钩子内

**执行流程：**

```
onMounted
  └── renderEcharts({...})
        └── 初始化 ECharts 实例
        └── 应用配置选项
        └── 渲染双折线面积图
```

**配置参数说明：**

| 配置项    | 类型   | 说明                 |
| --------- | ------ | -------------------- |
| `grid`    | Object | 图表网格布局配置     |
| `series`  | Array  | 数据系列（两条折线） |
| `tooltip` | Object | 提示框配置           |
| `xAxis`   | Object | X轴配置（时间刻度）  |
| `yAxis`   | Array  | Y轴配置（数值轴）    |

---

## 6. 生命周期钩子

### 6.1 onMounted

```typescript
onMounted(() => {
  renderEcharts({
    /* ECharts 配置 */
  });
});
```

| 属性         | 说明                            |
| ------------ | ------------------------------- |
| **触发时机** | 组件挂载到 DOM 后               |
| **主要逻辑** | 调用 `renderEcharts` 初始化图表 |
| **依赖条件** | `chartRef` 已绑定到 DOM 元素    |

**执行时机图示：**

```
[组件创建] → [模板编译] → [DOM挂载] → [onMounted] → [图表初始化]
```

---

## 7. Template 结构

```vue
<template>
  <EchartsUI ref="chartRef" />
</template>
```

### 模板元素说明

| 元素 | 组件 | 属性 | 说明 |
| --- | --- | --- | --- |
| `EchartsUI` | @vben/plugins/echarts | `ref="chartRef"` | ECharts 容器组件，自动管理实例生命周期 |

### 结构层次

```
<template>
└── <EchartsUI>                    # ECharts 容器
    └── ref="chartRef"             # 组件引用绑定
```

---

## 8. ECharts 配置详解

### 8.1 完整配置对象

```typescript
{
    // ========== 网格布局 ==========
    grid: {
        bottom: 0,           // 底部间距
        containLabel: true,  // 包含标签在内的布局
        left: '1%',          // 左边距
        right: '1%',         // 右边距
        top: '2%',           // 顶部间距
    },

    // ========== 数据系列 ==========
    series: [
        // 第一条折线 - 蓝色系
        {
            areaStyle: {},   // 面积填充样式
            data: [          // 20个数据点
                111, 2000, 6000, 16000, 33333, 55555, 64000, 33333,
                18000, 36000, 70000, 42444, 23222, 13000, 8000, 4000,
                1200, 333, 222, 111,
            ],
            itemStyle: {
                color: '#5ab1ef',  // 线条颜色
            },
            smooth: true,      // 平滑曲线
            type: 'line',      // 图表类型：折线
        },
        // 第二条折线 - 绿色系
        {
            areaStyle: {},
            data: [
                33, 66, 88, 333, 3333, 6200, 20000, 3000, 1200, 13000,
                22000, 11000, 2221, 1201, 390, 198, 60, 30, 22, 11,
            ],
            itemStyle: {
                color: '#019680',
            },
            smooth: true,
            type: 'line',
        },
    ],

    // ========== 提示框 ==========
    tooltip: {
        axisPointer: {
            lineStyle: {
                color: '#019680',  // 指示线颜色
                width: 1,
            },
        },
        trigger: 'axis',  // 坐标轴触发
    },

    // ========== X轴配置 ==========
    xAxis: {
        axisTick: {
            show: false,     // 隐藏刻度线
        },
        boundaryGap: false,  // 边界不留白
        data: Array.from({ length: 18 }).map(
            (_item, index) => `${index + 6}:00`,  // 6:00 - 23:00
        ),
        splitLine: {
            lineStyle: {
                type: 'solid',
                width: 1,
            },
            show: true,
        },
        type: 'category',    // 类目轴
    },

    // ========== Y轴配置 ==========
    yAxis: [
        {
            axisTick: {
                show: false,
            },
            max: 80000,          // 最大值 80000
            splitArea: {
                show: true,      // 显示分隔区域
            },
            splitNumber: 4,      // 分割段数
            type: 'value',       // 数值轴
        },
    ],
}
```

### 8.2 配置项详细说明

#### Grid 配置

| 属性           | 值     | 说明               |
| -------------- | ------ | ------------------ |
| `bottom`       | `0`    | 网格底部间距       |
| `containLabel` | `true` | 网格包含坐标轴标签 |
| `left`         | `'1%'` | 左侧边距（百分比） |
| `right`        | `'1%'` | 右侧边距（百分比） |
| `top`          | `'2%'` | 顶部边距（百分比） |

#### Series 配置（双折线）

| 属性              | 第一条线  | 第二条线  | 说明                 |
| ----------------- | --------- | --------- | -------------------- |
| `type`            | `line`    | `line`    | 折线图               |
| `smooth`          | `true`    | `true`    | 平滑曲线             |
| `areaStyle`       | `{}`      | `{}`      | 面积填充（默认渐变） |
| `itemStyle.color` | `#5ab1ef` | `#019680` | 线条颜色             |
| `data.length`     | 20        | 20        | 数据点数量           |

#### X轴配置

| 属性             | 值                       | 说明                   |
| ---------------- | ------------------------ | ---------------------- |
| `type`           | `category`               | 类目轴                 |
| `data`           | `['6:00', ..., '23:00']` | 时间刻度（18个时间点） |
| `boundaryGap`    | `false`                  | 数据点紧贴边界         |
| `axisTick.show`  | `false`                  | 隐藏刻度线             |
| `splitLine.show` | `true`                   | 显示分隔线             |

#### Y轴配置

| 属性             | 值      | 说明           |
| ---------------- | ------- | -------------- |
| `type`           | `value` | 数值轴         |
| `max`            | `80000` | 最大值         |
| `splitNumber`    | `4`     | 分割段数       |
| `splitArea.show` | `true`  | 显示交替背景色 |
| `axisTick.show`  | `false` | 隐藏刻度线     |

#### Tooltip 配置

| 属性                          | 值        | 说明           |
| ----------------------------- | --------- | -------------- |
| `trigger`                     | `axis`    | 坐标轴触发提示 |
| `axisPointer.lineStyle.color` | `#019680` | 指示线颜色     |
| `axisPointer.lineStyle.width` | `1`       | 指示线宽度     |

### 8.3 视觉效果

```
                    流量趋势图
    80000 |                                    ╱╲
          |                              ╱╲  ╱  ╲
    60000 |                        ╱╲   ╱  ╲╱    ╲
          |                  ╱╲   ╱  ╲ ╱            ╲
    40000 |            ╱╲   ╱  ╲ ╱                      ╲
          |      ╱╲   ╱  ╲ ╱    ╲                          ╲
    20000 |╱╲   ╱  ╲ ╱    ╲                                     ╲
          |  ╲ ╱    ╲        (绿色线: 对比数据)
        0 |___╱______╲_______╲________╲________╲________╲______
          6:00      10:00      14:00      18:00      22:00

          蓝色线 (#5ab1ef): 主要数据
          绿色线 (#019680): 对比数据
```

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    AnalyticsTrends.vue                      │
│                    (流量趋势折线图组件)                      │
└──────────────────────────┬──────────────────────────────────┘
                           │
           ┌───────────────┼───────────────┐
           │               │               │
           ▼               ▼               ▼
    ┌────────────┐  ┌────────────┐  ┌─────────────────┐
    │   Vue API  │  │  @vben/    │  │   ECharts       │
    │            │  │  plugins/  │  │   (底层库)      │
    │ • onMounted│  │  echarts   │  │                 │
    │ • ref      │  │            │  │ • 折线图渲染    │
    │            │  │ • EchartsUI│  │ • 面积渐变      │
    │            │  │ • useEcharts│ │ • 平滑曲线      │
    │            │  │ • EchartsUIType│               │
    └────────────┘  └────────────┘  └─────────────────┘
```

### 数据流向

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  静态数据    │────▶│  ECharts    │────▶│  renderEcharts│───▶│  图表渲染   │
│  (series)   │     │   Options   │     │  (hook)     │     │  (DOM)      │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                                             │
                                             ▼
                                        ┌─────────────┐
                                        │  chartRef   │
                                        │  (Template) │
                                        └─────────────┘
```

---

## 10. 使用示例

### 10.1 基本使用

```vue
<script lang="ts" setup>
import AnalyticsTrends from './analytics-trends.vue';
</script>

<template>
  <div class="dashboard-container">
    <h3>流量趋势分析</h3>
    <AnalyticsTrends />
  </div>
</template>
```

### 10.2 在分析页面中使用

```vue
<script lang="ts" setup>
import AnalyticsTrends from './analytics-trends.vue';
import AnalyticsVisits from './analytics-visits.vue';
import AnalyticsVisitsSource from './analytics-visits-source.vue';
</script>

<template>
  <div class="analytics-page">
    <el-row :gutter="20">
      <el-col :span="24">
        <el-card title="流量趋势">
          <AnalyticsTrends />
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="20">
      <el-col :span="12">
        <el-card title="访问量统计">
          <AnalyticsVisits />
        </el-card>
      </el-col>
      <el-col :span="12">
        <el-card title="访问来源">
          <AnalyticsVisitsSource />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>
```

### 10.3 组件样式定制

```vue
<template>
  <div class="custom-chart-wrapper">
    <AnalyticsTrends />
  </div>
</template>

<style scoped>
.custom-chart-wrapper {
  width: 100%;
  height: 400px;
  padding: 20px;
  background: #f5f7fa;
  border-radius: 8px;
}

.custom-chart-wrapper :deep(.echarts-container) {
  border-radius: 4px;
}
</style>
```

---

## 11. 注意事项

| 项目         | 说明                                                  |
| ------------ | ----------------------------------------------------- |
| **图表尺寸** | 依赖父容器尺寸，确保父容器有明确高度                  |
| **数据静态** | 当前使用静态数据，如需动态需修改 `series.data`        |
| **主题适配** | 颜色固定为 `#5ab1ef` 和 `#019680`，主题切换需手动调整 |
| **响应式**   | ECharts 实例会自动响应窗口大小变化                    |

---

## 12. 扩展建议

1. **数据动态化**：将 `series.data` 改为 props 传入
2. **颜色主题化**：使用 CSS 变量或主题配置动态计算颜色
3. **交互增强**：添加点击事件、数据刷新等功能
4. **加载状态**：添加图表加载动画

---

_文档生成时间：2026-03-18_
_对应组件版本：vben-admin-5.5.9_
