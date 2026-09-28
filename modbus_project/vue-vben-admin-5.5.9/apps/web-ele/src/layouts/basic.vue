<script lang="ts" setup>
import type { NotificationItem } from '@vben/layouts';

import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import { AuthenticationLoginExpiredModal } from '@vben/common-ui';
import { useWatermark } from '@vben/hooks';
import {
  BasicLayout,
  LockScreen,
  Notification,
  UserDropdown,
} from '@vben/layouts';
import { preferences } from '@vben/preferences';
import { useAccessStore, useUserStore } from '@vben/stores';

import { markAlertsAsReadBatch } from '#/api/production';
import { startAlertMonitor, stopAlertMonitor } from '#/services/alertMonitor';
import { useAuthStore } from '#/store';
import { useAlertStore } from '#/store/alert';
import LoginForm from '#/views/_core/authentication/login.vue';

const alertStore = useAlertStore();
const router = useRouter();

// 创建通知副本列表（用于顶部通知按钮），与告警中心独立
const notificationList = ref<NotificationItem[]>([]);
// 记录在通知列表中已清除的告警ID（用户手动清除的不再显示）
const clearedAlertIds = ref<Set<string>>(new Set());

// 监听告警变化，同步到通知列表（优化：不使用深度监听，只监听数组引用变化）
watch(
  () => alertStore.alerts.length,
  () => {
    // 过滤掉已被用户清除的告警，同步剩余告警到通知列表
    const validAlerts = alertStore.alerts.filter(
      (alert) => !clearedAlertIds.value.has(alert.id),
    );

    // 限制通知列表数量，避免过多
    const limitedAlerts = validAlerts.slice(0, 50);

    // 更新通知列表，保持与 store 同步
    notificationList.value = limitedAlerts.map(
      (alert) =>
        ({
          avatar:
            alert.avatar || 'https://avatar.vercel.sh/vercel.svg?text=Alert',
          date: alert.date,
          level: alert.type === 'error' ? 'critical' : alert.type,
          isRead: alert.isRead,
          message: alert.message,
          title: alert.title,
          id: alert.id,
        }) as NotificationItem & { id: string },
    );
  },
  { immediate: true },
);

// Convert alert items to notification items for display
const notifications = computed(() => notificationList.value);

const userStore = useUserStore();
const authStore = useAuthStore();
const accessStore = useAccessStore();
const { destroyWatermark, updateWatermark } = useWatermark();
const showDot = computed(() =>
  notifications.value.some((item) => !item.isRead),
);

const menus = computed(() => []);

const avatar = computed(() => {
  return userStore.userInfo?.avatar ?? preferences.app.defaultAvatar;
});

// 每日清零定时器
const dailyClearTimer = ref<NodeJS.Timeout | null>(null);

// 计算距离23:59的毫秒数
const getMillisecondsUntilMidnight = () => {
  const now = new Date();
  const midnight = new Date();
  midnight.setHours(23, 59, 0, 0);

  // 如果当前时间已经超过23:59，则设置为明天的23:59
  if (now > midnight) {
    midnight.setDate(midnight.getDate() + 1);
  }

  return midnight.getTime() - now.getTime();
};

// 清空实时报警
const clearRealtimeAlerts = () => {
  console.log('系统: 执行每日清零 (23:59) - 清空实时报警和历史报警数据');
  alertStore.alerts = [];
  alertStore.historyAlerts = [];
  // 保存到localStorage
  localStorage.setItem('alert_realtime_alerts', JSON.stringify([]));
  localStorage.setItem('alert_history_alerts', JSON.stringify([]));
  // 同时清空通知列表和清除记录
  notificationList.value = [];
  clearedAlertIds.value.clear();
};

// 设置每日23:59清零定时器
const setupDailyClearTimer = () => {
  // 清除旧的定时器
  if (dailyClearTimer.value) {
    clearTimeout(dailyClearTimer.value);
  }

  const msUntilMidnight = getMillisecondsUntilMidnight();
  const hoursUntil = Math.floor(msUntilMidnight / 1000 / 60 / 60);
  const minutesUntil = Math.floor((msUntilMidnight / 1000 / 60) % 60);
  console.log(
    `系统: 设置每日清零定时器，距离23:59还有 ${hoursUntil}小时${minutesUntil}分钟`,
  );

  dailyClearTimer.value = setTimeout(() => {
    clearRealtimeAlerts();
    // 清零后重新设置定时器，准备明天的清零
    setupDailyClearTimer();
  }, msUntilMidnight);
};

// 停止每日清零定时器
const stopDailyClearTimer = () => {
  if (dailyClearTimer.value) {
    clearTimeout(dailyClearTimer.value);
    dailyClearTimer.value = null;
    console.log('系统: 已停止每日清零定时器');
  }
};

async function handleLogout() {
  await authStore.logout(false);
}

async function handleNoticeClear() {
  // 清空时处理所有未读告警，而不是仅处理当前弹层中可见的前 50 条
  const unreadAlertIds = alertStore.alerts.map((alert) => alert.id);

  if (unreadAlertIds.length === 0) {
    notificationList.value = [];
    return;
  }

  unreadAlertIds.forEach((id) => {
    clearedAlertIds.value.add(id);
  });

  try {
    await markAlertsAsReadBatch(unreadAlertIds);
    alertStore.markAllAsRead();
  } catch (error) {
    unreadAlertIds.forEach((id) => {
      clearedAlertIds.value.delete(id);
    });
    console.error('[通知] 批量标记告警为已读失败', error);
    return;
  }

  // 清空顶部通知列表，保留 clearedAlertIds 以阻止后端轮询的相同 ID 重新显示
  notificationList.value = [];
  console.log('[通知] 已清空全部通知列表，相关告警已标记为已读');
}

function handleViewAll() {
  router.push('/dashboard/alert-center');
}

watch(
  () => preferences.app.watermark,
  async (enable) => {
    if (enable) {
      await updateWatermark({
        content: `${userStore.userInfo?.username} - ${userStore.userInfo?.realName}`,
      });
    } else {
      destroyWatermark();
    }
  },
  {
    immediate: true,
  },
);

// 组件挂载时启动每日清零定时器和全局告警监控
onMounted(() => {
  setupDailyClearTimer();
  // 启动全局告警监控服务
  startAlertMonitor();
});

// 组件卸载时停止定时器和告警监控
onUnmounted(() => {
  stopDailyClearTimer();
  // 停止全局告警监控服务
  stopAlertMonitor();
});
</script>

<template>
  <BasicLayout @clear-preferences-and-logout="handleLogout">
    <template #user-dropdown>
      <UserDropdown
        :avatar
        :menus
        :text="userStore.userInfo?.realName"
        description="ann.vben@gmail.com"
        tag-text="Pro"
        @logout="handleLogout"
      />
    </template>
    <template #notification>
      <Notification
        :dot="showDot"
        :notifications="notifications"
        :hide-mark-all="true"
        @clear="handleNoticeClear"
        @view-all="handleViewAll"
      />
    </template>
    <template #extra>
      <AuthenticationLoginExpiredModal
        v-model:open="accessStore.loginExpired"
        :avatar
      >
        <LoginForm />
      </AuthenticationLoginExpiredModal>
    </template>
    <template #lock-screen>
      <LockScreen :avatar @to-login="handleLogout" />
    </template>
  </BasicLayout>
</template>
