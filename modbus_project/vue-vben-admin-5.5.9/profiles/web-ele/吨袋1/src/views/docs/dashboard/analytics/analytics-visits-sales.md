# AnalyticsVisitsSales 组件文档

## 1. 组件基本信息

| 属性         | 说明                                            |
| ------------ | ----------------------------------------------- |
| **组件名称** | AnalyticsVisitsSales                            |
| **中文名称** | 访问销售玫瑰图组件                              |
| **组件类型** | 图表展示组件                                    |
| **代码行数** | 约 46 行                                        |
| **主要功能** | 使用 ECharts 展示商业占比的玫瑰图（南丁格尔图） |
| **图表类型** | 饼图 - 玫瑰图（按半径）                         |

---

## 2. 目录结构

```
web-ele/src/views/
├── dashboard/
│   └── analytics/
│       ├── analytics-visits-sales.vue    # 源组件文件
│       └── ...                           # 其他分析组件
└── docs/
    └── dashboard/
        └── analytics/
            └── analytics-visits-sales.md # 本文档
```

---

## 3. Import 依赖

### 3.1 Vue 核心依赖

| 导入        | 来源  | 用途                     |
| ----------- | ----- | ------------------------ |
| `onMounted` | `vue` | 组件挂载后的生命周期钩子 |
| `ref`       | `vue` | 创建响应式引用           |

### 3.2 ECharts 插件依赖

| 导入            | 来源                    | 用途                 |
| --------------- | ----------------------- | -------------------- |
| `EchartsUIType` | `@vben/plugins/echarts` | ECharts 组件类型定义 |
| `EchartsUI`     | `@vben/plugins/echarts` | ECharts UI 组件      |
| `useEcharts`    | `@vben/plugins/echarts` | ECharts 组合式函数   |

### 3.3 导入代码

```typescript
import type { EchartsUIType } from '@vben/plugins/echarts';
import { onMounted, ref } from 'vue';
import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
```

---

## 4. ref/reactive 变量

| 变量名 | 类型 | 说明 |
| --- | --- | --- |
| `chartRef` | `Ref<EchartsUIType>` | ECharts 组件实例引用，用于绑定图表 DOM 元素 |

### 4.1 变量定义

```typescript
const chartRef = ref<EchartsUIType>();
```

### 4.2 useEcharts 解构

```typescript
const { renderEcharts } = useEcharts(chartRef);
```

| 属性/方法       | 类型       | 说明                    |
| --------------- | ---------- | ----------------------- |
| `renderEcharts` | `Function` | 渲染 ECharts 图表的方法 |

---

## 5. Function 详细说明

### 5.1 renderEcharts

| 属性       | 说明                                        |
| ---------- | ------------------------------------------- |
| **来源**   | `useEcharts(chartRef)` 组合式函数           |
| **参数**   | `options: EChartsOption` - ECharts 配置对象 |
| **返回值** | `void`                                      |
| **功能**   | 根据传入的配置对象渲染 ECharts 图表         |

### 5.2 animationDelay (回调函数)

| 属性       | 说明                                     |
| ---------- | ---------------------------------------- |
| **类型**   | `() => number`                           |
| **功能**   | 为每个数据项设置随机动画延迟             |
| **返回值** | `Math.random() * 400` (0-400ms 随机延迟) |
| **效果**   | 数据项依次动画出现，增强视觉层次感       |

### 5.3 sort 排序函数

| 属性     | 说明                             |
| -------- | -------------------------------- |
| **类型** | `(a, b) => number`               |
| **功能** | 按数值大小对数据进行升序排序     |
| **实现** | `(a, b) => a.value - b.value`    |
| **效果** | 玫瑰图从内到外按数值从小到大排列 |

---

## 6. 生命周期钩子

### 6.1 onMounted

| 属性         | 说明                          |
| ------------ | ----------------------------- |
| **触发时机** | 组件挂载完成后                |
| **主要功能** | 调用 `renderEcharts` 渲染图表 |
| **执行逻辑** | 配置并渲染玫瑰图              |

```typescript
onMounted(() => {
  renderEcharts({
    // ECharts 配置...
  });
});
```

---

## 7. Template 结构

### 7.1 模板代码

```vue
<template>
  <EchartsUI ref="chartRef" />
</template>
```

### 7.2 结构说明

| 元素        | 属性             | 说明                                 |
| ----------- | ---------------- | ------------------------------------ |
| `EchartsUI` | `ref="chartRef"` | ECharts 封装组件，绑定 chartRef 引用 |

### 7.3 渲染结果

- 渲染一个玫瑰图（南丁格尔图）
- 展示 4 个数据项的商业占比
- 支持鼠标悬停显示 tooltip

---

## 8. ECharts 配置详解

### 8.1 完整配置对象

