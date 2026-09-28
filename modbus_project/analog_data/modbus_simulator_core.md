# modbus_simulator_core.py 详细文档

## 1. 文件概述

`modbus_simulator_core.py` 是 **Modbus TCP 模拟器** 的**无头核心引擎**（headless core engine）。它负责：

- 加载 JSON 配置文件或从字典程序化加载配置
- 为每条启用的产线启动独立的异步 Modbus TCP 服务器
- 按配置刷新率持续更新 Holding Register 的值
- 支持配置热重载（watchdog 文件监测）
- 支持多种数据类型的编码：`INT16`、`UINT16`、`INT32`、`UINT32`、`FLOAT32`、`BOOL`、`STRING`
- 提供生命周期钩子，供 GUI 子类注入信号和日志处理

该文件不依赖 PyQt6，可以在无 GUI 环境（如服务器、测试、Docker）中直接运行。GUI 版本 `Modbus_Simulator.py` 通过继承 `ModbusSimulatorCore` 类来复用所有核心逻辑。

---

## 2. 导入依赖

### 2.1 标准库

```python
import asyncio
import contextvars
import json
import math
import struct
import random
import logging
import signal
import sys
import os
import time
import threading
import heapq
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
```

### 2.2 可选第三方库

```python
try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    Observer = None
    FileSystemEventHandler = object
    WATCHDOG_AVAILABLE = False
```

- `watchdog` 用于配置文件热重载。
- 若未安装，则 `WATCHDOG_AVAILABLE = False`，热加载功能不可用，但核心模拟功能不受影响。

### 2.3 pymodbus

```python
from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer
from pymodbus import ModbusDeviceIdentification
from pymodbus import __version__ as pymodbus_version
```

- `ModbusSequentialDataBlock`：顺序存储寄存器数据。
- `ModbusDeviceContext`：设备上下文，包含 DI/CO/HR/IR 四类数据块。
- `ModbusServerContext`：服务器上下文，包装设备上下文。
- `StartAsyncTcpServer`：异步启动 TCP 服务器。
- `ModbusDeviceIdentification`：设备身份标识信息。

### 2.4 本地模型

```python
from models import DataType, UpdateMode, RegisterConfig, ProductionLine
```

---

## 3. 性能优化组件

### 3.1 `RegisterCache` — 寄存器缓存

```python
@dataclass
class RegisterCache:
    """预计算的寄存器缓存，避免运行时重复计算"""
    key: str                          # f"{line_name}.{reg_name}"
    pymodbus_address: int             # 预计算的 Modbus 地址
    line_name: str                    # 产线名
    reg_config: RegisterConfig        # 寄存器配置引用
    effective_refresh_rate: float     # 有效的刷新率
```

**设计意图：**

- 在更新循环中，每个寄存器需要频繁访问：key、地址、刷新率等。
- 通过 `RegisterCache` 在初始化阶段预计算这些值，避免每次更新时重复计算 `get_pymodbus_address()` 和解析 refresh rate。
- `effective_refresh_rate` 已经处理了"寄存器独立刷新率 vs 产线全局刷新率"的优先级。

### 3.2 `UpdateScheduler` — 基于时间堆的智能调度器

```python
class UpdateScheduler:
    def __init__(self):
        self._heap: List[Tuple[float, str]] = []
        self._key_to_entry: Dict[str, Tuple[float, str, RegisterCache]] = {}
```

**核心数据结构：**

- `_heap`：最小堆，元素为 `(next_update_time, key)`，按下次更新时间排序。
- `_key_to_entry`：字典，key 为寄存器 key，value 为 `(next_update_time, key, cache)`。

**方法说明：**

#### `schedule(cache, current_time)`

```python
def schedule(self, cache: RegisterCache, current_time: float) -> None:
    next_time = current_time + cache.effective_refresh_rate
    entry = (next_time, cache.key)
    heapq.heappush(self._heap, entry)
    self._key_to_entry[cache.key] = (next_time, cache.key, cache)
```

- 计算下次更新时间：`current_time + refresh_rate`
- 推入堆中并在字典中注册。

#### `reschedule(cache, current_time)`

```python
def reschedule(self, cache: RegisterCache, current_time: float) -> None:
    self.schedule(cache, current_time)
```

- 更新后重新调度，实际是 `schedule` 的别名。

#### `get_next_due_time()`

```python
def get_next_due_time(self) -> Optional[float]:
    while self._heap:
        next_time, key = self._heap[0]
        if key in self._key_to_entry:
            return next_time
        heapq.heappop(self._heap)
    return None
```

- 返回堆顶有效条目的到期时间。
- 会自动清理已过期/已移除的堆顶条目。

#### `get_due_registers(current_time, batch_window=0.01)`

```python
def get_due_registers(self, current_time: float, batch_window: float = 0.01) -> List[RegisterCache]:
    due_registers = []
    while self._heap:
        next_time, key = self._heap[0]
        if next_time > current_time + batch_window:
            break
        heapq.heappop(self._heap)
        if key not in self._key_to_entry:
            continue
        _, _, cache = self._key_to_entry.pop(key)
        due_registers.append(cache)
    return due_registers
```

