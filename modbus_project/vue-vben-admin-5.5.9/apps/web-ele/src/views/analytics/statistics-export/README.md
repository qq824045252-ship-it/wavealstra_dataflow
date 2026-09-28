# statistics-export/ - 报表导出

> 生产统计报表导出中心。**注意：此页面与 `analytics/data-statistics` 的功能部分重叠**，但本页面专门处理多种格式导出。

## 文件

| 文件 | 行数 | 说明 |
|------|------|------|
| `index.vue` | ~926 | 报表导出中心页面 |

## 关键代码位置

| 行号 | 内容 | 用途 |
|------|------|------|
| `index.vue:1-5` | imports | 仅依赖 `#/api/config`（`buildApiUrl`） |
| `index.vue:6-32` | 状态变量 | `selectedFormat` / `startDate` / `endDate` / `exporting` |
| `index.vue:21-24` | `exportFormats` | 导出格式：CSV / PDF |
| `index.vue:42-65` | `lineGroups` | 产线分组（与 data-statistics 同步） |
| `index.vue:78` | `selectedLines` | 选中的产线（数组） |
| `index.vue:80-114` | `setQuickRange()` | 快捷日期范围 |
| `index.vue:117-143` | `checkApiConnection()` | API 检测（**注意：在文件顶层调用，页面加载即执行**） |
| `index.vue:146` | `checkApiConnection()` | **顶层立即执行**（不是 onMounted）⚠️ |
| `index.vue:148-206` | `handleExport()` | **导出主入口**（CSV/PDF 分发） |
| `index.vue:209-269` | `handleStreamExport()` | **CSV 流式导出**（同步） |
| `index.vue:272-320` | `handleBackgroundExport()` | **Excel/PDF 异步导出**（任务轮询） |
| `index.vue:323-407` | `handleDailyReportExport()` | 日报表导出（今日/昨日） |
| `index.vue:410-489` | `handleWeeklyReportExport()` | 周报表导出 |
| `index.vue:492-572` | `handleMonthlyReportExport()` | 月报表导出（用 `startDate.slice(0,7)` 取月份） |
| `index.vue:575-` | `pollExportProgress(taskId)` | **轮询导出任务**（每2秒） |
| `index.vue:754` | `<form @submit.prevent="handleExport">` | 导出表单 |

## 导出流程

### CSV 导出（流式）
```
handleExport() (148)
  → handleStreamExport() (209)
    → POST /api/reports/export (同步模式)
      → blob 下载
```

### PDF 导出（异步）
```
handleExport() (148)
  → 校验 activeRange 必填
    → switch(activeRange) 分发：
      - today/yesterday → handleDailyReportExport() (323)
      - week → handleWeeklyReportExport() (410)
      - month → handleMonthlyReportExport() (492)
        → POST /api/reports/generate/{daily|weekly|monthly}
          → GET /api/reports/download/{type}/{filename}
            → blob 下载
```

### Excel 导出（异步 + 轮询）
```
handleExport() (148) (当前未在 handleExport 中调用)
  → handleBackgroundExport() (272)
    → POST /api/reports/export (async_mode: true)
      → 获得 taskId
        → pollExportProgress() 每2秒轮询进度
          → 完成后下载
```

## 关键 Bug 排查

| 现象 | 原因 | 排查位置 |
|------|------|----------|
| 页面加载时报"未连接" | `checkApiConnection()` 在顶层执行 | `index.vue:146`（可改为 `onMounted`） |
| CSV 导出文件名带错 | 日期格式 | `index.vue:241-243` `replaceAll('-', '')` |
| PDF 导出提示"选择快捷时间范围" | 自定义日期范围不允许 PDF | `index.vue:175-181`（仅CSV支持自定义） |
| 异步导出卡住 | 轮询未停止 | `index.vue:583-588` `clearInterval` |
| "Failed to fetch" 错误 | 后端未启动 | `index.vue:260-263` 友好提示 |
| 周报表日期不对 | 用了 `startDate/endDate` 作为周范围 | `index.vue:429-430` |
| 月报表月份不对 | 用了 `startDate.slice(0,7)` | `index.vue:501` |
| 导出时 loading 不消失 | `exporting.value` 未在 finally 重置 | 检查 `index.vue:251-253, 315-318, 392-394` 等所有 finally |

## 已知问题

1. **Excel 导出入口未在 `handleExport` 中调用** - 当前 `handleExport` 只分发 CSV / 日 / 周 / 月报表，**没有走 Excel 异步导出** (`handleBackgroundExport` 未被引用)
2. **API 连接检测在顶层执行** (`index.vue:146`)，应改为 `onMounted`
3. **错误处理重复** - 每个 handler 都有相同的 `Failed to fetch` 处理，应抽取

## 修改指南

| 任务 | 位置 |
|------|------|
| 添加新的导出格式 | `exportFormats` `index.vue:21-24` + `handleExport` 分支 `index.vue:170-205` |
| 修改导出文件名 | 各 handle 函数中的 `a.download = ...` |
| 接入 Excel 异步导出 | `handleExport` 中添加 `selectedFormat === 'excel'` 分支，调用 `handleBackgroundExport` |
| 修改默认产线 | `defaultSelected` `index.vue:68-77` |
| 修改轮询频率 | `index.vue:576` `setInterval` 间隔（当前 2000ms） |
| 修复顶层 API 检测 | `index.vue:146` → 移到 `onMounted` |

## 修改影响范围

| 修改 | 影响 |
|------|------|
| 改 `selectedFormat` 默认值 | 用户首次进入的导出格式 |
| 改 `lineGroups` | 前端显示的产线分组下拉 |
| 改 `quickRanges` | 快捷日期选项 |
| 改 `handleExport` 分发逻辑 | 所有导出流程 |
