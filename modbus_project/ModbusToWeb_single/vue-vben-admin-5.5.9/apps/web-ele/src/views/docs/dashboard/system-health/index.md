# 系统健康监控组件 (System Health Dashboard)

## 1. 组件基本信息

| 属性         | 说明                                              |
| ------------ | ------------------------------------------------- |
| **组件名称** | SystemHealthDashboard                             |
| **文件路径** | `@/views/dashboard/system-health/index.vue`       |
| **代码行数** | 约 296 行                                         |
| **技术栈**   | Vue 3 + TypeScript + ECharts                      |
| **UI 框架**  | @vben/plugins/echarts                             |
| **主要功能** | 实时监控系统健康指标趋势（CPU、内存、磁盘、网络） |

### 功能概述

本组件提供了一个完整的系统健康监控面板，通过可视化图表展示以下关键指标：

- **CPU 使用率趋势** - 实时展示 CPU 使用百分比变化
- **内存使用率趋势** - 监控系统内存占用情况
- **磁盘使用率趋势** - 跟踪磁盘空间使用情况
- **网络吞吐量** - 展示网络发送/接收速率 (Mbps)

---

## 2. 目录结构

```
dashboard/system-health/
├── index.vue          # 主组件文件（本文件）
└── components/        # 子组件目录（预留）
    └── [可选组件]
```

### 在项目中位置

```
apps/web-ele/src/views/
├── dashboard/
│   ├── system-health/         # 系统健康监控
│   │   └── index.vue
│   ├── analysis/              # 数据分析
│   ├── workplace/             # 工作台
│   └── ...
└── docs/                      # 文档说明
    └── dashboard/
        └── system-health/
            └── index.md       # 本文档
```

---

## 3. Import 依赖

### 3.1 Vue 核心库

```typescript
import { onMounted, ref } from 'vue';
```

| 导入项      | 来源 | 用途                             |
| ----------- | ---- | -------------------------------- |
| `onMounted` | vue  | 生命周期钩子，组件挂载时加载数据 |
| `ref`       | vue  | 创建响应式引用                   |

### 3.2 ECharts 插件

```typescript
import type { EchartsUIType } from '@vben/plugins/echarts';
import { EchartsUI, useEcharts } from '@vben/plugins/echarts';
```

| 导入项          | 类型             | 用途                          |
| --------------- | ---------------- | ----------------------------- |
| `EchartsUIType` | Type (类型)      | ECharts 组件实例类型定义      |
| `EchartsUI`     | Component (组件) | Vben 封装的 ECharts UI 组件   |
| `useEcharts`    | Hook (钩子)      | 创建图表渲染函数的 composable |

---

## 4. Ref/Reactive 变量

### 4.1 图表引用 (Chart Refs)

| 变量名         | 类型                              | 说明                   |
| -------------- | --------------------------------- | ---------------------- |
| `cpuChartRef`  | `Ref<EchartsUIType \| undefined>` | CPU 使用率图表组件引用 |
| `memChartRef`  | `Ref<EchartsUIType \| undefined>` | 内存使用率图表组件引用 |
| `diskChartRef` | `Ref<EchartsUIType \| undefined>` | 磁盘使用率图表组件引用 |
| `netChartRef`  | `Ref<EchartsUIType \| undefined>` | 网络吞吐量图表组件引用 |

```typescript
const cpuChartRef = ref<EchartsUIType>();
const memChartRef = ref<EchartsUIType>();
const diskChartRef = ref<EchartsUIType>();
const netChartRef = ref<EchartsUIType>();
```

### 4.2 图表渲染函数

| 变量名            | 来源                       | 用途             |
| ----------------- | -------------------------- | ---------------- |
| `renderCpuChart`  | `useEcharts(cpuChartRef)`  | CPU 图表渲染函数 |
| `renderMemChart`  | `useEcharts(memChartRef)`  | 内存图表渲染函数 |
| `renderDiskChart` | `useEcharts(diskChartRef)` | 磁盘图表渲染函数 |
| `renderNetChart`  | `useEcharts(netChartRef)`  | 网络图表渲染函数 |

