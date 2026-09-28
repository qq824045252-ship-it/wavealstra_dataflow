# FastAPI 前端配置说明

## 概述

前端项目现在可以从 FastAPI 配置文件动态获取 API 服务器地址,支持动态更新和本地地址处理。

## 核心特性

### ✅ 动态配置更新

- **自动缓存**: 配置缓存 60 秒,减少重复请求
- **强制刷新**: 支持手动刷新配置,立即生效
- **并发控制**: 防止重复请求,优化性能

### ✅ 本地地址支持

- 支持 `127.0.0.1`、`localhost`、`0.0.0.0`
- 支持局域网地址 (`192.168.*.*`, `10.*.*.*`)
- 自动规范化 IP 地址

### ✅ 智能降级

- 无法获取配置时使用默认值
- 详细的日志输出,便于调试

## 修改内容

### 1. 新增配置文件 `src/api/config.ts`

该文件提供以下功能:

#### 核心函数

| 函数 | 说明 | 参数 |
| --- | --- | --- |
| `getApiServerUrl(forceRefresh)` | 获取 API 服务器完整 URL | `forceRefresh`: 是否强制刷新 |
| `getApiServerConfig(forceRefresh)` | 获取 API 服务器配置对象 | `forceRefresh`: 是否强制刷新 |
| `buildApiUrl(endpoint, forceRefresh)` | 构建完整的 API 端点 URL | `endpoint`: 端点路径 |
| `refreshApiConfig()` | 强制刷新配置缓存 | - |
| `getDatabaseConfig(forceRefresh)` | 获取数据库配置 | `forceRefresh`: 是否强制刷新 |
| `getLineMapping(forceRefresh)` | 获取产线映射配置 | `forceRefresh`: 是否强制刷新 |
| `isLocalAddress(ip)` | 检查是否为本地地址 | `ip`: IP 地址 |
| `getClientAccessibleUrl(ip, port)` | 获取客户端可访问的 URL | `ip`, `port` |

#### 配置缓存机制

```typescript
// 缓存时长: 60 秒
const CACHE_DURATION = 60000;

// 有缓存且未过期,直接返回
if (缓存存在 && 未过期 && 不强制刷新) {
  return 缓存的配置;
}

// 否则从后端获取最新配置
```

#### IP 地址处理

```typescript
// 规范化 IP 地址
function normalizeIpAddress(ip: string): string {
  // 本地地址保持不变
  if (ip === 'localhost' || ip === '127.0.0.1' || ip === '0.0.0.0') {
    return ip;
  }
  return ip; // 其他地址直接使用
}
```

### 2. 更新 `src/api/production.ts`

所有 API 调用都使用 `buildApiUrl()` 动态构建 URL:

**修改前:**

```typescript
const response = await fetch('http://192.0.2.50:8000/api/production/data');
```

**修改后:**

```typescript
const apiUrl = await buildApiUrl('/api/production/data');
const response = await fetch(apiUrl);
```

### 3. API 端点列表

所有 FastAPI 端点现在使用动态配置:

| 端点                     | 说明                 | 状态 |
| ------------------------ | -------------------- | ---- |
| `/api/server-info`       | 获取服务器配置信息   | ✅   |
| `/api/production/data`   | 获取生产线数据       | ✅   |
| `/api/production/tables` | 获取生产线子表列表   | ✅   |
| `/api/db/status`         | 获取数据库状态       | ✅   |
| `/api/metrics/system`    | 获取系统监控指标     | ✅   |
| `/api/metrics/modbus`    | 获取 Modbus 监控指标 | ✅   |
| `/api/alerts/query`      | 查询告警列表         | ✅   |
| `/api/alerts`            | 创建告警             | ✅   |
| `/api/alerts/{id}`       | 删除告警             | ✅   |
| `/api/alerts/{id}/read`  | 标记告警为已读       | ✅   |
| `/api/alerts/batch`      | 批量删除告警         | ✅   |

## FastAPI 配置文件

配置文件位置: `Fastapi/db_query_config.json`

```json
{
  "api_server": {
    "ip": "192.0.2.34",
    "port": 8000
  },
  "database": {
    "ip": "192.0.2.147",
    "port": 6030
  },
  "line_to_sub_table_mapping": {
    "CP3#": "cp3",
    "CP5-1#": "cp5_1",
    "CP5-2#": "cp5_2",
    "CP5-3#": "cp5_3",
    "PBP#": "",
    "SSP1#": "ssp1",
    "SSP2#": "ssp2",
    "THF#": ""
  }
}
```

## 使用方法

### 1. 在组件中使用配置

```typescript
import { apiConfig } from '@/api';

// 获取 API 服务器地址
const serverUrl = await apiConfig.getServerUrl();
console.log('API 服务器:', serverUrl);
// 输出: http://192.0.2.34:8000 或 http://127.0.0.1:8000

// 获取数据库配置
const dbConfig = await apiConfig.getDatabaseConfig();
console.log('数据库:', dbConfig);
// 输出: { ip: '192.0.2.147', port: 6030 }

// 获取产线映射
const lineMapping = await apiConfig.getLineMapping();
console.log('产线映射:', lineMapping);
```

### 2. 创建新的 API 调用

```typescript
import { buildApiUrl } from '@/api/config';

export async function myNewApiFunction() {
  const apiUrl = await buildApiUrl('/api/my/new-endpoint');
  const response = await fetch(apiUrl);
  return await response.json();
}
```

