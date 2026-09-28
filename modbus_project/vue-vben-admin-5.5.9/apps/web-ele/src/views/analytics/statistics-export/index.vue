<script lang="ts" setup>
import { computed, onMounted, ref } from 'vue';

import { buildApiUrl } from '#/api/config';
import {
  ensureProductionLinesLoaded,
  PRODUCTION_LINES,
} from '#/config/production-lines';

const showApiInfo = ref(false);
const selectedFormat = ref('csv');
const activeRange = ref('');
const apiBaseUrl = ref('/api'); // 默认使用相对路径，由 Nginx 代理

function formatDateLocal(date: Date) {
  const y = date.getFullYear();
  const m = `${date.getMonth() + 1}`.padStart(2, '0');
  const d = `${date.getDate()}`.padStart(2, '0');
  return `${y}-${m}-${d}`;
}

const startDate = ref(formatDateLocal(new Date()));
const endDate = ref(formatDateLocal(new Date()));

const exportFormats = [
  { value: 'csv', label: 'CSV' },
  { value: 'pdf', label: 'PDF' },
];

// 导出状态
const exporting = ref(false);
const exportStatus = ref('');
const exportProgress = ref(0);

// API连接状态
const apiConnected = ref(false);

const quickRanges = [
  { value: 'today', label: '今日' },
  { value: 'yesterday', label: '昨日' },
  { value: 'week', label: '本周' },
  { value: 'month', label: '本月' },
];

const GROUP_LABELS: Record<string, { label: string; value: string }> = {
  'space-pouch': { label: '太空包', value: 'spacePouch' },
  'paper-bag': { label: '纸袋', value: 'paperBag' },
  filling: { label: '灌充', value: 'filling' },
  other: { label: '其它', value: 'other' },
};

// 产线分组（后端元数据驱动）
const lineGroups = computed(() => {
  const groups: Record<
    string,
    { label: string; value: string; lines: { label: string; value: string }[] }
  > = {};
  for (const line of PRODUCTION_LINES) {
    const g = line.group || 'other';
    const meta = GROUP_LABELS[g] || GROUP_LABELS.other;
    if (!groups[g]) {
      groups[g] = { label: meta.label, value: meta.value, lines: [] };
    }
    groups[g].lines.push({
      label: line.lineName,
      value: line.subTable,
    });
  }
  return Object.values(groups);
});

// 默认选中全部产线（使用数据库中的实际子表名称）
const selectedLines = ref<string[]>(
  PRODUCTION_LINES.map((l) => l.subTable),
);

onMounted(async () => {
  await ensureProductionLinesLoaded();
  selectedLines.value = PRODUCTION_LINES.map((l) => l.subTable);
});

function setQuickRange(type: string) {
  const now = new Date();
  let start = new Date(now);
  const end = new Date(now);

  switch (type) {
    case 'month': {
      start = new Date(now.getFullYear(), now.getMonth(), 1);

      break;
    }
    case 'today': {
      // start/end already today

      break;
    }
    case 'week': {
      const day = start.getDay() || 7; // Monday as first day
      start.setDate(start.getDate() - day + 1);

      break;
    }
    case 'yesterday': {
      start.setDate(start.getDate() - 1);
      end.setDate(end.getDate() - 1);

      break;
    }
    // No default
  }

  startDate.value = formatDateLocal(start);
  endDate.value = formatDateLocal(end);
  activeRange.value = type;
}

// 检测API连接状态
async function checkApiConnection() {
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000);

    const apiUrl = await buildApiUrl('/docs');
    // 更新显示的 API URL
    apiBaseUrl.value = apiUrl.replace('/docs', '');

    const response = await fetch(apiUrl, {
      method: 'HEAD',
      signal: controller.signal,
    });

    clearTimeout(timeoutId);
    apiConnected.value = response.ok;

    if (response.ok) {
      console.log('后端服务连接成功');
    } else {
      console.warn('后端服务响应异常:', response.status);
    }
  } catch (error) {
    apiConnected.value = false;
    console.error('无法连接到后端服务:', error);
  }
}