```typescript
const { renderEcharts: renderCpuChart } = useEcharts(cpuChartRef);
const { renderEcharts: renderMemChart } = useEcharts(memChartRef);
const { renderEcharts: renderDiskChart } = useEcharts(diskChartRef);
const { renderEcharts: renderNetChart } = useEcharts(netChartRef);
```

### 4.3 状态数据

| 变量名 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `metrics` | `Ref<SystemMetricPoint[]>` | `[]` | 系统指标数据数组 |
| `errorMsg` | `Ref<string>` | `''` | 错误提示信息 |
| `API_BASE` | `string` | `import.meta.env.VITE_API_BASE \|\| ''` | API 基础地址（支持环境变量配置） |

```typescript
const metrics = ref<SystemMetricPoint[]>([]);
const errorMsg = ref('');
const API_BASE = import.meta.env.VITE_API_BASE || '';
```

---

## 5. Function 详细说明

### 5.1 loadMetrics

**功能描述**: 从后端 API 加载系统监控数据

**函数签名**: `async function loadMetrics(): Promise<void>`

**执行流程**:

```mermaid
flowchart TD
    A[开始] --> B[清空错误信息]
    B --> C[调用 API /api/metrics/system]
    C --> D{请求成功?}
    D -->|是| E[解析 JSON 数据]
    E --> F{数据有效?}
    F -->|是| G[更新 metrics]
    F -->|否| H[抛出错误: 接口无数据]
    D -->|否| I[抛出错误: 接口返回异常]
    H --> J[捕获错误]
    I --> J
    J --> K[设置错误信息]
    K --> L[生成示例数据]
    G --> M[调用 renderCharts]
    L --> M
    M --> N[结束]
```

**异常处理**:

- API 请求失败 → 回退到示例数据
- 数据为空 → 回退到示例数据
- 设置 `errorMsg` 提示用户

**代码示例**:

```typescript
async function loadMetrics() {
  errorMsg.value = '';
  try {
    const resp = await fetch(`${API_BASE}/api/metrics/system`);
    if (!resp.ok) {
      throw new Error(`接口返回异常: ${resp.status}`);
    }
    const data = await resp.json();
    metrics.value = Array.isArray(data) ? data : [];
    if (!metrics.value.length) {
      throw new Error('接口无数据');
    }
  } catch (err) {
    console.error(err);
    errorMsg.value = '接口异常，已回退到示例数据';
    metrics.value = buildMockMetrics();
  }
  renderCharts();
}
```

---

### 5.2 renderCharts

**功能描述**: 渲染所有四个图表（CPU、内存、磁盘、网络）

**函数签名**: `function renderCharts(): void`

**前置条件**: `metrics.value.length > 0`

**处理流程**:

1. 提取时间标签 (`categories`) 通过 `formatTimeLabel` 格式化
2. 调用四个图表渲染函数，分别传入 ECharts 配置

**图表配置概览**:

| 图表     | 数据字段            | 颜色             |
| -------- | ------------------- | ---------------- |
| CPU      | `cpu_usage`         | `#3b82f6` (蓝色) |
| 内存     | `memory_usage`      | `#f59e0b` (橙色) |
| 磁盘     | `disk_usage`        | `#8b5cf6` (紫色) |
| 网络发送 | `network_sent_mbps` | `#6366f1` (靛蓝) |
| 网络接收 | `network_recv_mbps` | `#ef4444` (红色) |

---

### 5.3 renderCpuChart

**功能描述**: 渲染 CPU 使用率趋势图

**来源**: `useEcharts(cpuChartRef).renderEcharts`

**ECharts 配置详情**:

