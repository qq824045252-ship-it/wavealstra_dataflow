# 智能分析页面组件文档

## 📋 组件基本信息

| 属性 | 值 |
| --- | --- |
| **组件名称** | IntelligentAnalysis |
| **文件路径** | `src/views/analytics/intelligent-analysis/index.vue` |
| **组件类型** | 页面级组件 (Page Component) |
| **技术栈** | Vue 3 + TypeScript + ECharts + Tailwind CSS |
| **代码行数** | ~1067 行 |
| **功能描述** | 基于 ECharts 的智能生产数据分析页面，提供产线数据可视化、异常检测、智能优化建议等功能 |

---

## 📑 目录结构

```
intelligent-analysis/
├── index.vue                 # 主组件文件 (本文档描述对象)
└── components/               # 子组件目录 (如有)
    └── EChartsTrendChart.vue # 趋势图封装组件
```

### 文档索引

1. [Import 依赖](#import-依赖)
2. [响应式变量](#响应式变量)
3. [计算属性](#计算属性)
4. [函数说明](#函数说明)
5. [监听器](#监听器)
6. [生命周期钩子](#生命周期钩子)
7. [Template 结构](#template-结构)
8. [ECharts 图表配置](#echarts-图表配置)
9. [接口定义](#接口定义)
10. [API 调用列表](#api-调用列表)
11. [依赖关系图](#依赖关系图)
12. [注意事项](#注意事项)

---

## 📦 Import 依赖

### Vue 核心

| 模块        | 来源  | 用途                 |
| ----------- | ----- | -------------------- |
| `onMounted` | `vue` | 组件挂载生命周期钩子 |

### 第三方库

| 模块      | 来源      | 用途             |
| --------- | --------- | ---------------- |
| `echarts` | `echarts` | 数据可视化图表库 |

### 完整 Import 代码

```typescript
import { onMounted } from 'vue';
import * as echarts from 'echarts';
```

---

## 💾 响应式变量

### 图表实例变量 (非响应式)

> 注：本组件使用普通变量存储 ECharts 实例，而非 `ref` 或 `reactive`

| 变量名            | 类型  | 初始值 | 描述                        |
| ----------------- | ----- | ------ | --------------------------- |
| `trendChart`      | `any` | `null` | 累计总量趋势图 ECharts 实例 |
| `efficiencyChart` | `any` | `null` | 效率分析柱状图 ECharts 实例 |
| `compareChart`    | `any` | `null` | 设备对比雷达图 ECharts 实例 |
| `realtimeChart`   | `any` | `null` | 实时监控仪表盘 ECharts 实例 |

### 静态数据

| 数据项   | 类型       | 值       | 描述                       |
| -------- | ---------- | -------- | -------------------------- |
| `hours`  | `string[]` | 动态生成 | 24小时时间数组             |
| `values` | `number[]` | 动态生成 | 24小时产量数据（模拟数据） |

---

## 🔢 计算属性

> **本组件未使用 `computed` 计算属性。**
>
> 所有数据处理均在函数内直接完成，无需派生状态。

---

## 🔧 函数说明

### 图表初始化函数

#### 1. `initTrendChart()`

| 属性           | 值                                 |
| -------------- | ---------------------------------- |
| **功能**       | 初始化 CP5-1# 太空包累计总量趋势图 |
| **图表类型**   | 折线图 (Line Chart)                |
| **触发时机**   | `onMounted` 时自动调用             |
| **DOM 选择器** | `#cp5-trend-chart`                 |

**代码逻辑：**

```typescript
const initTrendChart = () => {
  // 1. 获取 DOM 元素
  // 2. 初始化 ECharts 实例 (canvas 渲染器)
  // 3. 生成 24 小时模拟数据
  // 4. 配置并设置图表选项
};
```

**数据生成逻辑：**

- 生成过去 24 小时的时间标签
- 模拟产量数据：`i * 110 + Math.random() * 40 + i * 20`

---

#### 2. `initEfficiencyChart()`

| 属性           | 值                                 |
| -------------- | ---------------------------------- |
| **功能**       | 初始化生产效率分析图               |
| **图表类型**   | 柱状图 (Bar Chart)                 |
| **触发时机**   | 切换至"效率分析"选项卡时延迟初始化 |
| **DOM 选择器** | `#cp5-efficiency-chart`            |

**静态数据：**

```javascript
['00:00', '04:00', '08:00', '12:00', '16:00', '20:00'][ // X轴
  (85, 92, 96, 94, 98, 89)
]; // 各时段效率值 (%)
```

---

#### 3. `initCompareChart()`

| 属性           | 值                                 |
| -------------- | ---------------------------------- |
| **功能**       | 初始化设备性能对比雷达图           |
| **图表类型**   | 雷达图 (Radar Chart)               |
| **触发时机**   | 切换至"设备对比"选项卡时延迟初始化 |
| **DOM 选择器** | `#cp5-compare-chart`               |

**雷达图维度：** | 维度 | 最大值 | 是否反向 | |------|--------|----------| | 产量 | 100 | 否 | | 效率 | 100 | 否 | | 质量 | 100 | 否 | | 能耗 | 100 | 是 (inverse: true) | | 稳定性 | 100 | 否 | | 维护 | 100 | 是 (inverse: true) |

**对比数据：** | 设备 | 产量 | 效率 | 质量 | 能耗 | 稳定性 | 维护 | |------|------|------|------|------|--------|------| | CP5-1# | 95 | 96 | 98 | 85 | 94 | 88 | | CP5-2# | 88 | 92 | 95 | 78 | 89 | 85 | | CP5-3# | 85 | 89 | 92 | 82 | 91 | 90 |

---

#### 4. `initRealtimeChart()`

| 属性           | 值                                 |
| -------------- | ---------------------------------- |
| **功能**       | 初始化实时状态监控仪表盘           |
| **图表类型**   | 仪表盘 (Gauge Chart)               |
| **触发时机**   | 切换至"实时监控"选项卡时延迟初始化 |
| **DOM 选择器** | `#cp5-realtime-chart`              |

**仪表盘配置：** | 指标 | 位置 | 范围 | 当前值 | 单位 | |------|------|------|--------|------| | 生产速度 | 25%, 60% | 0-200 | 125 | 件/小时 | | 设备温度 | 75%, 60% | 0-100 | 45 | °C |

---

### 交互控制函数

#### 5. `switchChart(chartType: string)`

| 属性 | 值 |
| --- | --- |
| **功能** | 切换图表显示面板 |
| **参数** | `chartType`: `'trend' \| 'efficiency' \| 'compare' \| 'realtime'` |
| **触发方式** | 点击选项卡按钮 |

**DOM 操作逻辑：**

```typescript
const switchChart = (chartType: string) => {
  // 1. 隐藏所有图表面板 (添加 .hidden 类)
  // 2. 重置所有选项卡样式
  // 3. 显示目标面板
  // 4. 激活目标选项卡样式
  // 5. 延迟初始化未初始化的图表
};
```

**样式切换规则：**

- 激活：添加 `text-blue-600 border-b-2 border-blue-600 bg-blue-50`
- 未激活：添加 `text-gray-500`

---

### 数据导出函数

#### 6. `handleExportReport()`

| 属性         | 值                            |
| ------------ | ----------------------------- |
| **功能**     | 导出智能分析报表 (Excel 格式) |
| **触发方式** | 点击"导出报表"按钮            |
| **异步**     | 是                            |

**执行流程：**

```
1. 计算时间范围 (最近7天)
2. 调用 /api/production/tables 获取产线列表
3. 构造导出配置对象
4. 调用 /api/reports/export 发起导出请求
5. 处理响应 Blob，创建下载链接
6. 自动触发文件下载
```

**配置对象结构：**

```typescript
interface ExportConfig {
  format: 'excel';
  start_time: string; // 格式: YYYY-MM-DDTHH:mm:ss
  end_time: string; // 格式: YYYY-MM-DDTHH:mm:ss
  sub_tables: string[]; // 产线列表
}
```

**错误处理：**

- 获取产线列表失败时使用默认产线列表
- 导出失败时显示 `alert` 提示

---

## 👁️ 监听器

> **本组件未使用 `watch` 监听器。**

---

## 🔄 生命周期钩子

### `onMounted`

| 属性         | 值                 |
| ------------ | ------------------ |
| **触发时机** | 组件挂载完成后     |
| **延迟**     | 100ms (setTimeout) |

**执行内容：**

```typescript
onMounted(() => {
  setTimeout(() => {
    // 1. 初始化累计总量趋势图
    initTrendChart();

    // 2. 绑定选项卡点击事件
    //    - #trend-tab -> switchChart('trend')
    //    - #efficiency-tab -> switchChart('efficiency')
    //    - #compare-tab -> switchChart('compare')
    //    - #realtime-tab -> switchChart('realtime')
  }, 100);
});
```

---

## 🎨 Template 结构

### DOM 层级结构

```
├─ div.space-y-4 (根容器)
│  ├─ Header 区域 (渐变背景)
│  │  └─ 标题 + 导出按钮 + 装饰图标
│  ├─ Key Insights (关键指标卡片)
│  │  ├─ 整体效率评分 (92.3)
│  │  ├─ 预测准确率 (96.8%)
│  │  └─ 优化建议 (5)
│  ├─ Main Content (主内容区)
│  │  ├─ AI Insights (左侧，占 2/3)
│  │  │  ├─ 生产趋势预测
│  │  │  │  └─ 数据卡片 (当前累计/小时产量/预测产量/完成率)
│  │  │  │  └─ EChartsTrendChart 组件
│  │  │  ├─ 异常检测
│  │  │  │  └─ 3个异常项 (能耗异常/效率下降/模式变化)
│  │  │  ├─ CP5-1# 太空包生产数据分析 ⭐
│  │  │  │  ├─ 图表选项卡 (趋势/效率/对比/监控)
│  │  │  │  ├─ 图表面板 (4个，互斥显示)
│  │  │  │  │  ├─ #trend-chart-panel (折线图)
│  │  │  │  │  ├─ #efficiency-chart-panel (柱状图)
│  │  │  │  │  ├─ #compare-chart-panel (雷达图)
│  │  │  │  │  └─ #realtime-chart-panel (仪表盘)
│  │  │  │  └─ 数据统计卡片 (4个)
│  │  │  └─ 智能优化建议
│  │  │     └─ 3个优化建议 (速度调整/维护时间/负载分配)
│  │  └─ Sidebar (右侧，占 1/3)
│  │     ├─ AI 模型状态
│  │     ├─ 快速操作
│  │     └─ 本月分析摘要
```

### 关键 DOM ID

| ID                        | 用途               |
| ------------------------- | ------------------ |
| `#trend-tab`              | 累计总量趋势选项卡 |
| `#efficiency-tab`         | 效率分析选项卡     |
| `#compare-tab`            | 设备对比选项卡     |
| `#realtime-tab`           | 实时监控选项卡     |
| `#trend-chart-panel`      | 趋势图面板         |
| `#efficiency-chart-panel` | 效率图面板         |
| `#compare-chart-panel`    | 对比图面板         |
| `#realtime-chart-panel`   | 监控图面板         |
| `#cp5-trend-chart`        | 趋势图容器         |
| `#cp5-efficiency-chart`   | 效率图容器         |
| `#cp5-compare-chart`      | 对比图容器         |
| `#cp5-realtime-chart`     | 监控图容器         |

---

## 📊 ECharts 图表配置详解

### 1. 累计总量趋势图配置

```javascript
{
  title: {
    text: 'CP5-1# 太空包累计总量趋势',
    subtext: '实时数据 · 自动刷新',
    left: 'center',
    top: 20,
    textStyle: { fontSize: 16, fontWeight: 'bold', color: '#1890ff' },
    subtextStyle: { fontSize: 12, color: '#666' }
  },
  tooltip: {
    trigger: 'axis',
    backgroundColor: 'rgba(255, 255, 255, 0.95)',
    borderColor: '#1890ff',
    borderWidth: 2,
    borderRadius: 8,
    padding: [12, 16]
  },
  grid: {
    left: '3%',
    right: '4%',
    bottom: '15%',
    top: '25%',
    containLabel: true
  },
  xAxis: {
    type: 'category',
    data: hours,  // 24小时时间数组
    axisLine: { lineStyle: { color: '#e0e0e0' } },
    axisLabel: { color: '#666', fontSize: 11 }
  },
  yAxis: {
    type: 'value',
    name: '累计总量 (件)',
    nameTextStyle: { color: '#666', fontSize: 12 },
    splitLine: { lineStyle: { color: '#f0f0f0', type: 'dashed' } }
  },
  series: [{
    name: '累计总量',
    type: 'line',
    data: values,
    smooth: true,
    symbol: 'circle',
    symbolSize: 6,
    lineStyle: { color: '#1890ff', width: 3 },
    areaStyle: {
      color: {
        type: 'linear',
        x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [
          { offset: 0, color: 'rgba(24, 144, 255, 0.3)' },
          { offset: 1, color: 'rgba(24, 144, 255, 0.05)' }
        ]
      }
    }
  }],
  animation: true,
  animationDuration: 1500
}
```

### 2. 效率分析图配置

```javascript
{
  title: {
    text: 'CP5-1# 生产效率分析',
    subtext: '各时段效率对比',
    textStyle: { fontSize: 16, fontWeight: 'bold', color: '#0ea5e9' }
  },
  xAxis: {
    type: 'category',
    data: ['00:00', '04:00', '08:00', '12:00', '16:00', '20:00']
  },
  yAxis: {
    type: 'value',
    name: '效率 (%)',
    max: 100
  },
  series: [{
    name: '生产效率',
    type: 'bar',
    data: [85, 92, 96, 94, 98, 89],
    itemStyle: {
      color: {
        type: 'linear',
        x: 0, y: 0, x2: 0, y2: 1,
        colorStops: [
          { offset: 0, color: '#0ea5e9' },
          { offset: 1, color: '#06b6d4' }
        ]
      }
    }
  }]
}
```

### 3. 设备对比雷达图配置

```javascript
{
  title: {
    text: '设备性能对比分析',
    subtext: 'CP5-1# vs CP5-2# vs CP5-3#'
  },
  radar: {
    indicator: [
      { name: '产量', max: 100 },
      { name: '效率', max: 100 },
      { name: '质量', max: 100 },
      { name: '能耗', max: 100, inverse: true },  // 反向指标
      { name: '稳定性', max: 100 },
      { name: '维护', max: 100, inverse: true }   // 反向指标
    ],
    center: ['50%', '60%'],
    radius: 120
  },
  series: [{
    name: '设备对比',
    type: 'radar',
    data: [
      { value: [95, 96, 98, 85, 94, 88], name: 'CP5-1#' },
      { value: [88, 92, 95, 78, 89, 85], name: 'CP5-2#' },
      { value: [85, 89, 92, 82, 91, 90], name: 'CP5-3#' }
    ]
  }]
}
```

### 4. 实时监控仪表盘配置

```javascript
{
  title: {
    text: 'CP5-1# 实时状态监控',
    subtext: '当前运行指标'
  },
  series: [
    {
      name: '生产速度',
      type: 'gauge',
      center: ['25%', '60%'],
      radius: '60%',
      min: 0, max: 200, splitNumber: 10,
      data: [{ value: 125, name: '件/小时' }]
    },
    {
      name: '设备温度',
      type: 'gauge',
      center: ['75%', '60%'],
      radius: '60%',
      min: 0, max: 100,
      data: [{ value: 45, name: '°C' }]
    }
  ]
}
```

---

## 🔌 接口定义

### TypeScript 类型定义

```typescript
// 产线数据接口
interface ProductionTable {
  sub_table: string;
  // 其他字段...
}

interface ProductionTablesResponse {
  sub_tables: ProductionTable[];
}

// 报表导出配置
interface ExportConfig {
  format: 'excel' | 'pdf' | 'csv';
  start_time: string; // ISO 8601 格式
  end_time: string; // ISO 8601 格式
  sub_tables: string[]; // 产线标识列表
}

// 导出响应
interface ExportResponse {
  // Blob 数据
}
```

---

## 🌐 API 调用列表

### 接口汇总

| 序号 | 接口地址 | 方法 | 功能 | 调用位置 |
| --- | --- | --- | --- | --- |
| 1 | `/api/production/tables` | GET | 获取所有产线列表 | `handleExportReport()` |
| 2 | `/api/reports/export` | POST | 导出报表 | `handleExportReport()` |

### 详细说明

#### 1. 获取产线列表

```http
GET /api/production/tables
Content-Type: application/json
```

**成功响应：**

```json
{
  "sub_tables": [
    { "sub_table": "d_127_0_0_1_5020" },
    { "sub_table": "d_127_0_0_1_5021" },
    { "sub_table": "d_127_0_0_1_5022" }
  ]
}
```

**失败处理：** 使用默认产线列表

```javascript
allLines = [
  'd_127_0_0_1_5020',
  'd_127_0_0_1_5021',
  'd_127_0_0_1_5022',
  'd_127_0_0_1_5023',
  'd_127_0_0_1_5024',
  'd_127_0_0_1_5025',
];
```

#### 2. 导出报表

```http
POST /api/reports/export
Content-Type: application/json

{
  "format": "excel",
  "start_time": "2024-01-01T00:00:00",
  "end_time": "2024-01-07T23:59:59",
  "sub_tables": ["d_127_0_0_1_5020", "..."]
}
```

**响应处理：**

- 成功：下载 Excel 文件
- 失败：显示错误提示

---

## 🔗 依赖关系图

```
┌─────────────────────────────────────────────────────────────────┐
│                    IntelligentAnalysis.vue                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │
│  │     Vue      │  │   ECharts    │  │  Tailwind    │           │
│  │  (onMounted) │  │  (echarts)   │  │    (CSS)     │           │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘           │
│         │                 │                 │                    │
│         ▼                 ▼                 ▼                    │
│  ┌──────────────────────────────────────────────────────┐       │
│  │               Component Logic                        │       │
│  │  ┌──────────────┐  ┌──────────────┐                  │       │
│  │  │  Chart Init  │  │  Export API  │                  │       │
│  │  │   Functions  │  │    Handler   │                  │       │
│  │  └──────────────┘  └──────────────┘                  │       │
│  └──────────────────────────────────────────────────────┘       │
│                         │                                        │
│                         ▼                                        │
│  ┌──────────────────────────────────────────────────────┐       │
│  │                    Backend APIs                       │       │
│  │  ┌─────────────────┐  ┌─────────────────────────┐     │       │
│  │  │ /api/production │  │    /api/reports/export  │     │       │
│  │  │    /tables      │  │         (POST)          │     │       │
│  │  └─────────────────┘  └─────────────────────────┘     │       │
│  └──────────────────────────────────────────────────────┘       │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 外部依赖关系

| 依赖项                   | 类型     | 用途             |
| ------------------------ | -------- | ---------------- |
| `vue`                    | 核心框架 | 组件生命周期管理 |
| `echarts`                | 图表库   | 数据可视化       |
| `tailwindcss`            | CSS 框架 | 样式布局         |
| `/api/production/tables` | 后端接口 | 获取产线数据     |
| `/api/reports/export`    | 后端接口 | 报表导出         |

---

## ⚠️ 注意事项

### 1. 图表初始化时机

- 图表初始化在 `onMounted` 后延迟 100ms 执行，确保 DOM 已渲染
- 非首个图表面板使用懒加载模式，仅在切换时初始化

### 2. 内存管理

- 当前实现未在组件卸载时销毁 ECharts 实例
- 建议添加 `onUnmounted` 钩子释放资源：

```typescript
import { onUnmounted } from 'vue';

onUnmounted(() => {
  trendChart?.dispose();
  efficiencyChart?.dispose();
  compareChart?.dispose();
  realtimeChart?.dispose();
});
```

### 3. 响应式适配

- 图表容器使用百分比宽度
- 但缺少窗口 resize 事件处理
- 建议添加：

```typescript
window.addEventListener('resize', () => {
  trendChart?.resize();
  // ...
});
```

### 4. 数据模拟

- 趋势图数据使用 `Math.random()` 生成模拟数据
- 生产环境应替换为真实 API 调用

### 5. 事件绑定方式

- 使用原生 `addEventListener` 绑定选项卡点击
- 建议改用 Vue 的 `@click` 事件处理器

### 6. TypeScript 类型

- 图表实例使用 `any` 类型，建议定义精确类型：

```typescript
import type { ECharts } from 'echarts';

let trendChart: ECharts | null = null;
```

### 7. 样式作用域

- 使用了 `scoped` CSS，确保样式不影响其他组件
- 使用了 Tailwind CSS 工具类进行布局

### 8. 组件复用

- 页面使用了 `EChartsTrendChart` 子组件（非本文件定义）
- 四个主要图表直接在本组件中实现，未封装为独立组件

---

## 📝 更新日志

| 日期       | 版本 | 变更内容               |
| ---------- | ---- | ---------------------- |
| 2024-XX-XX | v1.0 | 初始版本，实现基础功能 |

---

## 📞 维护信息

- **作者**: 开发团队
- **文档生成时间**: 2026-03-18
- **关联需求**: 智能生产数据分析可视化

---

_本文档由 AI 自动生成，如有疑问请联系开发团队。_
