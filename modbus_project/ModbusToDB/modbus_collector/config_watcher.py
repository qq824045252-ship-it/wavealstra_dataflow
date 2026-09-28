"""
配置文件监测和热加载模块
使用 watchdog 监测配置文件变化
"""
import os
import json
import time
import threading
import logging
from typing import Callable, Optional

logger = logging.getLogger("ModbusTool.config_watcher")

CONFIG_RELOAD_EXCEPTIONS = (
    OSError,
    json.JSONDecodeError,
    ValueError,
    KeyError,
    TypeError,
)

WATCHER_START_EXCEPTIONS = (OSError, RuntimeError)

# 检查环境变量是否禁用 watchdog
_WATCHDOG_DISABLED_BY_ENV = os.environ.get("MODBUS_COLLECTOR_WATCHDOG", "1") == "0"

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler, FileModifiedEvent, FileMovedEvent, FileCreatedEvent
    WATCHDOG_AVAILABLE = True and not _WATCHDOG_DISABLED_BY_ENV
except ImportError:
    WATCHDOG_AVAILABLE = False
    if not _WATCHDOG_DISABLED_BY_ENV:
        logger.warning("【配置监测】watchdog 库未安装，配置文件热加载功能将不可用")
        logger.warning("【配置监测】请运行: pip install watchdog")


class ConfigReloadStatus:
    """配置重载状态管理器（线程安全）"""
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._status = "normal"  # normal, reloading, success, error
        self._message = ""
        self._last_reload_time = None
        self._lock = threading.Lock()

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def message(self) -> str:
        with self._lock:
            return self._message

    @property
    def last_reload_time(self) -> Optional[float]:
        with self._lock:
            return self._last_reload_time

    def set_reloading(self):
        """设置正在重载状态"""
        with self._lock:
            self._status = "reloading"
            self._message = "配置正在重新加载..."

    def set_success(self, message: str = ""):
        """设置重载成功状态"""
        with self._lock:
            self._status = "success"
            self._message = message or "配置重载成功"
            self._last_reload_time = time.time()

    def set_error(self, message: str):
        """设置重载失败状态"""
        with self._lock:
            self._status = "error"
            self._message = message

    def set_normal(self):
        """恢复正常状态"""
        with self._lock:
            self._status = "normal"
            self._message = ""

    def get_display_text(self) -> str:
        """获取显示文本"""
        with self._lock:
            if self._status == "normal":
                return "👁️ 监测中"
            elif self._status == "reloading":
                return "[RELOAD] 正在重载配置..."
            elif self._status == "success":
                if self._last_reload_time:
                    time_str = time.strftime("%H:%M:%S", time.localtime(self._last_reload_time))
                    return f"[OK] 配置已更新 ({time_str})"
                return "[OK] 配置已更新"
            elif self._status == "error":
                return f"[ERROR] 配置重载失败: {self._message}"
            return ""


# 全局状态实例
reload_status = ConfigReloadStatus()

# 外部保存时间戳（用于避免保存后立即触发重载）
_external_save_time = 0
_save_lock = threading.Lock()

def set_external_save_time(timestamp: float = None):
    """设置外部保存时间戳，监控器将跳过在该时间后短时间内的文件变化"""
    global _external_save_time
    with _save_lock:
        _external_save_time = timestamp if timestamp is not None else time.time()

def get_external_save_time() -> float:
    """获取外部保存时间戳"""
    with _save_lock:
        return _external_save_time


