# AlertCenter 告警中心组件 - 代码索引文档

## 1. 组件基本信息

| 属性         | 值                                               |
| ------------ | ------------------------------------------------ |
| **组件名称** | AlertCenter                                      |
| **组件路径** | `src/views/dashboard/alert-center/index.vue`     |
| **文档路径** | `src/views/docs/dashboard/alert-center/index.md` |
| **代码行数** | ~1004 行                                         |
| **技术栈**   | Vue 3 + TypeScript + Composition API             |
| **主要功能** | 实时监控告警、历史告警查询与管理、告警统计分析   |

### 功能概述

告警中心组件提供以下核心功能：

1. **实时告警监控** - 每30秒自动刷新，显示当天未读告警
2. **历史告警查询** - 支持按日期、产线、类型筛选
3. **告警统计分析** - 按严重/警告/信息三级分类统计
4. **告警详情查看** - 点击详情可查看关联的生产数据
5. **分页显示** - 历史告警支持分页浏览

---

## 2. 目录结构

```
src/views/dashboard/alert-center/
├── index.vue                    # 主组件文件 (1004+ 行)
└── (组件内部实现，无子组件)

相关依赖文件：
src/api/production.ts           # API 接口定义
src/config/production-lines.ts  # 产线配置映射
```

---

## 3. Import 依赖

### 3.1 Vue 核心 API

```typescript
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
```

| API           | 用途                            |
| ------------- | ------------------------------- |
| `ref`         | 创建响应式引用                  |
| `reactive`    | 创建响应式对象（通过 ref 实现） |
| `computed`    | 创建计算属性                    |
| `watch`       | 监听响应式数据变化              |
| `onMounted`   | 组件挂载生命周期钩子            |
| `onUnmounted` | 组件卸载生命周期钩子            |

### 3.2 API 模块

```typescript
import { queryAlerts } from '#/api/production';
```

| 导入          | 来源               | 用途             |
| ------------- | ------------------ | ---------------- |
| `queryAlerts` | `#/api/production` | 查询告警列表 API |

### 3.3 配置文件

```typescript
import {
  LINE_NAME_TO_SUB_TABLE,
  PRODUCTION_LINES,
} from '#/config/production-lines';
```

| 导入                     | 来源                        | 用途               |
| ------------------------ | --------------------------- | ------------------ |
| `LINE_NAME_TO_SUB_TABLE` | `#/config/production-lines` | 产线名称到子表映射 |
| `PRODUCTION_LINES`       | `#/config/production-lines` | 产线配置数组       |

---

## 4. Ref/Reactive 变量

### 4.1 UI 状态变量

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `activeTab` | `Ref<'history' \| 'realtime'>` | `'realtime'` | 当前激活的标签页 |
| `activeFilter` | `Ref<'' \| 'error' \| 'info' \| 'warning'>` | `''` | 当前激活的类型筛选器 |
| `autoRefreshTimer` | `Ref<NodeJS.Timeout \| null>` | `null` | 自动刷新定时器 |

### 4.2 详情模态框变量

| 变量名               | 类型           | 初始值  | 说明               |
| -------------------- | -------------- | ------- | ------------------ |
| `showDetailModal`    | `Ref<boolean>` | `false` | 是否显示详情模态框 |
| `detailData`         | `Ref<any>`     | `null`  | 详情数据对象       |
| `loadingDetail`      | `Ref<boolean>` | `false` | 详情加载状态       |
| `currentAlertDetail` | `Ref<any>`     | `null`  | 当前查看的告警详情 |

### 4.3 数据存储变量

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `realtimeAlertsFromBackend` | `Ref<any[]>` | `[]` | 从后端加载的实时告警 |
| `backendHistoryAlerts` | `Ref<any[]>` | `[]` | 从后端加载的历史告警 |
| `loadingHistory` | `Ref<boolean>` | `false` | 历史数据加载状态 |

### 4.4 历史筛选变量

| 变量名 | 类型 | 初始值 | 说明 |
| --- | --- | --- | --- |
| `historyFilter` | `Ref<object>` | `{ startDate: '', endDate: '', type: '', productionLine: '' }` | 历史告警筛选条件 |

### 4.5 分页变量

| 变量名        | 类型          | 初始值 | 说明         |
| ------------- | ------------- | ------ | ------------ |
| `currentPage` | `Ref<number>` | `1`    | 当前页码     |
| `pageSize`    | `Ref<number>` | `10`   | 每页显示条数 |

