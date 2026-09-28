# 统计报表导出组件 - 代码索引文档

## 1. 组件基本信息

| 属性         | 值                                                |
| ------------ | ------------------------------------------------- |
| **组件名称** | statistics-export                                 |
| **文件路径** | `src/views/analytics/statistics-export/index.vue` |
| **组件功能** | 生产统计报表导出中心                              |
| **代码行数** | 926 行                                            |
| **技术栈**   | Vue 3 + TypeScript + Composition API              |
| **UI 框架**  | Tailwind CSS + Element Plus（样式类）             |

### 功能概述

本组件是一个完整的生产统计报表导出中心，支持以下核心功能：

- **多格式导出支持**：CSV、PDF 格式报表导出
- **日期范围选择**：自定义日期范围或快捷时间选择（今日/昨日/本周/本月）
- **多产线选择**：按业务类型分组的多产线选择（太空包、纸袋、灌充）
- **异步导出任务管理**：后台异步生成报表，避免大数据量卡死
- **导出进度实时显示**：实时显示导出进度和状态
- **报表类型**：日报表、周报表、月报表导出

---

## 2. 目录结构

```
src/views/analytics/statistics-export/
├── index.vue                 # 主组件文件（本文档分析对象）
└── [组件私有资源]

src/views/docs/analytics/
└── statistics-export.md      # 本文档
```

### 相关依赖文件

```
src/
├── api/
│   └── config.ts             # API 配置，提供 buildApiUrl 函数
└── views/analytics/
    └── statistics-export/
        └── index.vue         # 本组件
```

---

## 3. Import 依赖

### 3.1 Vue 核心依赖

| 模块  | 来源  | 用途           |
| ----- | ----- | -------------- |
| `ref` | `vue` | 响应式数据定义 |

### 3.2 项目内部依赖

| 模块          | 来源           | 用途              |
| ------------- | -------------- | ----------------- |
| `buildApiUrl` | `#/api/config` | 构建 API 请求 URL |

### 3.3 导入代码

```typescript
import { ref } from 'vue';
import { buildApiUrl } from '#/api/config';
```

---

## 4. Ref/Reactive 变量表格

### 4.1 响应式状态变量

| 变量名 | 类型 | 初始值 | 用途说明 |
| --- | --- | --- | --- |
| `showApiInfo` | `Ref<boolean>` | `false` | 控制 API 信息折叠面板的显示/隐藏 |
| `selectedFormat` | `Ref<string>` | `'csv'` | 当前选中的导出格式（csv/pdf） |
| `activeRange` | `Ref<string>` | `''` | 当前激活的快捷时间范围 |
| `apiBaseUrl` | `Ref<string>` | `'/api'` | API 基础 URL 地址 |
| `startDate` | `Ref<string>` | 当前日期 | 导出开始日期（YYYY-MM-DD） |
| `endDate` | `Ref<string>` | 当前日期 | 导出结束日期（YYYY-MM-DD） |
| `exporting` | `Ref<boolean>` | `false` | 是否正在导出中（控制加载状态） |
| `exportStatus` | `Ref<string>` | `''` | 导出状态文本描述 |
| `exportProgress` | `Ref<number>` | `0` | 导出进度百分比（0-100） |
| `apiConnected` | `Ref<boolean>` | `false` | API 连接状态 |
| `selectedLines` | `Ref<string[]>` | 默认全部 | 选中的产线代码数组 |

### 4.2 常量配置

| 常量名 | 类型 | 值 | 用途说明 |
| --- | --- | --- | --- |
| `exportFormats` | `Array<{value, label}>` | csv/pdf | 导出格式选项列表 |
| `quickRanges` | `Array<{value, label}>` | today/yesterday/week/month | 快捷时间范围选项 |
| `lineGroups` | `Array<{label, value, lines}>` | 产线分组配置 | 产线按业务类型分组 |
| `defaultSelected` | `string[]` | 8个产线代码 | 默认选中的产线 |

---

## 5. Computed 计算属性

**本组件未使用 computed 计算属性。**

所有状态管理均通过 `ref` 实现，数据转换通过函数直接处理。

---

## 6. Function 详细说明

### 6.1 工具函数

#### `formatDateLocal(date: Date): string`

**功能**：将 Date 对象格式化为本地日期字符串（YYYY-MM-DD）

