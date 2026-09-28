<script lang="ts" setup>
import type { LineStatus } from '#/api/production';

import { computed, onMounted, onUnmounted, ref } from 'vue';
import { useRouter } from 'vue-router';

import { getAllLineStatus, getSystemMetrics } from '#/api/production';
import {
  ensureProductionLinesLoaded,
  FALLBACK_PRODUCTION_LINES,
  getLineDetailPathByName,
  PRODUCTION_LINES,
} from '#/config/production-lines';

const router = useRouter();

// 从后端获取的告警统计
const alertStats = ref({
  total: 0,
  critical: 0,
  warning: 0,
});

// 计算告警数量 - 从后端获取的每日实际数量
const totalAlerts = computed(() => alertStats.value.total);
const errorCount = computed(() => alertStats.value.critical);
const warningCount = computed(() => alertStats.value.warning);

// 存储当日的告警列表（用于判断每个产线是否有告警）
const todayAlerts = ref<any[]>([]);

type SystemMetricPoint = {
  cpu_usage: number;
  disk_usage: number;
  load_1min: number;
  memory_usage: number;
  memory_used_gb: number;
  network_recv_mbps: number;
  network_sent_mbps: number;
  process_count: number;
  swap_usage: number;
  ts: string;
  uptime_hours: number;
};

const metrics = ref<SystemMetricPoint[]>([]);
const latestMetric = computed(() => metrics.value[metrics.value.length - 1]);

// 定时刷新间隔（毫秒）
const REFRESH_INTERVAL = 30_000; // 30秒
let refreshTimer: null | number = null;

const uptimeText = computed(() => {
  if (!latestMetric.value) return '';
  const hours = latestMetric.value.uptime_hours || 0;
  const days = Math.floor(hours / 24);
  const remainH = Math.floor(hours % 24);
  return `${days}天 ${remainH}小时`;
});

// 总设备数 = 产线数量
const totalDevices = computed(
  () =>
    lineStatus.value.length +
    paperBagLines.value.length +
    fillingLines.value.length,
);

// 生产中设备数 = 运行状态的产线数量（只有 running 状态算生产中）
const producingDevices = computed(
  () =>
    lineStatus.value.filter((line) => line.status === 'running').length +
    paperBagLines.value.filter((line) => line.status === 'running').length +
    fillingLines.value.filter((line) => line.status === 'running').length,
);

onMounted(() => {
  loadMetrics();
  loadLineStatus();
  loadAlertStats();

  // 启动定时刷新
  refreshTimer = window.setInterval(() => {
    loadMetrics();
    loadLineStatus();
    loadAlertStats();
  }, REFRESH_INTERVAL);
});

onUnmounted(() => {
  // 清理定时器
  if (refreshTimer) {
    clearInterval(refreshTimer);
    refreshTimer = null;
  }
});

