<script lang="ts" setup>
/**
 * 产线详情宿主：从路由 meta 取产线参数，渲染共享 ProductionLinePage。
 * 路由由 config/production-lines.ts 的 buildLineRouteChildren 生成。
 */
import { computed, onMounted } from 'vue';
import { useRoute } from 'vue-router';

import {
  ensureProductionLinesLoaded,
  getLinePageProps,
  PRODUCTION_LINES,
  type ProductionLineConfig,
} from '#/config/production-lines';

import ProductionLinePage from './ProductionLinePage.vue';

const route = useRoute();

function resolveLine(): ProductionLineConfig | null {
  const meta = route.meta as Record<string, unknown>;
  const sub =
    (meta.subTable as string) ||
    (meta.thresholdKey as string) ||
    String(route.params.lineId || '');
  const lineName = (meta.lineName as string) || '';

  const fromList =
    PRODUCTION_LINES.find(
      (l) =>
        l.lineName === lineName ||
        l.subTable === sub ||
        l.lineId === sub ||
        (l.lineId || l.subTable || '').replace(/_/g, '-') ===
          String(route.path.split('/').pop()),
    ) || null;

  if (fromList) return fromList;

  // meta 直接带齐 props 时构造临时配置
  if (lineName || sub) {
    return {
      displayName: String(meta.title || lineName || sub),
      lineName: lineName || String(sub),
      subTable: sub || lineName,
      lineId: sub || lineName,
      group: (meta.group as string) || 'other',
      order: 0,
    };
  }
  return null;
}

const pageProps = computed(() => {
  const line = resolveLine();
  if (!line) {
    return null;
  }
  const meta = route.meta as Record<string, unknown>;
  const base = getLinePageProps(line);
  return {
    lineName: (meta.lineName as string) || base.lineName,
    thresholdKey: (meta.thresholdKey as string) || base.thresholdKey,
    title: (meta.lineTitle as string) || base.title,
    groupLabel: (meta.groupLabel as string) || base.groupLabel,
    chartId: (meta.chartId as string) || base.chartId,
  };
});

onMounted(() => {
  void ensureProductionLinesLoaded();
});
</script>

<template>
  <ProductionLinePage
    v-if="pageProps"
    :line-name="pageProps.lineName"
    :threshold-key="pageProps.thresholdKey"
    :title="pageProps.title"
    :group-label="pageProps.groupLabel"
    :chart-id="pageProps.chartId"
  />
  <div v-else class="p-6 text-muted-foreground">
    未找到产线配置（请检查路由 meta 或 /api/production/lines）
  </div>
</template>