- 批量获取所有到期（含 10ms 批量窗口内）的寄存器。
- 从堆中弹出，同时从字典中移除，返回缓存列表供调用方更新。
- `batch_window = 0.01` 允许将几乎同时到期的寄存器合并为一批更新，减少调度开销。

#### `clear()`

清空堆和字典。

### 3.3 `LogSampler` — 日志采样器

```python
class LogSampler:
    def __init__(self, initial_interval: int = 1, max_interval: int = 100):
        self._count = 0
        self._interval = initial_interval
        self._max_interval = max_interval
        self._next_log_at = 1
```

**设计意图：**

- 模拟器每秒可能更新成千上万个寄存器，如果每次更新都输出 DEBUG 日志，会产生大量日志。
- `LogSampler` 使用**指数退避策略**：首次允许输出，然后间隔按 `1, 2, 4, 8, 16, 32, 64, 100, 200, 300...` 增长。
- 这样既能定期观察到系统状态，又不会淹没日志系统。

**`should_log()` 工作流程：**

```python
def should_log(self) -> bool:
    self._count += 1
    if self._count >= self._next_log_at:
        if self._interval < self._max_interval:
            self._interval = min(self._interval * 2, self._max_interval)
        self._next_log_at = self._count + self._interval
        return True
    return False
```

- `_count`：调用次数累计。
- `_next_log_at`：下次允许输出的调用次数阈值。
- 返回 `True` 时更新 `_interval` 和 `_next_log_at`。

---

## 4. 配置文件监测器

### 4.1 `ConfigFileWatcher` — 文件变化监测

```python
class ConfigFileWatcher:
    def __init__(self, config_path: str, on_changed_callback, debounce_seconds: float = 2.0):
        self.config_path = os.path.abspath(config_path)
        self.on_changed_callback = on_changed_callback
        self.debounce_seconds = debounce_seconds
        self.observer: Optional[Any] = None
        self._running = False
        self._last_modified = 0
        self._lock = threading.Lock()
        self._external_save_time = 0
        self.logger = logging.getLogger("ConfigWatcher")
        self._loop: Optional[asyncio.AbstractEventLoop] = None
```

**字段说明：**

| 字段 | 说明 |
|------|------|
| `config_path` | 被监测的 JSON 配置文件绝对路径 |
| `on_changed_callback` | 文件变化时调用的回调函数（无参数） |
| `debounce_seconds` | 防抖时间窗口，默认 2 秒 |
| `_last_modified` | 上次处理变化的时间戳 |
| `_external_save_time` | 外部保存时间戳，用于跳过自身保存触发的事件 |
| `_loop` | 事件循环引用，避免在 watchdog 线程中阻塞 |

#### `set_external_save_time()`

标记刚刚进行了外部保存，3 秒内触发的文件变化事件会被跳过。

#### `start(loop)`

- 如果 `watchdog` 未安装，记录警告并返回 `False`。
- 创建 `Observer`，监听配置文件所在目录（非递归）。
- 设置 `observer.daemon = True`，确保不会阻止程序退出。
- 返回 `True` 表示启动成功。

#### `stop()`

停止并等待 `observer` 结束（最多 3 秒）。

#### `_handle_event(event)`

核心事件处理逻辑：

1. 检查事件路径是否匹配目标配置文件（支持 `src_path` 和 `dest_path`，处理移动事件）。
2. 忽略删除事件。
3. 防抖检查：与上次处理时间间隔小于 `debounce_seconds` 则忽略。
4. 外部保存跳过：如果距离外部保存时间小于 3 秒，则跳过。
5. 记录日志并触发回调：
   - 如果有运行中的事件循环，使用 `loop.call_later(0.5, ...)` 延迟触发。
   - 否则回退到阻塞等待 `time.sleep(0.5)` 后同步调用。

### 4.2 `_ConfigEventHandler` — watchdog 事件处理器

仅在 `WATCHDOG_AVAILABLE` 时定义，继承 `FileSystemEventHandler`：

```python
class _ConfigEventHandler(FileSystemEventHandler):
    def on_modified(self, event):
        self.watcher._handle_event(event)

    def on_moved(self, event):
        self.watcher._handle_event(event)

    def on_created(self, event):
        self.watcher._handle_event(event)
```

- 监听 `modified`、`moved`、`created` 三类事件。
- 所有事件都转发给 `ConfigFileWatcher._handle_event()` 统一处理。

---

## 5. 内部信号桩

### 5.1 `_CoreSignals` — 无 GUI 依赖的信号替代

```python
class _CoreSignals:
    def __init__(self, core):
        self._core = core

    class _DisableLine:
        def emit(self, line_name: str, reason: str):
            logging.getLogger("ModbusCore").warning(
                f"产线 {line_name} 绑定失败: {reason}"
            )

    disable_line: _DisableLine
```

**设计意图：**

- GUI 版本使用 PyQt 的 `pyqtSignal` 来通知界面产线绑定失败。
- 无头核心不能依赖 PyQt，因此使用 `_CoreSignals` 作为桩实现。
- 默认行为只是记录一条 warning 日志。
- GUI 子类可以覆盖 `signals` 属性来替换为真正的 Qt 信号对象。

