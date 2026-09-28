# 系统概览组件 (Overview) 代码索引文档

## 1. 组件基本信息

### 相关文档

- [notification-button.md](./notification-button.md) - 顶部通知按钮运行说明

| 属性         | 值                                       |
| ------------ | ---------------------------------------- |
| **组件名称** | Overview                                 |
| **组件描述** | 系统概览 - 产线实时监控总览              |
| **文件路径** | `src/views/dashboard/overview/index.vue` |
| **代码行数** | 约 625 行                                |
| **技术栈**   | Vue 3 + TypeScript + Composition API     |
| **所属模块** | Dashboard / 仪表盘                       |

### 主要功能

- **设备统计**：展示设备总数、在线设备数、告警数量
- **系统监控**：显示系统运行时间、CPU/内存使用率
- **产线状态**：实时监控太空包、纸袋、灌充三类产线
- **告警管理**：从后端获取当日告警并标记产线告警状态
- **数据刷新**：每 30 秒自动刷新数据
- **路由跳转**：点击产线卡片跳转至对应详情页

---

## 2. 目录结构

```
src/views/dashboard/overview/
├── index.vue          # 主组件文件 (本文档)
└── components/        # 子组件目录 (如有)
```

---

## 3. Import 依赖

### 3.1 Vue 核心 API

| 名称          | 来源  | 用途                 |
| ------------- | ----- | -------------------- |
| `computed`    | `vue` | 创建计算属性         |
| `onMounted`   | `vue` | 组件挂载生命周期钩子 |
| `onUnmounted` | `vue` | 组件卸载生命周期钩子 |
| `ref`         | `vue` | 创建响应式引用       |

### 3.2 Vue Router

| 名称        | 来源         | 用途                       |
| ----------- | ------------ | -------------------------- |
| `useRouter` | `vue-router` | 获取路由实例，用于页面跳转 |

### 3.3 类型定义

| 名称         | 来源               | 用途             |
| ------------ | ------------------ | ---------------- |
| `LineStatus` | `#/api/production` | 产线状态类型定义 |

### 3.4 API 函数

| 名称               | 来源               | 用途             |
| ------------------ | ------------------ | ---------------- |
| `getAllLineStatus` | `#/api/production` | 获取所有产线状态 |
| `getSystemMetrics` | `#/api/production` | 获取系统指标数据 |

---

## 4. Ref/Reactive 变量

### 4.1 响应式变量表

| 变量名 | 类型 | 初始值 | 描述 |
| --- | --- | --- | --- |
| `alertStats` | `Ref<{total, critical, warning}>` | `{total: 0, critical: 0, warning: 0}` | 当日告警统计对象 |
| `todayAlerts` | `Ref<any[]>` | `[]` | 当日告警列表，用于判断产线告警状态 |
| `metrics` | `Ref<SystemMetricPoint[]>` | `[]` | 系统指标数据数组 |
| `lineStatus` | `Ref<LineStatus[]>` | `fallbackLines` | 太空包产线状态列表 |
| `paperBagLines` | `Ref<LineStatus[]>` | `[{name: 'PBP', ...}]` | 纸袋产线状态列表 |
| `fillingLines` | `Ref<LineStatus[]>` | `[{name: 'THF', ...}]` | 灌充产线状态列表 |
| `refreshTimer` | `number \| null` | `null` | 定时刷新器 ID |

### 4.2 常量定义

| 常量名             | 值             | 描述                     |
| ------------------ | -------------- | ------------------------ |
| `REFRESH_INTERVAL` | `30000` (30秒) | 数据自动刷新间隔（毫秒） |
| `fallbackLines`    | `LineStatus[]` | 产线默认状态（脱机）     |

---

## 5. Computed 计算属性

