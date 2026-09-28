# test_regressions.py 功能说明

## 文件定位
回归测试模块，包含依赖桩、模拟对象和测试用例，用于验证采集器核心逻辑的正确性。

## 核心功能

### 1. 依赖桩安装（install_dependency_stubs）
- 创建 `taos`、`taos.connection`、`pymodbus`、`pymodbus.client` 等模块的桩（stub）
- `taos.connect`: 默认抛出 AssertionError，提示应由测试补丁
- `TaosConnection`: 同上
- `AsyncModbusTcpClient`: 提供最小实现（`connected = False`）
- 避免在 CI/测试环境中必须安装真实数据库驱动

### 2. 模块清理（clear_project_modules）
- 清除 `modbus_collector` 和 `modbus_config_tool` 前缀的所有已导入模块
- 确保每次测试使用最新代码

### 3. 新鲜导入（fresh_import）
- 组合 `clear_project_modules()` + `install_dependency_stubs()` + `importlib.import_module()`
- 用于在测试中动态导入被测模块

### 4. 配置构建（build_config）
- 快速构建标准测试配置字典
- 包含数据库配置（127.0.0.1:6030）和一个默认设备（127.0.0.1:502）
- 支持自定义寄存器列表

### 5. 模拟对象类

#### 5.1 DummyGlobalDeduplicationManager
- `restore_device_state()`: 记录恢复调用参数
- `get_metrics()`: 返回空指标字典

#### 5.2 DummyDeduplicationManager
- `restore_register_state()`: 记录恢复调用参数
- `get_metrics()`: 返回空指标字典

#### 5.3 DummyBatchNumberGenerator
- `restore_device_state()`: 返回 True
- `update_external_register_value()`: 空操作

#### 5.4 DummyAccumulationManager
- `update_external_register_value()`: 空操作

#### 5.5 FakeMonitor
- 模拟 `PrometheusMonitor` 的全部方法
- 记录所有调用历史：
  - `update_active_devices_calls`
  - `update_devices_online_calls`
  - `save_calls`: save_all_metrics_to_db 调用次数
  - `stop_calls`: stop 调用次数
  - `history_calls`: update_metrics_history 参数记录
  - `cycle_count`: increment_cycles 计数

#### 5.6 FakeTableMerger
- `update_config()`: 记录配置更新调用
- `stop()`: 标记停止状态
- `run_continuous_merge()`: 异步空循环

### 6. 测试用例（unittest.TestCase 子类）
包含对以下功能的回归验证：
- 配置加载与旧格式转换
- 设备轮询逻辑
- 数据处理流水线（去重、累加、运算）
- 数据库写入逻辑
- 热加载状态更新
- 表合并器配置更新
- 错误处理路径

## 主要函数/类
- `install_dependency_stubs()`: 安装依赖桩
- `fresh_import(module_name)`: 新鲜导入模块
- `build_config(registers)`: 构建测试配置
- `FakeMonitor`: Prometheus 监控模拟类
- `FakeTableMerger`: 表合并器模拟类

## 依赖
- asyncio, importlib, json, sys, types, unittest
- pathlib