---

## 6. `ModbusSimulatorCore` — 核心模拟器类

### 6.1 `__init__` 初始化

```python
class ModbusSimulatorCore:
    def __init__(self, config_path: str = None):
        if config_path is None:
            script_dir = Path(__file__).parent
            config_path = script_dir / "modbus_config.json"
        self.config_path = Path(config_path)
        self.servers: Dict[str, asyncio.Task] = {}
        self._servers_lock = asyncio.Lock()
        self.running = False
        self.logger = logging.getLogger("ModbusCore")
        self.register_states = {}
        self.register_sequence_states = {}
        self._config_changed = asyncio.Event()
        self._config_watcher: Optional[ConfigFileWatcher] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.current_line_ctx = contextvars.ContextVar('current_line', default='')
        self.signals = _CoreSignals(self)
        self._loaded_lines = {}
        self._loaded_settings = {}
        self._programmatic_config = False
        self.on_register_updated: callable = None
```

**字段详解：**

| 字段 | 类型 | 说明 |
|------|------|------|
| `config_path` | `Path` | 配置文件路径。默认使用脚本同级目录的 `modbus_config.json` |
| `servers` | `Dict[str, asyncio.Task]` | 每个运行中产线对应的 server task |
| `_servers_lock` | `asyncio.Lock` | 保护 `servers` 字典的并发访问（Fix 7） |
| `running` | `bool` | 模拟器整体运行状态 |
| `register_states` | `dict` | 当前每个寄存器的运行值，key 为 `line.name.reg_name` |
| `register_sequence_states` | `dict` | 顺序模式下的序列状态 |
| `_config_changed` | `asyncio.Event` | 配置变化事件（Fix 6：替代裸布尔标志） |
| `_config_watcher` | `ConfigFileWatcher` | 配置文件监测器实例 |
| `_loop` | `asyncio.AbstractEventLoop` | 当前运行的事件循环 |
| `current_line_ctx` | `contextvars.ContextVar` | 当前产线上下文，用于日志/错误信息前缀 |
| `signals` | `_CoreSignals` | 信号对象，GUI 子类可替换 |
| `_loaded_lines` | `Dict[str, ProductionLine]` | 当前已加载的产线配置 |
| `_loaded_settings` | `dict` | 当前已加载的 `modbus_settings` |
| `_programmatic_config` | `bool` | 区分"空字典"和"未加载"（Fix 11） |
| `on_register_updated` | `callable` | 可注入回调：`on_register_updated(key, is_initial)`，用于测试 |

### 6.2 `load_config()` — 从 JSON 文件加载配置

```python
async def load_config(self) -> Dict[str, ProductionLine]:
    if not self.config_path.exists():
        raise FileNotFoundError(f"配置文件 {self.config_path} 不存在")
    with open(self.config_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    lines = {}
    for name, line_data in data.get('production_lines', {}).items():
        line = ProductionLine.from_dict(line_data)
        if line.enabled:
            lines[name] = line
    return lines
```

- 同步读取 JSON 文件（使用 `async def` 是为未来可能的异步 I/O 扩展预留接口）。
- 只保留 `enabled=True` 的产线。
- 返回字典：`{产线名: ProductionLine}`。

### 6.3 `production_lines` 属性

```python
@property
def production_lines(self) -> Dict[str, ProductionLine]:
    return self._loaded_lines if self._loaded_lines else {}
```

- 对外暴露当前已加载的产线配置。
- GUI 和测试代码通过该属性访问配置，不直接访问 `_loaded_lines`。

### 6.4 `load_config_from_dict()` — 程序化加载

```python
def load_config_from_dict(self, config: dict) -> None:
    self._programmatic_config = True
    self._loaded_lines = {}
    lines_data = config.get('production_lines', {})
    if isinstance(lines_data, list):
        for line_data in lines_data:
            line = ProductionLine.from_dict(line_data)
            if line.enabled:
                self._loaded_lines[line.name] = line
    else:
        for name, line_data in lines_data.items():
            line = ProductionLine.from_dict(line_data)
            if line.enabled:
                self._loaded_lines[name] = line
    self._loaded_settings = config.get('modbus_settings', {})
```

- 用于测试和程序化场景，不从文件读取。
- 支持 `production_lines` 为字典或列表两种形式。
- 设置 `_programmatic_config = True` 后，`_start_servers()` 会直接使用 `_loaded_lines` 而不调用 `load_config()`。

### 6.5 `start()` / `stop()` — 简化的后台启停接口

```python
async def start(self):
    self.running = True
    self._loop = asyncio.get_event_loop()
    self.start_config_watcher()
    await self._start_servers()
    if not self.servers:
        self.logger.warning("无启用的产线")
        return
    self._main_task = asyncio.create_task(self._server_loop())

async def stop(self):
    if hasattr(self, '_main_task') and self._main_task:
        self._main_task.cancel()
    self.stop_config_watcher()
    await self._stop_servers()
    self.running = False
    self.logger.info("模拟器已停止")
```

- `start()` 是 `start_all_servers()` 的轻量版，不阻塞调用方，而是在后台创建 `_server_loop()` 任务。
- `stop()` 会取消主任务、停止监测器、停止所有服务器。

