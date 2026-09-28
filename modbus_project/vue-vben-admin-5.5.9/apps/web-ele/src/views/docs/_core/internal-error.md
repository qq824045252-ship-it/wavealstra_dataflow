# Internal Error 500 页面

## 组件信息

- **状态码**: 500
- **用途**: 服务器内部错误提示
- **源文件**: `_core/fallback/internal-error.vue`

## 代码结构

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback500Demo' });
</script>

<template>
  <Fallback status="500" />
</template>
```

## 使用说明

该组件使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过传入 `status="500"` 自动渲染 500 服务器错误页面。

## 自定义错误页面

如需自定义 500 页面，可修改以下配置：

1. **替换默认图片**: 通过 `Fallback` 组件的插槽或属性自定义
2. **自定义文案**: 传入 `title` 和 `description` 属性
3. **添加操作按钮**: 使用默认插槽添加刷新页面、返回首页等操作

## 路由配置建议

```typescript
{
  path: '/500',
  name: 'InternalError',
  component: () => import('./views/_core/fallback/internal-error.vue'),
  meta: { title: '服务器错误', public: true }
}
```

> 提示：建议在全局错误处理中捕获服务器错误时跳转至此页面。