---

## 5. Computed 计算属性

### 5.1 统计计算属性

| 属性名 | 类型 | 计算逻辑 | 说明 |
| --- | --- | --- | --- |
| `errorCount` | `number` | `realtimeAlertsFromBackend.value.filter(a => a.type === 'error').length` | 严重告警数量 |
| `warningCount` | `number` | `realtimeAlertsFromBackend.value.filter(a => a.type === 'warning').length` | 警告告警数量 |
| `infoCount` | `number` | `realtimeAlertsFromBackend.value.filter(a => a.type === 'info').length` | 信息提示数量 |

### 5.2 实时告警计算属性

| 属性名 | 类型 | 计算逻辑 | 说明 |
| --- | --- | --- | --- |
| `realtimeAlerts` | `any[]` | 根据 `activeFilter` 筛选 `realtimeAlertsFromBackend` | 带筛选的实时告警列表 |

**筛选逻辑：**

- `activeFilter === 'error'` → 只显示 `type === 'error'` 的告警
- `activeFilter === 'warning'` → 只显示 `type === 'warning'` 的告警
- `activeFilter === 'info'` → 只显示 `type === 'info'` 的告警
- `activeFilter === ''` → 显示所有告警

### 5.3 历史告警计算属性

| 属性名 | 类型 | 计算逻辑 | 说明 |
| --- | --- | --- | --- |
| `filteredHistory` | `any[]` | 根据 `activeFilter` 筛选 `backendHistoryAlerts` 并按时间倒序排序 | 带筛选的历史告警列表 |
| `totalPages` | `number` | `Math.ceil(filteredHistory.value.length / pageSize.value)` | 总页数 |
| `paginatedHistory` | `any[]` | `filteredHistory.value.slice((currentPage-1)*pageSize, currentPage*pageSize)` | 当前页的历史告警 |

---

## 6. Function 详细说明

### 6.1 实时告警相关函数

#### `fetchRealtimeAlertsFromBackend()`

```typescript
async function fetchRealtimeAlertsFromBackend(): Promise<void>;
```

**功能：** 从后端 API 获取当天未读实时告警

**调用时机：**

- 组件挂载时（通过 `startAutoRefresh`）
- 每30秒自动刷新时

**实现逻辑：**

1. 获取当前日期字符串（格式：`YYYY-MM-DD`）
2. 调用 `queryAlerts` API，参数：`{ is_read: false, start_date: today, end_date: today, limit: 500 }`
3. 将后端数据格式转换为前端格式：
   - `type: 'critical'` → 映射为 `'error'`
   - `date` → 使用 `toLocaleString()` 格式化
   - `avatar` → 使用 `vercel.sh` 生成

**错误处理：** 失败时打印错误日志，设置 `realtimeAlertsFromBackend.value = []`

---

#### `startAutoRefresh()`

```typescript
function startAutoRefresh(): void;
```

**功能：** 启动实时告警自动刷新

**实现逻辑：**

1. 立即执行一次 `fetchRealtimeAlertsFromBackend()`
2. 设置定时器，每30秒（30_000ms）执行一次
3. 定时器 ID 保存到 `autoRefreshTimer`

---

#### `stopAutoRefresh()`

```typescript
function stopAutoRefresh(): void;
```

**功能：** 停止实时告警自动刷新

**实现逻辑：**

1. 检查 `autoRefreshTimer` 是否存在
2. 调用 `clearInterval` 清除定时器
3. 重置 `autoRefreshTimer` 为 `null`

**调用时机：** 组件卸载时（`onUnmounted`）

---

### 6.2 详情查看函数

#### `viewDetail(alertId: string)`

```typescript
async function viewDetail(alertId: string): Promise<void>;
```

**功能：** 查看告警详情，匹配对应时间点的生产数据

**参数：** | 参数名 | 类型 | 说明 | |--------|------|------| | `alertId` | `string` | 告警唯一标识 |

**实现逻辑：**

1. 从 `realtimeAlertsFromBackend` 和 `backendHistoryAlerts` 中查找告警对象
2. 设置模态框状态：`showDetailModal = true`, `loadingDetail = true`
3. 获取告警关联的产线名称 `productionLine`
4. 使用 `LINE_NAME_TO_SUB_TABLE` 映射获取数据库子表名
5. 调用 `/api/production/data?sub_table=${subTable}` 获取产线数据
6. 解析告警时间戳，在数据中查找最接近的记录（容差 60 秒）
7. 设置 `detailData` 为匹配到的数据行或错误信息

