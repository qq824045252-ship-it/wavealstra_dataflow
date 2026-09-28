# About 页面组件文档

## 1. 组件基本信息

| 属性         | 值                                |
| ------------ | --------------------------------- |
| **组件名称** | About                             |
| **文件路径** | `src/views/_core/about/index.vue` |
| **组件类型** | 页面级组件 (Page Component)       |
| **代码行数** | 约 9 行                           |
| **复杂度**   | 极低                              |

## 2. 目录结构

```
src/views/_core/about/
└── index.vue          # 关于页面入口组件
```

## 3. Import 依赖

```typescript
import { About } from '@vben/common-ui';
```

| 依赖包            | 来源     | 说明                      |
| ----------------- | -------- | ------------------------- |
| `@vben/common-ui` | 内部包   | Vben Admin 通用 UI 组件库 |
| `About`           | 命名导出 | 通用的关于页面组件        |

## 4. defineOptions 说明

```typescript
defineOptions({ name: 'About' });
```

- **用途**: 显式定义组件名称
- **作用**:
  - 便于 Vue DevTools 调试时识别组件
  - 支持递归组件引用
  - 与组件文件名保持一致，便于代码维护

## 5. 外部 About 组件功能预期

`@vben/common-ui` 提供的 `About` 组件通常包含以下信息展示：

| 功能模块     | 预期内容                                |
| ------------ | --------------------------------------- |
| **系统信息** | 应用名称、版本号、构建时间              |
| **技术栈**   | 前端框架、UI 库、构建工具等技术依赖列表 |
| **环境信息** | Node.js 版本、运行环境等                |
| **版权信息** | 版权声明、开源协议                      |
| **链接**     | 官方文档、GitHub 仓库、反馈渠道         |

## 6. 依赖关系图

```
┌─────────────────────────────────────┐
│  src/views/_core/about/index.vue    │
│  (本组件 - 页面入口)                 │
└──────────────┬──────────────────────┘
               │
               │ import { About }
               ▼
┌─────────────────────────────────────┐
│     @vben/common-ui                 │
│     (通用 UI 组件库)                 │
│     └── About 组件                   │
└─────────────────────────────────────┘
```

## 7. 扩展建议

### 7.1 自定义关于页面内容

如需自定义关于页面，可采用以下方式：

#### 方式一：传递 Props 给 About 组件

```vue
<script lang="ts" setup>
import { About } from '@vben/common-ui';

defineOptions({ name: 'About' });

const customInfo = {
  appName: 'ModbusToWeb 管理系统',
  version: '1.0.0',
  company: 'Your Company',
  contact: 'support@example.com',
};
</script>

<template>
  <About v-bind="customInfo" />
</template>
```

#### 方式二：完全自定义布局

```vue
<script lang="ts" setup>
import { ref } from 'vue';

defineOptions({ name: 'About' });

const version = ref('1.0.0');
const buildTime = ref('2024-01-01');
</script>

<template>
  <div class="custom-about-page">
    <h1>关于系统</h1>
    <p>版本: {{ version }}</p>
    <p>构建时间: {{ buildTime }}</p>
    <!-- 自定义内容 -->
  </div>
</template>
```

#### 方式三：使用 Slots 扩展

```vue
<script lang="ts" setup>
import { About } from '@vben/common-ui';

defineOptions({ name: 'About' });
</script>

<template>
  <About>
    <template #extra>
      <!-- 自定义附加内容 -->
      <div class="custom-section">
        <h3>联系方式</h3>
        <p>电话: xxx-xxxx-xxxx</p>
        <p>邮箱: contact@example.com</p>
      </div>
    </template>
  </About>
</template>
```

### 7.2 添加路由配置

```typescript
// src/router/routes/modules/about.ts
import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw = {
  path: '/about',
  name: 'About',
  component: () => import('@/views/_core/about/index.vue'),
  meta: {
    title: '关于',
    icon: 'info-circle',
    order: 999, // 排在菜单最后
  },
};

export default routes;
```

---

> **提示**: 当前组件为极简封装，如需更多定制，建议参考 `@vben/common-ui` 中 `About` 组件的 API 文档。
