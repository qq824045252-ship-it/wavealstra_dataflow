import type { Component } from 'vue';

interface DeviceInfo {
  id: number;
  name: string;
  ip: string;
  remark: string;
  brand: string;
}

interface AboutProps {
  description?: string;
  devices?: DeviceInfo[];
  name?: string;
  title?: string;
}

interface DescriptionItem {
  content: Component | string;
  title: string;
}

export type { AboutProps, DescriptionItem, DeviceInfo };