**字段标签映射（`getFieldLabel`）：** | 字段名 | 显示标签 | |--------|----------| | `ts` / `日期时间` | 时间戳 | | `batch_number` | 排批次 | | `current_weight` | 当前重量(kg) | | `cumulative_weight` | 累计重量(kg) | | `vacuum_degree` | 真空度(Pa) | | `sealing_temperature` | 封口温度(℃) | | `defect_count` | 次品数量 | | `production_speed` | 生产速度(袋/分钟) |

---

#### `getFieldLabel(field: number | string): string`

```typescript
function getFieldLabel(field: number | string): string;
```

**功能：** 获取字段的中文标签

**字段映射表：**

```typescript
const labels: Record<string, string> = {
  ts: '时间戳',
  日期时间: '时间戳',
  batch_number: '排批次',
  current_weight: '当前重量(kg)',
  cumulative_weight: '累计重量(kg)',
  vacuum_degree: '真空度(Pa)',
  sealing_temperature: '封口温度(℃)',
  defect_count: '次品数量',
  production_speed: '生产速度(袋/分钟)',
};
```

---

#### `formatValue(field: number | string, value: any): string`

```typescript
function formatValue(field: number | string, value: any): string;
```

**功能：** 格式化字段值

**格式化规则：** | 条件 | 返回值 | |------|--------| | `value === null \|\| value === undefined` | `'--'` | | `field === 'ts' \|\| field === '日期时间'` | 使用 `toLocaleString('zh-CN')` 格式化 | | 其他 | `String(value)` |

---

### 6.3 历史告警相关函数

#### `loadHistoryFromBackend()`

```typescript
async function loadHistoryFromBackend(): Promise<void>;
```

**功能：** 从后端加载历史告警数据

**实现逻辑：**

1. 设置 `loadingHistory = true`
2. 构建查询参数：
   - `limit: 1000`
   - `offset: 0`
   - `start_date` / `end_date`（如果有）
   - `production_line`（如果有）
   - `alert_type`（类型映射：`error`→`critical`）
3. 调用 `queryAlerts(queryParams)`
4. 转换后端数据格式到前端格式
5. 设置 `backendHistoryAlerts`

**类型映射：** | 前端类型 | 后端类型 | |----------|----------| | `error` | `critical` | | `warning` | `warning` | | `info` | `info` |

---

#### `searchHistory()`

```typescript
function searchHistory(): void;
```

**功能：** 执行历史告警查询

**实现逻辑：**

1. 重置 `currentPage = 1`
2. 调用 `loadHistoryFromBackend()`

---

#### `filterByType(type: 'error' | 'info' | 'warning')`

```typescript
function filterByType(type: 'error' | 'info' | 'warning'): void;
```

**功能：** 按类型筛选告警（支持切换/清除）

**实现逻辑：**

- 如果 `activeFilter === type`，则清除筛选（`activeFilter = ''`）
- 否则，设置筛选类型（`activeFilter = type`）
- 重置 `currentPage = 1`

---

## 7. Watch 监听器

| 监听目标 | 回调函数 | 说明 |
| --- | --- | --- |
| `activeTab` | `(newTab) => { if (newTab === 'history') loadHistoryFromBackend() }` | 切换到历史标签时自动加载历史数据 |

---

## 8. 生命周期钩子

### 8.1 `onMounted`

```typescript
onMounted(() => {
  startAutoRefresh(); // 启动实时告警自动刷新
  loadHistoryFromBackend(); // 加载历史告警
});
```

### 8.2 `onUnmounted`

```typescript
onUnmounted(() => {
  stopAutoRefresh(); // 停止自动刷新，清理定时器
});
```

---

## 9. Template 结构

### 9.1 页面头部

```vue
<div class="space-y-4 p-6">
  <!-- Header: 标题和描述 -->
  <div class="flex items-center justify-between">
    <h1 class="text-2xl font-bold">告警中心</h1>
    <p>实时监控和历史告警记录管理</p>
  </div>
</div>
```

### 9.2 告警统计卡片

包含3个可点击的统计卡片：

| 卡片     | 类型      | 颜色 | 点击事件                  |
| -------- | --------- | ---- | ------------------------- |
| 严重告警 | `error`   | 红色 | `filterByType('error')`   |
| 警告告警 | `warning` | 黄色 | `filterByType('warning')` |
| 信息提示 | `info`    | 蓝色 | `filterByType('info')`    |

