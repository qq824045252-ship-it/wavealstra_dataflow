<script lang="ts" setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';

import {
  deleteAlertsInBatch,
  markAlertAsRead,
  markAlertsAsReadBatch,
  queryAlerts,
} from '#/api/production';
import {
  LINE_NAME_TO_SUB_TABLE,
  PRODUCTION_LINES,
} from '#/config/production-lines';

// 告警中心只保留 BBPM-1# 产线
const ALERT_CENTER_LINES = PRODUCTION_LINES.filter(
  (line) => line.lineName === 'BBPM-1#',
);
import { useAlertStore } from '#/store/alert';

const activeTab = ref<'history' | 'realtime'>('realtime');
const activeFilter = ref<'' | 'error' | 'info' | 'warning'>('');
const autoRefreshTimer = ref<NodeJS.Timeout | null>(null);
const alertStore = useAlertStore();

// 详情模态框相关
const showDetailModal = ref(false);
const detailData = ref<any>(null);
const loadingDetail = ref(false);
const currentAlertDetail = ref<any>(null);

// 存储从后端加载的实时告警
const realtimeAlertsFromBackend = ref<any[]>([]);
const readingAlertIds = ref<string[]>([]);
const batchReadLoading = ref(false);
const selectedHistoryAlertIds = ref<string[]>([]);
const historyDeleteLoading = ref(false);

const formatAlertDate = (value: string) => {
  if (!value) return '';

  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN');
};

const mapBackendAlert = (alert: any) => ({
  id: alert.id,
  title: alert.title,
  message: alert.message,
  date: formatAlertDate(alert.timestamp || alert.date),
  type: alert.type === 'critical' ? 'error' : alert.type,
  isRead: alert.isRead,
  productionLine: alert.productionLine,
  avatar: `https://avatar.vercel.sh/${alert.productionLine}`,
});

const isAlertReading = (alertId: string) => readingAlertIds.value.includes(alertId);
const isHistoryAlertSelected = (alertId: string) =>
  selectedHistoryAlertIds.value.includes(alertId);

// 从后端API获取实时告警（当天的未读告警）
const fetchRealtimeAlertsFromBackend = async () => {
  try {
    console.log('[告警中心] 开始查询实时告警...');

    // 获取今天的日期
    const today = new Date();
    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, '0');
    const day = String(today.getDate()).padStart(2, '0');
    const todayStr = `${year}-${month}-${day}`;

    // 查询当天的未读告警
    const response = await queryAlerts({
      is_read: false,
      start_date: todayStr,
      end_date: todayStr,
      limit: 500, // 获取当天未读告警
      offset: 0,
    });

    console.log('[告警中心] API响应:', response);

    if (response && response.success) {
      realtimeAlertsFromBackend.value = response.data.map(mapBackendAlert);

      console.log(
        `[告警中心] 从后端加载了 ${realtimeAlertsFromBackend.value.length} 条实时告警`,
        realtimeAlertsFromBackend.value,
      );
    } else {
      console.warn('[告警中心] API返回数据格式异常:', response);
      realtimeAlertsFromBackend.value = [];
    }
  } catch (error) {
    console.error('[告警中心] 加载实时告警失败:', error);
    realtimeAlertsFromBackend.value = [];
  }
};

const refreshAlertLists = async () => {
  await fetchRealtimeAlertsFromBackend();
  await loadHistoryFromBackend();
};

const markRealtimeAlertAsRead = async (alertId: string) => {
  if (isAlertReading(alertId)) {
    return;
  }

  readingAlertIds.value = [...readingAlertIds.value, alertId];

  try {
    await markAlertAsRead(alertId);
    alertStore.markAsRead(alertId);
    await refreshAlertLists();
  } catch (error) {
    console.error('[告警中心] 标记已读失败:', error);
  } finally {
    readingAlertIds.value = readingAlertIds.value.filter((id) => id !== alertId);
  }
};

const clearRealtimeAlerts = async () => {
  const alertIds = realtimeAlertsFromBackend.value.map((alert) => alert.id);

  if (alertIds.length === 0 || batchReadLoading.value) {
    return;
  }

  batchReadLoading.value = true;

  try {
    await markAlertsAsReadBatch(alertIds);
    alertStore.markAllAsRead();
    await refreshAlertLists();
  } catch (error) {
    console.error('[告警中心] 清空实时告警失败:', error);
  } finally {
    batchReadLoading.value = false;
  }
};

