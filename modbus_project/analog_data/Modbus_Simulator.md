# Modbus_Simulator.py 详细文档

## 1. 文件概述

`Modbus_Simulator.py` 是 **Modbus TCP 模拟器** 的**图形用户界面（GUI）入口**，使用 **PyQt6** 构建。它继承自 `modbus_simulator_core.py` 中的无头核心引擎 `ModbusSimulatorCore`，在核心逻辑之上添加了：

- 完整的产线和寄存器配置编辑界面
- 服务器启动/停止控制
- 实时日志显示和 Toast 通知
- JSON/XML 配置的保存、加载、导入、导出
- 配置文件 watchdog 热加载（GUI 层独立实现）
- 系统托盘图标和最小化到托盘
- 自动禁用失败产线、启动超时检测等高级功能

该文件可以直接作为桌面应用程序运行：

```bash
uv run python analog_data/Modbus_Simulator.py
```

也可以通过 PyInstaller 打包为独立可执行文件（见 `CLAUDE.md` 中的打包说明）。

---

## 2. 导入依赖

### 2.1 标准库

```python
import sys
import json
import re
import xml.etree.ElementTree as ET
import shutil
import asyncio
import struct
import random
import contextvars
import logging
import signal
import os
import threading
from datetime import datetime
import time
from pathlib import Path
```

### 2.2 可选第三方库

```python
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False
```

- 与核心引擎相同，`watchdog` 可选安装，未安装时热加载功能不可用。

### 2.3 路径工具函数

```python
def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    else:
        return Path(__file__).parent

def get_data_dir():
    if getattr(sys, "frozen", False):
        app_dir = get_app_dir()
        data_dir = app_dir / "_internal" / "analog_data"
        if data_dir.exists():
            return data_dir
        data_dir = app_dir / "analog_data"
        if data_dir.exists():
            return data_dir
        return app_dir
    else:
        return Path(__file__).parent

def get_config_path(filename: str = "modbus_config.json") -> Path:
    if getattr(sys, "frozen", False):
        app_dir = get_app_dir()
        config_path = app_dir / filename
        if config_path.exists():
            return config_path
        return get_data_dir() / filename
    else:
        return Path(__file__).parent / filename
```

**设计意图：**

- `get_app_dir()`：获取 EXE/脚本所在目录。
- `get_data_dir()`：兼容 PyInstaller 打包后的 `_internal/analog_data` 数据目录结构。
- `get_config_path()`：优先从 EXE 同级目录读取配置文件，回退到数据目录。

### 2.4 PyQt6

```python
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QLabel, QLineEdit, QSpinBox, QComboBox, QPushButton,
    QTableWidget, QTableWidgetItem, QTextEdit, QDoubleSpinBox,
    QHeaderView, QMessageBox, QSplitter, QFormLayout, QDialog,
    QDialogButtonBox, QCheckBox, QFileDialog, QTextBrowser,
    QSystemTrayIcon, QMenu,
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QThread, QObject,
    QPropertyAnimation, QEasingCurve, QPoint,
)
from PyQt6.QtGui import QFont, QColor, QAction, QIcon, QPixmap, QPainter, QBrush
```

### 2.5 pymodbus

```python
try:
    from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
    from pymodbus.server import StartAsyncTcpServer
    from pymodbus import ModbusDeviceIdentification
    try:
        from pymodbus import __version__ as pymodbus_version
    except ImportError:
        pymodbus_version = "2.0.0"
    PYMODBUS_AVAILABLE = True
except ImportError as e:
    print(f"警告: pymodbus 导入失败: {e}")
    ModbusDeviceContext = None
    ModbusSequentialDataBlock = None
    ModbusServerContext = None
    StartAsyncTcpServer = None
    ModbusDeviceIdentification = None
    pymodbus_version = "unknown"
    PYMODBUS_AVAILABLE = False
```

- GUI 启动时如果 pymodbus 未安装，会打印警告但程序仍可启动（部分功能不可用）。

### 2.6 本地模型与核心

```python
from models import DataType, UpdateMode, RegisterConfig, ProductionLine
from modbus_simulator_core import ModbusSimulatorCore as _CoreSimulator
```

---

## 3. Toast 通知系统

### 3.1 `ToastNotification` — 单条 Toast

```python
class ToastNotification(QWidget):
    closed = pyqtSignal()

    def __init__(self, parent, message: str, severity: str = "INFO", duration: int = 4000):
```

**功能：**

- 右下角非阻塞通知弹窗。
- 支持四种严重级别：
  - `INFO`：蓝色，ℹ️
  - `WARNING`：橙色，⚠️
  - `ERROR`：红色，❌
  - `CRITICAL`：深红色，🔴
- 自动关闭（默认 4 秒），也可手动点击 × 关闭。
- 使用 `Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint` 保持置顶。
- 半透明背景和圆角边框。

**方法：**

- `show_toast()`：显示并启动自动关闭定时器。
- `close_toast()`：停止定时器、发射 `closed` 信号、关闭并删除自身。

### 3.2 `ToastManager` — Toast 管理器

```python
class ToastManager:
    MAX_TOASTS = 10

    def __init__(self, parent_window):
        self.parent = parent_window
        self.toasts: List[ToastNotification] = []
        self.spacing = 10
        self.margin = 20
```

**功能：**

- 管理多个 Toast 的堆叠显示。
- 最多同时显示 10 个 Toast（Fix 19），超过时移除最旧的。
- 当 Toast 关闭时，重新计算所有剩余 Toast 的位置，保持右下角整齐堆叠。
- `_reposition_toasts()`：根据父窗口几何形状，从右下角向上排列。

---

## 4. `SwitchButton` — 自定义滑动开关

```python
class SwitchButton(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, parent=None, checked=False):
        super().__init__(parent)
        self._checked = checked
        self._track_radius = 10
        self._thumb_radius = 8
        self.setFixedSize(44, 22)
```

**功能：**

