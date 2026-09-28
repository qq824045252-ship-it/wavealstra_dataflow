# 基础表单演示 (form/basic.vue) - 代码索引文档

## 1. 组件基本信息

| 属性         | 说明                                     |
| ------------ | ---------------------------------------- |
| **文件路径** | `src/views/demos/form/basic.vue`         |
| **代码行数** | 约 191 行                                |
| **功能描述** | 基础表单演示，展示多种表单组件的使用方式 |
| **使用方式** | 在抽屉(Drawer)中展示表单                 |
| **表单布局** | horizontal（水平布局）                   |
| **验证方式** | zod schema 验证                          |

---

## 2. 目录结构

```
src/views/demos/form/
├── basic.vue          # 本组件 - 基础表单演示
└── ...                # 其他表单演示组件
```

---

## 3. Import 依赖

```typescript
// Vben Admin 组件
import { Page, useVbenDrawer } from '@vben/common-ui';

// Element Plus 组件
import {
  ElButton,
  ElCard,
  ElCheckbox,
  ElCheckboxGroup,
  ElDatePicker,
  ElInput,
  ElInputNumber,
  ElMessage,
  ElRadio,
  ElRadioButton,
  ElRadioGroup,
  ElSelect,
} from 'element-plus';

// Vben Admin Form Hook
import { useVbenForm } from '#/adapter/form';

// API 接口
import { getAllMenusApi } from '#/api';
```

### 依赖说明

| 依赖             | 来源              | 用途             |
| ---------------- | ----------------- | ---------------- |
| `Page`           | `@vben/common-ui` | 页面容器组件     |
| `useVbenDrawer`  | `@vben/common-ui` | 抽屉组件 Hook    |
| `useVbenForm`    | `#/adapter/form`  | 表单配置 Hook    |
| `getAllMenusApi` | `#/api`           | 获取菜单数据 API |

---

## 4. Ref/Reactive 变量

### 4.1 Form 相关

| 变量      | 类型      | 说明                        |
| --------- | --------- | --------------------------- |
| `Form`    | Component | 表单组件引用                |
| `formApi` | FormApi   | 表单 API 实例，用于操作表单 |

### 4.2 Drawer 相关

| 变量        | 类型      | 说明                        |
| ----------- | --------- | --------------------------- |
| `Drawer`    | Component | 抽屉组件引用                |
| `drawerApi` | DrawerApi | 抽屉 API 实例，用于控制抽屉 |

### 4.3 初始化代码

```typescript
// 表单初始化
const [Form, formApi] = useVbenForm({
  // ... 配置项
});

// 抽屉初始化
const [Drawer, drawerApi] = useVbenDrawer({
  onConfirm: handleSubmit,
  onOpenChange: (isOpen) => {
    if (isOpen) {
      // 抽屉打开时的逻辑
    }
  },
});
```

---

## 5. useVbenForm 配置详解

### 5.1 基础配置

```typescript
{
  handleSubmit: (values) => {
    // 表单提交处理
    ElMessage.success(`提交成功: ${JSON.stringify(values)}`);
  },
  schema: [
    // ... 15个字段配置
  ],
}
```

### 5.2 Schema 字段详细配置

#### 字段 1: 图标选择器 (IconPicker)

| 属性                         | 值             | 说明     |
| ---------------------------- | -------------- | -------- |
| `fieldName`                  | `icon`         | 字段名   |
| `label`                      | `图标选择器`   | 标签文本 |
| `component`                  | `IconPicker`   | 组件类型 |
| `componentProps.placeholder` | `点击选择图标` | 占位符   |

#### 字段 2: API 选择器 (ApiSelect)

| 属性                        | 值               | 说明         |
| --------------------------- | ---------------- | ------------ |
| `fieldName`                 | `apiSelect`      | 字段名       |
| `label`                     | `API选择器`      | 标签文本     |
| `component`                 | `ApiSelect`      | 组件类型     |
| `componentProps.api`        | `getAllMenusApi` | 数据获取 API |
| `componentProps.afterFetch` | Function         | 数据转换函数 |
| `componentProps.labelField` | `name`           | 显示字段     |
| `componentProps.valueField` | `path`           | 值字段       |

```typescript
afterFetch: (data) => {
  return data.map((item: any) => ({
    label: item.name,
    value: item.path,
  }));
};
```

#### 字段 3: API 树选择器 (ApiTreeSelect)