// 启动自动刷新
const startAutoRefresh = () => {
  // 立即执行一次
  fetchRealtimeAlertsFromBackend();

  // 每30秒自动刷新
  autoRefreshTimer.value = setInterval(() => {
    fetchRealtimeAlertsFromBackend();
  }, 30_000);

  console.log('[告警中心] 已启动自动刷新 (每30秒从后端API获取)');
};

// 停止自动刷新
const stopAutoRefresh = () => {
  if (autoRefreshTimer.value) {
    clearInterval(autoRefreshTimer.value);
    autoRefreshTimer.value = null;
    console.log('告警中心: 已停止自动刷新');
  }
};

// 组件挂载时启动自动刷新
onMounted(() => {
  startAutoRefresh();
  // 加载历史告警
  loadHistoryFromBackend();
});

// 组件卸载时停止自动刷新
onUnmounted(() => {
  stopAutoRefresh();
});

// Realtime alerts (from backend API)
const realtimeAlerts = computed(() => {
  let alerts = realtimeAlertsFromBackend.value;

  // Apply type filter
  switch (activeFilter.value) {
    case 'error': {
      alerts = alerts.filter((a) => a.type === 'error');

      break;
    }
    case 'info': {
      alerts = alerts.filter((a) => a.type === 'info');

      break;
    }
    case 'warning': {
      alerts = alerts.filter((a) => a.type === 'warning');

      break;
    }
    // No default
  }

  return alerts;
});

// Statistics - 统计所有实时告警（未读）
const errorCount = computed(
  () =>
    realtimeAlertsFromBackend.value.filter((a) => a.type === 'error').length,
);

const warningCount = computed(
  () =>
    realtimeAlertsFromBackend.value.filter((a) => a.type === 'warning').length,
);

const infoCount = computed(
  () => realtimeAlertsFromBackend.value.filter((a) => a.type === 'info').length,
);

// 查看告警详情
const viewDetail = async (alertId: string) => {
  // 从实时告警和历史告警中查找alert对象
  const alert = [
    ...realtimeAlertsFromBackend.value,
    ...backendHistoryAlerts.value,
  ].find((a) => a.id === alertId);

  if (!alert) {
    console.error('未找到告警:', alertId);
    return;
  }

  console.log('查看告警详情:', alert);

  currentAlertDetail.value = alert;
  showDetailModal.value = true;
  loadingDetail.value = true;
  detailData.value = null;

  try {
    // 使用告警对象的productionLine字段
    const productionLine = alert.productionLine || '';

    // 使用统一配置的产线名称到子表映射
    const subTable = LINE_NAME_TO_SUB_TABLE[productionLine];

    if (!productionLine || !subTable) {
      console.error('无法识别产线:', productionLine, '告警:', alert);
      detailData.value = { error: `无法识别产线: ${productionLine}` };
      loadingDetail.value = false;
      return;
    }

    console.log('产线:', productionLine, '子表:', subTable);

    // 获取产线数据 - 使用和CP5_1页面相同的API
    const response = await fetch(`/api/production/data?sub_table=${subTable}&format=json`);

    if (!response.ok) {
      console.error('API响应错误:', response.status, response.statusText);
      throw new Error(`获取数据失败: ${response.status}`);
    }

    const data = await response.json();
    console.log('获取到的数据行数:', data.length);

    // 解析告警日期时间 (格式: 2024/12/10 14:30:25)
    const alertDateStr = alert.date;
    console.log('告警时间字符串:', alertDateStr);

    // 将告警时间转换为时间戳
    const alertTimestamp = new Date(
      alertDateStr.replaceAll('/', '-'),
    ).getTime();
    console.log('告警时间戳:', alertTimestamp);

    // 查找最接近的数据点（容差 10 秒）
    let matchedRow = null;
    let minDiff = Infinity;

    for (const row of data) {
      // 兼容 ts 和 日期时间 两种列名
      const timestampValue = row.ts || row['日期时间'];

      if (timestampValue) {
        // 直接比较时间戳，不需要时区转换
        const rowTimestamp = new Date(timestampValue).getTime();
        const diff = Math.abs(rowTimestamp - alertTimestamp);

        if (diff < minDiff) {
          minDiff = diff;
          matchedRow = row;
        }
      }
    }

    console.log('最小时间差(ms):', minDiff, '匹配到的行:', matchedRow);

    if (matchedRow && minDiff < 60_000) {
      // 60秒容差（1分钟）
      detailData.value = matchedRow;
    } else {
      detailData.value = {
        error: `未找到对应时间点的数据\n告警时间: ${alertDateStr}\n最接近数据时间差: ${(minDiff / 1000).toFixed(1)}秒`,
      };
    }
  } catch (error) {
    console.error('获取告警详情失败:', error);
    detailData.value = { error: '获取数据失败' };
  } finally {
    loadingDetail.value = false;
  }
};

