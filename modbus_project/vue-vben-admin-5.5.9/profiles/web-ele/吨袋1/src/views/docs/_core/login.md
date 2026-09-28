# Login 登录页面组件文档

## 1. 组件基本信息

| 属性 | 值 |
| --- | --- |
| **组件名称** | Login |
| **文件路径** | `src/views/_core/authentication/login.vue` |
| **代码行数** | 102 行 |
| **组件类型** | 页面级组件 (Page Component) |
| **功能描述** | 用户登录认证页面，提供账号选择、用户名/密码输入、滑块验证码验证 |

---

## 2. 目录结构

```
src/views/_core/authentication/
├── login.vue          # 登录页面组件 (本文档)
├── qrcode.vue         # 二维码登录 (如存在)
├── register.vue       # 注册页面 (如存在)
└── ...
```

---

## 3. Import 依赖

### 3.1 类型导入

```typescript
import type { VbenFormSchema } from '@vben/common-ui'; // Vben 表单 Schema 类型
import type { BasicOption } from '@vben/types'; // 基础选项类型
```

### 3.2 Vue API

```typescript
import { computed, markRaw } from 'vue';
// - computed: 创建计算属性 (formSchema)
// - markRaw: 标记组件为原始对象，避免 Vue 响应式代理
```

### 3.3 Vben 框架组件

```typescript
import { AuthenticationLogin, SliderCaptcha, z } from '@vben/common-ui';
// - AuthenticationLogin: 认证登录容器组件
// - SliderCaptcha: 滑块验证码组件
// - z: Zod 验证库，用于表单校验
```

### 3.4 国际化

```typescript
import { $t } from '@vben/locales';
// 用于多语言文本翻译
```

### 3.5 Store 状态管理

```typescript
import { useAuthStore } from '#/store';
// 认证状态管理，包含登录方法和登录状态
```

---

## 4. 静态数据

### 4.1 MOCK_USER_OPTIONS - 模拟用户选项

```typescript
const MOCK_USER_OPTIONS: BasicOption[] = [
  {
    label: 'Super', // 显示名称：超级管理员
    value: 'vben', // 账号值
  },
  {
    label: 'Admin', // 显示名称：管理员
    value: 'admin', // 账号值
  },
  {
    label: 'User', // 显示名称：普通用户
    value: 'jack', // 账号值
  },
];
```

| 显示名 | 账号  | 角色       | 默认密码 |
| ------ | ----- | ---------- | -------- |
| Super  | vben  | 超级管理员 | 123456   |
| Admin  | admin | 管理员     | 123456   |
| User   | jack  | 普通用户   | 123456   |

> ⚠️ **注意**：这些是演示环境使用的模拟账号，生产环境应移除。

---

## 5. formSchema 详解

`formSchema` 是一个计算属性，返回表单字段配置数组，用于动态渲染登录表单。

### 5.1 Schema 结构概览

```typescript
const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      /* 账号选择字段 */
    },
    {
      /* 用户名字段 */
    },
    {
      /* 密码字段 */
    },
    {
      /* 验证码字段 */
    },
  ];
});
```

### 5.2 字段详细配置

#### 字段 1: selectAccount (账号选择)

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `fieldName` | `selectAccount` | 字段标识 |
| `label` | `$t('authentication.selectAccount')` | 标签文本（国际化） |
| `component` | `VbenSelect` | 使用下拉选择组件 |
| `componentProps.options` | `MOCK_USER_OPTIONS` | 选项数据源 |
| `componentProps.placeholder` | 选择账号提示 | 占位提示文本 |
| `rules` | `z.string().min(1).optional().default('vben')` | 验证规则，默认选中 vben |

```typescript
{
  component: 'VbenSelect',
  componentProps: {
    options: MOCK_USER_OPTIONS,
    placeholder: $t('authentication.selectAccount'),
  },
  fieldName: 'selectAccount',
  label: $t('authentication.selectAccount'),
  rules: z
    .string()
    .min(1, { message: $t('authentication.selectAccount') })
    .optional()
    .default('vben'),
}
```

---