```typescript
{
    series: [
        {
            type: 'pie',                    // 图表类型：饼图
            roseType: 'radius',             // 玫瑰图模式：按半径
            radius: '80%',                  // 饼图半径
            center: ['50%', '50%'],         // 饼图中心位置
            name: '商业占比',                // 系列名称
            color: [                        // 自定义颜色数组
                '#5ab1ef',                  // 蓝色
                '#b6a2de',                  // 紫色
                '#67e0e3',                  // 青色
                '#2ec7c9'                   // 蓝绿色
            ],
            data: [                         // 数据数组（已排序）
                { name: '技术支持', value: 274 },
                { name: '定制', value: 310 },
                { name: '远程', value: 400 },
                { name: '外包', value: 500 }
            ],
            animationType: 'scale',         // 动画类型：缩放
            animationEasing: 'exponentialInOut', // 缓动函数
            animationDelay: () => Math.random() * 400  // 随机延迟
        }
    ],
    tooltip: {
        trigger: 'item'                     // 触发类型：数据项
    }
}
```

### 8.2 配置项详细说明

#### Series 配置

| 配置项     | 值               | 说明                             |
| ---------- | ---------------- | -------------------------------- |
| `type`     | `'pie'`          | 图表类型为饼图                   |
| `roseType` | `'radius'`       | 玫瑰图模式，扇区半径与数值成正比 |
| `radius`   | `'80%'`          | 饼图半径为容器宽度的 80%         |
| `center`   | `['50%', '50%']` | 饼图中心位于容器中心             |
| `name`     | `'商业占比'`     | 系列名称，用于 tooltip 显示      |

#### 颜色配置

| 序号 | 颜色值    | 对应数据项 |
| ---- | --------- | ---------- |
| 1    | `#5ab1ef` | 外包       |
| 2    | `#b6a2de` | 定制       |
| 3    | `#67e0e3` | 技术支持   |
| 4    | `#2ec7c9` | 远程       |

#### 数据配置

| 数据项   | 数值 | 排序后位置 |
| -------- | ---- | ---------- |
| 外包     | 500  | 最外层     |
| 远程     | 400  | 第3层      |
| 定制     | 310  | 第2层      |
| 技术支持 | 274  | 最内层     |

#### 动画配置

| 配置项            | 值                   | 说明                   |
| ----------------- | -------------------- | ---------------------- |
| `animationType`   | `'scale'`            | 缩放动画               |
| `animationEasing` | `'exponentialInOut'` | 指数缓动（加速后减速） |
| `animationDelay`  | 随机函数             | 每个扇区延迟 0-400ms   |

#### Tooltip 配置

| 配置项    | 值       | 说明                   |
| --------- | -------- | ---------------------- |
| `trigger` | `'item'` | 鼠标悬停在数据项上触发 |

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    AnalyticsVisitsSales                      │
│                     (访问销售玫瑰图组件)                       │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐    ┌────────────────┐    ┌────────────────┐
│     Vue       │    │ @vben/plugins  │    │   ECharts      │
│  - onMounted  │    │   /echarts     │    │  (底层图表库)   │
│  - ref        │    │                │    │                │
│               │    │ - EchartsUI    │    │ - 饼图渲染      │
│               │    │ - useEcharts   │    │ - 玫瑰图算法    │
│               │    │ - EchartsUIType│    │ - 动画系统      │
└───────────────┘    └────────────────┘    └────────────────┘
```

### 依赖层级

```
AnalyticsVisitsSales.vue
    ├── Vue (响应式系统 + 生命周期)
    ├── @vben/plugins/echarts (封装层)
    │       └── EchartsUI 组件
    │       └── useEcharts Hook
    └── ECharts (底层图表库)
```

---

## 10. 使用示例

### 10.1 基础使用

```vue
<template>
  <div class="dashboard">
    <AnalyticsVisitsSales />
  </div>
</template>

<script setup>
import AnalyticsVisitsSales from './dashboard/analytics/analytics-visits-sales.vue';
</script>
```

### 10.2 在页面中使用

```vue
<template>
  <div class="analytics-page">
    <h2>商业占比分析</h2>
    <div class="chart-container">
      <AnalyticsVisitsSales />
    </div>
  </div>
</template>

<script setup lang="ts">
import AnalyticsVisitsSales from './analytics-visits-sales.vue';
</script>

<style scoped>
.chart-container {
  width: 100%;
  height: 400px;
}
</style>
```

### 10.3 预览效果

- 玫瑰图展示 4 个业务类型的占比
- 数据按数值从小到大排列（技术支持 → 定制 → 远程 → 外包）
- 悬停时显示具体数值和百分比
- 扇区依次动画出现，带有缩放效果

---

## 附录：文件信息

| 属性 | 值 |
| --- | --- |
| **源文件** | `src/views/dashboard/analytics/analytics-visits-sales.vue` |
| **文档文件** | `src/views/docs/dashboard/analytics/analytics-visits-sales.md` |
| **框架** | Vue 3 + TypeScript |
| **UI 库** | @vben/plugins/echarts |
| **创建日期** | 2026-03-18 |
