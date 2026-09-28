# 生产环境部署说明

## 概述

本文档说明如何将 `web-ele` 项目从测试环境部署到生产环境，重点解决 API 地址配置问题。

## 环境配置变更

### 1. 开发环境配置 (.env.development)

开发环境保留了原有的硬编码 IP 地址配置，用于本地开发：

```bash
# 接口地址
VITE_GLOB_API_URL=/api
# API 代理目标地址（开发环境 Vite 代理使用）
VITE_API_PROXY_TARGET=http://192.0.2.120:8000
# API 基础地址（作为备用，生产环境可使用）
VITE_API_BASE_URL=http://192.0.2.120:8000
```

**说明**：

- 开发时使用 `pnpm dev:ele` 启动
- Vite 会自动将 `/api` 请求代理到 `http://192.0.2.120:8000`
- 不需要修改代码中的 API 调用

### 2. 生产环境配置 (.env.production)

生产环境使用相对路径，由 Nginx 代理到 FastAPI 后端：

```bash
# 接口地址
# 生产环境使用相对路径，由 Nginx 代理到 FastAPI 后端
VITE_GLOB_API_URL=/api
# 或者如果需要直接指定后端地址，取消下面的注释并修改为实际地址
# VITE_API_BASE_URL=http://your-backend-server:8000
```

**说明**：

- 生产环境默认使用相对路径 `/api`
- Nginx 配置会将 `/api/*` 代理到实际的 FastAPI 服务器
- 如需直接指定后端地址（不推荐），可取消注释 `VITE_API_BASE_URL`

## 代码变更说明

### 1. Vite 配置 (vite.config.mts)

**变更前**：

```typescript
target: 'http://192.0.2.120:8000';
```

**变更后**：

```typescript
target: process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000';
```

**好处**：

- 从环境变量读取代理目标
- 不同环境可以使用不同的后端地址
- 降级默认值为本地地址，更安全

### 2. API 配置 (src/config/api.config.ts)

**变更前**：

```typescript
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://192.0.2.120:8000';
```

**变更后**：

```typescript
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.PROD ? '/api' : 'http://127.0.0.1:8000');
```

**好处**：

- 生产环境默认使用相对路径 `/api`
- 开发环境默认使用 `http://127.0.0.1:8000`
- 支持通过环境变量覆盖

### 3. 动态配置 (src/api/config.ts)

**变更前**：

```typescript
apiServerConfig = {
  ip: '192.0.2.120',
  port: 8000,
};
```

**变更后**：

```typescript
const defaultIp = import.meta.env.PROD ? window.location.hostname : '127.0.0.1';
apiServerConfig = {
  ip: defaultIp,
  port: 8000,
};
```

**好处**：

- 生产环境自动使用当前域名（支持部署到任意域名）
- 开发环境默认使用本地地址
- 通过 `/api/server-info` 动态获取实际配置

### 4. 报表导出组件 (src/views/analytics/statistics-export/index.vue)

**变更内容**：

- 导入 `buildApiUrl` 函数
- 替换所有硬编码的 `http://192.0.2.120:8000` 为动态获取的 URL
- 更新错误提示信息，移除硬编码 IP

**变更前**：

```typescript
fetch('http://192.0.2.120:8000/api/reports/export', {
  // ...
});
```

**变更后**：

```typescript
import { buildApiUrl } from '@/api/config';

const apiUrl = await buildApiUrl('/api/reports/export');
fetch(apiUrl, {
  // ...
});
```

## 部署步骤

### 开发环境运行

```bash
# 进入项目目录
cd WebServer/vue-vben-admin-5.5.9/apps/web-ele

# 安装依赖（首次运行）
pnpm install

# 启动开发服务器
pnpm dev:ele

# 访问 http://localhost:5777
```

### 生产环境构建

```bash
# 构建生产版本
pnpm build:ele

# 构建产物在 dist 目录
```

### Nginx 配置示例

创建 Nginx 配置文件（如 `/etc/nginx/sites-available/web-ele`）：

