# Offline 页面

## 组件信息

- **状态码**: offline
- **用途**: 网络离线状态提示
- **源文件**: `_core/fallback/offline.vue`

## 代码结构

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';

defineOptions({ name: 'FallbackOfflineDemo' });
</script>

<template>
  <Fallback status="offline" />
</template>
```

## 使用说明

该组件使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过传入 `status="offline"` 自动渲染网络离线提示页面。

## 自定义错误页面

如需自定义离线页面，可修改以下配置：

1. **替换默认图片**: 通过 `Fallback` 组件的插槽或属性自定义
2. **自定义文案**: 传入 `title` 和 `description` 属性
3. **添加操作按钮**: 使用默认插槽添加刷新重试、检查网络等操作

## 路由配置建议

```typescript
{
  path: '/offline',
  name: 'Offline',
  component: () => import('./views/_core/fallback/offline.vue'),
  meta: { title: '网络离线', public: true }
}
```

> 提示：建议在 `navigator.onLine` 状态检测中使用，当检测到离线时显示此页面。