- 产线列表中"启用"列使用的自定义开关控件。
- 尺寸 44×22 像素，圆角轨道，白色滑块。
- 开启状态轨道为绿色 `#4CAF50`，关闭状态为灰色 `#CCCCCC`。
- 点击任意位置切换状态，发射 `toggled(bool)` 信号。
- 完全使用 `QPainter` 自绘，不依赖外部图片资源。

**方法：**

- `isChecked()` / `setChecked(checked)`：获取/设置状态。
- `mousePressEvent(event)`：处理点击切换。
- `paintEvent(event)`：绘制轨道和滑块。

---

## 5. `ServerSignals` — Qt 信号类

```python
class ServerSignals(QObject):
    log_message = pyqtSignal(str)
    server_status = pyqtSignal(str, bool)  # line_name, is_running
    disable_line = pyqtSignal(str, str)    # line_name, reason
    config_file_changed = pyqtSignal()
```

**信号说明：**

| 信号 | 参数 | 用途 |
|------|------|------|
| `log_message` | `str` | 服务器线程中的日志消息传递到 GUI 主线程 |
| `server_status` | `str, bool` | 通知 GUI 某条产线的服务器状态变化 |
| `disable_line` | `str, str` | 通知 GUI 某条产线因错误需要禁用 |
| `config_file_changed` | 无 | 通知 GUI 配置文件在外部发生变化 |

---

## 6. `ModbusSimulatorCore` — GUI 特化核心类

```python
class ModbusSimulatorCore(_CoreSimulator):
    def __init__(self, config_path: str = "modbus_config.json"):
        super().__init__(config_path)
        self.signals = ServerSignals()
```

**说明：**

- 继承自 `modbus_simulator_core.py` 的 `_CoreSimulator`。
- 只做了最小扩展：将父类的 `_CoreSignals` 替换为 `ServerSignals`。
- 所有 Modbus 业务逻辑（服务器启动、寄存器更新、配置重载等）完全复用父类实现。

### 6.1 生命周期钩子覆盖

```python
def _on_starting(self):
    self.signals.log_message.emit("正在启动服务器...")

def _on_started(self):
    production_lines = self.production_lines
    self.signals.log_message.emit(f"✅ 配置已加载，共 {len(production_lines)} 条产线")
    for name in production_lines:
        line = production_lines[name]
        self.signals.server_status.emit(name, True)
        self.signals.log_message.emit(f"🟢 启动 Modbus 服务器: {name} - {line.ip}:{line.port}")

def _on_no_servers(self):
    self.signals.log_message.emit("⚠️ 没有启用的产线")

def _on_stopped(self):
    pass
```

**说明：**

- `_on_starting`：服务器启动前发送日志。
- `_on_started`：配置加载完成后，发送总产线数和每条产线的启动状态。
- `_on_no_servers`：无启用产线时发送警告。
- `_on_stopped`：此处为空实现，GUI 通过 `server_thread.finished` 信号处理停止后逻辑。

### 6.2 `setup_logging()` — GUI 日志桥接

```python
def setup_logging(self):
    class GuiLogHandler(logging.Handler):
        def __init__(self, signals):
            super().__init__()
            self.signals = signals

        def emit(self, record):
            try:
                if record.levelno < logging.WARNING:
                    return
                message = self.format(record)
                self.signals.log_message.emit(message)
            except Exception:
                pass

    handler = GuiLogHandler(self.signals)
    handler.setLevel(logging.WARNING)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s"))
    self.logger.addHandler(handler)
    self.logger.setLevel(logging.WARNING)
```

**功能：**

- 创建自定义 `logging.Handler`。
- 只转发 `WARNING` 及以上级别日志到 GUI。
- 通过 `pyqtSignal` 安全地从服务器线程传递到 GUI 主线程。

### 6.3 `StderrToLogger` — 标准错误重定向

```python
class StderrToLogger:
    def __init__(self, logger, current_line_ctx):
        self.logger = logger
        self.current_line_ctx = current_line_ctx

    def write(self, message):
        if message and message.strip():
            line = None
            try:
                line = self.current_line_ctx.get()
            except Exception:
                line = None
            prefix = f"[{line}] " if line else ""
            self.logger.error(f"{prefix}{message.strip()}")

    def flush(self):
        pass
```

**功能：**

- 将 `sys.stderr` 重定向到日志系统。
- 自动附加当前产线上下文前缀，便于定位错误来源。
- 最终在 `setup_logging()` 中执行 `sys.stderr = StderrToLogger(...)`。

---

## 7. 配置对话框

### 7.1 `RegisterConfigDialog` — 寄存器配置对话框

```python
class RegisterConfigDialog(QDialog):
    def __init__(self, parent=None, config: RegisterConfig = None):
        super().__init__(parent)
        self.config = config or RegisterConfig("", 40001, DataType.INT16)
        self.init_ui()
```

**界面字段：**

| 控件 | 对应字段 | 说明 |
|------|----------|------|
| `name_edit` (QLineEdit) | `name` | 寄存器名称 |
| `address_spin` (QSpinBox, 0-65535) | `address` | Modbus 地址 |
| `type_combo` (QComboBox) | `data_type` | 数据类型下拉框，枚举所有 `DataType` |
| `length_spin` (QSpinBox, 1-100) | `length` | 长度 |
| `min_spin` (QDoubleSpinBox) | `min_value` | 最小值 |
| `max_spin` (QDoubleSpinBox) | `max_value` | 最大值 |
| `initial_edit` (QLineEdit) | `initial_value` | 初始值 |
| `update_mode_combo` (QComboBox) | `update_mode` | 更新模式 |
| `custom_refresh_check` (QCheckBox) | — | 是否自定义刷新时间 |
| `refresh_rate_spin` (QDoubleSpinBox, 0.1-9999.99) | `refresh_rate` | 自定义刷新时间（秒） |
| `string_options_edit` (QTextEdit) | `string_options` | 字符串选项，每行一个 |
| `desc_edit` (QLineEdit) | `description` | 描述 |

**关键逻辑：**