// 页面加载时检测API连接
checkApiConnection();

function handleExport() {
  if (exporting.value) {
    return; // 防止重复提交
  }

  if (!apiConnected.value) {
    alert(
      '警告：后端服务似乎未启动！\n\n请先启动后端服务：\npython run_fastapi.py',
    );
    return;
  }

  const config = {
    format: selectedFormat.value,
    start_time: `${startDate.value}T00:00:00`,
    end_time: `${endDate.value}T23:59:59`,
    sub_tables: selectedLines.value,
  };

  console.log('导出配置:', config);

  // CSV格式：使用原有的流式导出（立即下载）
  if (config.format === 'csv') {
    handleStreamExport(config);
    return;
  }

  // PDF格式：必须选择快捷时间范围，不支持自定义日期范围
  if (!activeRange.value) {
    alert(
      'PDF导出请选择快捷时间范围（今日/昨日/本周/本月）\n\n自定义日期范围仅支持CSV格式。',
    );
    return;
  }

  // PDF格式：根据快捷时间选择调用不同的导出接口
  switch (activeRange.value) {
    case 'month': {
      // 月报表导出
      handleMonthlyReportExport();

      break;
    }
    case 'today':
    case 'yesterday': {
      // 日报表导出（今日/昨日）
      handleDailyReportExport();

      break;
    }
    case 'week': {
      // 周报表导出
      handleWeeklyReportExport();

      break;
    }
    // No default
  }
}

// CSV流式导出（立即开始下载，支持大数据量）
async function handleStreamExport(config: any) {
  exporting.value = true;
  exportStatus.value = '正在生成CSV文件...';
  exportProgress.value = 0;

  try {
    const apiUrl = await buildApiUrl('/api/reports/export');

    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        sub_tables: config.sub_tables,
        start_time: config.start_time,
        end_time: config.end_time,
        format: 'csv',
        async_mode: false, // CSV使用流式同步导出
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    exportStatus.value = '正在下载...';
    const blob = await response.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const startDateStr = startDate.value.replaceAll('-', '');
    const endDateStr = endDate.value.replaceAll('-', '');
    a.download = `生产报表_${startDateStr}_${endDateStr}.zip`;
    a.click();
    window.URL.revokeObjectURL(url);

    exportStatus.value = '导出成功！';
    exportProgress.value = 100;

    setTimeout(() => {
      exporting.value = false;
      exportStatus.value = '';
      exportProgress.value = 0;
    }, 2000);

    alert('CSV报表导出成功！');
  } catch (error: any) {
    console.error('导出失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg =
        '无法连接到后端服务！\n\n请检查：\n1. 后端服务是否已启动\n2. 服务地址配置是否正确\n3. 防火墙是否阻止了连接';
    }
    alert(`导出失败: ${errorMsg}`);
    exporting.value = false;
    exportStatus.value = '';
    exportProgress.value = 0;
  }
}

// Excel/PDF后台异步导出（避免大数据量卡死）
async function handleBackgroundExport(config: any) {
  exporting.value = true;
  exportStatus.value = '正在创建导出任务...';
  exportProgress.value = 0;

  try {
    const apiUrl = await buildApiUrl('/api/reports/export');

    // 创建后台异步导出任务
    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        sub_tables: config.sub_tables,
        start_time: config.start_time,
        end_time: config.end_time,
        format: config.format,
        async_mode: true, // Excel/PDF使用异步模式
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const data = await response.json();
    const taskId = data.task_id;

    console.log('后台导出任务已创建:', taskId);
    exportStatus.value = '正在后台生成报表...';

    // 轮询查询导出进度
    pollExportProgress(taskId, config);
  } catch (error: any) {
    console.error('创建导出任务失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg =
        '无法连接到后端服务！\n\n请检查：\n1. 后端服务是否已启动\n2. 服务地址配置是否正确\n3. 防火墙是否阻止了连接';
    }
    alert(`创建导出任务失败: ${errorMsg}`);
    exporting.value = false;
    exportStatus.value = '';
    exportProgress.value = 0;
  }
}