**参数**：| 参数名 | 类型 | 说明 | |--------|------|------| | `date` | `Date` | JavaScript Date 对象 |

**返回值**：`string` - 格式化后的日期字符串（YYYY-MM-DD）

**实现逻辑**：

1. 获取年份
2. 获取月份（+1 补偿，补零到 2 位）
3. 获取日期（补零到 2 位）
4. 拼接为 `YYYY-MM-DD` 格式

**使用位置**：

- 初始化 `startDate` 和 `endDate`
- `setQuickRange` 函数中设置日期
- `handleDailyReportExport` 中格式化报表日期

---

### 6.2 核心功能函数

#### `setQuickRange(type: string): void`

**功能**：根据快捷时间类型设置日期范围

**参数**：| 参数名 | 类型 | 说明 | |--------|------|------| | `type` | `string` | 时间类型：'today'/'yesterday'/'week'/'month' |

**处理逻辑**：

| 类型        | 开始日期 | 结束日期 |
| ----------- | -------- | -------- |
| `today`     | 今天     | 今天     |
| `yesterday` | 昨天     | 昨天     |
| `week`      | 本周一   | 今天     |
| `month`     | 本月1日  | 今天     |

**副作用**：

- 更新 `startDate` 和 `endDate`
- 更新 `activeRange` 为当前类型

---

#### `checkApiConnection(): Promise<void>`

**功能**：检测后端 API 服务连接状态

**调用时机**：

- 页面加载时自动调用
- 用户点击"检测"按钮时手动调用

**实现细节**：

1. 使用 `AbortController` 设置 3 秒超时
2. 调用 `/docs` 接口检测服务状态
3. 更新 `apiBaseUrl` 和 `apiConnected` 状态
4. 控制台输出连接结果

**错误处理**：

- 超时或连接失败时，`apiConnected` 设为 `false`
- 控制台输出错误信息

---

#### `handleExport(): void`

**功能**：导出按钮主处理函数，根据格式和类型分发到具体导出逻辑

**前置检查**：

1. 防止重复提交（`exporting` 状态检查）
2. API 连接状态检查
3. 参数验证

**分发逻辑**：

```
handleExport
├── 格式 = CSV → handleStreamExport (流式同步导出)
└── 格式 = PDF
    ├── 快捷范围 = month → handleMonthlyReportExport
    ├── 快捷范围 = today/yesterday → handleDailyReportExport
    └── 快捷范围 = week → handleWeeklyReportExport
```

**限制条件**：

- PDF 导出必须选择快捷时间范围，不支持自定义日期范围

---

#### `handleStreamExport(config: any): Promise<void>`

**功能**：CSV 流式导出（同步模式，立即下载）

**适用场景**：大数据量 CSV 导出，使用流式传输避免内存溢出

**流程**：

1. 设置导出状态为"正在生成 CSV 文件..."
2. 调用 `/api/reports/export`（`async_mode: false`）
3. 接收响应并转换为 Blob
4. 创建下载链接，自动下载 zip 文件
5. 文件名格式：`生产报表_YYYYMMDD_YYYYMMDD.zip`
6. 2秒后重置导出状态

**API 请求参数**：

```json
{
  "sub_tables": [...],
  "start_time": "YYYY-MM-DDTHH:mm:ss",
  "end_time": "YYYY-MM-DDTHH:mm:ss",
  "format": "csv",
  "async_mode": false
}
```

**错误处理**：

- 网络错误（Failed to fetch）提示用户检查后端的启动状态
- HTTP 错误显示具体状态码

---

#### `handleBackgroundExport(config: any): Promise<void>`

**功能**：后台异步导出（用于 Excel/PDF，避免大数据量卡死）

**适用场景**：需要后台处理的复杂报表生成

**流程**：

1. 设置导出状态为"正在创建导出任务..."
2. 调用 `/api/reports/export`（`async_mode: true`）
3. 获取返回的 `taskId`
4. 调用 `pollExportProgress` 开始轮询进度

**API 请求参数**：

```json
{
  "sub_tables": [...],
  "start_time": "...",
  "end_time": "...",
  "format": "excel/pdf",
  "async_mode": true
}
```

**注意**：当前代码中 PDF 导出实际走的是专用报表接口，此函数为通用异步导出框架。

---

#### `handleDailyReportExport(): Promise<void>`

**功能**：日报表导出（今日/昨日）