- `on_type_changed(data_type_str)`：根据数据类型启用/禁用相关控件：
  - `STRING`：启用 `length_spin`，显示 `string_options_edit`
  - `BOOL`：禁用 `min_spin` 和 `max_spin`
  - 其他数值类型：禁用 `length_spin`（保留为 1），启用 `min_spin`/`max_spin`
- `on_custom_refresh_toggled(checked)`：根据复选框启用/禁用刷新时间输入。
- `get_config()`：收集所有控件值，构造新的 `RegisterConfig` 对象返回。`__post_init__` 会自动执行校验。

### 7.2 `ProductionLineDialog` — 产线配置对话框

```python
class ProductionLineDialog(QDialog):
    def __init__(self, parent=None, line: ProductionLine = None):
        super().__init__(parent)
        self.line = line or ProductionLine("", "127.0.0.1", 5020)
        self.parent_window = parent
        self.init_ui()
```

**界面字段：**

| 控件 | 对应字段 | 说明 |
|------|----------|------|
| `name_edit` (QLineEdit) | `name` | 产线名称 |
| `ip_edit` (QLineEdit) | `ip` | IP 地址 |
| `port_spin` (QSpinBox, 1-65535) | `port` | 端口号 |
| `slave_spin` (QSpinBox, 1-247) | `slave_id` | 从站 ID |
| `refresh_rate_spin` (QDoubleSpinBox, 0.1-9999.99) | `refresh_rate` | 数据刷新率 |

**关键逻辑：**

- `validate_and_accept()`：确认前验证 IP 格式。
  - 调用父窗口的 `is_valid_ip()` 方法进行正则校验。
  - 如果 IP 无效，弹出 `QMessageBox.warning`。
- `get_line()`：构造新的 `ProductionLine`，保留原有 `registers` 列表。

---

## 8. `ServerThread` — 服务器控制线程

```python
class ServerThread(QThread):
    def __init__(self, core: ModbusSimulatorCore):
        super().__init__()
        self.core = core
        self.loop = None
```

**设计意图：**

- GUI 主线程不能阻塞运行 asyncio 事件循环，因此将服务器运行放到独立 QThread 中。
- 在该线程中创建新的事件循环，并调用 `core.start_all_servers()`。

### 8.1 `run()` — 线程主函数

```python
def run(self):
    try:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.core.setup_logging()
        self.loop.run_until_complete(self.core.start_all_servers())
    except Exception as e:
        import traceback
        error_msg = f"ServerThread 异常: {e}\n{traceback.format_exc()}"
        print(error_msg)
        try:
            self.core.signals.log_message.emit(f"❌ 线程启动失败: {e}")
        except Exception:
            pass
        return

    if self.core.running and self.core.servers:
        async def monitor_servers():
            while self.core.running and self.core.servers:
                all_done = all(task.done() for task in self.core.servers.values())
                if all_done:
                    self.core.running = False
                    self.loop.stop()
                    break
                await asyncio.sleep(0.5)

        self.loop.create_task(monitor_servers())
        try:
            self.loop.run_forever()
        except asyncio.CancelledError:
            pass

    # 关闭前取消并等待所有挂起任务
    try:
        pending = asyncio.all_tasks(loop=self.loop)
        if pending:
            for t in pending:
                try:
                    t.cancel()
                except Exception:
                    pass
            done, pending = self.loop.run_until_complete(asyncio.wait(pending, timeout=5))
            if pending:
                for t in pending:
                    try:
                        t.cancel()
                    except Exception:
                        pass
                self.loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    except Exception:
        pass
    finally:
        try:
            self.loop.close()
        except Exception:
            pass
```

**流程：**

1. 创建并设置新的事件循环。
2. 设置日志桥接。
3. 运行 `start_all_servers()`。
4. 如果服务器正常启动，创建监控任务：当所有 server task 完成时停止事件循环。
5. `run_forever()` 保持线程运行。
6. 线程结束前，取消并等待所有挂起的 asyncio 任务，避免 Python 关于 "Task was destroyed but it is pending" 的警告。
7. 关闭事件循环。

### 8.2 `stop_server()` — 停止服务器

```python
def stop_server(self):
    if self.loop and self.core.running:
        try:
            future = asyncio.run_coroutine_threadsafe(self.core.stop(), self.loop)
            try:
                future.result(timeout=5)
            except Exception:
                try:
                    self.core.logger.warning("stop 未能在超时内完成")
                except Exception:
                    pass
        except Exception:
            pass
```

- 使用 `asyncio.run_coroutine_threadsafe()` 从 GUI 线程安全地向服务器线程投递 `core.stop()` 协程。
- 等待最多 5 秒完成。

---

## 9. `ModbusConfigGUI` — 主窗口

这是整个 GUI 的核心类，继承 `QMainWindow`，包含所有界面元素和业务逻辑。

### 9.1 `__init__` 初始化

```python
def __init__(self):
    super().__init__()
    self.production_lines: Dict[str, ProductionLine] = {}
    self.current_line: Optional[str] = None
    self.server_core = None
    self.server_thread = None
    self.server_status: Dict[str, bool] = {}
```

**状态字段：**

| 字段 | 类型 | 说明 |
|------|------|------|
| `production_lines` | `Dict[str, ProductionLine]` | 内存中的产线配置 |
| `current_line` | `Optional[str]` | 当前选中的产线名称 |
| `server_core` | `ModbusSimulatorCore` | 当前运行的核心实例 |
| `server_thread` | `ServerThread` | 当前运行的服务器线程 |
| `server_status` | `Dict[str, bool]` | 各产线服务器运行状态 |

**去重和防抖动字段：**

```python
self._recent_messages: Dict[str, float] = {}
self._dedupe_window: float = 300.0  # 消息去重窗口（秒）
self._last_auto_save_toast: float = 0.0
self._auto_save_toast_interval: float = 3.0
self._last_save_time: float = 0.0
self._save_debounce_interval: float = 1.0
```

**通知控制：**

```python
self.show_notifications: bool = False  # 默认静默模式
self.toast_manager = ToastManager(self)
```

**启动超时检测：**

