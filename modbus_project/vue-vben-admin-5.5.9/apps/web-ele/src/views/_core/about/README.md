# about/ - 关于页面

## 文件

`index.vue` (9行)

## 完整结构

```vue
<script lang="ts" setup>      <!-- index.vue:1-5 -->
import { About } from '@vben/common-ui';
defineOptions({ name: 'About' });
</script>

<template>                     <!-- index.vue:7-9 -->
  <About />
</template>
```

## 调试 / 修改

- **改关于页内容**：修改 `@vben/common-ui` 包中的 `About` 组件
- **本文件无可修改点**
- 路由路径：在 `router/routes` 中搜索 `About` 找到注册位置
