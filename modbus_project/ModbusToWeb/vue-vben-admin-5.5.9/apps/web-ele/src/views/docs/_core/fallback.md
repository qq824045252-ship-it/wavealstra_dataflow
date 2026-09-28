# Fallback 错误页面组件索引

## 概述

本目录包含应用程序的错误页面（Fallback）集合，用于处理各种 HTTP 错误状态和网络异常场景。这些页面统一使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过不同的 `status` 属性来渲染对应的错误界面。

文件位置：`src/views/_core/fallback/`

---

## 文件列表与代码对比

| 文件名 | 状态码 | 用途 | 组件名 | 代码 |
| --- | --- | --- | --- | --- |
| `coming-soon.vue` | `coming-soon` | 即将上线页面 | - | 见下方 |
| `forbidden.vue` | `403` | 禁止访问 | `Fallback403Demo` | 见下方 |
| `internal-error.vue` | `500` | 服务器错误 | `Fallback500Demo` | 见下方 |
| `not-found.vue` | `404` | 页面不存在 | `Fallback404Demo` | 见下方 |
| `offline.vue` | `offline` | 离线状态 | `FallbackOfflineDemo` | 见下方 |

### 完整代码展示

#### coming-soon.vue（即将上线）

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';
</script>

<template>
  <Fallback status="coming-soon" />
</template>
```

#### forbidden.vue（403 禁止访问）

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback403Demo' });
</script>

<template>
  <Fallback status="403" />
</template>
```

#### internal-error.vue（500 服务器错误）

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback500Demo' });
</script>

<template>
  <Fallback status="500" />
</template>
```

#### not-found.vue（404 页面不存在）

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback404Demo' });
</script>

<template>
  <Fallback status="404" />
</template>
```

#### offline.vue（离线状态）

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'FallbackOfflineDemo' });
</script>

<template>
  <Fallback status="offline" />
</template>
```

---

## Fallback 组件 Props 说明

### 属性

| 属性名 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `status` | `string` | 是 | - | 错误状态类型，可选值：`404`、`403`、`500`、`offline`、`coming-soon` |
| `title` | `string` | 否 | 根据状态自动设置 | 自定义标题文字 |
| `description` | `string` | 否 | 根据状态自动设置 | 自定义描述文字 |
| `showBack` | `boolean` | 否 | `true` | 是否显示返回按钮 |
| `backText` | `string` | 否 | `"返回"` | 返回按钮文字 |

### 事件

| 事件名 | 说明               | 回调参数 |
| ------ | ------------------ | -------- |
| `back` | 点击返回按钮时触发 | -        |

---

## 状态详细说明

### 🔍 404 - 页面不存在（not-found）

| 项目         | 说明                         |
| ------------ | ---------------------------- |
| **组件名**   | `Fallback404Demo`            |
| **使用场景** | 用户访问不存在的路由或页面时 |
| **默认标题** | "404"                        |
| **默认描述** | "抱歉，您访问的页面不存在"   |
| **图标**     | 页面缺失图标                 |

**路由匹配示例：**

```typescript
{
  path: '/:pathMatch(.*)*',
  name: 'NotFound',
  component: () => import('@/views/_core/fallback/not-found.vue')
}
```

---

### 🚫 403 - 禁止访问（forbidden）

| 项目         | 说明                     |
| ------------ | ------------------------ |
| **组件名**   | `Fallback403Demo`        |
| **使用场景** | 用户无权限访问某页面时   |
| **默认标题** | "403"                    |
| **默认描述** | "抱歉，您无权访问此页面" |
| **图标**     | 禁止访问图标             |

**使用场景：**

- 未登录用户访问需要登录的页面
- 普通用户访问管理员页面
- 权限不足时的友好提示

---

### 💥 500 - 服务器错误（internal-error）

| 项目         | 说明                   |
| ------------ | ---------------------- |
| **组件名**   | `Fallback500Demo`      |
| **使用场景** | 服务器内部错误或异常时 |
| **默认标题** | "500"                  |
| **默认描述** | "抱歉，服务器出错了"   |
| **图标**     | 服务器错误图标         |

**使用场景：**

- 后端 API 返回 500 错误码
- 前端渲染异常捕获
- 系统维护期间

---

### 📡 offline - 离线状态

| 项目         | 说明                           |
| ------------ | ------------------------------ |
| **组件名**   | `FallbackOfflineDemo`          |
| **使用场景** | 网络断开或无法连接服务器时     |
| **默认标题** | "离线"                         |
| **默认描述** | "网络连接失败，请检查网络设置" |
| **图标**     | 离线/断网图标                  |

**使用场景：**

- 网络断开检测
- 服务器不可达
- PWA 离线模式

---

### 🚧 coming-soon - 即将上线

| 项目         | 说明                         |
| ------------ | ---------------------------- |
| **组件名**   | -（未定义）                  |
| **使用场景** | 功能开发中或即将上线时       |
| **默认标题** | "即将上线"                   |
| **默认描述** | "该功能正在开发中，敬请期待" |
| **图标**     | 施工中图标                   |

**使用场景：**

- 新功能预告页面
- 占位页面
- 灰度发布前的预览

---

## 路由配置建议

### 基础路由配置

```typescript
// src/router/routes.ts
import type { RouteRecordRaw } from 'vue-router';