```python
self._startup_timeout_timer: Optional[QTimer] = None
self._server_start_time: float = 0.0
self._last_server_message_time: float = 0.0
self._startup_timeout_seconds: float = 10.0
self._expected_lines: List[str] = []
```

**配置文件监测：**

```python
self._config_watcher_observer = None
self._config_watcher_path = None
self._config_watcher_signals = ServerSignals()
self._config_watcher_signals.config_file_changed.connect(self._on_config_file_changed)
self._config_watcher_last_modified = 0
self._config_watcher_lock = threading.Lock()
```

**内存清理定时器：**

```python
self._cleanup_timer = QTimer()
self._cleanup_timer.timeout.connect(self._cleanup_recent_messages)
self._cleanup_timer.start(60000)  # 每分钟清理一次
```

- Fix 10：防止 `_recent_messages` 无限增长导致内存泄漏。

### 9.2 `is_valid_ip()` — IP 格式验证

```python
def is_valid_ip(self, ip: str) -> bool:
    pattern = r"^((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
    return re.match(pattern, ip) is not None
```

- 标准 IPv4 正则校验。
- 被 `ProductionLineDialog.validate_and_accept()` 调用。

### 9.3 `init_ui()` — 主界面布局

主窗口尺寸：`1400×900`。

**左侧面板包含：**

1. **配置文件选择**
   - `config_combo`：配置文件下拉框，显示当前目录所有 JSON 文件。
   - `refresh_config_btn`：刷新按钮。

2. **产线配置组**
   - 产线名称、IP 地址、端口、从站 ID、数据刷新率输入。
   - 添加/编辑/删除产线按钮。

3. **产线列表表格**
   - 列：启用开关、名称、IP 地址、端口、刷新率、状态。
   - 点击某行可选中该产线，右侧显示其寄存器。

4. **服务器控制组**
   - 启动服务器 / 停止服务器按钮。
   - 服务器状态标签。

**右侧面板包含：**

1. **当前产线标签**
2. **寄存器管理按钮**（添加/编辑/删除）
3. **寄存器表格**
   - 列：名称、地址、类型、范围、初始值、选项、更新模式、刷新时间、描述。
4. **配置操作按钮**
   - 新建配置、保存配置、快速保存。
5. **系统日志显示**
   - `QTextBrowser`，最大高度 250，只读。

**状态栏：**

- 左侧显示常规状态消息。
- 右侧永久显示 `watchdog_status_label`（眼睛图标 + 配置监测状态）。

**定时器：**

```python
self.update_timer = QTimer()
self.update_timer.timeout.connect(self.update_display)
self.update_timer.start(1000)  # 每秒刷新界面
```

### 9.4 `start_server()` — 启动服务器

```python
def start_server(self):
    self._recent_messages.clear()

    if not self.production_lines:
        QMessageBox.warning(self, "警告", "请先配置和保存产线")
        return

    enabled_lines = [name for name, line in self.production_lines.items() if line.enabled]
    if not enabled_lines:
        QMessageBox.warning(self, "警告", "没有启用的产线")
        return

    selected_config = self.config_combo.currentData()
    if selected_config and Path(selected_config).exists():
        config_path = Path(selected_config)
        self.log(f"📄 使用配置文件: {config_path.name}")
    else:
        config_path = get_config_path("modbus_config.json")
        self.log(f"⚠️ 使用默认配置文件: {config_path.name}")

    self.server_core = ModbusSimulatorCore(config_path=str(config_path))
    self.server_core.signals.log_message.connect(self.on_server_log)
    self.server_core.signals.server_status.connect(self.on_server_status)
    self.server_core.signals.disable_line.connect(self.on_disable_line)

    self.server_thread = ServerThread(self.server_core)
    self.server_thread.finished.connect(self.on_server_finished)
    self.server_thread.start()

    self.start_server_btn.setEnabled(False)
    self.stop_server_btn.setEnabled(True)
    self.statusBar().showMessage("服务器正在启动...")
    self.log("🔄 服务器启动中...")

    # 启动超时检测
    self._server_start_time = time.time()
    self._last_server_message_time = time.time()
    self._expected_lines = enabled_lines.copy()
    self._startup_timeout_timer = QTimer()
    self._startup_timeout_timer.timeout.connect(self._check_startup_timeout)
    self._startup_timeout_timer.start(1000)
```

**关键步骤：**

1. 清空消息去重缓存。
2. 检查是否有产线和启用产线。
3. 确定配置文件路径（优先下拉框选择，否则默认）。
4. 创建 `ModbusSimulatorCore` 并连接信号。
5. 创建 `ServerThread` 并启动。
6. 更新按钮状态，启动超时检测定时器。

### 9.5 `_check_startup_timeout()` — 启动超时检测

```python
def _check_startup_timeout(self):
    now = time.time()
    time_since_start = now - self._server_start_time

    pending_lines = [ln for ln in self._expected_lines if not self.server_status.get(ln, False)]
    if not pending_lines:
        self._stop_startup_timeout_timer()
        return

    if time_since_start >= self._startup_timeout_seconds:
        self._stop_startup_timeout_timer()
        failed_lines = ", ".join(pending_lines)
        self.log(f"❌ 服务器启动超时：以下产线未能在 {self._startup_timeout_seconds} 秒内启动: {failed_lines}")
        QMessageBox.warning(self, "启动超时", f"以下产线未能在 {int(self._startup_timeout_seconds)} 秒内启动...")
```

- 每秒检查一次预期产线是否都已报告启动成功。
- 如果 10 秒内仍有未启动的产线，弹出警告对话框。

### 9.6 `stop_server()` — 停止服务器

```python
def stop_server(self):
    self._stop_startup_timeout_timer()
    if self.server_thread:
        self.server_thread.stop_server()
        if not self.server_thread.wait(5000):
            self.log("⚠️ 停止服务器超时，后台线程仍在清理，请稍后重试")
            self.statusBar().showMessage("服务器停止超时，正在等待后台清理")
            return
    if self.server_thread and self.server_thread.isFinished():
        self.server_core = None
    self.on_server_finished()
```

