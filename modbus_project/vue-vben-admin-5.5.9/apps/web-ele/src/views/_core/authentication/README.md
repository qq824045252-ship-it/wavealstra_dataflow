# authentication/ - 认证页面

> 登录、注册、忘记密码等页面。所有逻辑都通过 `@vben/common-ui` 共享组件实现，本目录只配置表单 schema 和事件回调。

## 关键约定

- 真实路径：`apps/web-ele/src/views/_core/authentication/`
- 路由前缀：`/auth/...`（具体路径在 `router/routes.ts` 中）
- 登录成功跳转：在 `authStore.authLogin()` 中配置（`#/store/auth`）
- 修改任意认证页面时，**强烈建议同步修改其他页面的 `formSchema` 风格**（保持验证方式、字段命名一致）

---

## 1. `login.vue` (102行) - 登录页

### 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `login.vue:7` | `import { AuthenticationLogin, SliderCaptcha, z } from '@vben/common-ui'` | 主组件 + 滑块验证码 + zod验证 |
| `login.vue:10` | `import { useAuthStore } from '#/store'` | 认证 store（`authStore.authLogin` / `authStore.loginLoading`） |
| `login.vue:16-29` | `MOCK_USER_OPTIONS` 数组 | 模拟账户（vben/admin/jack，密码默认 `123456`） |
| `login.vue:31-89` | `formSchema = computed(...)` | **表单核心**：selectAccount + username + password + captcha |
| `login.vue:52-67` | `dependencies.trigger()` | **联动逻辑**：选择账户后自动填入 username + 固定密码 `123456` |
| `login.vue:82-86` | `SliderCaptcha` 字段 | 滑块验证码（必须验证为 true） |
| `login.vue:93-101` | `<AuthenticationLogin>` 模板 | 提交事件 `authStore.authLogin` |

### 常见 Bug 与排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 选账户后用户名/密码没自动填入 | `dependencies.trigger` 未触发 | `login.vue:52-67` 的 `triggerFields` 数组 |
| 滑块验证通过但提交报错 | `captcha` 规则要求 boolean | `login.vue:84` `z.boolean().refine(v => v)` |
| 提交不触发 loading | 未绑定 `:loading="authStore.loginLoading"` | `login.vue:95` |
| 真实登录失败 | `authStore.authLogin` 内部错误 | 跳到 `#/store/auth` 排查，不在页面层 |

### 修改指南

| 任务 | 位置 | 注意 |
|------|------|------|
| 添加新登录字段 | `formSchema` 数组 `login.vue:32-88` | 模仿已有字段结构 |
| 改账户列表 | `MOCK_USER_OPTIONS` `login.vue:16-29` | 真实登录请改 `authStore` |
| 改默认账户 | `login.vue:45` `.default('vben')` | |
| 关闭滑块验证 | 删除 `login.vue:81-87` 的 captcha 字段 + 改 `submit` 事件 | 不推荐（无验证有安全风险） |
| 改默认密码 | `login.vue:60` 硬编码 `'123456'` | **警告**：所有账户共享同一密码 |

---

## 2. `register.vue` (96行) - 注册页

### 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `register.vue:12` | `const loading = ref(false)` | 提交 loading（**注意：当前未连接到真实 API**） |
| `register.vue:14-82` | `formSchema` | username + password + confirmPassword + agreePolicy |
| `register.vue:25-39` | password 字段 | `passwordStrength: true` 启用密码强度条 |
| `register.vue:33-37` | `renderComponentContent()` | 强度提示文本（来自 `$t`） |
| `register.vue:40-59` | confirmPassword 字段 | **联动验证**：必须等于 password |
| `register.vue:60-80` | agreePolicy 字段 | 隐私政策复选框（必须勾选） |
| `register.vue:84-87` | `handleSubmit()` | **当前只 console.log，没有真实 API 调用** ⚠️ |
| `register.vue:91-95` | 模板 | `@submit="handleSubmit"` |

