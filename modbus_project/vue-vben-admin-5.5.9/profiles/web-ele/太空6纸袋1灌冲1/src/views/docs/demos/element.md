# Element Plus 组件演示 - 代码索引文档

## 1. 组件基本信息

| 属性         | 值                                              |
| ------------ | ----------------------------------------------- |
| **组件名称** | Element Demo                                    |
| **文件路径** | `src/views/demos/element/index.vue`             |
| **组件类型** | 演示页面                                        |
| **代码行数** | 约 117 行                                       |
| **技术栈**   | Vue 3 + TypeScript + Element Plus + Vben Admin  |
| **描述**     | Element Plus 组件使用演示，支持多语言和主题切换 |

---

## 2. 目录结构

```
src/views/demos/element/
├── index.vue          # 主组件文件（本文档对应源码）
└── [其他子组件...]     # 如有子组件可在此扩展
```

---

## 3. Import 依赖

### 3.1 Vue 核心

```typescript
import { ref } from 'vue';
```

### 3.2 Vben Admin UI 组件

| 组件   | 来源              | 用途                             |
| ------ | ----------------- | -------------------------------- |
| `Page` | `@vben/common-ui` | 页面容器组件，提供页面标题和描述 |

### 3.3 Element Plus 组件

| 组件名           | 用途                       |
| ---------------- | -------------------------- |
| `ElButton`       | 按钮组件，演示各种样式类型 |
| `ElCard`         | 卡片容器，包裹各演示模块   |
| `ElMessage`      | 消息提示，全局轻量级反馈   |
| `ElNotification` | 通知提醒，右上角弹窗通知   |
| `ElSegmented`    | 分段控制器，选项切换       |
| `ElSpace`        | 间距组件，子元素均匀分布   |
| `ElTable`        | 表格组件，展示斑马纹效果   |

```typescript
import {
  ElButton,
  ElCard,
  ElMessage,
  ElNotification,
  ElSegmented,
  ElSpace,
  ElTable,
} from 'element-plus';
```

---

## 4. TypeScript 类型定义

### 4.1 NotificationType

```typescript
type NotificationType = 'error' | 'info' | 'success' | 'warning';
```

| 类型值      | 说明                 |
| ----------- | -------------------- |
| `'error'`   | 错误通知（红色主题） |
| `'info'`    | 信息通知（蓝色主题） |
| `'success'` | 成功通知（绿色主题） |
| `'warning'` | 警告通知（黄色主题） |

---

## 5. Ref/Reactive 变量

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `tableData` | `Array<{prop1: string, prop2: string}>` | 6 行数据 | 表格数据源 |
| `segmentedValue` | `Ref<string>` | `'Mon'` | 分段控制器当前选中值 |
| `segmentedOptions` | `string[]` | `['Mon', 'Tue', ...]` | 分段控制器选项列表 |

### 5.1 tableData 数据结构

```typescript
const tableData = [
  { prop1: '1', prop2: 'A' },
  { prop1: '2', prop2: 'B' },
  { prop1: '3', prop2: 'C' },
  { prop1: '4', prop2: 'D' },
  { prop1: '5', prop2: 'E' },
  { prop1: '6', prop2: 'F' },
];
```

### 5.2 segmentedOptions 数据结构

```typescript
const segmentedOptions = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
```

---

## 6. Function 详细说明

### 6.1 info() - 信息消息

```typescript
function info() {
  ElMessage.info('How many roads must a man walk down');
}
```

| 属性         | 值                            |
| ------------ | ----------------------------- |
| **功能**     | 显示蓝色信息提示消息          |
| **调用方式** | `ElMessage.info(message)`     |
| **默认时长** | Element Plus 默认（3000ms）   |
| **触发按钮** | Message Card 中的「信息」按钮 |

### 6.2 error() - 错误消息

```typescript
function error() {
  ElMessage.error({
    duration: 2500,
    message: 'Once upon a time you dressed so fine',
  });
}
```

| 属性           | 值                            |
| -------------- | ----------------------------- |
| **功能**       | 显示红色错误提示消息          |
| **调用方式**   | `ElMessage.error(options)`    |
| **自定义时长** | 2500ms                        |
| **触发按钮**   | Message Card 中的「错误」按钮 |

### 6.3 warning() - 警告消息

```typescript
function warning() {
  ElMessage.warning('How many roads must a man walk down');
}
```

| 属性         | 值                            |
| ------------ | ----------------------------- |
| **功能**     | 显示黄色警告提示消息          |
| **调用方式** | `ElMessage.warning(message)`  |
| **默认时长** | Element Plus 默认             |
| **触发按钮** | Message Card 中的「警告」按钮 |

### 6.4 success() - 成功消息

