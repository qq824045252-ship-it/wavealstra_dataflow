<script lang="ts" setup>
import { computed, onMounted, ref } from 'vue';

import * as echarts from 'echarts';

import EChartsTrendChart from '#/components/EChartsTrendChart.vue';
import {
  ensureProductionLinesLoaded,
  PRODUCTION_LINES,
} from '#/config/production-lines';

let trendChart: any = null;
let efficiencyChart: any = null;
let compareChart: any = null;
let realtimeChart: any = null;

/** 主分析产线 / 对比产线名 — 来自元数据，不写死 CP5-1# */
const primaryLineName = ref('');
const compareLineNames = ref<string[]>([]);
const primaryGroupLabel = ref('产线');

const linesReady = ref(false);

async function loadLineMeta() {
  await ensureProductionLinesLoaded();
  const lines = [...PRODUCTION_LINES]
    .filter((l) => l.enabled !== false)
    .sort((a, b) => a.order - b.order);
  primaryLineName.value = lines[0]?.lineName || '产线';
  primaryGroupLabel.value =
    lines[0]?.group === 'paper-bag'
      ? '纸袋'
      : lines[0]?.group === 'filling'
        ? '灌装'
        : lines[0]?.group === 'space-pouch'
          ? '太空包'
          : '产线';
  compareLineNames.value = lines.slice(0, 3).map((l) => l.lineName);
  linesReady.value = true;
}

const primaryTitle = computed(() => primaryLineName.value || '产线');

// 初始化累计总量趋势图
const initTrendChart = () => {
  const chartDom = document.querySelector('#analysis-trend-chart');
  if (!chartDom) return;

  trendChart = echarts.init(chartDom as HTMLElement, null, {
    devicePixelRatio: window.devicePixelRatio || 1,
    renderer: 'canvas',
  });

  const hours = [];
  const values = [];
  const now = new Date();

  for (let i = 0; i < 24; i++) {
    const time = new Date(now.getTime() - (23 - i) * 60 * 60 * 1000);
    hours.push(
      time.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }),
    );
    values.push(Math.round(i * 110 + Math.random() * 40 + i * 20));
  }

  trendChart.setOption({
    title: {
      text: `${primaryTitle.value} ${primaryGroupLabel.value}累计总量趋势`,
      subtext: '示意数据 · 产线名来自元数据',
      left: 'center',
      top: 20,
      textStyle: { fontSize: 16, fontWeight: 'bold', color: '#1890ff' },
      subtextStyle: { fontSize: 12, color: '#666' },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#1890ff',
      borderWidth: 2,
      borderRadius: 8,
      padding: [12, 16],
    },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '25%',
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      data: hours,
      axisLine: { lineStyle: { color: '#e0e0e0' } },
      axisLabel: { color: '#666', fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      name: '累计总量 (件)',
      nameTextStyle: { color: '#666', fontSize: 12 },
      axisLine: { show: false },
      axisLabel: { color: '#666', fontSize: 11 },
      splitLine: { lineStyle: { color: '#f0f0f0', type: 'dashed' } },
    },
    series: [
      {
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
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(24, 144, 255, 0.3)' },
              { offset: 1, color: 'rgba(24, 144, 255, 0.05)' },
            ],
          },
        },
      },
    ],
    animation: true,
    animationDuration: 1500,
  });
};

// 初始化效率分析图（柱状图）
const initEfficiencyChart = () => {
  const chartDom = document.querySelector('#analysis-efficiency-chart');
  if (!chartDom) return;

  efficiencyChart = echarts.init(chartDom as HTMLElement);

  efficiencyChart.setOption({
    title: {
      text: `${primaryTitle.value} 生产效率分析`,
      subtext: '各时段效率对比（示意）',
      left: 'center',
      top: 20,
      textStyle: { fontSize: 16, fontWeight: 'bold', color: '#0ea5e9' },
    },
    tooltip: { trigger: 'axis' },
    grid: {
      left: '3%',
      right: '4%',
      bottom: '10%',
      top: '25%',
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      data: ['00:00', '04:00', '08:00', '12:00', '16:00', '20:00'],
    },
    yAxis: {
      type: 'value',
      name: '效率 (%)',
      max: 100,
    },
    series: [
      {
        name: '生产效率',
        type: 'bar',
        data: [85, 92, 96, 94, 98, 89],
        itemStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: '#0ea5e9' },
              { offset: 1, color: '#06b6d4' },
            ],
          },
        },
      },
    ],
  });
};

