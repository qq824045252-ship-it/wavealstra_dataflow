# Register 注册页面组件文档

## 1. 组件基本信息

| 属性         | 说明                                          |
| ------------ | --------------------------------------------- |
| **组件名称** | Register                                      |
| **文件路径** | `src/views/_core/authentication/register.vue` |
| **组件类型** | 页面级组件（Page Component）                  |
| **功能描述** | 用户注册页面，提供用户账号注册表单功能        |
| **代码行数** | 约 96 行                                      |

---

## 2. 目录结构

```
src/views/_core/authentication/
├── register.vue          # 注册页面组件（本文档）
├── login.vue             # 登录页面组件
├── forget-password.vue   # 忘记密码页面组件
└── ...
```

---

## 3. Import 依赖

### 3.1 类型导入

| 导入             | 来源              | 说明                         |
| ---------------- | ----------------- | ---------------------------- |
| `VbenFormSchema` | `@vben/common-ui` | Vben 表单Schema类型定义      |
| `Recordable`     | `@vben/types`     | 通用可记录类型（键值对对象） |

### 3.2 功能导入

| 导入                     | 来源              | 说明                       |
| ------------------------ | ----------------- | -------------------------- |
| `computed`               | `vue`             | Vue 计算属性 API           |
| `h`                      | `vue`             | Vue 虚拟 DOM 创建函数      |
| `ref`                    | `vue`             | Vue 响应式引用 API         |
| `AuthenticationRegister` | `@vben/common-ui` | 认证注册基础组件           |
| `z`                      | `@vben/common-ui` | Zod 验证库（用于表单验证） |
| `$t`                     | `@vben/locales`   | 国际化翻译函数             |

---

## 4. ref/reactive 变量

### 4.1 loading

```typescript
const loading = ref(false);
```

| 属性       | 说明                                                  |
| ---------- | ----------------------------------------------------- |
| **类型**   | `Ref<boolean>`                                        |
| **初始值** | `false`                                               |
| **用途**   | 控制表单提交时的加载状态                              |
| **绑定**   | 传递给 `AuthenticationRegister` 组件的 `loading` 属性 |

---

## 5. formSchema 详解

`formSchema` 是一个计算属性，返回表单字段配置数组，共包含 **4 个字段**：

### 5.1 username（用户名）

| 属性          | 值                                 | 说明                  |
| ------------- | ---------------------------------- | --------------------- |
| `component`   | `'VbenInput'`                      | 使用 Vben 输入框组件  |
| `fieldName`   | `'username'`                       | 字段名                |
| `label`       | `$t('authentication.username')`    | 标签（国际化）        |
| `placeholder` | `$t('authentication.usernameTip')` | 占位提示              |
| `rules`       | `z.string().min(1, {...})`         | 必填验证，至少1个字符 |

### 5.2 password（密码）

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `component` | `'VbenInputPassword'` | 使用 Vben 密码输入框组件 |
| `fieldName` | `'password'` | 字段名 |
| `label` | `$t('authentication.password')` | 标签（国际化） |
| `passwordStrength` | `true` | **启用密码强度检测** |
| `rules` | `z.string().min(1, {...})` | 必填验证 |
| `renderComponentContent` | 函数 | 渲染密码强度提示文本 |

### 5.3 confirmPassword（确认密码）

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `component` | `'VbenInputPassword'` | 密码输入框组件 |
| `fieldName` | `'confirmPassword'` | 字段名 |
| `label` | `$t('authentication.confirmPassword')` | 标签（国际化） |
| `dependencies` | 对象 | **依赖验证配置**（详见第6节） |

### 5.4 agreePolicy（同意政策）

| 属性 | 值 | 说明 |
| --- | --- | --- |
| `component` | `'VbenCheckbox'` | 复选框组件 |
| `fieldName` | `'agreePolicy'` | 字段名 |
| `rules` | `z.boolean().refine(...)` | 必须为 `true` |
| `renderComponentContent` | 函数 | **使用 `h` 函数渲染同意政策链接** |

---

## 6. dependencies 密码确认验证

确认密码字段使用 `dependencies` 实现动态验证规则：

```typescript
dependencies: {
  rules(values) {
    const { password } = values;
    return z
      .string({ required_error: $t('authentication.passwordTip') })
      .min(1, { message: $t('authentication.passwordTip') })
      .refine((value) => value === password, {
        message: $t('authentication.confirmPasswordTip'),
      });
  },
  triggerFields: ['password'],
}
```

| 属性            | 说明                                                     |
| --------------- | -------------------------------------------------------- |
| `triggerFields` | `['password']` - 当密码字段变化时触发重新验证            |
| `rules`         | 动态验证函数，接收表单值对象                             |
| **验证逻辑**    | 1. 必填验证<br>2. 与 `password` 字段值比对，不一致则报错 |

---