#### 字段 2: username (用户名)

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `fieldName` | `username` | 字段标识 |
| `label` | `$t('authentication.username')` | 标签文本（国际化） |
| `component` | `VbenInput` | 使用输入框组件 |
| `componentProps.placeholder` | 用户名提示 | 占位提示文本 |
| `rules` | `z.string().min(1, {...})` | 必填验证 |
| `dependencies` | 依赖配置对象 | 监听 selectAccount 变化自动填充 |

```typescript
{
  component: 'VbenInput',
  componentProps: {
    placeholder: $t('authentication.usernameTip'),
  },
  dependencies: { /* 见第6节 */ },
  fieldName: 'username',
  label: $t('authentication.username'),
  rules: z.string().min(1, { message: $t('authentication.usernameTip') }),
}
```

---

#### 字段 3: password (密码)

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `fieldName` | `password` | 字段标识 |
| `label` | `$t('authentication.password')` | 标签文本（国际化） |
| `component` | `VbenInputPassword` | 使用密码输入框组件（带显示/隐藏切换） |
| `componentProps.placeholder` | 密码提示 | 占位提示文本 |
| `rules` | `z.string().min(1, {...})` | 必填验证 |

```typescript
{
  component: 'VbenInputPassword',
  componentProps: {
    placeholder: $t('authentication.password'),
  },
  fieldName: 'password',
  label: $t('authentication.password'),
  rules: z.string().min(1, { message: $t('authentication.passwordTip') }),
}
```

---

#### 字段 4: captcha (滑块验证码)

| 属性        | 值                        | 说明                             |
| ----------- | ------------------------- | -------------------------------- |
| `fieldName` | `captcha`                 | 字段标识                         |
| `component` | `markRaw(SliderCaptcha)`  | 滑块验证码组件（标记为原始对象） |
| `rules`     | `z.boolean().refine(...)` | 布尔验证，必须通过验证           |

```typescript
{
  component: markRaw(SliderCaptcha),
  fieldName: 'captcha',
  rules: z.boolean().refine((value) => value, {
    message: $t('authentication.verifyRequiredTip'),
  }),
}
```

> `markRaw` 用于告诉 Vue 不要将此组件转换为响应式代理，优化性能。

---

## 6. Dependencies 依赖触发说明

### 6.1 触发器配置

在 `username` 字段中配置了 `dependencies`，用于实现**选择账号自动填充用户名和密码**的功能。

```typescript
dependencies: {
  trigger(values, form) {
    if (values.selectAccount) {
      const findUser = MOCK_USER_OPTIONS.find(
        (item) => item.value === values.selectAccount,
      );
      if (findUser) {
        form.setValues({
          password: '123456',
          username: findUser.value,
        });
      }
    }
  },
  triggerFields: ['selectAccount'],
}
```

### 6.2 触发机制

| 属性            | 说明                                              |
| --------------- | ------------------------------------------------- |
| `triggerFields` | `['selectAccount']` - 监听 selectAccount 字段变化 |
| `trigger`       | 回调函数，当监听字段变化时执行                    |

### 6.3 触发流程

```
用户选择账号 (selectAccount)
    ↓
trigger 回调执行
    ↓
在 MOCK_USER_OPTIONS 中查找匹配的账号
    ↓
找到匹配项 → 自动填充:
    - username = 选中账号的 value
    - password = '123456'
```

### 6.4 示例

| 用户选择      | 自动填充结果                      |
| ------------- | --------------------------------- |
| Super (vben)  | username: vben, password: 123456  |
| Admin (admin) | username: admin, password: 123456 |
| User (jack)   | username: jack, password: 123456  |

---

## 7. Template 结构

```vue
<template>
  <AuthenticationLogin
    :form-schema="formSchema"
    :loading="authStore.loginLoading"
    :show-code-login="false"
    :show-qrcode-login="false"
    :show-third-party-login="false"
    :show-forget-password="false"
    @submit="authStore.authLogin"
  />
</template>
```

### 7.1 Props 详解