| 属性名 | 类型 | 依赖 | 描述 |
| --- | --- | --- | --- |
| `totalAlerts` | `number` | `alertStats.value.total` | 告警总数 |
| `errorCount` | `number` | `alertStats.value.critical` | 严重告警数量 |
| `warningCount` | `number` | `alertStats.value.warning` | 警告告警数量 |
| `totalDevices` | `number` | `lineStatus`, `paperBagLines`, `fillingLines` | 设备总数（所有产线数量之和） |
| `onlineDevices` | `number` | `lineStatus`, `paperBagLines`, `fillingLines` | 在线设备数（非脱机状态产线） |
| `latestMetric` | `SystemMetricPoint \| undefined` | `metrics` | 最新的系统指标数据 |
| `uptimeText` | `string` | `latestMetric` | 格式化后的系统运行时间（"X天 Y小时"） |

### 计算属性详细说明

#### `totalDevices`

```typescript
// 总设备数 = 三类产线数量之和
lineStatus.value.length +
  paperBagLines.value.length +
  fillingLines.value.length;
```

#### `onlineDevices`

```typescript
// 在线设备数 = 状态不为 'down' 的产线数量
lineStatus.value.filter((line) => line.status !== 'down').length +
  paperBagLines.value.filter((line) => line.status !== 'down').length +
  fillingLines.value.filter((line) => line.status !== 'down').length;
```

#### `uptimeText`

```typescript
// 将小时转换为 "天数 小时数" 格式
const hours = latestMetric.value.uptime_hours || 0;
const days = Math.floor(hours / 24);
const remainH = Math.floor(hours % 24);
return `${days}天 ${remainH}小时`;
```

---

## 6. Function 详细说明

### 6.1 数据加载函数

#### `loadAlertStats()`

| 属性 | 说明 |
| --- | --- |
| **类型** | `async function` |
| **描述** | 从后端 API 获取当日告警统计 |
| **API 端点** | `GET /api/alerts?start_date={today}&end_date={today}&limit=10000&offset=0` |
| **副作用** | 更新 `alertStats` 和 `todayAlerts`，调用 `updateLineAlertStatus()` |
| **错误处理** | 捕获异常并输出错误日志 |

**执行流程：**

1. 获取当前日期（YYYY-MM-DD 格式）
2. 构建 API URL 并发送请求
3. 解析响应数据
4. 统计告警总数、严重告警数、警告告警数
5. 调用 `updateLineAlertStatus()` 更新产线告警状态

---

#### `loadMetrics()`

| 属性         | 说明                                |
| ------------ | ----------------------------------- |
| **类型**     | `async function`                    |
| **描述**     | 加载系统指标数据                    |
| **API 调用** | `getSystemMetrics()`                |
| **副作用**   | 更新 `metrics` 变量                 |
| **降级处理** | 数据为空时调用 `buildMockMetrics()` |
| **错误处理** | 失败时使用 Mock 数据                |

---

#### `loadLineStatus()`

| 属性 | 说明 |
| --- | --- |
| **类型** | `async function` |
| **描述** | 加载所有产线状态并分类 |
| **API 调用** | `getAllLineStatus()` |
| **副作用** | 更新 `lineStatus`, `paperBagLines`, `fillingLines` |
| **分类规则** | 太空包：CP3#, CP5-1#, CP5-2#, CP5-3#, SSP1#, SSP2#；纸袋：PBP；灌充：THF |
| **降级处理** | 无数据或出错时使用默认脱机状态 |

**产线分类映射：**

| 类别                 | 产线名称                                   |
| -------------------- | ------------------------------------------ |
| 太空包 (lineStatus)  | CP3#, CP5-1#, CP5-2#, CP5-3#, SSP1#, SSP2# |
| 纸袋 (paperBagLines) | PBP                                        |
| 灌充 (fillingLines)  | THF                                        |

---

### 6.2 状态更新函数

#### `updateLineAlertStatus()`

| 属性       | 说明                                                         |
| ---------- | ------------------------------------------------------------ |
| **类型**   | `function`                                                   |
| **描述**   | 检查并更新每个产线的告警状态                                 |
| **依赖**   | `todayAlerts`, `lineStatus`, `paperBagLines`, `fillingLines` |
| **副作用** | 为每个产线对象添加 `hasAlert` 属性                           |

**产线名称映射表：**