// 日报表导出（今日/昨日）
async function handleDailyReportExport() {
  exporting.value = true;
  exportStatus.value = '正在生成日报表...';
  exportProgress.value = 0;

  try {
    const apiUrl = await buildApiUrl('/api/reports/generate/daily');

    // 确定报表日期
    const reportDate =
      activeRange.value === 'yesterday'
        ? new Date(new Date().setDate(new Date().getDate() - 1))
        : new Date();
    const reportDateStr = formatDateLocal(reportDate);

    exportStatus.value = '日报表生成中，请稍候...';
    exportProgress.value = 50;

    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        sub_tables: selectedLines.value,
        report_date: reportDateStr,
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const data = await response.json();
    console.log('日报表生成成功:', data);

    if (!data.success) {
      throw new Error(data.message || '日报表生成失败');
    }

    exportStatus.value = '正在下载文件...';
    exportProgress.value = 90;

    // 下载文件
    const downloadUrl = await buildApiUrl(
      `/api/reports/download/daily/${encodeURIComponent(data.filename)}`,
    );
    const downloadRes = await fetch(downloadUrl);

    if (!downloadRes.ok) {
      throw new Error(`下载失败: HTTP ${downloadRes.status}`);
    }

    const blob = await downloadRes.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = data.filename;
    document.body.append(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);

    exportStatus.value = '日报表导出成功！';
    exportProgress.value = 100;

    setTimeout(() => {
      exporting.value = false;
      exportStatus.value = '';
      exportProgress.value = 0;
    }, 2000);
  } catch (error: any) {
    console.error('日报表导出失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg =
        '无法连接到后端服务！\n\n请检查：\n1. 后端服务是否已启动\n2. 服务地址配置是否正确\n3. 防火墙是否阻止了连接';
    }
    alert(`日报表导出失败: ${errorMsg}`);
    exporting.value = false;
    exportStatus.value = '';
    exportProgress.value = 0;
  }
}

// 周报表导出
async function handleWeeklyReportExport() {
  exporting.value = true;
  exportStatus.value = '正在生成周报表...';
  exportProgress.value = 0;

  try {
    const apiUrl = await buildApiUrl('/api/reports/generate/weekly');

    // 使用当前选择的日期范围作为周的起止日期
    exportStatus.value = '周报表生成中，请稍候...';
    exportProgress.value = 50;

    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        sub_tables: selectedLines.value,
        start_date: startDate.value,
        end_date: endDate.value,
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const data = await response.json();
    console.log('周报表生成成功:', data);

    if (!data.success) {
      throw new Error(data.message || '周报表生成失败');
    }

    exportStatus.value = '正在下载文件...';
    exportProgress.value = 90;

    // 下载文件
    const downloadUrl = await buildApiUrl(
      `/api/reports/download/weekly/${encodeURIComponent(data.filename)}`,
    );
    const downloadRes = await fetch(downloadUrl);

    if (!downloadRes.ok) {
      throw new Error(`下载失败: HTTP ${downloadRes.status}`);
    }

    const blob = await downloadRes.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = data.filename;
    document.body.append(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);

    exportStatus.value = '周报表导出成功！';
    exportProgress.value = 100;

    setTimeout(() => {
      exporting.value = false;
      exportStatus.value = '';
      exportProgress.value = 0;
    }, 2000);
  } catch (error: any) {
    console.error('周报表导出失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg =
        '无法连接到后端服务！\n\n请检查：\n1. 后端服务是否已启动\n2. 服务地址配置是否正确\n3. 防火墙是否阻止了连接';
    }
    alert(`周报表导出失败: ${errorMsg}`);
    exporting.value = false;
    exportStatus.value = '';
    exportProgress.value = 0;
  }
}

