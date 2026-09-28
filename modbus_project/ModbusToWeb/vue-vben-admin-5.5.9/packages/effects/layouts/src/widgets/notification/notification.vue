<script lang="ts" setup>
import type { NotificationItem } from './types';

import { computed, ref } from 'vue';

import { Bell, MailCheck } from '@vben/icons';
import { $t } from '@vben/locales';

import {
  VbenButton,
  VbenIconButton,
  VbenPopover,
  VbenScrollbar,
} from '@vben-core/shadcn-ui';

import { useToggle } from '@vueuse/core';

interface Props {
  /**
   * 显示圆点
   */
  dot?: boolean;
  /**
   * 消息列表
   */
  notifications?: NotificationItem[];
  /**
   * 隐藏标记全部已读按钮
   */
  hideMarkAll?: boolean;
}

defineOptions({ name: 'NotificationPopup' });

const props = withDefaults(defineProps<Props>(), {
  dot: false,
  notifications: () => [],
  hideMarkAll: false,
});

const emit = defineEmits<{
  clear: [];
  makeAll: [];
  read: [NotificationItem];
  viewAll: [];
}>();

const [open, toggle] = useToggle();

// 筛选类型: 'all' | 'critical' | 'warning'
const filterType = ref<'all' | 'critical' | 'warning'>('all');

function close() {
  open.value = false;
}

function setFilter(type: 'all' | 'critical' | 'warning') {
  filterType.value = type;
}

function handleViewAll() {
  emit('viewAll');
  close();
}

function handleMakeAll() {
  emit('makeAll');
}

function handleClear() {
  emit('clear');
}

function handleClick(item: NotificationItem) {
  emit('read', item);
}

const groupedNotifications = computed(() => {
  const critical: NotificationItem[] = [];
  const warning: NotificationItem[] = [];
  const others: NotificationItem[] = [];

  for (const item of props.notifications) {
    if (item.level === 'critical') {
      critical.push(item);
    } else if (item.level === 'warning') {
      warning.push(item);
    } else {
      others.push(item);
    }
  }

  return {
    critical,
    warning,
    others,
  };
});

const totalCount = computed(() => props.notifications.length);
const criticalCount = computed(() => groupedNotifications.value.critical.length);
const warningCount = computed(() => groupedNotifications.value.warning.length);