- 停止超时检测。
- 调用 `ServerThread.stop_server()`。
- 等待线程结束（最多 5 秒）。
- 清理引用并调用 `on_server_finished()` 更新 UI。

### 9.7 `on_server_log()` — 服务器日志处理

这是 GUI 中最复杂的函数之一，负责接收服务器线程的日志消息、解析、去重、格式化、显示和触发 Toast。

```python
def on_server_log(self, message):
    self._last_server_message_time = time.time()

    try:
        dedupe_key, html, severity, short = self._format_server_message(message)

        now = time.time()
        last_shown = self._recent_messages.get(dedupe_key)
        if last_shown and (now - last_shown) < self._dedupe_window:
            return

        self._recent_messages[dedupe_key] = now
        cutoff = now - (self._dedupe_window * 2)

        # 自动禁用逻辑
        should_disable = False
        line_to_disable = None
        if severity == "ERROR" and ("绑定失败" in short or "Failed to bind" in short or "bind" in short.lower()):
            line_name = dedupe_key.split("|", 1)[0]
            if not line_name or line_name == "None":
                # 尝试从消息中提取 IP:PORT 匹配产线
                m_addr = re.search(r"(\d{1,3}(?:\.\d{1,3}){3}):(\d+)", short)
                if m_addr:
                    ip, port = m_addr.group(1), m_addr.group(2)
                    for pname, pline in self.production_lines.items():
                        if pline.ip == ip and str(pline.port) == str(port):
                            line_name = pname
                            # 重新生成带产线名的消息和 HTML
                            ...
            if line_name and line_name in self.production_lines:
                should_disable = True
                line_to_disable = line_name

        if should_disable and line_to_disable:
            self.on_disable_line(line_to_disable, short)

        # 清理过期缓存
        for k, t in list(self._recent_messages.items()):
            if t < cutoff:
                del self._recent_messages[k]

        # 显示日志
        self._append_log_html(html)

        # Toast 通知
        if severity in ("ERROR", "CRITICAL") and self.show_notifications:
            self.toast_manager.show_toast(short, severity, duration=5000)
        elif severity == "WARNING" and self.show_notifications:
            self.toast_manager.show_toast(short, severity, duration=3000)
    except Exception:
        self.log(message)
```

**核心能力：**

1. **消息格式化**：解析级别、产线名、IP:PORT，生成富文本 HTML。
2. **去重**：相同消息 300 秒内只显示一次。
3. **自动禁用**：检测到绑定失败错误时，自动禁用对应产线。
4. **IP:PORT 回推产线名**：如果错误消息中没有产线名，通过配置匹配找回。
5. **Toast 通知**：重要错误弹出非阻塞通知（仅在 `show_notifications=True` 时）。

### 9.8 `_format_server_message()` — 消息格式化

```python
def _format_server_message(self, message: str):
    severity = "INFO"
    if "ERROR" in message or "❌" in message or "Failed" in message:
        severity = "ERROR"
    elif "WARNING" in message or "Warn" in message or "⚠" in message:
        severity = "WARNING"
    elif "CRITICAL" in message:
        severity = "CRITICAL"
```

- 识别日志级别。
- 使用正则提取 `[Line]` 前缀和 `(IP, PORT)`。
- 生成包含时间、产线徽章、图标、彩色背景的 HTML。
- 绑定失败消息调用 `_format_bind_failed_message()` 统一格式化。

### 9.9 `on_server_status()` — 状态更新

```python
def on_server_status(self, line_name, is_running):
    if line_name == "all":
        for name, line in self.production_lines.items():
            if line.enabled:
                self.server_status[name] = is_running
        self.update_server_status_display()
        return
    self.server_status[line_name] = is_running
    self.update_server_status_display()
```

- 处理单条产线状态或批量状态（`line_name == "all"`）。
- 调用 `update_server_status_display()` 刷新标签和表格。

### 9.10 `on_disable_line()` — 自动禁用产线

```python
def on_disable_line(self, line_name, reason):
    if line_name in self.production_lines:
        pline = self.production_lines[line_name]
        pline.enabled = False
        pline.auto_disabled = True
        self.server_status[line_name] = False
        self.update_server_status_display()
        self.update_lines_table()

        if self.server_thread and self.server_core and self.server_core.running:
            try:
                asyncio.run_coroutine_threadsafe(
                    self.server_core.stop_single_server(line_name),
                    self.server_thread.loop,
                )
            except Exception as e:
                logging.getLogger("ModbusGUI").warning(f"停止产线 {line_name} 服务器任务时出错: {e}")

        QTimer.singleShot(300, lambda: self._maybe_stop_server_if_all_disabled())
```

- 将产线标记为禁用，`auto_disabled = True`。
- 更新 UI。
- 异步停止该产线的服务器任务。
- 延迟检查是否所有产线都已禁用，如果是则自动停止整个服务器。

### 9.11 `update_server_status_display()`

```python
def update_server_status_display(self):
    running_count = sum(1 for status in self.server_status.values() if status)
    total_count = len(self.server_status)

    if running_count == 0:
        self.server_status_label.setText("服务器状态: 未运行")
        self.server_status_label.setStyleSheet("font-weight: bold; color: #666;")
    elif running_count == total_count:
        self.server_status_label.setText(f"服务器状态: 全部运行中 ({running_count}/{total_count})")
        self.server_status_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
    else:
        self.server_status_label.setText(f"服务器状态: 部分运行 ({running_count}/{total_count})")
        self.server_status_label.setStyleSheet("font-weight: bold; color: #FF9800;")
```

- 根据运行中产线数量和总数显示不同颜色和文案。

### 9.12 产线增删改

#### `add_production_line()`

- 读取左侧表单字段，校验名称非空且不重复，校验 IP 格式。
- 创建 `ProductionLine` 并加入 `production_lines`。
- 清空产线名称输入框，刷新表格。

#### `edit_production_line()`