// 月报表导出
async function handleMonthlyReportExport() {
  exporting.value = true;
  exportStatus.value = '正在生成月报表...';
  exportProgress.value = 0;

  try {
    const apiUrl = await buildApiUrl('/api/reports/generate/monthly');

    // 从开始日期提取月份
    const reportMonthStr = startDate.value.slice(0, 7); // YYYY-MM

    exportStatus.value = '月报表生成中，请稍候...';
    exportProgress.value = 50;

    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        sub_tables: selectedLines.value,
        report_month: reportMonthStr,
      }),
    });

    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `HTTP ${response.status}`);
    }

    const data = await response.json();
    console.log('月报表生成成功:', data);

    if (!data.success) {
      throw new Error(data.message || '月报表生成失败');
    }

    exportStatus.value = '正在下载文件...';
    exportProgress.value = 90;

    // 下载文件
    const downloadUrl = await buildApiUrl(
      `/api/reports/download/monthly/${encodeURIComponent(data.filename)}`,
    );
    const downloadRes = await fetch(downloadUrl);

    if (!downloadRes.ok) {
      throw new Error(`下载失败: HTTP ${downloadRes.status}`);
    }

    const blob = await downloadRes.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = data.filename;
    document.body.append(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);

    exportStatus.value = '月报表导出成功！';
    exportProgress.value = 100;

    setTimeout(() => {
      exporting.value = false;
      exportStatus.value = '';
      exportProgress.value = 0;
    }, 2000);
  } catch (error: any) {
    console.error('月报表导出失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg =
        '无法连接到后端服务！\n\n请检查：\n1. 后端服务是否已启动\n2. 服务地址配置是否正确\n3. 防火墙是否阻止了连接';
    }
    alert(`月报表导出失败: ${errorMsg}`);
    exporting.value = false;
    exportStatus.value = '';
    exportProgress.value = 0;
  }
}

// 轮询查询导出进度（每2秒查询一次）
function pollExportProgress(taskId: string, config: any) {
  const interval = setInterval(async () => {
    try {
      const apiUrl = await buildApiUrl(`/api/reports/export/status/${taskId}`);

      const res = await fetch(apiUrl);

      if (!res.ok) {
        clearInterval(interval);
        alert('查询导出进度失败');
        exporting.value = false;
        exportStatus.value = '';
        exportProgress.value = 0;
        return;
      }

      const data = await res.json();
      console.log('导出任务状态:', data);
      console.log(
        `导出进度: ${data.progress}%, 状态: ${data.status}, 消息: ${data.message}`,
      );

      // 更新进度显示
      exportProgress.value = data.progress || 0;
      exportStatus.value = data.message || '正在生成报表...';

      if (data.status === 'completed') {
        clearInterval(interval);
        exportStatus.value = '生成完成，正在下载...';

        // 验证download_url是否存在
        if (!data.download_url) {
          console.error('下载链接缺失:', data);
          alert('导出成功但未获取到下载链接，请刷新页面重试');
          exporting.value = false;
          exportStatus.value = '';
          exportProgress.value = 0;
          return;
        }

        // 下载文件 - 使用fetch+blob避免跳转
        try {
          const downloadUrl = await buildApiUrl(data.download_url);
          console.log('开始下载文件:', downloadUrl);
          const downloadRes = await fetch(downloadUrl);

          if (!downloadRes.ok) {
            throw new Error(`下载失败: HTTP ${downloadRes.status}`);
          }

          const blob = await downloadRes.blob();
          const url = window.URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          const startDateStr = startDate.value.replaceAll('-', '');
          const endDateStr = endDate.value.replaceAll('-', '');
          const extMap: Record<string, string> = {
            excel: 'xlsx',
            pdf: 'pdf',
            csv: 'csv',
          };
          a.download = `生产报表_${startDateStr}_${endDateStr}.${extMap[config.format] || 'xlsx'}`;
          document.body.append(a);
          a.click();
          a.remove();
          window.URL.revokeObjectURL(url);

          exportStatus.value = '导出成功！';
          exportProgress.value = 100;

          setTimeout(() => {
            exporting.value = false;
            exportStatus.value = '';
            exportProgress.value = 0;
          }, 2000);

          alert(`${config.format.toUpperCase()}报表导出成功！`);
        } catch (error: any) {
          console.error('下载文件失败:', error);
          alert(`下载文件失败: ${error.message}`);
          exporting.value = false;
          exportStatus.value = '';
          exportProgress.value = 0;
        }
      } else if (data.status === 'failed') {
        clearInterval(interval);
        alert(`导出失败: ${data.error || '未知错误'}`);
        exporting.value = false;
        exportStatus.value = '';
        exportProgress.value = 0;
      }
      // 其他状态(pending, processing)继续轮询
    } catch (error: any) {
      clearInterval(interval);
      console.error('查询进度失败:', error);
      alert(`查询进度失败: ${error.message}`);
      exporting.value = false;
      exportStatus.value = '';
      exportProgress.value = 0;
    }
  }, 2000); // 每2秒查询一次
}
</script>