# 只有在 watchdog 可用时才定义文件处理器
if WATCHDOG_AVAILABLE:
    class ConfigFileHandler(FileSystemEventHandler):
        """配置文件变化处理器"""

        def __init__(self, config_file: str, reload_callback: Callable, debounce_seconds: float = 1.0):
            super().__init__()
            self.config_file = os.path.abspath(config_file)
            self.reload_callback = reload_callback
            self.debounce_seconds = debounce_seconds
            self._last_modified = 0
            self._lock = threading.Lock()

        def _process_event(self, event):
            """统一处理文件事件"""
            # 只有当是为了目标配置文件时才处理
            check_path = os.path.abspath(event.src_path)
            dest_path = None
            if hasattr(event, 'dest_path'):
                 dest_path = os.path.abspath(event.dest_path)
            
            # 检查是否是目标文件 (src_path 或是 dest_path)
            is_target = False
            if check_path == self.config_file:
                is_target = True
            elif dest_path and dest_path == self.config_file:
                is_target = True
                
            if not is_target:
                return

            # 如果是删除事件，忽略 (因为通常是替换过程中的一部分，后面会有 created 或 moved)
            if event.event_type == 'deleted':
                 return

            # 防抖处理：避免短时间内多次触发
            current_time = time.time()
            with self._lock:
                if current_time - self._last_modified < self.debounce_seconds:
                    return
                self._last_modified = current_time
            
            # 检查是否是外部保存操作触发的文件变化（避免保存后立即重载）
            external_save_time = get_external_save_time()
            if external_save_time > 0 and current_time - external_save_time < 3.0:
                # 3秒内刚保存过，跳过这次重载
                logger.info(f"【配置监测】检测到配置文件更新 ({event.event_type}): {os.path.basename(self.config_file)} [跳过：刚保存]")
                return

            logger.info(f"【配置监测】检测到配置文件更新 ({event.event_type}): {os.path.basename(self.config_file)}")
            reload_status.set_reloading()

            # 使用异步延迟避免阻塞watchdog线程
            # 将实际重载操作提交到线程池执行
            import threading
            def delayed_reload():
                time.sleep(0.5)  # 短暂延迟确保文件写入完成
                try:
                    self.reload_callback()
                except Exception as reload_e:
                    error_msg = str(reload_e)
                    logger.error(f"【配置监测】配置热加载失败: {error_msg}")
                    reload_status.set_error(error_msg)
            
            # 在线程中执行延迟重载，不阻塞watchdog线程
            threading.Thread(target=delayed_reload, daemon=True).start()

        def on_modified(self, event):
            self._process_event(event)

        def on_moved(self, event):
            self._process_event(event)
            
        def on_created(self, event):
            self._process_event(event)


class ConfigWatcher:
    """配置文件监测器"""

    def __init__(self, config_file: str, reload_callback: Callable):
        self.config_file = config_file
        self.reload_callback = reload_callback
        self.observer: Optional[Observer] = None
        self._running = False

    def start(self):
        """启动监测"""
        if not WATCHDOG_AVAILABLE:
            logger.warning("【配置监测】watchdog 库未安装，无法启动配置监测")
            return False

        if self._running:
            return True

        try:
            config_dir = os.path.dirname(os.path.abspath(self.config_file))
            if not config_dir:
                config_dir = "."

            handler = ConfigFileHandler(self.config_file, self.reload_callback)
            self.observer = Observer()
            self.observer.schedule(handler, config_dir, recursive=False)
            self.observer.start()
            self._running = True

            logger.info(f"【配置监测】正在监测配置文件: {os.path.basename(self.config_file)}")
            return True

        except WATCHER_START_EXCEPTIONS as e:
            logger.error(f"【配置监测】启动配置监测失败: {e}")
            return False

    def stop(self, timeout=2.0):
        """停止监测（非阻塞或短时阻塞）
        
        Args:
            timeout: 等待observer线程退出的最大秒数，默认2秒
        """
        if self.observer and self._running:
            self.observer.stop()
            # 使用超时join避免长时间阻塞
            self.observer.join(timeout=timeout)
            self._running = False
            if self.observer.is_alive():
                logger.warning("【配置监测】配置监测停止超时，observer线程仍在运行")
            else:
                logger.info("【配置监测】配置监测已停止")


# 便捷函数：获取重载状态文本
def get_reload_status_text() -> str:
    """获取当前重载状态显示文本"""
    if not WATCHDOG_AVAILABLE:
        return "[WARN] 热加载未启用"
    return reload_status.get_display_text()


def get_reload_status() -> ConfigReloadStatus:
    """获取重载状态管理器实例"""
    return reload_status


def is_watchdog_available() -> bool:
    """检查 watchdog 是否可用"""
    return WATCHDOG_AVAILABLE
