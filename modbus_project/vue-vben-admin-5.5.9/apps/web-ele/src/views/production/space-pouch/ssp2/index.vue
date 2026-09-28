<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="SSP2#"
    threshold-key="ssp2"
    title="SSP2#"
    group-label="太空包"
    chart-id="ssp2-cumulative-chart"
  />
</template>