**适用场景**：生成格式化的日报表 PDF

**流程**：

1. 根据 `activeRange` 确定报表日期
   - `yesterday` → 昨天日期
   - `today` → 今天日期
2. 调用 `/api/reports/generate/daily`
3. 等待生成完成后，调用 `/api/reports/download/daily/{filename}` 下载

**API 请求参数**：

```json
{
  "sub_tables": [...],
  "report_date": "YYYY-MM-DD"
}
```

**进度更新**：

- 50%：报表生成中
- 90%：正在下载文件
- 100%：导出成功

---

#### `handleWeeklyReportExport(): Promise<void>`

**功能**：周报表导出

**适用场景**：生成格式化的周报表 PDF

**流程**：

1. 使用当前选择的日期范围作为周的起止日期
2. 调用 `/api/reports/generate/weekly`
3. 等待生成完成后，调用 `/api/reports/download/weekly/{filename}` 下载

**API 请求参数**：

```json
{
  "sub_tables": [...],
  "start_date": "YYYY-MM-DD",
  "end_date": "YYYY-MM-DD"
}
```

---

#### `handleMonthlyReportExport(): Promise<void>`

**功能**：月报表导出

**适用场景**：生成格式化的月报表 PDF

**流程**：

1. 从 `startDate` 提取年月（YYYY-MM）
2. 调用 `/api/reports/generate/monthly`
3. 等待生成完成后，调用 `/api/reports/download/monthly/{filename}` 下载

**API 请求参数**：

```json
{
  "sub_tables": [...],
  "report_month": "YYYY-MM"
}
```

---

#### `pollExportProgress(taskId: string, config: any): void`

**功能**：轮询查询后台导出任务进度（每 2 秒查询一次）

**参数**：| 参数名 | 类型 | 说明 | |--------|------|------| | `taskId` | `string` | 导出任务 ID | | `config` | `any` | 导出配置（包含 format 等信息） |

**流程**：

1. 每 2 秒调用 `/api/reports/export/status/{taskId}`
2. 更新 `exportProgress` 和 `exportStatus`
3. 根据返回状态处理：
   - `completed`：下载文件，清理轮询
   - `failed`：显示错误，清理轮询
   - `pending/processing`：继续轮询

**下载处理**：

- 使用 `fetch + blob` 方式下载，避免页面跳转
- 文件命名：`生产报表_YYYYMMDD_YYYYMMDD.{ext}`
- 支持格式映射：excel→xlsx, pdf→pdf, csv→csv

**清理机制**：

- 使用 `setInterval` + `clearInterval` 管理轮询
- 任何错误/完成状态都会清理轮询器

---

## 7. Watch 监听器

**本组件未使用 watch 监听器。**

所有交互通过事件处理器（click、submit 等）直接响应。

---

## 8. 生命周期钩子

**本组件未显式使用生命周期钩子（onMounted 等）。**

### 隐式生命周期行为

| 时机           | 行为                                                       |
| -------------- | ---------------------------------------------------------- |
| **组件加载时** | 自动调用 `checkApiConnection()` 检测 API 状态（第 146 行） |
| **组件卸载时** | 无特殊处理（轮询会在导出完成后自动清理）                   |

---

## 9. Template 结构

### 9.1 整体布局

```vue
<template>
  <div class="space-y-4 px-4 md:px-6">
    <!-- Page Header -->
    <!-- Main Content -->
  </div>
</template>
```

### 9.2 详细结构

```
├─ Page Header
│  ├─ 标题：统计报表导出
│  └─ 描述：生成和导出详细的生产统计报表
│
├─ Main Content (grid grid-cols-1)
│  └─ Form Section
│     ├─ 报表配置 Card
│     │  ├─ Header: 标题 + API 状态指示器 + 检测按钮
│     │  └─ API 信息折叠面板（显示端点信息）
│     │
│     └─ Form (@submit.prevent="handleExport")
│        ├─ 日期范围选择（开始日期 / 结束日期）
│        ├─ 快捷时间选择（今日/昨日/本周/本月）
│        ├─ 产线选择（按业务类型分组）
│        │  ├─ 太空包组：CP5-1#, CP5-2#, CP5-3#, CP3#, SSP1#, SSP2#
│        │  ├─ 纸袋组：PBP
│        │  └─ 灌充组：THF
│        ├─ 导出格式选择（CSV / PDF）
│        ├─ 进度显示面板（导出中时显示）
│        │  ├─ 加载动画 + 状态文本
│        │  ├─ 进度条
│        │  └─ 进度百分比
│        └─ 导出按钮
```

