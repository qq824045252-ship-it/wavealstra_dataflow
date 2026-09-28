# AnalyticsVisitsData 组件文档

## 1. 组件基本信息

| 属性         | 说明                                                      |
| ------------ | --------------------------------------------------------- |
| **组件名称** | AnalyticsVisitsData                                       |
| **文件路径** | `src/views/dashboard/analytics/analytics-visits-data.vue` |
| **组件类型** | 展示型图表组件                                            |
| **功能描述** | 访问数据雷达图组件，展示多维度访问指标对比                |
| **代码行数** | 约 82 行                                                  |
| **数据维度** | 6 个维度（网页、移动端、Ipad、客户端、第三方、其它）      |
| **数据集**   | 双数据集对比（访问、趋势）                                |

---

## 2. 目录结构

```
src/views/dashboard/analytics/
├── analytics-visits-data.vue      # 本组件源文件
├── analytics-visits-data.md       # 本组件文档（当前文件）
├── index.vue                      # 分析页面主入口
├── analytics-trends.vue           # 趋势分析组件
├── analytics-visits.vue           # 访问量组件
└── ...                            # 其他分析组件
```

---

## 3. Import 依赖

### 3.1 类型导入

```typescript
import type { EchartsUIType } from '@vben/plugins/echarts';
```

| 导入项          | 来源                    | 用途                    |
| --------------- | ----------------------- | ----------------------- |
| `EchartsUIType` | `@vben/plugins/echarts` | ECharts UI 组件类型定义 |

### 3.2 Vue API 导入

```typescript
import { onMounted, ref } from 'vue';
```

| API         | 用途                               |
| ----------- | ---------------------------------- |
| `onMounted` | 生命周期钩子，组件挂载后初始化图表 |
| `ref`       | 创建响应式引用，绑定图表 DOM 实例  |

### 3.3 Vben ECharts 插件

```typescript
import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
```

| 导入项       | 用途                                 |
| ------------ | ------------------------------------ |
| `EchartsUI`  | Vben 封装的 ECharts UI 组件          |
| `useEcharts` | ECharts 组合式函数，提供图表渲染能力 |

---

## 4. ref/reactive 变量

### 4.1 响应式变量列表

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `chartRef` | `Ref<EchartsUIType \| undefined>` | `undefined` | ECharts 组件实例引用 |

### 4.2 变量定义代码

```typescript
const chartRef = ref<EchartsUIType>();
```

### 4.3 组合式函数返回值

| 名称            | 类型       | 说明                                |
| --------------- | ---------- | ----------------------------------- |
| `renderEcharts` | `Function` | 图表渲染函数，接收 ECharts 配置对象 |

```typescript
const { renderEcharts } = useEcharts(chartRef);
```

---

## 5. function 详细说明

### 5.1 renderEcharts

| 属性       | 说明                                        |
| ---------- | ------------------------------------------- |
| **来源**   | `useEcharts(chartRef)` 返回值               |
| **参数**   | `options: EChartsOption` - ECharts 配置对象 |
| **返回值** | `void`                                      |
| **功能**   | 根据配置对象渲染 ECharts 图表               |

**调用时机**: 在 `onMounted` 生命周期钩子中调用

```typescript
onMounted(() => {
  renderEcharts({
    // ECharts 配置对象
  });
});
```

---

## 6. 生命周期钩子

### 6.1 onMounted

| 属性         | 说明                                  |
| ------------ | ------------------------------------- |
| **触发时机** | 组件挂载完成后                        |
| **主要功能** | 初始化并渲染 ECharts 雷达图           |
| **执行内容** | 调用 `renderEcharts` 传入完整配置对象 |

**代码位置**: 第 11-77 行

```typescript
onMounted(() => {
    renderEcharts({
        legend: { ... },
        radar: { ... },
        series: [ ... ],
        tooltip: { ... },
    });
});
```

---

