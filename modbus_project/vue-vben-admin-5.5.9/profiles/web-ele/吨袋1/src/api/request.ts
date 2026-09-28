/**
 * 该文件可自行根据业务逻辑进行调整
 */
import type { RequestClientOptions } from '@vben/request';

import { useAppConfig } from '@vben/hooks';
import { preferences } from '@vben/preferences';
import {
  authenticateResponseInterceptor,
  defaultResponseInterceptor,
  errorMessageResponseInterceptor,
  RequestClient,
} from '@vben/request';
import { useAccessStore } from '@vben/stores';

import { ElMessage } from 'element-plus';

import { useAuthStore } from '#/store';

import { refreshTokenApi } from './core';

const { apiURL } = useAppConfig(import.meta.env, import.meta.env.PROD);

// 动态获取 FastAPI 服务器地址
let dynamicApiUrl: string | null = null;

async function getDynamicApiUrl(): Promise<string> {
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
        return result.data.server.base_url;
      }
    }
  } catch (error) {
    console.warn('无法动态获取 FastAPI 地址，使用默认配置:', error);
  }

  // 如果无法获取，则使用默认地址
  return '/api';
}

function createRequestClient(baseURL: string, options?: RequestClientOptions) {
  const client = new RequestClient({
    ...options,
    baseURL,
  });

  /**
   * 重新认证逻辑
   */
  async function doReAuthenticate() {
    console.warn('Access token or refresh token is invalid or expired. ');
    const accessStore = useAccessStore();
    const authStore = useAuthStore();
    accessStore.setAccessToken(null);
    if (
      preferences.app.loginExpiredMode === 'modal' &&
      accessStore.isAccessChecked
    ) {
      accessStore.setLoginExpired(true);
    } else {
      await authStore.logout();
    }
  }

  /**
   * 刷新token逻辑
   */
  async function doRefreshToken() {
    const accessStore = useAccessStore();
    const resp = await refreshTokenApi();
    const newToken = resp.data;
    accessStore.setAccessToken(newToken);
    return newToken;
  }

  // 请求头处理
  client.addRequestInterceptor({
    fulfilled: async (config) => {
      const accessStore = useAccessStore();

      config.headers.Authorization = accessStore.accessToken
        ? `Bearer ${accessStore.accessToken}`
        : null;
      config.headers['Accept-Language'] = preferences.app.locale;
      return config;
    },
  });

  // 认证响应拦截器
  client.addResponseInterceptor(
    authenticateResponseInterceptor({
      isTokenExpired: (response) => {
        return response.status === 401;
      },
      reAuthenticate: doReAuthenticate,
      refreshToken: doRefreshToken,
    }),
  );

  // 错误消息响应拦截器
  client.addResponseInterceptor(
    errorMessageResponseInterceptor({
      isError: (response) => {
        return false;
      },
      getErrorMessage: (response) => {
        const responseData = response.data ?? {};
        const errorMessage = responseData?.error ?? responseData?.message ?? '';
        return errorMessage || '请求发生错误';
      },
    }),
  );

  // 默认响应拦截器
  client.addResponseInterceptor(
    defaultResponseInterceptor({
      getData: (response) => {
        return response.data;
      },
      isSuccess: (response) => {
        return true;
      },
    }),
  );

  return client;
}

// 创建请求客户端实例
let _requestClient: RequestClient | null = null;

async function initRequestClient(): Promise<RequestClient> {
  if (_requestClient) {
    return _requestClient;
  }

  try {
    // 开发环境使用代理 /api，生产环境使用动态获取的API地址
    const baseURL = import.meta.env.DEV ? '/api' : await getDynamicApiUrl();

    _requestClient = createRequestClient(baseURL, {
      responseReturn: 'data',
    });

    return _requestClient;
  } catch (error) {
    console.error('初始化请求客户端失败:', error);
    // 如果初始化失败，使用默认配置
    const fallbackClient = createRequestClient('/api', {
      responseReturn: 'data',
    });
    _requestClient = fallbackClient;
    return fallbackClient;
  }
}

// 初始化请求客户端
const requestClientPromise = initRequestClient();

export const requestClient = {
  get: async (...args: Parameters<RequestClient['get']>) => {
    const client = await requestClientPromise;
    return client.get(...args);
  },
  post: async (...args: Parameters<RequestClient['post']>) => {
    const client = await requestClientPromise;
    return client.post(...args);
  },
  put: async (...args: Parameters<RequestClient['put']>) => {
    const client = await requestClientPromise;
    return client.put(...args);
  },
  delete: async (...args: Parameters<RequestClient['delete']>) => {
    const client = await requestClientPromise;
    return client.delete(...args);
  },
  patch: async (...args: Parameters<RequestClient['patch']>) => {
    const client = await requestClientPromise;
    return client.patch(...args);
  },
  request: async <T>(
    ...args: Parameters<RequestClient['request']>
  ): Promise<T> => {
    const client = await requestClientPromise;
    return client.request<T>(...args);
  },
} as const;

export const baseRequestClient = new RequestClient({
  // 开发环境使用代理，生产环境使用相对路径
  baseURL: import.meta.env.DEV ? '/api' : '',
});
