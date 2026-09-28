# Code Login 组件文档

## 1. 组件基本信息

| 属性     | 值                                                 |
| -------- | -------------------------------------------------- |
| 组件名称 | CodeLogin                                          |
| 文件路径 | `src/views/_core/authentication/code-login.vue`    |
| 功能描述 | 手机验证码登录页面，提供手机号输入和验证码验证功能 |
| 代码行数 | 69 行                                              |
| 主要组件 | `AuthenticationCodeLogin`                          |

---

## 2. 目录结构

```
src/views/_core/authentication/
├── code-login.vue          # 当前组件：手机验证码登录
├── login.vue               # 用户名密码登录
├── qrcode-login.vue        # 二维码登录
├── register.vue            # 注册页面
└── ...
```

---

## 3. Import 依赖

### 3.1 TypeScript 类型

```typescript
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';
```

| 导入             | 来源              | 用途                                |
| ---------------- | ----------------- | ----------------------------------- |
| `VbenFormSchema` | `@vben/common-ui` | 表单配置项类型定义                  |
| `Recordable`     | `@vben/types`     | 通用对象类型（Record<string, any>） |

### 3.2 Vue API

```typescript
import { computed, ref } from 'vue';
```

| API        | 用途                    |
| ---------- | ----------------------- |
| `computed` | 创建计算属性 formSchema |
| `ref`      | 创建响应式变量 loading  |

### 3.3 Vben UI 组件与工具

```typescript
import { AuthenticationCodeLogin, z } from '@vben/common-ui';
import { $t } from '@vben/locales';
```

| 导入                      | 来源              | 用途                     |
| ------------------------- | ----------------- | ------------------------ |
| `AuthenticationCodeLogin` | `@vben/common-ui` | 验证码登录业务组件       |
| `z`                       | `@vben/common-ui` | Zod 验证库，用于表单验证 |
| `$t`                      | `@vben/locales`   | 国际化翻译函数           |

---

## 4. 常量定义

### CODE_LENGTH

```typescript
const CODE_LENGTH = 6;
```

| 属性 | 值                 | 说明                               |
| ---- | ------------------ | ---------------------------------- |
| 名称 | CODE_LENGTH        | 验证码长度常量                     |
| 值   | 6                  | 验证码固定为 6 位数字              |
| 用途 | 表单验证 + UI 展示 | 控制 VbenPinInput 组件的验证码位数 |

> 使用场景：
>
> - 表单验证规则：限制验证码必须为 6 位
> - PinInput 组件：设置输入框数量为 6 个

---

## 5. Ref/Reactive 变量

### 5.1 loading

```typescript
const loading = ref(false);
```

| 属性   | 说明                                                          |
| ------ | ------------------------------------------------------------- |
| 类型   | `Ref<boolean>`                                                |
| 初始值 | `false`                                                       |
| 用途   | 控制登录按钮加载状态                                          |
| 传递   | 通过 `:loading="loading"` 传递给 AuthenticationCodeLogin 组件 |

---

## 6. FormSchema 详解

### 概述

```typescript
const formSchema = computed((): VbenFormSchema[] => {
  return [
    // 手机号字段配置
    { ... },
    // 验证码字段配置
    { ... },
  ];
});
```

| 属性   | 说明                                 |
| ------ | ------------------------------------ |
| 类型   | `ComputedRef<VbenFormSchema[]>`      |
| 字段数 | 2 个（手机号 + 验证码）              |
| 特点   | 使用 computed 包裹，支持响应式国际化 |

### 6.1 字段一：phoneNumber（手机号）

```typescript
{
  component: 'VbenInput',                          // 使用 VbenInput 组件
  componentProps: {
    placeholder: $t('authentication.mobile'),       // 国际化占位符
  },
  fieldName: 'phoneNumber',                         // 字段名
  label: $t('authentication.mobile'),               // 标签文本
  rules: z                                          // Zod 验证规则
    .string()
    .min(1, { message: $t('authentication.mobileTip') })
    .refine((v) => /^\d{11}$/.test(v), {
      message: $t('authentication.mobileErrortip'),
    }),
}
```