## 7. Template 结构

### 7.1 模板层级

```
<template>
    └── <EchartsUI ref="chartRef" />
```

### 7.2 模板说明

| 元素 | 属性 | 说明 |
| --- | --- | --- |
| `EchartsUI` | `ref="chartRef"` | Vben 封装的 ECharts 组件，绑定 ref 供组合式函数使用 |

### 7.3 模板代码

```vue
<template>
  <EchartsUI ref="chartRef" />
</template>
```

---

## 8. ECharts 配置详解

### 8.1 配置结构概览

```typescript
{
    legend: {...},      // 图例配置
    radar: {...},       // 雷达图坐标系配置
    series: [...],      // 数据系列配置
    tooltip: {...},     // 提示框配置
}
```

### 8.2 legend（图例）

| 属性     | 值                 | 说明           |
| -------- | ------------------ | -------------- |
| `bottom` | `0`                | 图例距底部距离 |
| `data`   | `['访问', '趋势']` | 图例数据项     |

```typescript
legend: {
    bottom: 0,
    data: ['访问', '趋势'],
}
```

### 8.3 radar（雷达坐标系）

| 属性          | 值              | 说明             |
| ------------- | --------------- | ---------------- |
| `indicator`   | `Array<Object>` | 6 个维度指标配置 |
| `radius`      | `'60%'`         | 雷达图半径       |
| `splitNumber` | `8`             | 分割段数         |

**维度指标明细**:

| 索引 | name   | 含义           |
| ---- | ------ | -------------- |
| 0    | 网页   | Web 端访问     |
| 1    | 移动端 | 手机 App 访问  |
| 2    | Ipad   | 平板设备访问   |
| 3    | 客户端 | PC 客户端访问  |
| 4    | 第三方 | 第三方渠道访问 |
| 5    | 其它   | 其他来源访问   |

```typescript
radar: {
    indicator: [
        { name: '网页' },
        { name: '移动端' },
        { name: 'Ipad' },
        { name: '客户端' },
        { name: '第三方' },
        { name: '其它' },
    ],
    radius: '60%',
    splitNumber: 8,
}
```

### 8.4 series（数据系列）

| 属性         | 值              | 说明                         |
| ------------ | --------------- | ---------------------------- |
| `type`       | `'radar'`       | 图表类型为雷达图             |
| `symbolSize` | `0`             | 数据点大小（0 表示不显示点） |
| `areaStyle`  | `Object`        | 区域填充样式                 |
| `itemStyle`  | `Object`        | 数据项样式                   |
| `data`       | `Array<Object>` | 两组数据对比                 |

#### 8.4.1 areaStyle（区域填充样式）

| 属性            | 值                 | 说明        |
| --------------- | ------------------ | ----------- |
| `opacity`       | `1`                | 不透明度    |
| `shadowBlur`    | `0`                | 阴影模糊度  |
| `shadowColor`   | `'rgba(0,0,0,.2)'` | 阴影颜色    |
| `shadowOffsetX` | `0`                | 阴影 X 偏移 |
| `shadowOffsetY` | `10`               | 阴影 Y 偏移 |

#### 8.4.2 itemStyle（数据项样式）

| 属性           | 值   | 说明     |
| -------------- | ---- | -------- |
| `borderRadius` | `10` | 边框圆角 |
| `borderWidth`  | `2`  | 边框宽度 |

#### 8.4.3 data（数据）

**数据集 1 - 访问**:

| 属性    | 值                         | 说明         |
| ------- | -------------------------- | ------------ |
| `name`  | `'访问'`                   | 数据系列名称 |
| `color` | `'#b6a2de'`                | 紫色系       |
| `value` | `[90, 50, 86, 40, 50, 20]` | 6 维度数值   |

**数据集 2 - 趋势**:

| 属性    | 值                         | 说明         |
| ------- | -------------------------- | ------------ |
| `name`  | `'趋势'`                   | 数据系列名称 |
| `color` | `'#5ab1ef'`                | 蓝色系       |
| `value` | `[70, 75, 70, 76, 20, 85]` | 6 维度数值   |

```typescript
series: [
  {
    areaStyle: {
      opacity: 1,
      shadowBlur: 0,
      shadowColor: 'rgba(0,0,0,.2)',
      shadowOffsetX: 0,
      shadowOffsetY: 10,
    },
    data: [
      {
        itemStyle: { color: '#b6a2de' },
        name: '访问',
        value: [90, 50, 86, 40, 50, 20],
      },
      {
        itemStyle: { color: '#5ab1ef' },
        name: '趋势',
        value: [70, 75, 70, 76, 20, 85],
      },
    ],
    itemStyle: {
      borderRadius: 10,
      borderWidth: 2,
    },
    symbolSize: 0,
    type: 'radar',
  },
];
```

### 8.5 tooltip（提示框）

| 属性 | 值   | 说明         |
| ---- | ---- | ------------ |
| 配置 | `{}` | 使用默认配置 |

```typescript
tooltip: {
}
```

### 8.6 配色方案

| 数据系列 | 颜色值    | 色值说明 |
| -------- | --------- | -------- |
| 访问     | `#b6a2de` | 淡紫色   |
| 趋势     | `#5ab1ef` | 天蓝色   |

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    analytics-visits-data.vue                 │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐   │
│  │     Vue      │    │ @vben/plugins │    │   ECharts    │   │
│  │   (Core)     │◄───│   (ECharts)   │◄───│   (Engine)   │   │
│  └──────────────┘    └──────────────┘    └──────────────┘   │
│         │                   │                                │
│    ┌────┴────┐         ┌────┴────┐                          │
│    │         │         │         │                          │
│   ref    onMounted   EchartsUI  useEcharts                   │
│                    (Component)  (Composable)                 │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 9.1 依赖说明

| 层级   | 模块                  | 作用                         |
| ------ | --------------------- | ---------------------------- |
| 框架层 | Vue 3                 | 提供响应式系统和生命周期管理 |
| 封装层 | @vben/plugins/echarts | Vben 对 ECharts 的 Vue 封装  |
| 引擎层 | ECharts               | 底层图表渲染引擎             |

---

## 10. 使用示例

### 10.1 基础使用

```vue
<template>
  <div class="dashboard-page">
    <!-- 其他组件 -->
    <AnalyticsVisitsData />
    <!-- 其他组件 -->
  </div>
</template>

<script lang="ts" setup>
import AnalyticsVisitsData from './analytics-visits-data.vue';
</script>
```

### 10.2 在分析页面中的使用

```vue
<template>
  <div class="analytics-page">
    <el-row :gutter="16">
      <el-col :span="12">
        <AnalyticsVisitsData />
      </el-col>
      <el-col :span="12">
        <AnalyticsTrends />
      </el-col>
    </el-row>
  </div>
</template>

<script lang="ts" setup>
import AnalyticsVisitsData from './analytics-visits-data.vue';
import AnalyticsTrends from './analytics-trends.vue';
</script>
```

### 10.3 样式调整示例

```vue
<template>
  <div class="chart-wrapper">
    <AnalyticsVisitsData />
  </div>
</template>

<style scoped>
.chart-wrapper {
  width: 100%;
  height: 400px;
  padding: 16px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}
</style>
```

---

## 附录

### A. 版本信息

| 项目                  | 版本 |
| --------------------- | ---- |
| Vue                   | 3.x  |
| @vben/plugins/echarts | 5.x  |
| ECharts               | 5.x  |

### B. 相关链接

- [Vue 3 文档](https://vuejs.org/)
- [ECharts 雷达图文档](https://echarts.apache.org/zh/option.html#series-radar)
- [Vben Admin 文档](https://doc.vben.pro/)
