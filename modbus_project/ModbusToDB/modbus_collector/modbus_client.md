# modbus_client.py 功能说明

## 文件定位
Modbus TCP 客户端模块，管理 Modbus 设备连接和数据读取。

## 核心功能

### 1. 连接池管理（ModbusConnectionPool）
- **单例模式**：全局唯一的连接池实例
- **连接复用**：避免每次采集都创建新连接，提高性能
- **异步安全**：使用 `asyncio.Lock` 保护连接池操作
- **健康检查**：每次复用前做快速连接测试（0.5 秒超时）
- **错误淘汰**：近期错误 >= 3 次且 < 60 秒的连接强制重建
- **TCP Keepalive**：配置操作系统级 Keepalive，防止防火墙/网络设备断开空闲连接

### 2. 连接生命周期
- `get_connection(ip, port, timeout)`: 获取或创建连接
- `release_connection(ip, port, client, should_close)`: 释放连接
- `_safe_close()`: 在线程池中执行同步 close，避免阻塞事件循环
- `_auto_cleanup()`: 自动清理空闲超过 300 秒的连接

### 3. 数据读取
- `read_modbus_device()`: 读取单个 Modbus 设备的所有寄存器
- 支持按寄存器地址批量读取
- 自动处理不同数据类型的寄存器跨度
- 字符串类型支持中文编码自动检测（GBK/UTF-8/ASCII）

### 4. 连接统计
- 打印连接池操作日志：创建、复用、健康检查失败、关闭
- 记录错误次数和错误时间，用于连接淘汰决策

## 主要类
- `ModbusConnectionPool`: 连接池管理器（单例）

## 依赖
- pymodbus.client.AsyncModbusTcpClient
- asyncio, socket, threading, collections