### 9.3 关键模板元素

| 区域 | 绑定事件/数据 | 说明 |
| --- | --- | --- |
| API 状态指示器 | `apiConnected` | 动态样式：在线(绿色)/离线(红色) |
| 检测按钮 | `@click="checkApiConnection"` | 手动检测 API 状态 |
| API 信息折叠 | `showApiInfo` | 展开/收起 API 端点信息 |
| 日期输入 | `v-model="startDate"` / `v-model="endDate"` | 双向绑定日期 |
| 快捷时间按钮 | `@click="setQuickRange(option.value)"` | 设置快捷日期范围 |
| 产线复选框 | `v-model="selectedLines"` | 多选产线 |
| 格式按钮 | `@click="selectedFormat = format.value"` | 选择导出格式 |
| 进度面板 | `v-if="exporting"` | 条件渲染进度显示 |
| 导出按钮 | `type="submit"` / `:disabled="exporting"` | 提交表单/禁用状态 |

---

## 10. 接口定义

### 10.1 内部数据类型

```typescript
// 导出格式选项
interface ExportFormat {
  value: 'csv' | 'pdf';
  label: string;
}

// 快捷时间范围选项
interface QuickRange {
  value: 'today' | 'yesterday' | 'week' | 'month';
  label: string;
}

// 产线定义
interface Line {
  label: string; // 显示名称，如 "CP5-1#"
  value: string; // 值，如 "cp5_1"
}

// 产线分组
interface LineGroup {
  label: string; // 分组名称，如 "太空包"
  value: string; // 分组标识，如 "spacePouch"
  lines: Line[]; // 产线列表
}

// 导出配置
interface ExportConfig {
  format: string;
  start_time: string; // ISO 格式：YYYY-MM-DDTHH:mm:ss
  end_time: string;
  sub_tables: string[]; // 选中的产线代码数组
}

// 导出任务状态响应
interface ExportStatusResponse {
  status: 'pending' | 'processing' | 'completed' | 'failed';
  progress: number; // 0-100
  message: string;
  download_url?: string;
  error?: string;
}

// 报表生成响应
interface ReportGenerateResponse {
  success: boolean;
  filename: string;
  message?: string;
}
```

---

## 11. API 调用列表（详细）

### 11.1 API 端点汇总

| 端点 | 方法 | 用途 | 调用函数 |
| --- | --- | --- | --- |
| `/docs` | HEAD | 检测 API 连接状态 | `checkApiConnection` |
| `/api/reports/export` | POST | CSV 流式导出 | `handleStreamExport` |
| `/api/reports/export` | POST | 后台异步导出（创建任务） | `handleBackgroundExport` |
| `/api/reports/export/status/{taskId}` | GET | 查询导出任务进度 | `pollExportProgress` |
| `/api/reports/generate/daily` | POST | 生成日报表 | `handleDailyReportExport` |
| `/api/reports/generate/weekly` | POST | 生成周报表 | `handleWeeklyReportExport` |
| `/api/reports/generate/monthly` | POST | 生成月报表 | `handleMonthlyReportExport` |
| `/api/reports/download/daily/{filename}` | GET | 下载日报表 | `handleDailyReportExport` |
| `/api/reports/download/weekly/{filename}` | GET | 下载周报表 | `handleWeeklyReportExport` |
| `/api/reports/download/monthly/{filename}` | GET | 下载月报表 | `handleMonthlyReportExport` |
| `/api/reports/download/{path}` | GET | 下载异步导出文件 | `pollExportProgress` |

### 11.2 详细接口说明

#### 检测 API 连接

```http
HEAD /docs
```

**响应**：

- `200 OK` - 服务正常
- 其他/超时 - 服务异常

---

#### CSV 流式导出

```http
POST /api/reports/export
Content-Type: application/json

{
  "sub_tables": ["cp5_1", "cp5_2", ...],
  "start_time": "2024-01-01T00:00:00",
  "end_time": "2024-01-31T23:59:59",
  "format": "csv",
  "async_mode": false
}
```

**响应**：`application/octet-stream` - ZIP 文件流

---