// 获取字段标签
const getFieldLabel = (field: number | string): string => {
  const fieldStr = String(field);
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
  return labels[fieldStr] || fieldStr;
};

// 格式化字段值
const formatValue = (field: number | string, value: any): string => {
  if (value === null || value === undefined) {
    return '--';
  }

  const fieldStr = String(field);
  if (fieldStr === 'ts' || fieldStr === '日期时间') {
    // 格式化时间戳，直接使用原始时间，不需要时区转换
    const date = new Date(value);
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
  }

  return String(value);
};

// History filter
const historyFilter = ref({
  startDate: '',
  endDate: '',
  type: '',
  productionLine: '',
  readStatus: '',
});

// 从后端加载的历史告警
const backendHistoryAlerts = ref<any[]>([]);
const loadingHistory = ref(false);

// 从后端加载历史告警
const loadHistoryFromBackend = async () => {
  loadingHistory.value = true;
  try {
    // 构建查询参数
    const queryParams: any = {
      limit: 1000, // 获取较多数据
      offset: 0,
    };

    if (historyFilter.value.startDate) {
      queryParams.start_date = historyFilter.value.startDate;
    }
    if (historyFilter.value.endDate) {
      queryParams.end_date = historyFilter.value.endDate;
    }
    if (historyFilter.value.productionLine) {
      queryParams.production_line = historyFilter.value.productionLine;
    }
    if (historyFilter.value.type) {
      // 将前端类型映射到后端类型
      const typeMap: Record<string, string> = {
        error: 'critical',
        warning: 'warning',
      };
      queryParams.alert_type =
        typeMap[historyFilter.value.type] || historyFilter.value.type;
    }
    if (historyFilter.value.readStatus === 'read') {
      queryParams.is_read = true;
    } else if (historyFilter.value.readStatus === 'unread') {
      queryParams.is_read = false;
    }

    console.log('查询历史告警:', queryParams);
    const response = await queryAlerts(queryParams);

    if (response.success) {
      backendHistoryAlerts.value = response.data.map(mapBackendAlert);
      selectedHistoryAlertIds.value = selectedHistoryAlertIds.value.filter((id) =>
        backendHistoryAlerts.value.some((alert) => alert.id === id),
      );

      console.log(`成功加载 ${backendHistoryAlerts.value.length} 条历史告警`);
    }
  } catch (error) {
    console.error('加载历史告警失败:', error);
    // 失败时使用前端store的数据作为后备
    backendHistoryAlerts.value = [];
  } finally {
    loadingHistory.value = false;
  }
};

const filteredHistory = computed(() => {
  // 只使用后端数据
  let results = [...backendHistoryAlerts.value];

  // Apply active filter from statistics cards
  switch (activeFilter.value) {
    case 'error': {
      results = results.filter((alert) => alert.type === 'error');

      break;
    }
    case 'info': {
      results = results.filter((alert) => alert.type === 'info');

      break;
    }
    case 'warning': {
      results = results.filter((alert) => alert.type === 'warning');

      break;
    }
    // No default
  }

  // 按时间倒序排序
  results.sort((a, b) => {
    const dateA = new Date(a.date.replaceAll('/', '-')).getTime();
    const dateB = new Date(b.date.replaceAll('/', '-')).getTime();
    return dateB - dateA;
  });

  return results;
});

// Pagination
const currentPage = ref(1);
const pageSize = ref(10);
const totalPages = computed(() =>
  Math.ceil(filteredHistory.value.length / pageSize.value),
);
const paginatedHistory = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value;
  const end = start + pageSize.value;
  return filteredHistory.value.slice(start, end);
});

const allPaginatedHistorySelected = computed(
  () =>
    paginatedHistory.value.length > 0 &&
    paginatedHistory.value.every((alert) => isHistoryAlertSelected(alert.id)),
);

const selectedHistoryCount = computed(() => selectedHistoryAlertIds.value.length);

function toggleHistorySelection(alertId: string) {
  if (isHistoryAlertSelected(alertId)) {
    selectedHistoryAlertIds.value = selectedHistoryAlertIds.value.filter(
      (id) => id !== alertId,
    );
    return;
  }

  selectedHistoryAlertIds.value = [...selectedHistoryAlertIds.value, alertId];
}