const fallbackRoutes: RouteRecordRaw[] = [
  {
    path: '/404',
    name: 'NotFound',
    component: () => import('@/views/_core/fallback/not-found.vue'),
    meta: {
      title: '页面不存在',
      hideInMenu: true,
    },
  },
  {
    path: '/403',
    name: 'Forbidden',
    component: () => import('@/views/_core/fallback/forbidden.vue'),
    meta: {
      title: '禁止访问',
      hideInMenu: true,
    },
  },
  {
    path: '/500',
    name: 'InternalError',
    component: () => import('@/views/_core/fallback/internal-error.vue'),
    meta: {
      title: '服务器错误',
      hideInMenu: true,
    },
  },
  {
    path: '/offline',
    name: 'Offline',
    component: () => import('@/views/_core/fallback/offline.vue'),
    meta: {
      title: '离线状态',
      hideInMenu: true,
    },
  },
  {
    path: '/coming-soon',
    name: 'ComingSoon',
    component: () => import('@/views/_core/fallback/coming-soon.vue'),
    meta: {
      title: '即将上线',
      hideInMenu: true,
    },
  },
  // 404 通配符匹配，放在最后
  {
    path: '/:pathMatch(.*)*',
    redirect: '/404',
  },
];

export default fallbackRoutes;
```

### 路由守卫中的错误处理

```typescript
// src/router/guard.ts
import type { Router } from 'vue-router';

export function createPermissionGuard(router: Router) {
  router.beforeEach((to, from, next) => {
    // 检查用户权限
    const hasPermission = checkPermission(to.meta?.roles);

    if (!hasPermission) {
      // 无权限，跳转到 403
      next({ name: 'Forbidden' });
      return;
    }

    // 检查网络状态
    if (!navigator.onLine && to.name !== 'Offline') {
      next({ name: 'Offline' });
      return;
    }

    next();
  });
}
```

### 错误边界捕获

```typescript
// 全局错误处理
app.config.errorHandler = (err, vm, info) => {
  console.error('Vue Error:', err);
  // 可以在这里记录错误或跳转到 500 页面
  router.push({ name: 'InternalError' });
};
```

---

## 自定义错误页面

### 扩展新的错误状态

如果需要添加新的错误状态页面，可按照以下步骤：

1. **创建新的 Vue 组件**

```vue
<!-- src/views/_core/fallback/custom-error.vue -->
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'CustomErrorDemo' });
</script>

<template>
  <Fallback
    status="custom"
    title="自定义错误"
    description="这是自定义的错误描述"
  />
</template>
```

2. **添加路由配置**

```typescript
{
  path: '/custom-error',
  name: 'CustomError',
  component: () => import('@/views/_core/fallback/custom-error.vue'),
}
```

### 自定义样式和按钮

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';
import { useRouter } from 'vue-router';

const router = useRouter();

function handleBack() {
  // 自定义返回逻辑
  router.push('/dashboard');
}
</script>

<template>
  <Fallback
    status="404"
    title="页面找不到了"
    description="您访问的页面可能已被删除或移动"
    back-text="返回首页"
    @back="handleBack"
  />
</template>
```

---

## 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                      依赖关系图                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────┐
│  @vben/common-ui    │
│  ├─ Fallback        │◄───────────┐
│  └─ ...             │            │
└─────────────────────┘            │
         ▲                         │
         │ 导入                    │
         │                         │
    ┌────┴────────────────────┐   │
    │    Fallback 页面组件     │   │
    │  ┌────────────────────┐ │   │
    │  │ coming-soon.vue    │─┘   │
    │  │ forbidden.vue      │─────┤
    │  │ internal-error.vue │─────┤
    │  │ not-found.vue      │─────┤
    │  │ offline.vue        │─────┘
    │  └────────────────────┘
    └───────────┬───────────┘
                │
                ▼ 导入使用
    ┌───────────────────────┐
    │      路由配置          │
    │  ├─ /404              │
    │  ├─ /403              │
    │  ├─ /500              │
    │  ├─ /offline          │
    │  └─ /coming-soon      │
    └───────────────────────┘
                │
                ▼
    ┌───────────────────────┐
    │     路由守卫           │
    │  ├─ 权限检查           │
    │  ├─ 404 匹配           │
    │  └─ 网络状态检测       │
    └───────────────────────┘
```

### 模块说明

| 模块          | 路径                        | 说明                         |
| ------------- | --------------------------- | ---------------------------- |
| Fallback 组件 | `@vben/common-ui`           | 提供统一的错误页面 UI        |
| 错误页面      | `src/views/_core/fallback/` | 封装不同状态的 Fallback 页面 |
| 路由配置      | `src/router/routes.ts`      | 定义错误页面的路由规则       |
| 路由守卫      | `src/router/guard.ts`       | 权限和网络状态的拦截处理     |

---

## 总结

本目录的 fallback 页面组件具有以下特点：

1. **高度统一**：所有页面都基于 `Fallback` 组件，保持一致的 UI 风格
2. **简洁轻量**：每个组件仅 7-9 行代码，维护成本低
3. **易于扩展**：通过 `status` 属性即可快速添加新的错误状态
4. **类型安全**：使用 TypeScript，支持类型提示和检查

---

_文档生成时间：2026-03-18_ _对应版本：vben-admin 5.5.9_