| 属性                           | 值               | 说明         |
| ------------------------------ | ---------------- | ------------ |
| `fieldName`                    | `apiTreeSelect`  | 字段名       |
| `label`                        | `API树选择器`    | 标签文本     |
| `component`                    | `ApiTreeSelect`  | 组件类型     |
| `componentProps.api`           | `getAllMenusApi` | 数据获取 API |
| `componentProps.childrenField` | `children`       | 子节点字段   |
| `componentProps.labelField`    | `name`           | 显示字段     |
| `componentProps.valueField`    | `id`             | 值字段       |

#### 字段 4: 输入框 (Input)

| 属性        | 值       | 说明     |
| ----------- | -------- | -------- |
| `fieldName` | `input`  | 字段名   |
| `label`     | `输入框` | 标签文本 |
| `component` | `Input`  | 组件类型 |

#### 字段 5: 数字输入框 (InputNumber)

| 属性        | 值            | 说明     |
| ----------- | ------------- | -------- |
| `fieldName` | `inputNumber` | 字段名   |
| `label`     | `数字输入框`  | 标签文本 |
| `component` | `InputNumber` | 组件类型 |

#### 字段 6: 单选框组 (RadioGroup)

| 属性                     | 值           | 说明     |
| ------------------------ | ------------ | -------- |
| `fieldName`              | `radioGroup` | 字段名   |
| `label`                  | `单选框组`   | 标签文本 |
| `component`              | `RadioGroup` | 组件类型 |
| `componentProps.options` | Array        | 选项列表 |

```typescript
options: [
  { label: '选项1', value: '1' },
  { label: '选项2', value: '2' },
];
```

#### 字段 7: 单选按钮组 (RadioButton)

| 属性                     | 值            | 说明     |
| ------------------------ | ------------- | -------- |
| `fieldName`              | `radioButton` | 字段名   |
| `label`                  | `单选按钮组`  | 标签文本 |
| `component`              | `RadioButton` | 组件类型 |
| `componentProps.options` | Array         | 选项列表 |

#### 字段 8: 复选框组 (CheckboxGroup)

| 属性                     | 值              | 说明     |
| ------------------------ | --------------- | -------- |
| `fieldName`              | `checkboxGroup` | 字段名   |
| `label`                  | `复选框组`      | 标签文本 |
| `component`              | `CheckboxGroup` | 组件类型 |
| `componentProps.options` | Array           | 选项列表 |

#### 字段 9: 自定义渲染复选框 (Checkbox)

| 属性                     | 值           | 说明           |
| ------------------------ | ------------ | -------------- |
| `fieldName`              | `checkbox`   | 字段名         |
| `label`                  | `自定义渲染` | 标签文本       |
| `component`              | `Checkbox`   | 组件类型       |
| `renderComponentContent` | Function     | 自定义渲染内容 |

```typescript
renderComponentContent: () => ({
  default: () => '我已阅读并同意用户协议',
});
```

#### 字段 10: 日期选择器 (DatePicker)

| 属性        | 值           | 说明     |
| ----------- | ------------ | -------- |
| `fieldName` | `datePicker` | 字段名   |
| `label`     | `日期选择器` | 标签文本 |
| `component` | `DatePicker` | 组件类型 |

#### 字段 11: 带筛选的选择器 (Select)

| 属性                        | 值             | 说明       |
| --------------------------- | -------------- | ---------- |
| `fieldName`                 | `select`       | 字段名     |
| `label`                     | `可筛选选择器` | 标签文本   |
| `component`                 | `Select`       | 组件类型   |
| `componentProps.filterable` | `true`         | 是否可筛选 |
| `componentProps.options`    | Array          | 选项列表   |

#### 字段 12-15: 其他字段

| 序号 | fieldName  | label  | component      |
| ---- | ---------- | ------ | -------------- |
| 12   | `textarea` | 文本域 | Input.TextArea |
| 13   | `switch`   | 开关   | Switch         |
| 14   | `slider`   | 滑块   | Slider         |
| 15   | `rate`     | 评分   | Rate           |

### 5.3 表单布局配置

| 属性              | 值           | 说明           |
| ----------------- | ------------ | -------------- |
| `layout`          | `horizontal` | 水平布局       |
| `labelCol.span`   | `6`          | 标签占据 6 列  |
| `wrapperCol.span` | `18`         | 内容占据 18 列 |

---

## 6. Function 详细说明

### 6.1 handleSubmit - 表单提交处理

```typescript
const handleSubmit = async () => {
  const values = await formApi.getValues();
  drawerApi.close();
  ElMessage.success(`提交成功: ${JSON.stringify(values)}`);
};
```