// 从后端API获取当天告警统计
async function loadAlertStats() {
  try {
    // 获取今天的日期
    const today = new Date();
    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, '0');
    const day = String(today.getDate()).padStart(2, '0');
    const todayStr = `${year}-${month}-${day}`; // YYYY-MM-DD 格式

    // 查询今天的所有告警（不限制已读/未读）
    // 添加 format=json 参数确保返回 JSON 而不是 HTML
    const url = `/api/alerts?start_date=${todayStr}&end_date=${todayStr}&limit=10000&offset=0&format=json`;

    const response = await fetch(url, {
      headers: {
        'Accept': 'application/json',
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const result = await response.json();

    if (result.success && result.data) {
      const alerts = result.data;
      todayAlerts.value = alerts; // 存储当日告警列表
      alertStats.value = {
        total: alerts.length,
        critical: alerts.filter((a: any) => a.type === 'critical').length,
        warning: alerts.filter((a: any) => a.type === 'warning').length,
      };
      console.log('[概览] 今日告警统计:', alertStats.value);

      // 更新产线的告警状态
      updateLineAlertStatus();
    }
  } catch (error) {
    console.error('[概览] 获取告警统计失败:', error);
  }
}

/** 告警里的产线名 → 概览卡片名（由元数据推导，兼容 lineName / displayName / subTable） */
function buildAlertLineNameMapping(): Record<string, string> {
  const map: Record<string, string> = {};
  const lines =
    PRODUCTION_LINES.length > 0 ? PRODUCTION_LINES : FALLBACK_PRODUCTION_LINES;
  for (const l of lines) {
    // 概览卡片：纸袋/灌装历史上用无 # 的 displayName，太空包用 lineName
    const cardName =
      l.group === 'paper-bag' || l.group === 'filling'
        ? l.displayName || l.lineName.replace(/#$/, '')
        : l.lineName;
    map[l.lineName] = cardName;
    map[l.displayName] = cardName;
    map[l.subTable] = cardName;
    map[l.lineName.replace(/#$/, '')] = cardName;
  }
  return map;
}

// 检查并更新每个产线的告警状态
function updateLineAlertStatus() {
  const lineNameMapping = buildAlertLineNameMapping();

  const allLines = [
    ...lineStatus.value,
    ...paperBagLines.value,
    ...fillingLines.value,
  ];

  allLines.forEach((line) => {
    const hasAlert = todayAlerts.value.some((alert: any) => {
      const alertLineName = alert.productionLine || alert.production_line || '';
      const displayName = lineNameMapping[alertLineName] || alertLineName;
      return displayName === line.name || alertLineName === line.name;
    });
    line.hasAlert = hasAlert;
  });
}

function buildFallbackLineStatus(): {
  space: LineStatus[];
  paper: LineStatus[];
  filling: LineStatus[];
} {
  const lines =
    PRODUCTION_LINES.length > 0 ? PRODUCTION_LINES : FALLBACK_PRODUCTION_LINES;
  const mk = (name: string): LineStatus => ({
    name,
    status: 'down',
    statusLabel: '待机',
    uptime: 0,
    output: 0,
  });
  return {
    space: lines
      .filter((l) => (l.group || 'space-pouch') === 'space-pouch')
      .map((l) => mk(l.lineName)),
    paper: lines
      .filter((l) => l.group === 'paper-bag')
      .map((l) => mk(l.displayName || l.lineName.replace(/#$/, ''))),
    filling: lines
      .filter((l) => l.group === 'filling')
      .map((l) => mk(l.displayName || l.lineName.replace(/#$/, ''))),
  };
}

async function loadMetrics() {
  try {
    console.log('Loading system metrics...');
    const data = await getSystemMetrics();
    console.log('System metrics loaded:', data);
    metrics.value = Array.isArray(data) ? data : [];
    if (metrics.value.length === 0) {
      console.warn('No system metrics data, using fallback');
      metrics.value = buildMockMetrics();
    }
  } catch (error) {
    console.error('load metrics failed', error);
    metrics.value = buildMockMetrics();
  }
}

const _fb = buildFallbackLineStatus();
const lineStatus = ref<LineStatus[]>(_fb.space);
const paperBagLines = ref<LineStatus[]>(_fb.paper);
const fillingLines = ref<LineStatus[]>(_fb.filling);

function lineGroupOf(name: string): string {
  const lines =
    PRODUCTION_LINES.length > 0 ? PRODUCTION_LINES : FALLBACK_PRODUCTION_LINES;
  const hit = lines.find(
    (l) =>
      l.lineName === name ||
      l.displayName === name ||
      l.subTable === name ||
      l.lineName.replace(/#$/, '') === name,
  );
  return hit?.group || 'space-pouch';
}

async function loadLineStatus() {
  try {
    console.log('Loading line status...');
    await ensureProductionLinesLoaded();
    const data = await getAllLineStatus();
    console.log('Line status loaded:', data);
    if (data && data.length > 0) {
      lineStatus.value = data.filter(
        (line) => lineGroupOf(line.name) === 'space-pouch',
      );
      paperBagLines.value = data.filter(
        (line) => lineGroupOf(line.name) === 'paper-bag',
      );
      fillingLines.value = data.filter(
        (line) => lineGroupOf(line.name) === 'filling',
      );

      // 加载完产线数据后，重新应用告警状态
      if (todayAlerts.value.length > 0) {
        updateLineAlertStatus();
      }
    } else {
      console.warn('No line status data available, setting all lines to down');
      const fb = buildFallbackLineStatus();
      lineStatus.value = fb.space;
      paperBagLines.value = fb.paper;
      fillingLines.value = fb.filling;
      if (todayAlerts.value.length > 0) {
        updateLineAlertStatus();
      }
    }
  } catch (error) {
    console.error('Failed to load line status:', error);
    console.error(
      'Error details:',
      error instanceof Error ? error.message : String(error),
    );
    const fb = buildFallbackLineStatus();
    lineStatus.value = fb.space;
    paperBagLines.value = fb.paper;
    fillingLines.value = fb.filling;
    if (todayAlerts.value.length > 0) {
      updateLineAlertStatus();
    }
  }
}

function statusBadgeClass(status: 'down' | 'running' | 'warning') {
  if (status === 'running')
    return 'bg-green-500/10 text-green-600 dark:text-green-400';
  if (status === 'warning')
    return 'bg-amber-500/10 text-amber-600 dark:text-amber-400';
  // down 状态（待机）使用蓝色
  return 'bg-blue-500/10 text-blue-600 dark:text-blue-400';
}

// 格式化重量显示
function formatWeight(weight: number): string {
  if (weight === 0) return '0.00';
  const kg = weight.toFixed(2);
  const t = (weight / 1000).toFixed(4);
  return `${kg} (${t}T)`;
}

// 跳转到告警中心
function goToAlertCenter() {
  router.push('/dashboard/alert-center');
}

// 跳转到产线详情页（path 由 production-lines 元数据推导）
function goToLineDetail(lineName: string) {
  const route = getLineDetailPathByName(lineName);
  if (route) {
    router.push(route);
  } else {
    console.warn(`No route configured for line: ${lineName}`);
  }
}

// --------------------
// Mock fallback
// --------------------
function buildMockMetrics(): SystemMetricPoint[] {
  const now = Date.now();
  return Array.from({ length: 6 }).map((_, idx) => {
    const ts = new Date(now - (5 - idx) * 5 * 60 * 1000).toISOString();
    const cpu = 40 + Math.random() * 20;
    const mem = 60 + Math.random() * 15;
    return {
      ts,
      cpu_usage: Number(cpu.toFixed(1)),
      memory_usage: Number(mem.toFixed(1)),
      memory_used_gb: Number(((mem / 100) * 32).toFixed(1)),
      swap_usage: 8,
      disk_usage: 55,
      uptime_hours: 230 + Math.random() * 10,
      process_count: 180,
      load_1min: Number((0.6 + Math.random() * 0.5).toFixed(2)),
      network_sent_mbps: 8.2,
      network_recv_mbps: 10.4,
    };
  });
}
</script>

<template>
  <div class="p-6">
    <div class="mb-4 flex items-center justify-between">
      <h1 class="text-2xl font-bold">系统概览</h1>
    </div>
    <div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground text-sm">总设备数</div>
        <div class="mt-2 text-3xl font-bold">{{ totalDevices }}</div>
      </div>
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground text-sm">生产中</div>
        <div class="mt-2 text-3xl font-bold text-green-600">
          {{ producingDevices }}
        </div>
      </div>
      <div
        class="bg-card cursor-pointer rounded-lg p-4 shadow transition-shadow hover:shadow-lg"
        @click="goToAlertCenter"
      >
        <div class="flex items-start justify-between">
          <div>
            <div class="text-muted-foreground text-sm">告警数量</div>
            <div class="mt-2 text-3xl font-bold text-red-600">
              {{ totalAlerts }}
            </div>
            <div class="text-muted-foreground mt-2 text-xs">
              严重: {{ errorCount }} | 警告: {{ warningCount }}
            </div>
          </div>
          <span class="text-xl text-red-500">🔔</span>
        </div>
      </div>
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground text-sm">系统运行时间</div>
        <div class="mt-2 text-xl font-bold" v-if="latestMetric">
          {{ uptimeText }}
        </div>
        <div class="mt-2 text-xl font-bold opacity-40" v-else>加载中…</div>
        <div class="text-muted-foreground mt-2 text-xs" v-if="latestMetric">
          CPU {{ latestMetric.cpu_usage }}% · 内存
          {{ latestMetric.memory_usage }}% · 负载 {{ latestMetric.load_1min }}
        </div>
      </div>
    </div>

    <!-- 产线状态图 -->
    <div class="bg-card mt-4 rounded-lg p-4 shadow">
      <div class="mb-3 flex items-start justify-between">
        <div>
          <div class="text-muted-foreground text-sm">
            产线状态 · 太空包实时状态
          </div>
          <div class="mt-1 text-lg font-semibold">实时生产监控</div>
        </div>
        <span class="text-muted-foreground text-xs">
          <span
            class="mr-1 inline-block h-2 w-2 animate-pulse rounded-full bg-green-500"
          ></span>
          每30秒更新
        </span>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="line in lineStatus"
          :key="line.name"
          class="bg-card cursor-pointer rounded-lg border p-3 transition-all hover:shadow-md"
          :class="[
            line.hasAlert
              ? 'border-2 border-red-500 bg-red-50 dark:bg-red-950'
              : 'border-border',
          ]"
          @click="goToLineDetail(line.name)"
        >
          <div class="mb-2 flex items-start justify-between">
            <div>
              <div class="text-foreground font-semibold">{{ line.name }}</div>
            </div>
            <span
              class="rounded-full px-2 py-1 text-xs font-semibold"
              :class="statusBadgeClass(line.status)"
            >
              {{ line.statusLabel }}
            </span>
          </div>
          <div class="text-muted-foreground space-y-1 text-xs">
            <div class="flex items-center justify-between">
              <span>批号</span>
              <span class="text-foreground font-medium">{{
                line.batchNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>序号</span>
              <span class="text-foreground font-medium">{{
                line.serialNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>LOT NO.</span>
              <span class="text-foreground font-medium">{{
                line.lotNo || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>当前批次合计重量</span>
              <span class="text-foreground font-bold"
                >{{ formatWeight(line.output) }} KG</span
              >
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 产线状态纸袋实时状态 -->
    <div class="bg-card mt-4 rounded-lg p-4 shadow">
      <div class="mb-3 flex items-start justify-between">
        <div>
          <div class="text-muted-foreground text-sm">
            产线状态 · 纸袋实时状态
          </div>
          <div class="mt-1 text-lg font-semibold">实时生产监控</div>
        </div>
        <span class="text-muted-foreground text-xs">
          <span
            class="mr-1 inline-block h-2 w-2 animate-pulse rounded-full bg-green-500"
          ></span>
          每30秒更新
        </span>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="line in paperBagLines"
          :key="line.name"
          class="bg-card cursor-pointer rounded-lg border p-3 transition-all hover:shadow-md"
          :class="[
            line.hasAlert
              ? 'border-2 border-red-500 bg-red-50 dark:bg-red-950'
              : 'border-border',
          ]"
          @click="goToLineDetail(line.name)"
        >
          <div class="mb-2 flex items-start justify-between">
            <div>
              <div class="text-foreground font-semibold">{{ line.name }}</div>
            </div>
            <span
              class="rounded-full px-2 py-1 text-xs font-semibold"
              :class="statusBadgeClass(line.status)"
            >
              {{ line.statusLabel }}
            </span>
          </div>
          <div class="text-muted-foreground space-y-1 text-xs">
            <div class="flex items-center justify-between">
              <span>批号</span>
              <span class="text-foreground font-medium">{{
                line.batchNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>序号</span>
              <span class="text-foreground font-medium">{{
                line.serialNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>规格号</span>
              <span class="text-foreground font-medium">{{
                line.specNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>当前批次合计重量</span>
              <span class="text-foreground font-bold"
                >{{ formatWeight(line.output) }} KG</span
              >
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 产线状态灌冲实时状态 -->
    <div class="bg-card mt-4 rounded-lg p-4 shadow">
      <div class="mb-3 flex items-start justify-between">
        <div>
          <div class="text-muted-foreground text-sm">
            产线状态 · 灌冲实时状态
          </div>
          <div class="mt-1 text-lg font-semibold">实时生产监控</div>
        </div>
        <span class="text-muted-foreground text-xs">
          <span
            class="mr-1 inline-block h-2 w-2 animate-pulse rounded-full bg-green-500"
          ></span>
          每30秒更新
        </span>
      </div>
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div
          v-for="line in fillingLines"
          :key="line.name"
          class="bg-card cursor-pointer rounded-lg border p-3 transition-all hover:shadow-md"
          :class="[
            line.hasAlert
              ? 'border-2 border-red-500 bg-red-50 dark:bg-red-950'
              : 'border-border',
          ]"
          @click="goToLineDetail(line.name)"
        >
          <div class="mb-2 flex items-start justify-between">
            <div>
              <div class="text-foreground font-semibold">{{ line.name }}</div>
            </div>
            <span
              class="rounded-full px-2 py-1 text-xs font-semibold"
              :class="statusBadgeClass(line.status)"
            >
              {{ line.statusLabel }}
            </span>
          </div>
          <div class="text-muted-foreground space-y-1 text-xs">
            <div class="flex items-center justify-between">
              <span>批号</span>
              <span class="text-foreground font-medium">{{
                line.batchNumber || '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>包装机测试值(kg)1#</span>
              <span class="text-foreground font-medium">{{
                line.testValue1 !== undefined
                  ? line.testValue1.toFixed(2)
                  : '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>包装机测试值(kg)2#</span>
              <span class="text-foreground font-medium">{{
                line.testValue2 !== undefined
                  ? line.testValue2.toFixed(2)
                  : '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>包装机测试值(kg)3#</span>
              <span class="text-foreground font-medium">{{
                line.testValue3 !== undefined
                  ? line.testValue3.toFixed(2)
                  : '--'
              }}</span>
            </div>
            <div class="flex items-center justify-between">
              <span>包装机测试值(kg)4#</span>
              <span class="text-foreground font-medium">{{
                line.testValue4 !== undefined
                  ? line.testValue4.toFixed(2)
                  : '--'
              }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>
