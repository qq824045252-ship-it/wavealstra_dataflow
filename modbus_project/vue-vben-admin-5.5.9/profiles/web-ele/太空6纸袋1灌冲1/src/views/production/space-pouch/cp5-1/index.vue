<script lang="ts" setup>
import type { ProductionData } from '#/api/production';

import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';

import * as echarts from 'echarts';
import {
  ElButton,
  ElCheckbox,
  ElDialog,
  ElInputNumber,
  ElMessage,
  ElOption,
  ElSelect,
  ElTable,
  ElTableColumn,
} from 'element-plus';

import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';

const apiDataEndpoint = ref('');
const apiDataDisplay = computed(() =>
  apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=CP5-1#` : '',
);

const showHistoryModal = ref(false);
const queryStartDate = ref('');
const queryEndDate = ref('');
const selectedQueryField = ref('');
const queryValue = ref('');
const fieldValueOptions = ref<string[]>([]);
const historyResults = ref<ProductionData[]>([]);
const hasQueried = ref(false);
const isMaximized = ref(false);
const modalMaxHeight = ref(70);
const modalWidth = ref(50);
const loading = ref(false);
const refreshTimer = ref<NodeJS.Timeout | null>(null);
const selectedQuickDate = ref<string>(''); // 新增：用于追踪当前选中的快捷日期按钮
const isUpdatingFromShortcut = ref(false); // 新增：标记是否正在从快捷按钮更新日期

// 报警值设定相关
const showThresholdModal = ref(false);
const showOnlyEnabled = ref(true); // 是否只显示启用的阈值（默认只显示启用的）

// 列趋势图相关
const showTrendModal = ref(false);
const trendColumn = ref<null | { label: string; prop: string }>(null);
const trendChartEl = ref<HTMLElement | null>(null);
let trendChartInstance: echarts.ECharts | null = null;

const trendDialogTitle = computed(() => {
  if (!trendColumn.value) return '趋势图';
  return `${trendColumn.value.label} 趋势`;
});

// 获取字段显示标签 - 直接使用后端返回的列名（不进行任何翻译）
const getFieldLabel = (key: string) => {
  if (!key) return '';
  // 直接返回原始列名，后端已经处理了custom_name映射
  return key;
};

// 辅助函数：从数据项中获取时间戳字段（兼容 ts 和 日期时间）
const getItemTimestamp = (item: any) => {
  return item['日期时间'] || item.ts || item.timestamp || '';
};

// 表格列定义（动态生成）
const tableColumns = ref<any[]>([]);

interface ThresholdConfig {
  field: string;
  name: string;
  // 固定阈值模式
  warningMin: number | undefined;
  warningMax: number | undefined;
  criticalMin: number | undefined;
  criticalMax: number | undefined;
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  zeroGuardAbs?: number;
  enabled?: boolean;
}

const thresholdConfigs = ref<ThresholdConfig[]>([]);

// 过滤后的阈值配置（根据是否只显示启用的）
const filteredThresholdConfigs = computed(() => {
  if (!showOnlyEnabled.value) {
    return thresholdConfigs.value;
  }
  return thresholdConfigs.value.filter((config) => config.enabled === true);
});

// 初始化阈值配置
const initThresholdConfigs = async () => {
  try {
    // 从API加载配置
    console.log('[CP5-1] 开始加载阈值配置...');
    // 使用统一配置的API地址
    const response = await fetch(getApiUrl('threshold/config/cp5_1'));
    let configs: ThresholdConfig[] = [];

    if (response.ok) {
      const data = await response.json();
      console.log('[CP5-1] 从API加载的阈值配置:', data);
      if (data.configs && Array.isArray(data.configs)) {
        configs = data.configs.map((c: any) => ({
          ...c,
          thresholdMode: c.thresholdMode || 'fixed',
          enabled: c.enabled ?? false,
        }));
      }
    } else {
      console.warn(
        '[CP5-1] 加载阈值配置失败:',
        response.status,
        response.statusText,
      );
    }
    thresholdConfigs.value = configs;

    console.log('[CP5-1] 最终阈值配置数量:', thresholdConfigs.value.length);
    console.log(
      '[CP5-1] 有效阈值配置:',
      thresholdConfigs.value.filter(
        (c) =>
          c.warningMin !== null ||
          c.warningMax !== null ||
          c.criticalMin !== null ||
          c.criticalMax !== null,
      ),
    );
  } catch (error) {
    console.error('[CP5-1] 读取阈值配置失败', error);
    thresholdConfigs.value = [];
  }
};


// 获取可用的基准字段列表（排除当前字段，返回 field+name 对象供下拉选择）
const getAvailableRefFields = (currentField: string) => {
  return thresholdConfigs.value
    .filter((c) => c.field !== currentField)
    .map((c) => ({ field: c.field, name: c.name }));
};

// 监听模态框打开，重新初始化配置（确保最新列名）
watch(showThresholdModal, (val) => {
  if (val) {
    initThresholdConfigs();
  }
});

// 打开历史模态框时，默认日期为今天（如果未设置）
watch(showHistoryModal, (val) => {
  if (val) {
    const today = new Date();
    const yyyy = today.getFullYear();
    const mm = String(today.getMonth() + 1).padStart(2, '0');
    const dd = String(today.getDate()).padStart(2, '0');
    const todayStr = `${yyyy}-${mm}-${dd}`;
    if (!queryStartDate.value) queryStartDate.value = todayStr;
    if (!queryEndDate.value) queryEndDate.value = todayStr;
  }
});

// 保存阈值配置
const saveThresholds = async () => {
  try {
    // 使用统一配置的API地址
    const response = await fetch(getApiUrl('threshold/config/cp5_1'), {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(thresholdConfigs.value),
    });

    if (response.ok) {
      const result = await response.json();
      showThresholdModal.value = false;
      ElMessage.success(`阈值配置已保存到文件：${result.file}`);
    } else {
      ElMessage.error(`保存失败：${response.statusText}`);
    }
  } catch (error) {
    console.error('保存阈值配置失败', error);
    ElMessage.error('保存阈值配置失败');
  }
};

