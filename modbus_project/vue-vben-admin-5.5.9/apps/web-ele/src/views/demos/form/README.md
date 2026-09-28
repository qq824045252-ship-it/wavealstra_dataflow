# form/ - 表单演示

> Vben Admin `useVbenForm` 组合式 API 演示。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `basic.vue` | 191 | 基础表单演示（12 个字段 + 抽屉式） |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `basic.vue:1-9` | imports | `useVbenForm` / `useVbenDrawer` / `getAllMenusApi` / `ElMessage` |
| `basic.vue:11-156` | `useVbenForm` 配置 | **表单核心**（commonConfig / layout / handleSubmit / schema） |
| `basic.vue:21-23` | `handleSubmit` | **当前只 ElMessage 显示**（不调用 API） |
| `basic.vue:24-155` | `schema` | 12 个表单项 |
| `basic.vue:26-29` | IconPicker | 图标选择器 |
| `basic.vue:31-49` | ApiSelect | **API 加载下拉选项**（`getAllMenusApi`） |
| `basic.vue:50-65` | ApiTreeSelect | API 加载树形 |
| `basic.vue:66-70` | Input | |
| `basic.vue:71-75` | InputNumber | |
| `basic.vue:76-89` | RadioGroup | |
| `basic.vue:90-101` | RadioButton | `isButton: true` |
| `basic.vue:102-109` | CheckboxGroup | |
| `basic.vue:110-123` | CheckboxGroup (render) | 使用 `renderComponentContent` |
| `basic.vue:124-136` | CheckButton | `isButton: true` |
| `basic.vue:137-141` | DatePicker | |
| `basic.vue:142-154` | Select | |
| `basic.vue:158` | `useVbenDrawer` | 抽屉 |
| `basic.vue:159-171` | `setFormValues()` | **填充示例值**（点击"设置表单值"按钮触发） |
| `basic.vue:174-190` | 模板 | `<Page>` + `<Drawer>` + `<ElCard>` |

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| ApiSelect 加载失败 | `getAllMenusApi` 后端问题 | 检查 `#/api` 目录中的实现 |
| 抽屉打不开 | `drawerApi` 未正确解构 | `basic.vue:158` |
| 表单提交无响应 | `handleSubmit` 内部错误 | `basic.vue:21-23` 当前是 `ElMessage.success` |
| 字段不显示 | schema component 名错误 | 检查 `#/adapter/form.ts` 是否注册 |

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加新字段 | `schema` 数组 `basic.vue:24-155` |
| 接入真实提交 API | `handleSubmit` `basic.vue:21-23` |
| 修改示例值 | `setFormValues` `basic.vue:159-171` |
| 修改布局 | `layout: 'horizontal'` `basic.vue:18` |
| 改用 3 列布局 | 取消注释 `basic.vue:20` |

## 依赖

- `@vben/common-ui` - `Page` / `useVbenDrawer`
- `#/adapter/form` - `useVbenForm` 适配器
- `#/api` - `getAllMenusApi` 菜单数据接口
- `element-plus` - UI 组件
