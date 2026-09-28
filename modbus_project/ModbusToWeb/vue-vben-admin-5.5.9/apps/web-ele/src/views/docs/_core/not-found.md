# Not Found 404 页面

## 组件信息

- **状态码**: 404
- **用途**: 页面未找到错误提示
- **源文件**: `_core/fallback/not-found.vue`

## 代码结构

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback404Demo' });
</script>

<template>
  <Fallback status="404" />
</template>
```

## 使用说明

该组件使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过传入 `status="404"` 自动渲染 404 错误页面。

## 自定义错误页面

如需自定义 404 页面，可修改以下配置：

1. **替换默认图片**: 通过 `Fallback` 组件的插槽或属性自定义
2. **自定义文案**: 传入 `title` 和 `description` 属性
3. **添加操作按钮**: 使用默认插槽添加返回首页等操作

## 路由配置建议

```typescript
{
  path: '/:pathMatch(.*)*',
  name: 'NotFound',
  component: () => import('./views/_core/fallback/not-found.vue'),
  meta: { title: '页面未找到' }
}
```

> 提示：建议将此路由配置放在路由表末尾，用于捕获所有未匹配的路径。