// 获取报警等级
const getAlarmLevel = (
  field: string,
  value: number | string,
  rowData?: Record<string, any>,
) => {
  if (value === '--' || value === undefined || value === null) return 'normal';
  const num = Number(value);
  if (isNaN(num)) return 'normal';

  // 同时支持按 field（数据库列名）和 name（显示名）匹配
  const config = thresholdConfigs.value.find(
    (c) => c.field === field || c.name === field,
  );
  if (!config) return 'normal';

  // 如果阈值禁用，则不报警
  if (config.enabled === false) return 'normal';

  const zeroGuardAbs =
    config.zeroGuardAbs === undefined || config.zeroGuardAbs === null
      ? undefined
      : Math.abs(Number(config.zeroGuardAbs));

  if (
    zeroGuardAbs !== undefined &&
    !isNaN(zeroGuardAbs) &&
    zeroGuardAbs > 0 &&
    Math.abs(num) <= zeroGuardAbs
  ) {
    return 'normal';
  }

  // 获取阈值（支持动态阈值模式）
  const isDynamic = config.thresholdMode === 'dynamic';
  let warningMin = config.warningMin;
  let warningMax = config.warningMax;
  let criticalMin = config.criticalMin;
  let criticalMax = config.criticalMax;

  if (isDynamic && config.refField && rowData) {
    // refField 是数据库列名，需要找到对应的显示名来从 rowData 取值
    const refConfig = thresholdConfigs.value.find(
      (c) => c.field === config.refField,
    );
    const refKey = refConfig ? refConfig.name : config.refField;
    const refValueRaw = rowData[refKey] ?? rowData[config.refField];
    if (refValueRaw !== undefined && refValueRaw !== null) {
      const refValue = Number(refValueRaw);
      if (!isNaN(refValue)) {
        if (
          zeroGuardAbs !== undefined &&
          !isNaN(zeroGuardAbs) &&
          zeroGuardAbs > 0 &&
          Math.abs(refValue) <= zeroGuardAbs
        ) {
          return 'normal';
        }
        if (config.warningOffsetMin !== undefined && config.warningOffsetMin !== null) {
          warningMin = refValue - config.warningOffsetMin;
        }
        if (config.warningOffsetMax !== undefined && config.warningOffsetMax !== null) {
          warningMax = refValue + config.warningOffsetMax;
        }
        if (config.criticalOffsetMin !== undefined && config.criticalOffsetMin !== null) {
          criticalMin = refValue - config.criticalOffsetMin;
        }
        if (config.criticalOffsetMax !== undefined && config.criticalOffsetMax !== null) {
          criticalMax = refValue + config.criticalOffsetMax;
        }
      }
    }
  }

  // 先检查警告告警 - 必须同时检查 !== undefined 和 !== null
  const isWarning =
    (warningMin !== undefined &&
      warningMin !== null &&
      num < warningMin) ||
    (warningMax !== undefined &&
      warningMax !== null &&
      num > warningMax);

  // 再检查严重告警 (更严重，优先级更高) - 必须同时检查 !== undefined 和 !== null
  const isCritical =
    (criticalMin !== undefined &&
      criticalMin !== null &&
      num < criticalMin) ||
    (criticalMax !== undefined &&
      criticalMax !== null &&
      num > criticalMax);

  // 调试日志 - 仅在有告警时打印
  if (isCritical || isWarning) {
    console.log(`[告警检测] 字段: ${field}, 值: ${num}, 配置:`, {
      warningMin: config.warningMin,
      warningMax: config.warningMax,
      criticalMin: config.criticalMin,
      criticalMax: config.criticalMax,
      告警级别: isCritical ? 'critical' : 'warning',
    });
  }

  // 严重告警优先返回
  if (isCritical) return 'critical';
  if (isWarning) return 'warning';

  return 'normal';
};

// 原始生产线数据
const productionData = ref<ProductionData[]>([]);

// 统计数据
const statistics = computed(() => {
  const data = productionData.value;
  if (data.length === 0) {
    return {
      productionSpeed: '0',
      deviceStatus: '待机',
      currentBatchWeight: '0',
      deviceTemp: '0°C',
    };
  }

  const latest = data[0]; // 最新数据
  if (!latest) {
    return {
      productionSpeed: '0',
      deviceStatus: '待机',
      currentBatchWeight: '0',
      deviceTemp: '0°C',
    };
  }

  // 动态判断设备状态（默认待机，与概览页面一致）
  let deviceStatus = '待机';

  // 获取时间戳字段（可能是 ts 或 日期时间）
  const timestampField = '日期时间' in latest ? '日期时间' : 'ts';
  const latestTimestamp = latest[timestampField];

  if (latestTimestamp) {
    try {
      // 解析时间戳
      let lastUpdateTime: Date;
      if (typeof latestTimestamp === 'string') {
        // 处理字符串格式时间戳
        lastUpdateTime = new Date(latestTimestamp.replace('T', ' '));
      } else if (latestTimestamp instanceof Date) {
        lastUpdateTime = latestTimestamp;
      } else {
        lastUpdateTime = new Date(latestTimestamp);
      }

      const now = new Date();
      const diffMinutes = (now.getTime() - lastUpdateTime.getTime()) / 60_000;

      // 判断逻辑：与概览页面保持一致，基于数据时间戳
      // < 5分钟 -> 生产中
      // 5-15分钟 -> 告警
      // > 15分钟 -> 待机
      if (diffMinutes < 5) {
        deviceStatus = '生产中';
      } else if (diffMinutes < 15) {
        deviceStatus = '告警';
      } else {
        deviceStatus = '待机';
      }
    } catch (error) {
      console.warn('时间戳解析失败:', error, latestTimestamp);
      deviceStatus = '待机';
    }
  }

  // 使用表格数据中的最新累计重量值（表格数据已经过批号筛选）
  const tableData = currentTableData.value;

  // 使用后端返回的字段名：合计重量(kg) - 注意API返回的字段名带单位
  const latestCumulativeWeight =
    tableData.length > 0 ? tableData[0]?.['合计重量(kg)'] || 0 : 0;

  return {
    productionSpeed: `${formatNumber(latest?.['包装重量(kg)'] || latest?.bzzl_cn || 0)} 件/小时`,
    deviceStatus,
    currentBatchWeight: formatNumber(latestCumulativeWeight),
    deviceTemp: '36.5°C', // 这个可能需要从其他接口获取
  };
});

// 时间格式化函数
const formatTimestamp = (value: unknown) => {
  if (value === null || value === undefined || value === '') return '--';

  try {
    let date: Date | null = null;

    if (value instanceof Date) {
      date = value;
    } else if (typeof value === 'number') {
      date = new Date(value);
    } else if (typeof value === 'string') {
      const s = value.trim();

      if (/z$/i.test(s)) {
        const parsed = new Date(s);
        date = new Date(
          parsed.getTime() + parsed.getTimezoneOffset() * 60 * 1000,
        );
      } else {
        const m = s.match(
          /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,3}))?)?)?$/,
        );
        if (m) {
          const year = Number(m[1]);
          const month = Number(m[2]) - 1;
          const day = Number(m[3]);
          const hour = Number(m[4] ?? 0);
          const minute = Number(m[5] ?? 0);
          const second = Number(m[6] ?? 0);
          const ms = Number((m[7] ?? '0').padEnd(3, '0'));
          date = new Date(year, month, day, hour, minute, second, ms);
        } else {
          date = new Date(s);
        }
      }
    } else {
      return String(value);
    }

    if (!date || Number.isNaN(date.getTime())) return String(value);

    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
  } catch (error) {
    console.error('时间格式化错误:', error, value);
    return String(value);
  }
};

// 数字格式化函数
const formatNumber = (value: any) => {
  if (value === null || value === undefined || value === '') return '--';
  const num = Number(value);
  if (isNaN(num)) return value;
  // 如果是整数，直接显示；如果是小数，保留两位小数
  return num % 1 === 0 ? num.toString() : num.toFixed(2);
};

// 图表数据
const chartData = computed(() => {
  if (productionData.value.length === 0) return { times: [], values: [] };

  // 获取最新一条记录的批号作为过滤条件（数据已按时间倒序排列）
  const latestBatchNumber = productionData.value[0]?.批号;

  console.log('图表筛选 - 原始数据条数:', productionData.value.length);
  console.log('图表筛选 - 最新批号:', latestBatchNumber);
  console.log('图表筛选 - 批号类型:', typeof latestBatchNumber);

  // 如果批号无效，显示所有数据
  if (
    latestBatchNumber === null ||
    latestBatchNumber === undefined ||
    latestBatchNumber === ''
  ) {
    console.warn('图表筛选 - 批号无效，显示所有数据');
    const sortedData = [...productionData.value].sort((a, b) => {
      const tsA = getItemTimestamp(a);
      const tsB = getItemTimestamp(b);
      return new Date(tsA).getTime() - new Date(tsB).getTime();
    });
    return {
      times: sortedData.map((item) => formatTimestamp(getItemTimestamp(item))),
      values: sortedData.map((item) => Number(item['合计重量(kg)']) || 0),
    };
  }

  // 只显示与最新记录相同批号的数据（严格相等）
  const filteredData = productionData.value.filter((item) => {
    const match = item.批号 === latestBatchNumber;
    if (!match) {
      console.log(
        `图表筛选 - 过滤掉: 批号=${item.批号}, 目标=${latestBatchNumber}`,
      );
    }
    return match;
  });

  console.log('图表筛选 - 筛选后数据条数:', filteredData.length);

  // 按时间正序排列（图表需要时间顺序）
  const sortedData = [...filteredData].sort((a, b) => {
    const tsA = getItemTimestamp(a);
    const tsB = getItemTimestamp(b);
    return new Date(tsA).getTime() - new Date(tsB).getTime();
  });

  return {
    times: sortedData.map((item) => formatTimestamp(getItemTimestamp(item))),
    values: sortedData.map((item) => Number(item['合计重量(kg)']) || 0),
  };
});