```typescript
{
  tooltip: {
    trigger: 'axis',
    formatter: '{b}<br/>CPU: {c}%'
  },
  grid: { top: 30, left: 50, right: 30, bottom: 30 },
  xAxis: {
    type: 'category',
    data: categories,
    boundaryGap: false,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569', fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    name: '%',
    min: 0,
    max: 100,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569' },
    splitLine: { lineStyle: { color: '#e2e8f0' } },
  },
  series: [{
    name: 'CPU',
    type: 'line',
    smooth: true,
    showSymbol: false,
    data: metrics.value.map(m => m.cpu_usage),
    lineStyle: { color: '#3b82f6', width: 2 },
    areaStyle: { color: 'rgba(59,130,246,0.15)' },
  }],
}
```

---

### 5.4 renderMemChart

**功能描述**: 渲染内存使用率趋势图

**来源**: `useEcharts(memChartRef).renderEcharts`

**ECharts 配置详情**:

```typescript
{
  tooltip: {
    trigger: 'axis',
    formatter: '{b}<br/>内存: {c}%'
  },
  grid: { top: 30, left: 50, right: 30, bottom: 30 },
  xAxis: {
    type: 'category',
    data: categories,
    boundaryGap: false,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569', fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    name: '%',
    min: 0,
    max: 100,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569' },
    splitLine: { lineStyle: { color: '#e2e8f0' } },
  },
  series: [{
    name: '内存',
    type: 'line',
    smooth: true,
    showSymbol: false,
    data: metrics.value.map(m => m.memory_usage),
    lineStyle: { color: '#f59e0b', width: 2 },
    areaStyle: { color: 'rgba(245,158,11,0.15)' },
  }],
}
```

---

### 5.5 renderDiskChart

**功能描述**: 渲染磁盘使用率趋势图

**来源**: `useEcharts(diskChartRef).renderEcharts`

**ECharts 配置详情**:

```typescript
{
  tooltip: {
    trigger: 'axis',
    formatter: '{b}<br/>磁盘: {c}%'
  },
  grid: { top: 30, left: 50, right: 30, bottom: 30 },
  xAxis: {
    type: 'category',
    data: categories,
    boundaryGap: false,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569', fontSize: 11 },
  },
  yAxis: {
    type: 'value',
    name: '%',
    min: 0,
    max: 100,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569' },
    splitLine: { lineStyle: { color: '#e2e8f0' } },
  },
  series: [{
    name: '磁盘',
    type: 'line',
    smooth: true,
    showSymbol: false,
    data: metrics.value.map(m => m.disk_usage),
    lineStyle: { color: '#8b5cf6', width: 2 },
    areaStyle: { color: 'rgba(139,92,246,0.15)' },
  }],
}
```

---

### 5.6 renderNetChart

**功能描述**: 渲染网络吞吐量趋势图（双曲线：发送/接收）

**来源**: `useEcharts(netChartRef).renderEcharts`

**特殊配置**:

- 包含图例 (`legend`)
- 两条数据系列（发送和接收）

**ECharts 配置详情**:

```typescript
{
  tooltip: { trigger: 'axis' },
  legend: { data: ['发送 Mbps', '接收 Mbps'] },
  grid: { top: 40, left: 45, right: 30, bottom: 40 },
  xAxis: {
    type: 'category',
    data: categories,
    boundaryGap: false,
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569' },
  },
  yAxis: {
    type: 'value',
    name: 'Mbps',
    axisLine: { lineStyle: { color: '#cbd5e1' } },
    axisLabel: { color: '#475569' },
    splitLine: { lineStyle: { color: '#e2e8f0' } },
  },
  series: [
    {
      name: '发送 Mbps',
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: metrics.value.map(m => m.network_sent_mbps),
      lineStyle: { color: '#6366f1', width: 2 },
      areaStyle: { color: 'rgba(99,102,241,0.12)' },
    },
    {
      name: '接收 Mbps',
      type: 'line',
      smooth: true,
      showSymbol: false,
      data: metrics.value.map(m => m.network_recv_mbps),
      lineStyle: { color: '#ef4444', width: 2 },
      areaStyle: { color: 'rgba(239,68,68,0.12)' },
    },
  ],
}
```