### 常见 Bug

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 确认密码不验证 | `dependencies.rules` 未触发 | `register.vue:45-56`，确认 `triggerFields: ['password']` |
| 提交后无响应 | `handleSubmit` 未调用 API | `register.vue:84-87` 当前是占位实现 |
| 强度条不显示 | `passwordStrength` 未启用 | `register.vue:28` 必须是 `true` |

### 修改指南

| 任务 | 位置 |
|------|------|
| 接入真实注册 API | `register.vue:84-87` `handleSubmit` 内调用 |
| 改密码强度规则 | 需修改 `@vben/common-ui` 的 `VbenInputPassword` 组件 |
| 增加验证码 | 在 `formSchema` 中添加字段 |

---

## 3. `code-login.vue` (69行) - 手机验证码登录

### 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `code-login.vue:13` | `const CODE_LENGTH = 6` | 验证码长度（**全局唯一来源**，改这里即可） |
| `code-login.vue:15-51` | `formSchema` | phoneNumber + code |
| `code-login.vue:24-30` | phoneNumber 验证 | `/^\d{11}$/` 11位数字 |
| `code-login.vue:32-49` | code 字段 | `VbenPinInput` 组件 + 倒计时 `createText` |
| `code-login.vue:35-41` | `createText(countdown)` | 倒计时文本（"60秒后重发"等） |
| `code-login.vue:46-48` | 验证码长度验证 | `z.string().length(CODE_LENGTH)` |
| `code-login.vue:57-60` | `handleLogin()` | **当前只 console.log** ⚠️ |

### 常见 Bug

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 倒计时一直为 0 | 需调用发送验证码 API 启动倒计时 | 当前 `code-login.vue` **没有发送验证码的 API 调用**（仅 UI） |
| 手机号通过但报"格式错误" | 正则不匹配 | `code-login.vue:27` `/^\d{11}$/` |
| 验证码始终报长度错误 | 输入了空格/横线 | `code-login.vue:46` 严格6位 |

### 修改指南

| 任务 | 位置 |
|------|------|
| 接入发送验证码 API | 在 `code-login.vue` 中添加 `sendCode()` 函数并绑定到 `VbenPinInput` 的 `onSend` 事件 |
| 改验证码长度 | `code-login.vue:13` `CODE_LENGTH` |
| 改手机号正则 | `code-login.vue:27` 替换正则 |

---

## 4. `forget-password.vue` (43行) - 忘记密码

### 关键代码位置

| 行号 | 内容 |
|------|------|
| `forget-password.vue:14-29` | `formSchema`（单字段 email） |
| `forget-password.vue:24-26` | zod 验证：`min(1) + email()` |
| `forget-password.vue:31-34` | `handleSubmit`（**当前是占位 console.log**）⚠️ |

### 修改指南

接入真实密码重置 API：修改 `forget-password.vue:31-34` 的 `handleSubmit`。

---

## 5. `qrcode-login.vue` (10行) - 二维码登录

### 关键代码位置

| 行号 | 内容 |
|------|------|
| `qrcode-login.vue:3` | `import { LOGIN_PATH } from '@vben/constants'` |
| `qrcode-login.vue:9` | `<AuthenticationQrCodeLogin :login-path="LOGIN_PATH" />` |

**无可修改点**（所有逻辑在 `@vben/common-ui` 组件内部）。仅在需要重定向路径时改 `LOGIN_PATH` 的值（在 `@vben/constants` 包中）。

---

## 调试全局提示

1. **登录不跳转**：检查 `authStore.authLogin` 实现（`#/store/auth`）
2. **i18n 文案不显示**：检查 `$t('xxx')` key 是否在 locales 包中存在
3. **样式异常**：样式由 `@vben/common-ui` 共享组件控制，单独覆盖用 `<style scoped>`
4. **滑块验证码失效**：检查 `SliderCaptcha` 是否被正确 import（`login.vue:7`）