// 初始化设备对比图（雷达图）
const initCompareChart = () => {
  const chartDom = document.querySelector('#analysis-compare-chart');
  if (!chartDom) return;

  compareChart = echarts.init(chartDom as HTMLElement);

  const names =
    compareLineNames.value.length > 0
      ? compareLineNames.value
      : [primaryTitle.value];
  const mockSeries = [
    [95, 96, 98, 85, 94, 88],
    [88, 92, 95, 78, 89, 85],
    [85, 89, 92, 82, 91, 90],
  ];
  const radarData = names.map((name, i) => ({
    value: mockSeries[i % mockSeries.length],
    name,
  }));

  compareChart.setOption({
    title: {
      text: '设备性能对比分析',
      subtext: names.join(' vs '),
      left: 'center',
      top: 20,
      textStyle: { fontSize: 16, fontWeight: 'bold', color: '#22c55e' },
    },
    tooltip: {},
    radar: {
      indicator: [
        { name: '产量', max: 100 },
        { name: '效率', max: 100 },
        { name: '质量', max: 100 },
        { name: '能耗', max: 100, inverse: true },
        { name: '稳定性', max: 100 },
        { name: '维护', max: 100, inverse: true },
      ],
      center: ['50%', '60%'],
      radius: 120,
    },
    series: [
      {
        name: '设备对比',
        type: 'radar',
        data: radarData,
      },
    ],
  });
};

// 初始化实时监控图（仪表盘）
const initRealtimeChart = () => {
  const chartDom = document.querySelector('#analysis-realtime-chart');
  if (!chartDom) return;

  realtimeChart = echarts.init(chartDom as HTMLElement);

  realtimeChart.setOption({
    title: {
      text: `${primaryTitle.value} 实时状态监控`,
      subtext: '当前运行指标（示意）',
      left: 'center',
      top: 20,
      textStyle: { fontSize: 16, fontWeight: 'bold', color: '#eab308' },
    },
    series: [
      {
        name: '生产速度',
        type: 'gauge',
        center: ['25%', '60%'],
        radius: '60%',
        min: 0,
        max: 200,
        splitNumber: 10,
        data: [{ value: 125, name: '件/小时' }],
        title: { fontSize: 12 },
        detail: { fontSize: 14 },
      },
      {
        name: '设备温度',
        type: 'gauge',
        center: ['75%', '60%'],
        radius: '60%',
        min: 0,
        max: 100,
        data: [{ value: 45, name: '°C' }],
        title: { fontSize: 12 },
        detail: { fontSize: 14 },
      },
    ],
  });
};

// 切换图表
const switchChart = (chartType: string) => {
  const panels = document.querySelectorAll('.chart-panel');
  const tabs = document.querySelectorAll('[id$="-tab"]');

  panels.forEach((panel) => panel.classList.add('hidden'));
  tabs.forEach((tab) => {
    tab.classList.remove(
      'text-blue-600',
      'border-b-2',
      'border-blue-600',
      'bg-blue-50',
    );
    tab.classList.add('text-gray-500');
  });

  const activePanel = document.getElementById(`${chartType}-chart-panel`);
  const activeTab = document.getElementById(`${chartType}-tab`);

  if (activePanel) activePanel.classList.remove('hidden');
  if (activeTab) {
    activeTab.classList.remove('text-gray-500');
    activeTab.classList.add(
      'text-blue-600',
      'border-b-2',
      'border-blue-600',
      'bg-blue-50',
    );
  }

  // 延迟初始化图表以确保DOM可见
  setTimeout(() => {
    if (chartType === 'efficiency' && !efficiencyChart) initEfficiencyChart();
    else if (chartType === 'compare' && !compareChart) initCompareChart();
    else if (chartType === 'realtime' && !realtimeChart) initRealtimeChart();
  }, 100);
};