### 6.6 `_server_loop()` — 后台 server 监听循环

```python
async def _server_loop(self):
    try:
        while self.running:
            async with self._servers_lock:
                if self.servers:
                    done, pending = await asyncio.wait(
                        self.servers.values(),
                        timeout=1.0,
                        return_when=asyncio.FIRST_COMPLETED
                    )
                    finished_names = [name for name, task in self.servers.items() if task in done]
                    for name in finished_names:
                        del self.servers[name]
                else:
                    await asyncio.sleep(1.0)
    except asyncio.CancelledError:
        pass
```

- 每秒检查一次服务器任务状态。
- 清理已完成的任务。
- 正确处理 `CancelledError`，确保可以优雅退出。

### 6.7 `_on_config_file_changed()` — 配置文件变化回调

```python
def _on_config_file_changed(self):
    self._config_changed.set()
    self.logger.info("🔄 配置文件已变化，将自动重载...")
    if self._loop and self._loop.is_running():
        self._loop.call_soon_threadsafe(
            lambda: asyncio.ensure_future(self._reload_config())
        )
```

- 在 watchdog 线程中被调用。
- 使用 `asyncio.Event.set()` 线程安全地标记配置变化（Fix 6）。
- 通过 `call_soon_threadsafe` 将重载任务投递到事件循环。

### 6.8 `_reload_config()` — 配置重载

```python
async def _reload_config(self):
    self._config_changed.clear()
    self.logger.info("🔄 正在重载配置并重启服务器...")
    try:
        await self._stop_servers()
        self.register_states.clear()
        self.register_sequence_states.clear()
        await self._start_servers()
        self.logger.info("✅ 配置重载完成，服务器已重启")
    except Exception as e:
        self.logger.error(f"❌ 配置重载失败: {e}")
    finally:
        if self._config_changed.is_set():
            asyncio.ensure_future(self._reload_config())
```

- 完整的重载流程：停止旧服务器 -> 清空状态 -> 重新启动。
- `finally` 中检查是否有新的变化事件未处理，若有则递归触发下一次重载，处理快速连续修改的竞态。

### 6.9 `_stop_servers()` — 停止所有服务器

```python
async def _stop_servers(self):
    async with self._servers_lock:
        for task in self.servers.values():
            if not task.done():
                task.cancel()
        if self.servers:
            await asyncio.gather(*self.servers.values(), return_exceptions=True)
        self.servers.clear()
```

- 加锁保护 `servers` 字典（Fix 7）。
- 取消所有任务并等待完成，使用 `return_exceptions=True` 避免一个任务的异常影响其他任务。

### 6.10 `_start_servers()` — 启动所有服务器

```python
async def _start_servers(self):
    if self._programmatic_config:
        production_lines = self._loaded_lines
    else:
        try:
            production_lines = await self.load_config()
            self._loaded_lines = production_lines
        except Exception as e:
            self.logger.error(f"加载配置失败: {e}")
            return

    if not production_lines:
        self.logger.warning("无启用的产线")
        return

    async with self._servers_lock:
        for name, line in production_lines.items():
            task = asyncio.create_task(self.run_server(line))
            self.servers[name] = task
            self.logger.info(f"启动 Modbus 服务器: {name} - {line.ip}:{line.port} - 刷新率: {line.refresh_rate}秒")
```

- 根据 `_programmatic_config` 决定从文件加载还是使用内存配置（Fix 11）。
- 为每条产线创建 `run_server(line)` 任务。
- 记录启动日志。

### 6.11 `start_single_server()` / `stop_single_server()` — 单条产线控制

```python
async def start_single_server(self, line: ProductionLine):
    async with self._servers_lock:
        if line.name in self.servers:
            self.logger.warning(f"产线 {line.name} 的服务器已在运行")
            return
        task = asyncio.create_task(self.run_server(line))
        self.servers[line.name] = task
        self.logger.info(f"启动单条产线服务器: {line.name}")

async def stop_single_server(self, line_name: str):
    async with self._servers_lock:
        if line_name not in self.servers:
            self.logger.warning(f"产线 {line_name} 的服务器未在运行")
            return
        task = self.servers.pop(line_name)
    if not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    keys_to_remove = [k for k in self.register_states if k.startswith(f"{line_name}.")]
    for k in keys_to_remove:
        del self.register_states[k]
        self.register_sequence_states.pop(k, None)
    self.logger.info(f"停止单条产线服务器: {line_name}")
```

- 支持在服务器运行期间动态添加/移除单条产线。
- GUI 的开关按钮通过 `asyncio.run_coroutine_threadsafe()` 调用这两个方法。
- 停止时清理该产线的寄存器状态。

### 6.12 `start_config_watcher()` / `stop_config_watcher()`

```python
def start_config_watcher(self):
    if self._config_watcher:
        self._config_watcher.stop()
    self._config_watcher = ConfigFileWatcher(
        str(self.config_path),
        self._on_config_file_changed
    )
    self._config_watcher.start(loop=self._loop)

def stop_config_watcher(self):
    if self._config_watcher:
        self._config_watcher.stop()
        self._config_watcher = None
```