// 图表实例
let chartInstance: echarts.ECharts | null = null;

const drawTrendChart = () => {
  if (!trendChartEl.value || !trendColumn.value) return;
  if (productionData.value.length === 0) return;

  if (trendChartInstance) {
    trendChartInstance.dispose();
    trendChartInstance = null;
  }

  const latestBatchNumber = (productionData.value[0] as any)?.批号;
  const source =
    latestBatchNumber === null ||
    latestBatchNumber === undefined ||
    latestBatchNumber === ''
      ? productionData.value
      : productionData.value.filter(
          (item: any) => item?.批号 === latestBatchNumber,
        );

  const sorted = [...source].sort((a: any, b: any) => {
    const tsA = getItemTimestamp(a);
    const tsB = getItemTimestamp(b);
    return new Date(tsA).getTime() - new Date(tsB).getTime();
  });

  const maxPoints = 200;
  const sliced =
    sorted.length > maxPoints
      ? sorted.slice(sorted.length - maxPoints)
      : sorted;
  const times: string[] = [];
  const values: number[] = [];
  for (const item of sliced as any[]) {
    const v = Number(item[trendColumn.value.prop]);
    if (Number.isNaN(v)) continue;
    times.push(formatTimestamp(getItemTimestamp(item)));
    values.push(v);
  }

  trendChartInstance = echarts.init(trendChartEl.value);

  const option: echarts.EChartsOption = {
    title: {
      text: trendDialogTitle.value,
      left: 'center',
      textStyle: { fontSize: 16, fontWeight: 'bold', color: '#333' },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ccc',
      borderWidth: 1,
      textStyle: { color: '#333' },
    },
    grid: { left: '3%', right: '4%', bottom: '8%', containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: times,
      axisLabel: { color: '#666', fontSize: 10, rotate: 30 },
    },
    yAxis: {
      type: 'value',
      axisLabel: { color: '#666' },
      splitLine: { lineStyle: { color: '#e5e7eb' } },
    },
    series: [
      {
        name: trendColumn.value.label,
        type: 'line',
        data: values,
        smooth: true,
        lineStyle: { width: 3, color: '#3b82f6' },
        areaStyle: { color: 'rgba(59, 130, 246, 0.12)' },
        symbol: 'circle',
        symbolSize: 6,
        itemStyle: { color: '#3b82f6', borderColor: '#ffffff', borderWidth: 2 },
      },
    ],
  };

  trendChartInstance.setOption(option);
};

const openColumnTrend = (col: {
  isNumeric?: boolean;
  label: string;
  prop: string;
}) => {
  if (!col?.prop) return;
  if (!col.isNumeric) {
    ElMessage.warning('该列不是数值列，无法查看趋势');
    return;
  }
  if (productionData.value.length === 0) {
    ElMessage.warning('暂无数据，无法查看趋势');
    return;
  }

  trendColumn.value = { prop: col.prop, label: col.label };
  showTrendModal.value = true;
};

watch(showTrendModal, (val) => {
  if (!val && trendChartInstance) {
    trendChartInstance.dispose();
    trendChartInstance = null;
  }
});

// 绘制图表
const drawChart = () => {
  const chartElement = document.querySelector('#cp5-cumulative-chart');
  if (!chartElement || chartData.value.times.length === 0) return;

  // 如果已经存在图表实例，先销毁
  if (chartInstance) {
    chartInstance.dispose();
  }

  // 初始化图表
  chartInstance = echarts.init(chartElement as HTMLElement);

  const { times, values } = chartData.value;

  // 配置图表选项
  const option: echarts.EChartsOption = {
    title: {
      text: 'CP5-1# 累计总量趋势图',
      left: 'center',
      textStyle: {
        fontSize: 16,
        fontWeight: 'bold',
        color: 'var(--foreground)',
      },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ccc',
      borderWidth: 1,
      formatter: (params: any) => {
        const data = params[0];
        return `
          <div style="padding: 8px;">
            <div style="font-weight: bold; margin-bottom: 4px;">${data.name}</div>
            <div style="color: #3b82f6;">
              <span style="display: inline-block; width: 10px; height: 10px; background: #3b82f6; border-radius: 50%; margin-right: 6px;"></span>
              累计总量: ${data.value} kg
            </div>
          </div>
        `;
      },
    },
    grid: {
      left: '2%',
      right: '2%',
      bottom: '1%',
      top: '20%',
      containLabel: true,
    },
    xAxis: {
      type: 'category',
      data: times,
      axisLine: {
        lineStyle: {
          color: 'var(--border)',
        },
      },
      axisLabel: {
        color: 'var(--muted-foreground)',
        fontSize: 11,
        rotate: -45,
        formatter: (value: string) => {
          // 只显示时间部分，去掉日期
          return value.split(' ')[1] || value;
        },
      },
      boundaryGap: false,
    },
    yAxis: {
      type: 'value',
      name: '累计总量 (kg)',
      nameTextStyle: {
        color: 'var(--muted-foreground)',
        fontSize: 12,
      },
      axisLine: {
        lineStyle: {
          color: 'var(--border)',
        },
      },
      axisLabel: {
        color: 'var(--muted-foreground)',
        fontSize: 11,
        formatter: (value: number) => {
          if (value >= 1000) {
            return `${(value / 1000).toFixed(1)}K`;
          }
          return value.toFixed(1);
        },
      },
      splitLine: {
        lineStyle: {
          color: 'var(--border)',
          type: 'dashed',
        },
      },
    },
    series: [
      {
        name: '累计总量',
        type: 'line',
        data: values,
        smooth: true,
        lineStyle: {
          width: 3,
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#60a5fa' },
            { offset: 1, color: '#3b82f6' },
          ]),
        },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(96, 165, 250, 0.3)' },
            { offset: 1, color: 'rgba(59, 130, 246, 0.1)' },
          ]),
        },
        symbol: 'circle',
        symbolSize: 6,
        itemStyle: {
          color: '#3b82f6',
          borderColor: '#ffffff',
          borderWidth: 2,
        },
        emphasis: {
          itemStyle: {
            shadowBlur: 8,
            shadowColor: 'rgba(59, 130, 246, 0.5)',
          },
        },
      },
    ],
    animation: true,
    animationDuration: 1000,
    animationEasing: 'cubicOut',
  };

  // 设置图表选项
  chartInstance.setOption(option);

  // 图表自适应
  const resizeObserver = new ResizeObserver(() => {
    if (chartInstance) {
      chartInstance.resize();
    }
  });
  resizeObserver.observe(chartElement);
};

