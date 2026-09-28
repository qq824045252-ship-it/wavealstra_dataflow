<script setup lang="ts">
import type { AboutProps } from './about';

import { VBEN_GITHUB_URL } from '@vben/constants';

import { Page } from '../../components';

interface Props extends AboutProps {}

defineOptions({
  name: 'AboutUI',
});

withDefaults(defineProps<Props>(), {
  description:
    '\n\n一.系统介绍\n生产报表系统（PRS）是一套企业级监控与数据采集系统，用于获取车间产线数据后进行数据整合，记录及查询，主要针对B部门内太空包包装产线（CP5_1#、CP5_2#、CP5_3#、CP3，SSP1#，SSP2#），纸袋包装产线（PBP），灌充产线（THF），共计7条产线。\n\n二.设备概况\n产线设备就地均由PLC+HMI进行自动化逻辑控制，同时开放以太网端口与生产报表系统以MODBUS TCP/IP通讯协议进行信号对接存储。\n\n三.软体配置\n生产报表系统软体方面采用tdengine数据库，Python、C#，JAVA、VUE3等编程语言进行软体自研，硬件则由Linux服务器+Windows客户端以及网页界面展示，支持多线程监视读取。\n\n四.技术支持\n- 技术支持邮箱：contact@example.com\n- 技术支持电话：00000000000\n\n五.版本信息\n- 软件版本：v1.0\n- 发布日期：2026年01月13日',
  name: 'PRS',
  title: '关于项目',
});

declare global {
  const __VBEN_ADMIN_METADATA__: {
    authorEmail: string;
    authorName: string;
    authorUrl: string;
    buildTime: string;
    dependencies: Record<string, string>;
    description: string;
    devDependencies: Record<string, string>;
    homepage: string;
    license: string;
    repositoryUrl: string;
    version: string;
  };
}
</script>

<template>
  <Page :title="title">
    <template #description>
      <div class="text-foreground mt-3 whitespace-pre-line text-sm leading-6">
        <a :href="VBEN_GITHUB_URL" class="vben-link" target="_blank">
          {{ name }}
        </a>
        {{ description }}
      </div>
    </template>

    <div class="card-box mt-6 p-5">
      <div>
        <h5 class="text-foreground text-lg">通讯地址表</h5>
      </div>
      <div class="mt-4">
        <div class="overflow-x-auto">
          <table class="w-full text-left text-sm">
            <thead class="bg-muted/50 text-xs uppercase">
              <tr>
                <th class="border-b px-4 py-3">序号</th>
                <th class="border-b px-4 py-3">设备名称</th>
                <th class="border-b px-4 py-3">设备IP</th>
                <th class="border-b px-4 py-3">备注</th>
                <th class="border-b px-4 py-3">PLC控制器品牌</th>
              </tr>
            </thead>
            <tbody>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">1</td>
                <td class="border-b px-4 py-3">CP5_3#</td>
                <td class="border-b px-4 py-3">192.0.2.100:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX5U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">2</td>
                <td class="border-b px-4 py-3">CP5_2#</td>
                <td class="border-b px-4 py-3">192.0.2.101:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX5U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">3</td>
                <td class="border-b px-4 py-3">CP5_1#</td>
                <td class="border-b px-4 py-3">192.0.2.102:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX5U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">4</td>
                <td class="border-b px-4 py-3">CP3</td>
                <td class="border-b px-4 py-3">192.0.2.103:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX5U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">5</td>
                <td class="border-b px-4 py-3">SSP1#</td>
                <td class="border-b px-4 py-3">192.0.2.104:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX3U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">6</td>
                <td class="border-b px-4 py-3">SSP2#</td>
                <td class="border-b px-4 py-3">192.0.2.105:502</td>
                <td class="border-b px-4 py-3">太空包包装产线</td>
                <td class="border-b px-4 py-3">三菱FX3U</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">7</td>
                <td class="border-b px-4 py-3">THF</td>
                <td class="border-b px-4 py-3">192.0.2.211:8000</td>
                <td class="border-b px-4 py-3">灌充产线</td>
                <td class="border-b px-4 py-3">西门子1200</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">8</td>
                <td class="border-b px-4 py-3">纸袋</td>
                <td class="border-b px-4 py-3">192.0.2.106/107:502</td>
                <td class="border-b px-4 py-3">纸袋包装产线</td>
                <td class="border-b px-4 py-3">西门SMART</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">9</td>
                <td class="border-b px-4 py-3">报表系统</td>
                <td class="border-b px-4 py-3">192.0.2.120</td>
                <td class="border-b px-4 py-3">自研生产报表系统</td>
                <td class="border-b px-4 py-3">DELL</td>
              </tr>
              <tr class="hover:bg-muted/30">
                <td class="border-b px-4 py-3">10</td>
                <td class="border-b px-4 py-3">报表系统-虚拟机</td>
                <td class="border-b px-4 py-3">192.0.2.121</td>
                <td class="border-b px-4 py-3">Ubuntu/Tdengine</td>
                <td class="border-b px-4 py-3">-</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </Page>
</template>