#### 后台异步导出（创建任务）

```http
POST /api/reports/export
Content-Type: application/json

{
  "sub_tables": [...],
  "start_time": "...",
  "end_time": "...",
  "format": "excel" | "pdf",
  "async_mode": true
}
```

**响应**：

```json
{
  "task_id": "uuid-string"
}
```

---

#### 查询导出进度

```http
GET /api/reports/export/status/{task_id}
```

**响应**：

```json
{
  "status": "pending" | "processing" | "completed" | "failed",
  "progress": 50,
  "message": "正在处理数据...",
  "download_url": "/api/reports/download/..."
}
```

---

#### 生成日报表

```http
POST /api/reports/generate/daily
Content-Type: application/json

{
  "sub_tables": [...],
  "report_date": "2024-01-15"
}
```

**响应**：

```json
{
  "success": true,
  "filename": "daily_report_20240115.pdf"
}
```

---

#### 生成周报表

```http
POST /api/reports/generate/weekly
Content-Type: application/json

{
  "sub_tables": [...],
  "start_date": "2024-01-01",
  "end_date": "2024-01-07"
}
```

---

#### 生成月报表

```http
POST /api/reports/generate/monthly
Content-Type: application/json

{
  "sub_tables": [...],
  "report_month": "2024-01"
}
```

---

#### 下载报表文件

```http
GET /api/reports/download/daily/{filename}
GET /api/reports/download/weekly/{filename}
GET /api/reports/download/monthly/{filename}
```

**响应**：`application/octet-stream` - PDF 文件流

---

## 12. 导出流程说明

### 12.1 CSV 导出流程

```
用户点击导出
    │
    ▼
handleExport() ──格式=CSV──┐
    │                      │
    ▼                      │
handleStreamExport() <─────┘
    │
    ├── 设置状态：exporting=true
    │
    ├── POST /api/reports/export (async_mode=false)
    │
    ├── 接收响应 Blob
    │
    ├── 创建下载链接
    │   └── 文件名：生产报表_YYYYMMDD_YYYYMMDD.zip
    │
    ├── 自动触发下载
    │
    └── 2秒后重置状态
```

### 12.2 PDF 日报表导出流程

```
用户点击导出
    │
    ├── 格式=PDF ──┐
    │              │
    ▼              │
handleExport()    │
    │              │
    ├── 快捷范围=today/yesterday
    │              │
    ▼              │
handleDailyReportExport() <──┘
    │
    ├── 设置状态：exporting=true, progress=0
    │
    ├── 确定报表日期
    │
    ├── POST /api/reports/generate/daily
    │
    ├── 等待生成完成
    │   └── progress=50
    │
    ├── GET /api/reports/download/daily/{filename}
    │   └── progress=90
    │
    ├── 创建下载链接
    │   └── 使用服务器返回的文件名
    │
    ├── 自动触发下载
    │   └── progress=100
    │
    └── 2秒后重置状态
```

### 12.3 后台异步导出流程（通用框架）

```
用户点击导出
    │
    ▼
handleBackgroundExport()
    │
    ├── 设置状态：exporting=true
    │
    ├── POST /api/reports/export (async_mode=true)
    │   └── 返回 task_id
    │
    ▼
pollExportProgress(task_id)
    │
    ├── 每2秒 GET /api/reports/export/status/{task_id}
    │
    ├── 更新 progress 和 status
    │
    ├── 状态判断
    │   ├── completed ──> 下载文件 ──> 清理轮询
    │   ├── failed ─────> 显示错误 ──> 清理轮询
    │   └── pending/     继续轮询
    │       processing
    │
    └── 错误或完成都清理轮询
```

---

## 13. 依赖关系图

### 13.1 模块依赖

