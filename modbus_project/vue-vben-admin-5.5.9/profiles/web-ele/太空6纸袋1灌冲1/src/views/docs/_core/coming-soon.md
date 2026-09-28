# Coming Soon 页面

## 组件信息

- **状态码**: coming-soon
- **用途**: 功能即将上线提示
- **源文件**: `_core/fallback/coming-soon.vue`

## 代码结构

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';
</script>

<template>
  <Fallback status="coming-soon" />
</template>
```

## 使用说明

该组件使用 `@vben/common-ui` 提供的 `Fallback` 组件，通过传入 `status="coming-soon"` 自动渲染"即将上线"提示页面。

## 自定义错误页面

如需自定义即将上线页面，可修改以下配置：

1. **替换默认图片**: 通过 `Fallback` 组件的插槽或属性自定义
2. **自定义文案**: 传入 `title` 和 `description` 属性
3. **添加操作按钮**: 使用默认插槽添加返回首页、订阅通知等操作

## 路由配置建议

```typescript
{
  path: '/coming-soon',
  name: 'ComingSoon',
  component: () => import('./views/_core/fallback/coming-soon.vue'),
  meta: { title: '即将上线', public: true }
}
```

> 提示：适用于新功能开发中或暂未开放的功能模块。