| Prop | 值 | 说明 |
| --- | --- | --- |
| `form-schema` | `formSchema` | 表单配置 Schema（计算属性） |
| `loading` | `authStore.loginLoading` | 登录加载状态 |
| `show-code-login` | `false` | 隐藏手机验证码登录 |
| `show-qrcode-login` | `false` | 隐藏二维码登录 |
| `show-third-party-login` | `false` | 隐藏第三方登录 |
| `show-forget-password` | `false` | 隐藏忘记密码链接 |

### 7.2 Events

| Event     | Handler               | 说明                                |
| --------- | --------------------- | ----------------------------------- |
| `@submit` | `authStore.authLogin` | 表单提交时调用认证 Store 的登录方法 |

---

## 8. 认证流程

```
┌─────────────────────────────────────────────────────────────┐
│                        用户操作                              │
│  1. 选择账号 (selectAccount)                                 │
│  2. 自动填充 username & password (通过 dependencies)         │
│  3. 完成滑块验证码 (captcha)                                 │
│  4. 点击登录按钮                                             │
└───────────────────────┬─────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────────┐
│                    AuthenticationLogin                       │
│  - 表单验证 (Zod Schema)                                     │
│  - 收集表单数据                                              │
└───────────────────────┬─────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────────┐
│                    @submit 事件触发                          │
│              authStore.authLogin(formData)                   │
└───────────────────────┬─────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────────────┐
│                      useAuthStore                            │
│  - 设置 loginLoading = true                                  │
│  - 调用登录 API                                              │
│  - 处理登录结果                                              │
│  - 登录成功 → 跳转首页                                       │
│  - 登录失败 → 显示错误信息                                   │
└─────────────────────────────────────────────────────────────┘
```

---

## 9. 依赖关系图

```
┌─────────────────────────────────────────────────────────────────────┐
│                          login.vue                                  │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │                     Script Setup                            │    │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌────────────┐  │    │
│  │  │  Vue API │  │Vben UI   │  │ Locales  │  │   Store    │  │    │
│  │  │ computed │  │Components│  │   $t     │  │useAuthStore│  │    │
│  │  │ markRaw  │  │ Slider   │  │          │  │            │  │    │
│  │  └────┬─────┘  │ Captcha  │  └────┬─────┘  └─────┬──────┘  │    │
│  │       │        │    z     │       │              │         │    │
│  │       └────────┴────┬─────┴───────┴──────────────┘         │    │
│  │                     │                                        │    │
│  │              ┌──────┴──────┐                                 │    │
│  │              │ formSchema  │ ← computed property             │    │
│  │              │ (4 fields)  │                                 │    │
│  │              └──────┬──────┘                                 │    │
│  └─────────────────────┼────────────────────────────────────────┘    │
│                        │                                            │
│  ┌─────────────────────┼────────────────────────────────────────┐   │
│  │                  Template                                     │   │
│  │  ┌──────────────────┴──────────────────┐                     │   │
│  │  │       AuthenticationLogin           │                     │   │
│  │  │  ┌─────────┐ ┌─────────┐ ┌────────┐ │                     │   │
│  │  │  │VbenSelect│ │VbenInput│ │Slider  │ │                     │   │
│  │  │  │(Account) │ │(User)   │ │Captcha │ │                     │   │
│  │  │  └─────────┘ └─────────┘ └────────┘ │                     │   │
│  │  │           ┌─────────────┐            │                     │   │
│  │  │           │VbenInputPwd │            │                     │   │
│  │  │           │ (Password)  │            │                     │   │
│  │  │           └─────────────┘            │                     │   │
│  │  └─────────────────────────────────────┘                     │   │
│  └──────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
                                │
                                ↓
                    ┌───────────────────────┐
                    │   useAuthStore        │
                    │   - authLogin()       │
                    │   - loginLoading      │
                    └───────────────────────┘
```

---

## 10. 安全注意事项

### ⚠️ 高风险项

| 风险项 | 风险等级 | 说明 | 建议 |
| --- | --- | --- | --- |
| **硬编码密码** | 🔴 高 | 默认密码 `123456` 直接写在代码中 | 生产环境移除或加密存储 |
| **模拟账号** | 🔴 高 | MOCK_USER_OPTIONS 包含真实账号 | 生产环境应移除 |
| **自动填充密码** | 🟡 中 | dependencies 自动填充固定密码 | 生产环境应要求用户手动输入 |