---

### 5.7 formatTimeLabel

**功能描述**: 格式化 ISO 时间字符串为 `HH:mm` 格式

**函数签名**: `function formatTimeLabel(ts: string): string`

**参数**:

| 参数 | 类型     | 说明                                            |
| ---- | -------- | ----------------------------------------------- |
| `ts` | `string` | ISO 格式时间字符串 (如: `2024-01-15T08:30:00Z`) |

**返回值**: `string` - 格式化后的时间 (如: `08:30`)

**时区处理**: 使用 `getUTCHours()` 和 `getUTCMinutes()` 处理 UTC 时间

```typescript
function formatTimeLabel(ts: string) {
  const d = new Date(ts);
  // 修复时区问题：使用 getUTCHours 和 getUTCMinutes
  const hh = d.getUTCHours().toString().padStart(2, '0');
  const mm = d.getUTCMinutes().toString().padStart(2, '0');
  return `${hh}:${mm}`;
}
```

---

### 5.8 buildMockMetrics

**功能描述**: 生成示例/模拟数据（API 失败时使用）

**函数签名**: `function buildMockMetrics(): SystemMetricPoint[]`

**返回值**: 包含 12 个时间点的模拟数据数组

**数据特征**:

| 字段                | 生成规则                    |
| ------------------- | --------------------------- |
| `ts`                | 从现在往前 12 个 5 分钟间隔 |
| `cpu_usage`         | 35% + random(25%)           |
| `memory_usage`      | 55% + random(20%)           |
| `memory_used_gb`    | 基于 memory_usage 计算      |
| `swap_usage`        | 5 + random(5)               |
| `disk_usage`        | 40% + random(20%)           |
| `uptime_hours`      | 200 + random(50)            |
| `process_count`     | 160 + floor(random(40))     |
| `load_1min`         | 0.5 + random(0.8)           |
| `network_sent_mbps` | 5 + random(8)               |
| `network_recv_mbps` | 7 + random(10)              |

```typescript
function buildMockMetrics(): SystemMetricPoint[] {
  const now = Date.now();
  return Array.from({ length: 12 }).map((_, idx) => {
    const ts = new Date(now - (11 - idx) * 5 * 60 * 1000).toISOString();
    const cpu = 35 + Math.random() * 25;
    const mem = 55 + Math.random() * 20;
    return {
      ts,
      cpu_usage: Number(cpu.toFixed(1)),
      memory_usage: Number(mem.toFixed(1)),
      memory_used_gb: Number(((mem / 100) * 32).toFixed(1)),
      swap_usage: Number((5 + Math.random() * 5).toFixed(1)),
      disk_usage: Number((40 + Math.random() * 20).toFixed(1)),
      uptime_hours: 200 + Math.random() * 50,
      process_count: 160 + Math.floor(Math.random() * 40),
      load_1min: Number((0.5 + Math.random() * 0.8).toFixed(2)),
      network_sent_mbps: Number((5 + Math.random() * 8).toFixed(2)),
      network_recv_mbps: Number((7 + Math.random() * 10).toFixed(2)),
    };
  });
}
```

---

## 6. 生命周期钩子

### 6.1 onMounted

**触发时机**: 组件挂载完成后

**执行逻辑**:

```typescript
onMounted(() => {
  loadMetrics();
});
```

**说明**: 组件挂载时自动调用 `loadMetrics()` 加载系统监控数据

---

## 7. Template 结构

### 7.1 整体布局

```html
<div class="space-y-4 p-6">
  <!-- 头部标题区 -->

  <!-- CPU + 内存 图表 (2列网格) -->
  <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
    <!-- CPU 图表 -->
    <!-- 内存 图表 -->
  </div>

  <!-- 磁盘 图表 (单列) -->
  <div class="grid grid-cols-1 gap-4">
    <!-- 磁盘图表 -->
  </div>

  <!-- 网络 图表 (单列) -->
  <div class="grid grid-cols-1 gap-4">
    <!-- 网络图表 -->
  </div>

  <!-- 错误提示 (条件渲染) -->
</div>
```