- 获取当前选中行对应的产线名称。
- 弹出 `ProductionLineDialog`。
- 如果修改了名称，处理字典 key 迁移和 `current_line` 更新。

#### `remove_production_line()`

- 获取当前选中行，弹出确认对话框。
- 从字典中删除，清理 `current_line` 和 `server_status`。

### 9.13 寄存器增删改

#### `add_register()`

- 检查是否已选中产线。
- 弹出 `RegisterConfigDialog`。
- 检查地址冲突（同一产线内地址不能重复）。
- 添加寄存器并刷新表格。

#### `edit_register()`

- 类似 `add_register()`，但排除自身检查地址冲突。

#### `remove_register()`

- 获取当前选中行，弹出确认对话框，删除并刷新。

### 9.14 `update_lines_table()`

```python
def update_lines_table(self):
    self.lines_table.setRowCount(len(self.production_lines))
    for i, (name, line) in enumerate(self.production_lines.items()):
        switch = SwitchButton(checked=line.enabled)
        switch.setProperty("line_name", name)
        switch.toggled.connect(lambda checked, ln=name: self.on_switch_toggled(ln, checked))

        container = QWidget()
        layout = QHBoxLayout(container)
        layout.addWidget(switch)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(0, 0, 0, 0)
        self.lines_table.setCellWidget(i, 0, container)

        self.lines_table.setItem(i, 1, QTableWidgetItem(name))
        self.lines_table.setItem(i, 2, QTableWidgetItem(line.ip))
        self.lines_table.setItem(i, 3, QTableWidgetItem(str(line.port)))
        self.lines_table.setItem(i, 4, QTableWidgetItem(f"{line.refresh_rate}秒"))

        status = self.server_status.get(name, False)
        status_icon = "✅" if status else "❌"
        if not line.enabled and getattr(line, "auto_disabled", False):
            status_text = f"{status_icon} 未运行（自动禁用，未保存）"
            status_item.setForeground(Qt.GlobalColor.darkYellow)
            status_item.setToolTip("自动禁用：由运行时错误触发，未保存到配置。")
        else:
            status_text = f"{status_icon} 运行中" if status else f"{status_icon} 未运行"
            status_item.setForeground(Qt.GlobalColor.green if status else Qt.GlobalColor.red)
        self.lines_table.setItem(i, 5, status_item)
```

- 为每条产线创建一行。
- 第一列放置自定义 `SwitchButton` 控制启用状态。
- 最后一列根据运行状态和自动禁用状态显示不同颜色和提示。

### 9.15 `on_switch_toggled()` — 启用开关切换

```python
def on_switch_toggled(self, line_name: str, is_enabled: bool):
    if line_name in self.production_lines:
        pl = self.production_lines[line_name]
        pl.enabled = is_enabled
        if is_enabled and getattr(pl, "auto_disabled", False):
            pl.auto_disabled = False
            self.log(f"🔄 产线 '{line_name}' 已被手动启用（清除自动禁用标记）")

        if self.server_thread and self.server_core and self.server_core.running:
            line = self.production_lines[line_name]
            if is_enabled:
                asyncio.run_coroutine_threadsafe(
                    self.server_core.start_single_server(line),
                    self.server_thread.loop,
                )
            else:
                asyncio.run_coroutine_threadsafe(
                    self.server_core.stop_single_server(line_name),
                    self.server_thread.loop,
                )
                QTimer.singleShot(300, lambda: self._maybe_stop_server_if_all_disabled())
```

- 手动启用时清除 `auto_disabled` 标记。
- 如果服务器正在运行，动态启动或停止该产线。

### 9.16 `update_registers_table()`

- 显示当前产线的所有寄存器。
- 根据数据类型显示不同的"范围"列：
  - `STRING`：显示 `长度: N`
  - `BOOL`：显示 `True/False`
  - 其他：显示 `min~max`
- 刷新时间列显示 `"N秒"` 或 `"全局"`。

### 9.17 `log()`

- 在日志区域追加带时间戳的普通文本消息。
- 自动滚动到底部。

---

## 10. 配置管理

### 10.1 `save_config_as_xml()` / `backup_xml_config()`

- 将当前配置保存为 XML 格式。
- 自动备份到 `xml_backups/` 目录，保留最近 10 份。
- 注意：当前 GUI 主要使用 JSON，XML 功能保留用于兼容/导出。

### 10.2 `new_config()` — 新建配置

- 清空所有产线和寄存器。
- 弹出确认对话框防止误操作。

### 10.3 `refresh_config_files()` — 刷新配置文件列表

```python
def refresh_config_files(self):
    self.config_combo.blockSignals(True)
    self.config_combo.clear()
    self.config_combo.addItem("未选择")

    selected_path = None
    try:
        app_dir = get_app_dir()
        if not any(app_dir.glob("*.json")):
            app_dir = get_data_dir()
        json_files = sorted(app_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)

        for json_file in json_files:
            self.config_combo.addItem(json_file.name, str(json_file))

        if len(json_files) > 0:
            self.log(f"📂 发现 {len(json_files)} 个配置文件")
            self.config_combo.setCurrentIndex(1)
            selected_path = self.config_combo.currentData()
        else:
            self.log("📂 未发现配置文件")
    except Exception as e:
        self.log(f"❌ 扫描配置文件失败: {e}")
    finally:
        self.config_combo.blockSignals(False)

    if selected_path:
        self.on_config_selected(self.config_combo.currentText())
```

- 扫描 `get_app_dir()` 下的所有 JSON 文件。
- 按修改时间倒序排列，最新文件排第一。
- 自动选择最新文件并触发加载。

### 10.4 `on_config_selected()` — 配置文件选择变化