| 配置项      | 值            | 说明               |
| ----------- | ------------- | ------------------ |
| component   | `VbenInput`   | 文本输入组件       |
| fieldName   | `phoneNumber` | 提交时的字段键名   |
| placeholder | 国际化文本    | 提示用户输入手机号 |
| 必填验证    | `min(1)`      | 至少输入 1 个字符  |
| 格式验证    | `/^\d{11}$/`  | 必须匹配 11 位数字 |

**验证规则说明：**

- 不能为空（min: 1）
- 必须为 11 位纯数字（正则：`^\d{11}$`）

### 6.2 字段二：code（验证码）

```typescript
{
  component: 'VbenPinInput',                        // 使用 VbenPinInput 组件
  componentProps: {
    codeLength: CODE_LENGTH,                         // 验证码长度：6位
    createText: (countdown: number) => {             // 动态生成按钮文本
      const text =
        countdown > 0
          ? $t('authentication.sendText', [countdown])  // "X 秒后重发"
          : $t('authentication.sendCode');                // "获取验证码"
      return text;
    },
    placeholder: $t('authentication.code'),          // 占位符
  },
  fieldName: 'code',                                // 字段名
  label: $t('authentication.code'),                 // 标签文本
  rules: z.string().length(CODE_LENGTH, {          // 验证规则
    message: $t('authentication.codeTip', [CODE_LENGTH]),
  }),
}
```

| 配置项     | 值             | 说明                           |
| ---------- | -------------- | ------------------------------ |
| component  | `VbenPinInput` | 验证码输入组件（带倒计时按钮） |
| fieldName  | `code`         | 提交时的字段键名               |
| codeLength | `6`            | 验证码位数                     |
| createText | 函数           | 根据倒计时动态生成按钮文字     |
| 长度验证   | `length(6)`    | 验证码必须为 6 位              |

**createText 函数逻辑：**

| countdown 值 | 显示文本     | 国际化 Key                |
| ------------ | ------------ | ------------------------- |
| > 0          | "X 秒后重发" | `authentication.sendText` |
| = 0          | "获取验证码" | `authentication.sendCode` |

---

## 7. Function 详细说明

### handleLogin

```typescript
/**
 * 异步处理登录操作
 * Asynchronously handle the login process
 * @param values 登录表单数据
 */
async function handleLogin(values: Recordable<any>) {
  // eslint-disable-next-line no-console
  console.log(values);
}
```

| 属性     | 说明                                       |
| -------- | ------------------------------------------ |
| 函数名   | `handleLogin`                              |
| 类型     | `async function`                           |
| 参数     | `values: Recordable<any>` - 表单提交的数据 |
| 返回值   | `Promise<void>`                            |
| 触发方式 | 用户点击登录按钮，表单验证通过后触发       |

**参数结构：**

```typescript
{
  phoneNumber: string; // 11位手机号，如 "13800138000"
  code: string; // 6位验证码，如 "123456"
}
```

**当前实现：**

- 仅打印表单数据到控制台（开发调试阶段）

**预期完整实现：**

```typescript
async function handleLogin(values: Recordable<any>) {
  loading.value = true;
  try {
    // 调用登录 API
    await authApi.codeLogin(values);
    // 登录成功处理
    router.push('/');
  } catch (error) {
    // 错误处理
    message.error(error.message);
  } finally {
    loading.value = false;
  }
}
```

---

## 8. Template 结构

```vue
<template>
  <AuthenticationCodeLogin
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleLogin"
  />
</template>
```

### Props 传递

| Prop          | 值           | 说明                 |
| ------------- | ------------ | -------------------- |
| `form-schema` | `formSchema` | 表单配置（计算属性） |
| `loading`     | `loading`    | 加载状态             |

### Events 监听

| Event     | 回调函数      | 触发时机                       |
| --------- | ------------- | ------------------------------ |
| `@submit` | `handleLogin` | 用户点击登录按钮且表单验证通过 |

---

## 9. 验证码发送流程

