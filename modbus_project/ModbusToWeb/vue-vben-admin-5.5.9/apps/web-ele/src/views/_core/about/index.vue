<script lang="ts" setup>
import { onMounted, ref } from 'vue';

import { About } from '@vben/common-ui';

interface DeviceInfo {
  id: number;
  name: string;
  ip: string;
  remark: string;
  brand: string;
}

interface AboutConfig {
  name: string;
  title: string;
  description: string;
  devices: DeviceInfo[];
}

defineOptions({ name: 'About' });

// 响应式配置数据
const config = ref<AboutConfig>({
  name: 'PRS',
  title: '关于项目',
  description: '加载中...',
  devices: [],
});

// 加载配置文件
onMounted(async () => {
  try {
    const response = await fetch('/about-config.json');
    if (response.ok) {
      const data = await response.json();
      config.value = data;
    } else {
      console.error('Failed to load about config:', response.status);
    }
  } catch (error) {
    console.error('Error loading about config:', error);
  }
});
</script>

<template>
  <About
    :description="config.description"
    :devices="config.devices"
    :name="config.name"
    :title="config.title"
  />
</template>