// 监听数据变化重绘图表
watch(
  [chartData],
  () => {
    nextTick(() => {
      drawChart();
    });
  },
  { deep: true },
);
const currentTableData = computed(() => {
  if (productionData.value.length === 0) return [];

  // 获取最新一条记录的批号作为过滤条件（数据已按时间倒序排列）
  const latestBatchNumber = productionData.value[0]?.批号;

  console.log('表格筛选 - 原始数据条数:', productionData.value.length);
  console.log('表格筛选 - 最新批号:', latestBatchNumber);
  console.log('表格筛选 - 批号类型:', typeof latestBatchNumber);

  // 如果批号无效，显示所有数据
  if (
    latestBatchNumber === null ||
    latestBatchNumber === undefined ||
    latestBatchNumber === ''
  ) {
    console.warn('表格筛选 - 批号无效，显示所有数据');
    return productionData.value.map((item) => {
      const formattedItem: any = {};
      Object.keys(item).forEach((key) => {
        if (key === 'ts' || key === '日期时间') {
          formattedItem.timestamp = formatTimestamp(getItemTimestamp(item));
        } else {
          const colDef = tableColumns.value.find((c) => c.prop === key);
          if (colDef && colDef.isNumeric) {
            formattedItem[key] = formatNumber(item[key]);
          } else {
            formattedItem[key] =
              item[key] !== null && item[key] !== undefined ? item[key] : '--';
          }
        }
      });
      if (!formattedItem.timestamp) {
        formattedItem.timestamp = formatTimestamp(getItemTimestamp(item));
      }
      return formattedItem;
    });
  }

  // 只显示与最新记录相同批号的数据（严格相等）
  const filteredData = productionData.value.filter((item) => {
    const match = item.批号 === latestBatchNumber;
    if (!match) {
      console.log(
        `表格筛选 - 过滤掉: 批号=${item.批号}, 目标=${latestBatchNumber}`,
      );
    }
    return match;
  });

  console.log('表格筛选 - 筛选后数据条数:', filteredData.length);

  return filteredData.map((item) => {
    const formattedItem: any = {};
    Object.keys(item).forEach((key) => {
      // 特殊处理时间戳
      if (key === 'ts' || key === '日期时间') {
        formattedItem.timestamp = formatTimestamp(getItemTimestamp(item));
      } else {
        // 检查是否需要数字格式化
        const colDef = tableColumns.value.find((c) => c.prop === key);
        if (colDef && colDef.isNumeric) {
          formattedItem[key] = formatNumber(item[key]);
        } else {
          formattedItem[key] =
            item[key] !== null && item[key] !== undefined ? item[key] : '--';
        }
      }
    });
    // 确保timestamp存在
    if (!formattedItem.timestamp) {
      formattedItem.timestamp = formatTimestamp(getItemTimestamp(item));
    }
    return formattedItem;
  });
});