function toggleSelectAllPaginatedHistory() {
  const pageIds = paginatedHistory.value.map((alert) => alert.id);

  if (allPaginatedHistorySelected.value) {
    selectedHistoryAlertIds.value = selectedHistoryAlertIds.value.filter(
      (id) => !pageIds.includes(id),
    );
    return;
  }

  selectedHistoryAlertIds.value = Array.from(
    new Set([...selectedHistoryAlertIds.value, ...pageIds]),
  );
}

async function deleteSelectedHistoryAlerts() {
  const alertIds = [...selectedHistoryAlertIds.value];

  if (alertIds.length === 0 || historyDeleteLoading.value) {
    return;
  }

  historyDeleteLoading.value = true;

  try {
    await deleteAlertsInBatch(alertIds);

    alertIds.forEach((alertId) => {
      alertStore.deleteAlert(alertId);
      alertStore.deleteHistoryAlert(alertId);
    });

    selectedHistoryAlertIds.value = [];
    await refreshAlertLists();
  } catch (error) {
    console.error('[告警中心] 批量删除历史告警失败:', error);
  } finally {
    historyDeleteLoading.value = false;
  }
}

function searchHistory() {
  currentPage.value = 1;
  selectedHistoryAlertIds.value = [];
  loadHistoryFromBackend();
}

// 导出历史报警为Excel
const exportToExcel = () => {
  const data = filteredHistory.value;
  if (data.length === 0) {
    return;
  }

  const typeLabel = (type: string) => {
    const map: Record<string, string> = {
      error: '严重告警',
      warning: '警告告警',
      info: '信息提示',
      success: '成功',
    };
    return map[type] || type;
  };

  const headers = ['时间', '产线', '告警类型', '标题', '内容', '状态'];

  const rowsHtml = data
    .map((alert) => {
      const cells = [
        alert.date,
        alert.productionLine || '',
        typeLabel(alert.type),
        alert.title,
        alert.message,
        alert.isRead ? '已读' : '未读',
      ];
      const typeCss =
        alert.type === 'error'
          ? 'color:#dc2626;font-weight:700;'
          : alert.type === 'warning'
            ? 'color:#f97316;font-weight:700;'
            : '';
      return `<tr>${cells.map((c, i) => `<td style="border:1px solid #ddd;padding:4px 6px;white-space:nowrap;${i === 2 ? typeCss : ''}">${c}</td>`).join('')}</tr>`;
    })
    .join('');

  const html = `
    <html>
      <head>
        <meta charset="UTF-8" />
        <style>
          table { border-collapse: collapse; font-family: Microsoft YaHei, Arial, sans-serif; font-size: 12px; }
          th { background: #f3f4f6; border: 1px solid #ddd; padding: 6px; text-align: center; white-space: nowrap; }
        </style>
      </head>
      <body>
        <table>
          <thead>
            <tr>${headers.map((h) => `<th>${h}</th>`).join('')}</tr>
          </thead>
          <tbody>
            ${rowsHtml}
          </tbody>
        </table>
      </body>
    </html>
  `;

  const blob = new Blob([html], {
    type: 'application/vnd.ms-excel;charset=utf-8;',
  });
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.setAttribute('href', url);
  link.setAttribute('download', `历史报警_${Date.now()}.xls`);
  link.style.visibility = 'hidden';
  document.body.append(link);
  link.click();
  link.remove();
};

// 监听历史标签切换，自动加载数据
watch(activeTab, (newTab) => {
  if (newTab === 'history') {
    selectedHistoryAlertIds.value = [];
    loadHistoryFromBackend();
  }
});

function filterByType(type: 'error' | 'info' | 'warning') {
  // Toggle filter - click again to clear
  activeFilter.value = activeFilter.value === type ? '' : type;
  currentPage.value = 1;
  selectedHistoryAlertIds.value = [];
}
</script>