```
┌─────────────────────────────────────────────────────────────┐
│                     statistics-export/index.vue              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐                                           │
│  │     vue      │ <── ref                                   │
│  └──────────────┘                                           │
│         ▲                                                    │
│         │                                                    │
│  ┌──────────────┐                                           │
│  │  #/api/config │ <── buildApiUrl                          │
│  └──────────────┘                                           │
│                                                              │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                        后端 API 服务                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─────────────────────────────────────────────────────────┐│
│  │              /api/reports/export                        ││
│  │  • POST: 流式导出 (async_mode=false)                    ││
│  │  • POST: 异步导出 (async_mode=true)                     ││
│  └─────────────────────────────────────────────────────────┘│
│                                                              │
│  ┌─────────────────────────────────────────────────────────┐│
│  │              /api/reports/export/status/{taskId}        ││
│  │  • GET: 查询导出进度                                     ││
│  └─────────────────────────────────────────────────────────┘│
│                                                              │
│  ┌─────────────────────────────────────────────────────────┐│
│  │              /api/reports/generate/*                    ││
│  │  • POST /daily: 生成日报表                              ││
│  │  • POST /weekly: 生成周报表                             ││
│  │  • POST /monthly: 生成月报表                            ││
│  └─────────────────────────────────────────────────────────┘│
│                                                              │
│  ┌─────────────────────────────────────────────────────────┐│
│  │              /api/reports/download/*                    ││
│  │  • GET: 下载各类报表文件                                 ││
│  └─────────────────────────────────────────────────────────┘│
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 13.2 函数调用关系

```
checkApiConnection <────────┬── 页面加载时自动调用
                            └── 用户点击检测按钮

handleExport ──┬── 格式=CSV ────> handleStreamExport
               │
               ├── 快捷范围=month ────> handleMonthlyReportExport
               │
               ├── 快捷范围=today/yesterday ────> handleDailyReportExport
               │
               └── 快捷范围=week ────> handleWeeklyReportExport

handleBackgroundExport ────> pollExportProgress (轮询进度)
```

---

## 14. 注意事项

### 14.1 使用限制

| 限制项 | 说明 |
| --- | --- |
| **PDF 日期范围** | PDF 导出必须使用快捷时间范围（今日/昨日/本周/本月），不支持自定义日期范围 |
| **CSV 格式** | CSV 支持自定义日期范围，使用流式下载 |
| **防重复提交** | 导出过程中按钮禁用，防止重复提交 |
| **API 依赖** | 必须确保后端服务已启动，否则无法导出 |

### 14.2 产线代码映射

| 显示名称 | 代码值  | 分组   |
| -------- | ------- | ------ |
| CP5-1#   | `cp5_1` | 太空包 |
| CP5-2#   | `cp5_2` | 太空包 |
| CP5-3#   | `cp5_3` | 太空包 |
| CP3#     | `cp3`   | 太空包 |
| SSP1#    | `ssp1`  | 太空包 |
| SSP2#    | `ssp2`  | 太空包 |
| PBP      | `pbp`   | 纸袋   |
| THF      | `thf`   | 灌充   |

### 14.3 日期格式

| 用途             | 格式                  |
| ---------------- | --------------------- |
| 输入框显示       | `YYYY-MM-DD`          |
| API 请求（时间） | `YYYY-MM-DDTHH:mm:ss` |
| API 请求（月份） | `YYYY-MM`             |
| 文件名           | `YYYYMMDD`            |

### 14.4 错误处理

| 错误类型                   | 处理方式                     |
| -------------------------- | ---------------------------- |
| 网络错误 (Failed to fetch) | 提示用户检查后端服务是否启动 |
| HTTP 错误                  | 显示具体状态码和错误信息     |
| 导出任务失败               | 显示后端返回的错误消息       |
| 下载链接缺失               | 提示用户刷新页面重试         |

### 14.5 性能考虑

1. **流式导出**：CSV 使用流式传输，适合大数据量场景
2. **异步导出**：Excel/PDF 使用后台异步生成，避免前端卡死
3. **轮询间隔**：进度查询每 2 秒一次，平衡实时性和服务器压力
4. **超时处理**：API 检测设置 3 秒超时

### 14.6 开发维护建议

1. **添加 Excel 支持**：当前 `handleBackgroundExport` 框架已支持，可在 UI 中添加 Excel 选项
2. **状态持久化**：考虑使用 Pinia 管理导出状态，支持跨页面查看任务进度
3. **批量下载**：支持同时选择多个时间范围批量导出
4. **导出历史**：添加导出历史记录功能，方便重新下载
5. **错误重试**：为失败的导出任务添加重试机制

---

## 15. 更新日志

| 日期       | 版本  | 更新内容         |
| ---------- | ----- | ---------------- |
| 2026-03-18 | 1.0.0 | 创建代码索引文档 |

---

_文档生成时间：2026-03-18_ _关联组件：`src/views/analytics/statistics-export/index.vue`_