### 7.2 头部标题区

```html
<div class="flex items-center justify-between">
  <div>
    <h1 class="text-foreground text-2xl font-bold">系统健康</h1>
    <p class="text-muted-foreground mt-1">实时监控趋势</p>
  </div>
  <span class="text-muted-foreground text-xs">
    数据来源：{{ API_BASE }}/api/metrics/system
  </span>
</div>
```

### 7.3 图表卡片结构

每个图表使用相同的卡片样式:

```html
<div class="bg-card space-y-3 rounded-lg p-4 shadow">
  <div class="flex items-center justify-between">
    <span class="text-foreground font-semibold">{图表标题}</span>
    <span class="text-muted-foreground text-xs">{单位}</span>
  </div>
  <EchartsUI ref="{chartRef}" class="h-64" />
</div>
```

| 图表 | ref            | 标题       | 单位             |
| ---- | -------------- | ---------- | ---------------- |
| CPU  | `cpuChartRef`  | CPU 使用率 | 百分比 %         |
| 内存 | `memChartRef`  | 内存使用率 | 百分比 %         |
| 磁盘 | `diskChartRef` | 磁盘使用率 | 百分比 %         |
| 网络 | `netChartRef`  | 网络吞吐   | 发送 / 接收 Mbps |

### 7.4 错误提示

```html
<div
  v-if="errorMsg"
  class="rounded border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-600"
>
  {{ errorMsg }}（已使用本地示例数据）
</div>
```

**显示条件**: `errorMsg` 不为空时显示

---

## 8. ECharts 图表配置详解

### 8.1 通用配置

所有图表共享以下通用配置:

| 配置项                     | 说明               |
| -------------------------- | ------------------ |
| `grid`                     | 图表边距控制       |
| `xAxis.type: 'category'`   | 类目轴（时间序列） |
| `xAxis.boundaryGap: false` | 折线从 Y 轴开始    |
| `yAxis.type: 'value'`      | 数值轴             |
| `series.type: 'line'`      | 折线图             |
| `series.smooth: true`      | 平滑曲线           |
| `series.showSymbol: false` | 不显示数据点标记   |

### 8.2 主题配色

| 图表     | 主色 | RGBA 值                             |
| -------- | ---- | ----------------------------------- |
| CPU      | 蓝色 | `#3b82f6` / `rgba(59,130,246,0.15)` |
| 内存     | 橙色 | `#f59e0b` / `rgba(245,158,11,0.15)` |
| 磁盘     | 紫色 | `#8b5cf6` / `rgba(139,92,246,0.15)` |
| 网络发送 | 靛蓝 | `#6366f1` / `rgba(99,102,241,0.12)` |
| 网络接收 | 红色 | `#ef4444` / `rgba(239,68,68,0.12)`  |

### 8.3 坐标轴样式

```typescript
// X 轴
axisLine: { lineStyle: { color: '#cbd5e1' } },  // 轴线颜色
axisLabel: { color: '#475569', fontSize: 11 },  // 标签颜色

// Y 轴
axisLine: { lineStyle: { color: '#cbd5e1' } },
axisLabel: { color: '#475569' },
splitLine: { lineStyle: { color: '#e2e8f0' } }, // 分割线颜色
```

### 8.4 图表对比

| 特性       | CPU/内存/磁盘 | 网络   |
| ---------- | ------------- | ------ |
| Y 轴范围   | 固定 0-100%   | 自适应 |
| 数据系列   | 单条          | 两条   |
| 图例       | 无            | 有     |
| 网格上边距 | 30px          | 40px   |

---

## 9. 接口定义

### 9.1 SystemMetricPoint 接口

