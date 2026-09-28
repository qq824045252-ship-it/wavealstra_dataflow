import type { RouteRecordRaw } from 'vue-router';

import { $t } from '#/locales';

const routes: RouteRecordRaw[] = [
  {
    meta: {
      icon: 'lucide:factory',
      order: 1,
      title: $t('page.production.title'),
    },
    name: 'ProductionLines',
    path: '/production',
    redirect: '/production/space-pouch/bbpm-1',
    children: [
      {
        name: 'SpacePouch',
        path: 'space-pouch',
        meta: {
          icon: 'lucide:box',
          title: $t('page.production.spacePouch'),
        },
        redirect: '/production/space-pouch/bbpm-1',
        children: [
          {
            name: 'BBPM_1',
            path: 'bbpm-1',
            component: () =>
              import('#/views/production/space-pouch/bbpm-1/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.bbpm_1'),
            },
          },
        ],
      },
    ],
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
      // {
      //   name: 'IntelligentAnalysis',
      //   path: 'intelligent-analysis',
      //   component: () => import('#/views/analytics/intelligent-analysis/index.vue'),
      //   meta: {
      //     icon: 'lucide:brain-circuit',
      //     title: $t('page.analytics.intelligentAnalysis'),
      //   },
      // },
    ],
  },
];

export default routes;