### 10.1 生产环境建议

1. **移除模拟数据**

   ```typescript
   // 删除或条件编译
   // const MOCK_USER_OPTIONS: BasicOption[] = [...]
   ```

2. **移除自动填充逻辑**

   ```typescript
   // 移除 username 字段中的 dependencies 配置
   dependencies: {
     // 删除整个 trigger 逻辑
   }
   ```

3. **启用安全功能**

   ```typescript
   // 根据需要开启
   :show-forget-password="true"    // 启用忘记密码
   :show-code-login="true"         // 启用手机验证码（更安全）
   ```

4. **密码复杂度校验**
   ```typescript
   // 增强密码验证规则
   rules: z.string()
     .min(8, '密码至少8位')
     .regex(/[A-Z]/, '需包含大写字母')
     .regex(/[0-9]/, '需包含数字');
   ```

### 10.2 当前安全特性

| 特性         | 状态    | 说明             |
| ------------ | ------- | ---------------- |
| 滑块验证码   | ✅ 启用 | 防止自动化攻击   |
| 表单验证     | ✅ 启用 | Zod 验证必填字段 |
| 登录加载状态 | ✅ 启用 | 防止重复提交     |
| 第三方登录   | ❌ 禁用 | 减少攻击面       |
| 二维码登录   | ❌ 禁用 | 减少攻击面       |

---

## 附录：代码全文

```vue
<script lang="ts" setup>
import type { VbenFormSchema } from '@vben/common-ui';
import type { BasicOption } from '@vben/types';

import { computed, markRaw } from 'vue';

import { AuthenticationLogin, SliderCaptcha, z } from '@vben/common-ui';
import { $t } from '@vben/locales';

import { useAuthStore } from '#/store';

defineOptions({ name: 'Login' });

const authStore = useAuthStore();

const MOCK_USER_OPTIONS: BasicOption[] = [
  { label: 'Super', value: 'vben' },
  { label: 'Admin', value: 'admin' },
  { label: 'User', value: 'jack' },
];

const formSchema = computed((): VbenFormSchema[] => {
  return [
    {
      component: 'VbenSelect',
      componentProps: {
        options: MOCK_USER_OPTIONS,
        placeholder: $t('authentication.selectAccount'),
      },
      fieldName: 'selectAccount',
      label: $t('authentication.selectAccount'),
      rules: z.string().min(1).optional().default('vben'),
    },
    {
      component: 'VbenInput',
      componentProps: {
        placeholder: $t('authentication.usernameTip'),
      },
      dependencies: {
        trigger(values, form) {
          if (values.selectAccount) {
            const findUser = MOCK_USER_OPTIONS.find(
              (item) => item.value === values.selectAccount,
            );
            if (findUser) {
              form.setValues({
                password: '123456',
                username: findUser.value,
              });
            }
          }
        },
        triggerFields: ['selectAccount'],
      },
      fieldName: 'username',
      label: $t('authentication.username'),
      rules: z.string().min(1, { message: $t('authentication.usernameTip') }),
    },
    {
      component: 'VbenInputPassword',
      componentProps: {
        placeholder: $t('authentication.password'),
      },
      fieldName: 'password',
      label: $t('authentication.password'),
      rules: z.string().min(1, { message: $t('authentication.passwordTip') }),
    },
    {
      component: markRaw(SliderCaptcha),
      fieldName: 'captcha',
      rules: z.boolean().refine((value) => value, {
        message: $t('authentication.verifyRequiredTip'),
      }),
    },
  ];
});
</script>

<template>
  <AuthenticationLogin
    :form-schema="formSchema"
    :loading="authStore.loginLoading"
    :show-code-login="false"
    :show-qrcode-login="false"
    :show-third-party-login="false"
    :show-forget-password="false"
    @submit="authStore.authLogin"
  />
</template>
```

---

_文档生成时间: 2026-03-18_  
_关联组件: AuthenticationLogin, SliderCaptcha_  
_Store: useAuthStore_
