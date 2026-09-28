# database.py 功能说明

## 文件定位
TDengine 数据库客户端模块，提供线程安全的数据库连接管理和数据写入功能。

## 核心功能

### 1. TDengine 客户端（TDengineClient）
- **线程安全**：使用 `threading.RLock` 保护所有数据库操作
- **自动重连**：连接断开时自动尝试重连（指数退避）
- **健康检查**：定期执行 `SELECT 1` 检测连接存活
- **SQL 重试**：执行失败时自动重试
- **缓存管理**：缓存已创建的子表和模板，重连后自动清理

### 2. 数据写入
- `write_to_tdengine_sync()`: 同步写入数据点
- `write_to_tdengine()`: 异步写入（历史版本兼容）
- `batch_insert()`: 批量插入优化
- `query_latest_batch_info()`: 查询最新批号信息

### 3. 表结构管理
- `generate_template_id()`: 根据寄存器列表生成模板 ID
- `get_field_mapping()`: 获取字段映射关系
- `create_super_table()`: 创建超级表
- `create_sub_table()`: 创建子表
- `ensure_table_exists()`: 确保表存在

### 4. 数据库事件通知
- 支持设置数据库事件回调函数
- 用于向 GUI 通知数据库状态变化

### 5. Prometheus 指标集成
- 尝试导入 `prometheus_client`，未安装时自动降级
- 数据库插入成功/失败计数

## 主要类/函数
- `TDengineClient`: 数据库客户端主类
- `set_database_event_callback()`: 设置事件回调
- `TDENGINE_EXCEPTIONS`: 数据库异常元组，用于统一捕获

## 依赖
- taos
- prometheus_client（可选）
- hashlib, threading, collections
