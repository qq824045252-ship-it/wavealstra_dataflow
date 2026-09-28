/**
 * FastAPI 配置
 * 从后端配置文件读取 API 服务器地址
 * 支持动态更新和本地地址处理
 */

// API 服务器配置
export interface ApiServerConfig {
  ip: string;
  port: number;
}

// 动态获取 API 服务器配置
let apiServerConfig: ApiServerConfig | null = null;
let configFetchPromise: Promise<ApiServerConfig> | null = null;
let lastFetchTime = 0;
const CACHE_DURATION = 60000; // 缓存 60 秒

/**
 * 规范化 IP 地址
 * 将 localhost 和 127.0.0.1 转换为实际使用的地址
 */
function normalizeIpAddress(ip: string): string {
  // 如果是 localhost 或 127.0.0.1，保持不变（前端访问本地服务器）
  if (ip === 'localhost' || ip === '127.0.0.1' || ip === '0.0.0.0') {
    return ip;
  }
  return ip;
}

/**
 * 获取 FastAPI 服务器地址
 * @param forceRefresh 是否强制刷新缓存
 * @returns 完整的 API 基础 URL
 */
export async function getApiServerUrl(forceRefresh = false): Promise<string> {
  const config = await getApiServerConfig(forceRefresh);
  const normalizedIp = normalizeIpAddress(config.ip);
  return `http://${normalizedIp}:${config.port}`;
}

/**
 * 获取 API 服务器配置对象
 * @param forceRefresh 是否强制刷新缓存
 * @returns API 服务器配置
 */
export async function getApiServerConfig(
  forceRefresh = false,
): Promise<ApiServerConfig> {
  const now = Date.now();

  // 如果有缓存且未过期，且不强制刷新，直接返回
  if (
    apiServerConfig &&
    !forceRefresh &&
    now - lastFetchTime < CACHE_DURATION
  ) {
    return apiServerConfig;
  }

  // 如果正在获取配置，等待获取完成
  if (configFetchPromise) {
    return configFetchPromise;
  }

  // 创建新的获取任务
  configFetchPromise = (async () => {
    try {
      console.log('🔄 正在从后端获取 API 服务器配置...');
      const response = await fetch('/api/server-info', {
        // 添加缓存控制，确保获取最新配置
        cache: 'no-store',
      });

      if (response.ok) {
        const result = await response.json();
        if (result.code === 0 && result.data?.api_server) {
          const { ip, port } = result.data.api_server;
          apiServerConfig = { ip, port };
          lastFetchTime = now;
          console.log('✅ 成功获取 API 服务器配置:', `${ip}:${port}`);
          console.log('   缓存有效期:', CACHE_DURATION / 1000, '秒');
          return apiServerConfig;
        }
      }
    } catch (error) {
      console.warn('⚠️ 无法从后端获取配置，使用默认值:', error);
    }

    // 默认配置（生产环境通常通过 Nginx 代理，使用相对路径）
    const defaultIp = import.meta.env.PROD
      ? window.location.hostname
      : '127.0.0.1';
    apiServerConfig = {
      ip: defaultIp,
      port: 8000,
    };
    lastFetchTime = now;
    console.log(
      '📌 使用默认 API 服务器配置:',
      `${apiServerConfig.ip}:${apiServerConfig.port}`,
    );
    return apiServerConfig;
  })();

  try {
    const config = await configFetchPromise;
    return config;
  } finally {
    configFetchPromise = null;
  }
}

/**
 * 强制刷新配置缓存
 * 当 FastAPI 配置文件变化时调用此方法
 */
export async function refreshApiConfig(): Promise<void> {
  console.log('🔄 强制刷新 API 配置...');
  await getApiServerConfig(true);
}

/**
 * 构建 API 端点 URL
 * @param endpoint API 端点路径（如 '/api/production/data'）
 * @param forceRefresh 是否强制刷新配置
 * @returns 完整的 URL
 */
export async function buildApiUrl(
  endpoint: string,
  forceRefresh = false,
): Promise<string> {
  const baseUrl = await getApiServerUrl(forceRefresh);
  return `${baseUrl}${endpoint}`;
}

/**
 * 获取数据库配置信息
 * @param forceRefresh 是否强制刷新配置
 */
export async function getDatabaseConfig(
  forceRefresh = false,
): Promise<{ ip: string; port: number } | null> {
  try {
    const response = await fetch('/api/server-info', {
      cache: forceRefresh ? 'no-store' : 'default',
    });
    if (response.ok) {
      const result = await response.json();
      if (result.code === 0 && result.data?.database) {
        return result.data.database;
      }
    }
  } catch (error) {
    console.error('获取数据库配置失败:', error);
  }
  return null;
}

/**
 * 获取产线映射配置
 * @param forceRefresh 是否强制刷新配置
 */
export async function getLineMapping(
  forceRefresh = false,
): Promise<Record<string, string>> {
  try {
    const response = await fetch('/api/server-info', {
      cache: forceRefresh ? 'no-store' : 'default',
    });
    if (response.ok) {
      const result = await response.json();
      if (result.code === 0 && result.data?.line_to_sub_table_mapping) {
        return result.data.line_to_sub_table_mapping;
      }
    }
  } catch (error) {
    console.error('获取产线映射失败:', error);
  }
  return {};
}

/**
 * 检查是否为本地地址
 */
export function isLocalAddress(ip: string): boolean {
  return (
    ip === 'localhost' ||
    ip === '127.0.0.1' ||
    ip === '0.0.0.0' ||
    ip.startsWith('192.168.') ||
    ip.startsWith('10.')
  );
}

/**
 * 获取客户端的实际 IP 地址（用于访问本地服务器）
 */
export function getClientAccessibleUrl(ip: string, port: number): string {
  const normalizedIp = normalizeIpAddress(ip);

  // 如果是本地地址，直接使用
  if (isLocalAddress(normalizedIp)) {
    return `http://${normalizedIp}:${port}`;
  }

  // 远程地址，使用原始 IP
  return `http://${normalizedIp}:${port}`;
}

// 导出单例实例，方便直接使用
export const apiConfig = {
  getServerUrl: getApiServerUrl,
  getServerConfig: getApiServerConfig,
  buildUrl: buildApiUrl,
  refresh: refreshApiConfig,
  getDatabaseConfig,
  getLineMapping,
  isLocalAddress,
  getClientAccessibleUrl,
};