- 启动/停止配置文件监测。
- 传递事件循环引用给 `ConfigFileWatcher`（Fix 17），避免在 watchdog 线程中阻塞。

### 6.13 `start_all_servers()` — 主入口

```python
async def start_all_servers(self):
    self.running = True
    self._loop = asyncio.get_event_loop()
    self.start_config_watcher()
    self._on_starting()
    await self._start_servers()
    self._on_started()
    if not self.servers:
        self.logger.warning("无启用的产线，退出")
        self._on_no_servers()
        return
    try:
        while self.running:
            async with self._servers_lock:
                if self.servers:
                    done, pending = await asyncio.wait(
                        self.servers.values(),
                        timeout=1.0,
                        return_when=asyncio.FIRST_COMPLETED
                    )
                    finished_names = [name for name, task in self.servers.items() if task in done]
                    for name in finished_names:
                        del self.servers[name]
                else:
                    await asyncio.sleep(1.0)
    except asyncio.CancelledError:
        pass
    finally:
        self._on_stopped()
```

**生命周期钩子调用顺序：**

1. `_on_starting()` — 服务器启动前
2. `_start_servers()` — 加载配置并创建任务
3. `_on_started()` — 配置加载完成
4. 主循环 — 等待服务器任务
5. `_on_stopped()` — 所有服务器已停止

GUI 子类通过覆盖这些钩子来发射 Qt 信号、更新界面。

### 6.14 生命周期钩子

```python
def _on_starting(self):
    pass

def _on_started(self):
    pass

def _on_no_servers(self):
    pass

def _on_stopped(self):
    pass
```

- 默认都是空实现。
- `Modbus_Simulator.py` 中的 GUI 子类覆盖这些方法，在适当时机发射 `pyqtSignal`。

---

## 7. `run_server()` — 单产线服务器运行

```python
async def run_server(self, line: ProductionLine):
    update_task = None
    try:
        hr_size = 10000
        hr_block = ModbusSequentialDataBlock(0, [0] * hr_size)
        di_block = ModbusSequentialDataBlock(0, [0] * 1000)
        co_block = ModbusSequentialDataBlock(0, [0] * 1000)
        ir_block = ModbusSequentialDataBlock(0, [0] * 1000)
        store = ModbusDeviceContext(di=di_block, co=co_block, hr=hr_block, ir=ir_block)
        context = ModbusServerContext(devices=store, single=True)
        identity = ModbusDeviceIdentification(
            info_name={
                "VendorName": "Modbus Simulator",
                "ProductName": f"Line: {line.name}",
                "ModelName": "PyModbus Simulator",
                "MajorMinorRevision": pymodbus_version,
            }
        )
        await self.initialize_registers(line, context)
        update_task = asyncio.create_task(self.updating_task(line, context))
        self.logger.info(f"启动 TCP 服务器: {line.name} @ {line.ip}:{line.port}")

        max_retries = 3
        delay = 0.5
        attempt = 1
        bound = False
        last_exc = None
        while attempt <= max_retries and not bound:
            try:
                try:
                    self.current_line_ctx.set(line.name)
                except Exception:
                    pass
                await StartAsyncTcpServer(
                    context=context,
                    identity=identity,
                    address=(line.ip, line.port),
                )
                bound = True
            except Exception as e:
                last_exc = e
                msg = str(e).lower()
                transient = False
                if 'address already in use' in msg or 'cannot assign requested address' in msg or 'failed to bind' in msg:
                    transient = True
                if attempt < max_retries and transient:
                    self.logger.warning(f"绑定失败（尝试 {attempt}/{max_retries}）：{line.name} {line.ip}:{line.port} - {e}; {delay}s 后重试")
                    await asyncio.sleep(delay)
                    delay *= 2
                    attempt += 1
                    continue
                err_reason = f"Failed to bind {line.name} {line.ip}:{line.port}: {e}"
                self.logger.error(err_reason)
                try:
                    self.signals.disable_line.emit(line.name, err_reason)
                except Exception:
                    pass
                return
    finally:
        if update_task and not update_task.done():
            update_task.cancel()
            try:
                await update_task
            except asyncio.CancelledError:
                pass
```

**流程详解：**

1. **创建数据块**
   - Holding Register (HR) 分配 10000 个寄存器。
   - Discrete Input (DI)、Coils (CO)、Input Registers (IR) 各分配 1000 个。
   - 所有寄存器初始值为 0。

2. **创建设备上下文和服务器上下文**
   - `single=True` 表示单设备服务器。

3. **设置设备身份标识**
   - `VendorName`、`ProductName`（包含产线名）、`ModelName`、`MajorMinorRevision`。

4. **初始化寄存器**
   - 调用 `initialize_registers(line, context)` 写入初始值。

5. **启动更新任务**
   - `updating_task(line, context)` 负责周期性刷新寄存器值。

6. **启动 TCP 服务器（带重试）**
   - 最多重试 3 次。
   - 识别可重试错误：`address already in use`、`cannot assign requested address`、`failed to bind`。
   - 重试间隔指数退避：0.5s、1s、2s。
   - 不可恢复错误则通过 `signals.disable_line.emit()` 通知上层。