```typescript
function success() {
  ElMessage.success(
    'Cause you walked hand in hand With another man in my place',
  );
}
```

| 属性         | 值                            |
| ------------ | ----------------------------- |
| **功能**     | 显示绿色成功提示消息          |
| **调用方式** | `ElMessage.success(message)`  |
| **默认时长** | Element Plus 默认             |
| **触发按钮** | Message Card 中的「成功」按钮 |

### 6.5 notify(type) - 通知提醒

```typescript
function notify(type: NotificationType) {
  ElNotification({
    duration: 2500,
    message: '说点啥呢',
    type,
  });
}
```

| 属性           | 值                                 |
| -------------- | ---------------------------------- |
| **功能**       | 显示右上角通知弹窗                 |
| **参数**       | `type: NotificationType`           |
| **调用方式**   | `ElNotification(options)`          |
| **自定义时长** | 2500ms                             |
| **支持类型**   | info / error / warning / success   |
| **触发按钮**   | Notification Card 中的四个类型按钮 |

---

## 7. Template 结构

### 7.1 整体结构

```vue
<template>
  <Page description="..." title="...">
    <div class="flex flex-wrap gap-5">
      <!-- 6 个 ElCard 演示模块 -->
    </div>
  </Page>
</template>
```

### 7.2 ElCard 模块列表

| 序号 | 标题         | 组件           | 宽度类         |
| ---- | ------------ | -------------- | -------------- |
| 1    | 按钮         | ElButton       | `w-auto`       |
| 2    | Message      | ElMessage      | `w-80` (320px) |
| 3    | Notification | ElNotification | `w-80`         |
| 4    | Segmented    | ElSegmented    | `w-auto`       |
| 5    | V-Loading    | v-loading 指令 | `w-80`         |
| 6    | ElTable      | ElTable        | `w-80`         |

### 7.3 Page 组件属性

```vue
<Page
  description="支持多语言，主题功能集成切换等"
  title="Element Plus组件使用演示"
></Page>
```

| 属性          | 值                               | 说明            |
| ------------- | -------------------------------- | --------------- |
| `title`       | "Element Plus组件使用演示"       | 页面主标题      |
| `description` | "支持多语言，主题功能集成切换等" | 页面副标题/描述 |

---

## 8. 演示组件详解

### 8.1 ElButton - 按钮组件

**位置**: 第 1 个 Card

```vue
<ElSpace>
  <ElButton text>Text</ElButton>
  <ElButton>Default</ElButton>
  <ElButton type="primary">Primary</ElButton>
  <ElButton type="info">Info</ElButton>
  <ElButton type="success">Success</ElButton>
  <ElButton type="warning">Warning</ElButton>
  <ElButton type="danger">Error</ElButton>
</ElSpace>
```

| 类型      | 样式                   |
| --------- | ---------------------- |
| `text`    | 纯文本按钮             |
| `default` | 默认样式（无边框填充） |
| `primary` | 主色按钮（品牌色）     |
| `info`    | 信息按钮（灰色）       |
| `success` | 成功按钮（绿色）       |
| `warning` | 警告按钮（橙色）       |
| `danger`  | 危险按钮（红色）       |

### 8.2 ElMessage - 消息提示

**位置**: 第 2 个 Card

| 按钮类型         | 触发函数    | 消息颜色 |
| ---------------- | ----------- | -------- |
| `type="info"`    | `info()`    | 蓝色     |
| `type="danger"`  | `error()`   | 红色     |
| `type="warning"` | `warning()` | 黄色     |
| `type="success"` | `success()` | 绿色     |

### 8.3 ElNotification - 通知提醒

**位置**: 第 3 个 Card

| 按钮类型         | 调用方式            | 通知类型 |
| ---------------- | ------------------- | -------- |
| `type="info"`    | `notify('info')`    | 信息通知 |
| `type="danger"`  | `notify('error')`   | 错误通知 |
| `type="warning"` | `notify('warning')` | 警告通知 |
| `type="success"` | `notify('success')` | 成功通知 |

### 8.4 ElSegmented - 分段控制器

**位置**: 第 4 个 Card

```vue
<ElSegmented
  v-model="segmentedValue"
  :options="segmentedOptions"
  size="large"
/>
```

| 属性       | 值                 | 说明                   |
| ---------- | ------------------ | ---------------------- |
| `v-model`  | `segmentedValue`   | 双向绑定选中值         |
| `:options` | `segmentedOptions` | 选项列表（周一至周日） |
| `size`     | `large`            | 大尺寸分段器           |

### 8.5 V-Loading - 加载状态

**位置**: 第 5 个 Card

```vue
<div class="flex size-72 items-center justify-center" v-loading="true">
  一些演示的内容
</div>
```