**选中状态样式：** 边框加粗 + 阴影效果

### 9.3 Tab 切换

| Tab      | 值         | 显示内容            |
| -------- | ---------- | ------------------- |
| 实时报警 | `realtime` | 实时告警列表        |
| 历史报警 | `history`  | 历史告警筛选 + 列表 |

### 9.4 实时告警列表

**空状态：** 显示 "✓ 暂无实时告警"

**列表项样式（根据 type）：** | 类型 | 左边框 | 背景色 | 文字颜色 | |------|--------|--------|----------| | `error` | `border-red-500` | `bg-red-50` | `text-red-800/700` | | `warning` | `border-yellow-500` | `bg-yellow-50` | `text-yellow-800/700` | | `info` | `border-blue-500` | `bg-blue-50` | `text-blue-800/700` | | `success` | `border-green-500` | `bg-green-50` | `text-green-800/700` |

**列表项内容：**

- 标题 + 产线标签 + 闪烁红点
- 告警消息
- 日期时间 + 详情按钮

### 9.5 历史告警筛选

| 筛选条件 | 组件类型             | 绑定变量                       |
| -------- | -------------------- | ------------------------------ |
| 开始日期 | `input[type="date"]` | `historyFilter.startDate`      |
| 结束日期 | `input[type="date"]` | `historyFilter.endDate`        |
| 产线     | `select`             | `historyFilter.productionLine` |
| 告警类型 | `select`             | `historyFilter.type`           |
| 查询按钮 | `button`             | `@click="searchHistory"`       |

### 9.6 分页组件

| 元素     | 说明                     |
| -------- | ------------------------ |
| 记录统计 | 共 X 条，当前显示 Y-Z 条 |
| 上一页   | `@click="currentPage--"` |
| 下一页   | `@click="currentPage++"` |

### 9.7 详情模态框

**结构：**

1. **头部：** 蓝色渐变背景 + 标题 + 关闭按钮
2. **加载状态：** 旋转动画 + "加载中..."
3. **数据展示：** 键值对列表（字段标签 + 格式化值）
4. **错误状态：** 红色图标 + 错误信息
5. **底部：** 关闭按钮

**数据字段展示：**

```vue
<div v-for="(value, key) in detailData" :key="key">
  <div class="w-1/3 font-semibold">{{ getFieldLabel(key) }}</div>
  <div class="w-2/3">{{ formatValue(key, value) }}</div>
</div>
```

---

## 10. 接口定义

### 10.1 Alert 接口

```typescript
interface Alert {
  timestamp: string; // ISO 格式时间戳
  id: string; // 告警唯一标识
  productionLine: string; // 产线名称
  type: string; // 告警类型: 'error' | 'warning' | 'info' | 'critical'
  title: string; // 告警标题
  message: string; // 告警详情
  fieldName: string; // 触发告警的字段名
  fieldValue: any; // 触发告警的字段值
  thresholdConfig?: any; // 阈值配置（可选）
  isRead: boolean; // 是否已读
  date: string; // 格式化后的日期字符串
}
```

### 10.2 AlertQueryParams 接口

```typescript
interface AlertQueryParams {
  start_date?: string; // 开始日期 (YYYY-MM-DD)
  end_date?: string; // 结束日期 (YYYY-MM-DD)
  production_line?: string; // 产线名称
  alert_type?: string; // 告警类型
  is_read?: boolean; // 是否已读
  limit?: number; // 返回条数限制
  offset?: number; // 偏移量
}
```

### 10.3 AlertQueryResponse 接口

```typescript
interface AlertQueryResponse {
  success: boolean; // 请求是否成功
  total: number; // 总记录数
  data: Alert[]; // 告警数据数组
  page: number; // 当前页码
  pageSize: number; // 每页条数
}
```

---

## 11. API 调用列表

### 11.1 告警相关 API

| API 函数 | 请求方法 | 端点 | 用途 |
| --- | --- | --- | --- |
| `queryAlerts()` | POST | `/api/alerts/query` | 查询告警列表 |
| `createAlert()` | POST | `/api/alerts` | 创建告警 |
| `deleteAlert()` | DELETE | `/api/alerts/${alertId}` | 删除告警 |
| `markAlertAsRead()` | PUT | `/api/alerts/${alertId}/read` | 标记已读 |
| `deleteAlertsInBatch()` | DELETE | `/api/alerts/batch` | 批量删除 |

