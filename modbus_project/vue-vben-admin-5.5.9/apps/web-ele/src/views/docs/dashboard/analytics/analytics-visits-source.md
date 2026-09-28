# AnalyticsVisitsSource 组件文档

## 1. 组件基本信息

| 属性         | 说明                                                      |
| ------------ | --------------------------------------------------------- |
| **组件名称** | AnalyticsVisitsSource                                     |
| **组件路径** | `@/views/dashboard/analytics/analytics-visits-source.vue` |
| **组件类型** | 图表展示组件                                              |
| **功能描述** | 访问来源环形图组件，用于展示网站流量来源分布              |
| **图表类型** | ECharts 环形图（Donut Chart）                             |
| **代码行数** | 约 65 行                                                  |

---

## 2. 目录结构

```
apps/web-ele/src/views/
├── dashboard/
│   └── analytics/
│       ├── analytics-visits-source.vue    # 访问来源环形图组件 (本组件)
│       ├── analytics-trends.vue           # 趋势分析组件
│       ├── analytics-visits.vue           # 访问量统计组件
│       └── index.vue                      # 分析页主入口
└── docs/
    └── dashboard/
        └── analytics/
            └── analytics-visits-source.md # 本文档
```

---

## 3. Import 依赖

### 3.1 外部依赖

| 依赖            | 来源                    | 用途                 |
| --------------- | ----------------------- | -------------------- |
| `ref`           | `vue`                   | 创建响应式引用       |
| `onMounted`     | `vue`                   | 组件挂载生命周期钩子 |
| `EchartsUI`     | `@vben/plugins/echarts` | ECharts Vue 组件     |
| `useEcharts`    | `@vben/plugins/echarts` | ECharts 组合式 API   |
| `EchartsUIType` | `@vben/plugins/echarts` | TypeScript 类型定义  |

### 3.2 导入代码

```typescript
import type { EchartsUIType } from '@vben/plugins/echarts';
import { onMounted, ref } from 'vue';
import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
```

---

## 4. ref/reactive 变量

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `chartRef` | `Ref<EchartsUIType \| undefined>` | `undefined` | ECharts 组件实例引用，用于绑定图表 DOM |

### 4.1 useEcharts 返回值

| 属性/方法       | 类型       | 说明                    |
| --------------- | ---------- | ----------------------- |
| `renderEcharts` | `Function` | 渲染 ECharts 图表的方法 |

---

## 5. Function 详细说明

### 5.1 renderEcharts(options)

| 属性         | 说明                                  |
| ------------ | ------------------------------------- |
| **来源**     | `useEcharts(chartRef)` 组合式函数     |
| **调用时机** | `onMounted` 生命周期钩子中            |
| **参数**     | `options`: ECharts 配置对象           |
| **功能**     | 根据配置对象初始化并渲染 ECharts 图表 |

#### 调用示例

```typescript
const { renderEcharts } = useEcharts(chartRef);

onMounted(() => {
  renderEcharts({
    // ECharts 配置项
  });
});
```

---

## 6. 生命周期钩子

| 钩子        | 说明                                              |
| ----------- | ------------------------------------------------- |
| `onMounted` | 组件挂载完成后调用，用于初始化并渲染 ECharts 图表 |

### 6.1 生命周期流程

```
组件加载 → 模板渲染 → onMounted → 调用 renderEcharts → 图表初始化完成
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

| 元素        | 属性             | 说明                                    |
| ----------- | ---------------- | --------------------------------------- |
| `EchartsUI` | `ref="chartRef"` | ECharts 图表容器组件，通过 ref 绑定实例 |

### 7.3 渲染结果

```
┌─────────────────────────────┐
│                             │
│     ┌─────────────┐         │
│     │   访问来源   │  ← 中心标签（hover时显示）
│     │   1048      │         │
│     └─────────────┘         │
│    ╱                   ╲    │
│   ╱   搜索引擎  40.1%   ╲   │  ← 环形图区域
│  │    直接访问   28.2%    │  │    内半径: 40%
│  │    邮件营销   22.2%    │  │    外半径: 65%
│   ╲   联盟广告   18.6%   ╱   │
│    ╲                   ╱    │
│     └─────────────────┘     │
│                             │
│  [图例] 搜索引擎 直接访问...  │  ← 底部图例
└─────────────────────────────┘
```

---

## 8. ECharts 配置详解

### 8.1 完整配置对象

```typescript
{
    // 图例配置
    legend: {
        bottom: '2%',      // 图例距离底部 2%
        left: 'center',    // 图例水平居中
    },

    // 提示框配置
    tooltip: {
        trigger: 'item',   // 数据项触发提示
    },

    // 数据系列配置
    series: [
        {
            type: 'pie',                    // 饼图类型
            name: '访问来源',                // 系列名称
            radius: ['40%', '65%'],         // 环形图内外半径

            // 数据项
            data: [
                { name: '搜索引擎', value: 1048 },
                { name: '直接访问', value: 735 },
                { name: '邮件营销', value: 580 },
                { name: '联盟广告', value: 484 },
            ],

            // 颜色配置
            color: ['#5ab1ef', '#b6a2de', '#67e0e3', '#2ec7c9'],

            // 标签配置
            label: {
                position: 'center',         // 标签居中显示
                show: false,                // 默认不显示
            },

            // 标签引导线
            labelLine: {
                show: false,                // 不显示引导线
            },

            // 避免标签重叠
            avoidLabelOverlap: false,

            // 高亮/强调效果
            emphasis: {
                label: {
                    show: true,             // 高亮时显示标签
                    fontSize: '12',         // 字体大小
                    fontWeight: 'bold',     // 字体加粗
                },
            },

            // 图形样式
            itemStyle: {
                borderRadius: 10,           // 圆角边框
                borderWidth: 2,             // 边框宽度
            },

            // 动画配置
            animationType: 'scale',         // 缩放动画
            animationEasing: 'exponentialInOut',  // 缓动函数
            animationDelay() {              // 随机延迟
                return Math.random() * 100;
            },
        },
    ],
}
```

### 8.2 关键配置项详解

#### 8.2.1 环形图设置

| 配置项   | 值               | 说明                             |
| -------- | ---------------- | -------------------------------- |
| `type`   | `'pie'`          | 图表类型为饼图                   |
| `radius` | `['40%', '65%']` | 内半径 40%，外半径 65%，形成环形 |

#### 8.2.2 颜色配置

| 索引 | 颜色值    | 对应数据项      |
| ---- | --------- | --------------- |
| 0    | `#5ab1ef` | 搜索引擎 (蓝色) |
| 1    | `#b6a2de` | 直接访问 (紫色) |
| 2    | `#67e0e3` | 邮件营销 (青色) |
| 3    | `#2ec7c9` | 联盟广告 (绿色) |