```typescript
interface SystemMetricPoint {
  ts: string; // 时间戳 (ISO 格式)
  cpu_usage: number; // CPU 使用率 (%)
  memory_usage: number; // 内存使用率 (%)
  memory_used_gb: number; // 内存使用量 (GB)
  swap_usage: number; // Swap 使用率 (%)
  disk_usage: number; // 磁盘使用率 (%)
  uptime_hours: number; // 系统运行时间 (小时)
  process_count: number; // 进程数量
  load_1min: number; // 1分钟平均负载
  network_sent_mbps: number; // 网络发送速率 (Mbps)
  network_recv_mbps: number; // 网络接收速率 (Mbps)
}
```

### 9.2 字段详细说明

| 字段名              | 类型   | 单位     | 图表中使用     |
| ------------------- | ------ | -------- | -------------- |
| `ts`                | string | ISO 8601 | 所有图表 X 轴  |
| `cpu_usage`         | number | %        | CPU 图表       |
| `memory_usage`      | number | %        | 内存图表       |
| `memory_used_gb`    | number | GB       | -              |
| `swap_usage`        | number | %        | -              |
| `disk_usage`        | number | %        | 磁盘图表       |
| `uptime_hours`      | number | 小时     | -              |
| `process_count`     | number | 个       | -              |
| `load_1min`         | number | -        | -              |
| `network_sent_mbps` | number | Mbps     | 网络图表(发送) |
| `network_recv_mbps` | number | Mbps     | 网络图表(接收) |

---

## 10. API 调用列表

### 10.1 接口汇总

| 序号 | 方法 | 路径 | 用途 | 响应格式 |
| --- | --- | --- | --- | --- |
| 1 | GET | `/api/metrics/system` | 获取系统监控数据 | `SystemMetricPoint[]` |

### 10.2 请求详情

```typescript
const API_BASE = import.meta.env.VITE_API_BASE || '';

// 实际请求 URL
const url = `${API_BASE}/api/metrics/system`;
```

**环境变量配置**:

```bash
# .env 文件
VITE_API_BASE=http://localhost:8080
```

### 10.3 响应示例

```json
[
  {
    "ts": "2024-01-15T08:00:00Z",
    "cpu_usage": 45.2,
    "memory_usage": 62.5,
    "memory_used_gb": 20.0,
    "swap_usage": 8.3,
    "disk_usage": 55.0,
    "uptime_hours": 240.5,
    "process_count": 185,
    "load_1min": 0.85,
    "network_sent_mbps": 8.45,
    "network_recv_mbps": 12.3
  }
]
```

### 10.4 错误处理

| 场景          | 处理方式                   |
| ------------- | -------------------------- |
| HTTP 错误状态 | 抛出异常，回退到 mock 数据 |
| 空数组响应    | 抛出异常，回退到 mock 数据 |
| 网络异常      | 捕获错误，回退到 mock 数据 |
| 解析失败      | 捕获错误，回退到 mock 数据 |

---

## 11. 依赖关系图

### 11.1 模块依赖

```
system-health/index.vue
├── Vue 3 (onMounted, ref)
│
├── @vben/plugins/echarts
│   ├── EchartsUIType (类型)
│   ├── EchartsUI (组件)
│   └── useEcharts (composable)
│
└── 运行时依赖
    └── fetch (原生 API)
```

### 11.2 组件内部依赖关系

```
┌─────────────────────────────────────────────────────────────┐
│                         Template                            │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌───────────┐ │
│  │ CPU 图表   │ │ 内存图表   │ │ 磁盘图表   │ │ 网络图表  │ │
│  │ cpuChartRef│ │memChartRef │ │diskChartRef│ │netChartRef│ │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └─────┬─────┘ │
└────────┼──────────────┼──────────────┼──────────────┼───────┘
         │              │              │              │
         ▼              ▼              ▼              ▼
┌─────────────────────────────────────────────────────────────┐
│                    useEcharts Hook                          │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  renderCpuChart │ renderMemChart │ renderDiskChart │ renderNetChart │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      renderCharts()                         │
│  (调用四个 render 函数，传入 ECharts 配置)                  │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      loadMetrics()                          │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  fetch(${API_BASE}/api/metrics/system)                 │ │
│  │  ├─ 成功 → metrics.value = data                       │ │
│  │  └─ 失败 → metrics.value = buildMockMetrics()         │ │
│  └────────────────────────────────────────────────────────┘ │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      onMounted()                            │
└─────────────────────────────────────────────────────────────┘
```

