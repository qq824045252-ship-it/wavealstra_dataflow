# ForgetPassword 组件文档

## 1. 组件基本信息

| 属性         | 说明                                                 |
| ------------ | ---------------------------------------------------- |
| **组件名称** | ForgetPassword                                       |
| **文件路径** | `src/views/_core/authentication/forget-password.vue` |
| **功能描述** | 忘记密码页面，提供邮箱验证和密码重置功能             |
| **代码行数** | 约 43 行                                             |
| **使用框架** | Vue 3 + TypeScript + Vben Admin                      |

---

## 2. 目录结构

```
src/views/_core/authentication/
├── forget-password.vue          # 忘记密码页面组件
├── login.vue                    # 登录页面（同级组件）
├── register.vue                 # 注册页面（同级组件）
└── ...
```

---

## 3. Import 依赖

### 3.1 类型定义

| 导入             | 来源              | 用途                 |
| ---------------- | ----------------- | -------------------- |
| `VbenFormSchema` | `@vben/common-ui` | 表单 Schema 类型定义 |
| `Recordable`     | `@vben/types`     | 通用记录类型         |

### 3.2 Vue API

| 导入       | 来源  | 用途                    |
| ---------- | ----- | ----------------------- |
| `computed` | `vue` | 创建计算属性 formSchema |
| `ref`      | `vue` | 创建响应式变量 loading  |

### 3.3 业务组件和工具

| 导入                           | 来源              | 用途             |
| ------------------------------ | ----------------- | ---------------- |
| `AuthenticationForgetPassword` | `@vben/common-ui` | 忘记密码业务组件 |
| `z` (zod)                      | `@vben/common-ui` | 表单验证规则定义 |
| `$t`                           | `@vben/locales`   | 国际化翻译函数   |

---

## 4. ref/reactive 变量

### 4.1 loading

```typescript
const loading = ref(false);
```

| 属性       | 说明                                                        |
| ---------- | ----------------------------------------------------------- |
| **类型**   | `Ref<boolean>`                                              |
| **初始值** | `false`                                                     |
| **用途**   | 控制表单提交时的加载状态                                    |
| **绑定**   | 传递给 `AuthenticationForgetPassword` 组件的 `loading` prop |

---

## 5. formSchema 详解

### 5.1 概述

```typescript
const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      component: 'VbenInput',
      componentProps: {
        placeholder: 'example@example.com',
      },
      fieldName: 'email',
      label: $t('authentication.email'),
      rules: z
        .string()
        .min(1, { message: $t('authentication.emailTip') })
        .email($t('authentication.emailValidErrorTip')),
    },
  ];
});
```

### 5.2 字段配置

| 属性        | 值                           | 说明                 |
| ----------- | ---------------------------- | -------------------- |
| `component` | `'VbenInput'`                | 使用 Vben 输入框组件 |
| `fieldName` | `'email'`                    | 表单字段名           |
| `label`     | `$t('authentication.email')` | 国际化邮箱标签       |

### 5.3 componentProps

| 属性          | 值                      | 说明               |
| ------------- | ----------------------- | ------------------ |
| `placeholder` | `'example@example.com'` | 输入框占位提示文本 |

### 5.4 验证规则 (zod)

| 规则 | 配置 | 错误提示 |
| --- | --- | --- |
| `z.string()` | 字符串类型 | - |
| `.min(1, ...)` | 最小长度 1 | `authentication.emailTip`（邮箱不能为空） |
| `.email(...)` | 邮箱格式验证 | `authentication.emailValidErrorTip`（邮箱格式错误） |

### 5.5 国际化键值

| 键值                                | 说明             |
| ----------------------------------- | ---------------- |
| `authentication.email`              | 邮箱标签         |
| `authentication.emailTip`           | 邮箱必填提示     |
| `authentication.emailValidErrorTip` | 邮箱格式错误提示 |

---

## 6. Function 详细说明

### 6.1 handleSubmit

```typescript
function handleSubmit(value: Recordable<any>) {
  // eslint-disable-next-line no-console
  console.log('reset email:', value);
}
```

| 属性         | 说明                                          |
| ------------ | --------------------------------------------- |
| **函数名**   | `handleSubmit`                                |
| **参数**     | `value: Recordable<any>` - 表单提交的数据对象 |
| **返回值**   | `void`                                        |
| **触发方式** | 用户点击提交按钮，通过 `@submit` 事件触发     |

#### 参数详情

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `value` | `Recordable<any>` | 包含表单字段值的对象，如 `{ email: 'user@example.com' }` |

#### 当前实现

> ⚠️ **注意**：当前实现仅打印日志，需接入实际的后端 API 调用

```typescript
console.log('reset email:', value);
// 输出: reset email: { email: 'xxx@xxx.com' }
```

#### 预期完整实现

```typescript
async function handleSubmit(value: Recordable<any>) {
  loading.value = true;
  try {
    // 调用密码重置 API
    await authApi.sendResetPasswordEmail(value.email);
    // 显示成功提示
    message.success($t('authentication.resetEmailSent'));
  } catch (error) {
    message.error(error.message);
  } finally {
    loading.value = false;
  }
}
```

---

## 7. Template 结构

```vue
<template>
  <AuthenticationForgetPassword
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleSubmit"
  />
</template>
```

### 7.1 Props 传递