| API 名称 | 显示名称 |
| -------- | -------- |
| `cp5_1`  | `CP5-1#` |
| `cp5_2`  | `CP5-2#` |
| `cp5_3`  | `CP5-3#` |
| `cp3`    | `CP3#`   |
| `ssp1`   | `SSP1#`  |
| `ssp2`   | `SSP2#`  |
| `pbp`    | `PBP`    |
| `thf`    | `THF`    |

---

### 6.3 工具函数

#### `statusBadgeClass(status)`

| 属性       | 说明                                       |
| ---------- | ------------------------------------------ |
| **参数**   | `status: 'down' \| 'running' \| 'warning'` |
| **返回值** | `string` - Tailwind CSS 类名               |
| **描述**   | 根据产线状态返回对应的样式类名             |

**状态样式映射：**

| 状态          | 样式类名                                             |
| ------------- | ---------------------------------------------------- |
| `running`     | `bg-green-500/10 text-green-600 dark:text-green-400` |
| `warning`     | `bg-amber-500/10 text-amber-600 dark:text-amber-400` |
| `down` (默认) | `bg-red-500/10 text-red-600 dark:text-red-400`       |

---

#### `formatWeight(weight)`

| 属性       | 说明                                           |
| ---------- | ---------------------------------------------- |
| **参数**   | `weight: number` - 重量值（单位：千克）        |
| **返回值** | `string` - 格式化后的重量字符串                |
| **描述**   | 将重量格式化为 "XX.XX (YY.YYYYT)" 格式         |
| **示例**   | `formatWeight(1234.5)` → `"1234.50 (1.2345T)"` |

---

### 6.4 路由跳转函数

#### `goToAlertCenter()`

| 属性     | 说明                      |
| -------- | ------------------------- |
| **描述** | 跳转到告警中心页面        |
| **路由** | `/dashboard/alert-center` |

---

#### `goToLineDetail(lineName)`

| 属性         | 说明                          |
| ------------ | ----------------------------- |
| **参数**     | `lineName: string` - 产线名称 |
| **描述**     | 跳转到指定产线的详情页        |
| **路由映射** | 见下方产线路由映射表          |

**产线名称到路由映射表：**

| 产线名称 | 路由路径                        |
| -------- | ------------------------------- |
| CP5-1#   | `/production/space-pouch/cp5-1` |
| CP5-2#   | `/production/space-pouch/cp5-2` |
| CP5-3#   | `/production/space-pouch/cp5-3` |
| CP3#     | `/production/space-pouch/cp3`   |
| SSP1#    | `/production/space-pouch/ssp1`  |
| SSP2#    | `/production/space-pouch/ssp2`  |
| PBP      | `/production/paper-bag/pbp`     |
| THF      | `/production/filling/thf`       |

---

### 6.5 Mock 数据函数

#### `buildMockMetrics()`

| 属性         | 说明                                             |
| ------------ | ------------------------------------------------ |
| **返回值**   | `SystemMetricPoint[]`                            |
| **描述**     | 生成模拟的系统指标数据（6个时间点）              |
| **用途**     | API 失败或无数据时作为降级方案                   |
| **数据范围** | CPU: 40-60%, 内存: 60-75%, 运行时间: 230-240小时 |

**生成的数据字段：**

- `ts`: 时间戳（每5分钟一个点）
- `cpu_usage`: CPU 使用率
- `memory_usage`: 内存使用率
- `memory_used_gb`: 内存使用容量（GB）
- `swap_usage`: 交换分区使用率
- `disk_usage`: 磁盘使用率
- `uptime_hours`: 系统运行时间（小时）
- `process_count`: 进程数
- `load_1min`: 1分钟平均负载
- `network_sent_mbps` / `network_recv_mbps`: 网络收发速率

---

## 7. Watch 监听器

本组件未显式定义 `watch` 监听器，依赖 Vue 的响应式系统自动追踪依赖。

---

## 8. 生命周期钩子

### 8.1 `onMounted`