```python
def on_config_selected(self, text):
    if text == "未选择":
        return

    file_path = self.config_combo.currentData()
    if not file_path:
        return

    # 如果服务器正在运行，先停止服务器
    if self.server_thread and self.server_core and self.server_core.running:
        reply = QMessageBox.question(...)
        if reply != QMessageBox.StandardButton.Yes:
            # 恢复下拉框到"未选择"
            self.config_combo.blockSignals(True)
            self.config_combo.setCurrentIndex(0)
            self.config_combo.blockSignals(False)
            return
        self.stop_server()

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.production_lines.clear()
        for name, line_data in data.get("production_lines", {}).items():
            self.production_lines[name] = ProductionLine.from_dict(line_data)

        self.server_status.clear()
        self.update_server_status_display()
        self.current_line = None
        self.current_line_label.setText("当前产线: 无")
        self.update_lines_table()
        self.update_registers_table()

        backup_info = data.get("backup_info", {})
        last_backup = backup_info.get("last_backup", "未知")
        self.log(f"📥 已加载配置: {text} (最后备份: {last_backup})")
        self.statusBar().showMessage(f"已加载: {text} - 请启动服务器以应用新配置")

        self._start_config_watcher(file_path)
        self.quick_save_btn.setEnabled(True)
    except Exception as e:
        ...
```

- 加载选中的 JSON 配置文件到内存。
- 更新界面表格。
- 启动 watchdog 监测该文件。
- 启用快速保存按钮。

### 10.5 `save_config_as_json()` — 保存配置

```python
def save_config_as_json(self):
    default_filename = f"modbus_config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    file_path, _ = QFileDialog.getSaveFileName(
        self, "保存配置", str(Path(default_dir) / default_filename),
        "JSON 文件 (*.json);;所有文件 (*)",
    )
    ...

    config_data = {
        "production_lines": {name: line.to_dict() for name, line in self.production_lines.items()},
        "backup_info": {
            "last_backup": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "config_version": "1.0",
        },
    }

    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, ensure_ascii=False, indent=2)
```

- 弹出保存对话框，默认文件名带时间戳。
- 生成包含 `production_lines` 和 `backup_info` 的 JSON。
- 保存后刷新配置文件列表并选中新文件。

### 10.6 `quick_save_config()` — 快速保存

```python
def quick_save_config(self):
    if not self._config_watcher_path or not os.path.exists(self._config_watcher_path):
        QMessageBox.warning(self, "提示", "请先加载一个配置文件，或使用\"保存配置\"另存为新文件")
        return
    ...
    with open(self._config_watcher_path, "w", encoding="utf-8") as f:
        json.dump(config_data, f, ensure_ascii=False, indent=2)
    self.log(f"✅ 配置已快速保存到: {os.path.basename(self._config_watcher_path)}")
    self.toast_manager.show_toast(f"配置已保存", "INFO", 2000)
```

- 直接保存到当前加载的配置文件，不弹出对话框。
- 保存成功后显示 Toast 提示。

### 10.7 `load_config()` — 加载默认配置

- 从 `get_config_path("modbus_config.json")` 加载。
- 主要在早期版本中使用，当前版本已被 `refresh_config_files()` + `on_config_selected()` 取代。

### 10.8 `import_config()` / `import_json_config()` / `import_xml_config()`

- 支持从 JSON 或 XML 文件导入配置。
- JSON 导入直接反序列化 `production_lines`。
- XML 导入通过 `xml.etree.ElementTree` 解析，字段名与 JSON 对应。
- 导入后合并到当前内存配置（覆盖同名产线）。

### 10.9 XML 辅助方法

- `_get_xml_text(parent_elem, tag, default)`：安全获取子元素文本。
- `_parse_register_from_xml(reg_elem)`：从 XML 寄存器元素构造 `RegisterConfig`。

---

## 11. 系统托盘

### 11.1 `create_modbus_icon()` — 动态图标绘制

```python
def create_modbus_icon(self):
    size = 64
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    ...
```

- 使用 `QPainter` 动态绘制 64×64 像素的机器人风格图标：
  - 蓝色身体（椭圆）
  - 蓝色头部（圆形）
  - 橙色天线
  - 白色眼睛和黑色瞳孔
  - 微笑嘴巴
  - 绿色胸前指示灯
- 不依赖外部图标文件，避免打包后资源丢失。

### 11.2 `init_tray_icon()`

- 创建 `QSystemTrayIcon`。
- 设置上下文菜单：显示窗口、退出程序。
- 绑定 `activated` 信号：单击显示/隐藏窗口，双击显示窗口。

### 11.3 `on_tray_activated()` / `show_and_activate()`

- 处理托盘图标的点击事件。
- `show_and_activate()`：显示窗口并提升到最前。

### 11.4 `closeEvent()` — 窗口关闭事件

```python
def closeEvent(self, event):
    msg_box = QMessageBox(self)
    msg_box.setWindowTitle("选择操作")
    msg_box.setText("您想要如何操作？")
    msg_box.setInformativeText("选择后台运行将最小化程序到系统托盘\n(点击托盘图标可恢复窗口)")

    background_btn = msg_box.addButton("后台运行", QMessageBox.ButtonRole.ActionRole)
    close_btn = msg_box.addButton("直接关闭", QMessageBox.ButtonRole.DestructiveRole)
    cancel_btn = msg_box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    msg_box.setDefaultButton(background_btn)
    msg_box.exec()

    if msg_box.clickedButton() == background_btn:
        event.ignore()
        self.hide()
    elif msg_box.clickedButton() == close_btn:
        self._stop_config_watcher()
        if self.server_thread:
            self.stop_server()
        self.update_timer.stop()
        self.tray_icon.hide()
        self.log("👋 程序退出")
        event.accept()
    else:
        event.ignore()
```

- 用户点击关闭按钮时不直接退出，而是弹出三选一对话框：
  - **后台运行**：隐藏窗口到托盘。
  - **直接关闭**：停止服务器、清理资源、退出程序。
  - **取消**：不执行任何操作。

### 11.5 `quit_application()`

- 完全退出应用程序，从托盘菜单调用。

---

## 12. 配置文件热加载（GUI 层独立实现）

### 12.1 `_start_config_watcher()`

