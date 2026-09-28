<script lang="ts" setup>
import type { EchartsUIType } from '@vben/plugins/echarts';

import { onMounted, ref } from 'vue';

import { EchartsUI, useEcharts } from '@vben/plugins/echarts';

import { getApiUrl } from '#/config/api.config';

interface SystemMetricPoint {
  ts: string;
  cpu_usage: number;
  memory_usage: number;
  memory_used_gb: number;
  swap_usage: number;
  disk_usage: number;
  uptime_hours: number;
  process_count: number;
  load_1min: number;
  network_sent_mbps: number;
  network_recv_mbps: number;
}

const cpuChartRef = ref<EchartsUIType>();
const memChartRef = ref<EchartsUIType>();
const diskChartRef = ref<EchartsUIType>();
const netChartRef = ref<EchartsUIType>();

const { renderEcharts: renderCpuChart } = useEcharts(cpuChartRef);
const { renderEcharts: renderMemChart } = useEcharts(memChartRef);
const { renderEcharts: renderDiskChart } = useEcharts(diskChartRef);
const { renderEcharts: renderNetChart } = useEcharts(netChartRef);

const metrics = ref<SystemMetricPoint[]>([]);
const errorMsg = ref('');

// API 基础地址（用于显示）
const API_BASE = getApiUrl('');

onMounted(() => {
  loadMetrics();
});

async function loadMetrics() {
  errorMsg.value = '';
  try {
    const resp = await fetch(getApiUrl('api/metrics/system?format=json'));
    if (!resp.ok) {
      throw new Error(`接口返回异常: ${resp.status}`);
    }
    const data = await resp.json();
    metrics.value = Array.isArray(data) ? data : [];
    if (metrics.value.length === 0) {
      throw new Error('接口无数据');
    }
  } catch (error) {
    console.error(error);
    errorMsg.value = '接口异常，已回退到示例数据';
    metrics.value = buildMockMetrics();
  }

  renderCharts();
}

function renderCharts() {
  if (metrics.value.length === 0) return;

  const categories = metrics.value.map((m) => formatTimeLabel(m.ts));

  // CPU 曲线
  renderCpuChart({
    tooltip: { trigger: 'axis', formatter: '{b}<br/>CPU: {c}%' },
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
    series: [
      {
        name: 'CPU',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: metrics.value.map((m) => m.cpu_usage),
        lineStyle: { color: '#3b82f6', width: 2 },
        areaStyle: { color: 'rgba(59,130,246,0.15)' },
      },
    ],
  });

  // 内存曲线
  renderMemChart({
    tooltip: { trigger: 'axis', formatter: '{b}<br/>内存: {c}%' },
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
    series: [
      {
        name: '内存',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: metrics.value.map((m) => m.memory_usage),
        lineStyle: { color: '#f59e0b', width: 2 },
        areaStyle: { color: 'rgba(245,158,11,0.15)' },
      },
    ],
  });

  // 磁盘使用率
  renderDiskChart({
    tooltip: { trigger: 'axis', formatter: '{b}<br/>磁盘: {c}%' },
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
    series: [
      {
        name: '磁盘',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: metrics.value.map((m) => m.disk_usage),
        lineStyle: { color: '#8b5cf6', width: 2 },
        areaStyle: { color: 'rgba(139,92,246,0.15)' },
      },
    ],
  });

  renderNetChart({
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
        data: metrics.value.map((m) => m.network_sent_mbps),
        lineStyle: { color: '#6366f1', width: 2 },
        areaStyle: { color: 'rgba(99,102,241,0.12)' },
      },
      {
        name: '接收 Mbps',
        type: 'line',
        smooth: true,
        showSymbol: false,
        data: metrics.value.map((m) => m.network_recv_mbps),
        lineStyle: { color: '#ef4444', width: 2 },
        areaStyle: { color: 'rgba(239,68,68,0.12)' },
      },
    ],
  });
}

function formatTimeLabel(ts: string) {
  const d = new Date(ts);
  // 修复时区问题：使用 getUTCHours 和 getUTCMinutes
  const hh = d.getUTCHours().toString().padStart(2, '0');
  const mm = d.getUTCMinutes().toString().padStart(2, '0');
  return `${hh}:${mm}`;
}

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
</script>

<template>
  <div class="space-y-4 p-6">
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-foreground text-2xl font-bold">系统健康</h1>
        <p class="text-muted-foreground mt-1">实时监控趋势</p>
      </div>
      <span class="text-muted-foreground text-xs">数据来源：{{ API_BASE }}/api/metrics/system</span>
    </div>

    <div class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <div class="bg-card space-y-3 rounded-lg p-4 shadow">
        <div class="flex items-center justify-between">
          <span class="text-foreground font-semibold">CPU 使用率</span>
          <span class="text-muted-foreground text-xs">百分比 %</span>
        </div>
        <EchartsUI ref="cpuChartRef" class="h-64" />
      </div>

      <div class="bg-card space-y-3 rounded-lg p-4 shadow">
        <div class="flex items-center justify-between">
          <span class="text-foreground font-semibold">内存使用率</span>
          <span class="text-muted-foreground text-xs">百分比 %</span>
        </div>
        <EchartsUI ref="memChartRef" class="h-64" />
      </div>
    </div>

    <div class="grid grid-cols-1 gap-4">
      <div class="bg-card space-y-3 rounded-lg p-4 shadow">
        <div class="flex items-center justify-between">
          <span class="text-foreground font-semibold">磁盘使用率</span>
          <span class="text-muted-foreground text-xs">百分比 %</span>
        </div>
        <EchartsUI ref="diskChartRef" class="h-64" />
      </div>
    </div>

    <div class="grid grid-cols-1 gap-4">
      <div class="bg-card space-y-3 rounded-lg p-4 shadow">
        <div class="flex items-center justify-between">
          <span class="text-foreground font-semibold">网络吞吐</span>
          <span class="text-muted-foreground text-xs">发送 / 接收 Mbps</span>
        </div>
        <EchartsUI ref="netChartRef" class="h-64" />
      </div>
    </div>

    <div
      v-if="errorMsg"
      class="rounded border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-600"
    >
      {{ errorMsg }}（已使用本地示例数据）
    </div>
  </div>
</template>
