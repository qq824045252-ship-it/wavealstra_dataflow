<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="THF#"
    threshold-key="thf"
    title="THF#"
    group-label="灌装"
    chart-id="thf-cumulative-chart"
  />
</template>