7. **finally 清理**
   - 确保 `update_task` 被取消并等待完成（Fix 10）。

---

## 8. `initialize_registers()` — 初始化寄存器

```python
async def initialize_registers(self, line: ProductionLine, context):
    for reg_config in line.registers:
        key = f"{line.name}.{reg_config.name}"

        if reg_config.data_type == DataType.BOOL:
            initial_value = 1 if reg_config.initial_value.lower() in ['true', '1', 'yes'] else 0
        elif reg_config.data_type in [DataType.INT16, DataType.UINT16, DataType.INT32, DataType.UINT32]:
            try:
                initial_value = int(float(reg_config.initial_value))
            except ValueError:
                initial_value = int(reg_config.min_value)
        elif reg_config.data_type == DataType.FLOAT32:
            try:
                initial_value = float(reg_config.initial_value)
            except ValueError:
                initial_value = reg_config.min_value
        else:  # STRING
            initial_value = reg_config.initial_value

        self.register_states[key] = initial_value

        if reg_config.update_mode == UpdateMode.SEQUENTIAL:
            if reg_config.data_type == DataType.STRING and reg_config.string_options:
                self.register_sequence_states[key] = 0
            elif reg_config.data_type == DataType.BOOL:
                self.register_sequence_states[key] = initial_value
            else:
                self.register_sequence_states[key] = initial_value
        else:
            self.register_sequence_states[key] = None

        cache = RegisterCache(...)
        await self._update_register_with_cache(cache, context, is_initial=True)
```

**初始值解析规则：**

| 数据类型 | 解析规则 |
|----------|----------|
| `BOOL` | `true`/`1`/`yes`（不区分大小写）为 `1`，其余为 `0` |
| `INT16/UINT16/INT32/UINT32` | 先转 `float` 再取整，失败则用 `min_value` |
| `FLOAT32` | 直接转 `float`，失败则用 `min_value` |
| `STRING` | 保持原字符串 |

**序列状态初始化：**

- 顺序模式下，数值类型和布尔类型从 `initial_value` 开始；字符串类型从选项索引 `0` 开始。
- 随机模式下，序列状态为 `None`。

最后通过 `_update_register_with_cache(..., is_initial=True)` 将初始值写入 Modbus context。

---

## 9. `_build_register_cache()` — 构建寄存器缓存

```python
def _build_register_cache(self, line: ProductionLine) -> Dict[str, RegisterCache]:
    cache = {}
    for reg_config in line.registers:
        key = f"{line.name}.{reg_config.name}"
        effective_rate = reg_config.refresh_rate if reg_config.refresh_rate is not None else line.refresh_rate
        cache[key] = RegisterCache(
            key=key,
            pymodbus_address=reg_config.get_pymodbus_address(),
            line_name=line.name,
            reg_config=reg_config,
            effective_refresh_rate=effective_rate
        )
    return cache
```

- 预计算所有寄存器的 key、pymodbus 地址和有效刷新率。
- 有效刷新率优先级：寄存器独立 `refresh_rate` > 产线全局 `refresh_rate`。

---

## 10. `updating_task()` — 寄存器更新主循环

```python
async def updating_task(self, line: ProductionLine, context):
    register_cache = self._build_register_cache(line)
    scheduler = UpdateScheduler()
    current_time = asyncio.get_event_loop().time()

    for cache in register_cache.values():
        scheduler.schedule(cache, current_time - cache.effective_refresh_rate)

    update_count = 0
    log_sampler = LogSampler()
    batch_window = 0.01

    while self.running:
        try:
            current_time = asyncio.get_event_loop().time()
            due_registers = scheduler.get_due_registers(current_time, batch_window)

            if due_registers:
                updated = []
                for cache in due_registers:
                    if not self.running:
                        break
                    await self._update_register_with_cache(cache, context)
                    scheduler.reschedule(cache, current_time)
                    updated.append(cache)

                remaining = due_registers[len(updated):]
                if remaining:
                    for cache in remaining:
                        scheduler.reschedule(cache, current_time)
                    self.logger.debug(f"产线 {line.name}: {len(remaining)} 个寄存器因关闭被重新调度")

                update_count += len(updated)
                if log_sampler.should_log():
                    self.logger.debug(f"产线 {line.name}: 累计更新 {update_count} 次, 本次批量 {len(updated)} 个寄存器")

            next_due = scheduler.get_next_due_time()
            if next_due is not None:
                sleep_time = max(0.001, next_due - asyncio.get_event_loop().time())
                await asyncio.sleep(sleep_time)
            else:
                await asyncio.sleep(0.1)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            self.logger.error(f"更新任务错误: {e}")
            await asyncio.sleep(0.1)
```

**流程详解：**

1. **初始调度**：将所有寄存器的上次更新时间设为 `current_time - refresh_rate`，使它们立即在首次循环中到期。
2. **循环体**：
   - 获取所有到期寄存器（含 10ms 批量窗口）。
   - 逐个调用 `_update_register_with_cache()` 更新。
   - 更新后重新调度。
   - 如果 `self.running` 在循环中途变为 `False`，将未处理的寄存器重新插回调度器（Fix 2）。
