# _core/ - 核心页面

> 应用程序基础页面（认证 + 错误状态 + 关于页）。这些是布局中必须存在的页面。

## 目录速查

| 子目录 | 行数总和 | 关键文件 | 作用 |
|--------|----------|----------|------|
| `about/` | 9 | `index.vue:1-9` | 关于页（不可修改） |
| `authentication/` | 320 | `login.vue` / `register.vue` / `code-login.vue` / `forget-password.vue` / `qrcode-login.vue` | 认证流程 |
| `fallback/` | 43 | 5个错误页 | 404/403/500/offline/coming-soon |

## 子目录 README 索引

- [authentication/README.md](./authentication/README.md) - 登录、注册、验证码登录等（**有详细行号和 bug 排查**）
- [fallback/README.md](./fallback/README.md) - 错误页面集合
- [about/README.md](./about/README.md) - 关于页面

## 重要约定

1. **几乎所有 UI 由 `@vben/common-ui` 提供**：
   - 认证：`AuthenticationLogin` / `AuthenticationRegister` / `AuthenticationForgetPassword` / `AuthenticationQrCodeLogin` / `AuthenticationCodeLogin`
   - 错误：`Fallback`
   - 关于：`About`
2. **认证状态由 `useAuthStore` (`#/store/auth`) 管理**
3. **i18n 通过 `$t('authentication.xxx')` 实现**，所有 key 必须在 locales 包中定义
4. **修改认证流程时**：建议同步修改 `register.vue` / `code-login.vue` / `forget-password.vue` 的 `handleSubmit` —— **目前这三个都是占位 console.log，需要真实接入 API**

## Debug 速查

| 问题 | 查看位置 |
|------|----------|
| 登录跳转失败 | `authStore.authLogin` (在 `#/store/auth`) |
| 表单验证不通过 | 各页面的 `formSchema` 中的 `rules` 字段（zod schema） |
| 路由不匹配 | `router/routes/core.ts` |
| i18n 文案不显示 | `apps/web-ele/src/locales/` |
| 共享组件 props 错误 | `@vben/common-ui` 组件库文档 |

## 修改影响范围警告

| 修改内容 | 影响 |
|----------|------|
| 改 `login.vue` 的 `MOCK_USER_OPTIONS` | 调试时登录账户列表变化 |
| 改 `login.vue` 的 `formSchema` 字段顺序 | 登录页 UI 顺序 |
| 改 `register.vue` 的 `handleSubmit` | 注册流程是否真实生效 |
| 改 `code-login.vue` 的 `CODE_LENGTH` | 验证码长度（`register.vue` 和 `login.vue` 不受影响） |
| 在 `fallback/` 添加新文件 | 需在 `router/routes` 同步注册 |

## 不推荐修改

- 不要修改 `defineOptions({ name: 'Xxx' })` 的 name，会影响调试和路由 name
- 不要硬编码真实密码到 `login.vue:60`（生产环境会被扫描）