### 3. 强制刷新配置

当 FastAPI 配置文件变化时,可以强制刷新:

```typescript
import { apiConfig } from '@/api';

// 方法 1: 刷新所有配置
await apiConfig.refresh();

// 方法 2: 在获取时强制刷新
const serverUrl = await apiConfig.getServerUrl(true); // 强制刷新
const apiUrl = await buildApiUrl('/api/production/data', true); // 强制刷新
```

### 4. 检查本地地址

```typescript
import { apiConfig } from '@/api';

const config = await apiConfig.getServerConfig();
if (apiConfig.isLocalAddress(config.ip)) {
  console.log('使用本地服务器');
} else {
  console.log('使用远程服务器');
}
```

## 动态更新说明

### ✅ 会自动跟随变化的场景

1. **配置缓存过期后** (60 秒后)
   - 下次 API 调用会自动获取最新配置
   - 无需手动干预

2. **强制刷新配置**

   ```typescript
   await apiConfig.refresh();
   ```

3. **强制刷新单个请求**
   ```typescript
   const data = await getProductionData('cp3', 100);
   // 下次调用会使用最新配置
   await apiConfig.refresh();
   const data2 = await getProductionData('cp3', 100);
   ```

### ❌ 不会自动更新的场景

1. **配置缓存期内** (60 秒内)
   - 使用缓存的配置
   - 需要强制刷新才能获取最新配置

2. **已初始化的请求客户端**
   - `requestClient` 实例在创建时固定了 baseURL
   - 需要刷新页面或重新创建实例

## 本地地址 (127.0.0.1) 支持

### ✅ 支持的本地地址格式

| 地址          | 说明         | 示例                       |
| ------------- | ------------ | -------------------------- |
| `127.0.0.1`   | 本地回环地址 | `http://127.0.0.1:8000`    |
| `localhost`   | 本地主机名   | `http://localhost:8000`    |
| `0.0.0.0`     | 监听所有接口 | `http://0.0.0.0:8000`      |
| `192.168.x.x` | 局域网地址   | `http://192.0.2.34:8000` |
| `10.x.x.x`    | 局域网地址   | `http://192.0.2.1:8000`     |

### 使用本地地址的配置示例

```json
{
  "api_server": {
    "ip": "127.0.0.1",
    "port": 8000
  }
}
```

前端会自动使用 `http://127.0.0.1:8000` 进行访问。

## 开发环境配置

### Vite 代理配置

在 `vite.config.mts` 中添加代理:

```typescript
export default defineConfig({
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000', // 或实际的 API 地址
        changeOrigin: true,
      },
    },
  },
});
```

### 环境变量

创建 `.env.development`:

```bash
# API 服务器地址 (开发环境代理)
VITE_API_URL=/api

# 或者直接指定完整地址
# VITE_API_URL=http://127.0.0.1:8000/api
```

## 生产环境部署

### 配置获取流程

1. **首次加载**: 前端请求 `/api/server-info` 获取配置
2. **缓存配置**: 配置缓存 60 秒
3. **自动更新**: 缓存过期后自动获取最新配置
4. **降级处理**: 获取失败时使用默认值 `192.0.2.34:8000`

### Nginx 配置示例

```nginx
server {
    listen 80;
    server_name your-domain.com;

    # 前端静态文件
    location / {
        root /var/www/web-ele;
        try_files $uri $uri/ /index.html;
    }

    # FastAPI 代理
    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

## 调试技巧

### 查看配置日志

打开浏览器控制台,可以看到详细的配置获取日志:

```
🔄 正在从后端获取 API 服务器配置...
✅ 成功获取 API 服务器配置: 192.0.2.34:8000
   缓存有效期: 60 秒
```

### 强制刷新配置

在控制台执行:

```javascript
import { apiConfig } from '@/api';
await apiConfig.refresh();
```

### 查看当前配置

```javascript
const config = await apiConfig.getServerConfig();
console.log('当前配置:', config);
```

## 常见问题

### Q1: 修改 FastAPI 配置文件后,前端没有立即生效?

**A**: 配置缓存 60 秒,可以:

- 等待 60 秒后自动刷新
- 或调用 `await apiConfig.refresh()` 强制刷新
- 或刷新页面重新加载

### Q2: 使用 `127.0.0.1` 无法访问?

**A**: 确保:

- FastAPI 服务器正在运行
- 监听的地址包含 `127.0.0.1`
- 防火墙允许本地访问

### Q3: 开发环境和生产环境如何使用不同的配置?

**A**:

- 开发环境: 使用 Vite 代理
- 生产环境: 使用 Nginx 代理
- FastAPI 配置文件保持一致

### Q4: 如何禁用缓存?

**A**: 修改 `config.ts` 中的缓存时长:

```typescript
const CACHE_DURATION = 0; // 禁用缓存
```

## 优势总结

1. **集中管理**: 所有 API 地址在一个地方配置
2. **动态更新**: 修改配置后自动或手动刷新生效
3. **本地支持**: 完美支持 `127.0.0.1` 和 `localhost`
4. **智能缓存**: 减少重复请求,提升性能
5. **类型安全**: TypeScript 类型定义
6. **错误处理**: 优雅的降级机制
7. **易于调试**: 详细的日志输出