## 7. renderComponentContent 说明

### 7.1 password 字段 - 密码强度文本

```typescript
renderComponentContent() {
  return {
    strengthText: () => $t('authentication.passwordStrength'),
  };
}
```

- 为密码输入框的密码强度指示器提供文本内容

### 7.2 agreePolicy 字段 - 政策同意链接

```typescript
renderComponentContent: () => ({
  default: () =>
    h('span', [
      $t('authentication.agree'),
      h(
        'a',
        {
          class: 'vben-link ml-1 ',
          href: '',
        },
        `${$t('authentication.privacyPolicy')} & ${$t('authentication.terms')}`,
      ),
    ]),
});
```

| 说明         | 详情                                       |
| ------------ | ------------------------------------------ |
| **技术**     | Vue `h()` 函数创建虚拟 DOM                 |
| **结构**     | `<span>` 包裹文本 + `<a>` 链接             |
| **链接样式** | `vben-link ml-1`（Vben 链接样式 + 左边距） |
| **链接内容** | 隐私政策 & 服务条款（国际化）              |

---

## 8. Function 详细说明

### 8.1 handleSubmit

```typescript
function handleSubmit(value: Recordable<any>) {
  // eslint-disable-next-line no-console
  console.log('register submit:', value);
}
```

| 属性         | 说明                                          |
| ------------ | --------------------------------------------- |
| **参数**     | `value: Recordable<any>` - 表单提交的数据对象 |
| **返回值**   | `void`                                        |
| **当前实现** | 仅打印日志（TODO：需要接入实际注册 API）      |
| **触发时机** | 用户点击注册按钮且表单验证通过后              |

**表单数据格式示例：**

```typescript
{
  username: "john_doe",
  password: "SecurePass123!",
  confirmPassword: "SecurePass123!",
  agreePolicy: true
}
```

---

## 9. Template 结构

```vue
<template>
  <AuthenticationRegister
    :form-schema="formSchema"
    :loading="loading"
    @submit="handleSubmit"
  />
</template>
```

### AuthenticationRegister 组件属性

| 属性           | 绑定值         | 说明            |
| -------------- | -------------- | --------------- |
| `:form-schema` | `formSchema`   | 表单配置 Schema |
| `:loading`     | `loading`      | 加载状态        |
| `@submit`      | `handleSubmit` | 提交事件回调    |

---

## 10. 注册流程

```
┌─────────────────────────────────────────────────────────────┐
│                      用户访问注册页面                          │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  1. 渲染表单（4个字段：用户名、密码、确认密码、同意政策）        │
│     - 密码字段显示强度检测                                     │
│     - 同意政策显示隐私条款链接                                 │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  2. 用户输入                                                  │
│     - 实时验证用户名、密码格式                                 │
│     - 密码变化时触发确认密码重新验证                           │
│     - 确认密码与密码实时比对                                   │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  3. 点击注册按钮                                              │
│     - 触发表单验证（Zod Schema）                              │
│     - 验证失败：显示错误提示                                   │
│     - 验证成功：触发 submit 事件                              │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  4. handleSubmit 处理                                         │
│     - 接收表单数据                                            │
│     - 调用注册 API（TODO）                                    │
│     - 处理响应结果                                            │
└─────────────────────────────────────────────────────────────┘
```

---

## 11. 依赖关系图

```
┌──────────────────────────────────────────────────────────────┐
│                     register.vue                            │
│                    (Register 页面)                           │
└──────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        │                     │                     │
        ▼                     ▼                     ▼
┌───────────────┐    ┌────────────────┐    ┌──────────────┐
│   @vben/      │    │   @vben/       │    │    vue       │
│  common-ui    │    │   locales      │    │  (computed,  │
│               │    │                │    │   h, ref)    │
│ • VbenFormSchema    │   • $t         │    └──────────────┘
│ • AuthenticationRegister
│ • z (Zod)     │    └────────────────┘
└───────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│      AuthenticationRegister 组件              │
│   (提供注册页面 UI 布局和交互逻辑)             │
└──────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│         Vben UI 组件库                        │
│  • VbenInput         • VbenInputPassword      │
│  • VbenCheckbox                               │
└──────────────────────────────────────────────┘
```

---

## 附录：表单字段汇总

| 序号 | 字段名 | 组件 | 验证规则 | 特殊功能 |
| --- | --- | --- | --- | --- |
| 1 | `username` | VbenInput | 必填，字符串 | 无 |
| 2 | `password` | VbenInputPassword | 必填，字符串 | 密码强度检测 |
| 3 | `confirmPassword` | VbenInputPassword | 必填，与密码一致 | 依赖验证 |
| 4 | `agreePolicy` | VbenCheckbox | 必须为 `true` | 自定义渲染政策链接 |

---

_文档生成时间：2026-03-18_ _对应源码版本：vue-vben-admin-5.5.9_
