# Forbidden 403 页面

## 组件信息

- **状态码**: 403
- **用途**: 无权限访问提示
- **源文件**: `_core/fallback/forbidden.vue`

## 代码结构

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'Fallback403Demo' });
</script>

<template>
  <Fallback status="403" />
</template>
```

## 使用说明

该组件使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过传入 `status="403"` 自动渲染 403 无权限错误页面。

## 自定义错误页面

如需自定义 403 页面，可修改以下配置：

1. **替换默认图片**: 通过 `Fallback` 组件的插槽或属性自定义
2. **自定义文案**: 传入 `title` 和 `description` 属性
3. **添加操作按钮**: 使用默认插槽添加联系管理员等操作

## 路由配置建议

```typescript
{
  path: '/403',
  name: 'Forbidden',
  component: () => import('./views/_core/fallback/forbidden.vue'),
  meta: { title: '无权限访问', public: true }
}
```

> 提示：建议在路由守卫中检测权限，当用户无权限时自动跳转至此页面。
