<template>
  <div
    ref="chartContainer"
    class="trend-chart"
    :style="{ width: '100%', height: height }"
  ></div>
</template>

<script lang="ts" setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue';
import * as echarts from 'echarts';
import {
  getOptimizedInitConfig,
  getTrendChartOption,
} from '#/utils/echarts-config';

interface ChartData {
  time: string;
  value: number;
}

interface Props {
  data?: ChartData[];
  title?: string;
  height?: string;
  unit?: string;
  color?: string;
  deviceName?: string;
}

const props = withDefaults(defineProps<Props>(), {
  data: () => [],
  title: '趋势图',
  height: '400px',
  unit: '件',
  color: '#1890ff',
  deviceName: 'CP5_1#',
});

const chartContainer = ref<HTMLElement>();
let chartInstance: echarts.ECharts | null = null;

// 模拟CP5_1#累计总量数据
const generateMockData = (): ChartData[] => {
  const data: ChartData[] = [];
  const startTime = new Date();
  startTime.setHours(0, 0, 0, 0);

  for (let i = 0; i < 24; i++) {
    const time = new Date(startTime.getTime() + i * 60 * 60 * 1000);
    // 模拟累计总量，呈现递增趋势with一些波动
    const baseValue = i * 120 + Math.random() * 50;
    data.push({
      time: time.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
      }),
      value: Math.round(baseValue),
    });
  }
  return data;
};

const initChart = () => {
  if (!chartContainer.value) return;

  // 使用优化的初始化配置
  chartInstance = echarts.init(
    chartContainer.value,
    null,
    getOptimizedInitConfig(),
  );

  const chartData = props.data.length > 0 ? props.data : generateMockData();

  // 获取基础配置
  const baseOption = getTrendChartOption(props.color);

  const option: echarts.EChartsOption = {
    ...baseOption,
    title: {
      text: `${props.deviceName} 累计总量趋势`,
      subtext: '实时监控数据 · 自动刷新',
      textStyle: {
        fontSize: 18,
        fontWeight: 'bold',
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 1,
          y2: 0,
          colorStops: [
            { offset: 0, color: props.color },
            { offset: 1, color: `${props.color}80` },
          ],
        },
        shadowBlur: 3,
        shadowColor: `${props.color}40`,
        shadowOffsetY: 2,
      },
      subtextStyle: {
        fontSize: 12,
        color: '#999',
        fontStyle: 'italic',
      },
      left: 'center',
      top: 15,
    },
    tooltip: {
      ...baseOption.tooltip,
      backgroundColor: 'rgba(255, 255, 255, 0.98)',
      borderColor: props.color,
      borderWidth: 2,
      borderRadius: 12,
      boxShadow: '0 8px 32px rgba(0, 0, 0, 0.12)',
      padding: [16, 20],
      textStyle: {
        fontSize: 13,
        color: '#333',
      },
      extraCssText: 'backdrop-filter: blur(10px);',
      formatter: (params: any) => {
        const point = params[0];
        const prevValue =
          point.dataIndex > 0 ? params[0].data - point.dataIndex * 5 : 0;
        const change = point.value - prevValue;
        const changePercent =
          prevValue > 0 ? ((change / prevValue) * 100).toFixed(1) : '0';
        return `
          <div style="min-width: 200px;">
            <div style="font-weight: bold; font-size: 14px; color: ${props.color}; margin-bottom: 8px; padding-bottom: 8px; border-bottom: 1px solid #eee;">
              📊 ${point.axisValue}
            </div>
            <div style="margin-bottom: 6px;">
              <div style="display: flex; align-items: center; justify-content: space-between;">
                <span style="display: flex; align-items: center;">
                  <span style="display: inline-block; width: 8px; height: 8px; background: ${props.color}; border-radius: 50%; margin-right: 8px;"></span>
                  累计总量
                </span>
                <strong style="color: ${props.color}; font-size: 16px;">${point.value} ${props.unit}</strong>
              </div>
            </div>
            <div style="font-size: 11px; color: #666; padding-top: 6px; border-top: 1px dashed #eee;">
              <span style="color: ${change >= 0 ? '#52c41a' : '#f5222d'};">
                ${change >= 0 ? '↗' : '↘'} ${Math.abs(change)} ${props.unit} (${change >= 0 ? '+' : ''}${changePercent}%)
              </span>
            </div>
          </div>
        `;
      },
    },
    xAxis: {
      ...baseOption.xAxis,
      data: chartData.map((item) => item.time),
    },
    yAxis: {
      ...baseOption.yAxis,
      name: `累计总量 (${props.unit})`,
      nameTextStyle: {
        color: '#666',
        fontSize: 12,
      },
      axisLabel: {
        ...baseOption.yAxis.axisLabel,
        formatter: (value: number) => {
          if (value >= 1000) {
            return `${(value / 1000).toFixed(1)}k`;
          }
          return value.toString();
        },
      },
    },
    series: [
      {
        name: '累计总量',
        type: 'line',
        data: chartData.map((item) => item.value),
        smooth: 0.4,
        symbol: 'circle',
        symbolSize: 8,
        showSymbol: false,
        lineStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 1,
            y2: 0,
            colorStops: [
              { offset: 0, color: props.color },
              { offset: 0.5, color: `${props.color}E6` },
              { offset: 1, color: `${props.color}CC` },
            ],
          },
          width: 4,
          shadowBlur: 8,
          shadowColor: `${props.color}60`,
          shadowOffsetY: 3,
          cap: 'round',
          join: 'round',
        },
        itemStyle: {
          color: {
            type: 'radial',
            x: 0.5,
            y: 0.5,
            r: 0.5,
            colorStops: [
              { offset: 0, color: '#fff' },
              { offset: 0.7, color: props.color },
              { offset: 1, color: `${props.color}CC` },
            ],
          },
          borderColor: props.color,
          borderWidth: 3,
          shadowBlur: 6,
          shadowColor: `${props.color}80`,
          shadowOffsetY: 2,
        },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: `${props.color}40` },
              { offset: 0.3, color: `${props.color}28` },
              { offset: 0.7, color: `${props.color}15` },
              { offset: 1, color: `${props.color}05` },
            ],
          },
          shadowBlur: 20,
          shadowColor: `${props.color}30`,
          shadowOffsetY: 5,
        },
        emphasis: {
          focus: 'series',
          scale: true,
          scaleSize: 15,
          itemStyle: {
            borderWidth: 4,
            shadowBlur: 15,
            shadowColor: `${props.color}80`,
            shadowOffsetY: 5,
          },
          lineStyle: {
            width: 5,
            shadowBlur: 12,
            shadowColor: `${props.color}70`,
          },
        },
        markPoint: {
          data: [
            { type: 'max', name: '最大值', symbol: 'pin', symbolSize: 50 },
            { type: 'min', name: '最小值', symbol: 'pin', symbolSize: 50 },
          ],
          itemStyle: {
            color: props.color,
          },
          label: {
            color: '#fff',
            fontWeight: 'bold',
          },
        },
        markLine: {
          silent: true,
          lineStyle: {
            color: `${props.color}80`,
            type: 'dashed',
            width: 2,
          },
          data: [{ type: 'average', name: '平均值' }],
          label: {
            formatter: '平均值: {c}',
            color: props.color,
          },
        },
      },
    ],
  };

  chartInstance.setOption(option);
};

