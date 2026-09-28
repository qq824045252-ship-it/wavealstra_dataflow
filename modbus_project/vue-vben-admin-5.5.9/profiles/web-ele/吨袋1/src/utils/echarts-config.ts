// ECharts 高清渲染配置
export const echartsConfig = {
  // 高DPI设备渲染配置
  devicePixelRatio: window.devicePixelRatio || 1,

  // 默认主题配置
  theme: {
    color: [
      '#1890ff',
      '#52c41a',
      '#faad14',
      '#f5222d',
      '#722ed1',
      '#13c2c2',
      '#eb2f96',
      '#fa8c16',
    ],
    backgroundColor: '#ffffff',
    textStyle: {
      fontFamily:
        '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
      fontSize: 12,
      color: '#333333',
    },
    title: {
      textStyle: {
        color: '#333333',
        fontSize: 16,
        fontWeight: 'bold',
      },
    },
    line: {
      smooth: true,
      symbol: 'circle',
      symbolSize: 6,
      lineStyle: {
        width: 3,
      },
    },
    grid: {
      borderWidth: 0,
      backgroundColor: 'transparent',
    },
    tooltip: {
      backgroundColor: 'rgba(255, 255, 255, 0.95)',
      borderColor: '#ccc',
      borderWidth: 1,
      textStyle: {
        color: '#333',
      },
    },
  },

  // 渲染器配置
  renderer: 'canvas' as const, // 使用 canvas 渲染器，性能更好

  // 优化配置
  optimization: {
    // 启用脏矩形优化
    useDirtyRect: false,
    // 启用渐进渲染
    progressive: 1000,
    progressiveThreshold: 3000,
  },

  // 高清显示配置
  highResolution: {
    // 自动检测高分辨率设备
    detectDevicePixelRatio: true,
    // 强制高分辨率渲染
    forceHighDPI: false,
    // 最大设备像素比
    maxDevicePixelRatio: 3,
  },

  // 动画配置
  animation: {
    duration: 1000,
    easing: 'cubicOut' as const,
    delay: 0,
    animationDurationUpdate: 300,
    animationEasingUpdate: 'cubicOut' as const,
  },
};

// 获取优化的初始化配置
export const getOptimizedInitConfig = () => {
  const devicePixelRatio = Math.min(
    window.devicePixelRatio || 1,
    echartsConfig.highResolution.maxDevicePixelRatio,
  );

  return {
    devicePixelRatio: echartsConfig.highResolution.detectDevicePixelRatio
      ? devicePixelRatio
      : 1,
    renderer: echartsConfig.renderer,
    useDirtyRect: echartsConfig.optimization.useDirtyRect,
    width: 'auto',
    height: 'auto',
  };
};

// 通用图表配置
export const getBaseChartOption = () => ({
  animation: true,
  animationDuration: echartsConfig.animation.duration,
  animationEasing: echartsConfig.animation.easing,
  animationDurationUpdate: echartsConfig.animation.animationDurationUpdate,
  animationEasingUpdate: echartsConfig.animation.animationEasingUpdate,

  textStyle: echartsConfig.theme.textStyle,

  grid: {
    left: '3%',
    right: '4%',
    bottom: '12%',
    top: '15%',
    containLabel: true,
    ...echartsConfig.theme.grid,
  },

  tooltip: {
    trigger: 'axis',
    axisPointer: {
      type: 'cross',
      label: {
        backgroundColor: '#6a7985',
      },
    },
    ...echartsConfig.theme.tooltip,
  },
});

// 趋势图专用配置
export const getTrendChartOption = (color: string = '#1890ff') => ({
  ...getBaseChartOption(),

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
      height: 20,
      bottom: 20,
      handleIcon:
        'path://M10.7,11.9v-1.3H9.3v1.3c-4.9,0.3-8.8,4.4-8.8,9.4c0,5,3.9,9.1,8.8,9.4v1.3h1.3v-1.3c4.9-0.3,8.8-4.4,8.8-9.4C19.5,16.3,15.6,12.2,10.7,11.9z',
      handleSize: 20,
      handleStyle: {
        color: color,
      },
      textStyle: {
        color: '#666',
        fontSize: 11,
      },
    },
  ],

  xAxis: {
    type: 'category',
    axisLine: {
      lineStyle: {
        color: '#d9d9d9',
      },
    },
    axisTick: {
      alignWithLabel: true,
      lineStyle: {
        color: '#d9d9d9',
      },
    },
    axisLabel: {
      color: '#666',
      fontSize: 12,
      interval: 'auto',
    },
  },

  yAxis: {
    type: 'value',
    axisLine: {
      show: false,
    },
    axisTick: {
      show: false,
    },
    axisLabel: {
      color: '#666',
      fontSize: 12,
    },
    splitLine: {
      lineStyle: {
        color: '#f0f0f0',
        type: 'dashed',
      },
    },
  },
});
