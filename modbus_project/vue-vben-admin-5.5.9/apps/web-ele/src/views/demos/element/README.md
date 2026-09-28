# element/ - Element Plus 演示

> Element Plus UI 组件的演示页面。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | 117 | Element Plus 组件集合演示 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:1-14` | imports | 7个 Element Plus 组件 + `Page` 共享容器 |
| `index.vue:16` | `type NotificationType` | 通知类型联合 |
| `index.vue:18-36` | 4 个 ElMessage 函数 | `info()` / `error()` / `warning()` / `success()` |
| `index.vue:38-44` | `notify(type)` | **ElNotification 通用函数** |
| `index.vue:45-52` | `tableData` | 静态表格数据（6行） |
| `index.vue:54-56` | `segmentedValue` / `segmentedOptions` | 分段控制器 |
| `index.vue:60-116` | 模板 | 6个 ElCard（按钮/Message/Notification/Segmented/V-Loading/Table） |

## 调试 / 修改

- **添加新组件演示**：复制现有 `ElCard` 块（`index.vue:65-114` 任选一个作为模板）
- **修改演示文案**：直接编辑对应 ElCard 的内容
- **替换为实际业务**：注意这只是演示，**生产代码不要在这里改**

## 依赖

- `element-plus` - UI 库
- `@vben/common-ui` 的 `Page` 组件（带 title + description）
