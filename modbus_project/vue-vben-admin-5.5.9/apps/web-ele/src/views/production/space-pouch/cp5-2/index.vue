<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="CP5-2#"
    threshold-key="cp5_2"
    title="CP5-2#"
    group-label="太空包"
    chart-id="cp5_2-cumulative-chart"
  />
</template>
