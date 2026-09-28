# performance-analysis/ - 性能分析（占位页面）

> **当前是占位页面，无实际功能。**

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 15 | 仅模板，无 `<script>` 实现 |

## 完整内容

```vue
<template>
  <div class="p-6">
    <h1 class="mb-4 text-2xl font-bold">性能分析</h1>
    <div class="bg-card rounded-lg p-6 shadow">
      <p class="text-muted-foreground mb-4">实时性能指标展示</p>
      <div class="bg-muted/30 flex h-80 items-center justify-center rounded">
        <p class="text-muted-foreground">图表加载中...</p>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup></script>

<style scoped></style>
```

## 实现建议

可参考 `system-health/index.vue` 的实现模式：

```typescript
// 1. 定义指标类型
interface PerformanceMetric { ... }

// 2. 加载数据
const metrics = ref<PerformanceMetric[]>([]);
async function loadMetrics() {
  const resp = await fetch(getApiUrl('api/metrics/performance'));
  metrics.value = await resp.json();
}

// 3. ECharts 渲染
const chartRef = ref<EchartsUIType>();
const { renderEcharts } = useEcharts(chartRef);

// 4. 模板中添加 <EchartsUI ref="chartRef" />
```

## 修改影响

无（当前页面无任何业务逻辑）。
