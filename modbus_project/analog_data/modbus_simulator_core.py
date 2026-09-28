# modbus_simulator_core.py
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

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    Observer = None
    FileSystemEventHandler = object
    WATCHDOG_AVAILABLE = False

from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import ModbusTcpServer
from pymodbus import ModbusDeviceIdentification
from pymodbus import __version__ as pymodbus_version

from models import DataType, UpdateMode, RegisterConfig, ProductionLine


# ========================
# 性能优化组件
# ========================
@dataclass
class RegisterCache:
    """预计算的寄存器缓存，避免运行时重复计算"""
    key: str                          # f"{line_name}.{reg_name}"
    pymodbus_address: int             # 预计算的 Modbus 地址
    line_name: str                    # 产线名
    reg_config: RegisterConfig        # 寄存器配置引用
    effective_refresh_rate: float     # 有效的刷新率


class UpdateScheduler:
    """基于时间堆的智能调度器，支持精确休眠和批量更新"""

    def __init__(self):
        self._heap: List[Tuple[float, str]] = []  # (next_update_time, key)
        self._key_to_entry: Dict[str, Tuple[float, str, RegisterCache]] = {}

    def schedule(self, cache: RegisterCache, current_time: float) -> None:
        """调度一个寄存器的更新"""
        next_time = current_time + cache.effective_refresh_rate
        entry = (next_time, cache.key)
        heapq.heappush(self._heap, entry)
        self._key_to_entry[cache.key] = (next_time, cache.key, cache)

    def reschedule(self, cache: RegisterCache, current_time: float) -> None:
        """重新调度一个寄存器（更新后调用）"""
        self.schedule(cache, current_time)

    def get_next_due_time(self) -> Optional[float]:
        """获取下一个到期时间"""
        while self._heap:
            next_time, key = self._heap[0]
            if key in self._key_to_entry:
                return next_time
            # Bug M: 清理过期的堆顶，避免返回过期时间导致 CPU 空转
            heapq.heappop(self._heap)
        return None

    def get_due_registers(self, current_time: float, batch_window: float = 0.01) -> List[RegisterCache]:
        """获取所有到期的寄存器（批量窗口内的）"""
        due_registers = []

        while self._heap:
            next_time, key = self._heap[0]

            # 检查是否已到期
            if next_time > current_time + batch_window:
                break

            # 弹出堆顶
            heapq.heappop(self._heap)

            # 检查是否在缓存中（可能已被移除）
            if key not in self._key_to_entry:
                continue

            _, _, cache = self._key_to_entry.pop(key)
            due_registers.append(cache)

        return due_registers

    def clear(self) -> None:
        """清空调度器"""
        self._heap.clear()
        self._key_to_entry.clear()


class LogSampler:
    """日志采样器，使用指数退避策略"""

    def __init__(self, initial_interval: int = 1, max_interval: int = 100):
        self._count = 0
        self._interval = initial_interval
        self._max_interval = max_interval
        self._next_log_at = 1

    def should_log(self) -> bool:
        """检查是否应该输出日志"""
        self._count += 1
        if self._count >= self._next_log_at:
            # 指数退避: 1, 2, 4, 8, 16, 32, 64, 100, 200, 300...
            if self._interval < self._max_interval:
                self._interval = min(self._interval * 2, self._max_interval)
            self._next_log_at = self._count + self._interval
            return True
        return False

    def reset(self) -> None:
        """重置采样器"""
        self._count = 0
        self._interval = 1
        self._next_log_at = 1