| Prop          | 值           | 说明                         |
| ------------- | ------------ | ---------------------------- |
| `form-schema` | `formSchema` | 表单 Schema 配置（计算属性） |
| `loading`     | `loading`    | 加载状态                     |

### 7.2 Events 监听

| Event     | 处理函数       | 说明         |
| --------- | -------------- | ------------ |
| `@submit` | `handleSubmit` | 表单提交事件 |

### 7.3 组件层次结构

```
ForgetPassword (当前组件)
└── AuthenticationForgetPassword (业务组件)
    └── VbenForm (表单组件)
        └── VbenInput (邮箱输入框)
    └── 提交按钮
```

---

## 8. 密码重置流程

```
┌─────────────────────────────────────────────────────────────┐
│                      密码重置流程图                          │
└─────────────────────────────────────────────────────────────┘

1. 用户访问忘记密码页面
   │
   ▼
2. 输入邮箱地址
   │  ┌─────────────────────────────────────┐
   │  │ 验证规则：                          │
   │  │ • 必填 (min: 1)                     │
   │  │ • 邮箱格式 (email regex)            │
   │  └─────────────────────────────────────┘
   │
   ▼
3. 点击提交按钮
   │
   ▼
4. 触发 handleSubmit(value)
   │  value = { email: 'xxx@xxx.com' }
   │
   ▼
5. 【待实现】调用后端 API
   │  POST /api/auth/forget-password
   │  Body: { email }
   │
   ├─ 成功 ──► 发送重置邮件成功提示 ──► 跳转登录页
   │
   └─ 失败 ──► 显示错误提示

6. 用户查收邮件，点击重置链接
   │
   ▼
7. 设置新密码
   │
   ▼
8. 重置成功，重新登录
```

---

## 9. 依赖关系图

### 9.1 模块依赖

```
┌──────────────────────────────────────────────────────────────┐
│                   forget-password.vue                        │
└──────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐    ┌─────────────────┐    ┌───────────────┐
│   vue         │    │ @vben/common-ui │    │ @vben/locales │
│               │    │                 │    │               │
│ • computed    │    │ • VbenFormSchema│    │ • $t          │
│ • ref         │    │ • Authentication│    │               │
│               │    │   ForgetPassword│    │               │
│               │    │ • z (zod)       │    │               │
└───────────────┘    └─────────────────┘    └───────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │  @vben/types    │
                    │                 │
                    │ • Recordable    │
                    └─────────────────┘
```

### 9.2 组件交互关系

```
┌─────────────────────────────────────────────────────────────┐
│  页面路由: /forget-password                                  │
│  组件: ForgetPassword.vue                                    │
└─────────────────────────────────────────────────────────────┘
                              │
                              │ 引用
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  业务组件: AuthenticationForgetPassword                      │
│  来源: @vben/common-ui                                       │
│  功能: 提供忘记密码页面布局、样式、通用逻辑                   │
└─────────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
     ┌────────────┐   ┌────────────┐   ┌────────────┐
     │ VbenForm   │   │   Logo     │   │  提交按钮   │
     │            │   │            │   │            │
     │ • VbenInput│   │ • 品牌标识  │   │ • 加载状态  │
     │ • 验证规则  │   │            │   │ • 点击事件  │
     └────────────┘   └────────────┘   └────────────┘
```

### 9.3 数据流向

```
                    ┌─────────────┐
                    │   用户输入   │
                    └──────┬──────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────┐
│  formSchema (计算属性)                                   │
│  ┌─────────────────────────────────────────────────────┐│
│  │ • fieldName: 'email'                                ││
│  │ • rules: z.string().min(1).email()                  ││
│  │ • component: VbenInput                              ││
│  └─────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────┘
                           │
                           ▼
         ┌────────────────────────────────┐
         │  AuthenticationForgetPassword   │
         │  渲染表单并处理验证              │
         └────────────────┬───────────────┘
                          │
              ┌───────────┴───────────┐
              │                       │
              ▼                       ▼
       ┌─────────────┐         ┌─────────────┐
       │  验证通过    │         │  验证失败    │
       └──────┬──────┘         └──────┬──────┘
              │                       │
              ▼                       │
       ┌─────────────┐                │
       │ @submit     │◄───────────────┘
       │ 触发提交    │
       └──────┬──────┘
              │
              ▼
       ┌─────────────┐
       │ handleSubmit │
       │ 处理业务逻辑 │
       └─────────────┘
```

---

## 附录：完整代码

```vue
<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';

import { AuthenticationForgetPassword, z } from '@vben/common-ui';
import { $t } from '@vben/locales';

defineOptions({ name: 'ForgetPassword' });

const loading = ref(false);

const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      component: 'VbenInput',
      componentProps: {
        placeholder: 'example@example.com',
      },
      fieldName: 'email',
      label: $t('authentication.email'),
      rules: z
        .string()
        .min(1, { message: $t('authentication.emailTip') })
        .email($t('authentication.emailValidErrorTip')),
    },
  ];
});

function handleSubmit(value: Recordable<any>) {
  // eslint-disable-next-line no-console
  console.log('reset email:', value);
}
</script>

<template>
  <AuthenticationForgetPassword
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleSubmit"
  />
</template>
```

---

## 相关文档

- [Vben Admin 文档](https://doc.vben.pro/)
- [Zod 验证库文档](https://zod.dev/)
- [Vue 3 组合式 API](https://vuejs.org/guide/extras/composition-api-faq.html)