// 导出报表函数
const handleExportReport = async () => {
  // 获取当前日期作为默认时间范围
  const today = new Date();
  const startDate = new Date(today.getTime() - 7 * 24 * 60 * 60 * 1000); // 最近7天

  const formatDate = (date: Date) => {
    const y = date.getFullYear();
    const m = String(date.getMonth() + 1).padStart(2, '0');
    const d = String(date.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  };

  // 产线子表：优先元数据，其次 /api/production/tables
  let allLines: string[] = PRODUCTION_LINES.map((l) => l.subTable).filter(
    Boolean,
  );
  if (allLines.length === 0) {
    try {
      const res = await fetch('/api/production/tables');
      const data = await res.json();
      allLines = (data?.sub_tables || []).map((t: any) => t.sub_table);
    } catch (error) {
      console.warn('获取产线列表失败', error);
      allLines = [];
    }
  }

  const config = {
    format: 'excel',
    start_time: `${formatDate(startDate)}T00:00:00`,
    end_time: `${formatDate(today)}T23:59:59`,
    sub_tables: allLines, // 导出所有产线
  };

  try {
    const response = await fetch('/api/reports/export', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(config),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `智能分析报表_${formatDate(startDate)}_${formatDate(today)}.xlsx`;
    a.click();
    window.URL.revokeObjectURL(url);
    alert('报表导出成功！');
  } catch (error: any) {
    console.error('导出失败:', error);
    alert(`导出失败: ${error.message}`);
  }
};

onMounted(async () => {
  await loadLineMeta();
  setTimeout(() => {
    initTrendChart();

    document
      .querySelector('#trend-tab')
      ?.addEventListener('click', () => switchChart('trend'));
    document
      .querySelector('#efficiency-tab')
      ?.addEventListener('click', () => switchChart('efficiency'));
    document
      .querySelector('#compare-tab')
      ?.addEventListener('click', () => switchChart('compare'));
    document
      .querySelector('#realtime-tab')
      ?.addEventListener('click', () => switchChart('realtime'));
  }, 100);
});
</script>

<template>
  <div class="space-y-4">
    <!-- Header -->
    <div
      class="rounded-lg bg-gradient-to-r from-blue-600 to-indigo-600 p-8 text-white shadow-lg"
    >
      <div class="flex items-center justify-between">
        <div>
          <h1 class="mb-2 text-3xl font-bold">智能分析 - ECharts已加载</h1>
          <p class="text-blue-100">基于 AI 驱动的生产数据洞察与预测分析</p>
        </div>
        <div class="flex items-center gap-4">
          <button
            @click="handleExportReport"
            class="flex items-center gap-2 rounded-lg bg-white px-6 py-3 font-semibold text-blue-600 shadow-lg transition duration-200 hover:bg-blue-50"
          >
            <span>📥</span>
            导出报表
          </button>
          <div class="text-6xl opacity-20">🧠</div>
        </div>
      </div>
    </div>

    <!-- Key Insights -->
    <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
      <div class="rounded-lg border-l-4 border-green-500 bg-white p-6 shadow">
        <div class="mb-4 flex items-start justify-between">
          <div>
            <p class="text-sm font-semibold text-gray-500">整体效率评分</p>
            <p class="mt-2 text-3xl font-bold text-gray-800">92.3</p>
          </div>
          <span class="text-2xl text-green-500">↗</span>
        </div>
        <div class="flex items-center gap-2 text-sm">
          <span
            class="rounded-full bg-green-100 px-2 py-1 text-xs font-medium text-green-700"
            >+3.2%</span
          >
          <span class="text-gray-600">较上周提升</span>
        </div>
      </div>

      <div class="rounded-lg border-l-4 border-blue-500 bg-white p-6 shadow">
        <div class="mb-4 flex items-start justify-between">
          <div>
            <p class="text-sm font-semibold text-gray-500">预测准确率</p>
            <p class="mt-2 text-3xl font-bold text-gray-800">96.8%</p>
          </div>
          <span class="text-2xl text-blue-500">✓</span>
        </div>
        <div class="flex items-center gap-2 text-sm">
          <span
            class="rounded-full bg-blue-100 px-2 py-1 text-xs font-medium text-blue-700"
            >优秀</span
          >
          <span class="text-gray-600">模型可信度高</span>
        </div>
      </div>

      <div class="rounded-lg border-l-4 border-orange-500 bg-white p-6 shadow">
        <div class="mb-4 flex items-start justify-between">
          <div>
            <p class="text-sm font-semibold text-gray-500">优化建议</p>
            <p class="mt-2 text-3xl font-bold text-gray-800">5</p>
          </div>
          <span class="text-2xl text-orange-500">💡</span>
        </div>
        <div class="flex items-center gap-2 text-sm">
          <span
            class="rounded-full bg-orange-100 px-2 py-1 text-xs font-medium text-orange-700"
            >待处理</span
          >
          <span class="text-gray-600">需要关注</span>
        </div>
      </div>
    </div>

    <!-- Main Content -->
    <div class="grid grid-cols-1 gap-4 lg:grid-cols-3">
      <!-- AI Insights -->
      <div class="space-y-4 lg:col-span-2">
        <!-- Production Forecast -->
        <div class="rounded-lg bg-white shadow">
          <div class="border-b border-gray-200 p-6">
            <div class="flex items-center justify-between">
              <h2 class="text-lg font-bold text-gray-800">生产趋势预测</h2>
              <select
                class="rounded-lg border border-gray-300 px-3 py-1.5 text-sm"
              >
                <option>本周</option>
                <option>本月</option>
                <option>本季度</option>
              </select>
            </div>
          </div>
          <div class="p-6">
            <!-- 主产线累计总量趋势（产线名来自元数据） -->
            <div class="rounded-lg bg-white">
              <div class="mb-8 grid grid-cols-1 gap-6 lg:grid-cols-4">
                <div
                  class="group relative transform overflow-hidden rounded-xl border border-blue-200 bg-gradient-to-br from-blue-50 via-blue-100 to-indigo-100 p-6 text-center transition-all duration-300 hover:-translate-y-1 hover:border-blue-300 hover:shadow-lg hover:shadow-blue-200/50"
                >
                  <div
                    class="absolute right-0 top-0 h-20 w-20 -translate-y-6 translate-x-6 rounded-full bg-blue-400/10"
                  ></div>
                  <div
                    class="absolute bottom-0 left-0 h-16 w-16 -translate-x-4 translate-y-4 rounded-full bg-blue-300/10"
                  ></div>
                  <div class="relative">
                    <div
                      class="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-blue-500 shadow-lg"
                    >
                      <span class="text-xl text-white">📊</span>
                    </div>
                    <p class="mb-2 text-sm font-semibold text-blue-700">
                      当前累计
                    </p>
                    <p class="mb-1 text-3xl font-bold text-blue-900">2,847</p>
                    <p class="text-xs text-blue-600">件</p>
                  </div>
                </div>

                <div
                  class="group relative transform overflow-hidden rounded-xl border border-green-200 bg-gradient-to-br from-green-50 via-green-100 to-emerald-100 p-6 text-center transition-all duration-300 hover:-translate-y-1 hover:border-green-300 hover:shadow-lg hover:shadow-green-200/50"
                >
                  <div
                    class="absolute right-0 top-0 h-20 w-20 -translate-y-6 translate-x-6 rounded-full bg-green-400/10"
                  ></div>
                  <div
                    class="absolute bottom-0 left-0 h-16 w-16 -translate-x-4 translate-y-4 rounded-full bg-green-300/10"
                  ></div>
                  <div class="relative">
                    <div
                      class="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-green-500 shadow-lg"
                    >
                      <span class="text-xl text-white">⚡</span>
                    </div>
                    <p class="mb-2 text-sm font-semibold text-green-700">
                      小时产量
                    </p>
                    <p class="mb-1 text-3xl font-bold text-green-900">125</p>
                    <p class="text-xs text-green-600">件/h</p>
                  </div>
                </div>

                <div
                  class="group relative transform overflow-hidden rounded-xl border border-purple-200 bg-gradient-to-br from-purple-50 via-purple-100 to-violet-100 p-6 text-center transition-all duration-300 hover:-translate-y-1 hover:border-purple-300 hover:shadow-lg hover:shadow-purple-200/50"
                >
                  <div
                    class="absolute right-0 top-0 h-20 w-20 -translate-y-6 translate-x-6 rounded-full bg-purple-400/10"
                  ></div>
                  <div
                    class="absolute bottom-0 left-0 h-16 w-16 -translate-x-4 translate-y-4 rounded-full bg-purple-300/10"
                  ></div>
                  <div class="relative">
                    <div
                      class="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-purple-500 shadow-lg"
                    >
                      <span class="text-xl text-white">🎯</span>
                    </div>
                    <p class="mb-2 text-sm font-semibold text-purple-700">
                      预测产量
                    </p>
                    <p class="mb-1 text-3xl font-bold text-purple-900">3,200</p>
                    <p class="text-xs text-purple-600">件</p>
                  </div>
                </div>

                <div
                  class="group relative transform overflow-hidden rounded-xl border border-orange-200 bg-gradient-to-br from-orange-50 via-orange-100 to-amber-100 p-6 text-center transition-all duration-300 hover:-translate-y-1 hover:border-orange-300 hover:shadow-lg hover:shadow-orange-200/50"
                >
                  <div
                    class="absolute right-0 top-0 h-20 w-20 -translate-y-6 translate-x-6 rounded-full bg-orange-400/10"
                  ></div>
                  <div
                    class="absolute bottom-0 left-0 h-16 w-16 -translate-x-4 translate-y-4 rounded-full bg-orange-300/10"
                  ></div>
                  <div class="relative">
                    <div
                      class="mb-3 inline-flex h-12 w-12 items-center justify-center rounded-lg bg-orange-500 shadow-lg"
                    >
                      <span class="text-xl text-white">📈</span>
                    </div>
                    <p class="mb-2 text-sm font-semibold text-orange-700">
                      完成率
                    </p>
                    <p class="mb-1 text-3xl font-bold text-orange-900">89</p>
                    <p class="text-xs text-orange-600">%</p>
                  </div>
                </div>
              </div>
              <div
                class="relative overflow-hidden rounded-2xl bg-white shadow-xl"
              >
                <div
                  class="pointer-events-none absolute inset-0 bg-gradient-to-br from-blue-50/50 to-indigo-50/30"
                ></div>
                <div class="relative p-4">
                  <EChartsTrendChart
                    :device-name="primaryTitle"
                    height="500px"
                    unit="件"
                    color="#1890ff"
                    :title="`${primaryTitle} 累计总量趋势图`"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Anomaly Detection -->
        <div class="rounded-lg bg-white shadow">
          <div class="border-b border-gray-200 p-6">
            <h2 class="text-lg font-bold text-gray-800">异常检测</h2>
          </div>
          <div class="p-6">
            <div class="space-y-3">
              <div
                class="flex items-start gap-4 rounded border-l-4 border-red-500 bg-red-50 p-4"
              >
                <span class="text-2xl">⚠️</span>
                <div class="flex-1">
                  <p class="font-semibold text-red-800">
                    {{ primaryTitle }} 能耗异常
                  </p>
                  <p class="mt-1 text-sm text-red-700">
                    检测到能耗较基线高出 18%，建议检查设备运行状态
                  </p>
                  <p class="mt-2 text-xs text-red-600">2小时前 · 置信度: 94%</p>
                </div>
                <button
                  class="rounded bg-red-100 px-3 py-1 text-sm text-red-700 hover:bg-red-200"
                >
                  查看
                </button>
              </div>

              <div
                class="flex items-start gap-4 rounded border-l-4 border-yellow-500 bg-yellow-50 p-4"
              >
                <span class="text-2xl">⚡</span>
                <div class="flex-1">
                  <p class="font-semibold text-yellow-800">
                    {{ compareLineNames[2] || primaryTitle }} 效率下降趋势
                  </p>
                  <p class="mt-1 text-sm text-yellow-700">
                    过去3天效率持续下降 5.2%，可能需要维护
                  </p>
                  <p class="mt-2 text-xs text-yellow-600">
                    5小时前 · 置信度: 87%
                  </p>
                </div>
                <button
                  class="rounded bg-yellow-100 px-3 py-1 text-sm text-yellow-700 hover:bg-yellow-200"
                >
                  查看
                </button>
              </div>

              <div
                class="flex items-start gap-4 rounded border-l-4 border-blue-500 bg-blue-50 p-4"
              >
                <span class="text-2xl">ℹ️</span>
                <div class="flex-1">
                  <p class="font-semibold text-blue-800">
                    {{ compareLineNames[1] || primaryTitle }} 运行模式变化
                  </p>
                  <p class="mt-1 text-sm text-blue-700">
                    检测到运行模式与历史模式存在偏差
                  </p>
                  <p class="mt-2 text-xs text-blue-600">1天前 · 置信度: 78%</p>
                </div>
                <button
                  class="rounded bg-blue-100 px-3 py-1 text-sm text-blue-700 hover:bg-blue-200"
                >
                  查看
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- 产线数据分析图表区 -->
        <div class="rounded-lg bg-white shadow">
          <div class="border-b border-gray-200 p-6">
            <div class="flex items-center justify-between">
              <h2 class="text-lg font-bold text-gray-800">
                📊 {{ primaryTitle }} {{ primaryGroupLabel }}生产数据分析
              </h2>
              <div class="flex items-center gap-2">
                <span class="text-sm font-medium text-green-600">● 在线</span>
                <select
                  class="rounded-lg border border-gray-300 px-3 py-1.5 text-sm"
                >
                  <option>今日</option>
                  <option>昨日</option>
                  <option>近7天</option>
                </select>
              </div>
            </div>
          </div>
          <div class="p-6">
            <!-- 图表选项卡 -->
            <div class="mb-6 flex border-b border-gray-200">
              <button
                id="trend-tab"
                class="border-b-2 border-blue-600 bg-blue-50 px-4 py-2 text-sm font-medium text-blue-600"
              >
                累计总量趋势
              </button>
              <button
                id="efficiency-tab"
                class="px-4 py-2 text-sm font-medium text-gray-500 hover:text-gray-700"
              >
                效率分析
              </button>
              <button
                id="compare-tab"
                class="px-4 py-2 text-sm font-medium text-gray-500 hover:text-gray-700"
              >
                设备对比
              </button>
              <button
                id="realtime-tab"
                class="px-4 py-2 text-sm font-medium text-gray-500 hover:text-gray-700"
              >
                实时监控
              </button>
            </div>

            <!-- 累计总量趋势图 -->
            <div id="trend-chart-panel" class="chart-panel">
              <div
                id="analysis-trend-chart"
                class="w-full"
                style="
                  position: relative;
                  height: 450px;
                  overflow: hidden;
                  background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
                  border: 1px solid #e2e8f0;
                  border-radius: 12px;
                "
              >
                <div
                  style="
                    position: absolute;
                    top: 0;
                    right: 0;
                    left: 0;
                    height: 3px;
                    background: linear-gradient(
                      90deg,
                      #1890ff 0%,
                      #52c41a 50%,
                      #faad14 100%
                    );
                  "
                ></div>
              </div>
            </div>

            <!-- 效率分析图 -->
            <div id="efficiency-chart-panel" class="chart-panel hidden">
              <div
                id="analysis-efficiency-chart"
                class="w-full"
                style="
                  position: relative;
                  height: 450px;
                  overflow: hidden;
                  background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%);
                  border: 1px solid #0ea5e9;
                  border-radius: 12px;
                "
              >
                <div
                  style="
                    position: absolute;
                    top: 0;
                    right: 0;
                    left: 0;
                    height: 3px;
                    background: linear-gradient(
                      90deg,
                      #0ea5e9 0%,
                      #06b6d4 100%
                    );
                  "
                ></div>
              </div>
            </div>

            <!-- 设备对比图 -->
            <div id="compare-chart-panel" class="chart-panel hidden">
              <div
                id="analysis-compare-chart"
                class="w-full"
                style="
                  position: relative;
                  height: 450px;
                  overflow: hidden;
                  background: linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%);
                  border: 1px solid #22c55e;
                  border-radius: 12px;
                "
              >
                <div
                  style="
                    position: absolute;
                    top: 0;
                    right: 0;
                    left: 0;
                    height: 3px;
                    background: linear-gradient(
                      90deg,
                      #22c55e 0%,
                      #16a34a 100%
                    );
                  "
                ></div>
              </div>
            </div>

            <!-- 实时监控图 -->
            <div id="realtime-chart-panel" class="chart-panel hidden">
              <div
                id="analysis-realtime-chart"
                class="w-full"
                style="
                  position: relative;
                  height: 450px;
                  overflow: hidden;
                  background: linear-gradient(135deg, #fefce8 0%, #fef3c7 100%);
                  border: 1px solid #eab308;
                  border-radius: 12px;
                "
              >
                <div
                  style="
                    position: absolute;
                    top: 0;
                    right: 0;
                    left: 0;
                    height: 3px;
                    background: linear-gradient(
                      90deg,
                      #eab308 0%,
                      #ca8a04 100%
                    );
                  "
                ></div>
              </div>
            </div>

            <!-- 数据统计卡片 -->
            <div class="mt-6 grid grid-cols-1 gap-4 md:grid-cols-4">
              <div
                class="rounded-lg border border-blue-200 bg-gradient-to-br from-blue-50 to-blue-100 p-4 text-center"
              >
                <div class="mb-2 text-2xl">📈</div>
                <p class="text-sm font-semibold text-blue-700">当前累计</p>
                <p class="text-2xl font-bold text-blue-900">2,847</p>
                <p class="text-xs text-blue-600">件</p>
              </div>
              <div
                class="rounded-lg border border-green-200 bg-gradient-to-br from-green-50 to-green-100 p-4 text-center"
              >
                <div class="mb-2 text-2xl">⚡</div>
                <p class="text-sm font-semibold text-green-700">生产效率</p>
                <p class="text-2xl font-bold text-green-900">96.5%</p>
                <p class="text-xs text-green-600">当前效率</p>
              </div>
              <div
                class="rounded-lg border border-purple-200 bg-gradient-to-br from-purple-50 to-purple-100 p-4 text-center"
              >
                <div class="mb-2 text-2xl">🎯</div>
                <p class="text-sm font-semibold text-purple-700">目标完成</p>
                <p class="text-2xl font-bold text-purple-900">89.2%</p>
                <p class="text-xs text-purple-600">今日进度</p>
              </div>
              <div
                class="rounded-lg border border-orange-200 bg-gradient-to-br from-orange-50 to-orange-100 p-4 text-center"
              >
                <div class="mb-2 text-2xl">📊</div>
                <p class="text-sm font-semibold text-orange-700">质量指数</p>
                <p class="text-2xl font-bold text-orange-900">98.3</p>
                <p class="text-xs text-orange-600">分</p>
              </div>
            </div>
          </div>
        </div>

        <!-- Optimization Suggestions -->
        <div class="rounded-lg bg-white shadow">
          <div class="border-b border-gray-200 p-6">
            <h2 class="text-lg font-bold text-gray-800">智能优化建议</h2>
          </div>
          <div class="p-6">
            <div class="space-y-4">
              <div class="flex items-start gap-4">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-full bg-green-100 font-bold text-green-600"
                >
                  1
                </div>
                <div class="flex-1">
                  <h3 class="font-semibold text-gray-800">
                    调整 {{ primaryTitle }} 生产速度
                  </h3>
                  <p class="mt-1 text-sm text-gray-600">
                    建议将速度从 120 件/小时调整至 115 件/小时，可降低能耗 12%
                    同时保持产量
                  </p>
                  <div class="mt-2 flex items-center gap-2">
                    <span
                      class="rounded bg-green-100 px-2 py-1 text-xs text-green-700"
                      >节能优化</span
                    >
                    <span class="text-xs text-gray-500"
                      >预计节省成本: ¥2,400/月</span
                    >
                  </div>
                </div>
              </div>

              <div class="flex items-start gap-4">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-full bg-blue-100 font-bold text-blue-600"
                >
                  2
                </div>
                <div class="flex-1">
                  <h3 class="font-semibold text-gray-800">优化维护时间窗口</h3>
                  <p class="mt-1 text-sm text-gray-600">
                    基于历史数据分析，建议将维护时间调整至周三凌晨，可减少 30%
                    的生产影响
                  </p>
                  <div class="mt-2 flex items-center gap-2">
                    <span
                      class="rounded bg-blue-100 px-2 py-1 text-xs text-blue-700"
                      >效率提升</span
                    >
                    <span class="text-xs text-gray-500"
                      >预计减少脱机: 4小时/月</span
                    >
                  </div>
                </div>
              </div>

              <div class="flex items-start gap-4">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-full bg-purple-100 font-bold text-purple-600"
                >
                  3
                </div>
                <div class="flex-1">
                  <h3 class="font-semibold text-gray-800">平衡产线负载分配</h3>
                  <p class="mt-1 text-sm text-gray-600">
                    {{ compareLineNames[1] || primaryTitle }} 利用率偏低
                    (68%)，建议重新分配工单以提高整体产能
                  </p>
                  <div class="mt-2 flex items-center gap-2">
                    <span
                      class="rounded bg-purple-100 px-2 py-1 text-xs text-purple-700"
                      >产能优化</span
                    >
                    <span class="text-xs text-gray-500">预计产能提升: 8%</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Sidebar -->
      <div class="space-y-4">
        <!-- Model Status -->
        <div class="rounded-lg bg-white p-6 shadow">
          <h3 class="mb-4 text-base font-bold text-gray-800">AI 模型状态</h3>
          <div class="space-y-3">
            <div>
              <div class="mb-1 flex justify-between text-sm">
                <span class="text-gray-600">预测模型</span>
                <span class="font-semibold text-green-600">运行中</span>
              </div>
              <div class="h-2 w-full rounded-full bg-gray-200">
                <div
                  class="h-2 rounded-full bg-green-500"
                  style="width: 96%"
                ></div>
              </div>
            </div>
            <div>
              <div class="mb-1 flex justify-between text-sm">
                <span class="text-gray-600">异常检测</span>
                <span class="font-semibold text-green-600">运行中</span>
              </div>
              <div class="h-2 w-full rounded-full bg-gray-200">
                <div
                  class="h-2 rounded-full bg-green-500"
                  style="width: 94%"
                ></div>
              </div>
            </div>
            <div>
              <div class="mb-1 flex justify-between text-sm">
                <span class="text-gray-600">优化引擎</span>
                <span class="font-semibold text-green-600">运行中</span>
              </div>
              <div class="h-2 w-full rounded-full bg-gray-200">
                <div
                  class="h-2 rounded-full bg-green-500"
                  style="width: 91%"
                ></div>
              </div>
            </div>
          </div>
          <div class="mt-4 border-t border-gray-200 pt-4">
            <p class="text-xs text-gray-600">上次更新: 5分钟前</p>
            <p class="text-xs text-gray-600">训练数据: 2.4M 条记录</p>
          </div>
        </div>

        <!-- Quick Actions -->
        <div class="rounded-lg bg-white p-6 shadow">
          <h3 class="mb-4 text-base font-bold text-gray-800">快速操作</h3>
          <div class="space-y-2">
            <button
              class="w-full rounded-lg border border-gray-200 p-3 text-left transition hover:border-blue-500 hover:bg-blue-50"
            >
              <p class="text-sm font-semibold text-gray-800">运行预测分析</p>
              <p class="mt-1 text-xs text-gray-600">生成未来7天预测报告</p>
            </button>
            <button
              class="w-full rounded-lg border border-gray-200 p-3 text-left transition hover:border-blue-500 hover:bg-blue-50"
            >
              <p class="text-sm font-semibold text-gray-800">异常诊断</p>
              <p class="mt-1 text-xs text-gray-600">深度分析当前异常</p>
            </button>
            <button
              class="w-full rounded-lg border border-gray-200 p-3 text-left transition hover:border-blue-500 hover:bg-blue-50"
            >
              <p class="text-sm font-semibold text-gray-800">优化方案</p>
              <p class="mt-1 text-xs text-gray-600">生成智能优化方案</p>
            </button>
          </div>
        </div>

        <!-- Performance Metrics -->
        <div
          class="rounded-lg border border-indigo-200 bg-gradient-to-br from-indigo-50 to-blue-50 p-6"
        >
          <h3 class="mb-4 text-sm font-bold text-indigo-900">
            📊 本月分析摘要
          </h3>
          <div class="space-y-3 text-sm">
            <div class="flex justify-between">
              <span class="text-indigo-700">分析次数</span>
              <span class="font-semibold text-indigo-900">1,248</span>
            </div>
            <div class="flex justify-between">
              <span class="text-indigo-700">发现异常</span>
              <span class="font-semibold text-indigo-900">23</span>
            </div>
            <div class="flex justify-between">
              <span class="text-indigo-700">优化建议</span>
              <span class="font-semibold text-indigo-900">47</span>
            </div>
            <div class="flex justify-between">
              <span class="text-indigo-700">已采纳建议</span>
              <span class="font-semibold text-indigo-900">35</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chart-panel {
  transition: all 0.3s ease;
}

.hidden {
  display: none !important;
}

/* 选项卡样式 */
button[id$='-tab'] {
  cursor: pointer;
  transition: all 0.2s ease;
}

button[id$='-tab']:hover {
  background-color: rgb(59 130 246 / 10%);
}
</style>