<template>
  <div class="space-y-4 px-4 md:px-6">
    <!-- Page Header -->
    <div class="p-6">
      <h1 class="text-2xl font-bold text-gray-800 dark:text-gray-100">
        统计报表导出
      </h1>
      <p class="mt-1 text-gray-600 dark:text-gray-400">
        生成和导出详细的生产统计报表
      </p>
    </div>

    <!-- Main Content -->
    <div class="grid grid-cols-1">
      <!-- Form Section -->
      <div>
        <div class="rounded-lg bg-white p-6 shadow md:p-8 dark:bg-gray-800">
          <div class="mb-6">
            <div class="mb-3 flex items-center justify-between">
              <h2 class="text-lg font-bold text-gray-800 dark:text-gray-100">
                报表配置
              </h2>
              <div class="flex items-center gap-2">
                <span
                  :class="
                    apiConnected
                      ? 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300'
                      : 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300'
                  "
                  class="rounded px-2 py-1 text-xs font-medium"
                >
                  <span
                    class="mr-1 inline-block h-2 w-2 rounded-full"
                    :class="apiConnected ? 'bg-green-500' : 'bg-red-500'"
                  ></span>
                  {{ apiConnected ? '后端在线' : '后端离线' }}
                </span>
                <button
                  @click="checkApiConnection"
                  type="button"
                  class="rounded bg-gray-200 px-2 py-1 text-xs text-gray-700 hover:bg-gray-300 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
                >
                  检测
                </button>
              </div>
            </div>
            <div class="text-xs text-gray-500 dark:text-gray-400">
              <button
                @click="showApiInfo = !showApiInfo"
                type="button"
                class="flex items-center gap-2 font-medium text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
              >
                <span>{{ showApiInfo ? '▼' : '▶' }}</span>
                <span>API端点信息</span>
              </button>
              <div
                v-if="showApiInfo"
                class="mt-3 space-y-1 rounded bg-gray-50 p-3 dark:bg-gray-700"
              >
                <div class="font-mono">
                  CSV导出: POST /api/reports/export (async_mode=false)
                </div>
                <div class="font-mono">
                  PDF导出: POST /api/reports/export (async_mode=true)
                </div>
                <div class="font-mono">
                  状态查询: GET /api/reports/export/status/{'{task_id}'}
                </div>
                <div class="mt-2 font-mono text-blue-600 dark:text-blue-400">
                  Base: {{ apiBaseUrl }}
                </div>
              </div>
            </div>
          </div>

          <form @submit.prevent="handleExport" class="space-y-6">
            <!-- Date Range -->
            <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  class="mb-2 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                  >开始日期</label
                >
                <input
                  v-model="startDate"
                  type="date"
                  class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
                />
              </div>
              <div>
                <label
                  class="mb-2 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                  >结束日期</label
                >
                <input
                  v-model="endDate"
                  type="date"
                  class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
                />
              </div>
            </div>

            <!-- Quick Date Range -->
            <div>
              <label
                class="mb-3 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                >快捷时间</label
              >
              <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <button
                  v-for="option in quickRanges"
                  :key="option.value"
                  type="button"
                  @click="setQuickRange(option.value)"
                  :class="{
                    'border-blue-300 bg-blue-50 ring-2 ring-blue-500 dark:border-blue-700 dark:bg-blue-900':
                      activeRange === option.value,
                    'border-gray-300 bg-white dark:border-gray-600 dark:bg-gray-700':
                      activeRange !== option.value,
                  }"
                  class="rounded-lg border p-3 font-medium text-gray-700 transition duration-200 hover:border-blue-400 dark:text-gray-200 dark:hover:border-blue-500"
                >
                  {{ option.label }}
                </button>
              </div>
            </div>

            <!-- Product Lines Selection (grouped by category) -->
            <div>
              <label
                class="mb-3 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                >产线选择</label
              >
              <div class="space-y-4">
                <div
                  v-for="group in lineGroups"
                  :key="group.value"
                  class="rounded-lg border border-gray-200 p-4 dark:border-gray-700 dark:bg-gray-900"
                >
                  <div
                    class="mb-3 font-semibold text-gray-800 dark:text-gray-100"
                  >
                    {{ group.label }}
                  </div>
                  <div
                    class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4"
                  >
                    <label
                      v-for="line in group.lines"
                      :key="line.value"
                      class="flex cursor-pointer items-center gap-2"
                    >
                      <input
                        type="checkbox"
                        :value="line.value"
                        v-model="selectedLines"
                        class="h-4 w-4 rounded border-gray-300 text-blue-600 focus:ring-blue-500 dark:border-gray-600"
                      />
                      <span
                        class="text-sm font-medium text-gray-700 dark:text-gray-200"
                        >{{ line.label }}</span
                      >
                    </label>
                  </div>
                </div>
              </div>
            </div>

            <!-- Export Format -->
            <div>
              <label
                class="mb-3 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                >导出格式 <span class="text-red-500">*</span></label
              >
              <div class="grid grid-cols-2 gap-3">
                <button
                  v-for="format in exportFormats"
                  :key="format.value"
                  type="button"
                  @click="selectedFormat = format.value"
                  :class="{
                    'border-blue-300 bg-blue-50 ring-2 ring-blue-500 dark:border-blue-700 dark:bg-blue-900':
                      selectedFormat === format.value,
                    'border-gray-300 bg-white dark:border-gray-600 dark:bg-gray-700':
                      selectedFormat !== format.value,
                  }"
                  class="rounded-lg border p-3 font-medium text-gray-700 transition duration-200 hover:border-blue-400 dark:text-gray-200 dark:hover:border-blue-500"
                >
                  {{ format.label }}
                </button>
              </div>
            </div>

            <!-- Progress Display -->
            <div
              v-if="exporting"
              class="rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-700 dark:bg-blue-900"
            >
              <div class="mb-2 flex items-center gap-3">
                <div
                  class="h-5 w-5 animate-spin rounded-full border-2 border-blue-600 border-t-transparent"
                ></div>
                <span class="font-medium text-blue-800 dark:text-blue-200">{{
                  exportStatus
                }}</span>
              </div>
              <div
                v-if="exportProgress > 0"
                class="h-2.5 w-full rounded-full bg-gray-200 dark:bg-gray-700"
              >
                <div
                  class="h-2.5 rounded-full bg-blue-600 transition-all duration-300"
                  :style="{ width: `${exportProgress}%` }"
                ></div>
              </div>
              <div
                v-if="exportProgress > 0"
                class="mt-1 text-sm text-blue-700 dark:text-blue-300"
              >
                进度: {{ exportProgress }}%
              </div>
            </div>

            <!-- Action Button -->
            <div
              class="flex gap-3 border-t border-gray-200 pt-4 dark:border-gray-700"
            >
              <button
                type="submit"
                :disabled="exporting"
                :class="{
                  'cursor-not-allowed bg-gray-400': exporting,
                  'bg-blue-600 hover:bg-blue-700': !exporting,
                }"
                class="flex flex-1 items-center justify-center gap-2 rounded-lg py-2.5 font-semibold text-white transition duration-200"
              >
                <span>📥</span>
                {{ exporting ? '导出中...' : '导出报表' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>
