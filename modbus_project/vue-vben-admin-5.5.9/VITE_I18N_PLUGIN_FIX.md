# @intlify/unplugin-vue-i18n 版本兼容性问题修复

## 问题描述

运行 `pnpm dev:ele` 启动开发服务器时，出现以下错误：

```
TypeError: (0 , _unplugin.createVitePlugin) is not a function
    at C:/Users/user/Desktop/modbus_project/vue-vben-admin-5.5.9/node_modules/.pnpm/@intlify+unplugin-vue-i18n@_4627569c39f451387989f127f9524ae7/node_modules/@intlify/unplugin-vue-i18n/lib/vite.mjs:18:63
```

## 根本原因

`@intlify/unplugin-vue-i18n` 版本 ^6.0.8 与项目中的 `unplugin` 包版本不兼容。

### 详细分析

1. **依赖冲突**：项目中存在多个 `unplugin` 版本
   - unplugin@1.1.0 (由 @intlify/unplugin-vue-i18n@5.3.0 依赖)
   - unplugin@2.3.2 (由 unplugin-element-plus@0.10.0 依赖)
   - unplugin@2.3.11 (由 unctx@2.5.0 依赖)
   - unplugin@3.0.0 (由 unimport@6.3.0 依赖)

2. **API 变更**：v6.0.8 版本的 @intlify/unplugin-vue-i18n 依赖于较旧的 unplugin API
   - 错误发生在 `@intlify/unplugin-vue-i18n/lib/vite.mjs:18:63`
   - 尝试调用 `createVitePlugin` 函数，但该函数在新版 unplugin 中不存在或导出方式不同

3. **pnpm overrides 配置**：原配置为 `unplugin: ">=2.0.0"`，强制使用较新版本，导致与 v6.0.8 不兼容

## 解决方案

将 `@intlify/unplugin-vue-i18n` 升级到最新版本 ^11.2.3，该版本已适配 unplugin 2.x/3.x 的 API。

### 修改文件

**pnpm-workspace.yaml**
```yaml
catalog:
  '@intlify/core-base': ^11.1.7
  '@intlify/unplugin-vue-i18n': ^11.2.3  # 从 ^6.0.8 升级

pnpm:
  overrides:
    unplugin: ">=2.0.0"  # 保持原有配置
```

**internal/vite-config/src/plugins/index.ts**
```typescript
import viteVueI18nPlugin from '@intlify/unplugin-vue-i18n/vite';  // 保持原有导入方式
```

### 执行步骤

1. 修改 `pnpm-workspace.yaml` 中的版本号
2. 运行 `pnpm install` 更新依赖
3. 运行 `pnpm dev:ele` 启动开发服务器

## 验证结果

开发服务器成功启动：
```
VITE v6.4.2  ready in 2662 ms
➜  Local:   http://localhost:5777/
➜  Network: http://192.0.2.70:5777/
```

## 经验总结

1. **版本兼容性**：当使用 monorepo 和 pnpm workspace 时，包版本兼容性问题更加突出
2. **依赖冲突**：多个包依赖不同版本的同一个库时，需要仔细检查兼容性
3. **升级策略**：遇到 API 不兼容问题时，优先考虑升级到最新版本而非降级
4. **错误定位**：错误信息中的文件路径和行号可以帮助快速定位问题所在的包和位置

## 相关信息

- 错误发生时间：2026-05-21
- 修复时间：2026-05-21
- 项目版本：vue-vben-admin 5.5.9
- Node 版本：>=20.10.0
- pnpm 版本：>=9.12.0