<template>
  <div class="space-y-4 p-6">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-foreground text-2xl font-bold">告警中心</h1>
        <p class="text-muted-foreground mt-1">实时监控和历史告警记录管理</p>
      </div>
    </div>

    <div class="bg-card rounded-lg p-6 shadow">
      <div class="mb-6 flex items-center justify-between">
        <h2 class="text-foreground text-lg font-semibold">告警统计</h2>
        <button
          v-if="activeFilter"
          @click="activeFilter = ''"
          class="bg-muted text-foreground hover:bg-muted/80 flex items-center gap-1 rounded px-3 py-1.5 text-sm transition"
        >
          <span class="text-xs">✕</span>
          清除筛选
        </button>
      </div>
      <div class="grid grid-cols-1 gap-6 md:grid-cols-3">
        <!-- 严重告警 -->
        <div
          @click="filterByType('error')"
          :class="{ 'border-red-500 shadow-lg': activeFilter === 'error' }"
          class="border-border bg-card cursor-pointer rounded-lg border-2 p-5 transition-all duration-300 hover:border-red-300 hover:shadow-md"
        >
          <div class="flex items-center justify-between">
            <div class="flex-1">
              <div class="mb-3 flex items-center gap-2">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-lg bg-red-500/10"
                >
                  <svg
                    class="h-5 w-5 text-red-600"
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path
                      fill-rule="evenodd"
                      d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z"
                      clip-rule="evenodd"
                    />
                  </svg>
                </div>
                <div>
                  <p class="text-muted-foreground text-sm">严重告警</p>
                  <p class="text-2xl font-bold text-red-600">
                    {{ errorCount }}
                  </p>
                </div>
              </div>
              <div
                class="text-muted-foreground flex items-center gap-1 text-xs"
              >
                <svg
                  class="h-3 w-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M13 7l5 5m0 0l-5 5m5-5H6"
                  />
                </svg>
                点击筛选查看
              </div>
            </div>
          </div>
        </div>

        <!-- 警告告警 -->
        <div
          @click="filterByType('warning')"
          :class="{ 'border-yellow-500 shadow-lg': activeFilter === 'warning' }"
          class="border-border bg-card cursor-pointer rounded-lg border-2 p-5 transition-all duration-300 hover:border-yellow-300 hover:shadow-md"
        >
          <div class="flex items-center justify-between">
            <div class="flex-1">
              <div class="mb-3 flex items-center gap-2">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-lg bg-yellow-500/10"
                >
                  <svg
                    class="h-5 w-5 text-yellow-600"
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path
                      fill-rule="evenodd"
                      d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z"
                      clip-rule="evenodd"
                    />
                  </svg>
                </div>
                <div>
                  <p class="text-muted-foreground text-sm">警告告警</p>
                  <p class="text-2xl font-bold text-yellow-600">
                    {{ warningCount }}
                  </p>
                </div>
              </div>
              <div
                class="text-muted-foreground flex items-center gap-1 text-xs"
              >
                <svg
                  class="h-3 w-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M13 7l5 5m0 0l-5 5m5-5H6"
                  />
                </svg>
                点击筛选查看
              </div>
            </div>
          </div>
        </div>

        <!-- 信息提示 -->
        <div
          @click="filterByType('info')"
          :class="{ 'border-blue-500 shadow-lg': activeFilter === 'info' }"
          class="border-border bg-card cursor-pointer rounded-lg border-2 p-5 transition-all duration-300 hover:border-blue-300 hover:shadow-md"
        >
          <div class="flex items-center justify-between">
            <div class="flex-1">
              <div class="mb-3 flex items-center gap-2">
                <div
                  class="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-500/10"
                >
                  <svg
                    class="h-5 w-5 text-blue-600"
                    fill="currentColor"
                    viewBox="0 0 20 20"
                  >
                    <path
                      fill-rule="evenodd"
                      d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z"
                      clip-rule="evenodd"
                    />
                  </svg>
                </div>
                <div>
                  <p class="text-muted-foreground text-sm">信息提示</p>
                  <p class="text-2xl font-bold text-blue-600">
                    {{ infoCount }}
                  </p>
                </div>
              </div>
              <div
                class="text-muted-foreground flex items-center gap-1 text-xs"
              >
                <svg
                  class="h-3 w-3"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="2"
                    d="M13 7l5 5m0 0l-5 5m5-5H6"
                  />
                </svg>
                点击筛选查看
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Tabs -->
    <div class="bg-card rounded-lg shadow">
      <div class="border-border border-b">
        <nav class="-mb-px flex">
          <button
            @click="activeTab = 'realtime'"
            :class="{
              'border-blue-500 text-blue-600': activeTab === 'realtime',
              'text-muted-foreground hover:text-foreground hover:border-border border-transparent':
                activeTab !== 'realtime',
            }"
            class="border-b-2 px-6 py-4 font-semibold transition"
          >
            实时报警
            <span
              v-if="realtimeAlerts.length > 0"
              class="ml-2 rounded-full bg-red-500/10 px-2 py-0.5 text-xs text-red-600"
            >
              {{ realtimeAlerts.length }}
            </span>
          </button>
          <button
            @click="activeTab = 'history'"
            :class="{
              'border-blue-500 text-blue-600': activeTab === 'history',
              'text-muted-foreground hover:text-foreground hover:border-border border-transparent':
                activeTab !== 'history',
            }"
            class="border-b-2 px-6 py-4 font-semibold transition"
          >
            历史报警
          </button>
        </nav>
      </div>

      <!-- Realtime Alerts Tab -->
      <div v-if="activeTab === 'realtime'" class="p-6">
        <div
          v-if="realtimeAlerts.length > 0"
          class="mb-4 flex items-center justify-between rounded-lg bg-gray-50 px-4 py-3"
        >
          <div class="text-sm text-gray-600">
            当前共有 {{ realtimeAlerts.length }} 条未读实时告警
          </div>
          <div class="flex items-center gap-2">
            <button
              @click="fetchRealtimeAlertsFromBackend"
              class="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 transition hover:bg-gray-100"
            >
              刷新
            </button>
            <button
              @click="clearRealtimeAlerts"
              :disabled="batchReadLoading"
              :class="{ 'cursor-not-allowed opacity-50': batchReadLoading }"
              class="rounded-lg bg-blue-500 px-4 py-2 text-sm text-white transition hover:bg-blue-600"
            >
              {{ batchReadLoading ? '处理中...' : '全部标记已读' }}
            </button>
          </div>
        </div>

        <div v-if="realtimeAlerts.length === 0" class="py-12 text-center">
          <span class="text-6xl opacity-20">✓</span>
          <p class="text-muted-foreground mt-4 text-lg">暂无实时告警</p>
        </div>

        <div v-else class="space-y-3">
          <div
            v-for="alert in realtimeAlerts"
            :key="alert.id"
            :class="{
              'border-l-4 border-red-500 bg-red-50': alert.type === 'error',
              'border-l-4 border-yellow-500 bg-yellow-50':
                alert.type === 'warning',
              'border-l-4 border-blue-500 bg-blue-50': alert.type === 'info',
              'border-l-4 border-green-500 bg-green-50':
                alert.type === 'success',
            }"
            class="animate-pulse-once flex items-start justify-between rounded p-4 transition hover:shadow-md"
          >
            <div class="flex-1">
              <div class="flex items-center gap-2">
                <h3
                  :class="{
                    'text-red-800': alert.type === 'error',
                    'text-yellow-800': alert.type === 'warning',
                    'text-blue-800': alert.type === 'info',
                    'text-green-800': alert.type === 'success',
                  }"
                  class="font-semibold"
                >
                  {{ alert.title }}
                </h3>
                <span
                  v-if="alert.productionLine"
                  class="rounded bg-purple-500/10 px-2 py-0.5 text-xs font-medium text-purple-600 dark:text-purple-400"
                  >{{ alert.productionLine }}</span
                >
                <span
                  class="inline-block h-2 w-2 animate-ping rounded-full bg-red-500"
                ></span>
              </div>
              <p
                :class="{
                  'text-red-700': alert.type === 'error',
                  'text-yellow-700': alert.type === 'warning',
                  'text-blue-700': alert.type === 'info',
                  'text-green-700': alert.type === 'success',
                }"
                class="mt-1 text-sm"
              >
                {{ alert.message }}
              </p>
            </div>
            <div class="ml-4 flex items-center gap-3">
              <span
                :class="{
                  'text-red-600': alert.type === 'error',
                  'text-yellow-600': alert.type === 'warning',
                  'text-blue-600': alert.type === 'info',
                  'text-green-600': alert.type === 'success',
                }"
                class="whitespace-nowrap text-xs font-semibold"
              >
                {{ alert.date }}
              </span>
              <button
                @click="viewDetail(alert.id)"
                class="rounded bg-green-500 px-3 py-1.5 text-xs text-white transition hover:bg-green-600"
              >
                详情
              </button>
              <button
                @click="markRealtimeAlertAsRead(alert.id)"
                :disabled="isAlertReading(alert.id)"
                :class="{ 'cursor-not-allowed opacity-50': isAlertReading(alert.id) }"
                class="rounded bg-blue-500 px-3 py-1.5 text-xs text-white transition hover:bg-blue-600"
              >
                {{ isAlertReading(alert.id) ? '处理中...' : '标记已读' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- History Alerts Tab -->
      <div v-if="activeTab === 'history'" class="p-6">
        <!-- Filter Section -->
        <div class="mb-6 rounded-lg bg-gray-50 p-4">
          <div class="grid grid-cols-1 gap-4 md:grid-cols-6">
            <div>
              <label class="mb-2 block text-sm font-semibold text-gray-700"
                >开始日期</label
              >
              <input
                v-model="historyFilter.startDate"
                type="date"
                class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label class="mb-2 block text-sm font-semibold text-gray-700"
                >结束日期</label
              >
              <input
                v-model="historyFilter.endDate"
                type="date"
                class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
            <div>
              <label class="mb-2 block text-sm font-semibold text-gray-700"
                >产线</label
              >
              <select
                v-model="historyFilter.productionLine"
                class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">全部产线</option>
                <option
                  v-for="line in ALERT_CENTER_LINES"
                  :key="line.lineName"
                  :value="line.lineName"
                >
                  {{ line.lineName }}
                </option>
              </select>
            </div>
            <div>
              <label class="mb-2 block text-sm font-semibold text-gray-700"
                >告警类型</label
              >
              <select
                v-model="historyFilter.type"
                class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">全部类型</option>
                <option value="error">严重告警</option>
                <option value="warning">警告告警</option>
                <option value="info">信息提示</option>
              </select>
            </div>
            <div>
              <label class="mb-2 block text-sm font-semibold text-gray-700"
                >读取状态</label
              >
              <select
                v-model="historyFilter.readStatus"
                class="w-full rounded-lg border border-gray-300 px-3 py-2 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                <option value="">全部状态</option>
                <option value="read">已读</option>
                <option value="unread">未读</option>
              </select>
            </div>
            <div class="flex items-end gap-2">
              <button
                @click="searchHistory"
                class="w-full rounded-lg bg-blue-500 px-4 py-2 text-white transition hover:bg-blue-600"
              >
                查询
              </button>
              <button
                @click="exportToExcel"
                class="w-full whitespace-nowrap rounded-lg bg-green-500 px-4 py-2 text-white transition hover:bg-green-600"
              >
                导出Excel
              </button>
            </div>
          </div>
        </div>

        <!-- History List -->
        <div v-if="filteredHistory.length === 0" class="py-12 text-center">
          <span class="text-6xl opacity-20">📋</span>
          <p class="mt-4 text-lg text-gray-500">暂无历史记录</p>
        </div>

        <div v-else class="space-y-3">
          <div class="flex items-center justify-between rounded-lg bg-gray-50 px-4 py-3">
            <label class="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                :checked="allPaginatedHistorySelected"
                @change="toggleSelectAllPaginatedHistory"
                class="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              选中当前页
            </label>
            <div class="flex items-center gap-3">
              <span class="text-sm text-gray-600">
                已选 {{ selectedHistoryCount }} 条
              </span>
            </div>
          </div>

          <div
            v-for="alert in paginatedHistory"
            :key="alert.id"
            :class="{
              'border-l-4 border-red-500 bg-red-50': alert.type === 'error',
              'border-l-4 border-yellow-500 bg-yellow-50':
                alert.type === 'warning',
              'border-l-4 border-blue-500 bg-blue-50': alert.type === 'info',
              'border-l-4 border-green-500 bg-green-50':
                alert.type === 'success',
            }"
            class="flex items-start justify-between rounded p-4 opacity-80 transition hover:shadow-md"
          >
            <div class="flex flex-1 items-start gap-3">
              <input
                type="checkbox"
                :checked="isHistoryAlertSelected(alert.id)"
                @change="toggleHistorySelection(alert.id)"
                class="mt-1 h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              <div class="flex-1">
              <div class="flex items-center gap-2">
                <h3
                  :class="{
                    'text-red-800': alert.type === 'error',
                    'text-yellow-800': alert.type === 'warning',
                    'text-blue-800': alert.type === 'info',
                    'text-green-800': alert.type === 'success',
                  }"
                  class="font-semibold"
                >
                  {{ alert.title }}
                </h3>
                <span
                  class="rounded bg-purple-500/10 px-2 py-0.5 text-xs font-medium text-purple-600 dark:text-purple-400"
                  >{{ alert.productionLine }}</span
                >
                <span
                  :class="alert.isRead ? 'bg-green-500/10 text-green-600' : 'bg-orange-500/10 text-orange-600'"
                  class="rounded px-2 py-0.5 text-xs font-medium"
                >
                  {{ alert.isRead ? '已读' : '未读' }}
                </span>
              </div>
              <p
                :class="{
                  'text-red-600 dark:text-red-400': alert.type === 'error',
                  'text-yellow-600 dark:text-yellow-400':
                    alert.type === 'warning',
                  'text-blue-600 dark:text-blue-400': alert.type === 'info',
                  'text-green-600 dark:text-green-400':
                    alert.type === 'success',
                }"
                class="mt-1 text-sm"
              >
                {{ alert.message }}
              </p>
              </div>
            </div>
            <div class="ml-4 flex items-center gap-3">
              <span
                :class="{
                  'text-red-600': alert.type === 'error',
                  'text-yellow-600': alert.type === 'warning',
                  'text-blue-600': alert.type === 'info',
                  'text-green-600': alert.type === 'success',
                }"
                class="whitespace-nowrap text-xs"
              >
                {{ alert.date }}
              </span>
              <button
                @click="viewDetail(alert.id)"
                class="rounded bg-gray-100 px-3 py-1.5 text-xs text-gray-700 transition hover:bg-gray-200"
              >
                详情
              </button>
            </div>
          </div>

          <!-- Pagination -->
          <div
            class="flex items-center justify-between border-t border-gray-200 pt-4"
          >
            <div class="text-sm text-gray-600">
              共 {{ filteredHistory.length }} 条记录，当前显示
              {{ (currentPage - 1) * pageSize + 1 }} -
              {{ Math.min(currentPage * pageSize, filteredHistory.length) }} 条
            </div>
            <div class="flex gap-2">
              <button
                @click="currentPage--"
                :disabled="currentPage === 1"
                :class="{ 'cursor-not-allowed opacity-50': currentPage === 1 }"
                class="rounded border border-gray-300 px-3 py-1 transition hover:bg-gray-50"
              >
                上一页
              </button>
              <button
                @click="currentPage++"
                :disabled="currentPage >= totalPages"
                :class="{
                  'cursor-not-allowed opacity-50': currentPage >= totalPages,
                }"
                class="rounded border border-gray-300 px-3 py-1 transition hover:bg-gray-50"
              >
                下一页
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 告警详情模态框 -->
    <div
      v-if="showDetailModal"
      class="fixed inset-0 z-[9999] flex items-center justify-center bg-black/50"
      @click="showDetailModal = false"
    >
      <div
        class="bg-card mx-4 max-h-[80vh] w-full max-w-2xl overflow-hidden rounded-lg shadow-xl"
        @click.stop
      >
        <div
          class="border-border border-b bg-gradient-to-r from-blue-500 to-blue-600 p-6"
        >
          <div class="flex items-center justify-between">
            <h2 class="text-xl font-bold text-white">告警详情</h2>
            <button
              @click="showDetailModal = false"
              class="text-white hover:text-gray-200"
            >
              <svg
                class="h-6 w-6"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </button>
          </div>
        </div>

        <div v-if="loadingDetail" class="p-8 text-center">
          <div
            class="mx-auto mb-3 h-12 w-12 animate-spin rounded-full border-b-2 border-blue-500"
          ></div>
          <p class="text-muted-foreground">加载中...</p>
        </div>

        <div
          v-else-if="detailData && !detailData.error"
          class="max-h-[calc(80vh-180px)] overflow-y-auto p-6"
        >
          <div class="space-y-3">
            <div
              v-for="(value, key) in detailData"
              :key="key"
              class="border-border hover:bg-accent/50 flex border-b py-2"
            >
              <div class="text-foreground w-1/3 pr-4 font-semibold">
                {{ getFieldLabel(key) }}
              </div>
              <div class="text-foreground w-2/3">
                {{ formatValue(key, value) }}
              </div>
            </div>
          </div>
        </div>

        <div v-else-if="detailData && detailData.error" class="p-8 text-center">
          <svg
            class="mx-auto mb-4 h-16 w-16 text-red-500"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2"
              d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
            />
          </svg>
          <p class="whitespace-pre-line text-lg font-semibold text-red-600">
            {{ detailData.error }}
          </p>
        </div>

        <div v-else class="p-8 text-center">
          <p class="text-gray-500">暂无数据</p>
        </div>

        <div class="flex justify-end border-t border-gray-200 bg-gray-50 p-4">
          <button
            @click="showDetailModal = false"
            class="rounded bg-gray-500 px-4 py-2 text-white transition hover:bg-gray-600"
          >
            关闭
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@keyframes pulse-once {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.8;
  }
}

.animate-pulse-once {
  animation: pulse-once 1s ease-in-out;
}
</style>
