<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="PBP#"
    threshold-key="pbp"
    title="PBP#"
    group-label="纸袋"
    chart-id="pbp-cumulative-chart"
  />
</template>