| 属性       | 说明                                          |
| ---------- | --------------------------------------------- |
| **功能**   | 处理表单提交                                  |
| **返回值** | Promise<void>                                 |
| **副作用** | 关闭抽屉、显示成功消息                        |
| **流程**   | 1. 获取表单值 → 2. 关闭抽屉 → 3. 显示成功消息 |

### 6.2 setFormValues - 设置默认值

```typescript
const setFormValues = () => {
  formApi.setValues({
    apiSelect: '/dashboard',
    apiTreeSelect: 1,
    checkbox: true,
    checkboxGroup: ['1'],
    datePicker: new Date(),
    icon: 'ri:emotion-laugh-line',
    input: '默认输入值',
    inputNumber: 100,
    radioButton: '1',
    radioGroup: '2',
    select: '2',
  });
};
```

| 属性         | 说明                            |
| ------------ | ------------------------------- |
| **功能**     | 设置表单默认值                  |
| **参数**     | values: Object - 表单字段值对象 |
| **调用时机** | 抽屉打开时                      |
| **默认值**   | 10+ 个字段的预设值              |

---

## 7. Template 结构

```vue
<template>
  <Page title="基础表单演示">
    <!-- 触发按钮 -->
    <ElButton type="primary" @click="drawerApi.open()"> 打开表单 </ElButton>

    <!-- 抽屉容器 -->
    <Drawer title="基础表单" width="600px">
      <!-- 表单卡片 -->
      <ElCard class="mb-4">
        <Form />
      </ElCard>

      <!-- 操作按钮 -->
      <template #footer>
        <ElButton @click="drawerApi.close()">取消</ElButton>
        <ElButton type="primary" @click="handleSubmit">提交</ElButton>
      </template>
    </Drawer>
  </Page>
</template>
```

### 7.1 组件层级

```
Page
├── ElButton (打开抽屉)
└── Drawer
    ├── ElCard
    │   └── Form
    └── template#footer
        ├── ElButton (取消)
        └── ElButton (提交)
```

### 7.2 组件说明

| 组件       | 来源              | 用途                       |
| ---------- | ----------------- | -------------------------- |
| `Page`     | `@vben/common-ui` | 页面容器，提供统一页面布局 |
| `Drawer`   | `useVbenDrawer`   | 抽屉容器，承载表单         |
| `ElCard`   | `element-plus`    | 卡片容器，包裹表单         |
| `Form`     | `useVbenForm`     | 表单组件                   |
| `ElButton` | `element-plus`    | 操作按钮                   |

---

## 8. 表单字段类型详解

### 8.1 输入类组件

| 组件           | 字段          | 用途         | 特殊配置     |
| -------------- | ------------- | ------------ | ------------ |
| Input          | `input`       | 普通文本输入 | 无           |
| InputNumber    | `inputNumber` | 数字输入     | 限制数值类型 |
| Input.TextArea | `textarea`    | 多行文本输入 | 无           |

### 8.2 选择类组件

| 组件          | 字段            | 用途         | 特殊配置     |
| ------------- | --------------- | ------------ | ------------ |
| IconPicker    | `icon`          | 图标选择     | 内置图标库   |
| ApiSelect     | `apiSelect`     | 远程数据选择 | 需配置 API   |
| ApiTreeSelect | `apiTreeSelect` | 远程树形选择 | 支持层级数据 |
| Select        | `select`        | 本地数据选择 | 支持筛选     |
| DatePicker    | `datePicker`    | 日期选择     | 支持日期格式 |

### 8.3 选择类组件（单/多选）

| 组件          | 字段            | 用途       | 特殊配置       |
| ------------- | --------------- | ---------- | -------------- |
| RadioGroup    | `radioGroup`    | 单选       | options 配置   |
| RadioButton   | `radioButton`   | 按钮式单选 | options 配置   |
| CheckboxGroup | `checkboxGroup` | 多选       | options 配置   |
| Checkbox      | `checkbox`      | 开关复选   | 支持自定义渲染 |

### 8.4 其他组件

| 组件   | 字段     | 用途     |
| ------ | -------- | -------- |
| Switch | `switch` | 布尔开关 |
| Slider | `slider` | 数值滑块 |
| Rate   | `rate`   | 评分组件 |

---

## 9. 表单验证规则

### 9.1 验证方式

使用 `zod` schema 进行表单验证：