# ========================
# 配置文件监测器
# ========================
class ConfigFileWatcher:
    """监测配置文件变化，通知核心模拟器重载"""

    def __init__(self, config_path: str, on_changed_callback, debounce_seconds: float = 2.0):
        self.config_path = os.path.abspath(config_path)
        self.on_changed_callback = on_changed_callback
        self.debounce_seconds = debounce_seconds
        self.observer: Optional[Any] = None
        self._running = False
        self._last_modified = 0
        self._lock = threading.Lock()
        # 外部保存时间戳，用于跳过自身保存触发的事件
        self._external_save_time = 0
        self.logger = logging.getLogger("ConfigWatcher")
        # Fix 17: 保存事件循环引用，避免在 watchdog 线程中阻塞
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_external_save_time(self):
        """标记外部保存时间，跳过随后的文件变化事件"""
        with self._lock:
            self._external_save_time = time.time()

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> bool:
        """启动文件监测"""
        if not WATCHDOG_AVAILABLE:
            self.logger.warning("watchdog 库未安装，配置热加载功能不可用")
            return False
        if self._running:
            return True
        self._loop = loop
        try:
            config_dir = os.path.dirname(self.config_path)
            if not config_dir:
                config_dir = "."
            handler = _ConfigEventHandler(self)
            self.observer = Observer()
            self.observer.schedule(handler, config_dir, recursive=False)
            self.observer.daemon = True
            self.observer.start()
            self._running = True
            self.logger.info(f"👁️ 正在监测配置文件: {os.path.basename(self.config_path)}")
            return True
        except Exception as e:
            self.logger.error(f"启动配置监测失败: {e}")
            return False

    def stop(self):
        """停止文件监测"""
        if self.observer and self._running:
            self.observer.stop()
            self.observer.join(timeout=3)
            # Bug 16: 检查超时后线程是否仍在运行
            if self.observer.is_alive():
                self.logger.warning("配置监测线程未在 3 秒内停止")
            self._running = False
            self.logger.info("👁️ 配置监测已停止")

    def _handle_event(self, event):
        """内部处理文件事件"""
        check_path = os.path.abspath(event.src_path)
        dest_path = None
        if hasattr(event, 'dest_path') and event.dest_path:
            dest_path = os.path.abspath(event.dest_path)

        is_target = (check_path == self.config_path) or (dest_path and dest_path == self.config_path)
        if not is_target:
            return
        if event.event_type == 'deleted':
            return

        current_time = time.time()
        with self._lock:
            if current_time - self._last_modified < self.debounce_seconds:
                return
            if self._external_save_time > 0 and current_time - self._external_save_time < 3.0:
                self.logger.info(f"检测到配置文件变化 [跳过: 刚保存]")
                return
            self._last_modified = current_time

        self.logger.info(f"📄 检测到配置文件更新: {os.path.basename(self.config_path)}")
        # Fix 17: 如果有事件循环，用 call_later 替代阻塞的 time.sleep
        if self._loop and self._loop.is_running():
            self._loop.call_later(0.5, self.on_changed_callback)
        else:
            # 回退到阻塞等待（无事件循环时）
            time.sleep(0.5)
            try:
                self.on_changed_callback()
            except Exception as e:
                self.logger.error(f"配置热加载回调失败: {e}")


if WATCHDOG_AVAILABLE:
    class _ConfigEventHandler(FileSystemEventHandler):
        """watchdog 事件处理器"""
        def __init__(self, watcher: ConfigFileWatcher):
            super().__init__()
            self.watcher = watcher

        def on_modified(self, event):
            self.watcher._handle_event(event)

        def on_moved(self, event):
            self.watcher._handle_event(event)

        def on_created(self, event):
            self.watcher._handle_event(event)


# ========================
# 内部信号桩（无 GUI 依赖）
# ========================
class _CoreSignals:
    """无头模式下替代 Qt Signals，由 GUI 端可替换"""

    def __init__(self, core):
        self._core = core

    class _DisableLine:
        def emit(self, line_name: str, reason: str):
            logging.getLogger("ModbusCore").warning(
                f"产线 {line_name} 绑定失败: {reason}"
            )

    disable_line: _DisableLine

    def __init_subclass__(self, **kwargs):
        pass


_CoreSignals.disable_line = _CoreSignals._DisableLine()