```
┌─────────────────────────────────────────────────────────┐
│                    验证码发送流程                         │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  1. 用户输入手机号                                       │
│           ↓                                             │
│  2. 点击"获取验证码"按钮                                  │
│           ↓                                             │
│  3. 前端验证手机号格式（11位数字）                         │
│           ↓                                             │
│  4. 调用后端 API 发送验证码                               │
│           ↓                                             │
│  5. 启动倒计时（通常 60 秒）                              │
│           ↓                                             │
│  6. 按钮显示"X 秒后重发"，禁用点击                        │
│           ↓                                             │
│  7. 倒计时结束，恢复"获取验证码"按钮                      │
│           ↓                                             │
│  8. 用户输入收到的 6 位验证码                             │
│           ↓                                             │
│  9. 点击登录，提交手机号+验证码                            │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**倒计时按钮状态：**

| 状态     | 倒计时值 | 按钮文本      | 按钮状态 |
| -------- | -------- | ------------- | -------- |
| 初始     | -        | "获取验证码"  | 可点击   |
| 发送中   | 60       | "60 秒后重发" | 禁用     |
| 倒计时中 | 59~1     | "X 秒后重发"  | 禁用     |
| 结束     | 0        | "获取验证码"  | 可点击   |

---

## 10. 依赖关系图

```
┌─────────────────────────────────────────────────────────────────┐
│                        code-login.vue                           │
│                    (CodeLogin 组件)                              │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   ┌─────────────────┐     ┌─────────────────┐                   │
│   │     Vue API     │     │     Types       │                   │
│   │  ├─ computed    │     │  ├─ VbenFormSchema                   │
│   │  └─ ref         │     │  └─ Recordable  │                   │
│   └────────┬────────┘     └─────────────────┘                   │
│            │                                                    │
│   ┌────────▼─────────────────────────────────────┐              │
│   │           @vben/common-ui                     │              │
│   │  ├─ AuthenticationCodeLogin (登录业务组件)     │              │
│   │  └─ z (Zod 验证库)                           │              │
│   └──────────────────────────────────────────────┘              │
│            │                                                    │
│   ┌────────▼────────┐                                          │
│   │  @vben/locales  │                                          │
│   │  └─ $t (国际化)  │                                          │
│   └─────────────────┘                                          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘


┌─────────────────────────────────────────────────────────────────┐
│                      组件层级关系                                │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│   AuthenticationCodeLogin (业务组件)                             │
│           │                                                      │
│           ├── VbenForm (表单容器)                                │
│           │       ├── VbenInput (手机号输入)                     │
│           │       └── VbenPinInput (验证码输入 + 倒计时按钮)      │
│           │                                                      │
│           └── 登录按钮 (触发 submit 事件)                        │
│                   └── handleLogin (当前组件处理函数)              │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 附录：代码全文

```vue
<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { Recordable } from '@vben/types';

import { computed, ref } from 'vue';

import { AuthenticationCodeLogin, z } from '@vben/common-ui';
import { $t } from '@vben/locales';

defineOptions({ name: 'CodeLogin' });

const loading = ref(false);
const CODE_LENGTH = 6;

const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      component: 'VbenInput',
      componentProps: {
        placeholder: $t('authentication.mobile'),
      },
      fieldName: 'phoneNumber',
      label: $t('authentication.mobile'),
      rules: z
        .string()
        .min(1, { message: $t('authentication.mobileTip') })
        .refine((v) => /^\d{11}$/.test(v), {
          message: $t('authentication.mobileErrortip'),
        }),
    },
    {
      component: 'VbenPinInput',
      componentProps: {
        codeLength: CODE_LENGTH,
        createText: (countdown: number) => {
          const text =
            countdown > 0
              ? $t('authentication.sendText', [countdown])
              : $t('authentication.sendCode');
          return text;
        },
        placeholder: $t('authentication.code'),
      },
      fieldName: 'code',
      label: $t('authentication.code'),
      rules: z.string().length(CODE_LENGTH, {
        message: $t('authentication.codeTip', [CODE_LENGTH]),
      }),
    },
  ];
});

async function handleLogin(values: Recordable<any>) {
  console.log(values);
}
</script>

<template>
  <AuthenticationCodeLogin
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleLogin"
  />
</template>
```