```python
def _start_config_watcher(self, config_path: str):
    self._stop_config_watcher()
    if not WATCHDOG_AVAILABLE:
        self.log("⚠️ watchdog 库未安装，配置热加载不可用")
        return

    abs_path = os.path.abspath(config_path)
    self._config_watcher_path = abs_path
    config_dir = os.path.dirname(abs_path)
    ...

    class _GuiConfigHandler(FileSystemEventHandler):
        def _process(self, event):
            ...
            current_time = time.time()
            with watcher_self._config_watcher_lock:
                if current_time - watcher_self._config_watcher_last_modified < 2.0:
                    return
                watcher_self._config_watcher_last_modified = current_time
            time.sleep(0.5)
            watcher_self._config_watcher_signals.config_file_changed.emit()

    observer = Observer()
    observer.schedule(_GuiConfigHandler(), config_dir, recursive=False)
    observer.daemon = True
    observer.start()
    self._config_watcher_observer = observer
    self.log(f"👁️ 已启动配置文件监测: {os.path.basename(abs_path)}")
    self.watchdog_status_label.setText(f"👁️ 配置监测: 已启用 ({os.path.basename(abs_path)})")
    self.watchdog_status_label.setStyleSheet("padding: 0 10px; color: #4CAF50; font-weight: bold;")
```

- 使用独立的 watchdog 观察者监测配置文件。
- 2 秒防抖避免频繁保存触发多次重载。
- 发射 `config_file_changed` 信号，由 GUI 主线程处理。
- 更新状态栏的眼睛图标和文字。

### 12.2 `_stop_config_watcher()`

- 停止观察者，清理引用。
- 重置状态栏指示器。
- 禁用快速保存按钮。

### 12.3 `_on_config_file_changed()`

```python
def _on_config_file_changed(self):
    config_name = os.path.basename(self._config_watcher_path) if self._config_watcher_path else "未知"
    self.log(f"🔄 检测到配置文件变化: {config_name}，正在重新加载...")

    try:
        with open(self._config_watcher_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        self.production_lines.clear()
        for name, line_data in data.get("production_lines", {}).items():
            self.production_lines[name] = ProductionLine.from_dict(line_data)

        self.server_status.clear()
        self.update_server_status_display()
        self.current_line = None
        self.current_line_label.setText("当前产线: 无")
        self.update_lines_table()
        self.update_registers_table()
        self.log(f"✅ 配置已重新加载: {config_name}")

        if self.server_thread and self.server_core and self.server_core.running:
            self.log("⚠️ 服务器正在运行，配置变化将在下次启动时生效。建议重启服务器。")
            self.toast_manager.show_toast("配置文件已更新，建议重启服务器以应用新配置", "WARNING", 5000)
    except json.JSONDecodeError as e:
        self.log(f"❌ 配置文件格式错误: {e}")
    except Exception as e:
        self.log(f"❌ 重新加载配置失败: {e}")
```

- 在 GUI 主线程中安全地重新加载配置。
- 刷新左侧产线列表和右侧寄存器表格。
- 如果服务器正在运行，提示用户需要重启才能应用新配置。

**注意：** GUI 层的配置热加载只刷新界面上的配置对象，不会自动重启运行中的 Modbus 服务器。核心引擎也有自己的 `ConfigFileWatcher`，两者独立工作。

---

## 13. 启动入口

```python
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("Modbus模拟信号发生器")
    app.setApplicationVersion("2.0")

    window = ModbusConfigGUI()
    window.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()
```

- 使用 Fusion 风格，跨平台一致性较好。
- 应用名称："Modbus模拟信号发生器"。
- 版本：2.0。

---

## 14. 关键设计原则

1. **GUI 线程不阻塞**：所有 Modbus 网络操作都在 `ServerThread` 中执行，通过 `pyqtSignal` 与 GUI 通信。
2. **asyncio 与 Qt 线程安全**：使用 `asyncio.run_coroutine_threadsafe()` 从 GUI 线程向服务器线程投递协程。
3. **日志去重**：300 秒窗口避免相同错误消息刷屏。
4. **自动禁用但不持久化**：`auto_disabled` 标记不会写入 JSON，用户手动保存时只保留显式状态。
5. **最小侵入继承**：GUI 版 `ModbusSimulatorCore` 只替换 `signals` 和覆盖生命周期钩子，不重写服务器启动逻辑。
6. **资源自包含**：动态绘制托盘图标，不依赖外部图片文件，便于 PyInstaller 打包。
7. **配置热加载提示**：外部修改配置文件后，GUI 自动刷新界面但明确提示需要重启服务器。

---

## 15. 使用方式

### 15.1 开发环境运行

```bash
uv run python analog_data/Modbus_Simulator.py
```

### 15.2 打包为 EXE

```bash
uv run pyinstaller ModbusSimulator.spec --clean --noconfirm
```

打包后配置文件优先从 EXE 同级目录读取，数据文件位于 `_internal/analog_data/`。

### 15.3 界面操作流程

1. 启动程序后自动扫描并加载最新的 JSON 配置文件。
2. 在左侧"产线配置"中输入产线信息，点击"添加产线"。
3. 选中某条产线，在右侧"寄存器管理"中添加寄存器。
4. 点击"启动服务器"开始模拟 Modbus TCP 数据。
5. 观察日志输出和产线状态。
6. 需要时点击"保存配置"或"快速保存"。

---

## 16. 常见问题

| 问题 | 原因 | 解决 |
|------|------|------|
| 启动服务器时提示"没有启用的产线" | 所有产线的启用开关都处于关闭状态 | 打开产线列表第一列的开关 |
| 绑定失败且产线被自动禁用 | 端口被占用或 IP 地址无法绑定 | 更换端口或检查 IP 配置 |
| 配置热加载后数据没变化 | GUI 层热加载只刷新界面，不会重启运行中的服务器 | 停止服务器后重新启动 |
| 日志区域不显示 DEBUG 信息 | GUI 日志处理器只接收 WARNING 及以上级别 | 这是设计行为，减少界面日志噪音 |
| 关闭窗口后程序还在运行 | 默认行为是最小化到系统托盘 | 在托盘菜单中选择"退出程序" |
