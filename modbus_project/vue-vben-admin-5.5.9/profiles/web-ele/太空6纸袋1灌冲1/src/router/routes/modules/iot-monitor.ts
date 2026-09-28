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
    redirect: '/production/space-pouch/cp5-1',
    children: [
      {
        name: 'SpacePouch',
        path: 'space-pouch',
        meta: {
          icon: 'lucide:box',
          title: $t('page.production.spacePouch'),
        },
        redirect: '/production/space-pouch/cp5-1',
        children: [
          {
            name: 'CP5_1',
            path: 'cp5-1',
            component: () =>
              import('#/views/production/space-pouch/cp5-1/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.cp5_1'),
            },
          },
          {
            name: 'CP5_2',
            path: 'cp5-2',
            component: () =>
              import('#/views/production/space-pouch/cp5-2/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.cp5_2'),
            },
          },
          {
            name: 'CP5_3',
            path: 'cp5-3',
            component: () =>
              import('#/views/production/space-pouch/cp5-3/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.cp5_3'),
            },
          },
          {
            name: 'CP3',
            path: 'cp3',
            component: () =>
              import('#/views/production/space-pouch/cp3/index.vue'),
            meta: {
              icon: 'lucide:database',
              title: $t('page.production.cp3'),
            },
          },
          {
            name: 'SSP1',
            path: 'ssp1',
            component: () =>
              import('#/views/production/space-pouch/ssp1/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.ssp1'),
            },
          },
          {
            name: 'SSP2',
            path: 'ssp2',
            component: () =>
              import('#/views/production/space-pouch/ssp2/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.ssp2'),
            },
          },
        ],
      },
      {
        name: 'PaperBag',
        path: 'paper-bag',
        meta: {
          icon: 'lucide:shopping-bag',
          title: $t('page.production.paperBag'),
        },
        redirect: '/production/paper-bag/pbp',
        children: [
          {
            name: 'PBP',
            path: 'pbp',
            component: () =>
              import('#/views/production/space-pouch/pbp/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.pbp'),
            },
          },
        ],
      },
      {
        name: 'Filling',
        path: 'filling',
        meta: {
          icon: 'lucide:flask-conical',
          title: $t('page.production.filling'),
        },
        redirect: '/production/filling/thf',
        children: [
          {
            name: 'THF',
            path: 'thf',
            component: () =>
              import('#/views/production/space-pouch/thf/index.vue'),
            meta: {
              icon: 'lucide:gauge-circle',
              title: $t('page.production.thf'),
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