// 获取今天的日期字符串（YYYY-MM-DD格式）
const getTodayDateString = () => {
  const today = new Date();
  const yyyy = today.getFullYear();
  const mm = String(today.getMonth() + 1).padStart(2, '0');
  const dd = String(today.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
};

// 获取生产线数据（只查询今天的数据）
const fetchProductionData = async () => {
  try {
    loading.value = true;
    const todayStr = getTodayDateString();
    const data = await getProductionData('CP5-1#', undefined, {
      startTime: `${todayStr} 00:00:00`,
      endTime: `${todayStr} 23:59:59`,
    });

    // 添加调试信息
    console.log('API返回的原始数据:', data);
    console.log('数据类型:', typeof data);
    console.log('数据长度:', Array.isArray(data) ? data.length : '不是数组');
    if (Array.isArray(data) && data.length > 0) {
      const firstItem = data[0] as any;
      console.log('第一条数据:', firstItem);
      console.log('第一条数据的所有字段:', Object.keys(firstItem || {}));
      console.log('第一条数据的batch_id:', firstItem?.batch_id);
      console.log('第一条数据的时间戳字段值:', {
        日期时间: firstItem?.['日期时间'],
        ts: firstItem?.ts,
        timestamp: firstItem?.timestamp,
      });
    }

    // 按时间戳倒序排列，最新数据在前面
    const sortedData = Array.isArray(data)
      ? data.sort((a, b) => {
          // 获取时间戳，兼容 ts 和 日期时间 字段
          const tsA = getItemTimestamp(a);
          const tsB = getItemTimestamp(b);
          return new Date(tsB).getTime() - new Date(tsA).getTime();
        })
      : [];

    productionData.value = sortedData;

    // 动态生成表格列
    if (sortedData.length > 0) {
      const firstItem = sortedData[0];
      if (!firstItem) {
        tableColumns.value = [];
        return;
      }
      const columns = Object.keys(firstItem).map((key) => {
        // 已知的数值字段（包括计算列）
        const knownNumericFields = [
          'mbxh',
          'bzb',
          'bzzl',
          'lzs',
          'bzzl_cumulative',
          'zbyl',
          'fcz',
          'pczsd',
          'lzscf',
          'cal_zl',
          'cal',
          // 可以添加更多已知的数值字段
        ];

        // 判断是否为数值列 (排除id, ts等非测量数据)
        const isNumeric =
          ![
            'batch_id',
            'created_at',
            'group_name',
            'id',
            'lot',
            'pj',
            'silo',
            'timestamp',
            'ts',
            '日期时间',
          ].includes(key) &&
          (knownNumericFields.includes(key) ||
            typeof firstItem[key] === 'number' ||
            !isNaN(Number(firstItem[key])));

        return {
          prop: key === 'ts' || key === '日期时间' ? 'timestamp' : key, // 将时间戳字段统一映射为timestamp
          label: getFieldLabel(key),
          isNumeric,
          width:
            key === 'ts' || key === '日期时间' ? 180 : (isNumeric ? 120 : 150),
        };
      });

      // 排序：时间戳放第一位，其他按原顺序
      columns.sort((a, b) => {
        if (a.prop === 'timestamp') return -1;
        if (b.prop === 'timestamp') return 1;
        return 0;
      });

      tableColumns.value = columns;
      // 更新阈值配置（异步，需要等待完成）
      await initThresholdConfigs();

      // 注意：告警由后端监控服务统一创建，前端不再重复创建
      // 后端服务每1秒检查所有产线，具有去重机制（60秒冷却时间）
      // checkAndCreateAlerts(sortedData); // 已禁用：避免重复告警
    }

    if (!Array.isArray(data) || data.length === 0) {
      ElMessage.warning('暂无数据');
      console.warn('数据为空或格式不正确');
    } else {
      console.log('成功获取数据，条数:', data.length);
      ElMessage.success(`成功获取 ${data.length} 条数据`);

      // 数据更新后重绘图表
      nextTick(() => {
        drawChart();
      });
    }
  } catch (error) {
    console.error('获取生产线数据失败:', error);
    ElMessage.error('获取生产线数据失败，请检查API服务是否正常');
    productionData.value = [];
  } finally {
    loading.value = false;
  }
};

// 注意：告警功能已移至后端统一处理
// 后端监控服务每1秒检查所有产线，具有60秒冷却去重机制
// 前端不再创建告警，避免与后端重复

// 自动刷新数据
const startAutoRefresh = () => {
  refreshTimer.value = setInterval(() => {
    fetchProductionData();
  }, 30_000); // 30秒刷新一次
};

const stopAutoRefresh = () => {
  if (refreshTimer.value) {
    clearInterval(refreshTimer.value);
    refreshTimer.value = null;
  }
};

// 组件挂载时获取数据
onMounted(async () => {
  apiDataEndpoint.value = await getFullApiUrl('api/production/data');
  // 先获取生产数据（会自动初始化阈值配置）
  await fetchProductionData();
  startAutoRefresh();

  // 确保DOM渲染完成后绘制图表
  nextTick(() => {
    drawChart();
  });

  // 监听页面可见性变化，确保后台也能检查告警
  const handleVisibilityChange = () => {
    if (!document.hidden) {
      // 页面变为可见时，立即获取最新数据
      fetchProductionData();
    }
  };
  document.addEventListener('visibilitychange', handleVisibilityChange);

  // 存储监听器以便清理
  (window as any).__visibilityHandler_ssp1 = handleVisibilityChange;
});

// 组件卸载时清除定时器和图表实例
onUnmounted(() => {
  stopAutoRefresh();
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  // 移除可见性监听器
  if ((window as any).__visibilityHandler_ssp1) {
    document.removeEventListener(
      'visibilitychange',
      (window as any).__visibilityHandler_ssp1,
    );
    delete (window as any).__visibilityHandler_ssp1;
  }
});

// 切换模态框大小
const toggleModalSize = () => {
  isMaximized.value = !isMaximized.value;
  if (isMaximized.value) {
    modalMaxHeight.value = 90;
    modalWidth.value = 95;
  } else {
    modalMaxHeight.value = 70;
    modalWidth.value = 50;
  }
};

// 快捷日期选择
const selectQuickDate = (type: string) => {
  selectedQuickDate.value = type; // 设置当前选中的快捷日期类型
  isUpdatingFromShortcut.value = true; // 标记正在从快捷按钮更新
  const today = new Date();
  let startDate = new Date();
  let endDate = new Date(today);

  switch (type) {
    case 'thisMonth': {
      startDate = new Date(today.getFullYear(), today.getMonth(), 1);
      break;
    }
    case 'thisWeek': {
      const firstDay = new Date(
        today.setDate(today.getDate() - today.getDay()),
      );
      startDate = firstDay;
      break;
    }
    case 'today': {
      startDate = new Date(today);
      break;
    }
    case 'yesterday': {
      startDate = new Date(today.setDate(today.getDate() - 1));
      endDate = new Date(startDate);
      break;
    }
  }

  queryStartDate.value = formatDate(startDate);
  queryEndDate.value = formatDate(endDate);

  // 延迟重置标记，确保 watch 不会被触发
  setTimeout(() => {
    isUpdatingFromShortcut.value = false;
  }, 0);
};

// 格式化日期
const formatDate = (date: Date) => {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
};

const buildHistoryQueryParams = () => {
  const start = queryStartDate.value?.trim();
  const end = queryEndDate.value?.trim();

  if (!start && !end) {
    return { limit: 10_000, options: undefined };
  }

  return {
    limit: undefined,
    options: {
      startTime: start ? `${start} 00:00:00` : undefined,
      endTime: end ? `${end} 23:59:59.999` : undefined,
    },
  };
};

// 抽取为函数：根据当前日期范围加载字段唯一值
const loadFieldValueOptions = async (field: string) => {
  fieldValueOptions.value = [];
  queryValue.value = '';
  if (!field) return;

  try {
    const { limit, options } = buildHistoryQueryParams();
    const data = await getProductionData('CP5-1#', limit, options);

    // 根据当前选择的日期范围过滤数据，避免检索到昨天或更早的批号
    const start = queryStartDate.value || '';
    const end = queryEndDate.value || '';

    const filteredByDate = data.filter((item) => {
      const timestamp = getItemTimestamp(item);
      if (!timestamp) return false;
      const itemDate = timestamp.split('T')[0] || '';
      if (!itemDate) return false;
      return (!start || itemDate >= start) && (!end || itemDate <= end);
    });

    const uniqueValues = new Set<string>();
    filteredByDate.forEach((item) => {
      const value = item[field as keyof ProductionData];
      if (value !== null && value !== undefined && value !== '') {
        uniqueValues.add(String(value));
      }
    });

    fieldValueOptions.value = [...uniqueValues].sort((a, b) => {
      const numA = Number(a);
      const numB = Number(b);
      if (!isNaN(numA) && !isNaN(numB)) return numA - numB;
      return a.localeCompare(b);
    });
    console.log(`字段 ${field} 的唯一值:`, fieldValueOptions.value);
  } catch (error) {
    console.error('加载字段值失败:', error);
  }
};

// 监听字段选择变化，自动加载该字段的唯一值
watch(selectedQueryField, async (newField) => {
  await loadFieldValueOptions(newField);
});

// 当日期范围变更时，如果已选择字段则重新加载该字段的值选项
watch([queryStartDate, queryEndDate], async () => {
  // 如果不是从快捷按钮触发的更新，清除快捷日期的选中状态
  if (!isUpdatingFromShortcut.value) {
    selectedQuickDate.value = '';
  }
  if (selectedQueryField.value) {
    await loadFieldValueOptions(selectedQueryField.value);
  }
});

// 查询历史数据
const queryHistory = async () => {
  hasQueried.value = true;
  loading.value = true;

  try {
    const { limit, options } = buildHistoryQueryParams();
    const data = await getProductionData('CP5-1#', limit, options);

    // 根据日期范围和查询条件过滤数据
    const filtered = data.filter((item) => {
      const timestamp = getItemTimestamp(item);
      const itemDate = timestamp.split('T')[0] || ''; // 提取日期部分
      if (!itemDate) return false;
      const isDateInRange =
        (!queryStartDate.value || itemDate >= queryStartDate.value) &&
        (!queryEndDate.value || itemDate <= queryEndDate.value);

      // 如果选择了字段但没有选择值，只按日期过滤，显示所有数据
      // 如果选择了值，则进行精确匹配
      const isFieldMatch =
        !selectedQueryField.value ||
        !queryValue.value ||
        String(item[selectedQueryField.value as keyof ProductionData]) ===
          queryValue.value;

      return isDateInRange && isFieldMatch;
    });

    historyResults.value = filtered;

    // 如果查询到有数据但 tableColumns 为空，根据历史数据动态生成列定义
    if (filtered.length > 0 && tableColumns.value.length === 0) {
      const firstItem = filtered[0] as any;
      if (firstItem) {
        const columns = Object.keys(firstItem).map((key) => {
          const knownNumericFields = [
            'mbxh', 'bzb', 'bzzl', 'lzs', 'bzzl_cumulative',
            'zbyl', 'fcz', 'pczsd', 'lzscf', 'cal_zl', 'cal',
          ];
          const isNumeric =
            !['batch_id', 'created_at', 'group_name', 'id', 'lot', 'pj', 'silo', 'timestamp', 'ts', '日期时间'].includes(key) &&
            (knownNumericFields.includes(key) ||
              typeof firstItem[key] === 'number' ||
              !isNaN(Number(firstItem[key])));
          return {
            prop: key === 'ts' || key === '日期时间' ? 'timestamp' : key,
            label: getFieldLabel(key),
            isNumeric,
            width: key === 'ts' || key === '日期时间' ? 180 : (isNumeric ? 120 : 150),
          };
        });
        columns.sort((a, b) => {
          if (a.prop === 'timestamp') return -1;
          if (b.prop === 'timestamp') return 1;
          return 0;
        });
        tableColumns.value = columns;
      }
    }

    if (filtered.length === 0) {
      ElMessage.info('未找到符合条件的数据');
    } else {
      ElMessage.success(`查询到 ${filtered.length} 条数据`);
    }
  } catch (error) {
    console.error('查询历史数据失败:', error);
    ElMessage.error('查询历史数据失败');
    historyResults.value = [];
  } finally {
    loading.value = false;
  }
};

// 导出为Excel
const exportToExcel = () => {
  if (historyResults.value.length === 0) {
    ElMessage.warning('没有数据可导出');
    return;
  }

  // 生成 Excel 可识别的 HTML 表格（.xls），支持颜色样式
  const getCellCss = (colProp: string, value: any, rowData?: any) => {
    const level = getAlarmLevel(colProp, value, rowData);
    if (level === 'critical') return 'color:#dc2626;font-weight:700;'; // red-600
    if (level === 'warning') return 'color:#f97316;font-weight:700;'; // orange-500
    return '';
  };

  const headers = tableColumns.value.map((col) => col.label);
  const rowsHtml = historyResults.value
    .map((item) => {
      const tds = tableColumns.value
        .map((col) => {
          let cellValue: any = '';
          if (col.prop === 'timestamp') {
            cellValue = formatTimestamp(
              (item as any).timestamp || getItemTimestamp(item),
            );
            return `<td style="border:1px solid #ddd;padding:4px 6px;white-space:nowrap;">${String(cellValue ?? '')}</td>`;
          }

          const v = (item as any)[col.prop];
          cellValue = v !== null && v !== undefined ? v : '';
          const css = col.isNumeric ? getCellCss(col.prop, cellValue, item) : '';
          return `<td style="border:1px solid #ddd;padding:4px 6px;white-space:nowrap;${css}">${String(cellValue)}</td>`;
        })
        .join('');
      return `<tr>${tds}</tr>`;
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
  link.setAttribute('download', `CP5_1_历史数据_${Date.now()}.xls`);
  link.style.visibility = 'hidden';
  document.body.append(link);
  link.click();
  link.remove();

  ElMessage.success('导出成功（已按阈值着色）');
};

// 导出为PDF
const exportToPDF = () => {
  if (historyResults.value.length === 0) {
    ElMessage.warning('没有数据可导出');
    return;
  }

  const getCellStyle = (colProp: string, value: any, rowData?: any) => {
    const level = getAlarmLevel(colProp, value, rowData);
    if (level === 'critical') return 'color:#dc2626;font-weight:700;';
    if (level === 'warning') return 'color:#f97316;font-weight:700;';
    return '';
  };

  // 创建表格HTML - 动态使用所有列，横向布局
  let tableHTML = `
    <html>
      <head>
        <meta charset="UTF-8">
        <style>
          @page { size: A4 landscape; margin: 10mm; }
          body {
            font-family: "Microsoft YaHei", Arial, sans-serif;
            margin: 0;
            padding: 10px;
            font-size: 10px;
          }
          h1 {
            text-align: center;
            color: #333;
            font-size: 16px;
            margin: 5px 0 10px 0;
          }
          .info {
            font-size: 10px;
            color: #666;
            margin-bottom: 8px;
            text-align: center;
          }
          table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 5px;
            font-size: 8px;
            table-layout: auto;
          }
          th {
            background-color: #f0f0f0;
            padding: 4px 2px;
            text-align: center;
            border: 1px solid #ddd;
            font-weight: bold;
            white-space: nowrap;
            font-size: 8px;
          }
          td {
            padding: 3px 2px;
            border: 1px solid #ddd;
            white-space: nowrap;
            text-align: center;
            font-size: 7px;
          }
          tr:nth-child(even) { background-color: #f9f9f9; }
          .timestamp {
            font-size: 9px;
            color: #666;
            text-align: center;
            margin-top: 10px;
          }
        </style>
      </head>
      <body>
        <h1>太空包/CP5-1# 产线状态数据报表</h1>
        <div class="info">数据来源: CP5-1# | API接口: ${apiDataEndpoint.value || ''}</div>
        <table>
          <thead>
            <tr>
              ${tableColumns.value.map((col) => `<th>${col.label}</th>`).join('')}
            </tr>
          </thead>
          <tbody>
  `;

  historyResults.value.forEach((item) => {
    tableHTML += '<tr>';
    tableColumns.value.forEach((col) => {
      let cellValue = '';
      if (col.prop === 'timestamp') {
        cellValue = formatTimestamp(
          (item as any).timestamp || getItemTimestamp(item),
        );
      } else {
        const value = item[col.prop];
        cellValue =
          value !== null && value !== undefined ? String(value) : '--';
      }
      const rawValue = col.prop === 'timestamp' ? '' : (item as any)[col.prop];
      const style =
        col.prop !== 'timestamp' && col.isNumeric
          ? getCellStyle(col.prop, rawValue, item)
          : '';
      tableHTML += `<td style="${style}">${cellValue}</td>`;
    });
    tableHTML += '</tr>';
  });

  tableHTML += `
          </tbody>
        </table>
        <div class="timestamp">报表生成时间：${new Date().toLocaleString('zh-CN')} | 共 ${historyResults.value.length} 条记录</div>
      </body>
    </html>
  `;

  // 使用window.print或第三方库生成PDF
  const printWindow = window.open('', '', 'width=1200,height=800');
  if (printWindow) {
    printWindow.document.write(tableHTML);
    printWindow.document.close();

    // 延迟打印，等待内容加载
    setTimeout(() => {
      printWindow.print();
      printWindow.close();
      ElMessage.success('PDF导出成功');
    }, 500);
  }
};
</script>

<template>
  <div class="relative p-6">
    <div class="mb-6 flex items-center justify-between">
      <h1 class="text-2xl font-bold">CP5-1#</h1>
      <div class="flex gap-3">
        <button
          @click="showThresholdModal = true"
          class="flex items-center gap-2 rounded-lg bg-orange-500 px-4 py-2 font-medium text-white transition-colors hover:bg-orange-600"
        >
          <i class="fas fa-cog"></i>报警值设定
        </button>
        <button
          @click="showHistoryModal = true"
          class="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 font-medium text-white transition-colors hover:bg-blue-700"
        >
          <i class="fas fa-history"></i>历史记录
        </button>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2">
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground mb-2 text-sm">设备状态</div>
        <div class="text-xl font-bold text-green-600">
          {{ statistics.deviceStatus }}
        </div>
      </div>
      <div class="bg-card rounded-lg p-4 shadow">
        <div class="text-muted-foreground mb-2 text-sm">当前批次合计重量</div>
        <div class="text-xl font-bold">
          {{ statistics.currentBatchWeight }} kg
        </div>
      </div>
    </div>

    <!-- Element Plus 风格表格 -->
    <div class="bg-card overflow-hidden rounded-lg shadow">
      <div
        class="border-border bg-muted/30 flex items-center justify-between border-b p-4"
      >
        <h2 class="text-foreground text-lg font-semibold">
          实时数据监测 - CP5-1#
        </h2>
        <div class="flex items-center gap-3">
          <span class="text-muted-foreground text-sm">数据来源: {{ apiDataDisplay }}</span>
          <span class="text-xs text-blue-600">原始数据: {{ productionData.length }} 条 | 表格数据:
            {{ currentTableData.length }} 条</span>
          <button
            @click="fetchProductionData"
            :disabled="loading"
            class="flex items-center gap-1 rounded bg-blue-600 px-3 py-1 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <i class="fas fa-sync-alt" :class="{ 'fa-spin': loading }"></i>
            {{ loading ? '刷新中...' : '刷新' }}
          </button>
        </div>
      </div>

      <div
        v-if="loading && productionData.length === 0"
        class="p-8 text-center"
      >
        <i
          class="fas fa-spinner fa-spin text-muted-foreground mb-2 text-2xl"
        ></i>
        <div class="text-muted-foreground">正在加载数据...</div>
      </div>

      <div v-else-if="currentTableData.length === 0" class="p-8 text-center">
        <i class="fas fa-database text-muted-foreground mb-2 text-2xl"></i>
        <div class="text-muted-foreground">暂无数据</div>
      </div>

      <div v-else>
        <ElTable
          :data="currentTableData"
          style="width: 100%"
          border
          stripe
          height="500"
          :header-cell-style="{
            background: 'var(--muted)',
            color: 'var(--foreground)',
            fontWeight: '600',
          }"
        >
          <ElTableColumn
            v-for="col in tableColumns"
            :key="col.prop"
            :prop="col.prop"
            :label="col.label"
            :width="col.width"
            :align="col.isNumeric ? 'right' : 'left'"
            :fixed="col.prop === 'timestamp'"
            show-overflow-tooltip
          >
            <template #header>
              <div class="flex items-center justify-between gap-2">
                <span class="truncate">{{ col.label }}</span>
                <button
                  v-if="col.prop !== 'timestamp'"
                  type="button"
                  class="text-muted-foreground transition-colors hover:text-blue-600"
                  title="查看趋势"
                  @click.stop="openColumnTrend(col)"
                >
                  <span class="text-sm leading-none" aria-hidden="true">📈</span>
                </button>
              </div>
            </template>
            <template #default="scope">
              <span
                v-if="col.isNumeric"
                :class="{
                  'font-bold text-red-600':
                    getAlarmLevel(col.prop, scope.row[col.prop], scope.row) === 'critical',
                  'font-bold text-orange-500':
                    getAlarmLevel(col.prop, scope.row[col.prop], scope.row) === 'warning',
                }"
              >
                {{ scope.row[col.prop] }}
              </span>
              <span v-else>{{ scope.row[col.prop] }}</span>
            </template>
          </ElTableColumn>
        </ElTable>
      </div>
      <div
        class="border-border bg-muted/30 flex items-center justify-between border-t px-6 py-4"
      >
        <span class="text-muted-foreground text-sm">共 {{ currentTableData.length }} 条数据</span>
        <span class="text-muted-foreground text-xs">自动刷新: 30秒</span>
      </div>
    </div>

    <!-- 报警值设定模态框 -->
    <ElDialog
      v-model="showThresholdModal"
      title="报警值设定"
      width="850px"
      :close-on-click-modal="false"
    >
      <div class="mb-4 text-sm text-muted-foreground">
        <i class="fas fa-info-circle mr-1"></i>
        设置各字段的报警阈值范围。支持固定阈值和动态阈值两种模式。
        <div class="mt-1 flex gap-4">
          <span class="flex items-center"><span class="mr-1 h-3 w-3 rounded-full bg-orange-500"></span>
            警告告警 (超出警告范围)</span>
          <span class="flex items-center"><span class="mr-1 h-3 w-3 rounded-full bg-red-600"></span> 严重告警
            (超出严重范围)</span>
        </div>
        <div class="mt-2 text-xs text-blue-600">
          <i class="fas fa-lightbulb mr-1"></i>
          动态阈值：基于基准字段值±偏移量计算（如：包装别-5 &lt; 包装重量 &lt; 包装别+5）
        </div>
      </div>

      <div class="mb-3 flex items-center gap-4">
        <el-checkbox v-model="showOnlyEnabled">只显示已启用</el-checkbox>
        <span class="text-xs text-muted-foreground">
          共 {{ filteredThresholdConfigs.length }} /
          {{ thresholdConfigs.length }} 项
        </span>
      </div>

      <ElTable :data="filteredThresholdConfigs" border style="width: 100%">
        <ElTableColumn prop="name" label="字段名称" width="140" />

        <!-- 阈值模式选择 -->
        <ElTableColumn label="阈值模式" width="110" align="center">
          <template #default="scope">
            <el-select
              v-model="scope.row.thresholdMode"
              placeholder="选择模式"
              size="small"
              style="width: 100px"
            >
              <el-option label="固定阈值" value="fixed" />
              <el-option label="动态阈值" value="dynamic" />
            </el-select>
          </template>
        </ElTableColumn>

        <!-- 基准字段（动态阈值使用） -->
        <ElTableColumn label="基准字段" width="140">
          <template #default="scope">
            <el-select
              v-if="scope.row.thresholdMode === 'dynamic'"
              v-model="scope.row.refField"
              placeholder="选择基准字段"
              size="small"
              style="width: 130px"
            >
              <el-option
                v-for="opt in getAvailableRefFields(scope.row.field)"
                :key="opt.field"
                :label="opt.name"
                :value="opt.field"
              />
            </el-select>
            <span v-else class="text-xs text-gray-400">—</span>
          </template>
        </ElTableColumn>

        <ElTableColumn label="近0保护" width="120" align="center">
          <template #default="scope">
            <ElInputNumber
              v-model="scope.row.zeroGuardAbs"
              :controls="false"
              :min="0"
              placeholder="关闭"
              style="width: 100%"
            />
          </template>
        </ElTableColumn>

        <!-- 警告阈值（根据模式自适应） -->
        <ElTableColumn min-width="160" align="center">
          <template #header>
            <span style="display: inline-flex; align-items: center; gap: 4px">
              <span style="display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #f97316"></span>
              警告阈值
            </span>
          </template>
          <template #default="scope">
            <template v-if="scope.row.thresholdMode === 'dynamic'">
              <div style="display: flex; align-items: center; gap: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">下限</span>
                <ElInputNumber
                  v-model="scope.row.warningOffsetMin"
                  :controls="false"
                  placeholder="偏移量"
                  style="width: 100%"
                />
              </div>
              <div style="display: flex; align-items: center; gap: 4px; margin-top: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">上限</span>
                <ElInputNumber
                  v-model="scope.row.warningOffsetMax"
                  :controls="false"
                  placeholder="偏移量"
                  style="width: 100%"
                />
              </div>
            </template>
            <template v-else>
              <div style="display: flex; align-items: center; gap: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">Min</span>
                <ElInputNumber
                  v-model="scope.row.warningMin"
                  :controls="false"
                  placeholder="最小值"
                  style="width: 100%"
                />
              </div>
              <div style="display: flex; align-items: center; gap: 4px; margin-top: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">Max</span>
                <ElInputNumber
                  v-model="scope.row.warningMax"
                  :controls="false"
                  placeholder="最大值"
                  style="width: 100%"
                />
              </div>
            </template>
          </template>
        </ElTableColumn>

        <!-- 严重阈值（根据模式自适应） -->
        <ElTableColumn min-width="160" align="center">
          <template #header>
            <span style="display: inline-flex; align-items: center; gap: 4px">
              <span style="display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #dc2626"></span>
              严重阈值
            </span>
          </template>
          <template #default="scope">
            <template v-if="scope.row.thresholdMode === 'dynamic'">
              <div style="display: flex; align-items: center; gap: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">下限</span>
                <ElInputNumber
                  v-model="scope.row.criticalOffsetMin"
                  :controls="false"
                  placeholder="偏移量"
                  style="width: 100%"
                />
              </div>
              <div style="display: flex; align-items: center; gap: 4px; margin-top: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">上限</span>
                <ElInputNumber
                  v-model="scope.row.criticalOffsetMax"
                  :controls="false"
                  placeholder="偏移量"
                  style="width: 100%"
                />
              </div>
            </template>
            <template v-else>
              <div style="display: flex; align-items: center; gap: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">Min</span>
                <ElInputNumber
                  v-model="scope.row.criticalMin"
                  :controls="false"
                  placeholder="最小值"
                  style="width: 100%"
                />
              </div>
              <div style="display: flex; align-items: center; gap: 4px; margin-top: 4px">
                <span style="width: 32px; flex-shrink: 0; font-size: 12px; color: #9ca3af">Max</span>
                <ElInputNumber
                  v-model="scope.row.criticalMax"
                  :controls="false"
                  placeholder="最大值"
                  style="width: 100%"
                />
              </div>
            </template>
          </template>
        </ElTableColumn>
      </ElTable>

      <template #footer>
        <span class="dialog-footer">
          <ElButton @click="showThresholdModal = false">关闭</ElButton>
          <ElButton type="primary" @click="saveThresholds"> 确定 </ElButton>
        </span>
      </template>
    </ElDialog>

    <!-- 列趋势图模态框 -->
    <ElDialog
      v-model="showTrendModal"
      :title="trendDialogTitle"
      width="900px"
      :close-on-click-modal="false"
      @opened="drawTrendChart"
    >
      <div
        ref="trendChartEl"
        class="bg-muted border-border w-full rounded-lg border"
        style="height: 420px;"
      ></div>
      <template #footer>
        <span class="dialog-footer">
          <ElButton @click="showTrendModal = false">关闭</ElButton>
        </span>
      </template>
    </ElDialog>

    <!-- 历史记录模态框 -->
    <div
      v-if="showHistoryModal"
      class="absolute inset-0 z-50 flex items-start justify-center rounded-lg bg-black/50 p-4 pt-8"
    >
      <div
        class="bg-card flex flex-col rounded-lg shadow-xl transition-all duration-300"
        :style="{
          maxHeight: `${modalMaxHeight}vh`,
          width: `${modalWidth}%`,
          maxWidth: '100%',
        }"
      >
        <div
          class="border-border bg-card sticky top-0 flex items-center justify-between rounded-t-lg border-b p-6"
        >
          <h2 class="text-xl font-bold">历史记录查询</h2>
          <div class="flex items-center gap-3">
            <!-- 缩放按钮 -->
            <button
              @click="toggleModalSize"
              :title="isMaximized ? '还原' : '最大化'"
              class="text-muted-foreground hover:text-foreground text-xl transition-colors"
            >
              <i :class="isMaximized ? 'fas fa-compress' : 'fas fa-expand'"></i>
            </button>
            <button
              @click="showHistoryModal = false"
              class="text-muted-foreground hover:text-foreground text-2xl"
            >
              ×
            </button>
          </div>
        </div>

        <div
          class="overflow-y-auto p-6"
          :style="{ maxHeight: `calc(${modalMaxHeight}vh - 120px)` }"
        >
          <!-- 查询条件 -->
          <div class="mb-6 space-y-4">
            <!-- 日期范围选择 -->
            <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label class="text-foreground mb-2 block text-sm font-medium">开始日期</label>
                <input
                  v-model="queryStartDate"
                  type="date"
                  class="border-border bg-background text-foreground w-full rounded-lg border px-4 py-2 focus:border-transparent focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label class="text-foreground mb-2 block text-sm font-medium">结束日期</label>
                <input
                  v-model="queryEndDate"
                  type="date"
                  class="border-border bg-background text-foreground w-full rounded-lg border px-4 py-2 focus:border-transparent focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <!-- 快捷日期选择 -->
            <div>
              <label class="text-foreground mb-2 block text-sm font-medium">快捷选择</label>
              <div class="flex flex-wrap gap-2">
                <button
                  @click="selectQuickDate('today')"
                  class="rounded-lg border px-4 py-2 text-sm transition-colors"
                  :class="[
                    selectedQuickDate === 'today'
                      ? 'border-blue-600 bg-blue-600 text-white'
                      : 'bg-card border-border hover:border-blue-500 hover:text-blue-600',
                  ]"
                >
                  今天
                </button>
                <button
                  @click="selectQuickDate('yesterday')"
                  class="rounded-lg border px-4 py-2 text-sm transition-colors"
                  :class="[
                    selectedQuickDate === 'yesterday'
                      ? 'border-blue-600 bg-blue-600 text-white'
                      : 'border-border hover:border-blue-500 hover:text-blue-600',
                  ]"
                >
                  昨天
                </button>
                <button
                  @click="selectQuickDate('thisWeek')"
                  class="rounded-lg border px-4 py-2 text-sm transition-colors"
                  :class="[
                    selectedQuickDate === 'thisWeek'
                      ? 'border-blue-600 bg-blue-600 text-white'
                      : 'border-border hover:border-blue-500 hover:text-blue-600',
                  ]"
                >
                  本周
                </button>
                <button
                  @click="selectQuickDate('thisMonth')"
                  class="rounded-lg border px-4 py-2 text-sm transition-colors"
                  :class="[
                    selectedQuickDate === 'thisMonth'
                      ? 'border-blue-600 bg-blue-600 text-white'
                      : 'border-border hover:border-blue-500 hover:text-blue-600',
                  ]"
                >
                  本月
                </button>
              </div>
            </div>

            <!-- 列字段选择 -->
            <div>
              <label class="mb-2 block text-sm font-medium text-foreground">查询字段（可选）</label>
              <select
                v-model="selectedQueryField"
                class="w-full rounded-lg border border-border px-4 py-2 focus:border-transparent focus:ring-2 focus:ring-blue-500"
              >
                <option value="">-- 全部字段 --</option>
                <option
                  v-for="col in tableColumns.filter(
                    (c) => c.prop !== 'timestamp',
                  )"
                  :key="col.prop"
                  :value="col.prop"
                >
                  {{ col.label }}
                </option>
              </select>
            </div>

            <!-- 查询值选择 -->
            <div v-if="selectedQueryField">
              <label class="mb-2 block text-sm font-medium text-foreground">{{ getFieldLabel(selectedQueryField) }}值</label>
              <select
                v-model="queryValue"
                class="w-full rounded-lg border border-border px-4 py-2 focus:border-transparent focus:ring-2 focus:ring-blue-500"
              >
                <option value="">-- 全部 --</option>
                <option
                  v-for="option in fieldValueOptions"
                  :key="option"
                  :value="option"
                >
                  {{ option }}
                </option>
              </select>
            </div>
          </div>

          <!-- 按钮 -->
          <div
            class="mb-6 flex items-center justify-between border-b border-border pb-6"
          >
            <div class="flex gap-3">
              <button
                @click="showHistoryModal = false"
                class="rounded-lg border border-border px-6 py-2 text-foreground transition-colors hover:bg-muted"
              >
                关闭
              </button>
              <button
                @click="queryHistory"
                class="rounded-lg bg-blue-600 px-6 py-2 font-medium text-white transition-colors hover:bg-blue-700"
              >
                查询
              </button>
            </div>
            <!-- 导出按钮 -->
            <div class="flex gap-2" v-if="historyResults.length > 0">
              <button
                @click="exportToExcel"
                class="flex items-center gap-2 rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-green-700"
              >
                <i class="fas fa-file-excel"></i>导出Excel
              </button>
              <button
                @click="exportToPDF"
                class="flex items-center gap-2 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-red-700"
              >
                <i class="fas fa-file-pdf"></i>导出PDF
              </button>
            </div>
          </div>

          <!-- 查询结果 -->
          <div v-if="historyResults.length > 0">
            <h3 class="mb-4 text-lg font-semibold">
              查询结果（共 {{ historyResults.length }} 条）
            </h3>
            <div class="max-h-96 overflow-x-auto overflow-y-auto">
              <table class="w-full border-collapse text-sm">
                <thead>
                  <tr class="sticky top-0 border-b border-border bg-muted">
                    <th
                      v-for="col in tableColumns"
                      :key="col.prop"
                      class="whitespace-nowrap px-4 py-2 text-left"
                    >
                      {{ col.label }}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(item, index) in historyResults"
                    :key="index"
                    class="border-b border-border hover:bg-muted"
                  >
                    <td
                      v-for="col in tableColumns"
                      :key="col.prop"
                      class="whitespace-nowrap px-4 py-2"
                    >
                      <span v-if="col.prop === 'timestamp'">
                        {{
                          formatTimestamp(
                            (item as any).timestamp || getItemTimestamp(item),
                          )
                        }}
                      </span>
                      <span v-else>
                        {{
                          item[col.prop] !== null &&
                          item[col.prop] !== undefined
                            ? item[col.prop]
                            : '--'
                        }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <div v-else-if="hasQueried" class="py-8 text-center">
            <p class="text-muted-foreground">未找到符合条件的数据</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped></style>
