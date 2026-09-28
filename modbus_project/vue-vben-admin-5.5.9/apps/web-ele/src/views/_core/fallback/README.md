# fallback/ - 错误与状态页面

> 异常状态页面（404/403/500/离线/即将上线）。**所有页面都是 `<Fallback>` 组件的薄包装**，本目录可修改内容极少。

## 通用结构

每个文件都是相同模式：

```vue
<script lang="ts" setup>
import { Fallback } from '@vben/common-ui';
defineOptions({ name: '...Demo' });
</script>

<template>
  <Fallback status="xxx" />
</template>
```

## 文件清单与关键行号

| 文件 | 行数 | 状态 | 关键行 | defineOptions name |
|------|------|------|--------|-------------------|
| `not-found.vue` | 9 | `404` | `not-found.vue:8` | `Fallback404Demo` |
| `forbidden.vue` | 9 | `403` | `forbidden.vue:8` | `Fallback403Demo` |
| `internal-error.vue` | 9 | `500` | `internal-error.vue:8` | `Fallback500Demo` |
| `offline.vue` | 9 | `offline` | `offline.vue:8` | `FallbackOfflineDemo` |
| `coming-soon.vue` | 7 | `coming-soon` | `coming-soon.vue:6` | （未设置 name） |

## 修改指南

| 任务 | 操作 |
|------|------|
| 改文案/样式 | **不要改本目录的 .vue 文件**，而是修改 `@vben/common-ui` 包中的 `Fallback` 组件 |
| 添加新错误状态 | 1) 创建新文件 2) 复制 coming-soon.vue 结构 3) 改 `status="xxx"` 4) 在 `router/routes` 注册路由 |
| 修改标题/默认行为 | 找 `@vben/common-ui` 的 Fallback 组件 props 文档 |

## 路由配置位置

```
apps/web-ele/src/router/routes/core.ts  (或类似文件，搜索 "Fallback")
```

## 调试提示

- **404 路由未触发**：检查 `router/routes` 的 `catchAll` 路由配置
- **403 不显示**：权限拦截器在 `router/guard.ts` 中（搜索 `forbidden`）
- **500 不显示**：HTTP 拦截器或全局错误处理（`utils/http.ts` 中搜索 `internal-error`）
