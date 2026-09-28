import type { RouteRecordRaw } from 'vue-router';

import { $t } from '#/locales';
import {
  buildLineRouteChildren,
  FALLBACK_PRODUCTION_LINES,
} from '#/config/production-lines';

/**
 * 产线详情路由：由 FALLBACK / 元数据生成，统一挂载 LinePageHost。
 * 菜单 title 使用 displayName/lineName，不再为每线写死 i18n key。
 * 历史 path（/production/space-pouch/cp5-1 等）与 slug 规则一致，书签仍可用。
 */
const lineGroups = buildLineRouteChildren(FALLBACK_PRODUCTION_LINES);

const productionChildren: RouteRecordRaw[] = lineGroups.map((g) => ({
  name: `ProdGroup_${g.path}`.replace(/[^a-zA-Z0-9_]/g, '_'),
  path: g.path,
  meta: {
    icon: g.icon,
    title: g.label,
  },
  redirect: g.redirect,
  children: g.children.map((c) => ({
    name: c.name,
    path: c.path,
    component: () =>
      import('#/views/production/_shared/LinePageHost.vue'),
    meta: {
      icon: 'lucide:gauge-circle',
      title: c.line.displayName || c.line.lineName,
      lineName: c.pageProps.lineName,
      thresholdKey: c.pageProps.thresholdKey,
      lineTitle: c.pageProps.title,
      groupLabel: c.pageProps.groupLabel,
      chartId: c.pageProps.chartId,
      subTable: c.line.subTable,
      group: c.line.group,
    },
  })),
}));

const defaultRedirect =
  lineGroups[0]?.redirect || '/production/space-pouch/cp5-1';

const routes: RouteRecordRaw[] = [
  {
    meta: {
      icon: 'lucide:factory',
      order: 1,
      title: $t('page.production.title'),
    },
    name: 'ProductionLines',
    path: '/production',
    redirect: defaultRedirect,
    children: productionChildren,
  },
  {
    meta: {
      icon: 'lucide:bar-chart-3',
      order: 2,
      title: $t('page.analytics.title'),
    },
    name: 'DataAnalysis',
    path: '/analytics',
    redirect: '/analytics/data-statistics',
    children: [
      {
        name: 'DataStatistics',
        path: 'data-statistics',
        component: () => import('#/views/analytics/data-statistics/index.vue'),
        meta: {
          icon: 'lucide:pie-chart',
          title: $t('page.analytics.dataStatistics'),
        },
      },
      {
        name: 'StatisticsExport',
        path: 'statistics-export',
        component: () =>
          import('#/views/analytics/statistics-export/index.vue'),
        meta: {
          icon: 'lucide:file-bar-chart',
          title: $t('page.analytics.statisticsExport'),
        },
      },
      // 智能分析：已去硬编码产线名，按需启用
      // {
      //   name: 'IntelligentAnalysis',
      //   path: 'intelligent-analysis',
      //   component: () =>
      //     import('#/views/analytics/intelligent-analysis/index.vue'),
      //   meta: {
      //     icon: 'lucide:brain-circuit',
      //     title: $t('page.analytics.intelligentAnalysis'),
      //   },
      // },
    ],
  },
];

export default routes;