| 属性 | 说明 |
| --- | --- |
| **触发时机** | 组件挂载完成后 |
| **执行操作** | 1. 加载系统指标 (`loadMetrics`)<br>2. 加载产线状态 (`loadLineStatus`)<br>3. 加载告警统计 (`loadAlertStats`)<br>4. 启动定时刷新器 (`setInterval`) |
| **定时器** | 每 30 秒刷新一次数据 |

### 8.2 `onUnmounted`

| 属性         | 说明                                           |
| ------------ | ---------------------------------------------- |
| **触发时机** | 组件卸载前                                     |
| **执行操作** | 清理定时刷新器 (`clearInterval`)，防止内存泄漏 |

---

## 9. Template 结构

### 9.1 整体布局

```
┌─────────────────────────────────────────────────────────────┐
│  系统概览 (标题)                                              │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐  │
│  │ 总设备数  │ │ 在线设备  │ │ 告警数量  │ │ 系统运行时间  │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────────┘  │
├─────────────────────────────────────────────────────────────┤
│  产线状态 · 太空包实时状态                                    │
│  ┌─────────────────┐ ┌─────────────────┐ ┌─────────────────┐│
│  │ CP5-1#          │ │ CP5-2#          │ │ CP5-3#          ││
│  │ [状态标签]       │ │ [状态标签]       │ │ [状态标签]       ││
│  │ 批号: --        │ │ 批号: --        │ │ 批号: --        ││
│  │ 序号: --        │ │ 序号: --        │ │ 序号: --        ││
│  │ LOT NO.: --     │ │ LOT NO.: --     │ │ LOT NO.: --     ││
│  │ 重量: 0.00 KG   │ │ 重量: 0.00 KG   │ │ 重量: 0.00 KG   ││
│  └─────────────────┘ └─────────────────┘ └─────────────────┘│
├─────────────────────────────────────────────────────────────┤
│  产线状态 · 纸袋实时状态                                      │
│  ┌─────────────────┐                                        │
│  │ PBP             │                                        │
│  └─────────────────┘                                        │
├─────────────────────────────────────────────────────────────┤
│  产线状态 · 灌充实时状态                                      │
│  ┌─────────────────┐                                        │
│  │ THF             │                                        │
│  └─────────────────┘                                        │
└─────────────────────────────────────────────────────────────┘
```

### 9.2 统计卡片区域

| 卡片 | 内容 | 交互 |
| --- | --- | --- |
| 总设备数 | 显示 `totalDevices` | 无 |
| 在线设备 | 显示 `onlineDevices` (绿色) | 无 |
| 告警数量 | 显示 `totalAlerts` / `errorCount` / `warningCount` | 点击跳转告警中心 |
| 系统运行时间 | 显示 `uptimeText` / CPU / 内存 / 负载 | 无 |

### 9.3 产线状态卡片

**通用结构（三类产线相同）：**

```vue
<div class="产线卡片" @click="goToLineDetail(line.name)">
  <!-- 头部：产线名称 + 状态标签 -->
  <div class="header">
    <span class="line-name">{{ line.name }}</span>
    <span :class="statusBadgeClass(line.status)">
      {{ line.statusLabel }}
    </span>
  </div>
  <!-- 详情信息 -->
  <div class="details">
    <!-- 根据产线类型显示不同字段 -->
  </div>
</div>
```

**告警状态样式：**

- 无告警：`border-border`（默认边框）
- 有告警：`border-2 border-red-500 bg-red-50 dark:bg-red-950`（红色高亮）

### 9.4 不同产线类型的字段差异

| 产线类型 | 显示字段                              |
| -------- | ------------------------------------- |
| 太空包   | 批号、序号、LOT NO.、当前批次合计重量 |
| 纸袋     | 批号、序号、规格号、当前批次合计重量  |
| 灌充     | 批号、包装机测试值1-4#                |

---

## 10. 接口定义

### 10.1 本地类型定义

#### `SystemMetricPoint`

