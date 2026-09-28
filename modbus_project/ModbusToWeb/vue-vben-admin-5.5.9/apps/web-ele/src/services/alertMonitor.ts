/**
 * 全局告警监控服务
 * 从后端 API 获取告警数据（后端已在每1秒监控所有产线）
 */
import { useAlertStore } from '#/store/alert';

// 监控间隔（毫秒）- 从后端获取告警的间隔
const FETCH_INTERVAL = 30_000; // 30秒从后端获取一次新告警

// 定时器引用
let monitorTimer: NodeJS.Timeout | null = null;

// 最后获取时间
let lastFetchTime: Date | null = null;

/**
 * 从后端 API 获取最新告警
 */
async function fetchAlertsFromBackend() {
  try {
    const alertStore = useAlertStore();

    // 计算查询的开始时间（从上次获取时间，或最近5分钟）
    const startDate = lastFetchTime
      ? new Date(lastFetchTime.getTime() - 1000) // 稍微提前1秒避免遗漏
      : new Date(Date.now() - 5 * 60 * 1000); // 如果是首次，获取最近5分钟的

    console.log('[告警监控] 从后端获取告警...', {
      startDate: startDate.toISOString(),
    });

    // 获取今天的日期
    const today = new Date();
    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, '0');
    const day = String(today.getDate()).padStart(2, '0');
    const todayStr = `${year}-${month}-${day}`;

    // 构建查询参数 - 获取当天未读告警（限制数量避免卡顿）
    const url = `/api/alerts?is_read=false&start_date=${todayStr}&end_date=${todayStr}&limit=50&offset=0&format=json`;

    const response = await fetch(url);

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const result = await response.json();

    if (result.success && result.data && Array.isArray(result.data)) {
      console.log(`[告警监控] 获取到 ${result.data.length} 条告警`);

      // 转换后端数据格式为前端格式
      const alerts = result.data.map((item: any) => ({
        id: item.id,
        title: item.title,
        message: item.message,
        date: new Date(item.timestamp).toLocaleString('zh-CN'),
        type: item.type === 'critical' ? 'error' : 'warning',
        isRead: item.isRead,
        avatar: `https://avatar.vercel.sh/${item.productionLine}`,
        productionLine: item.productionLine,
        timestamp: item.timestamp,
        fieldName: item.fieldName,
        fieldValue: item.fieldValue,
      }));

      // 使用批量添加方法（性能优化）
      alertStore.addAlertsBatch(alerts);

      // 更新最后获取时间
      lastFetchTime = new Date();

      return alerts;
    }

    return [];
  } catch (error) {
    console.error('[告警监控] 从后端获取告警失败:', error);
    return [];
  }
}

/**
 * 启动告警监控服务（从后端获取）
 */
export function startAlertMonitor() {
  if (monitorTimer) {
    console.log('[告警监控] 服务已在运行');
    return;
  }

  console.log('[告警监控] 启动告警获取服务（从后端API）');
  console.log('[告警监控] 后端正在每1秒监控所有产线，前端每30秒获取一次新告警');

  // 立即执行一次获取
  fetchAlertsFromBackend();

  // 设置定时器 - 每30秒从后端获取一次
  monitorTimer = setInterval(() => {
    fetchAlertsFromBackend();
  }, FETCH_INTERVAL);
}

/**
 * 停止告警监控服务
 */
export function stopAlertMonitor() {
  if (monitorTimer) {
    clearInterval(monitorTimer);
    monitorTimer = null;
    lastFetchTime = null;
    console.log('[告警监控] 服务已停止');
  }
}

/**
 * 手动刷新告警（立即从后端获取）
 */
export async function refreshAlerts() {
  console.log('[告警监控] 手动刷新告警');
  return await fetchAlertsFromBackend();
}

/**
 * 获取告警统计信息
 */
export async function getAlertStats() {
  try {
    const response = await fetch(
      '/api/alerts?is_read=false&limit=1000&format=json',
    );
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const result = await response.json();

    if (result.success && result.data) {
      const alerts = result.data;
      const stats = {
        total: alerts.length,
        critical: alerts.filter((a: any) => a.type === 'critical').length,
        warning: alerts.filter((a: any) => a.type === 'warning').length,
        byLine: {} as Record<string, number>,
      };

      // 按产线统计
      alerts.forEach((alert: any) => {
        const line = alert.productionLine;
        stats.byLine[line] = (stats.byLine[line] || 0) + 1;
      });

      return stats;
    }

    return { total: 0, critical: 0, warning: 0, byLine: {} };
  } catch (error) {
    console.error('[告警监控] 获取告警统计失败:', error);
    return { total: 0, critical: 0, warning: 0, byLine: {} };
  }
}