| 属性        | 值            | 说明             |
| ----------- | ------------- | ---------------- |
| `v-loading` | `true`        | 始终显示加载状态 |
| `size-72`   | 288px x 288px | 容器固定尺寸     |

### 8.6 ElTable - 表格组件

**位置**: 第 6 个 Card

```vue
<ElTable :data="tableData" stripe>
  <ElTable.TableColumn label="测试列1" prop="prop1" />
  <ElTable.TableColumn label="测试列2" prop="prop2" />
</ElTable>
```

| 属性     | 值           | 说明                 |
| -------- | ------------ | -------------------- |
| `:data`  | `tableData`  | 表格数据源           |
| `stripe` | -            | 斑马纹样式，隔行变色 |
| `prop1`  | 列数据字段 1 | 测试列 1             |
| `prop2`  | 列数据字段 2 | 测试列 2             |

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                     element/index.vue                       │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│   ┌──────────────────┐    ┌──────────────────────────┐     │
│   │   @vben/common-ui │    │      element-plus        │     │
│   │                  │    │                          │     │
│   │   ┌─────────┐    │    │  ┌─────────┐  ┌────────┐ │     │
│   │   │  Page   │◄───┼────┼──│ ElCard  │  │ElButton│ │     │
│   │   └─────────┘    │    │  └─────────┘  └────────┘ │     │
│   └──────────────────┘    │  ┌─────────┐  ┌────────┐ │     │
│                           │  │ElMessage│  │ElNotif.│ │     │
│                           │  └─────────┘  └────────┘ │     │
│                           │  ┌─────────┐  ┌────────┐ │     │
│                           │  │ElSegment│  │ElSpace │ │     │
│                           │  └─────────┘  └────────┘ │     │
│                           │  ┌─────────┐  ┌────────┐ │     │
│                           │  │ v-loading│ │ElTable │ │     │
│                           │  └─────────┘  └────────┘ │     │
│                           └──────────────────────────┘     │
│                                                             │
│   ┌────────────────────────────────────────────────────┐   │
│   │                      Vue 3                          │   │
│   │                  ┌─────────┐                       │   │
│   │                  │   ref   │                       │   │
│   │                  └─────────┘                       │   │
│   └────────────────────────────────────────────────────┘   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 依赖层级

```
┌─────────────────────────────────────────┐
│           element/index.vue             │  ← 当前组件
├─────────────────────────────────────────┤
│      @vben/common-ui (Page)             │  ← Vben UI 层
├─────────────────────────────────────────┤
│      element-plus (多个组件)             │  ← Element Plus UI 层
├─────────────────────────────────────────┤
│      vue (ref)                          │  ← Vue 3 核心
└─────────────────────────────────────────┘
```

---

## 10. Element Plus 主题定制说明

### 10.1 主题变量

Element Plus 使用 CSS 变量进行主题定制，主要变量包括：

| 变量名               | 默认值    | 说明   |
| -------------------- | --------- | ------ |
| `--el-color-primary` | `#409EFF` | 主色调 |
| `--el-color-success` | `#67C23A` | 成功色 |
| `--el-color-warning` | `#E6A23C` | 警告色 |
| `--el-color-danger`  | `#F56C6C` | 危险色 |
| `--el-color-info`    | `#909399` | 信息色 |
| `--el-color-error`   | `#F56C6C` | 错误色 |

### 10.2 本组件使用的主题特性

| 组件           | 主题特性                             |
| -------------- | ------------------------------------ |
| ElButton       | 支持 `type` 属性切换主题色           |
| ElMessage      | 内置 info/success/warning/error 主题 |
| ElNotification | 通过 `type` 参数切换通知主题         |
| ElSegmented    | 继承主色调 `--el-color-primary`      |
| ElTable        | `stripe` 属性使用交替行背景色        |

### 10.3 Vben Admin 主题集成

本项目基于 Vben Admin 5.5.9，主题切换功能已集成：

- **深色模式**: 自动适配 Element Plus 暗黑主题
- **主题色切换**: 通过 Vben 配置中心修改主色调
- **多语言支持**: 通过 `vue-i18n` 实现国际化

### 10.4 自定义主题配置位置

```
# 全局主题配置
apps/web-ele/src/preferences.ts

# Element Plus 样式变量覆盖
apps/web-ele/src/styles/element-plus/
└── [自定义变量文件]
```

---

## 附录：代码统计

| 统计项        | 数值                |
| ------------- | ------------------- |
| 总代码行数    | 117 行              |
| Script 部分   | 56 行               |
| Template 部分 | 58 行               |
| 引入组件数    | 7 个 (Element Plus) |
| 自定义函数    | 5 个                |
| 响应式变量    | 3 个                |
| Card 模块数   | 6 个                |

---

_文档生成时间: 2026-03-18_ _对应源码: `src/views/demos/element/index.vue`_
