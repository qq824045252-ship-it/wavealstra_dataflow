# config_watcher.py 功能说明

## 文件定位
配置文件监测和热加载模块，使用 `watchdog` 库监测配置文件变化，实现不停机配置更新。

## 核心功能

### 1. 配置重载状态管理（ConfigReloadStatus）
- 单例模式，线程安全
- 状态流转：`normal` → `reloading` → `success`/`error`
- 显示文本生成：包含时间戳的状态提示

### 2. 文件系统监测（ConfigFileHandler）
- 基于 `watchdog.events.FileSystemEventHandler`
- 处理 `modified`、`moved`、`created` 事件
- **防抖处理**：避免短时间内多次触发（默认 1 秒）
- **保存保护**：外部保存后 3 秒内跳过重载，防止自触发
- **延迟重载**：在线程池中延迟 0.5 秒执行，确保文件写入完成

### 3. 配置监测器（ConfigWatcher）
- 启动/停止监测（非阻塞 join，默认 2 秒超时）
- 自动检测 `watchdog` 库是否安装
- 支持通过环境变量 `MODBUS_COLLECTOR_WATCHDOG=0` 禁用

### 4. 便捷函数
- `get_reload_status_text()`: 获取当前状态文本
- `get_reload_status()`: 获取状态管理器实例
- `is_watchdog_available()`: 检查 watchdog 是否可用
- `set_external_save_time()`: 外部设置保存时间戳

## 依赖
- watchdog（可选，未安装时降级为无热加载）
- json
- threading

## 异常处理
- 定义了 `CONFIG_RELOAD_EXCEPTIONS` 和 `WATCHER_START_EXCEPTIONS`，捕获常见异常避免崩溃
