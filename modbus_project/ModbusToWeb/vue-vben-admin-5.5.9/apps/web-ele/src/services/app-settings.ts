/**
 * 应用配置服务
 * 从后端获取 API 服务器地址等配置
 */

export interface AppSettings {
  api_server: {
    ip: string;
    port: number;
    base_url: string;
  };
  database: {
    ip: string;
    port: number;
  };
}

// 缓存配置
let cachedSettings: AppSettings | null = null;

/**
 * 从后端获取应用配置
 * 会自动缓存，避免重复请求
 */
export async function fetchAppSettings(): Promise<AppSettings> {
  if (cachedSettings) {
    return cachedSettings;
  }

  try {
    // 首先尝试从 FastAPI 获取动态服务器信息
    const serverResponse = await fetch('/api/server-info');
    if (serverResponse.ok) {
      const serverResult = await serverResponse.json();
      if (serverResult.code === 0 && serverResult.data?.api_server) {
        const server = serverResult.data.api_server;
        const database = serverResult.data.database;
        cachedSettings = {
          api_server: {
            ip: server.ip,
            port: server.port,
            base_url: `http://${server.ip}:${server.port}`,
          },
          database: {
            ip: database?.ip ?? '',
            port: database?.port ?? 0,
          },
        };
        console.log(
          '动态获取到 FastAPI 服务器地址:',
          cachedSettings.api_server.base_url,
        );
        return cachedSettings;
      }
    }

    // 如果动态获取失败，尝试从静态配置获取
    const response = await fetch('/api/config/app-settings');
    const result = await response.json();

    if (result.code === 0 && result.data) {
      cachedSettings = result.data;
      return result.data;
    }

    throw new Error(result.message || '获取配置失败');
  } catch (error) {
    console.error('获取应用配置失败:', error);
    // 返回默认配置
    const fallbackHost = window.location.hostname || '';
    const fallbackPort = window.location.port
      ? Number(window.location.port)
      : window.location.protocol === 'https:'
        ? 443
        : 80;
    return {
      api_server: {
        ip: fallbackHost,
        port: fallbackPort,
        base_url: window.location.origin,
      },
      database: {
        ip: '',
        port: 0,
      },
    };
  }
}

/**
 * 获取 API 基础地址
 */
export async function getApiBaseUrl(): Promise<string> {
  const settings = await fetchAppSettings();
  return settings.api_server.base_url;
}

/**
 * 同步获取缓存的 API 基础地址
 * 如果还没有缓存，返回默认值
 */
export function getApiBaseUrlSync(): string {
  if (cachedSettings) {
    return cachedSettings.api_server.base_url;
  }
  // 返回空字符串，使用相对路径（通过 proxy）
  return '';
}

/**
 * 清除缓存的配置
 */
export function clearSettingsCache(): void {
  cachedSettings = null;
}

/**
 * 初始化应用配置
 * 在应用启动时调用
 */
export async function initAppSettings(): Promise<void> {
  await fetchAppSettings();
}