```typescript
type SystemMetricPoint = {
  cpu_usage: number; // CPU 使用率 (%)
  disk_usage: number; // 磁盘使用率 (%)
  load_1min: number; // 1分钟平均负载
  memory_usage: number; // 内存使用率 (%)
  memory_used_gb: number; // 内存使用量 (GB)
  network_recv_mbps: number; // 网络接收速率 (Mbps)
  network_sent_mbps: number; // 网络发送速率 (Mbps)
  process_count: number; // 进程数量
  swap_usage: number; // 交换分区使用率 (%)
  ts: string; // 时间戳 (ISO 8601)
  uptime_hours: number; // 系统运行时间 (小时)
};
```

### 10.2 外部类型定义

#### `LineStatus` (来自 `#/api/production`)

```typescript
interface LineStatus {
  name: string; // 产线名称
  status: 'down' | 'running' | 'warning'; // 状态
  statusLabel: string; // 状态显示文本
  uptime: number; // 运行时间
  output: number; // 产量/重量
  batchNumber?: string; // 批号
  serialNumber?: string; // 序号
  lotNo?: string; // LOT NO.
  specNumber?: string; // 规格号
  testValue1?: number; // 测试值1
  testValue2?: number; // 测试值2
  testValue3?: number; // 测试值3
  testValue4?: number; // 测试值4
  hasAlert?: boolean; // 是否有告警（运行时添加）
}
```

---

## 11. API 调用列表

| API 路径 | 方法 | 调用函数 | 描述 |
| --- | --- | --- | --- |
| `/api/alerts` | `fetch` (GET) | `loadAlertStats` | 获取当日告警列表 |
| `/api/metrics/system` | API 函数 `getSystemMetrics` | `loadMetrics` | 获取系统指标 |
| `/api/production/status` | API 函数 `getAllLineStatus` | `loadLineStatus` | 获取产线状态 |

### 告警 API 查询参数

```
GET /api/alerts?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&limit=10000&offset=0
```

| 参数         | 类型   | 说明                  |
| ------------ | ------ | --------------------- |
| `start_date` | string | 开始日期 (YYYY-MM-DD) |
| `end_date`   | string | 结束日期 (YYYY-MM-DD) |
| `limit`      | number | 返回记录数上限        |
| `offset`     | number | 分页偏移量            |

---

## 12. 产线名称到路由映射表

### 12.1 完整映射表

| 产线名称 | API 标识 | 产线类别 | 路由路径 | 备注 |
| --- | --- | --- | --- | --- |
| CP5-1# | cp5_1 | 太空包 | `/production/space-pouch/cp5-1` |  |
| CP5-2# | cp5_2 | 太空包 | `/production/space-pouch/cp5-2` |  |
| CP5-3# | cp5_3 | 太空包 | `/production/space-pouch/cp5-3` |  |
| CP3# | cp3 | 太空包 | `/production/space-pouch/cp3` |  |
| SSP1# | ssp1 | 太空包 | `/production/space-pouch/ssp1` |  |
| SSP2# | ssp2 | 太空包 | `/production/space-pouch/ssp2` |  |
| PBP | pbp | 纸袋 | `/production/paper-bag/pbp` | Paper Bag Packer |
| THF | thf | 灌充 | `/production/filling/thf` |  |

### 12.2 路由结构

```
/production
├── /space-pouch          # 太空包产线
│   ├── /cp5-1
│   ├── /cp5-2
│   ├── /cp5-3
│   ├── /cp3
│   ├── /ssp1
│   └── /ssp2
├── /paper-bag            # 纸袋产线
│   └── /pbp
└── /filling              # 灌充产线
    └── /thf
```

---

## 13. 依赖关系图

