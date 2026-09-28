<template>
  <div
    ref="chartContainer"
    class="echarts-trend-chart"
    :style="{ width: '100%', height: height }"
  ></div>
</template>

<script lang="ts" setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue';
import * as echarts from 'echarts';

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
  title: 'CP5_1#累计总量趋势',
  height: '500px',
  unit: '件',
  color: '#1890ff',
  deviceName: 'CP5_1#',
});

const chartContainer = ref<HTMLElement>();
let chartInstance: echarts.ECharts | null = null;

// 生成CP5_1#累计总量模拟数据
const generateTrendData = (): ChartData[] => {
  const data: ChartData[] = [];
  const now = new Date();

  // 生成24小时的累计数据
  for (let i = 0; i < 24; i++) {
    const time = new Date(now.getTime() - (23 - i) * 60 * 60 * 1000);
    // 累计总量递增，with随机波动
    const baseValue = i * 110 + Math.random() * 30;
    const cumulativeValue = Math.round(baseValue + i * 15);

    data.push({
      time: time.toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }),
      value: cumulativeValue,
    });
  }
  return data;
};

const initEChartsChart = () => {
  if (!chartContainer.value) return;

  // 使用高清渲染配置
  chartInstance = echarts.init(chartContainer.value, null, {
    devicePixelRatio: window.devicePixelRatio || 1,
    renderer: 'canvas',
    useDirtyRect: false,
  });

  const chartData = props.data.length > 0 ? props.data : generateTrendData();

  const option: echarts.EChartsOption = {
    title: {
      text: props.title,
      subtext: '实时数据监控 · 自动更新',
      left: 'center',
      top: 20,
      textStyle: {
        fontSize: 18,
        fontWeight: 'bold',
        color: props.color,
      },
      subtextStyle: {
        fontSize: 12,
        color: '#666',
      },
    },

    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: props.color,
      borderWidth: 2,
      borderRadius: 8,
      padding: [12, 16],
      textStyle: {
        color: '#333',
        fontSize: 13,
      },
      formatter: (params: any) => {
        const point = params[0];
        return `
          <div style="font-size: 13px;">
            <div style="font-weight: bold; color: ${props.color}; margin-bottom: 6px;">
              📈 ${point.axisValue}
            </div>
            <div style="display: flex; align-items: center; justify-content: space-between;">
              <span>累计总量:</span>
              <strong style="color: ${props.color}; margin-left: 8px;">
                ${point.value} ${props.unit}
              </strong>
            </div>
          </div>
        `;
      },
    },

    grid: {
      left: '3%',
      right: '4%',
      bottom: '15%',
      top: '20%',
      containLabel: true,
    },

    xAxis: {
      type: 'category',
      data: chartData.map((item) => item.time),
      axisLine: {
        lineStyle: { color: '#e0e0e0' },
      },
      axisTick: {
        lineStyle: { color: '#e0e0e0' },
      },
      axisLabel: {
        color: '#666',
        fontSize: 11,
        interval: 'auto',
      },
    },

    yAxis: {
      type: 'value',
      name: `累计总量 (${props.unit})`,
      nameTextStyle: {
        color: '#666',
        fontSize: 12,
      },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#666',
        fontSize: 11,
        formatter: (value: number) => {
          if (value >= 1000) {
            return `${(value / 1000).toFixed(1)}k`;
          }
          return value.toString();
        },
      },
      splitLine: {
        lineStyle: {
          color: '#f0f0f0',
          type: 'dashed',
        },
      },
    },

    dataZoom: [
      {
        type: 'inside',
        start: 0,
        end: 100,
      },
      {
        type: 'slider',
        show: true,
        start: 0,
        end: 100,
        height: 25,
        bottom: 30,
        handleStyle: {
          color: props.color,
          borderColor: props.color,
        },
        textStyle: {
          color: '#666',
        },
      },
    ],

    series: [
      {
        name: '累计总量',
        type: 'line',
        data: chartData.map((item) => item.value),
        smooth: true,
        symbol: 'circle',
        symbolSize: 6,
        showSymbol: false,

        lineStyle: {
          color: props.color,
          width: 3,
          shadowBlur: 6,
          shadowColor: `${props.color}40`,
          shadowOffsetY: 3,
        },

        itemStyle: {
          color: props.color,
          borderColor: '#fff',
          borderWidth: 2,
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
              { offset: 0.8, color: `${props.color}20` },
              { offset: 1, color: `${props.color}05` },
            ],
          },
        },

        emphasis: {
          focus: 'series',
          lineStyle: {
            width: 4,
            shadowBlur: 10,
          },
        },

        markPoint: {
          data: [
            { type: 'max', name: '最大值' },
            { type: 'min', name: '最小值' },
          ],
          itemStyle: {
            color: props.color,
          },
        },

        markLine: {
          silent: true,
          data: [{ type: 'average', name: '平均值' }],
          lineStyle: {
            color: `${props.color}80`,
            type: 'dashed',
          },
        },
      },
    ],

    animation: true,
    animationDuration: 1500,
    animationEasing: 'cubicOut',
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
  setTimeout(() => {
    initEChartsChart();
  }, 100);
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
      initEChartsChart();
    }
  },
  { deep: true },
);

// 暴露刷新方法
const refreshChart = () => {
  if (chartInstance) {
    initEChartsChart();
  }
};

defineExpose({
  refreshChart,
});
</script>

<style scoped>
.echarts-trend-chart {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #fff 0%, #f8fafc 100%);
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow:
    0 4px 20px rgb(0 0 0 / 8%),
    0 1px 3px rgb(0 0 0 / 6%);
}

.echarts-trend-chart::before {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  height: 3px;
  z-index: 1;
  background: linear-gradient(90deg, #1890ff 0%, #52c41a 50%, #faad14 100%);
  content: '';
}

/* 高DPI优化 */
.echarts-trend-chart canvas {
  image-rendering: -webkit-optimize-contrast;
  image-rendering: crisp-edges;
}
</style>