```typescript
import { z } from 'zod';

// 字段验证规则示例
rules: z.string().min(1, '该项为必填项'),
rules: z.number().min(0).max(100),
rules: z.boolean().refine((val) => val === true, '请勾选协议'),
rules: z.array(z.string()).min(1, '至少选择一项'),
```

### 9.2 验证触发时机

| 时机       | 说明             |
| ---------- | ---------------- |
| `onChange` | 字段值变化时验证 |
| `onBlur`   | 失去焦点时验证   |
| `onSubmit` | 提交时验证       |

### 9.3 字段验证配置

```typescript
{
  fieldName: 'input',
  label: '输入框',
  component: 'Input',
  rules: z.string().min(1, '请输入内容'),
}
```

---

## 10. 依赖关系图

```mermaid
graph TB
    A[basic.vue] --> B[@vben/common-ui]
    A --> C[element-plus]
    A --> D[#/adapter/form]
    A --> E[#/api]

    B --> B1[Page]
    B --> B2[useVbenDrawer]

    C --> C1[ElButton]
    C --> C2[ElCard]
    C --> C3[ElInput]
    C --> C4[ElMessage]
    C --> C5[...其他Element组件]

    D --> D1[useVbenForm]

    E --> E1[getAllMenusApi]

    D1 --> F[IconPicker]
    D1 --> G[ApiSelect]
    D1 --> H[ApiTreeSelect]
```

### 10.1 依赖清单

| 类型 | 模块 | 导出 |
| --- | --- | --- |
| Vben UI | `@vben/common-ui` | Page, useVbenDrawer |
| Vben Form | `#/adapter/form` | useVbenForm |
| API | `#/api` | getAllMenusApi |
| UI 库 | `element-plus` | ElButton, ElCard, ElMessage, ElInput, ElInputNumber, ElRadio, ElCheckbox, ElDatePicker, ElSelect |

---

## 11. 扩展建议

### 11.1 新增表单字段

```typescript
{
  fieldName: 'newField',
  label: '新字段',
  component: 'Input',
  rules: z.string().min(1, '必填'),
  componentProps: {
    placeholder: '请输入',
  },
}
```

### 11.2 添加自定义验证

```typescript
{
  fieldName: 'email',
  label: '邮箱',
  component: 'Input',
  rules: z.string().email('请输入有效的邮箱地址'),
}
```

### 11.3 动态表单配置

```typescript
// 动态添加字段
formApi.appendSchemaByField(
  {
    fieldName: 'dynamicField',
    label: '动态字段',
    component: 'Input',
  },
  'targetField',
);

// 动态删除字段
formApi.removeSchemaByField('fieldName');
```

### 11.4 表单联动

```typescript
{
  fieldName: 'province',
  label: '省份',
  component: 'Select',
  componentProps: {
    onChange: (value) => {
      // 省份变化时，更新城市列表
      formApi.updateSchema({
        fieldName: 'city',
        componentProps: {
          options: getCitiesByProvince(value),
        },
      });
    },
  },
}
```

### 11.5 性能优化建议

| 建议        | 说明                   |
| ----------- | ---------------------- |
| 使用 `v-if` | 复杂组件使用条件渲染   |
| 懒加载 API  | ApiSelect 按需请求数据 |
| 防抖输入    | 输入类组件添加防抖处理 |
| 分页加载    | 大数据量使用虚拟滚动   |

### 11.6 常见扩展场景

1. **分步表单**: 使用 `Steps` + `Form` 实现多步骤表单
2. **动态表单**: 根据配置动态渲染字段
3. **表格表单**: 表格行内编辑表单
4. **搜索表单**: 带折叠的搜索条件表单
5. **详情表单**: 只读模式展示表单数据

---

## 附录：快速参考

### 常用 Form API

| API | 说明 | 示例 |
| --- | --- | --- |
| `getValues()` | 获取表单值 | `const values = await formApi.getValues()` |
| `setValues()` | 设置表单值 | `formApi.setValues({ name: 'test' })` |
| `resetForm()` | 重置表单 | `formApi.resetForm()` |
| `validate()` | 验证表单 | `await formApi.validate()` |
| `updateSchema()` | 更新字段配置 | `formApi.updateSchema({ fieldName: 'name', ... })` |

### 常用 Drawer API

| API       | 说明     | 示例                |
| --------- | -------- | ------------------- |
| `open()`  | 打开抽屉 | `drawerApi.open()`  |
| `close()` | 关闭抽屉 | `drawerApi.close()` |

---

_文档生成时间: 2026-03-18_
_文档版本: 1.0_