#### 8.2.3 中心标签效果

```typescript
// 默认隐藏中心标签
label: {
    position: 'center',
    show: false,
},

// 悬停时显示中心标签
emphasis: {
    label: {
        show: true,
        fontSize: '12',
        fontWeight: 'bold',
    },
}
```

**效果说明**：鼠标悬停在环形图上时，中心显示对应扇区的名称和数值。

#### 8.2.4 动画配置

| 配置项            | 值                    | 说明             |
| ----------------- | --------------------- | ---------------- |
| `animationType`   | `'scale'`             | 缩放动画类型     |
| `animationEasing` | `'exponentialInOut'`  | 指数缓动函数     |
| `animationDelay`  | `Math.random() * 100` | 随机延迟 0-100ms |

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    AnalyticsVisitsSource                    │
│                    (本组件: 环形图组件)                       │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐    ┌────────────────┐    ┌───────────────┐
│     Vue       │    │ @vben/plugins  │    │    ECharts    │
│   (框架)      │    │   /echarts     │    │   (图表库)    │
├───────────────┤    ├────────────────┤    ├───────────────┤
│ • ref         │    │ • EchartsUI    │    │ • Pie Chart   │
│ • onMounted   │◄──►│ • useEcharts   │◄──►│ • Animation   │
│               │    │ • EchartsUIType│    │ • Tooltip     │
└───────────────┘    └────────────────┘    └───────────────┘
        │                     │                     │
        │                     │                     │
        │                     ▼                     │
        │            ┌────────────────┐            │
        │            │  EchartsUI 组件 │            │
        │            │  (Vue 封装层)   │            │
        │            └────────────────┘            │
        │                     │                    │
        └─────────────────────┼────────────────────┘
                              ▼
                    ┌────────────────┐
                    │   浏览器 DOM   │
                    │  (图表渲染)    │
                    └────────────────┘
```

### 9.1 数据流向

```
配置对象 ──► renderEcharts() ──► EchartsUI组件 ──► ECharts实例 ──► DOM渲染
```

---

## 10. 使用示例

### 10.1 基本使用

```vue
<template>
  <div class="dashboard-page">
    <!-- 直接使用组件 -->
    <AnalyticsVisitsSource />
  </div>
</template>

<script setup lang="ts">
import AnalyticsVisitsSource from './analytics-visits-source.vue';
</script>
```

### 10.2 在分析页中组合使用

```vue
<template>
  <div class="analytics-page">
    <el-row :gutter="16">
      <el-col :span="12">
        <!-- 访问来源分布 -->
        <el-card title="访问来源">
          <AnalyticsVisitsSource />
        </el-card>
      </el-col>
      <el-col :span="12">
        <!-- 其他图表组件 -->
        <el-card title="访问趋势">
          <AnalyticsTrends />
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import AnalyticsVisitsSource from './analytics-visits-source.vue';
import AnalyticsTrends from './analytics-trends.vue';
</script>
```

### 10.3 带样式的容器使用

```vue
<template>
  <div class="chart-container">
    <h3 class="chart-title">用户访问来源分析</h3>
    <div class="chart-wrapper" style="height: 300px;">
      <AnalyticsVisitsSource />
    </div>
  </div>
</template>

<script setup lang="ts">
import AnalyticsVisitsSource from '@/views/dashboard/analytics/analytics-visits-source.vue';
</script>

<style scoped>
.chart-container {
  padding: 16px;
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.chart-title {
  margin: 0 0 16px 0;
  font-size: 16px;
  font-weight: 500;
}

.chart-wrapper {
  width: 100%;
}
</style>
```

---

## 11. 注意事项

1. **依赖要求**：需要安装 `@vben/plugins/echarts` 插件
2. **容器高度**：确保父容器有明确的高度，否则图表可能无法正常显示
3. **响应式**：图表会自动响应容器大小变化
4. **主题适配**：颜色配置固定，如需主题适配需手动修改 color 数组

---

## 12. 相关文件

| 文件路径                                             | 说明           |
| ---------------------------------------------------- | -------------- |
| `src/views/dashboard/analytics/index.vue`            | 分析页主入口   |
| `src/views/dashboard/analytics/analytics-trends.vue` | 趋势分析组件   |
| `src/views/dashboard/analytics/analytics-visits.vue` | 访问量统计组件 |
