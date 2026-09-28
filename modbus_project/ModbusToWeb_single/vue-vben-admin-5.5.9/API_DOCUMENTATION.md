# Vue Vben Admin Web API 文档

> 工业生产线监控管理平台 API 文档版本: 1.0.0更新日期: 2026-03-05

---

## 目录

1. [概述](#概述)
2. [认证 API](#认证-api)
3. [用户 API](#用户-api)
4. [菜单 API](#菜单-api)
5. [生产数据 API](#生产数据-api)
6. [系统监控 API](#系统监控-api)
7. [告警中心 API](#告警中心-api)
8. [配置管理](#配置管理)
9. [数据类型定义](#数据类型定义)
10. [产线类型说明](#产线类型说明)

---

## 概述

### 基础信息

| 项目         | 说明                          |
| ------------ | ----------------------------- |
| 前端框架     | Vue 3 + Vben Admin            |
| HTTP 客户端  | `@vben/request` RequestClient |
| 认证方式     | Bearer Token                  |
| API 配置端点 | `/api/server-info`            |

### 请求配置

```typescript
// 请求头
{
  "Authorization": "Bearer {accessToken}",
  "Accept-Language": "zh-CN"
}
```

### 响应格式

```typescript
{
  "code": 0,        // 0 表示成功
  "data": {},       // 响应数据
  "message": ""     // 提示信息
}
```

---

## 认证 API

### 1. 用户登录

**接口**: `POST /auth/login`

**请求参数**:

| 参数     | 类型   | 必填 | 说明   |
| -------- | ------ | ---- | ------ |
| username | string | 是   | 用户名 |
| password | string | 是   | 密码   |

**响应数据**:

```typescript
{
  "accessToken": "string"  // JWT 访问令牌
}
```

---

### 2. 刷新访问令牌

**接口**: `POST /auth/refresh`

**说明**: 使用 Refresh Token 获取新的 Access Token

**响应数据**:

```typescript
{
  "data": "string",  // 新的 accessToken
  "status": 200
}
```

---

### 3. 退出登录

**接口**: `POST /auth/logout`

**说明**: 清除用户登录状态

---

### 4. 获取用户权限码

**接口**: `GET /auth/codes`

**响应数据**: `string[]` - 权限码数组

---

## 用户 API

### 获取用户信息

**接口**: `GET /user/info`

**响应数据**:

```typescript
interface UserInfo {
  userId: string;
  username: string;
  realName: string;
  avatar: string;
  roles: string[];
  // ... 其他字段
}
```

---

## 菜单 API

### 获取用户所有菜单

**接口**: `GET /menu/all`

**响应数据**: `RouteRecordStringComponent[]`

---

## 生产数据 API

### 1. 获取生产线数据

**接口**: `GET /api/production/data`

**请求参数**:

| 参数      | 类型   | 必填 | 说明                               |
| --------- | ------ | ---- | ---------------------------------- |
| sub_table | string | 否   | 子表名称，如 `cp5_1`, `pbp`, `thf` |
| limit     | number | 否   | 返回数据条数限制                   |

**响应数据**: `ProductionData[]`

```typescript
interface ProductionData {
  ts: string; // 时间戳
  batch_id?: string; // 批次ID
  mbxh?: string; // 模板序号
  bzb?: number; // 包装重量
  bzzl?: number; // 包装总量
  bzzl_cumulative?: number; // 包装总量累计
  '合计重量(kg)'?: number; // 合计重量
  lzs?: number; // 粒子数
  hj_cumulative?: number; // 合计累计（PBP专用）
  bztzl?: number; // 包装重量总量（THF专用）
  lot?: string; // 料号
  silo?: string; // 筒仓
  pj?: string; // 批号
  // ... 其他字段
}
```

---

### 2. 获取生产线表格列表

**接口**: `GET /api/production/tables`

**响应数据**:

```typescript
interface ProductionTablesResponse {
  super_table: string;
  sub_tables: ProductionTable[];
  total_count: number;
}

interface ProductionTable {
  sub_table: string; // 子表名
  super_table: string; // 父表名
  limit: number; // 默认查询条数
  visible_columns: string[]; // 可见列
}
```

---

### 3. 获取数据库状态

**接口**: `GET /api/db/status`

**响应数据**:

```typescript
interface DatabaseStatusResponse {
  database_connected: boolean;
  database: string; // 数据库名
  host: string; // 主机地址
  tables: Array<{
    table: string; // 表名
    count: number; // 记录数
    last_timestamp: string; // 最后更新时间
    has_data: boolean; // 是否有数据
  }>;
}
```

---

## 系统监控 API

### 1. 获取系统监控指标

**接口**: `GET /api/metrics/system`

**响应数据**:

```typescript
{
  cpu: {
    percent: number; // CPU 使用率
    count: number; // CPU 核心数
  }
  memory: {
    total: number; // 总内存 (MB)
    used: number; // 已用内存 (MB)
    percent: number; // 使用率
  }
  disk: {
    total: number; // 总磁盘 (GB)
    used: number; // 已用磁盘 (GB)
    percent: number; // 使用率
  }
  network: {
    bytes_sent: number; // 发送字节数
    bytes_recv: number; // 接收字节数
  }
}
```

---

### 2. 获取 Modbus 监控指标

**接口**: `GET /api/metrics/modbus`

**响应数据**:

```typescript
{
  connections: Array<{
    device: string; // 设备名
    status: string; // 连接状态
    last_seen: string; // 最后通信时间
  }>;
  total_devices: number;
  active_devices: number;
}
```

---

## 告警中心 API

### 1. 查询告警列表

**接口**: `POST /api/alerts/query`

**请求参数**:

| 参数            | 类型    | 必填 | 说明                  |
| --------------- | ------- | ---- | --------------------- |
| start_date      | string  | 否   | 开始日期 (YYYY-MM-DD) |
| end_date        | string  | 否   | 结束日期 (YYYY-MM-DD) |
| production_line | string  | 否   | 产线名称              |
| alert_type      | string  | 否   | 告警类型              |
| is_read         | boolean | 否   | 是否已读              |
| limit           | number  | 否   | 每页条数              |
| offset          | number  | 否   | 偏移量                |

**响应数据**:

```typescript
interface AlertQueryResponse {
  success: boolean;
  total: number; // 总记录数
  data: Alert[]; // 告警列表
  page: number; // 当前页
  pageSize: number; // 每页大小
}

interface Alert {
  id: string; // 告警ID
  timestamp: string; // 告警时间
  productionLine: string; // 产线名称
  type: string; // 告警类型
  title: string; // 告警标题
  message: string; // 告警内容
  fieldName: string; // 字段名
  fieldValue: any; // 字段值
  thresholdConfig?: any; // 阈值配置
  isRead: boolean; // 是否已读
  date: string; // 日期
}
```

---

### 2. 创建告警

**接口**: `POST /api/alerts`

**请求参数**:

| 参数             | 类型   | 必填 | 说明     |
| ---------------- | ------ | ---- | -------- |
| production_line  | string | 是   | 产线名称 |
| alert_type       | string | 是   | 告警类型 |
| title            | string | 是   | 告警标题 |
| message          | string | 是   | 告警内容 |
| field_name       | string | 是   | 字段名   |
| field_value      | any    | 是   | 字段值   |
| threshold_config | object | 否   | 阈值配置 |

**响应数据**:

```typescript
{
  success: boolean;
  alert_id: string;
  message: string;
}
```

---

### 3. 删除告警

**接口**: `DELETE /api/alerts/{alertId}`

**路径参数**:

| 参数    | 类型   | 说明   |
| ------- | ------ | ------ |
| alertId | string | 告警ID |

**响应数据**:

```typescript
{
  success: boolean;
  message: string;
}
```

---

### 4. 标记告警为已读

**接口**: `PUT /api/alerts/{alertId}/read`

**路径参数**:

| 参数    | 类型   | 说明   |
| ------- | ------ | ------ |
| alertId | string | 告警ID |

**响应数据**:

```typescript
{
  success: boolean;
  message: string;
}
```

---

### 5. 批量删除告警

**接口**: `DELETE /api/alerts/batch`

**请求体**: `string[]` - 告警ID数组

**响应数据**:

```typescript
{
  success: boolean;
  message: string;
}
```

---

## 配置管理

### 获取服务器信息

**接口**: `GET /api/server-info`

**响应数据**:

```typescript
{
  code: 0;
  data: {
    api_server: {
      ip: string;          // API服务器IP
      port: number;        // API服务器端口
    };
    database: {
      ip: string;          // 数据库IP
      port: number;        // 数据库端口
    };
    line_to_sub_table_mapping: {
      [lineName: string]: string;  // 产线到子表的映射
    };
    server: {
      base_url: string;    // 服务器基础URL
    };
  };
}
```

---

## 数据类型定义

### 产线状态

```typescript
interface LineStatus {
  name: string; // 产线名称
  status: 'running' | 'warning' | 'down';
  statusLabel: string; // 状态标签
  uptime: number; // 运行时间
  output: number; // 产量
  batchNumber?: string; // 批号
  serialNumber?: string; // 序号
  lotNo?: string; // LOT NO.
  specNumber?: string; // 规格号(PBP)
  testValue1?: number; // 测试值1(THF)
  testValue2?: number; // 测试值2(THF)
  testValue3?: number; // 测试值3(THF)
  testValue4?: number; // 测试值4(THF)
  hasAlert?: boolean; // 是否有告警
}
```

### 状态说明

| 状态值  | 标签   | 说明               |
| ------- | ------ | ------------------ |
| running | 生产中 | 数据更新在5分钟内  |
| warning | 告警   | 数据更新在5-15分钟 |
| down    | 待机   | 数据更新超过15分钟 |

---

## 产线类型说明

### 太空包产线

| 产线名称 | 子表名 | 说明        |
| -------- | ------ | ----------- |
| CP5-1#   | cp5_1  | 太空包产线1 |
| CP5-2#   | cp5_2  | 太空包产线2 |
| CP5-3#   | cp5_3  | 太空包产线3 |
| CP3#     | cp3    | 太空包产线4 |
| SSP1#    | ssp1   | 太空包产线5 |
| SSP2#    | ssp2   | 太空包产线6 |

**特有字段**:

- `合计重量(kg)`: 当前批次合计重量
- `累计重量`: 累计重量
- `bzzl_cumulative`: 包装总量累计

---

### 纸袋产线 (PBP)

| 产线名称 | 子表名           | 说明     |
| -------- | ---------------- | -------- |
| PBP      | pbp / pbp_merged | 纸袋产线 |

**特有字段**:

- `hj_cumulative`: 合计累计
- `合计质量(kg)`: 合计质量
- `specNumber`: 规格号

---

### 灌冲产线 (THF)

| 产线名称 | 子表名 | 说明     |
| -------- | ------ | -------- |
| THF      | thf    | 灌冲产线 |

**特有字段**:

- `bztzl`: 包装重量总量
- `testValue1` ~ `testValue4`: 包装机测试值1#-4#
- `bzjcsz1` ~ `bzjcsz4`: 包装机测试值(中文别名)

---

## 前端 API 函数汇总

### 导入方式

```typescript
// 认证 API
import {
  loginApi,
  logoutApi,
  refreshTokenApi,
  getAccessCodesApi,
} from '#/api/core';

// 生产数据 API
import {
  getProductionData,
  getProductionTables,
  getDatabaseStatus,
  getSystemMetrics,
  getModbusMetrics,
  getLineStatus,
  getAllLineStatus,
  queryAlerts,
  createAlert,
  deleteAlert,
  markAlertAsRead,
  deleteAlertsInBatch,
} from '#/api/production';

// 配置管理
import { getApiServerUrl, buildApiUrl, getDatabaseConfig } from '#/api/config';
```

---

## 文件位置

| 文件         | 路径                           |
| ------------ | ------------------------------ |
| 认证 API     | `src/api/core/auth.ts`         |
| 用户 API     | `src/api/core/user.ts`         |
| 菜单 API     | `src/api/core/menu.ts`         |
| 生产数据 API | `src/api/production.ts`        |
| 请求配置     | `src/api/request.ts`           |
| API 配置     | `src/api/config.ts`            |
| 告警服务     | `src/services/alertMonitor.ts` |
| 应用配置     | `src/services/app-settings.ts` |

---

## 更新日志

| 版本  | 日期       | 说明                        |
| ----- | ---------- | --------------------------- |
| 1.0.0 | 2026-03-05 | 初始版本，整理所有 API 接口 |

---

_文档生成工具: Claude Code_ _项目: Vue Vben Admin 工业生产线监控系统_
