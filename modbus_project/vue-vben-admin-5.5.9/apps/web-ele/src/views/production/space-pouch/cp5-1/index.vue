<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="CP5-1#"
    threshold-key="cp5_1"
    title="CP5-1#"
    group-label="太空包"
    chart-id="cp5_1-cumulative-chart"
  />
</template>