3. **日志采样**：通过 `LogSampler` 控制 DEBUG 日志输出频率。
4. **精确休眠**：计算到下一个最近到期时间的间隔，最小休眠 1ms。
5. **异常处理**：
   - `CancelledError` 直接 re-raise，确保任务能正常退出（Fix 3B）。
   - 其他异常记录错误并短暂休眠后继续。

---

## 11. `_update_register_with_cache()` — 寄存器值更新与编码

这是核心引擎中最复杂的函数，负责根据 `data_type` 生成新值并编码到 Modbus context。

### 11.1 `BOOL` 类型

```python
if reg_config.data_type == DataType.BOOL:
    if is_initial:
        value = self.register_states[key]
    elif reg_config.update_mode == UpdateMode.SEQUENTIAL:
        current_value = self.register_states[key]
        value = 1 if current_value == 0 else 0
        self.register_states[key] = value
    else:
        value = random.choice([0, 1])
        self.register_states[key] = value
    context[0x00].setValues(3, pymodbus_address, [int(value)])
```

- 初始值直接读取。
- 顺序模式：0/1 翻转。
- 随机模式：随机选择 0 或 1。
- 使用 `context[0x00].setValues(3, ...)`，功能码 3 表示 Holding Register。

### 11.2 `INT16` / `UINT16` 类型

```python
elif reg_config.data_type in [DataType.INT16, DataType.UINT16]:
    if is_initial:
        value = int(self.register_states[key])
    else:
        min_val = int(reg_config.min_value)
        max_val = int(reg_config.max_value)
        if reg_config.update_mode == UpdateMode.SEQUENTIAL:
            current_seq = self.register_sequence_states[key]
            value = current_seq
            next_seq = value + 1
            if next_seq > max_val:
                next_seq = min_val
            self.register_sequence_states[key] = next_seq
            self.register_states[key] = value
        else:
            value = random.randint(min_val, max_val)
            self.register_states[key] = value

    if reg_config.data_type == DataType.INT16 and value < 0:
        value = value & 0xFFFF
    context[0x00].setValues(3, pymodbus_address, [int(value)])
```

- 顺序模式：每次递增 1，超出最大值回绕到最小值。
- 随机模式：在 `[min, max]` 范围内随机取整数。
- `INT16` 负数以补码形式存储：`value & 0xFFFF`。

### 11.3 `INT32` / `UINT32` / `FLOAT32` 类型

```python
elif reg_config.data_type in [DataType.INT32, DataType.UINT32, DataType.FLOAT32]:
    if is_initial:
        value = self.register_states[key]
    elif reg_config.update_mode == UpdateMode.SEQUENTIAL:
        current_seq = self.register_sequence_states[key]
        value = current_seq
        if reg_config.data_type == DataType.FLOAT32:
            next_seq = value + 1.0
            if next_seq == value:  # IEEE-754 精度丢失
                next_seq = math.nextafter(value, float('inf'))
            if next_seq > reg_config.max_value:
                next_seq = reg_config.min_value
        else:
            next_seq = value + 1
            if next_seq > reg_config.max_value:
                next_seq = reg_config.min_value
        self.register_sequence_states[key] = next_seq
        self.register_states[key] = value
    else:
        if reg_config.data_type == DataType.FLOAT32:
            value = random.uniform(reg_config.min_value, reg_config.max_value)
        else:
            value = random.randint(int(reg_config.min_value), int(reg_config.max_value))
        self.register_states[key] = value

    if reg_config.data_type == DataType.INT32:
        bytes_val = struct.pack('>i', int(value))
    elif reg_config.data_type == DataType.UINT32:
        bytes_val = struct.pack('>I', int(value))
    else:  # FLOAT32
        bytes_val = struct.pack('>f', float(value))

    reg1 = (bytes_val[0] << 8) | bytes_val[1]
    reg2 = (bytes_val[2] << 8) | bytes_val[3]
    context[0x00].setValues(3, pymodbus_address, [reg1, reg2])
```

**编码规则：**

- 使用大端序（Big-endian，`>`）编码。
- `INT32`：`struct.pack('>i', ...)`
- `UINT32`：`struct.pack('>I', ...)`
- `FLOAT32`：`struct.pack('>f', ...)`
- 将 4 字节拆分为两个 16-bit 寄存器：
  - `reg1 = (byte0 << 8) | byte1`
  - `reg2 = (byte2 << 8) | byte3`

**Fix 16 — FLOAT32 顺序模式精度问题：**

- 当浮点数值非常大时，`value + 1.0` 可能由于 IEEE-754 精度限制等于原值。
- 使用 `math.nextafter(value, float('inf'))` 获取下一个可表示的浮点数，避免顺序模式卡死。

### 11.4 `STRING` 类型

