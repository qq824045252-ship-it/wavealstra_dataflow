import type { RouteRecordRaw } from 'vue-router';

import { $t } from '#/locales';

const routes: RouteRecordRaw[] = [
  {
    meta: {
      icon: 'lucide:layout-dashboard',
      order: -1,
      title: $t('page.dashboard.title'),
    },
    name: 'Dashboard',
    path: '/dashboard',
    redirect: '/dashboard/overview',
    children: [
      {
        name: 'Overview',
        path: 'overview',
        component: () => import('#/views/dashboard/overview/index.vue'),
        meta: {
          icon: 'lucide:gauge-circle',
          title: $t('page.dashboard.overview'),
        },
      },
      {
        name: 'SystemHealth',
        path: 'system-health',
        component: () => import('#/views/dashboard/system-health/index.vue'),
        meta: {
          icon: 'lucide:heart-pulse',
          title: $t('page.dashboard.systemHealth'),
        },
      },
      {
        name: 'AlertCenter',
        path: 'alert-center',
        component: () => import('#/views/dashboard/alert-center/index.vue'),
        meta: {
          icon: 'lucide:bell',
          title: $t('page.dashboard.alertCenter'),
        },
      },
    ],
  },
];

export default routes;
