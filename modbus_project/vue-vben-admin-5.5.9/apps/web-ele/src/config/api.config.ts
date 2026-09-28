/**
 * API 基础配置
 * 统一管理所有 API 地址
 */

// 从环境变量获取默认 API 地址，如果没有则使用默认值
// 生产环境通过 Nginx 代理使用相对路径 /api
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api';

// API 代理前缀（用于开发环境）
export const API_PROXY_PREFIX = '/api';

// 动态获取 FastAPI 服务器地址（仅用于开发环境或特定场景）
let dynamicApiUrl: null | string = null;

async function fetchDynamicApiUrl(): Promise<string> {
  // 生产环境始终使用相对路径，不动态获取后端地址
  if (import.meta.env.PROD) {
    return '/api';
  }

  if (dynamicApiUrl) {
    return dynamicApiUrl;
  }

  try {
    // 首先尝试从 FastAPI 获取服务器信息
    const response = await fetch('/api/server-info');
    if (response.ok) {
      const result = await response.json();
      if (result.code === 0 && result.data?.server?.base_url) {
        console.log('动态获取到 FastAPI 地址:', result.data.server.base_url);
        dynamicApiUrl = result.data.server.base_url;
        return dynamicApiUrl;
      }
    }
  } catch (error) {
    console.warn('无法动态获取 FastAPI 地址，使用默认配置:', error);
  }

  // 如果无法获取，则使用默认地址
  return API_BASE_URL;
}

// 完整的 API 地址（用于需要完整地址的场景，如 WebSocket）
export const getFullApiUrl = async (path: string = ''): Promise<string> => {
  const baseUrl = await fetchDynamicApiUrl();
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;

  // 避免重复的 /api 路径
  // baseUrl 可能是 http://127.0.0.1:8000/api (包含 /api 后缀)
  // path 可能是 api/alerts，需要避免变成 /api/api/alerts
  if (baseUrl.endsWith('/api') && cleanPath.startsWith('api/')) {
    return `${baseUrl}/${cleanPath.slice(4)}`;
  }

  return `${baseUrl}/${cleanPath}`;
};

// 获取同步的 API 地址（开发环境使用代理，生产环境使用动态或默认地址）
export const getApiUrl = (path: string = ''): string => {
  // 如果 path 已经包含完整 URL，直接返回
  if (path.startsWith('http://') || path.startsWith('https://')) {
    return path;
  }

  // 移除 path 前面的斜杠，避免重复
  const cleanPath = path.startsWith('/') ? path.slice(1) : path;

  // 避免重复的 /api 路径
  // API_PROXY_PREFIX 是 /api，如果 cleanPath 以 api/ 开头，需要去掉重复
  const finalPath = cleanPath.startsWith('api/')
    ? cleanPath.slice(4)
    : cleanPath;

  // 开发环境使用代理，生产环境使用动态或默认地址
  if (import.meta.env.DEV) {
    return `${API_PROXY_PREFIX}/${finalPath}`;
  }

  // 生产环境先尝试获取动态地址
  if (
    typeof window !== 'undefined' &&
    window.location &&
    window.location.hostname !== 'localhost'
  ) {
    // 对于生产环境，我们稍后通过异步方式处理
    return `${API_PROXY_PREFIX}/${finalPath}`;
  }

  return `${API_BASE_URL}/${finalPath}`;
};

// API 端点配置 - 异步版本，支持动态地址
export const getApiEndpoints = {
  // 生产数据相关
  production: {
    data: async (params?: Record<string, any>) => {
      const queryParams = new URLSearchParams();
      queryParams.append('format', 'json');
      if (params) {
        Object.entries(params).forEach(([key, value]) => {
          if (value !== undefined && value !== null) {
            queryParams.append(key, String(value));
          }
        });
      }
      return getFullApiUrl(`api/production/data?${queryParams.toString()}`);
    },
    tables: async () => getFullApiUrl('api/production/tables?format=json'),
  },

  // 系统指标相关
  metrics: {
    system: async () => getFullApiUrl('api/metrics/system?format=json'),
  },

  // 告警相关
  alerts: {
    query: async () => getFullApiUrl('api/alerts/query?format=json'),
    list: async (params?: Record<string, any>) => {
      const queryParams = new URLSearchParams();
      queryParams.append('format', 'json');
      if (params) {
        Object.entries(params).forEach(([key, value]) => {
          if (value !== undefined && value !== null) {
            queryParams.append(key, String(value));
          }
        });
      }
      return getFullApiUrl(`api/alerts?${queryParams.toString()}`);
    },
    detail: async (alertId: number | string) =>
      getFullApiUrl(`api/alerts/${alertId}?format=json`),
    markRead: async (alertId: number | string) =>
      getFullApiUrl(`api/alerts/${alertId}/read?format=json`),
    batch: async () => getFullApiUrl('api/alerts/batch?format=json'),
  },

  // 报告相关
  reports: {
    export: async () => getFullApiUrl('api/reports/export'),
    exportStatus: async (taskId: string) =>
      getFullApiUrl(`api/reports/export/status/${taskId}`),
  },

  // 阈值配置相关
  threshold: {
    config: async (device: string) =>
      getFullApiUrl(`api/threshold/config/${device}`),
  },

  // 服务器信息
  server: {
    info: async () => getFullApiUrl('api/server-info'),
  },
};

// API 端点配置 - 同步版本，用于需要立即返回的场景
export const API_ENDPOINTS = {
  // 生产数据相关
  production: {
    data: (params?: Record<string, any>) => {
      const queryParams = new URLSearchParams();
      queryParams.append('format', 'json');
      if (params) {
        Object.entries(params).forEach(([key, value]) => {
          if (value !== undefined && value !== null) {
            queryParams.append(key, String(value));
          }
        });
      }
      return getApiUrl(`api/production/data?${queryParams.toString()}`);
    },
    tables: () => getApiUrl('api/production/tables?format=json'),
  },

  // 系统指标相关
  metrics: {
    system: () => getApiUrl('api/metrics/system?format=json'),
  },

  // 告警相关
  alerts: {
    query: () => getApiUrl('api/alerts/query?format=json'),
    list: (params?: Record<string, any>) => {
      const queryParams = new URLSearchParams();
      queryParams.append('format', 'json');
      if (params) {
        Object.entries(params).forEach(([key, value]) => {
          if (value !== undefined && value !== null) {
            queryParams.append(key, String(value));
          }
        });
      }
      return getApiUrl(`api/alerts?${queryParams.toString()}`);
    },
    detail: (alertId: number | string) =>
      getApiUrl(`api/alerts/${alertId}?format=json`),
    markRead: (alertId: number | string) =>
      getApiUrl(`api/alerts/${alertId}/read?format=json`),
    batch: () => getApiUrl('api/alerts/batch?format=json'),
  },

  // 报告相关
  reports: {
    export: () => getApiUrl('api/reports/export'),
    exportStatus: (taskId: string) =>
      getApiUrl(`api/reports/export/status/${taskId}`),
  },

  // 阈值配置相关
  threshold: {
    config: (device: string) => getApiUrl(`api/threshold/config/${device}`),
  },

  // 文档
  docs: () => getFullApiUrl('docs').then((url) => url), // 保持异步
};