```nginx
server {
    listen 80;
    server_name your-domain.com;  # 修改为实际域名

    # 前端静态文件
    location / {
        root /var/www/web-ele/dist;  # 修改为实际路径
        try_files $uri $uri/ /index.html;
    }

    # FastAPI 代理
    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;  # 修改为实际 FastAPI 地址
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket 支持
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

**启用配置**：

```bash
# 创建符号链接
sudo ln -s /etc/nginx/sites-available/web-ele /etc/nginx/sites-enabled/

# 测试配置
sudo nginx -t

# 重载 Nginx
sudo systemctl reload nginx
```

### 部署到服务器

```bash
# 1. 在本地构建
pnpm build:ele

# 2. 上传 dist 目录到服务器
scp -r dist/* user@server:/var/www/web-ele/dist/

# 3. 确保 FastAPI 后端正在运行
# 在服务器上启动 FastAPI
cd /path/to/Fastapi
python run_fastapi.py

# 4. 配置 Nginx（见上方）

# 5. 访问网站
# http://your-domain.com
```

## FastAPI 配置

确保 FastAPI 的 `db_query_config.json` 配置正确：

```json
{
  "api_server": {
    "ip": "127.0.0.1", // 或实际 IP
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

**说明**：

- 前端会通过 `/api/server-info` 动态获取此配置
- 如果前端和后端在同一服务器，建议使用 `127.0.0.1`
- 修改配置后，前端会在 60 秒后自动刷新，或调用 `apiConfig.refresh()` 强制刷新

## 验证部署

### 1. 检查前端

访问前端页面，打开浏览器控制台：

```
✅ 成功获取 API 服务器配置: 127.0.0.1:8000
   缓存有效期: 60 秒
```

### 2. 检查 API 连接

在统计报表导出页面，点击"检测"按钮：

- 应显示"后端在线"（绿色）
- API 端点信息应显示实际的服务器地址

### 3. 测试功能

- 查看生产数据页面
- 导出报表功能
- 系统监控指标

## 常见问题

### Q1: 生产环境无法连接 API？

**检查清单**：

1. Nginx 配置是否正确（`/api/` 代理到 FastAPI）
2. FastAPI 服务是否正在运行
3. 防火墙是否允许访问
4. 浏览器控制台是否有错误信息

### Q2: 如何修改后端地址？

**方法 1：修改 Nginx 代理**（推荐）

```nginx
location /api/ {
    proxy_pass http://new-backend-server:8000/api/;
    # ... 其他配置
}
```

**方法 2：修改环境变量**

```bash
# .env.production
VITE_API_BASE_URL=http://new-backend-server:8000
```

然后重新构建。

**方法 3：修改 FastAPI 配置**

```json
{
  "api_server": {
    "ip": "new-backend-server",
    "port": 8000
  }
}
```

### Q3: 开发环境和生产环境如何切换？

不需要修改代码，只需：

```bash
# 开发环境
pnpm dev:ele    # 使用 .env.development

# 生产环境
pnpm build:ele  # 使用 .env.production
```

### Q4: 如何在不同服务器部署？

只需修改对应环境的配置文件：

1. **开发环境**：`.env.development` - 本地测试服务器
2. **测试环境**：`.env.staging`（需创建）- 测试服务器
3. **生产环境**：`.env.production` - 生产服务器

每个环境使用不同的后端地址，构建时自动选择对应配置。

## 安全建议

1. **不要在代码中硬编码敏感信息**（IP 地址、密码等）
2. **使用环境变量管理配置**
3. **生产环境使用 Nginx 代理**，避免直接暴露后端地址
4. **定期更新依赖**，修复安全漏洞
5. **启用 HTTPS**（使用 Let's Encrypt 免费证书）

## 总结

通过以上变更：

✅ **开发环境**：保持原有配置，使用硬编码 IP 进行本地开发 ✅ **生产环境**：使用相对路径，通过 Nginx 代理到实际后端 ✅ **动态配置**：支持从后端获取配置，60秒自动刷新✅ **环境隔离**：不同环境使用不同的配置文件✅ **易于部署**：无需修改代码即可部署到不同环境

如需进一步优化或遇到问题，请参考：

- [API配置说明.md](./API配置说明.md)
- Vite 官方文档：https://vitejs.dev/
- Nginx 官方文档：https://nginx.org/en/docs/