const resizeChart = () => {
  if (chartInstance) {
    chartInstance.resize();
  }
};

onMounted(async () => {
  await nextTick();
  initChart();
  window.addEventListener('resize', resizeChart);
});

onUnmounted(() => {
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  window.removeEventListener('resize', resizeChart);
});

watch(
  () => props.data,
  () => {
    if (chartInstance) {
      initChart();
    }
  },
  { deep: true },
);

// 暴露刷新方法
const refresh = () => {
  if (chartInstance) {
    initChart();
  }
};

defineExpose({
  refresh,
});
</script>

<style scoped>
@keyframes chart-load {
  0% {
    opacity: 0;
    transform: translateY(20px) scale(0.95);
  }

  100% {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

@media (max-width: 768px) {
  .trend-chart {
    border-radius: 12px;
    box-shadow: 0 2px 12px rgb(0 0 0 / 8%);
  }
}

@media (prefers-color-scheme: dark) {
  .trend-chart {
    background: linear-gradient(135deg, #1a202c 0%, #2d3748 100%);
    border-color: #4a5568;
  }

  .trend-chart::before {
    opacity: 60%;
  }
}

.trend-chart {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  box-shadow:
    0 4px 24px rgb(0 0 0 / 6%),
    0 1px 3px rgb(0 0 0 / 8%),
    inset 0 1px 0 rgb(255 255 255 / 80%);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  animation: chart-load 0.6s cubic-bezier(0.4, 0, 0.2, 1) forwards;
}

.trend-chart:hover {
  box-shadow:
    0 12px 40px rgb(0 0 0 / 12%),
    0 4px 16px rgb(0 0 0 / 8%),
    inset 0 1px 0 rgb(255 255 255 / 90%);
  transform: translateY(-2px);
}

.trend-chart::before {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  height: 2px;
  background: linear-gradient(90deg, #1890ff 0%, #52c41a 50%, #faad14 100%);
  opacity: 80%;
  content: '';
}

.trend-chart canvas {
  image-rendering: -webkit-optimize-contrast;
  image-rendering: crisp-edges;
  image-rendering: pixelated;
  transform: translateZ(0);
  backface-visibility: hidden;
  perspective: 1000px;
}
</style>
