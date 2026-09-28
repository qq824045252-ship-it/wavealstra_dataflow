import { defineStore } from 'pinia';
import { ref, computed } from 'vue';

export interface AlertItem {
  id: string;
  title: string;
  message: string;
  date: string;
  type: 'error' | 'warning' | 'info' | 'success';
  isRead: boolean;
  avatar?: string;
  productionLine?: string;
}

const STORAGE_KEY_REALTIME = 'alert_realtime_alerts';
const STORAGE_KEY_HISTORY = 'alert_history_alerts';

const isAlertType = (value: unknown): value is AlertItem['type'] => {
  return value === 'error' || value === 'warning' || value === 'info' || value === 'success';
};

const isAlertItem = (value: unknown): value is AlertItem => {
  if (!value || typeof value !== 'object') {
    return false;
  }

  const candidate = value as Record<string, unknown>;

  return (
    typeof candidate.id === 'string' &&
    typeof candidate.title === 'string' &&
    typeof candidate.message === 'string' &&
    typeof candidate.date === 'string' &&
    typeof candidate.isRead === 'boolean' &&
    isAlertType(candidate.type) &&
    (candidate.avatar === undefined || typeof candidate.avatar === 'string') &&
    (candidate.productionLine === undefined || typeof candidate.productionLine === 'string')
  );
};

const parseStoredAlerts = (raw: string | null, isRealtime: boolean): AlertItem[] => {
  if (!raw) {
    return [];
  }

  const parsed: unknown = JSON.parse(raw);
  if (!Array.isArray(parsed)) {
    return [];
  }

  return parsed
    .filter(isAlertItem)
    .map((alert) => ({ ...alert, isRead: isRealtime ? false : true }));
};

// 从本地存储加载数据
const loadAlertsFromStorage = () => {
  try {
    const realtimeData = localStorage.getItem(STORAGE_KEY_REALTIME);
    const historyData = localStorage.getItem(STORAGE_KEY_HISTORY);

    return {
      realtime: parseStoredAlerts(realtimeData, true),
      history: parseStoredAlerts(historyData, false),
    };
  } catch (error) {
    console.error('加载告警数据失败:', error);
    return { realtime: [], history: [] };
  }
};

// 保存告警到本地存储
const saveAlertsToStorage = (realtime: AlertItem[], history: AlertItem[]) => {
  try {
    localStorage.setItem(STORAGE_KEY_REALTIME, JSON.stringify(realtime));
    localStorage.setItem(STORAGE_KEY_HISTORY, JSON.stringify(history));
  } catch (error) {
    console.error('保存告警数据失败:', error);
  }
};

const createRealtimeAlert = (alert: AlertItem): AlertItem => ({
  ...alert,
  isRead: false,
});

const createHistoryAlert = (alert: AlertItem): AlertItem => ({
  ...alert,
  isRead: true,
});

export const useAlertStore = defineStore('alert', () => {
  // 从存储加载初始数据
  const initialData = loadAlertsFromStorage();

  // 实时告警列表（未读告警）
  const alerts = ref<AlertItem[]>(initialData.realtime);

  // 历史告警列表（已读告警 + 所有历史记录）
  const historyAlerts = ref<AlertItem[]>(initialData.history);

  // 标记告警为已读
  const markAsRead = (id: string) => {
    const index = alerts.value.findIndex((a) => a.id === id);
    if (index === -1) {
      return;
    }

    const [movedAlert] = alerts.value.splice(index, 1);
    if (!movedAlert) {
      return;
    }

    historyAlerts.value.unshift({ ...movedAlert, isRead: true });
    // 保存到存储
    saveAlertsToStorage(alerts.value, historyAlerts.value);
  };

  // 标记所有告警为已读
  const markAllAsRead = () => {
    if (alerts.value.length === 0) {
      return;
    }

    const movedAlerts = alerts.value.map((alert) => ({ ...alert, isRead: true }));
    historyAlerts.value.unshift(...movedAlerts);
    alerts.value = [];
    // 保存到存储
    saveAlertsToStorage(alerts.value, historyAlerts.value);
  };

  // 添加新告警（自动添加到历史记录备份）- 不进行去重
  const addAlert = (alert: AlertItem) => {
    const alertIdSet = new Set([
      ...alerts.value.map((item) => item.id),
      ...historyAlerts.value.map((item) => item.id),
    ]);

    if (alertIdSet.has(alert.id)) {
      return;
    }

    const realtimeAlert = createRealtimeAlert(alert);

    // 直接添加告警，不进行任何去重
    alerts.value.unshift(realtimeAlert);
    // 同时添加到历史记录，形成完整的告警日志
    const historyCopy = createHistoryAlert(alert);
    historyAlerts.value.unshift(historyCopy);
    // 保存到存储
    saveAlertsToStorage(alerts.value, historyAlerts.value);
  };

  // 批量添加告警（性能优化：只在最后保存一次localStorage）
  const addAlertsBatch = (newAlerts: AlertItem[]) => {
    if (newAlerts.length === 0) return;

    // 过滤掉已存在于实时列表或历史列表的告警，防止轮询重复灌入同一 ID
    const existingIds = new Set([
      ...alerts.value.map((a) => a.id),
      ...historyAlerts.value.map((a) => a.id),
    ]);
    const uniqueAlerts = newAlerts.filter((a) => !existingIds.has(a.id));

    if (uniqueAlerts.length === 0) return;

    const realtimeAlerts = uniqueAlerts.map(createRealtimeAlert);

    // 批量添加到实时告警
    alerts.value.unshift(...realtimeAlerts);

    // 批量添加到历史记录
    const historyCopies = uniqueAlerts.map(createHistoryAlert);
    historyAlerts.value.unshift(...historyCopies);

    // 限制告警数量，避免无限增长
    const MAX_ALERTS = 500;
    if (alerts.value.length > MAX_ALERTS) {
      alerts.value = alerts.value.slice(0, MAX_ALERTS);
    }
    if (historyAlerts.value.length > MAX_ALERTS * 2) {
      historyAlerts.value = historyAlerts.value.slice(0, MAX_ALERTS * 2);
    }

    // 只保存一次
    saveAlertsToStorage(alerts.value, historyAlerts.value);
    console.log(`[AlertStore] 批量添加 ${realtimeAlerts.length} 条告警`);
  };

  // 删除告警
  const deleteAlert = (id: string) => {
    const index = alerts.value.findIndex((a) => a.id === id);
    if (index > -1) {
      alerts.value.splice(index, 1);
      // 保存到存储
      saveAlertsToStorage(alerts.value, historyAlerts.value);
    }
  };

  // 从历史记录删除告警
  const deleteHistoryAlert = (id: string) => {
    const index = historyAlerts.value.findIndex((a) => a.id === id);
    if (index > -1) {
      historyAlerts.value.splice(index, 1);
      // 保存到存储
      saveAlertsToStorage(alerts.value, historyAlerts.value);
    }
  };

  // 获取未读告警数量
  const getUnreadCount = () => {
    return alerts.value.filter((a) => !a.isRead).length;
  };

  // 获取所有告警（实时+历史）
  const getAllAlerts = computed(() => {
    return [...alerts.value, ...historyAlerts.value];
  });

  return {
    alerts,
    historyAlerts,
    addAlert,
    addAlertsBatch,
    markAsRead,
    markAllAsRead,
    deleteAlert,
    deleteHistoryAlert,
    getUnreadCount,
    getAllAlerts,
  };
});