```python
elif reg_config.data_type == DataType.STRING:
    if is_initial:
        text = self.register_states[key]
        if len(text) > reg_config.length:
            text = text[:reg_config.length]
    elif reg_config.string_options:
        if reg_config.update_mode == UpdateMode.SEQUENTIAL:
            current_index = self.register_sequence_states[key]
            text = reg_config.string_options[current_index]
            next_index = (current_index + 1) % len(reg_config.string_options)
            self.register_sequence_states[key] = next_index
        else:
            text = random.choice(reg_config.string_options)
        if len(text) > reg_config.length:
            text = text[:reg_config.length]
    else:
        chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        text = ''.join(random.choice(chars) for _ in range(reg_config.length))
    self.register_states[key] = text

    registers = []
    for ch in text:
        cp = ord(ch)
        if cp > 0xFFFF:
            encoded = ch.encode('utf-16-le')
            for j in range(0, len(encoded), 2):
                registers.append((encoded[j + 1] << 8) | encoded[j])
        else:
            registers.append(cp)
    registers.extend([0] * (reg_config.length - len(registers)))
    context[0x00].setValues(3, pymodbus_address, registers)
```

**字符串更新规则：**

- 初始值：使用配置的 `initial_value`，超长则截断。
- 有 `string_options`：按顺序或随机从选项中选择，超长截断。
- 无 `string_options`：随机生成长度为 `reg_config.length` 的大写字母数字字符串。

**Fix 15 — BMP 以外字符安全编码：**

- 普通字符（Unicode <= 0xFFFF）：直接以码点存入一个寄存器。
- BMP 以外字符（如部分 Emoji、罕见汉字）：使用 UTF-16LE 编码，每个代理项占一个寄存器。
- 最后以 0 填充到指定长度。

---

## 12. `shutdown()` — 完整关闭

```python
async def shutdown(self):
    self.stop_config_watcher()
    self.logger.info("正在停止所有服务器...")
    await self._stop_servers()
    self.running = False
    self.logger.info("所有服务器已停止")
```

- 停止配置监测器。
- 停止所有服务器任务。
- 设置 `running = False`。

---

## 13. `main()` — 命令行入口

```python
async def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(name)s] %(levelname)s: %(message)s'
    )
    core = ModbusSimulatorCore()

    def handle_signal():
        if core.running:
            asyncio.create_task(core.shutdown())
        else:
            sys.exit(0)

    signal.signal(signal.SIGINT, lambda s, f: handle_signal())
    signal.signal(signal.SIGTERM, lambda s, f: handle_signal())

    try:
        await core.start_all_servers()
    except Exception as e:
        logging.error(f"启动失败: {e}")
        await core.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
```

- 配置日志格式。
- 注册 `SIGINT` 和 `SIGTERM` 信号处理器，优雅关闭。
- 进入 `start_all_servers()` 主循环。

---

## 14. 关键 Bug 修复说明

代码中多处注释引用 `Fix N`，这些修复体现了核心引擎的演进：

| Fix | 说明 |
|-----|------|
| Fix 1 | 新增 `start_single_server()` 和 `stop_single_server()` |
| Fix 2 | 更新循环 break 时，将未更新寄存器重新插回调度器 |
| Fix 3A | 修正 TCP 绑定重试逻辑的 off-by-one 错误 |
| Fix 3B | 正确处理 `asyncio.CancelledError`，避免任务无法退出 |
| Fix 4 | 引入生命周期钩子 `_on_starting/_on_started/_on_no_servers/_on_stopped` |
| Fix 6 | 用 `asyncio.Event` 替代裸布尔标志，修复配置热重载竞态 |
| Fix 7 | 用 `asyncio.Lock` 保护 `servers` 字典并发访问 |
| Fix 10 | 正确等待 `update_task` 取消完成 |
| Fix 11 | 用 `_programmatic_config` 区分"空字典"和"未加载" |
| Fix 15 | 安全编码 BMP 以外字符 |
| Fix 16 | 处理 FLOAT32 顺序模式大值精度丢失 |
| Fix 17 | 传递事件循环给 `ConfigFileWatcher`，避免 watchdog 线程阻塞 |

---

## 15. 运行流程图

```text
ModbusSimulatorCore().start_all_servers()
├─ start_config_watcher()
├─ _on_starting()
├─ _start_servers()
│  ├─ load_config() / load_config_from_dict()
│  └─ 为每条 enabled 产线创建 run_server(line) task
├─ _on_started()
├─ while running:
│  └─ asyncio.wait(servers.values(), timeout=1.0)
└─ _on_stopped()

run_server(line)
├─ 创建 ModbusSequentialDataBlock
├─ initialize_registers(line, context)
├─ 创建 updating_task(line, context)
└─ StartAsyncTcpServer(context, identity, address=(line.ip, line.port))

updating_task(line, context)
├─ _build_register_cache(line)
├─ UpdateScheduler
├─ while running:
│  ├─ get_due_registers()
│  ├─ _update_register_with_cache() for each
│  ├─ reschedule()
│  └─ sleep until next due
```

---

## 16. 使用方式

### 16.1 直接运行

```bash
uv run python analog_data/modbus_simulator_core.py
```

### 16.2 程序化使用

```python
import asyncio
from modbus_simulator_core import ModbusSimulatorCore

async def main():
    core = ModbusSimulatorCore("path/to/config.json")
    await core.start()
    await asyncio.sleep(60)
    await core.stop()

asyncio.run(main())
```

### 16.3 作为库导入

```python
from modbus_simulator_core import ModbusSimulatorCore, RegisterCache, UpdateScheduler, LogSampler
```