```
┌─────────────────────────────────────────────────────────────────────┐
│                           Overview Component                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                       │
│   ┌──────────────┐    ┌──────────────┐    ┌──────────────────────┐  │
│   │  Vue Core    │    │  Vue Router  │    │   API Production     │  │
│   │  - computed  │    │  - useRouter │    │   - LineStatus       │  │
│   │  - ref       │    │              │    │   - getAllLineStatus │  │
│   │  - onMounted │    │              │    │   - getSystemMetrics │  │
│   │  - onUnmounted│   │              │    │                      │  │
│   └──────┬───────┘    └──────┬───────┘    └──────────┬───────────┘  │
│          │                   │                       │              │
│          └───────────────────┼───────────────────────┘              │
│                              ▼                                       │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │                      组件内部逻辑                              │  │
│   │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐ │  │
│   │  │ Data Refs│ │ Computed │ │ Functions│ │  Lifecycle Hooks │ │  │
│   │  │ - metrics│ │ - totalDevices  │ │ - loadMetrics()  │ │  │
│   │  │ - lineStatus│ - onlineDevices │ │ - loadLineStatus()│  │
│   │  │ - alertStats│ - uptimeText    │ │ - loadAlertStats()│  │
│   │  └──────────┘ └──────────┘ └──────────┘ └──────────────────┘ │  │
│   └──────────────────────────────────────────────────────────────┘  │
│                              │                                       │
│                              ▼                                       │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │                     Template (UI)                             │  │
│   │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐ │  │
│   │  │统计卡片  │ │太空包产线│ │纸袋产线  │ │ 灌充产线         │ │  │
│   │  └──────────┘ └──────────┘ └──────────┘ └──────────────────┘ │  │
│   └──────────────────────────────────────────────────────────────┘  │
│                                                                       │
└─────────────────────────────────────────────────────────────────────┘
```

### 数据流图

```
┌──────────────────┐
│   Backend APIs   │
│  - /api/alerts   │
│  - /api/metrics  │
│  - /api/production│
└────────┬─────────┘
         │
         ▼
┌──────────────────┐     ┌──────────────────┐
│  loadAlertStats  │────▶│  alertStats Ref  │
│  loadMetrics     │────▶│  metrics Ref     │
│  loadLineStatus  │────▶│  lineStatus Ref  │
└──────────────────┘     └────────┬─────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         ▼                        ▼                        ▼
┌──────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  totalDevices    │     │  totalAlerts     │     │  latestMetric    │
│  onlineDevices   │     │  errorCount      │     │  uptimeText      │
│  (computed)      │     │  warningCount    │     │  (computed)      │
└────────┬─────────┘     └──────────────────┘     └────────┬─────────┘
         │                                               │
         └───────────────────────┬───────────────────────┘
                                 ▼
                        ┌──────────────────┐
                        │     Template     │
                        │   (UI Render)    │
                        └──────────────────┘
```

---

## 14. 注意事项

### 14.1 性能优化

1. **定时器管理**：组件卸载时务必清理 `refreshTimer`，防止内存泄漏
2. **数据降级**：所有 API 调用都有 Mock 数据降级方案，确保页面可用性
3. **批量刷新**：三个数据加载函数共用一个定时器，减少网络请求

### 14.2 状态处理

1. **告警状态同步**：`loadLineStatus` 完成后会重新调用 `updateLineAlertStatus`，确保告警状态正确应用
2. **默认状态**：API 失败时，产线显示为 "脱机" 状态而非空白

### 14.3 产线名称匹配

1. 告警系统使用的产线名称可能与显示名称不同（如 `cp5_1` vs `CP5-1#`）
2. `updateLineAlertStatus` 函数中定义了映射表处理这种差异

### 14.4 路由配置

1. 新增产线时需要同时更新：
   - `loadLineStatus` 中的分类过滤逻辑
   - `goToLineDetail` 中的路由映射表
   - `updateLineAlertStatus` 中的名称映射表

### 14.5 刷新频率

1. 当前设置为 30 秒刷新一次，可根据实际需求调整 `REFRESH_INTERVAL`
2. 刷新间隔过短可能导致后端压力过大

### 14.6 样式规范

1. 使用 Tailwind CSS 进行样式定义
2. 状态颜色：
   - 绿色 (`green-500`)：运行中 (`running`)
   - 琥珀色 (`amber-500`)：警告 (`warning`)
   - 红色 (`red-500`)：脱机 (`down`) / 告警

---

## 15. 更新日志

| 日期       | 版本  | 更新内容                       |
| ---------- | ----- | ------------------------------ |
| 2024-XX-XX | 1.0.0 | 初始版本，实现基础产线监控功能 |

---

_文档生成时间：2026-03-18_