# ========================
# 核心模拟器（完整功能）
# ========================
class ModbusSimulatorCore:
    def __init__(self, config_path: str = None):
        if config_path is None:
            # 默认使用脚本所在目录的配置文件
            script_dir = Path(__file__).parent
            config_path = script_dir / "modbus_config.json"
        self.config_path = Path(config_path)
        self.servers: Dict[str, asyncio.Task] = {}
        self._servers_lock = asyncio.Lock()  # Fix 7: 保护 servers 字典并发访问
        self.running = False
        self.logger = logging.getLogger("ModbusCore")
        # 状态管理
        self.register_states = {}
        self.register_sequence_states = {}
        # Bug 9: 状态字典锁，防止多协程并发读写
        self._states_lock = asyncio.Lock()
        # Fix 6: 用 asyncio.Event 替代裸布尔标志，解决配置热重载竞态
        self._config_changed = asyncio.Event()
        self._config_watcher: Optional[ConfigFileWatcher] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        # 上下文变量和信号（用于跨线程通信）
        self.current_line_ctx = contextvars.ContextVar('current_line', default='')
        self.signals = _CoreSignals(self)
        # 程序化配置加载
        self._loaded_lines = {}
        self._loaded_settings = {}
        self._programmatic_config = False  # Fix 11: 区分空字典和未加载
        # Fix T: 初始化 _main_task 避免依赖 hasattr
        self._main_task = None
        # Bug 15: 使用 asyncio.Lock 替代布尔标志，防止并发重载竞态
        self._reload_lock = asyncio.Lock()
        self._reloading = False
        # server 对象引用，用于优雅关闭（StartAsyncTcpServer 不返回 server 对象）
        self._server_objects: Dict[str, ModbusTcpServer] = {}
        # 客户端连接计数
        self._connection_counts: Dict[str, int] = {}
        # Bug 14: 正确的类型注解
        self.on_register_updated: Optional[Callable[[str, bool], None]] = None
        # Bug 6: 关闭防重入标志
        self._shutting_down = False

    async def load_config(self) -> Dict[str, ProductionLine]:
        if not self.config_path.exists():
            raise FileNotFoundError(f"配置文件 {self.config_path} 不存在")
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"配置文件 JSON 格式错误: {e}") from e
        except UnicodeDecodeError as e:
            raise ValueError(f"配置文件编码错误（应为 UTF-8）: {e}") from e
        # Bug F: 验证 production_lines 类型
        lines_data = data.get('production_lines', {})
        if not isinstance(lines_data, dict):
            raise ValueError(
                f"配置文件中 production_lines 必须是字典（对象），当前类型: {type(lines_data).__name__}"
            )
        lines = {}
        for name, line_data in lines_data.items():
            line = ProductionLine.from_dict(line_data)
            if line.enabled:
                lines[name] = line
        return lines

    @property
    def production_lines(self) -> Dict[str, ProductionLine]:
        """对外暴露当前产线配置（由 GUI/测试使用）"""
        return self._loaded_lines if self._loaded_lines else {}

    def load_config_from_dict(self, config: dict) -> None:
        """从字典加载配置（用于性能测试等程序化场景）"""
        self._programmatic_config = True  # Fix 11: 标记为程序化加载
        self._loaded_lines = {}
        lines_data = config.get('production_lines', {})
        if isinstance(lines_data, list):
            for line_data in lines_data:
                if isinstance(line_data, ProductionLine):
                    line = line_data
                else:
                    line = ProductionLine.from_dict(line_data)
                if line.enabled:
                    self._loaded_lines[line.name] = line
        else:
            for name, line_data in lines_data.items():
                if isinstance(line_data, ProductionLine):
                    line = line_data
                else:
                    line = ProductionLine.from_dict(line_data)
                if line.enabled:
                    self._loaded_lines[name] = line
        self._loaded_settings = config.get('modbus_settings', {})

    async def start(self):
        """start_all_servers 的简便别名（后台运行）"""
        self.running = True
        self._loop = asyncio.get_event_loop()
        self.start_config_watcher()
        await self._start_servers()
        if not self.servers:
            self.logger.warning("无启用的产线")
            return
        # 在后台运行 server loop
        self._main_task = asyncio.create_task(self._server_loop())

    async def _server_loop(self):
        """后台 server 监听循环"""
        try:
            while self.running:
                # Bug 12: 复制任务列表，避免持有锁时等待阻塞其他协程
                async with self._servers_lock:
                    tasks = list(self.servers.values())
                    if not tasks:
                        if not self._programmatic_config:
                            self.logger.warning("所有产线服务器均已停止，模拟器将退出")
                        self.running = False
                        break
                done, pending = await asyncio.wait(
                    tasks, timeout=1.0, return_when=asyncio.FIRST_COMPLETED
                )
                # Bug 17: 检查已完成任务的异常
                for task in done:
                    exc = task.exception()
                    if exc and not isinstance(exc, asyncio.CancelledError):
                        self.logger.error(f"服务器任务异常终止: {exc}")
                async with self._servers_lock:
                    finished_names = [name for name, task in self.servers.items() if task in done]
                    for name in finished_names:
                        del self.servers[name]
        except asyncio.CancelledError:
            pass
        finally:
            # Bug 11: _main_task 重置
            self._main_task = None

    async def stop(self):
        """shutdown 的简便别名"""
        if self._main_task is not None:
            self._main_task.cancel()
        self.stop_config_watcher()
        await self._stop_servers()
        self.running = False
        self.logger.info("模拟器已停止")

    def _on_client_connect(self, line_name: str, connected: bool):
        """trace_connect 回调：增减产线客户端连接计数"""
        current = self._connection_counts.get(line_name, 0)
        if connected:
            current += 1
        else:
            current = max(0, current - 1)
        self._connection_counts[line_name] = current
        self.logger.debug(f"产线 {line_name} 连接数: {current}")

    def _on_config_file_changed(self):
        """配置文件变化回调（在 watchdog 线程中调用）"""
        # Fix 6: 用 asyncio.Event.set() 替代裸布尔赋值，线程安全且不会丢失信号
        self._config_changed.set()
        self.logger.info("🔄 配置文件已变化，将自动重载...")
        # Bug 15: 如果有事件循环，线程安全地触发重载，并包装异常
        if self._loop and self._loop.is_running():
            def _safe_reload():
                asyncio.ensure_future(self._reload_config())
            self._loop.call_soon_threadsafe(_safe_reload)

    async def _reload_config(self):
        """重新加载配置并重启所有服务器"""
        # Bug 15: 使用 asyncio.Lock 防止并发重载
        async with self._reload_lock:
            if not self._config_changed.is_set():
                return
            self._config_changed.clear()
            self.logger.info("🔄 正在重载配置并重启服务器...")
            try:
                # 停止当前所有服务器
                await self._stop_servers()
                # Bug 9: 使用状态锁保护清理
                async with self._states_lock:
                    self.register_states.clear()
                    self.register_sequence_states.clear()
                # 重新启动
                await self._start_servers()
                self.logger.info("✅ 配置重载完成，服务器已重启")
            except Exception as e:
                self.logger.error(f"❌ 配置重载失败: {e}")

    async def _stop_servers(self):
        """停止所有服务器任务"""
        # Fix: 先通过 server.shutdown() 让 serve_forever() 退出，
        # 避免 StartAsyncTcpServer 不响应 task.cancel() 导致 gather 死等。
        for name, server in list(self._server_objects.items()):
            try:
                await server.shutdown()
            except Exception:
                pass
        self._server_objects.clear()

        async with self._servers_lock:  # Fix 7: 加锁保护
            tasks = list(self.servers.values())
            self.servers.clear()
        # 锁外等待，避免与 start_all_servers 的 while 循环死锁
        if tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*tasks, return_exceptions=True),
                    timeout=3.0,
                )
            except asyncio.TimeoutError:
                self.logger.warning("部分服务器任务未能在 3 秒内结束，继续强制清理")

    async def _start_servers(self):
        """加载配置并启动所有服务器"""
        # Fix 11: 用 _programmatic_config 标志区分"空字典"和"未加载"
        if self._programmatic_config:
            production_lines = self._loaded_lines  # 即使为空也使用它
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

        async with self._servers_lock:  # Fix 7: 加锁保护
            for name, line in production_lines.items():
                task = asyncio.create_task(self.run_server(line))
                self.servers[name] = task
                self.logger.info(f"启动 Modbus 服务器: {name} - {line.ip}:{line.port} - 刷新率: {line.refresh_rate}秒")

    # Fix 1: 新增 start_single_server 和 stop_single_server 方法
    async def start_single_server(self, line: ProductionLine):
        """启动单条产线的 Modbus 服务器"""
        async with self._servers_lock:
            if line.name in self.servers:
                self.logger.warning(f"产线 {line.name} 的服务器已在运行")
                return
            task = asyncio.create_task(self.run_server(line))
            self.servers[line.name] = task
            self.logger.info(f"启动单条产线服务器: {line.name}")

    async def stop_single_server(self, line_name: str):
        """停止单条产线的 Modbus 服务器"""
        # Fix: 先调用 shutdown 让 serve_forever() 退出
        server = self._server_objects.pop(line_name, None)
        if server:
            try:
                await server.shutdown()
            except Exception:
                pass

        async with self._servers_lock:
            if line_name not in self.servers:
                self.logger.warning(f"产线 {line_name} 的服务器未在运行")
                return
            task = self.servers.pop(line_name)
            if not task.done():
                task.cancel()
        # Bug 13: cancel 已在锁内执行，在锁外等待完成
        try:
            await asyncio.wait_for(task, timeout=2.0)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
        # Bug 9: 使用状态锁保护清理
        async with self._states_lock:
            keys_to_remove = [k for k in self.register_states if k.startswith(f"{line_name}.")]
            for k in keys_to_remove:
                del self.register_states[k]
                self.register_sequence_states.pop(k, None)
        self.logger.info(f"停止单条产线服务器: {line_name}")

    def start_config_watcher(self):
        """启动配置文件监测"""
        if self._config_watcher:
            self._config_watcher.stop()
        self._config_watcher = ConfigFileWatcher(
            str(self.config_path),
            self._on_config_file_changed
        )
        # Fix 17: 传递事件循环给 ConfigFileWatcher
        self._config_watcher.start(loop=self._loop)

    def stop_config_watcher(self):
        """停止配置文件监测"""
        if self._config_watcher:
            self._config_watcher.stop()
            self._config_watcher = None

    async def start_all_servers(self):
        self.running = True
        self._loop = asyncio.get_event_loop()

        # 启动配置文件监测
        self.start_config_watcher()

        # Fix 4: 生命周期钩子，子类可覆盖
        self._on_starting()

        # Bug 16: _start_servers 失败时确保 watcher 被停止
        try:
            await self._start_servers()
        except Exception:
            self.stop_config_watcher()
            raise

        # Fix 4: 通知配置加载完成
        self._on_started()

        if not self.servers:
            self.logger.warning("无启用的产线，退出")
            self._on_no_servers()
            return

        try:
            # 持续等待服务器任务，同时支持重载后新任务的加入
            while self.running:
                # Bug 12: 复制任务列表，避免持有锁时等待阻塞其他协程
                async with self._servers_lock:
                    tasks = list(self.servers.values())
                    if not tasks:
                        if not self._programmatic_config:
                            self.logger.warning("所有产线服务器均已停止，模拟器将退出")
                        self.running = False
                        break
                done, pending = await asyncio.wait(
                    tasks, timeout=1.0, return_when=asyncio.FIRST_COMPLETED
                )
                # Bug 17: 检查已完成任务的异常
                for task in done:
                    exc = task.exception()
                    if exc and not isinstance(exc, asyncio.CancelledError):
                        self.logger.error(f"服务器任务异常终止: {exc}")
                async with self._servers_lock:
                    finished_names = [name for name, task in self.servers.items() if task in done]
                    for name in finished_names:
                        del self.servers[name]
        except asyncio.CancelledError:
            pass
        finally:
            self._on_stopped()

    # Fix 4: 生命周期钩子方法，GUI 子类可覆盖以注入信号发射等逻辑
    def _on_starting(self):
        """Hook: 服务器启动前"""
        pass

    def _on_started(self):
        """Hook: 配置加载完成，服务器即将运行"""
        pass

    def _on_no_servers(self):
        """Hook: 无启用的产线"""
        pass

    def _on_stopped(self):
        """Hook: 所有服务器已停止"""
        pass

    async def run_server(self, line: ProductionLine):
        update_task = None
        server: Optional[ModbusTcpServer] = None
        try:
            # 动态计算 Holding Register 数据块大小，避免大地址越界
            max_addr = 0
            for reg in line.registers:
                paddr = reg.get_pymodbus_address()
                if reg.data_type in (DataType.INT32, DataType.UINT32, DataType.FLOAT32):
                    count = 2
                elif reg.data_type == DataType.STRING:
                    count = reg.length
                else:
                    count = 1
                max_addr = max(max_addr, paddr + count)
            hr_size = max(max_addr, 10000)
            hr_block = ModbusSequentialDataBlock(0, [0] * hr_size)
            di_block = ModbusSequentialDataBlock(0, [0] * 1000)
            co_block = ModbusSequentialDataBlock(0, [0] * 1000)
            ir_block = ModbusSequentialDataBlock(0, [0] * 1000)
            store = ModbusDeviceContext(
                di=di_block,
                co=co_block,
                hr=hr_block,  # holding registers
                ir=ir_block,
            )
            context = ModbusServerContext(devices=store, single=True)
            identity = ModbusDeviceIdentification(
                info_name={
                    "VendorName": "Modbus Simulator",
                    "ProductName": f"Line: {line.name}",
                    "ModelName": "PyModbus Simulator",
                    "MajorMinorRevision": pymodbus_version,
                }
            )
            # Fix 10: 直接创建 ModbusTcpServer 对象，保存引用以便优雅关闭
            def _trace_connect(connected: bool, line_name=line.name):
                self._on_client_connect(line_name, connected)

            server = ModbusTcpServer(
                context=context,
                identity=identity,
                address=(line.ip, line.port),
                trace_connect=_trace_connect,
            )
            self._server_objects[line.name] = server
            # 初始化寄存器值和状态
            await self.initialize_registers(line, context)
            # 启动更新任务
            update_task = asyncio.create_task(self.updating_task(line, context))
            self.logger.info(f"启动 TCP 服务器: {line.name} @ {line.ip}:{line.port}")
            # Fix 3A: 修正重试逻辑 off-by-one，从 1 开始计数
            max_retries = 3
            delay = 0.5
            attempt = 1
            bound = False
            last_exc = None
            while attempt <= max_retries and not bound:
                try:
                    # 在尝试前设置当前产线上下文，stderr/log 会带上产线信息
                    self.current_line_ctx.set(line.name)
                    await server.serve_forever()
                    bound = True
                except Exception as e:
                    last_exc = e
                    msg = str(e).lower()
                    # 识别几类常见的绑定错误，决定是否重试
                    transient = False
                    if 'address already in use' in msg or 'cannot assign requested address' in msg or 'failed to bind' in msg:
                        transient = True
                    if attempt < max_retries and transient:
                        self.logger.warning(f"绑定失败（尝试 {attempt}/{max_retries}）：{line.name} {line.ip}:{line.port} - {e}; {delay}s 后重试")
                        await asyncio.sleep(delay)
                        delay *= 2
                        attempt += 1
                        continue
                    # 达到这里表示无法恢复，发出错误并结束该产线的任务
                    err_reason = f"Failed to bind {line.name} {line.ip}:{line.port}: {e}"
                    self.logger.error(err_reason)
                    # 通过信号通知 GUI（带产线名），供界面自动禁用等处理
                    try:
                        self.signals.disable_line.emit(line.name, err_reason)
                    except Exception:
                        pass
                    # 退出 run_server（update_task 会在 finally 中被取消）
                    return
        finally:
            # Fix 10: 正确等待 update_task 取消完成
            if update_task and not update_task.done():
                update_task.cancel()
                try:
                    await update_task
                except asyncio.CancelledError:
                    pass
            # 清理 server 对象引用
            self._server_objects.pop(line.name, None)

    async def initialize_registers(self, line: ProductionLine, context):
        """初始化寄存器值和序列状态（完整保留原始逻辑）"""
        for reg_config in line.registers:
            key = f"{line.name}.{reg_config.name}"
            try:
                # 初始化当前值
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

                # Bug 9: 使用状态锁保护
                async with self._states_lock:
                    self.register_states[key] = initial_value

                    # 初始化序列状态
                    if reg_config.update_mode == UpdateMode.SEQUENTIAL:
                        if reg_config.data_type == DataType.STRING and reg_config.string_options:
                            self.register_sequence_states[key] = 0
                        elif reg_config.data_type == DataType.BOOL:
                            self.register_sequence_states[key] = initial_value
                        else:
                            self.register_sequence_states[key] = initial_value
                    elif reg_config.update_mode == UpdateMode.SCENARIO:
                        self.register_sequence_states[key] = 0
                    else:
                        self.register_sequence_states[key] = None

                # 使用缓存写入 Modbus context
                cache = RegisterCache(
                    key=key,
                    pymodbus_address=reg_config.get_pymodbus_address(),
                    line_name=line.name,
                    reg_config=reg_config,
                    effective_refresh_rate=reg_config.refresh_rate if reg_config.refresh_rate is not None else line.refresh_rate,
                )
                await self._update_register_with_cache(cache, context, is_initial=True)
            except Exception as e:
                # Bug 17: 单个寄存器初始化失败不影响其他寄存器
                self.logger.error(f"初始化寄存器 {key} 失败: {e}")

    def _build_register_cache(self, line: ProductionLine) -> Dict[str, RegisterCache]:
        """构建寄存器缓存，预计算 key 和地址"""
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

    async def updating_task(self, line: ProductionLine, context):
        """更新寄存器值的任务 - 使用智能调度器优化性能"""
        # 构建寄存器缓存
        register_cache = self._build_register_cache(line)

        # 初始化调度器
        scheduler = UpdateScheduler()
        current_time = asyncio.get_event_loop().time()

        # 初始调度：所有寄存器立即更新
        for cache in register_cache.values():
            scheduler.schedule(cache, current_time - cache.effective_refresh_rate)

        update_count = 0
        log_sampler = LogSampler()
        batch_window = 0.01  # 10ms 批量窗口

        while self.running:
            try:
                current_time = asyncio.get_event_loop().time()

                # 获取到期的寄存器
                due_registers = scheduler.get_due_registers(current_time, batch_window)

                if due_registers:
                    # Fix 2: 跟踪已更新的缓存条目，shutdown 时将未更新的条目重新插回调度器
                    updated = []
                    for cache in due_registers:
                        if not self.running:
                            break
                        await self._update_register_with_cache(cache, context)
                        scheduler.reschedule(cache, current_time)
                        updated.append(cache)

                    # 将因 break 中断而未更新的弹出条目重新插回调度器
                    remaining = due_registers[len(updated):]
                    if remaining:
                        for cache in remaining:
                            scheduler.reschedule(cache, current_time)
                        self.logger.debug(f"产线 {line.name}: {len(remaining)} 个寄存器因关闭被重新调度")

                    update_count += len(updated)

                    # 日志采样输出
                    if log_sampler.should_log():
                        self.logger.debug(
                            f"产线 {line.name}: 累计更新 {update_count} 次, "
                            f"本次批量 {len(updated)} 个寄存器"
                        )

                # 计算精确休眠时间
                next_due = scheduler.get_next_due_time()
                if next_due is not None:
                    sleep_time = max(0.001, next_due - asyncio.get_event_loop().time())
                    await asyncio.sleep(sleep_time)
                else:
                    # 无待调度任务，短暂休眠
                    await asyncio.sleep(0.1)

            # Fix 3B: 先捕获 CancelledError 并 re-raise，防止任务无法正常退出
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger.error(f"更新任务错误: {e}")
                await asyncio.sleep(0.1)

    async def _update_register_with_cache(self, cache: RegisterCache, context, is_initial: bool = False):
        """使用缓存更新单个寄存器值"""
        try:
            key = cache.key
            reg_config = cache.reg_config
            pymodbus_address = cache.pymodbus_address

            if reg_config.data_type == DataType.BOOL:
                if is_initial:
                    value = self.register_states[key]
                elif reg_config.update_mode == UpdateMode.SEQUENTIAL:
                    current_value = self.register_states[key]
                    value = 1 if current_value == 0 else 0
                    self.register_states[key] = value
                elif reg_config.update_mode == UpdateMode.SCENARIO and reg_config.scenario_steps:
                    step_text = reg_config.scenario_steps[self.register_sequence_states[key]]
                    value = 1 if str(step_text).lower() in ('true', '1', 'yes', 'on') else 0
                    self.register_sequence_states[key] = (self.register_sequence_states[key] + 1) % len(reg_config.scenario_steps)
                    self.register_states[key] = value
                else:
                    value = random.choice([0, 1])
                    self.register_states[key] = value
                context[0x00].setValues(3, pymodbus_address, [int(value)])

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
                    elif reg_config.update_mode == UpdateMode.SCENARIO and reg_config.scenario_steps:
                        step_text = reg_config.scenario_steps[self.register_sequence_states[key]]
                        try:
                            value = int(float(step_text))
                        except (ValueError, TypeError):
                            value = min_val
                        self.register_sequence_states[key] = (self.register_sequence_states[key] + 1) % len(reg_config.scenario_steps)
                        self.register_states[key] = value
                    else:
                        value = random.randint(min_val, max_val)
                        self.register_states[key] = value

                if reg_config.data_type == DataType.INT16 and value < 0:
                    value = value & 0xFFFF
                context[0x00].setValues(3, pymodbus_address, [int(value)])

            elif reg_config.data_type in [DataType.INT32, DataType.UINT32, DataType.FLOAT32]:
                if is_initial:
                    value = self.register_states[key]
                elif reg_config.update_mode == UpdateMode.SEQUENTIAL:
                    current_seq = self.register_sequence_states[key]
                    value = current_seq
                    if reg_config.data_type == DataType.FLOAT32:
                        # Fix 16: 处理大值 FLOAT32 顺序模式精度丢失问题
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
                elif reg_config.update_mode == UpdateMode.SCENARIO and reg_config.scenario_steps:
                    step_text = reg_config.scenario_steps[self.register_sequence_states[key]]
                    try:
                        if reg_config.data_type == DataType.FLOAT32:
                            value = float(step_text)
                        else:
                            value = int(float(step_text))
                    except (ValueError, TypeError):
                        value = reg_config.min_value
                    self.register_sequence_states[key] = (self.register_sequence_states[key] + 1) % len(reg_config.scenario_steps)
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

            elif reg_config.data_type == DataType.STRING:
                if is_initial:
                    text = self.register_states[key]
                    if len(text) > reg_config.length:
                        text = text[:reg_config.length]
                elif reg_config.update_mode == UpdateMode.SCENARIO and reg_config.scenario_steps:
                    current_index = self.register_sequence_states[key]
                    text = str(reg_config.scenario_steps[current_index])
                    next_index = (current_index + 1) % len(reg_config.scenario_steps)
                    self.register_sequence_states[key] = next_index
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

                # Fix 15: 安全编码 BMP 以外字符（使用 UTF-16 代理对）
                registers = []
                for ch in text:
                    cp = ord(ch)
                    if cp > 0xFFFF:
                        # BMP 以外字符用 UTF-16LE 编码，每个代理项占一个寄存器
                        encoded = ch.encode('utf-16-le')
                        for j in range(0, len(encoded), 2):
                            registers.append((encoded[j + 1] << 8) | encoded[j])
                    else:
                        registers.append(cp)
                # 填充到指定长度（安全处理：填充或截断）
                if len(registers) < reg_config.length:
                    registers.extend([0] * (reg_config.length - len(registers)))
                elif len(registers) > reg_config.length:
                    registers = registers[:reg_config.length]
                context[0x00].setValues(3, pymodbus_address, registers)

            # 记录调试信息
            current_value = self.register_states[key]
            if is_initial:
                self.logger.info(f"初始化寄存器 {reg_config.name}: 地址={pymodbus_address}, 值={current_value}")
            else:
                self.logger.debug(f"更新寄存器 {reg_config.name}: 值={self.register_states[key]}")

            if self.on_register_updated:
                self.on_register_updated(key, is_initial)

        except Exception as e:
            self.logger.error(f"更新寄存器错误 {cache.reg_config.name}: {e}")

    async def shutdown(self):
        # Bug 6: 关闭防重入
        if self._shutting_down:
            return
        self._shutting_down = True
        self.stop_config_watcher()
        self.logger.info("正在停止所有服务器...")
        await self._stop_servers()
        self.running = False
        self.logger.info("所有服务器已停止")
        self._shutting_down = False

# ========================
# 主函数
# ========================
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
    # Bug 11: Windows 不支持 SIGTERM（或行为不同）
    if hasattr(signal, 'SIGTERM'):
        signal.signal(signal.SIGTERM, lambda s, f: handle_signal())

    try:
        await core.start_all_servers()
    except Exception as e:
        logging.error(f"启动失败: {e}")
        await core.shutdown()

if __name__ == "__main__":
    asyncio.run(main())