### 11.2 生产数据 API

| API 函数 | 请求方法 | 端点 | 用途 |
| --- | --- | --- | --- |
| `getProductionData()` | GET | `/api/production/data?sub_table=${subTable}` | 获取产线生产数据 |

### 11.3 组件内直接调用

```typescript
// 在 viewDetail 函数中
const response = await fetch(`/api/production/data?sub_table=${subTable}`);
```

---

## 12. 依赖关系图

```
┌─────────────────────────────────────────────────────────────┐
│                    AlertCenter 组件                          │
│              (dashboard/alert-center/index.vue)              │
└─────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐    ┌─────────────────┐   ┌─────────────────┐
│  Vue 核心 API │    │  API 模块       │   │  配置文件       │
├───────────────┤    ├─────────────────┤   ├─────────────────┤
│ • ref         │    │ • queryAlerts   │   │ • LINE_NAME_TO_ │
│ • computed    │◄───┤   (production)  │   │   SUB_TABLE     │
│ • watch       │    └─────────────────┘   │ • PRODUCTION_   │
│ • onMounted   │            │             │   LINES         │
│ • onUnmounted │            ▼             └─────────────────┘
└───────────────┐    ┌─────────────────┐            │
                │    │  后端 API       │            ▼
                │    ├─────────────────┤   ┌─────────────────┐
                │    │ • /api/alerts   │   │  产线配置映射    │
                │    │   /query        │   ├─────────────────┤
                │    │ • /api/produc-  │   │ CP5-1# → cp5_1  │
                │    │   tion/data     │   │ CP5-2# → cp5_2  │
                │    └─────────────────┘   │ ...             │
                │                          └─────────────────┘
                ▼
┌─────────────────────────────────────────────────────────────┐
│                      内部状态管理                            │
├─────────────────────────────────────────────────────────────┤
│  UI State: activeTab, activeFilter, showDetailModal         │
│  Data: realtimeAlertsFromBackend, backendHistoryAlerts      │
│  Filter: historyFilter {startDate, endDate, type, line}     │
│  Pagination: currentPage, pageSize                          │
│  Detail: detailData, loadingDetail, currentAlertDetail      │
│  Timer: autoRefreshTimer                                    │
└─────────────────────────────────────────────────────────────┘
```

---

## 13. 注意事项

### 13.1 自动刷新机制

- **刷新间隔：** 30秒
- **刷新条件：** 仅当组件挂载时启动，卸载时自动停止
- **数据范围：** 只获取当天的未读告警（`is_read: false`）
- **数据上限：** 单次最多获取 500 条

### 13.2 类型映射

**后端 → 前端类型映射：** | 后端类型 | 前端类型 | |----------|----------| | `critical` | `error` | | `warning` | `warning` | | `info` | `info` |

**前端 → 后端类型映射（查询时）：** | 前端类型 | 后端类型 | |----------|----------| | `error` | `critical` | | `warning` | `warning` | | `info` | `info` |

### 13.3 时间处理

- **告警时间显示：** 使用 `toLocaleString()` 格式化为本地时间
- **详情数据匹配：** 使用 60 秒容差匹配最接近的数据点
- **日期格式转换：** 使用 `replaceAll('/', '-')` 处理日期字符串

### 13.4 产线映射

- 使用 `LINE_NAME_TO_SUB_TABLE` 映射产线名称到数据库子表
- 支持的产线：CP5-1#, CP5-2#, CP5-3#, CP3#, SSP1#, SSP2#, PBP, THF
- 告警详情查看时，如果无法识别产线，显示错误信息

### 13.5 性能考虑

- **分页显示：** 历史告警使用前端分页，每页 10 条
- **数据限制：** 历史查询最多获取 1000 条记录
- **定时器清理：** 组件卸载时必须调用 `stopAutoRefresh` 清理定时器

### 13.6 错误处理

- API 调用失败时，在控制台输出错误日志
- 详情数据获取失败时，显示友好的错误提示
- 未找到对应时间点数据时，显示时间差信息

---

## 14. 更新日志

| 日期       | 版本 | 更新内容                             |
| ---------- | ---- | ------------------------------------ |
| 2024-XX-XX | 1.0  | 初始版本，实现实时告警和历史告警管理 |

---

_文档生成时间：2026-03-18_ _基于文件：`src/views/dashboard/alert-center/index.vue` (1004 行)_
