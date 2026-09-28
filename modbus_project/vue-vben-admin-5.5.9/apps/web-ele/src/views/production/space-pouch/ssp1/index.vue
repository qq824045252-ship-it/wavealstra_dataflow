<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="SSP1#"
    threshold-key="ssp1"
    title="SSP1#"
    group-label="太空包"
    chart-id="ssp1-cumulative-chart"
  />
</template>