### 11.3 数据流向

```
API Server
    │
    │ GET /api/metrics/system
    ▼
loadMetrics()
    │
    ├─ 成功 ──► metrics.value = API Data
    │
    └─ 失败 ──► metrics.value = buildMockMetrics()
                   │
                   ▼
              renderCharts()
                   │
        ┌─────────┼─────────┐
        ▼         ▼         ▼         ▼
   renderCpu  renderMem renderDisk renderNet
        │         │         │         │
        ▼         ▼         ▼         ▼
   cpuChartRef memChartRef diskChartRef netChartRef
        │         │         │         │
        └─────────┴─────────┴─────────┘
                   │
                   ▼
             EchartsUI 组件
                   │
                   ▼
              浏览器渲染
```

---

## 12. 注意事项

### 12.1 时区处理

⚠️ **重要**: 时间格式化使用 UTC 时间方法

```typescript
// 正确方式（当前实现）
const hh = d.getUTCHours().toString().padStart(2, '0');
const mm = d.getUTCMinutes().toString().padStart(2, '0');

// 错误方式（会产生时区偏移问题）
const hh = d.getHours().toString().padStart(2, '0');
```

### 12.2 环境变量配置

需要在 `.env` 文件中配置 API 基础地址:

```bash
# 开发环境
VITE_API_BASE=http://localhost:8080

# 生产环境
VITE_API_BASE=https://api.example.com
```

### 12.3 图表容器高度

所有图表容器固定高度 `h-64` (256px):

```html
<EchartsUI ref="cpuChartRef" class="h-64" />
```

如需调整，请同步修改所有图表容器。

### 12.4 数据刷新机制

⚠️ 当前组件**没有自动刷新**机制，仅在挂载时加载一次。如需定时刷新，建议添加:

```typescript
// 在 onMounted 中添加定时刷新
onMounted(() => {
  loadMetrics();

  // 每 5 分钟自动刷新
  const timer = setInterval(loadMetrics, 5 * 60 * 1000);

  // 组件卸载时清理
  onUnmounted(() => {
    clearInterval(timer);
  });
});
```

### 12.5 响应式布局

- CPU 和内存图表使用 2 列网格 (`lg:grid-cols-2`)
- 磁盘和网络图表使用单列布局
- 在小屏幕设备上所有图表自动变为单列

### 12.6 类型安全

确保 `SystemMetricPoint` 接口与后端 API 保持同步。如果后端字段变更，需要同步更新:

1. TypeScript 接口定义
2. 图表数据映射逻辑
3. Mock 数据生成函数

### 12.7 性能优化建议

1. **大数据量处理**: 如果数据点超过 100 个，建议开启 ECharts 的 `sampling` 属性
2. **内存管理**: 组件卸载时考虑调用 ECharts 实例的 `dispose()` 方法
3. **防抖处理**: 如果添加刷新按钮，建议对点击事件做防抖处理

---

## 附录

### A. 相关文件

| 文件     | 路径                                            | 说明       |
| -------- | ----------------------------------------------- | ---------- |
| 组件源码 | `@/views/dashboard/system-health/index.vue`     | 本组件实现 |
| 本文档   | `@/views/docs/dashboard/system-health/index.md` | 组件文档   |

### B. 更新记录

| 日期       | 版本  | 更新内容 |
| ---------- | ----- | -------- |
| 2024-XX-XX | 1.0.0 | 初始版本 |

### C. 参考资料

- [Vue 3 文档](https://vuejs.org/)
- [ECharts 文档](https://echarts.apache.org/)
- [Vben Admin 文档](https://doc.vben.pro/)