function getSectionClass(level: 'critical' | 'warning' | 'other') {
  if (level === 'critical') {
    return {
      badge: 'bg-red-500/10 text-red-600',
      dot: 'bg-red-500',
      title: 'text-red-700',
    };
  }
  if (level === 'warning') {
    return {
      badge: 'bg-amber-500/10 text-amber-700',
      dot: 'bg-amber-500',
      title: 'text-amber-700',
    };
  }
  return {
    badge: 'bg-slate-500/10 text-slate-700',
    dot: 'bg-slate-500',
    title: 'text-foreground',
  };
}
</script>
<template>
  <VbenPopover
    v-model:open="open"
    content-class="relative right-2 w-[360px] p-0"
  >
    <template #trigger>
      <div class="flex-center mr-2 h-full" @click.stop="toggle()">
        <VbenIconButton class="bell-button text-foreground relative">
          <span
            v-if="dot"
            class="bg-primary absolute right-0.5 top-0.5 h-2 w-2 rounded"
          ></span>
          <Bell class="size-4" />
        </VbenIconButton>
      </div>
    </template>

    <div class="relative">
      <div class="flex items-center justify-between p-4 py-3">
        <div class="text-foreground">{{ $t('ui.widgets.notifications') }}</div>
        <VbenIconButton
          v-if="!hideMarkAll"
          :disabled="notifications.length <= 0"
          :tooltip="$t('ui.widgets.markAllAsRead')"
          @click="handleMakeAll"
        >
          <MailCheck class="size-4" />
        </VbenIconButton>
      </div>
      <div
        v-if="notifications.length > 0"
        class="border-border border-t px-4 py-3"
      >
        <div class="flex flex-wrap items-center gap-2 text-xs">
          <span
            :class="[
              getSectionClass('warning').badge,
              filterType === 'warning' ? 'ring-2 ring-amber-500 ring-offset-1' : 'cursor-pointer hover:opacity-80',
            ]"
            class="rounded-full px-2.5 py-1 transition"
            @click="setFilter('warning')"
          >
            警告告警 {{ warningCount }}
          </span>
          <span
            :class="[
              getSectionClass('critical').badge,
              filterType === 'critical' ? 'ring-2 ring-red-500 ring-offset-1' : 'cursor-pointer hover:opacity-80',
            ]"
            class="rounded-full px-2.5 py-1 transition"
            @click="setFilter('critical')"
          >
            严重告警 {{ criticalCount }}
          </span>
          <span
            :class="[
              'rounded-full bg-blue-500/10 px-2.5 py-1 text-blue-600',
              filterType === 'all' ? 'ring-2 ring-blue-500 ring-offset-1' : 'cursor-pointer hover:opacity-80',
            ]"
            class="transition"
            @click="setFilter('all')"
          >
            总告警 {{ totalCount }}
          </span>
        </div>
      </div>
      <VbenScrollbar v-if="notifications.length > 0">
        <div class="max-h-[360px] w-full">
          <!-- 严重告警 -->
          <div
            v-if="(filterType === 'all' || filterType === 'critical') && groupedNotifications.critical.length > 0"
            class="border-border border-t"
          >
            <div class="bg-muted/40 flex items-center gap-2 px-4 py-2 text-xs font-semibold text-red-700">
              <span :class="getSectionClass('critical').dot" class="h-2 w-2 rounded-full"></span>
              严重告警
            </div>
            <ul class="!flex w-full flex-col">
              <template v-for="item in groupedNotifications.critical" :key="item.id ?? `${item.title}-${item.date}`">
                <li
                  class="hover:bg-accent border-border relative flex w-full cursor-pointer items-start gap-5 border-t px-3 py-3"
                  @click="handleClick(item)"
                >
                  <span
                    v-if="!item.isRead"
                    class="bg-primary absolute right-2 top-2 h-2 w-2 rounded"
                  ></span>
                  <span class="relative flex h-10 w-10 shrink-0 overflow-hidden rounded-full">
                    <img
                      :src="item.avatar"
                      class="aspect-square h-full w-full object-cover"
                      role="img"
                    />
                  </span>
                  <div class="flex flex-col gap-1 leading-none">
                    <p :class="getSectionClass('critical').title" class="font-semibold">{{ item.title }}</p>
                    <p class="text-muted-foreground my-1 line-clamp-2 text-xs">
                      {{ item.message }}
                    </p>
                    <p class="text-muted-foreground line-clamp-2 text-xs">
                      {{ item.date }}
                    </p>
                  </div>
                </li>
              </template>
            </ul>
          </div>

          <!-- 警告告警 -->
          <div
            v-if="(filterType === 'all' || filterType === 'warning') && groupedNotifications.warning.length > 0"
            class="border-border border-t"
          >
            <div class="bg-muted/40 flex items-center gap-2 px-4 py-2 text-xs font-semibold text-amber-700">
              <span :class="getSectionClass('warning').dot" class="h-2 w-2 rounded-full"></span>
              警告告警
            </div>
            <ul class="!flex w-full flex-col">
              <template v-for="item in groupedNotifications.warning" :key="item.id ?? `${item.title}-${item.date}`">
                <li
                  class="hover:bg-accent border-border relative flex w-full cursor-pointer items-start gap-5 border-t px-3 py-3"
                  @click="handleClick(item)"
                >
                  <span
                    v-if="!item.isRead"
                    class="bg-primary absolute right-2 top-2 h-2 w-2 rounded"
                  ></span>
                  <span class="relative flex h-10 w-10 shrink-0 overflow-hidden rounded-full">
                    <img
                      :src="item.avatar"
                      class="aspect-square h-full w-full object-cover"
                      role="img"
                    />
                  </span>
                  <div class="flex flex-col gap-1 leading-none">
                    <p :class="getSectionClass('warning').title" class="font-semibold">{{ item.title }}</p>
                    <p class="text-muted-foreground my-1 line-clamp-2 text-xs">
                      {{ item.message }}
                    </p>
                    <p class="text-muted-foreground line-clamp-2 text-xs">
                      {{ item.date }}
                    </p>
                  </div>
                </li>
              </template>
            </ul>
          </div>

          <!-- 其他通知 -->
          <div
            v-if="filterType === 'all' && groupedNotifications.others.length > 0"
            class="border-border border-t"
          >
            <div class="bg-muted/40 flex items-center gap-2 px-4 py-2 text-xs font-semibold text-foreground">
              <span :class="getSectionClass('other').dot" class="h-2 w-2 rounded-full"></span>
              其他通知
            </div>
            <ul class="!flex w-full flex-col">
              <template v-for="item in groupedNotifications.others" :key="item.id ?? `${item.title}-${item.date}`">
                <li
                  class="hover:bg-accent border-border relative flex w-full cursor-pointer items-start gap-5 border-t px-3 py-3"
                  @click="handleClick(item)"
                >
                  <span
                    v-if="!item.isRead"
                    class="bg-primary absolute right-2 top-2 h-2 w-2 rounded"
                  ></span>
                  <span class="relative flex h-10 w-10 shrink-0 overflow-hidden rounded-full">
                    <img
                      :src="item.avatar"
                      class="aspect-square h-full w-full object-cover"
                      role="img"
                    />
                  </span>
                  <div class="flex flex-col gap-1 leading-none">
                    <p class="font-semibold">{{ item.title }}</p>
                    <p class="text-muted-foreground my-1 line-clamp-2 text-xs">
                      {{ item.message }}
                    </p>
                    <p class="text-muted-foreground line-clamp-2 text-xs">
                      {{ item.date }}
                    </p>
                  </div>
                </li>
              </template>
            </ul>
          </div>

          <!-- 筛选后无数据显示 -->
          <div
            v-if="(filterType === 'critical' && groupedNotifications.critical.length === 0) ||
                   (filterType === 'warning' && groupedNotifications.warning.length === 0)"
            class="flex-center text-muted-foreground min-h-[100px] w-full border-t"
          >
            <span class="text-sm">{{ filterType === 'critical' ? '暂无严重告警' : '暂无警告告警' }}</span>
          </div>
        </div>
      </VbenScrollbar>

      <template v-else>
        <div class="flex-center text-muted-foreground min-h-[150px] w-full">
          {{ $t('common.noData') }}
        </div>
      </template>

      <div
        class="border-border flex items-center justify-between border-t px-4 py-3"
      >
        <VbenButton
          :disabled="notifications.length <= 0"
          size="sm"
          variant="ghost"
          @click="handleClear"
        >
          {{ $t('ui.widgets.clearNotifications') }}
        </VbenButton>
        <VbenButton size="sm" @click="handleViewAll">
          {{ $t('ui.widgets.viewAll') }}
        </VbenButton>
      </div>
    </div>
  </VbenPopover>
</template>

<style scoped>
:deep(.bell-button) {
  &:hover {
    svg {
      animation: bell-ring 1s both;
    }
  }
}

@keyframes bell-ring {
  0%,
  100% {
    transform-origin: top;
  }

  15% {
    transform: rotateZ(10deg);
  }

  30% {
    transform: rotateZ(-10deg);
  }

  45% {
    transform: rotateZ(5deg);
  }

  60% {
    transform: rotateZ(-5deg);
  }

  75% {
    transform: rotateZ(2deg);
  }
}
</style>
