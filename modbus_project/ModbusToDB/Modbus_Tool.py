import sys
import os
import atexit
import ctypes
import traceback
import asyncio
import json
import multiprocessing
import time
import logging
import logging.handlers
import faulthandler
import shlex
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Optional
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QTextEdit,
    QTimeEdit,
    QGroupBox,
    QMessageBox,
    QTabWidget,
    QSystemTrayIcon,
    QMenu,
    QTreeWidget,
    QTreeWidgetItem,
    QTableWidget,
    QTableWidgetItem,
    QSplitter,
    QSpinBox,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QInputDialog,
    QLineEdit,
    QDialog,
    QFormLayout,
    QDialogButtonBox,
    QScrollArea,
    QFrame,
    QStatusBar,
    QListWidget,
    QGridLayout,
)
from PyQt6.QtCore import QThread, pyqtSignal, Qt, QPoint, QTimer, QObject, QTime
from PyQt6.QtGui import QIcon, QAction, QPixmap, QPainter, QColor, QBrush

if os.name == "nt":
    from ctypes import wintypes

if os.name == "nt":
    _KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _USER32 = ctypes.WinDLL("user32", use_last_error=True)
    _KERNEL32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _KERNEL32.CreateMutexW.restype = wintypes.HANDLE
    _KERNEL32.CloseHandle.argtypes = [wintypes.HANDLE]
    _KERNEL32.CloseHandle.restype = wintypes.BOOL
    _USER32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    _USER32.MessageBoxW.restype = ctypes.c_int
else:
    _KERNEL32 = None
    _USER32 = None

_SINGLE_INSTANCE_HANDLE = None


def _release_single_instance():
    global _SINGLE_INSTANCE_HANDLE
    if os.name != "nt" or not _SINGLE_INSTANCE_HANDLE:
        return
    _KERNEL32.CloseHandle(_SINGLE_INSTANCE_HANDLE)
    _SINGLE_INSTANCE_HANDLE = None


def ensure_single_instance(mutex_name: str, app_title: str) -> bool:
    global _SINGLE_INSTANCE_HANDLE
    if os.name != "nt":
        return True

    handle = _KERNEL32.CreateMutexW(None, False, mutex_name)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    if ctypes.get_last_error() == 183:
        _KERNEL32.CloseHandle(handle)
        _USER32.MessageBoxW(
            None,
            f"{app_title} 已经在运行，请勿重复打开。",
            app_title,
            0x00000030,
        )
        return False

    _SINGLE_INSTANCE_HANDLE = handle
    return True


atexit.register(_release_single_instance)


# ========================
# DB 连接探针工作进程函数（必须在模块级别定义以便序列化）
# ========================
def _db_connect_worker(config: dict, result_queue, timeout: float = 10.0):
    """在独立进程中执行 DB 连接测试
    
    Args:
        config: 数据库配置字典
        result_queue: multiprocessing.Queue 用于返回结果
        timeout: 连接超时时间（秒）
    """
    import taos
    
    start_time = time.time()
    client = None
    try:
        host = config.get("ip", "localhost")
        port = config.get("port", 6030)
        user = config.get("user", "root")
        password = config.get("password", "CHANGE_ME")
        database = config.get("database", "modbusdb")
        
        client = taos.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            timeout=int(timeout),
        )
        # 测试连接有效性
        cursor = client.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        cursor.close()
        
        elapsed = time.time() - start_time
        result_queue.put(("success", f"连接成功 ({elapsed:.2f}s)", None))
        client.close()
    except Exception as e:
        elapsed = time.time() - start_time
        result_queue.put(("error", str(e), type(e).__name__))
        # 在独立进程中无法直接使用主进程的logger，通过result_queue传递错误信息
        if client:
            try:
                client.close()
            except Exception:
                pass


# ========================
# 数据库连接守卫（带超时和取消保护）
# ========================
class DBConnectGuard(QObject):
    """带超时边界的数据库连接探针守卫
    
    特性：
    1. 使用独立工作进程执行连接测试，防止驱动阻塞UI
    2. 支持超时取消和强制终止
    3. 过期结果保护：窗口关闭后忽略探针结果
    """
    
    connection_result = pyqtSignal(bool, str)  # (success, message)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._process: Optional[multiprocessing.Process] = None
        self._result_queue: Optional[multiprocessing.Queue] = None
        self._poll_timer: Optional[QTimer] = None
        self._timeout_timer: Optional[QTimer] = None
        self._config: Optional[dict] = None
        self._probe_id: int = 0  # 用于识别过期结果
        self._active: bool = False
        
    def start_probe(self, config: dict, timeout: float = 10.0):
        """启动连接探针
        
        Args:
            config: 数据库配置字典
            timeout: 超时时间（秒）
        """
        # 如果已有活动探针，先取消
        if self._active:
            self.cancel_probe()
            
        self._probe_id += 1
        self._config = config
        self._active = True
        current_id = self._probe_id
        
        try:
            # 创建结果队列和进程
            self._result_queue = multiprocessing.Queue()
            self._process = multiprocessing.Process(
                target=_db_connect_worker,
                args=(config, self._result_queue, timeout),
                daemon=True
            )
            self._process.start()
            
            # 启动轮询定时器（每100ms检查一次结果）
            self._poll_timer = QTimer(self)
            self._poll_timer.timeout.connect(lambda: self._check_result(current_id))
            self._poll_timer.start(100)
            
            # 启动超时定时器
            self._timeout_timer = QTimer(self)
            self._timeout_timer.setSingleShot(True)
            self._timeout_timer.timeout.connect(lambda: self._on_timeout(current_id))
            self._timeout_timer.start(int(timeout * 1000))
            
        except Exception as e:
            self._active = False
            logger.error(f"【DBConnectGuard】启动连接探针失败: {e}")
            self.connection_result.emit(False, f"启动连接探针失败: {e}")
            
    def _check_result(self, probe_id: int):
        """检查探针结果"""
        if not self._active or probe_id != self._probe_id:
            return  # 过期或已取消
            
        try:
            if self._result_queue is not None and not self._result_queue.empty():
                status, message, error_type = self._result_queue.get_nowait()
                self._cleanup()
                
                if status == "success":
                    logger.info(f"【DBConnectGuard】数据库连接探针成功: {message}")
                    self.connection_result.emit(True, message)
                else:
                    logger.error(f"【DBConnectGuard】数据库连接探针失败: {message}")
                    self.connection_result.emit(False, f"连接失败: {message}")
        except Exception:
            pass  # 队列空或出错，继续等待
            
    def _on_timeout(self, probe_id: int):
        """探针超时处理"""
        if not self._active or probe_id != self._probe_id:
            return
            
        self._cleanup()
        logger.warning("【DBConnectGuard】数据库连接探针超时")
        self.connection_result.emit(False, "连接超时（探针在指定时间内未完成）")
        
    def cancel_probe(self):
        """取消当前探针"""
        if not self._active:
            return
            
        self._cleanup()
        logger.info("【DBConnectGuard】连接测试已取消")
        self.connection_result.emit(False, "连接测试已取消")
        
    def _cleanup(self):
        """清理资源"""
        self._active = False
        
        if self._poll_timer:
            self._poll_timer.stop()
            self._poll_timer = None
            
        if self._timeout_timer:
            self._timeout_timer.stop()
            self._timeout_timer = None
            
        # 终止工作进程（如果仍在运行）
        if self._process and self._process.is_alive():
            try:
                self._process.terminate()
                self._process.join(timeout=1.0)
                if self._process.is_alive():
                    self._process.kill()
                    self._process.join(timeout=0.5)
            except Exception:
                pass
                
        self._process = None
        self._result_queue = None
        
    def is_active(self) -> bool:
        """是否有活动探针"""
        return self._active


# Ensure the current directory is in the python path and support PyInstaller onefile
# current_dir 用于访问打包进可执行文件内部（_MEIPASS）或源码目录内的资源
# app_dir 用于访问可执行文件/脚本所属目录（外部配置放在这里）
if getattr(sys, "frozen", False):
    # PyInstaller onefile 会将打包资源提取到 _MEIPASS，current_dir 指向该路径
    current_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    # exe 所在目录（用于读取外部 JSON 配置），尝试用 sys.argv[0]
    try:
        exe_path = Path(sys.argv[0]).resolve()
        app_dir = str(exe_path.parent)
    except Exception:
        app_dir = os.path.dirname(os.path.abspath(__file__))
else:
    current_dir = os.path.dirname(os.path.abspath(__file__))
    app_dir = current_dir

if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# ========================
# 日志系统初始化
# ========================
def _setup_logging():
    """初始化文件日志系统：按天轮转（午夜），保留90天"""
    log_dir = Path(app_dir) / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        log_dir = Path(current_dir) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / "modbus_tool.log"
    crash_log = log_dir / "modbus_tool_crash.log"

    logger = logging.getLogger("ModbusTool")
    logger.setLevel(logging.INFO)

    # 避免重复添加 handler（如模块被重新导入）
    if not logger.handlers:
        # 文件 handler：按天轮转（午夜），保留 90 天
        file_handler = logging.handlers.TimedRotatingFileHandler(
            log_file,
            when="midnight",
            interval=1,
            backupCount=90,
            encoding="utf-8",
        )
        file_handler.setLevel(logging.INFO)
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        # 控制台 handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    # 清理 90 天前的旧日志文件（按修改时间判断，兼容历史命名方案）
    try:
        cutoff_ts = (datetime.now() - timedelta(days=90)).timestamp()
        keep_names = {log_file.name, crash_log.name}
        for f in log_dir.glob("modbus_tool*.log*"):
            try:
                if f.name in keep_names:
                    continue
                if f.stat().st_mtime < cutoff_ts:
                    f.unlink(missing_ok=True)
            except Exception:
                pass
    except Exception:
        pass

    # 启用 faulthandler 捕获 C 层崩溃
    try:
        crash_fp = open(crash_log, "a", encoding="utf-8")
        faulthandler.enable(file=crash_fp)
    except Exception:
        pass

    return logger


logger = _setup_logging()


# Import the main config tool
try:
    from modbus_config_tool.main import ModbusConfigTool
except ImportError as e:
    logger.warning(f"Could not import ModbusConfigTool: {e}")
    ModbusConfigTool = None

from modbus_collector.utils import validate_sql_identifier


def _format_collector_error_for_ui(exc: BaseException) -> list[str]:
    """把异常整理成适合 GUI 的短行；完整 Traceback 只写文件日志。

    返回多行文案（已含 emoji 前缀建议由调用方统一加 ❌）。
    """
    exc_name = type(exc).__name__
    exc_msg = str(exc).strip() or "(无详细说明)"
    # 过长消息截断，避免刷屏
    if len(exc_msg) > 180:
        exc_msg = exc_msg[:177] + "..."

    # 已知问题 → 中文可读说明
    hint = ""
    if exc_name == "UnboundLocalError" and "get_device_table_name" in exc_msg:
        hint = "（内部变量错误，请完全退出后重启本程序；若仍出现请更新到含 db_mod 修复的版本）"
    elif "get_device_table_name" in exc_msg:
        hint = "（表名解析相关，请重启程序后再试）"
    elif "连接" in exc_msg or "timeout" in exc_msg.lower() or "timed out" in exc_msg.lower():
        hint = "（请检查设备/模拟器 IP 端口是否在线）"
    elif "TDengine" in exc_msg or "taos" in exc_msg.lower() or "6030" in exc_msg:
        hint = "（请检查 TDengine 是否可达）"

    # 定位：只要业务文件最后一帧，不整段 traceback
    where = ""
    try:
        tb = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
        for fr in reversed(tb):
            path = (fr.filename or "").replace("\\", "/")
            if "modbus_collector" in path or "Modbus_Tool" in path or "ModbusToDB" in path:
                name = path.rsplit("/", 1)[-1]
                where = f"{name}:{fr.lineno} in {fr.name}"
                break
        if not where and tb:
            fr = tb[-1]
            name = (fr.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
            where = f"{name}:{fr.lineno}"
    except Exception:
        where = ""

    lines = [f"数据采集运行错误: [{exc_name}] {exc_msg}{hint}"]
    if where:
        lines.append(f"位置: {where}")
    lines.append("完整堆栈已写入日志文件（ModbusToDB/logs/modbus_tool.log），界面不再展开 Traceback。")
    return lines


# ========================
# 数据采集线程
# ========================
class CollectorThread(QThread):
    """数据采集线程 - 运行 Modbus 数据采集器"""

    log_message = pyqtSignal(str)
    collector_status = pyqtSignal(bool)  # 运行状态
    hot_reload_status = pyqtSignal(str)  # 热加载状态
    database_event = pyqtSignal(object)

    def __init__(self, config_path: str = None):
        super().__init__()
        self.config_path = config_path
        self._running = False
        self._widget_destroyed = False  # 当接收端 widget 已销毁时设为 True
        self.loop = None
        self._stop_event = None  # asyncio.Event for cooperative stop

    def _safe_emit(self, signal, *args):
        """安全发射信号，捕获 widget 已销毁时的 RuntimeError"""
        if self._widget_destroyed:
            return
        try:
            signal.emit(*args)
        except RuntimeError:
            self._widget_destroyed = True

    @property
    def running(self):
        return self._running or self.isRunning()

    def get_hot_reload_status(self) -> str:
        """获取当前热加载状态"""
        try:
            from modbus_collector.config_watcher import get_reload_status_text

            return get_reload_status_text()
        except Exception:
            return "⚠️ 状态不可用"

    def run(self):
        """运行数据采集器"""
        try:
            self._running = True
            self._safe_emit(self.collector_status, True)
            logger.info("【采集线程】数据采集启动")

            # 创建新的事件循环
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)

            # 创建协作式停止事件
            self._stop_event = asyncio.Event()

            # 导入采集器模块（强制 reload，避免 GUI 不退出时一直用内存里的旧代码）
            try:
                import importlib
                import sys

                for mod_name in (
                    "modbus_collector.aiops_log",
                    "modbus_collector.database",
                    "modbus_collector.main",
                    "modbus_collector.config_watcher",
                ):
                    if mod_name in sys.modules:
                        try:
                            importlib.reload(sys.modules[mod_name])
                        except Exception as reload_exc:  # noqa: BLE001
                            logger.warning(
                                "【采集线程】reload %s 失败: %s", mod_name, reload_exc
                            )

                from modbus_collector.main import (
                    main as collector_main,
                    set_hot_reload_callback,
                )
                from modbus_collector.database import set_database_event_callback
                from modbus_collector.config_watcher import WATCHDOG_AVAILABLE

                self._safe_emit(self.log_message, "📊 数据采集模块加载成功")
                logger.info(
                    "【采集线程】数据采集模块加载成功 (main=%s)",
                    getattr(collector_main, "__code__", None)
                    and collector_main.__code__.co_filename,
                )
                # 发射热加载状态信号
                if WATCHDOG_AVAILABLE:
                    self._safe_emit(self.hot_reload_status, "👁️ 配置监测已启动")
                else:
                    self._safe_emit(self.hot_reload_status, "⚠️ 热加载未启用")

                # 设置热加载回调，使配置重载时能发射信号到GUI
                def on_hot_reload(status_msg):
                    self._safe_emit(self.hot_reload_status, status_msg)
                    logger.info(f"【采集线程】配置热加载: {status_msg}")

                set_hot_reload_callback(on_hot_reload)

                def on_database_event(event):
                    self._safe_emit(self.database_event, event)

                set_database_event_callback(on_database_event)
            except ImportError as e:
                error_msg = f"无法加载数据采集模块: {e}"
                self._safe_emit(self.log_message, f"❌ {error_msg}")
                logger.error(f"【采集线程】{error_msg}")
                self._safe_emit(self.hot_reload_status, "❌ 模块加载失败")
                self._running = False
                self._safe_emit(self.collector_status, False)
                return

            # 运行采集器主函数，传入配置文件路径和stop_event
            try:
                self._safe_emit(self.log_message, "📊 正在启动数据采集...")
                if self.config_path:
                    config_name = Path(self.config_path).name
                    self._safe_emit(self.log_message, f"📄 加载配置: {config_name}")
                    logger.info(f"【采集线程】加载配置: {config_name}")

                # 创建采集任务，GUI模式下启用quiet_mode减少print输出，避免GIL竞争导致界面卡顿
                main_task = self.loop.create_task(
                    collector_main(
                        self.config_path, quiet_mode=True, stop_event=self._stop_event
                    )
                )

                # 运行直到任务完成或被取消
                try:
                    self.loop.run_until_complete(main_task)
                except asyncio.CancelledError:
                    self._safe_emit(self.log_message, "📊 数据采集任务已取消")
                    logger.info("【采集线程】数据采集任务已取消")

            except asyncio.CancelledError:
                self._safe_emit(self.log_message, "📊 数据采集任务已取消")
                logger.info("【采集线程】数据采集任务已取消")
            except RuntimeError as e:
                if "Event loop stopped" in str(e):
                    self._safe_emit(self.log_message, "📊 数据采集已停止")
                    logger.info("【采集线程】数据采集已停止")
                else:
                    raise
            except Exception as e:
                tb = traceback.format_exc()
                for line in _format_collector_error_for_ui(e):
                    self._safe_emit(self.log_message, f"❌ {line}" if line.startswith("数据采集") else f"   {line}")
                logger.error("【采集线程】数据采集运行错误: %s\n%s", e, tb)

        except Exception as e:
            tb = traceback.format_exc()
            ui_lines = _format_collector_error_for_ui(e)
            # 线程级崩溃：改一下标题语气
            if ui_lines:
                ui_lines[0] = ui_lines[0].replace("数据采集运行错误", "数据采集线程崩溃", 1)
            for line in ui_lines:
                prefix = "❌ " if ("错误" in line or "崩溃" in line) else "   "
                self._safe_emit(self.log_message, f"{prefix}{line}")
            logger.critical("【采集线程】数据采集线程崩溃: %s\n%s", e, tb)
        finally:
            try:
                from modbus_collector.database import set_database_event_callback

                set_database_event_callback(None)
            except Exception:
                pass
            self._running = False
            self._safe_emit(self.collector_status, False)
            self._safe_emit(self.hot_reload_status, "")  # 采集停止，清空热加载状态
            logger.info("【采集线程】数据采集停止，开始清理资源")
            if self.loop:
                try:
                    # 优雅地关闭事件循环
                    pending = asyncio.all_tasks(loop=self.loop)
                    if pending:
                        for task in pending:
                            task.cancel()
                        try:
                            self.loop.run_until_complete(
                                asyncio.wait_for(
                                    asyncio.gather(*pending, return_exceptions=True),
                                    timeout=3.0,
                                )
                            )
                        except asyncio.TimeoutError:
                            warn_msg = "部分异步任务未在3秒内退出，强制关闭"
                            self._safe_emit(self.log_message,
                                f"⚠️ {warn_msg}"
                            )
                            logger.warning(f"【采集线程】{warn_msg}")
                        except Exception as e:
                            self._safe_emit(self.log_message, f"Task cancellation wait failed: {e}")
                            logger.error(f"【采集线程】Task cancellation wait failed: {e}")
                    try:
                        self.loop.close()
                    except Exception as e:
                        self._safe_emit(self.log_message, f"Event loop close failed: {e}")
                        logger.error(f"【采集线程】Event loop close failed: {e}")
                except Exception as e:
                    self._safe_emit(self.log_message, f"Collector cleanup failed: {e}")
                    logger.error(f"【采集线程】Collector cleanup failed: {e}")
            logger.info("【采集线程】资源清理完成")

    def stop_collector(self):
        """停止数据采集 - 协作式优雅停止"""
        if not self._running:
            return

        self._safe_emit(self.log_message, "📊 正在停止数据采集...")
        logger.info("【采集线程】正在停止数据采集...")
        self._running = False

        # 优先通过 stop_event 通知采集主循环优雅退出
        if self._stop_event and self.loop:
            try:
                self.loop.call_soon_threadsafe(self._stop_event.set)
            except Exception as e:
                self._safe_emit(self.log_message, f"Stop signal delivery failed: {e}")
                logger.error(f"【采集线程】Stop signal delivery failed: {e}")

        # 备用：取消所有 asyncio 任务
        if self.loop:

            def cancel_tasks():
                try:
                    for task in asyncio.all_tasks(loop=self.loop):
                        task.cancel()
                except Exception as e:
                    self._safe_emit(self.log_message, f"Async task cancellation failed: {e}")
                    logger.error(f"【采集线程】Async task cancellation failed: {e}")

            try:
                self.loop.call_soon_threadsafe(cancel_tasks)
            except Exception as e:
                self._safe_emit(self.log_message, f"Collector cancel scheduling failed: {e}")


# ========================
# STRING映射配置 - 对话框类
# ========================
class FileSelectionDialog(QDialog):
    """文件选择对话框"""

    def __init__(self, parent=None, files=None, folder_name=""):
        super().__init__(parent)
        self.selected_file = None
        self.files = files or []
        self.folder_name = folder_name

        self.setWindowTitle("选择配置文件")
        self.setMinimumSize(500, 300)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title_label = QLabel(f"在 {folder_name} 中找到 {len(files)} 个 JSON 文件:")
        title_label.setStyleSheet("font-size: 11pt;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet("QListWidget { font-size: 10pt; }")
        self.list_widget.setMinimumHeight(140)
        for file in self.files:
            self.list_widget.addItem(file)
        self.list_widget.itemDoubleClicked.connect(self.on_accept)
        layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(6)
        btn_layout.addStretch()

        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.on_accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def on_accept(self):
        items = self.list_widget.selectedItems()
        if items:
            self.selected_file = items[0].text()
            self.accept()


class SyncStatusDialog(QDialog):
    """同步状态检查结果对话框"""

    def __init__(self, parent=None, reg_info=None, sync_results=None, all_synced=True):
        super().__init__(parent)
        self.reg_info = reg_info
        self.sync_results = sync_results
        self.all_synced = all_synced
        self.parent_tool = parent

        self.setWindowTitle("同步状态检查结果")
        self.setMinimumSize(700, 500)
        self.setModal(True)

        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        group_name = self.reg_info["group_name"]
        address = self.reg_info["register"]["address"]
        reg_name = self.reg_info["register"].get("name", "")

        title_label = QLabel(f"同步状态检查: [{group_name}] {address} - {reg_name}")
        title_label.setStyleSheet("font-size: 12pt; font-weight: bold;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        if self.all_synced:
            overall_status = "所有设备已完全同步"
            color = "green"
        else:
            overall_status = "部分设备未同步"
            color = "orange"

        status_label = QLabel(overall_status)
        status_label.setStyleSheet(f"font-size: 11pt; color: {color};")
        status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(status_label)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["设备名称", "状态", "映射项数", "详细信息"])
        self.tree.setMinimumHeight(240)
        self.tree.setColumnWidth(0, 200)
        self.tree.setColumnWidth(1, 100)
        self.tree.setColumnWidth(2, 80)
        self.tree.setColumnWidth(3, 200)
        layout.addWidget(self.tree)

        for result in self.sync_results:
            item = QTreeWidgetItem(
                [
                    result["device_name"],
                    result["status"],
                    str(result["mapping_count"]),
                    result["diff_info"],
                ]
            )

            if result["sync_status"] == "no_mapping":
                item.setForeground(1, Qt.GlobalColor.darkYellow)
            elif result["sync_status"] == "not_synced":
                item.setForeground(1, Qt.GlobalColor.red)
            else:
                item.setForeground(1, Qt.GlobalColor.darkGreen)

            self.tree.addTopLevelItem(item)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(6)
        btn_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)

        if not self.all_synced:
            sync_btn = QPushButton("立即同步")
            sync_btn.clicked.connect(self.sync_and_close)
            btn_layout.addWidget(sync_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def sync_and_close(self):
        self.accept()
        if self.parent_tool:
            self.parent_tool.sync_to_all_lines()


class ColumnCheckDialog(QDialog):
    """列名检查结果对话框"""

    def __init__(self, parent=None, results=None, stats_text="", config_file=""):
        super().__init__(parent)
        self.results = results
        self.stats_text = stats_text
        self.config_file = config_file

        self.setWindowTitle("STRING寄存器列名检查结果")
        self.setMinimumSize(1200, 700)
        self.setModal(True)

        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        title_label = QLabel("STRING类型寄存器列名检查结果")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)

        stats_group = QGroupBox("统计信息")
        stats_layout = QVBoxLayout()
        stats_label = QLabel(self.stats_text)
        stats_label.setStyleSheet("font-size: 10pt;")
        stats_layout.addWidget(stats_label)
        stats_group.setLayout(stats_layout)
        layout.addWidget(stats_group)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(
            [
                "设备",
                "分组",
                "地址",
                "字段名",
                "状态",
                "raw_column",
                "value_column",
                "问题",
            ]
        )
        self.tree.setMinimumHeight(360)
        layout.addWidget(self.tree)

        for result in self.results:
            item = QTreeWidgetItem(
                [
                    result["device"],
                    result["group"],
                    str(result["address"]),
                    result["field_name"],
                    result["status"],
                    result["raw_column"],
                    result["cn_column"],
                    result["issue"],
                ]
            )

            if result["status"] == "✅ 配置正确":
                item.setForeground(4, Qt.GlobalColor.darkGreen)
            elif "无转换配置" in result["status"]:
                item.setForeground(4, Qt.GlobalColor.darkYellow)
            else:
                item.setForeground(4, Qt.GlobalColor.red)

            self.tree.addTopLevelItem(item)

        self.tree.setColumnWidth(0, 120)
        self.tree.setColumnWidth(1, 100)
        self.tree.setColumnWidth(2, 60)
        self.tree.setColumnWidth(3, 120)
        self.tree.setColumnWidth(4, 100)
        self.tree.setColumnWidth(5, 120)
        self.tree.setColumnWidth(6, 120)
        self.tree.setColumnWidth(7, 200)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(6)
        btn_layout.addStretch()

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)

        export_btn = QPushButton("导出报告")
        export_btn.clicked.connect(self.export_report)
        btn_layout.addWidget(export_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def export_report(self):
        """导出检查报告"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = f"column_name_check_report_{timestamp}.txt"

        try:
            with open(report_file, "w", encoding="utf-8") as f:
                f.write("=" * 80 + "\n")
                f.write("STRING寄存器列名检查报告\n")
                f.write("=" * 80 + "\n\n")
                f.write(f"检查时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"配置文件: {self.config_file}\n\n")
                f.write("-" * 80 + "\n")
                f.write("统计信息:\n")
                f.write("-" * 80 + "\n")
                f.write(self.stats_text + "\n\n")
                f.write("-" * 80 + "\n")
                f.write("详细结果:\n")
                f.write("-" * 80 + "\n\n")

                for result in self.results:
                    f.write(f"设备: {result['device']}\n")
                    f.write(f"  分组: {result['group']}\n")
                    f.write(f"  地址: {result['address']}\n")
                    f.write(f"  字段名: {result['field_name']}\n")
                    f.write(f"  状态: {result['status']}\n")
                    f.write(f"  raw_column: {result['raw_column']}\n")
                    f.write(f"  value_column: {result['cn_column']}\n")
                    if result["issue"]:
                        f.write(f"  问题: {result['issue']}\n")
                    f.write("\n")

            QMessageBox.information(
                self, "导出成功", f"检查报告已导出到:\n{report_file}"
            )

        except Exception as e:
            QMessageBox.critical(self, "导出失败", f"导出报告时出错:\n{str(e)}")


class MappingEntryRow(QFrame):
    """映射条目行"""

    def __init__(self, parent=None, key="", value=""):
        super().__init__(parent)
        self.key_entry = None
        self.value_entry = None
        self.setup_ui(key, value)

    def setup_ui(self, key="", value=""):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)

        self.key_entry = QLineEdit()
        self.key_entry.setText(str(key))
        self.key_entry.setPlaceholderText("原始值")
        layout.addWidget(self.key_entry)

        arrow_label = QLabel("→")
        arrow_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(arrow_label)

        self.value_entry = QLineEdit()
        self.value_entry.setText(str(value))
        self.value_entry.setPlaceholderText("映射值")
        layout.addWidget(self.value_entry)


# ========================
# STRING映射编辑器主类
# ========================
class StringMappingConfigTool(QMainWindow):
    """STRING类型寄存器值映射编辑器"""

    def __init__(self, external_save_callback=None):
        super().__init__()

        self.config_file = None
        self.config_data = {}
        self.string_registers = []
        self.register_device_map = {}
        self.current_reg_info = None
        self.external_save_callback = external_save_callback

        self.setup_ui()

    def setup_ui(self):
        """设置UI界面"""
        self.setWindowTitle("Modbus配置工具 - STRING映射编辑器")
        self.resize(900, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        toolbar_layout = QHBoxLayout()
        toolbar_layout.setContentsMargins(5, 2, 5, 2)
        toolbar_layout.setSpacing(6)
        toolbar_layout.addStretch()
        main_layout.addLayout(toolbar_layout)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：寄存器列表
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        left_title = QLabel("STRING类型寄存器列表")
        left_title.setStyleSheet("font-size: 12pt; font-weight: bold;")
        left_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_layout.addWidget(left_title)

        self.tree_stats_label = QLabel("")
        self.tree_stats_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left_layout.addWidget(self.tree_stats_label)

        self.register_tree = QTreeWidget()
        self.register_tree.setHeaderLabels(["地址", "名称", "状态"])
        self.register_tree.setColumnWidth(0, 80)
        self.register_tree.setColumnWidth(1, 160)
        self.register_tree.setColumnWidth(2, 80)
        self.register_tree.itemSelectionChanged.connect(self.on_register_select)
        left_layout.addWidget(self.register_tree)

        splitter.addWidget(left_widget)

        # 右侧：映射编辑区
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)

        right_title = QLabel("值映射配置")
        right_title.setStyleSheet("font-size: 12pt; font-weight: bold;")
        right_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right_layout.addWidget(right_title)

        info_group = QGroupBox("寄存器信息")
        info_layout = QVBoxLayout()
        info_group.setLayout(info_layout)

        self.info_labels = {}
        for field in ["地址", "名称", "描述", "长度"]:
            row = QHBoxLayout()
            row.addWidget(QLabel(f"{field}:"))
            label = QLabel("")
            label.setStyleSheet("font-weight: bold;")
            row.addWidget(label)
            row.addStretch()
            info_layout.addLayout(row)
            self.info_labels[field] = label

        right_layout.addWidget(info_group)

        mapping_group = QGroupBox("值映射 (value_mapping)")
        mapping_layout = QVBoxLayout()
        mapping_layout.setContentsMargins(8, 8, 8, 8)
        mapping_layout.setSpacing(6)
        mapping_group.setLayout(mapping_layout)

        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("原始值"))
        header_layout.addWidget(QLabel("→"))
        header_layout.addWidget(QLabel("映射值"))
        header_layout.addStretch()
        mapping_layout.addLayout(header_layout)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setMinimumHeight(180)

        self.mapping_entries_widget = QWidget()
        self.mapping_entries_layout = QVBoxLayout(self.mapping_entries_widget)
        self.mapping_entries_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.mapping_entries_layout.setSpacing(6)
        scroll_area.setWidget(self.mapping_entries_widget)

        mapping_layout.addWidget(scroll_area)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(6)
        add_btn = QPushButton("添加映射项")
        add_btn.clicked.connect(self.add_mapping_row)
        btn_layout.addWidget(add_btn)

        remove_btn = QPushButton("删除最后一项")
        remove_btn.clicked.connect(self.remove_mapping_row)
        btn_layout.addWidget(remove_btn)

        sync_btn = QPushButton("同步到所有产线")
        sync_btn.clicked.connect(self.sync_to_all_lines)
        btn_layout.addWidget(sync_btn)

        check_sync_btn = QPushButton("测试同步状态")
        check_sync_btn.clicked.connect(self.check_sync_status)
        btn_layout.addWidget(check_sync_btn)

        check_btn = QPushButton("检查列名")
        check_btn.clicked.connect(self.check_column_names)
        btn_layout.addWidget(check_btn)

        btn_layout.addStretch()
        mapping_layout.addLayout(btn_layout)

        right_layout.addWidget(mapping_group)

        splitter.addWidget(right_widget)
        splitter.setSizes([300, 600])

        main_layout.addWidget(splitter)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

    def load_config(self):
        """加载配置文件"""
        try:
            if not os.path.exists(self.config_file):
                QMessageBox.critical(
                    self, "错误", f"配置文件不存在: {self.config_file}"
                )
                return False

            config_file_name = os.path.basename(self.config_file)
            logger.info(f"【STRING映射工具】开始加载配置: {config_file_name}")

            with open(self.config_file, "r", encoding="utf-8") as f:
                text = f.read()
            try:
                self.config_data = json.loads(text)
                logger.info(
                    f"【STRING映射工具】配置文件解析成功，包含 {len(self.config_data.get('devices', []))} 个设备"
                )
            except json.JSONDecodeError as jde:
                pos = jde.pos
                context_start = max(0, pos - 40)
                context_end = min(len(text), pos + 40)
                snippet = text[context_start:context_end].replace("\n", "\\n")
                QMessageBox.critical(
                    self,
                    "加载失败",
                    f'解析 JSON 失败: {jde.msg}\n\n位置: {jde.pos} (行 {jde.lineno} 列 {jde.colno})\n\n附近内容:\n{snippet}\n\n提示: 请检查字符串中的反斜杠(\\)和 "\\uXXXX" 等转义序列是否正确，必要时手动添加双反斜杠或使用合法的 JSON 编码。',
                )
                return False

            self.string_registers = []
            self.register_device_map = {}

            temp_register_map = {}

            for device in self.config_data.get("devices", []):
                group_name = device.get("group_name", "默认分组")
                for reg in device.get("registers", []):
                    if reg.get("type") == "STRING":
                        key = (group_name, reg["address"])
                        if key not in temp_register_map:
                            temp_register_map[key] = []
                        temp_register_map[key].append(
                            {"device": device, "register": reg}
                        )

            for (group_name, address), devices_regs in temp_register_map.items():
                first_reg = devices_regs[0]["register"]
                self.string_registers.append(
                    {
                        "group_name": group_name,
                        "register": first_reg,
                        "devices_count": len(devices_regs),
                        "all_devices_regs": devices_regs,
                    }
                )

                self.register_device_map[(group_name, address)] = devices_regs

            self.update_register_list()
            logger.info(
                f"【STRING映射工具】加载完成，共找到 {len(self.string_registers)} 个 STRING 寄存器"
            )
            return True

        except Exception as e:
            logger.error(f"【STRING映射工具】加载失败: {str(e)}")
            QMessageBox.critical(self, "加载失败", f"加载配置文件时出错:\n{str(e)}")
            return False

    def set_config_file(self, config_path):
        """外部设置配置文件路径并加载"""
        if not config_path or not os.path.exists(config_path):
            self.status_bar.showMessage("配置文件不存在")
            return False

        if self.config_file != config_path:
            self.config_file = config_path
            self.config_data = None
            self.string_registers = []
            self.register_device_map = {}
            self.current_reg_info = None

        success = self.load_config()
        return success

    def select_register_in_tree(self, group_name, address):
        """在树中选择指定寄存器"""
        for i in range(self.register_tree.topLevelItemCount()):
            group_item = self.register_tree.topLevelItem(i)
            for j in range(group_item.childCount()):
                reg_item = group_item.child(j)
                reg_info = reg_item.data(0, Qt.ItemDataRole.UserRole)
                if (
                    reg_info
                    and reg_info["group_name"] == group_name
                    and reg_info["register"]["address"] == address
                ):
                    self.register_tree.setCurrentItem(reg_item)
                    return True
        return False

    def update_register_list(self):
        """更新寄存器树形列表"""
        self.register_tree.clear()

        groups = {}
        for reg_info in self.string_registers:
            group_name = reg_info["group_name"]
            if group_name not in groups:
                groups[group_name] = []
            groups[group_name].append(reg_info)

        total_regs = 0
        mapped_regs = 0

        for group_name in sorted(groups.keys()):
            regs = groups[group_name]
            group_item = QTreeWidgetItem(self.register_tree)
            group_item.setText(0, group_name)
            group_item.setText(1, f"({len(regs)}个寄存器)")
            group_item.setText(2, "")
            group_item.setExpanded(True)

            font = group_item.font(0)
            font.setBold(True)
            group_item.setFont(0, font)
            group_item.setFont(1, font)

            for reg_info in regs:
                reg = reg_info["register"]
                devices_count = reg_info.get("devices_count", 1)
                has_mapping = (
                    "conversion" in reg and "value_mapping" in reg["conversion"]
                )
                mapping_count = len(reg.get("conversion", {}).get("value_mapping", {}))

                reg_item = QTreeWidgetItem(group_item)
                reg_item.setText(0, str(reg["address"]))

                name_text = reg["name"]
                description = reg.get("description", "")
                if description:
                    name_text += f" ({description})"
                reg_item.setText(1, name_text)

                if has_mapping:
                    status_text = f"✓ {mapping_count}项"
                    mapped_regs += 1
                else:
                    status_text = "未配置"

                if devices_count > 1:
                    status_text += f" [{devices_count}设备]"

                reg_item.setText(2, status_text)
                reg_item.setData(0, Qt.ItemDataRole.UserRole, reg_info)

                total_regs += 1

        self.tree_stats_label.setText(
            f"共 {total_regs} 个寄存器 | 已配置: {mapped_regs} | 未配置: {total_regs - mapped_regs}"
        )
        self.register_tree.expandAll()

    def on_register_select(self):
        """寄存器选择事件"""
        items = self.register_tree.selectedItems()
        if not items:
            return

        item = items[0]
        reg_info = item.data(0, Qt.ItemDataRole.UserRole)

        if reg_info is None and item.childCount() > 0:
            reg_info = item.child(0).data(0, Qt.ItemDataRole.UserRole)

        if reg_info is None:
            return

        target_group = reg_info["group_name"]
        target_address = reg_info["register"]["address"]

        found_info = None
        for info in self.string_registers:
            if (
                info["group_name"] == target_group
                and info["register"]["address"] == target_address
            ):
                found_info = info
                break

        if found_info:
            self.current_reg_info = found_info
        else:
            self.current_reg_info = reg_info

        reg_info = self.current_reg_info

        reg = reg_info["register"]
        devices_count = reg_info.get("devices_count", 1)

        self.info_labels["地址"].setText(str(reg["address"]))
        self.info_labels["名称"].setText(reg["name"])

        desc_text = reg.get("description", "")
        if devices_count > 1:
            desc_text += (
                f" [覆盖 {devices_count} 个同组设备]"
                if desc_text
                else f"[覆盖 {devices_count} 个同组设备]"
            )
        self.info_labels["描述"].setText(desc_text)

        self.info_labels["长度"].setText(str(reg.get("length", "-")))

        self.clear_mapping_entries()

        if "conversion" not in reg:
            reg["conversion"] = {}
        if "value_mapping" not in reg["conversion"]:
            reg["conversion"]["value_mapping"] = {}

        value_mapping = reg["conversion"]["value_mapping"]

        for key, value in value_mapping.items():
            self.add_mapping_row(key, value)

        if not value_mapping:
            self.add_mapping_row()

    def clear_mapping_entries(self):
        """清空映射条目"""
        while self.mapping_entries_layout.count():
            child = self.mapping_entries_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def add_mapping_row(self, key="", value=""):
        """添加映射行"""
        row = MappingEntryRow(self.mapping_entries_widget, key, value)
        self.mapping_entries_layout.addWidget(row)

    def remove_mapping_row(self):
        """删除最后一行映射"""
        if self.mapping_entries_layout.count() > 0:
            child = self.mapping_entries_layout.takeAt(
                self.mapping_entries_layout.count() - 1
            )
            if child.widget():
                child.widget().deleteLater()

    def get_current_mapping(self) -> Dict[str, str]:
        """获取当前编辑的映射"""
        mapping = {}
        for i in range(self.mapping_entries_layout.count()):
            child = self.mapping_entries_layout.itemAt(i)
            if child and child.widget():
                row = child.widget()
                if hasattr(row, "key_entry") and hasattr(row, "value_entry"):
                    key = row.key_entry.text().strip()
                    value = row.value_entry.text().strip()
                    if key and value:
                        mapping[key] = value
        return mapping

    def sync_to_all_lines(self):
        """强制同步当前映射到所有产线"""
        if self.current_reg_info is None:
            QMessageBox.warning(self, "警告", "请先选择一个寄存器")
            return

        reg_info = self.current_reg_info
        mapping = self.get_current_mapping()

        all_devices_regs = reg_info.get("all_devices_regs", [])
        synced_count = 0

        for device_reg in all_devices_regs:
            target_reg = device_reg["register"]
            if "conversion" not in target_reg:
                target_reg["conversion"] = {}
            target_reg["conversion"]["value_mapping"] = mapping.copy()
            synced_count += 1

        save_success = False
        backup_msg = ""

        if self.external_save_callback:
            try:
                if self.external_save_callback(self.config_data):
                    save_success = True
                else:
                    save_success = False
                    backup_msg = "\n保存失败 (外部回调返回False)"
            except Exception as e:
                save_success = False
                backup_msg = f"\n保存出错: {str(e)}"
        else:
            try:
                from modbus_collector.utils import atomic_save_json

                atomic_save_json(self.config_file, self.config_data)
                save_success = True
                backup_msg = f"\n备份文件: {self.config_file}.backup"
            except Exception as e:
                save_success = False
                backup_msg = f"\n保存失败: {str(e)}"

        selected_group = reg_info["group_name"]
        selected_address = reg_info["register"]["address"]

        self.update_register_list()
        self.select_register_in_tree(selected_group, selected_address)

        if save_success:
            QMessageBox.information(
                self,
                "同步并保存成功",
                f"已将映射配置同步到 {synced_count} 个设备\n"
                f"配置已自动保存到文件\n\n"
                f"分组: {reg_info['group_name']}\n"
                f"地址: {reg_info['register']['address']}\n"
                f"映射项数: {len(mapping)} 个"
                f"{backup_msg}",
            )
            self.status_bar.showMessage(f"已同步并保存到 {synced_count} 个设备")
        else:
            QMessageBox.information(
                self,
                "同步成功（保存失败）",
                f"已将映射配置同步到 {synced_count} 个设备\n"
                f"但保存到文件失败\n\n"
                f"分组: {reg_info['group_name']}\n"
                f"地址: {reg_info['register']['address']}\n"
                f"映射项数: {len(mapping)} 个"
                f"{backup_msg}",
            )
            self.status_bar.showMessage(f"已同步到 {synced_count} 个设备（保存失败）")

    def check_sync_status(self):
        """检查同步状态"""
        if self.current_reg_info is None:
            QMessageBox.warning(self, "警告", "请先选择一个寄存器")
            return

        reg_info = self.current_reg_info
        all_devices_regs = reg_info.get("all_devices_regs", [])

        if len(all_devices_regs) <= 1:
            QMessageBox.information(
                self, "同步状态", "当前寄存器只有一个设备,无需同步检查"
            )
            return

        first_reg = all_devices_regs[0]["register"]
        base_mapping = first_reg.get("conversion", {}).get("value_mapping", {})

        sync_results = []
        all_synced = True

        for i, device_reg in enumerate(all_devices_regs, 1):
            device = device_reg["device"]
            reg = device_reg["register"]
            device_name = device.get("device_name", f"设备{i}")

            has_conversion = "conversion" in reg
            has_mapping = "value_mapping" in reg.get("conversion", {})

            if not has_conversion or not has_mapping:
                status = "无映射"
                sync_status = "no_mapping"
                all_synced = False
                current_mapping = {}
                current_count = 0
                diff_info = " (未配置映射)"
            else:
                current_mapping = reg.get("conversion", {}).get("value_mapping", {})
                current_count = len(current_mapping)

                if current_mapping == base_mapping:
                    status = "已同步"
                    sync_status = "synced"
                    diff_info = ""
                else:
                    status = "未同步"
                    sync_status = "not_synced"
                    all_synced = False

                    base_count = len(base_mapping)
                    if current_count != base_count:
                        diff_info = f" (映射项数: {current_count} vs {base_count})"
                    else:
                        diff_info = " (映射内容不同)"

            sync_results.append(
                {
                    "device_name": device_name,
                    "status": status,
                    "sync_status": sync_status,
                    "mapping_count": current_count,
                    "diff_info": diff_info,
                }
            )

        dialog = SyncStatusDialog(self, reg_info, sync_results, all_synced)
        dialog.exec()

        synced_count = len([r for r in sync_results if r["sync_status"] == "synced"])
        self.status_bar.showMessage(
            f"同步检查完成: {synced_count}/{len(sync_results)} 个设备已同步"
        )

    def save_mapping_to_config(self):
        """保存当前编辑的映射到配置"""
        if self.current_reg_info is None:
            return False

        reg_info = self.current_reg_info
        reg = reg_info["register"]

        mapping = self.get_current_mapping()

        if "conversion" not in reg:
            reg["conversion"] = {}

        reg["conversion"]["value_mapping"] = mapping

        all_devices_regs = reg_info.get("all_devices_regs", [])
        if len(all_devices_regs) > 1:
            for device_reg in all_devices_regs[1:]:
                target_reg = device_reg["register"]
                if "conversion" not in target_reg:
                    target_reg["conversion"] = {}
                target_reg["conversion"]["value_mapping"] = mapping.copy()

        return True

    def save_config(self):
        """保存配置到文件"""
        try:
            if not self.config_data:
                QMessageBox.warning(self, "警告", "没有配置数据可保存")
                return False

            if not self.config_file or not os.path.exists(self.config_file):
                QMessageBox.warning(self, "警告", "配置文件不存在或未设置")
                return False

            config_file_name = os.path.basename(self.config_file)
            self.status_bar.showMessage(f"准备保存到: {config_file_name}")

            logger.info(f"【STRING映射工具】准备保存配置到: {config_file_name}")
            for device in self.config_data.get("devices", [])[:2]:
                logger.debug(
                    f"【STRING映射工具】设备: IP={device.get('ip', '?')}, Port={device.get('port', '?')}, Name={device.get('device_name', '?')}"
                )

            self.save_mapping_to_config()

            if self.external_save_callback:
                success = self.external_save_callback(self.config_data)
                if success:
                    self.update_register_list()
                    self.status_bar.showMessage(f"配置已保存到: {config_file_name}")
                return success

            from modbus_collector.utils import atomic_save_json

            atomic_save_json(self.config_file, self.config_data)

            self.update_register_list()

            QMessageBox.information(
                self,
                "保存成功",
                f"配置已保存!\n\n文件: {config_file_name}\n备份: {self.config_file}.backup",
            )
            self.status_bar.showMessage(f"配置已保存到: {config_file_name}")
            logger.info(f"【STRING映射工具】配置保存成功: {config_file_name}")
            return True

        except Exception as e:
            error_msg = f"保存配置时出错:\n{str(e)}"
            QMessageBox.critical(self, "保存失败", error_msg)
            self.status_bar.showMessage("保存失败")
            logger.error(f"【STRING映射工具】保存失败: {error_msg}")
            return False

    def check_column_names(self):
        """检查所有STRING类型寄存器的列名配置"""
        if not self.config_data:
            QMessageBox.warning(self, "警告", "请先加载配置文件")
            return

        results = []
        total_with_conversion = 0
        missing_storage_count = 0
        incorrect_raw_count = 0
        incorrect_cn_count = 0
        no_conversion_count = 0

        for device in self.config_data.get("devices", []):
            device_name = device.get("device_name", "Unknown")
            group_name = device.get("group_name", "默认分组")

            for reg in device.get("registers", []):
                if reg.get("type") != "STRING":
                    continue

                field_name = reg.get("name", "")
                address = reg["address"]
                has_conversion = "conversion" in reg
                has_value_mapping = (
                    "conversion" in reg and "value_mapping" in reg["conversion"]
                )

                if not has_conversion or not has_value_mapping:
                    no_conversion_count += 1
                    results.append(
                        {
                            "device": device_name,
                            "group": group_name,
                            "address": address,
                            "field_name": field_name,
                            "status": "⚠️ 无转换配置",
                            "raw_column": "-",
                            "cn_column": "-",
                            "issue": "未配置转换映射",
                        }
                    )
                    continue

                total_with_conversion += 1
                conv = reg["conversion"]
                storage = conv.get("storage", {})

                if not storage:
                    missing_storage_count += 1
                    results.append(
                        {
                            "device": device_name,
                            "group": group_name,
                            "address": address,
                            "field_name": field_name,
                            "status": "❌ 缺少storage配置",
                            "raw_column": "未配置",
                            "cn_column": "未配置",
                            "issue": "缺少storage节点",
                        }
                    )
                    continue

                raw_column = storage.get("raw_column", "")
                cn_column = storage.get("value_column", "")
                store_raw = storage.get("store_raw", False)

                expected_raw = f"{field_name}_raw"
                expected_cn = f"{field_name}_cn"

                issues = []

                if not store_raw:
                    issues.append("store_raw=False")

                if not raw_column:
                    issues.append("缺少raw_column")
                elif raw_column != expected_raw:
                    issues.append(f"raw_column不匹配: {raw_column}")
                    incorrect_raw_count += 1

                if not cn_column:
                    issues.append("缺少value_column")
                elif cn_column != expected_cn:
                    issues.append(f"value_column不匹配: {cn_column}")
                    incorrect_cn_count += 1

                if issues:
                    status = "❌ 配置错误"
                    results.append(
                        {
                            "device": device_name,
                            "group": group_name,
                            "address": address,
                            "field_name": field_name,
                            "status": status,
                            "raw_column": raw_column if raw_column else "未配置",
                            "cn_column": cn_column if cn_column else "未配置",
                            "issue": ", ".join(issues),
                        }
                    )
                else:
                    results.append(
                        {
                            "device": device_name,
                            "group": group_name,
                            "address": address,
                            "field_name": field_name,
                            "status": "✅ 配置正确",
                            "raw_column": raw_column,
                            "cn_column": cn_column,
                            "issue": "",
                        }
                    )

        stats_text = (
            f"STRING类型寄存器总数: {len(results)}\n"
            f"有转换配置: {total_with_conversion}\n"
            f"无转换配置: {no_conversion_count}\n"
            f"缺少storage配置: {missing_storage_count}\n"
            f"raw_column不正确: {incorrect_raw_count}\n"
            f"value_column不正确: {incorrect_cn_count}"
        )

        dialog = ColumnCheckDialog(self, results, stats_text, self.config_file)
        dialog.exec()

        error_count = len([r for r in results if "❌" in r["status"]])
        warning_count = len([r for r in results if "⚠️" in r["status"]])
        ok_count = len([r for r in results if "✅" in r["status"]])

        status_text = f"检查完成: ✅{ok_count} ⚠️{warning_count} ❌{error_count}"
        self.status_bar.showMessage(status_text)


# ========================
# STRING映射工具包装类
# ========================
class StringMappingToolWidget(QWidget):
    """将STRING映射工具的QMainWindow包装为QWidget"""

    def __init__(self, parent=None, save_callback=None):
        super().__init__(parent)
        self._main_layout = QVBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self.save_callback = save_callback
        self.mapping_tool = None

        try:
            self.mapping_tool = StringMappingConfigTool(
                external_save_callback=save_callback
            )

            central_widget = self.mapping_tool.centralWidget()
            if central_widget:
                self._main_layout.addWidget(central_widget)

                status_bar = self.mapping_tool.statusBar()
                if status_bar:
                    self._main_layout.addWidget(status_bar)

                self.mapping_tool.hide()
            else:
                self._show_error("无法获取映射工具的中心部件")
        except Exception as e:
            self._show_error(f"加载映射工具失败: {e}")

    def set_config_file(self, config_path):
        """设置配置文件路径"""
        if self.mapping_tool:
            self.mapping_tool.set_config_file(config_path)

    def _show_error(self, message):
        """显示错误信息"""
        error_label = QLabel(f"❌ {message}")
        error_label.setStyleSheet("color: red; font-size: 14px; padding: 20px;")
        error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._main_layout.addWidget(error_label)


# ========================
# 数据库管理页面
# ========================
class DatabaseManagerWidget(QWidget):
    """数据库管理页面：树状图显示数据库结构，支持右键操作和数据查看"""

    def __init__(self, parent=None, get_config_callback=None, alarm_callback=None):
        super().__init__(parent)
        self.get_config_callback = get_config_callback
        self.alarm_callback = alarm_callback
        self.db_client = None
        self.current_db_config = None
        self.db_connect_guard = None  # 使用 DBConnectGuard 替代 QThread
        self._setup_ui()
        # 延迟连接数据库，避免阻塞UI
        QTimer.singleShot(100, self._connect_db_async)

    def _setup_ui(self):
        """设置界面布局"""
        self._main_layout = QHBoxLayout(self)
        self._main_layout.setContentsMargins(0, 0, 0, 0)
        self._main_layout.setSpacing(0)

        # 创建分割器
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self._main_layout.addWidget(self.splitter)

        # ===== 左侧：树状图区域 =====
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(4, 4, 4, 4)
        left_layout.setSpacing(4)

        # ===== 数据库连接配置面板 =====
        connection_group = QGroupBox("🔌 数据库连接配置")
        connection_layout = QFormLayout(connection_group)
        connection_layout.setContentsMargins(6, 8, 6, 6)
        connection_layout.setVerticalSpacing(3)
        connection_layout.setHorizontalSpacing(6)

        # IP地址
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("例如: 198.51.100.120")
        connection_layout.addRow("IP地址:", self.ip_input)

        # 端口
        self.port_input = QLineEdit()
        self.port_input.setPlaceholderText("例如: 6030")
        self.port_input.setText("6030")
        connection_layout.addRow("端口:", self.port_input)

        # 数据库名
        self.db_name_input = QLineEdit()
        self.db_name_input.setPlaceholderText("例如: modbusdb")
        self.db_name_input.setText("modbusdb")
        connection_layout.addRow("数据库名:", self.db_name_input)

        # 用户名
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("例如: root")
        self.user_input.setText("root")
        connection_layout.addRow("用户名:", self.user_input)

        # 密码
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("例如: CHANGE_ME")
        self.password_input.setText("CHANGE_ME")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        connection_layout.addRow("密码:", self.password_input)

        # 按钮行
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)

        # 从配置加载按钮
        load_config_btn = QPushButton("📄 加载设备配置")
        load_config_btn.setToolTip("从设备配置页面加载数据库配置")
        load_config_btn.clicked.connect(self._load_config_from_device)
        btn_layout.addWidget(load_config_btn)

        # 连接按钮
        self.connect_btn = QPushButton("🔗 连接数据库")
        self.connect_btn.setStyleSheet(
            "QPushButton { background-color: #4CAF50; color: white; font-weight: bold; padding: 4px 10px; }"
        )
        self.connect_btn.clicked.connect(self._connect_manual)
        btn_layout.addWidget(self.connect_btn)

        # 断开按钮
        self.disconnect_btn = QPushButton("❌ 断开连接")
        self.disconnect_btn.setStyleSheet(
            "QPushButton { background-color: #f44336; color: white; font-weight: bold; padding: 4px 10px; }"
        )
        self.disconnect_btn.clicked.connect(self._disconnect_db)
        self.disconnect_btn.setEnabled(False)
        btn_layout.addWidget(self.disconnect_btn)

        connection_layout.addRow(btn_layout)
        left_layout.addWidget(connection_group)

        # 数据库连接状态 + 刷新按钮 合并到一行
        status_row = QHBoxLayout()
        self.db_status_label = QLabel("数据库状态: 未连接")
        self.db_status_label.setStyleSheet(
            "font-weight: bold; color: #666; padding: 2px;"
        )
        status_row.addWidget(self.db_status_label)
        status_row.addStretch()
        refresh_btn = QPushButton("🔄 刷新")
        refresh_btn.setToolTip("刷新数据库结构")
        refresh_btn.clicked.connect(self._refresh_tree)
        status_row.addWidget(refresh_btn)
        left_layout.addLayout(status_row)

        # 树状图
        self.tree_widget = QTreeWidget()
        self.tree_widget.setHeaderLabel("数据库结构")
        self.tree_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.tree_widget.itemClicked.connect(self._on_tree_item_clicked)
        # 采用原生样式，不设置固定颜色
        self.tree_widget.setStyleSheet("")
        left_layout.addWidget(self.tree_widget, 1)

        self.splitter.addWidget(left_widget)

        # ===== 右侧：数据显示区域 =====
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 4, 4, 4)
        right_layout.setSpacing(4)

        # 数据表标题
        self.data_title_label = QLabel("请选择左侧的数据库、超级表或子表查看数据")
        self.data_title_label.setStyleSheet("font-weight: bold; padding: 2px;")
        right_layout.addWidget(self.data_title_label)

        # 数据表格
        self.data_table = QTableWidget()
        self.data_table.setColumnCount(0)
        self.data_table.setRowCount(0)
        # 采用原生样式，不设置固定颜色
        self.data_table.setStyleSheet("")
        self.data_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.data_table.setAlternatingRowColors(True)
        self.data_table.horizontalHeader().setStretchLastSection(True)
        # 启用多选模式（支持Ctrl/Shift多选）
        self.data_table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        # 设置右键菜单
        self.data_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.data_table.customContextMenuRequested.connect(
            self._show_table_context_menu
        )
        right_layout.addWidget(self.data_table, 1)

        # 记录数显示
        self.record_count_label = QLabel("")
        self.record_count_label.setStyleSheet("color: #666; padding: 2px;")
        right_layout.addWidget(self.record_count_label)

        self.splitter.addWidget(right_widget)

        # 初始化当前表信息（用于删除操作）
        self.current_table_name = None
        self.current_database = None
        self.current_table_type = None

        # 设置分割器比例
        self.splitter.setSizes([320, 720])

    def _load_config_from_device(self):
        """从设备配置页面加载数据库配置"""
        config = self._get_db_config()
        if config:
            self.ip_input.setText(config.get("ip", ""))
            self.port_input.setText(str(config.get("port", "6030")))
            self.db_name_input.setText(config.get("database", "modbusdb"))
            self.user_input.setText(config.get("user", "root"))
            self.password_input.setText(config.get("password", "CHANGE_ME"))
            self.db_status_label.setText("数据库状态: 已从设备配置加载")
            self.db_status_label.setStyleSheet(
                "font-weight: bold; color: #2196F3; padding: 5px;"
            )
        else:
            QMessageBox.warning(
                self, "提示", "未找到设备配置中的数据库配置，请先配置设备页面"
            )

    def _connect_manual(self):
        """手动连接数据库"""
        # 从输入框获取配置
        ip = self.ip_input.text().strip()
        port = self.port_input.text().strip()
        database = self.db_name_input.text().strip()
        user = self.user_input.text().strip()
        password = self.password_input.text().strip()

        # 验证输入
        if not ip:
            QMessageBox.warning(self, "警告", "请输入IP地址")
            return
        if not port:
            QMessageBox.warning(self, "警告", "请输入端口")
            return
        if not database:
            QMessageBox.warning(self, "警告", "请输入数据库名")
            return

        try:
            port = int(port)
        except ValueError:
            QMessageBox.warning(self, "警告", "端口必须是数字")
            return

        # 保存当前配置
        self.current_db_config = {
            "ip": ip,
            "port": port,
            "database": database,
            "user": user,
            "password": password,
        }

        self.db_status_label.setText(f"数据库状态: 正在连接 {ip}:{port}...")
        self.db_status_label.setStyleSheet(
            "font-weight: bold; color: #FF9800; padding: 5px;"
        )

        # 禁用连接按钮，防止重复点击
        self.connect_btn.setEnabled(False)

        # 使用 DBConnectGuard 启动带超时的连接探针
        if self.db_connect_guard is None:
            self.db_connect_guard = DBConnectGuard(self)
            self.db_connect_guard.connection_result.connect(self._on_db_connected_guard)
        self.db_connect_guard.start_probe(self.current_db_config, timeout=10.0)

    def _disconnect_db(self):
        """断开数据库连接"""
        # 取消任何活动的连接探针
        if self.db_connect_guard and self.db_connect_guard.is_active():
            self.db_connect_guard.cancel_probe()
            
        if self.db_client:
            try:
                self.db_client.close()
                logger.info("【数据库管理】数据库连接已断开")
            except Exception as e:
                logger.error(f"【数据库管理】Database disconnect failed: {e}")
            self.db_client = None

        self.tree_widget.clear()
        self.data_table.clear()
        self.data_table.setRowCount(0)
        self.data_table.setColumnCount(0)
        self.data_title_label.setText("请选择左侧的数据库、超级表或子表查看数据")
        self.record_count_label.setText("")

        self.db_status_label.setText("数据库状态: 已断开")
        self.db_status_label.setStyleSheet(
            "font-weight: bold; color: #666; padding: 5px;"
        )

        self.connect_btn.setEnabled(True)
        self.disconnect_btn.setEnabled(False)

        # 清空输入框的只读状态
        self._set_inputs_enabled(True)

    def _set_inputs_enabled(self, enabled: bool):
        """设置输入框的启用/禁用状态"""
        self.ip_input.setEnabled(enabled)
        self.port_input.setEnabled(enabled)
        self.db_name_input.setEnabled(enabled)
        self.user_input.setEnabled(enabled)
        self.password_input.setEnabled(enabled)

    def _connect_db_async(self):
        """异步连接数据库（不阻塞UI）- 用于自动连接"""
        # 不再自动连接，改为显示提示
        self.db_status_label.setText("数据库状态: 请手动连接或加载设备配置")
        self.db_status_label.setStyleSheet(
            "font-weight: bold; color: #666; padding: 5px;"
        )

    def _on_db_connected_guard(self, success: bool, message: str):
        """DBConnectGuard 连接结果的回调（支持过期结果保护）"""
        # 仅在组件已销毁时忽略结果。
        # 注意：不能用 isVisible() 判断——切换到其它标签页时本页 isVisible() 为 False，
        # 若据此提前返回会导致“连接”按钮一直处于禁用状态而无法恢复（软锁死）。
        try:
            import sip
            if sip.isdeleted(self):
                return
        except ImportError:
            pass

        if success:
            # 探针连接成功，现在建立实际的数据库连接
            try:
                import taos

                config = self.current_db_config
                # 探针已在子进程验证过连通性，这里的真实连接通常很快；
                # 仍以忙碌光标提供反馈，并用 finally 确保光标一定恢复。
                # （连接对象仅在 GUI 线程使用，故不放到子线程创建，避免原生句柄跨线程风险）
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    self.db_client = taos.connect(
                        host=config.get("ip", "localhost"),
                        port=config.get("port", 6030),
                        user=config.get("user", "root"),
                        password=config.get("password", "CHANGE_ME"),
                        database=config.get("database", "modbusdb"),
                        timeout=10,
                    )
                finally:
                    QApplication.restoreOverrideCursor()

                self.db_status_label.setText(
                    f"数据库状态: 已连接 ({config.get('ip')}:{config.get('port')})"
                )
                self.db_status_label.setStyleSheet(
                    "font-weight: bold; color: #4CAF50; padding: 5px;"
                )
                logger.info(f"【数据库管理】数据库连接成功: {config.get('ip')}:{config.get('port')}/{config.get('database', 'modbusdb')}")
                # 禁用输入框
                self._set_inputs_enabled(False)
                # 更新按钮状态
                self.connect_btn.setEnabled(False)
                self.disconnect_btn.setEnabled(True)
                # 加载树状图
                self._refresh_tree()
            except Exception as e:
                self.db_status_label.setText(f"数据库状态: 连接失败 - {str(e)}")
                self.db_status_label.setStyleSheet(
                    "font-weight: bold; color: red; padding: 5px;"
                )
                logger.error(f"【数据库管理】数据库连接失败: {e}")
                self.connect_btn.setEnabled(True)
                self.db_client = None
                self._notify_connection_failure("manual_connect", str(e))
        else:
            self.db_status_label.setText(f"数据库状态: 连接失败 - {message}")
            self.db_status_label.setStyleSheet(
                "font-weight: bold; color: red; padding: 5px;"
            )
            logger.error(f"【数据库管理】数据库连接失败: {message}")
            self.connect_btn.setEnabled(True)
            if "已取消" not in str(message):
                self._notify_connection_failure("manual_connect", message)

    def _notify_connection_failure(self, stage: str, message: str):
        if self.alarm_callback:
            try:
                self.alarm_callback(
                    {
                        "type": "disconnected",
                        "stage": stage,
                        "message": message,
                        "source": "database_manager",
                        **(self.current_db_config or {}),
                    }
                )
            except Exception as e:
                logger.warning(f"【数据库管理】数据库告警回调失败: {e}")

    def _get_db_config(self):
        """获取数据库配置"""
        if self.get_config_callback:
            return self.get_config_callback()
        return None

    def _refresh_tree(self):
        """刷新数据库树状结构"""
        self.tree_widget.clear()

        if not self.db_client:
            return

        try:
            cursor = self.db_client.cursor()

            # 获取当前数据库
            database = self.current_db_config.get("database", "modbusdb")

            # 先获取所有数据库列表
            cursor.execute("SHOW DATABASES")
            databases = cursor.fetchall()

            for db in databases:
                db_name = db[0]
                # 跳过系统数据库
                if db_name.lower().startswith(
                    "information_schema"
                ) or db_name.lower().startswith("performance_schema"):
                    continue

                # 为每个数据库创建树节点
                db_item = QTreeWidgetItem(self.tree_widget, [f"📁 {db_name}"])
                db_item.setData(
                    0, Qt.ItemDataRole.UserRole, {"type": "database", "name": db_name}
                )

                # 切换到该数据库
                try:
                    safe_db_name = validate_sql_identifier(db_name)
                    cursor.execute(f"USE `{safe_db_name}`")

                    # 获取所有超级表
                    cursor.execute("SHOW STABLES")
                    stables = cursor.fetchall()

                    # 获取所有表（包括超级表、普通表、子表）
                    cursor.execute("SHOW TABLES")
                    all_tables = cursor.fetchall()

                    # 创建超级表名称集合
                    stable_names = {stable[0] for stable in stables}

                    # 查询普通表：不在超级表名称列表中
                    normal_tables = []
                    for table in all_tables:
                        table_name = table[0]
                        if table_name not in stable_names:
                            # 验证是否是普通表（使用DESCRIBE检查是否有TAG列）
                            try:
                                safe_table_name = validate_sql_identifier(table_name)
                                cursor.execute(f"DESCRIBE `{safe_table_name}`")
                                desc = cursor.fetchall()
                                has_tags = any("TAG" in str(row) for row in desc)

                                if not has_tags:
                                    # 有TAG的是子表，没有TAG的是普通表
                                    normal_tables.append(table_name)
                            except Exception:
                                # DESCRIBE失败，可能是系统表，暂时算作普通表
                                normal_tables.append(table_name)

                    # 优先显示超级表
                    if stables:
                        for stable in stables:
                            stable_name = stable[0]
                            stable_item = QTreeWidgetItem(
                                db_item, [f"📋 {stable_name}"]
                            )
                            stable_item.setData(
                                0,
                                Qt.ItemDataRole.UserRole,
                                {
                                    "type": "stable",
                                    "name": stable_name,
                                    "database": db_name,
                                },
                            )

                            # 获取该超级表的所有子表
                            try:
                                # 使用DISTINCT关键字去除重复的子表名称
                                cursor.execute(
                                    f"SELECT DISTINCT TBNAME FROM `{stable_name}`"
                                )
                                tables = cursor.fetchall()
                                for table in tables:
                                    table_name = table[0]
                                    table_item = QTreeWidgetItem(
                                        stable_item, [f"📄 {table_name}"]
                                    )
                                    table_item.setData(
                                        0,
                                        Qt.ItemDataRole.UserRole,
                                        {
                                            "type": "table",
                                            "name": table_name,
                                            "stable": stable_name,
                                            "database": db_name,
                                        },
                                    )

                                # 如果没有子表，显示提示
                                if not tables:
                                    no_child = QTreeWidgetItem(
                                        stable_item, ["(无子表)"]
                                    )
                                    no_child.setData(0, Qt.ItemDataRole.UserRole, None)

                            except Exception as e:
                                # 如果查询失败，可能是因为没有子表
                                error_item = QTreeWidgetItem(
                                    stable_item, [f"⚠️ 无法获取子表: {str(e)}"]
                                )
                                error_item.setData(0, Qt.ItemDataRole.UserRole, None)

                    # 然后显示普通表
                    if normal_tables:
                        for table_name in normal_tables:
                            table_item = QTreeWidgetItem(db_item, [f"📊 {table_name}"])
                            table_item.setData(
                                0,
                                Qt.ItemDataRole.UserRole,
                                {
                                    "type": "normal_table",
                                    "name": table_name,
                                    "database": db_name,
                                },
                            )

                    # 如果既没有超级表也没有普通表
                    if not stables and not normal_tables:
                        empty_item = QTreeWidgetItem(db_item, ["(数据库为空)"])
                        empty_item.setData(0, Qt.ItemDataRole.UserRole, None)

                except Exception as e:
                    error_item = QTreeWidgetItem(db_item, [f"⚠️ 错误: {str(e)}"])
                    error_item.setData(0, Qt.ItemDataRole.UserRole, None)

                # 展开当前数据库
                if db_name == database:
                    db_item.setExpanded(True)

            # 切换回原数据库
            if database:
                safe_database = validate_sql_identifier(database)
                cursor.execute(f"USE `{safe_database}`")

        except Exception as e:
            import traceback

            QMessageBox.critical(
                self, "错误", f"刷新数据库结构失败: {str(e)}\n{traceback.format_exc()}"
            )

    def _show_context_menu(self, position: QPoint):
        """显示右键菜单"""
        item = self.tree_widget.itemAt(position)
        if not item:
            return

        item_data = item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data:
            return

        menu = QMenu(self)

        item_type = item_data.get("type")

        if item_type == "database":
            # 数据库级别菜单
            add_stable_action = QAction("➕ 添加超级表", self)
            add_stable_action.triggered.connect(lambda: self._add_stable())
            menu.addAction(add_stable_action)

            refresh_action = QAction("🔄 刷新", self)
            refresh_action.triggered.connect(self._refresh_tree)
            menu.addAction(refresh_action)

        elif item_type == "stable":
            # 超级表级别菜单
            stable_name = item_data.get("name")

            add_table_action = QAction("➕ 添加子表", self)
            add_table_action.triggered.connect(lambda: self._add_table(stable_name))
            menu.addAction(add_table_action)

            delete_action = QAction("🗑️ 删除超级表", self)
            delete_action.triggered.connect(
                lambda: self._delete_stable(item, stable_name)
            )
            menu.addAction(delete_action)

        elif item_type == "table":
            # 子表级别菜单
            table_name = item_data.get("name")

            delete_action = QAction("🗑️ 删除子表", self)
            delete_action.triggered.connect(
                lambda: self._delete_table(item, table_name)
            )
            menu.addAction(delete_action)

        elif item_type == "normal_table":
            # 普通表级别菜单
            table_name = item_data.get("name")

            delete_action = QAction("🗑️ 删除普通表", self)
            delete_action.triggered.connect(
                lambda: self._delete_normal_table(item, table_name)
            )
            menu.addAction(delete_action)

        menu.exec(self.tree_widget.viewport().mapToGlobal(position))

    def _on_tree_item_clicked(self, item: QTreeWidgetItem, column: int):
        """树节点点击事件"""
        item_data = item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data:
            return

        item_type = item_data.get("type")
        name = item_data.get("name")
        database = item_data.get("database")

        if item_type == "table":
            self._load_table_data(name, database)
        elif item_type == "stable":
            self._load_stable_data(name, database)
        elif item_type == "normal_table":
            # 普通表数据加载
            self._load_normal_table_data(name, database)

    def _load_table_data(self, table_name: str, database: str = None):
        """加载子表最新100条数据"""
        if not self.db_client:
            return

        try:
            cursor = self.db_client.cursor()

            # 切换到对应的数据库
            if database:
                database = validate_sql_identifier(database)
                cursor.execute(f"USE `{database}`")

            table_name = validate_sql_identifier(table_name)
            cursor.execute(f"SELECT * FROM `{table_name}` ORDER BY ts DESC LIMIT 100")

            # 获取列名
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            title = f"子表: {table_name}"
            if database:
                title += f" (数据库: {database})"
            self._display_data(
                columns,
                rows,
                title,
                table_name=table_name,
                database=database,
                table_type="table",
            )

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载数据失败: {str(e)}")

    def _load_normal_table_data(self, table_name: str, database: str = None):
        """加载普通表最新100条数据"""
        if not self.db_client:
            return

        try:
            cursor = self.db_client.cursor()

            # 切换到对应的数据库
            if database:
                database = validate_sql_identifier(database)
                cursor.execute(f"USE `{database}`")

            table_name = validate_sql_identifier(table_name)
            cursor.execute(f"SELECT * FROM `{table_name}` ORDER BY ts DESC LIMIT 100")

            # 获取列名
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            title = f"普通表: {table_name}"
            if database:
                title += f" (数据库: {database})"
            self._display_data(
                columns,
                rows,
                title,
                table_name=table_name,
                database=database,
                table_type="normal_table",
            )

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载数据失败: {str(e)}")

    def _load_stable_data(self, stable_name: str, database: str = None):
        """加载超级表最新100条数据"""
        if not self.db_client:
            return

        try:
            cursor = self.db_client.cursor()

            # 切换到对应的数据库
            if database:
                database = validate_sql_identifier(database)
                cursor.execute(f"USE `{database}`")

            stable_name = validate_sql_identifier(stable_name)
            cursor.execute(f"SELECT * FROM `{stable_name}` ORDER BY ts DESC LIMIT 100")

            # 获取列名
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            title = f"超级表: {stable_name}"
            if database:
                title += f" (数据库: {database})"
            self._display_data(
                columns,
                rows,
                title,
                table_name=stable_name,
                database=database,
                table_type="stable",
            )

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载数据失败: {str(e)}")

    def _display_data(
        self,
        columns: list,
        rows: list,
        title: str,
        table_name: str = None,
        database: str = None,
        table_type: str = None,
    ):
        """在表格中显示数据"""
        self.data_title_label.setText(f"{title} (最新 {len(rows)} 条)")

        # 保存当前表信息（用于删除操作）
        self.current_table_name = table_name
        self.current_database = database
        self.current_table_type = table_type

        # 设置表格
        self.data_table.clear()
        self.data_table.setColumnCount(len(columns))
        self.data_table.setRowCount(len(rows))
        self.data_table.setHorizontalHeaderLabels(columns)

        # 填充数据
        for row_idx, row in enumerate(rows):
            for col_idx, value in enumerate(row):
                if value is None:
                    display_value = "NULL"
                elif isinstance(value, bytes):
                    display_value = value.decode("utf-8", errors="ignore")
                else:
                    display_value = str(value)

                item = QTableWidgetItem(display_value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)  # 只读
                self.data_table.setItem(row_idx, col_idx, item)

        # 调整列宽
        self.data_table.resizeColumnsToContents()
        for i in range(len(columns)):
            if self.data_table.columnWidth(i) > 300:
                self.data_table.setColumnWidth(i, 300)

        self.record_count_label.setText(f"共 {len(rows)} 条记录")

    def _delete_table(self, item: QTreeWidgetItem, table_name: str):
        """删除子表"""
        item_data = item.data(0, Qt.ItemDataRole.UserRole)
        database = item_data.get("database") if item_data else None

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除子表 '{table_name}' 吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                cursor = self.db_client.cursor()

                # 切换到对应的数据库
                if database:
                    database = validate_sql_identifier(database)
                    cursor.execute(f"USE `{database}`")

                table_name = validate_sql_identifier(table_name)
                cursor.execute(f"DROP TABLE IF EXISTS `{table_name}`")

                # 从树中移除
                parent = item.parent()
                if parent:
                    parent.removeChild(item)

                QMessageBox.information(self, "成功", f"子表 '{table_name}' 已删除")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除失败: {str(e)}")

    def _delete_stable(self, item: QTreeWidgetItem, stable_name: str):
        """删除超级表"""
        item_data = item.data(0, Qt.ItemDataRole.UserRole)
        database = item_data.get("database") if item_data else None

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除超级表 '{stable_name}' 吗？\n该超级表下的所有子表也将被删除！\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                cursor = self.db_client.cursor()

                # 切换到对应的数据库
                if database:
                    database = validate_sql_identifier(database)
                    cursor.execute(f"USE `{database}`")

                stable_name = validate_sql_identifier(stable_name)
                cursor.execute(f"DROP STABLE IF EXISTS `{stable_name}`")

                # 从树中移除
                parent = item.parent()
                if parent:
                    parent.removeChild(item)

                # 清空数据表
                self.data_table.clear()
                self.data_table.setRowCount(0)
                self.data_table.setColumnCount(0)
                self.data_title_label.setText(
                    "请选择左侧的数据库、超级表或子表查看数据"
                )
                self.record_count_label.setText("")

                QMessageBox.information(self, "成功", f"超级表 '{stable_name}' 已删除")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除失败: {str(e)}")

    def _delete_normal_table(self, item: QTreeWidgetItem, table_name: str):
        """删除普通表"""
        item_data = item.data(0, Qt.ItemDataRole.UserRole)
        database = item_data.get("database") if item_data else None

        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除普通表 '{table_name}' 吗？\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            try:
                cursor = self.db_client.cursor()

                # 切换到对应的数据库
                if database:
                    database = validate_sql_identifier(database)
                    cursor.execute(f"USE `{database}`")

                table_name = validate_sql_identifier(table_name)
                cursor.execute(f"DROP TABLE IF EXISTS `{table_name}`")

                # 从树中移除
                parent = item.parent()
                if parent:
                    parent.removeChild(item)

                # 清空数据表
                self.data_table.clear()
                self.data_table.setRowCount(0)
                self.data_table.setColumnCount(0)
                self.data_title_label.setText(
                    "请选择左侧的数据库、超级表或子表查看数据"
                )
                self.record_count_label.setText("")

                QMessageBox.information(self, "成功", f"普通表 '{table_name}' 已删除")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"删除失败: {str(e)}")

    # ========================
    # 数据表格右键菜单 - 删除记录功能
    # ========================
    def _show_table_context_menu(self, position: QPoint):
        """显示数据表格右键菜单"""
        if not self.current_table_name or not self.db_client:
            return

        # 获取点击位置的行
        row = self.data_table.rowAt(position.y())
        if row < 0 and not self.data_table.selectedItems():
            return

        menu = QMenu(self)

        # 获取选中的行数
        selected_rows = set()
        for item in self.data_table.selectedItems():
            selected_rows.add(item.row())

        if len(selected_rows) > 1:
            # 多条删除
            delete_action = QAction(f"🗑️ 删除选中记录 ({len(selected_rows)}条)", self)
            delete_action.triggered.connect(self._delete_selected_rows)
            menu.addAction(delete_action)
        else:
            # 单条删除
            delete_action = QAction("🗑️ 删除当前行", self)
            delete_action.triggered.connect(self._delete_single_row)
            menu.addAction(delete_action)

        menu.addSeparator()

        # 复制功能
        copy_cell_action = QAction("📋 复制单元格", self)
        copy_cell_action.triggered.connect(self._copy_cell)
        menu.addAction(copy_cell_action)

        copy_row_action = QAction("📋 复制整行", self)
        copy_row_action.triggered.connect(self._copy_row)
        menu.addAction(copy_row_action)

        menu.addSeparator()

        refresh_action = QAction("🔄 刷新数据", self)
        refresh_action.triggered.connect(self._refresh_table_data)
        menu.addAction(refresh_action)

        menu.exec(self.data_table.viewport().mapToGlobal(position))

    def _get_selected_timestamps(self) -> list:
        """获取选中行的时间戳列表"""
        timestamps = []
        selected_rows = set()

        for item in self.data_table.selectedItems():
            selected_rows.add(item.row())

        for row in sorted(selected_rows):
            ts_item = self.data_table.item(row, 0)
            if ts_item:
                timestamps.append(ts_item.text())

        return timestamps

    def _delete_single_row(self):
        """删除单条记录"""
        timestamps = self._get_selected_timestamps()
        if not timestamps:
            QMessageBox.warning(self, "警告", "请选择要删除的记录")
            return

        self._execute_delete(timestamps[:1])

    def _delete_selected_rows(self):
        """删除选中的多条记录"""
        timestamps = self._get_selected_timestamps()
        if not timestamps:
            QMessageBox.warning(self, "警告", "请选择要删除的记录")
            return

        # 确认对话框
        msg = f"确定要删除 {len(timestamps)} 条记录吗？\n\n"
        msg += f"表名: {self.current_table_name}\n"
        if self.current_database:
            msg += f"数据库: {self.current_database}\n"
        msg += f"\n第一条: {timestamps[0]}\n"
        if len(timestamps) > 1:
            msg += f"最后一条: {timestamps[-1]}\n"
        msg += "\n⚠️ 此操作不可恢复！"

        reply = QMessageBox.question(
            self,
            "确认删除",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            self._execute_delete(timestamps)

    def _execute_delete(self, timestamps: list):
        """执行安全的批量删除操作
        
        流程：
        1. 验证数据库名、表名标识符
        2. 验证所有时间戳格式
        3. 构建并执行单条批量 DELETE SQL
        4. 失败时刷新表格数据
        """
        if not self.db_client or not self.current_table_name:
            return

        # 步骤1: 验证标识符
        try:
            from modbus_collector.utils import (
                validate_sql_identifier,
                validate_timestamps,
                build_delete_time_window,
                build_bulk_delete_sql,
            )
        except ImportError:
            QMessageBox.critical(self, "错误", "无法加载验证模块")
            return

        try:
            database = self.current_database or "modbusdb"
            safe_db = validate_sql_identifier(database)
            safe_table = validate_sql_identifier(self.current_table_name)
        except ValueError as e:
            QMessageBox.critical(self, "验证失败", f"标识符验证错误:\n{str(e)}")
            return

        # 步骤2: 验证时间戳
        valid_timestamps, invalid_timestamps = validate_timestamps(timestamps)
        
        if invalid_timestamps:
            QMessageBox.warning(
                self,
                "时间戳验证失败",
                f"以下 {len(invalid_timestamps)} 个时间戳格式无效:\n" +
                "\n".join(invalid_timestamps[:5]) +
                ("\n..." if len(invalid_timestamps) > 5 else "")
            )
            return
            
        if not valid_timestamps:
            QMessageBox.warning(self, "警告", "没有有效的时间戳可删除")
            return

        # 步骤3: 构建并执行批量删除 SQL
        try:
            cursor = self.db_client.cursor()
            
            # 切换到对应数据库
            cursor.execute(f"USE `{safe_db}`")
            unique_timestamps = list(dict.fromkeys(valid_timestamps))
            delete_start_ts, delete_end_ts = build_delete_time_window(unique_timestamps)
            escaped_start = delete_start_ts.replace("'", "''")
            escaped_end = delete_end_ts.replace("'", "''")
            count_sql = (
                f"SELECT COUNT(*) FROM `{safe_db}`.`{safe_table}` "
                f"WHERE ts >= '{escaped_start}' AND ts <= '{escaped_end}'"
            )
            cursor.execute(count_sql)
            count_row = cursor.fetchone()
            rows_in_window = (
                int(count_row[0]) if count_row and count_row[0] is not None else 0
            )

            if rows_in_window != len(unique_timestamps):
                QMessageBox.warning(
                    self,
                    "无法安全删除",
                    "TDengine 删除必须使用明确的时间窗口。\n\n"
                    f"当前选中记录: {len(unique_timestamps)} 条\n"
                    f"时间窗口内实际记录: {rows_in_window} 条\n\n"
                    "该时间窗口内还有未选中的记录，为避免误删除，本次操作已取消。\n"
                    "请改为逐条删除，或只在没有额外记录的连续时间范围内执行删除。",
                )
                return
            
            # 构建单条批量 DELETE SQL
            delete_sql = build_bulk_delete_sql(safe_db, safe_table, unique_timestamps)
            
            # 执行删除
            cursor.execute(delete_sql)
            
            # 获取实际删除的行数（如果驱动支持）
            deleted_count = len(unique_timestamps)

            QMessageBox.information(
                self,
                "删除成功",
                f"成功删除 {deleted_count} 条记录\n\n表: {self.current_table_name}",
            )

            # 步骤4: 刷新数据
            self._refresh_table_data()

        except Exception as e:
            QMessageBox.critical(self, "删除失败", f"删除记录时出错:\n{str(e)}")
            # 删除失败后刷新表格，确保显示最新状态
            self._refresh_table_data()

    def _refresh_table_data(self):
        """刷新当前表格数据"""
        if not self.current_table_name:
            return

        try:
            if self.current_table_type == "table":
                self._load_table_data(self.current_table_name, self.current_database)
            elif self.current_table_type == "normal_table":
                self._load_normal_table_data(
                    self.current_table_name, self.current_database
                )
            elif self.current_table_type == "stable":
                self._load_stable_data(self.current_table_name, self.current_database)
        except Exception as e:
            QMessageBox.critical(self, "错误", f"刷新数据失败: {str(e)}")

    def _copy_cell(self):
        """复制当前单元格内容"""
        item = self.data_table.currentItem()
        if item:
            clipboard = QApplication.clipboard()
            clipboard.setText(item.text())

    def _copy_row(self):
        """复制整行数据"""
        current_row = self.data_table.currentRow()
        if current_row < 0:
            return

        row_data = []
        for col in range(self.data_table.columnCount()):
            item = self.data_table.item(current_row, col)
            if item:
                row_data.append(item.text())

        if row_data:
            clipboard = QApplication.clipboard()
            clipboard.setText("\t".join(row_data))

    def _add_table(self, stable_name: str):
        """添加子表"""
        dialog = QDialog(self)
        dialog.setWindowTitle(f"添加子表到 {stable_name}")
        dialog.setMinimumWidth(400)

        layout = QFormLayout(dialog)

        table_name_input = QLineEdit()
        layout.addRow("子表名称:", table_name_input)

        tags_input = QLineEdit()
        tags_input.setPlaceholderText("例如: 'device1', '198.51.100.1', 502, ...")
        layout.addRow("标签值 (逗号分隔):", tags_input)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            table_name = table_name_input.text().strip()
            tags = tags_input.text().strip()

            if not table_name:
                QMessageBox.warning(self, "警告", "请输入子表名称")
                return

            try:
                from modbus_collector.utils import validate_sql_identifier

                validate_sql_identifier(table_name)
                validate_sql_identifier(stable_name)
                # 对标签值进行转义处理，防止注入
                safe_tags = tags.replace("'", "''")
                cursor = self.db_client.cursor()
                sql = f"CREATE TABLE `{table_name}` USING `{stable_name}` TAGS ({safe_tags})"
                cursor.execute(sql)

                # 刷新树
                self._refresh_tree()

                QMessageBox.information(self, "成功", f"子表 '{table_name}' 创建成功")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"创建失败: {str(e)}")

    def _add_stable(self):
        """添加超级表"""
        dialog = QDialog(self)
        dialog.setWindowTitle("添加超级表")
        dialog.setMinimumWidth(500)

        layout = QFormLayout(dialog)

        stable_name_input = QLineEdit()
        layout.addRow("超级表名称:", stable_name_input)

        fields_input = QLineEdit()
        fields_input.setPlaceholderText("例如: ts TIMESTAMP, value FLOAT, status INT")
        layout.addRow("字段定义:", fields_input)

        tags_input = QLineEdit()
        tags_input.setPlaceholderText("例如: device_id NCHAR(64), ip_addr NCHAR(15)")
        layout.addRow("标签定义:", tags_input)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            stable_name = stable_name_input.text().strip()
            fields = fields_input.text().strip()
            tags = tags_input.text().strip()

            if not stable_name or not fields or not tags:
                QMessageBox.warning(self, "警告", "请填写所有字段")
                return

            try:
                from modbus_collector.utils import validate_sql_identifier

                validate_sql_identifier(stable_name)
                # 验证每个字段定义中的标识符
                for part in fields.split(","):
                    tokens = part.strip().split()
                    if tokens:
                        validate_sql_identifier(tokens[0])
                for part in tags.split(","):
                    tokens = part.strip().split()
                    if tokens:
                        validate_sql_identifier(tokens[0])
                cursor = self.db_client.cursor()
                sql = f"CREATE STABLE `{stable_name}` ({fields}) TAGS ({tags})"
                cursor.execute(sql)

                # 刷新树
                self._refresh_tree()

                QMessageBox.information(
                    self, "成功", f"超级表 '{stable_name}' 创建成功"
                )
            except Exception as e:
                QMessageBox.critical(self, "错误", f"创建失败: {str(e)}")

    def refresh_connection(self):
        """刷新数据库连接"""
        if self.db_client:
            try:
                self.db_client.close()
                logger.info("【数据库管理】刷新连接时关闭旧连接")
            except Exception as e:
                logger.error(f"【数据库管理】Database client close failed during refresh: {e}")
            self.db_client = None

        if self.current_db_config:
            # 如果已有配置，使用手动连接
            self._connect_manual()
        else:
            QMessageBox.information(self, "提示", "请先配置并连接数据库")


class TDengineBackupTaskThread(QThread):
    task_result = pyqtSignal(str, object)
    progress_signal = pyqtSignal(str)

    def __init__(
        self,
        title: str,
        action_name: str,
        ssh_config: dict,
        db_config: dict,
        local_app_dir: str,
        action_args: tuple = None,
    ):
        super().__init__()
        self.title = title
        self.action_name = action_name
        self.ssh_config = ssh_config
        self.db_config = db_config
        self.local_app_dir = local_app_dir
        self.action_args = action_args or ()

    def run(self):
        manager = None
        try:
            import logging
            logger = logging.getLogger("ModbusTool.backup_task")
            logger.info(f"【备份任务】开始执行: {self.title} / {self.action_name}")
            from tdengine_backup_manager import TDengineBackupManager

            manager = TDengineBackupManager(
                self.ssh_config,
                self.db_config,
                self.local_app_dir,
                progress_callback=lambda msg: self.progress_signal.emit(msg),
            )
            logger.info("【备份任务】TDengineBackupManager 初始化完成")
            action = getattr(manager, self.action_name)
            logger.info(f"【备份任务】准备调用方法: {self.action_name}")
            result = action(*self.action_args)
            logger.info(f"【备份任务】方法执行完成，结果: {result.get('ok') if isinstance(result, dict) else 'unknown'}")
            self.task_result.emit(self.title, result)
        except ImportError as e:
            self.task_result.emit(self.title, {"ok": False, "error": f"导入失败: {e}，请确认 paramiko 已安装"})
        except AttributeError as e:
            self.task_result.emit(self.title, {"ok": False, "error": f"方法不存在: {self.action_name} - {e}"})
        except Exception as e:
            import traceback
            self.task_result.emit(self.title, {"ok": False, "error": f"{e}\n{traceback.format_exc()}"})
        finally:
            if manager:
                manager.close()


class BackupScheduleDialog(QDialog):

    def __init__(self, parent=None, current_config=None):
        super().__init__(parent)
        self.setWindowTitle("自动备份周期设置")
        self.setMinimumSize(440, 300)
        self.setModal(True)

        self.current_config = current_config or {}
        self._setup_ui()
        self._load_config()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        title = QLabel("⏱ 自动备份周期配置")
        title.setStyleSheet("font-size: 13pt; font-weight: bold;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        form = QFormLayout()
        form.setContentsMargins(6, 8, 6, 6)
        form.setVerticalSpacing(4)
        form.setHorizontalSpacing(6)

        self.enabled_cb = QCheckBox("启用自动备份")
        self.enabled_cb.toggled.connect(self._update_next_label)
        form.addRow(self.enabled_cb)

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("间隔时间", "interval")
        self.mode_combo.addItem("每日定时", "daily")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        form.addRow("调度模式:", self.mode_combo)

        self.interval_widget = QWidget()
        interval_layout = QHBoxLayout(self.interval_widget)
        interval_layout.setContentsMargins(0, 0, 0, 0)
        interval_layout.setSpacing(4)

        self.interval_days_sb = QSpinBox()
        self.interval_days_sb.setRange(0, 365)
        self.interval_days_sb.setSuffix(" 天")
        self.interval_days_sb.valueChanged.connect(self._update_next_label)
        interval_layout.addWidget(QLabel("每"))
        interval_layout.addWidget(self.interval_days_sb)

        self.interval_hours_sb = QSpinBox()
        self.interval_hours_sb.setRange(0, 23)
        self.interval_hours_sb.setSuffix(" 小时")
        self.interval_hours_sb.valueChanged.connect(self._update_next_label)
        interval_layout.addWidget(self.interval_hours_sb)

        self.interval_minutes_sb = QSpinBox()
        self.interval_minutes_sb.setRange(0, 59)
        self.interval_minutes_sb.setSuffix(" 分钟")
        self.interval_minutes_sb.valueChanged.connect(self._update_next_label)
        interval_layout.addWidget(self.interval_minutes_sb)
        interval_layout.addWidget(QLabel("起始于"))
        self.interval_start_time_edit = QTimeEdit()
        self.interval_start_time_edit.setDisplayFormat("HH:mm")
        self.interval_start_time_edit.setTime(QTime(0, 0))
        self.interval_start_time_edit.timeChanged.connect(self._update_next_label)
        interval_layout.addWidget(self.interval_start_time_edit)
        interval_layout.addStretch()

        form.addRow("间隔:", self.interval_widget)

        self.daily_widget = QWidget()
        daily_layout = QHBoxLayout(self.daily_widget)
        daily_layout.setContentsMargins(0, 0, 0, 0)
        daily_layout.setSpacing(4)
        daily_layout.addWidget(QLabel("每天"))
        self.daily_time_edit = QTimeEdit()
        self.daily_time_edit.setDisplayFormat("HH:mm")
        self.daily_time_edit.setTime(QTime(3, 0))
        self.daily_time_edit.timeChanged.connect(self._update_next_label)
        daily_layout.addWidget(self.daily_time_edit)
        daily_layout.addStretch()
        form.addRow("定时:", self.daily_widget)

        self.max_backups_sb = QSpinBox()
        self.max_backups_sb.setRange(1, 999)
        self.max_backups_sb.setValue(10)
        self.max_backups_sb.setSuffix(" 份")
        form.addRow("保留备份总数:", self.max_backups_sb)

        self.next_backup_label = QLabel("")
        self.next_backup_label.setStyleSheet("color: #2196F3; font-weight: bold;")
        form.addRow("下次执行:", self.next_backup_label)

        layout.addLayout(form)
        layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)
        btn_layout.addStretch()

        ok_btn = QPushButton("确定")
        ok_btn.setStyleSheet(
            "QPushButton { background-color: #4CAF50; color: white; font-weight: bold; padding: 6px 20px; }"
        )
        ok_btn.clicked.connect(self._on_accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def _load_config(self):
        config = self.current_config
        self.enabled_cb.setChecked(config.get("enabled", False))
        mode = config.get("mode", "interval")
        idx = self.mode_combo.findData(mode)
        if idx >= 0:
            self.mode_combo.setCurrentIndex(idx)
        self.interval_days_sb.setValue(config.get("interval_days", 0))
        self.interval_hours_sb.setValue(config.get("interval_hours", 6))
        self.interval_minutes_sb.setValue(config.get("interval_minutes", 0))
        interval_start_str = config.get("interval_start_time", "00:00")
        try:
            parts = interval_start_str.split(":")
            h, m = int(parts[0]), int(parts[1])
            self.interval_start_time_edit.setTime(QTime(h, m))
        except (ValueError, IndexError):
            pass
        daily_time_str = config.get("daily_time", "03:00")
        try:
            parts = daily_time_str.split(":")
            h, m = int(parts[0]), int(parts[1])
            self.daily_time_edit.setTime(QTime(h, m))
        except (ValueError, IndexError, ImportError):
            pass
        self.max_backups_sb.setValue(config.get("max_backups", 10))
        self._on_mode_changed()
        self._update_next_label()

    def _on_mode_changed(self):
        is_interval = self.mode_combo.currentData() == "interval"
        self.interval_widget.setVisible(is_interval)
        self.daily_widget.setVisible(not is_interval)
        self._update_next_label()

    def _update_next_label(self):
        if not self.enabled_cb.isChecked():
            self.next_backup_label.setText("（未启用）")
            return
        if self.mode_combo.currentData() == "interval":
            days = self.interval_days_sb.value()
            hours = self.interval_hours_sb.value()
            minutes = self.interval_minutes_sb.value()
            if days == 0 and hours == 0 and minutes == 0:
                self.next_backup_label.setText("间隔不能为0")
                return
            total_secs = days * 86400 + hours * 3600 + minutes * 60
            next_ts = self._calc_interval_next(days, hours, minutes, total_secs)
            self.next_backup_label.setText(
                f"{next_ts.strftime('%Y-%m-%d %H:%M:%S')}（每{self._format_interval(days, hours, minutes)}）"
            )
        else:
            t = self.daily_time_edit.time()
            now = datetime.now()
            next_ts = now.replace(hour=t.hour(), minute=t.minute(), second=0, microsecond=0)
            if next_ts <= now:
                next_ts += timedelta(days=1)
            self.next_backup_label.setText(
                f"{next_ts.strftime('%Y-%m-%d %H:%M:%S')}（每天）"
            )

    def _calc_interval_next(self, days, hours, minutes, total_secs):
        t = self.interval_start_time_edit.time()
        now = datetime.now()
        base = now.replace(hour=t.hour(), minute=t.minute(), second=0, microsecond=0)
        if base <= now:
            periods = ((now - base).total_seconds() + total_secs - 1) // total_secs
            base += timedelta(seconds=periods * total_secs)
        return base

    @staticmethod
    def _format_interval(days, hours, minutes):
        parts = []
        if days > 0:
            parts.append(f"{days}天")
        if hours > 0:
            parts.append(f"{hours}小时")
        if minutes > 0:
            parts.append(f"{minutes}分钟")
        return "".join(parts) if parts else "0"

    def _on_accept(self):
        if self.enabled_cb.isChecked():
            is_interval = self.mode_combo.currentData() == "interval"
            if is_interval:
                days = self.interval_days_sb.value()
                hours = self.interval_hours_sb.value()
                minutes = self.interval_minutes_sb.value()
                if days == 0 and hours == 0 and minutes == 0:
                    QMessageBox.warning(self, "输入错误", "间隔时间不能全部为0")
                    return
        self.accept()

    def get_config(self):
        return {
            "enabled": self.enabled_cb.isChecked(),
            "mode": self.mode_combo.currentData(),
            "interval_days": self.interval_days_sb.value(),
            "interval_hours": self.interval_hours_sb.value(),
            "interval_minutes": self.interval_minutes_sb.value(),
            "interval_start_time": self.interval_start_time_edit.time().toString("HH:mm"),
            "daily_time": self.daily_time_edit.time().toString("HH:mm"),
            "max_backups": self.max_backups_sb.value(),
        }


class TDengineBackupRepairWidget(QWidget):

    def __init__(self, parent=None, get_config_callback=None):
        super().__init__(parent)
        self.get_config_callback = get_config_callback
        self.current_db_config = {}
        self.current_task = None
        self.app_dir = app_dir
        self.schedule_config = {}
        self.schedule_timer = None
        self._last_auto_backup_ts = None
        self._auto_backup_lock = False
        self._setup_ui()
        QTimer.singleShot(0, self._load_schedule_config)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # ===== 顶部并排：备份历史（左）+ 操作按钮（右） =====
        top_h = QHBoxLayout()
        top_h.setSpacing(8)

        backup_list_group = QGroupBox("备份历史（远程服务器）")
        backup_list_group.setMaximumHeight(150)
        backup_list_layout = QVBoxLayout(backup_list_group)
        backup_list_layout.setContentsMargins(6, 6, 6, 4)
        backup_list_layout.setSpacing(3)
        self.backup_list = QListWidget()
        self.backup_list.setMinimumHeight(60)
        self.backup_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.backup_list.customContextMenuRequested.connect(self._on_backup_list_context_menu)
        refresh_btn = QPushButton("刷新备份列表")
        refresh_btn.clicked.connect(self.refresh_backup_list)
        backup_list_layout.addWidget(self.backup_list)

        schedule_row = QHBoxLayout()
        schedule_row.setSpacing(6)
        schedule_row.addWidget(refresh_btn)
        self.schedule_btn = QPushButton("⏱ 备份周期")
        self.schedule_btn.setMinimumHeight(28)
        self.schedule_btn.clicked.connect(self._open_schedule_dialog)
        schedule_row.addWidget(self.schedule_btn)
        self.schedule_status_label = QLabel("自动备份: 未启用")
        self.schedule_status_label.setStyleSheet("color: #666; padding: 2px;")
        schedule_row.addWidget(self.schedule_status_label)
        schedule_row.addStretch()
        backup_list_layout.addLayout(schedule_row)

        self.disk_space_label = QLabel("磁盘空间: 加载中...")
        self.disk_space_label.setStyleSheet("color: #888; font-size: 10pt; padding: 1px;")
        backup_list_layout.addWidget(self.disk_space_label)
        top_h.addWidget(backup_list_group, 1)

        action_group = QGroupBox("诊断、备份与修复")
        action_group.setMaximumHeight(150)
        action_grid = QGridLayout(action_group)
        action_grid.setContentsMargins(6, 6, 6, 4)
        action_grid.setHorizontalSpacing(6)
        action_grid.setVerticalSpacing(3)

        btns = [
            ("taos 服务检测", self.diagnose_all),
            ("重启 taosd", self.restart_service),
            ("立即备份当前库", self.backup_database),
            ("安全恢复备份", self.restore_backup),
            ("⚠ 强制格式化 taosd", self.force_format),
            ("⚠ 强制释放", self.force_unlock),
        ]
        cols = 2
        for idx, (text, slot) in enumerate(btns):
            btn = QPushButton(text)
            btn.setMinimumHeight(28)
            btn.clicked.connect(slot)
            action_grid.addWidget(btn, idx // cols, idx % cols)

        top_h.addWidget(action_group, 1)

        layout.addLayout(top_h)

        # ===== 日志输出区：占据剩余所有空间 =====
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("诊断和备份日志将显示在这里...")
        layout.addWidget(self.output, 1)

    def _on_backup_list_context_menu(self, position):
        item = self.backup_list.itemAt(position)
        if not item or item.text() == "暂无备份":
            return
        menu = QMenu()
        delete_action = menu.addAction("删除此备份")
        action = menu.exec(self.backup_list.mapToGlobal(position))
        if action == delete_action:
            self._delete_backup_item(item.text())

    def _delete_backup_item(self, item_text: str):
        # 提取备份名（格式: "modbusdb_YYYYMMDD_HHMMSS  —  日期"）
        backup_name = item_text.split("  —  ")[0].strip()
        reply = QMessageBox.question(
            self,
            "确认删除备份",
            f"确定要删除远程备份: {backup_name}?\n\n此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        manager = None
        try:
            if not self.current_db_config:
                self.load_db_config()
            if not self.current_db_config:
                return
            ssh_config = self._ssh_config()
            from tdengine_backup_manager import TDengineBackupManager
            manager = TDengineBackupManager(ssh_config, self.current_db_config, self.app_dir)
            remote_base = manager.resolve_remote_backup_base()
            remote_dir = f"{remote_base}/{backup_name}"
            self.append_output(f"正在删除备份: {remote_dir}")
            result = manager.run_command(f"rm -rf {shlex.quote(remote_dir)}", timeout=30)
            if result.get("ok"):
                self.append_output(f"已删除备份: {backup_name}")
                self.refresh_backup_list()
            else:
                self.append_output(f"删除失败: {result.get('stderr', '未知错误')}")
        except Exception as e:
            self.append_output(f"删除备份失败: {e}")
        finally:
            if manager is not None:
                try:
                    manager.close()
                except Exception:
                    pass

    def refresh_backup_list(self):
        manager = None
        try:
            if not self.current_db_config:
                self.load_db_config()
            if not self.current_db_config:
                return
            ssh_config = self._ssh_config()
            self.append_output("正在获取远程备份列表...")
            from tdengine_backup_manager import TDengineBackupManager
            manager = TDengineBackupManager(ssh_config, self.current_db_config, self.app_dir)
            backups = manager.list_backups()
            self.backup_list.clear()
            self._refresh_disk_space_safe(manager)
            if not backups:
                self.backup_list.addItem("暂无备份")
                self.append_output("远程备份目录为空")
                return
            for name, date_str in backups:
                item_text = f"{name}  —  {date_str}"
                self.backup_list.addItem(item_text)
            self.append_output(f"备份列表已刷新，共 {len(backups)} 个备份")
        except Exception as e:
            self.append_output(f"刷新备份列表失败: {e}")
        finally:
            if manager is not None:
                try:
                    manager.close()
                except Exception:
                    pass

    def _refresh_disk_space_safe(self, manager):
        try:
            result = manager.run_command("df -h ~/tdengine_backups", timeout=10)
            if result.get("ok") and result.get("stdout"):
                lines = result["stdout"].strip().split("\n")
                if len(lines) >= 2:
                    parts = lines[1].split()
                    if len(parts) >= 5:
                        total = parts[1]
                        used = parts[2]
                        avail = parts[3]
                        pct = parts[4]
                        self.disk_space_label.setText(
                            f"磁盘: {used}/{total} 已用 ({pct}) · 可用 {avail}"
                        )
                        return
        except Exception:
            pass
        self.disk_space_label.setText("磁盘空间: 获取失败")

    def append_output(self, text: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.output.append(f"[{timestamp}] {text}")

    def _ssh_config(self):
        host = self.current_db_config.get("ip", "localhost") if self.current_db_config else "localhost"
        return {
            "host": host,
            "port": 22,
            "user": "user",
            "password": "REDACTED",
            "key_file": "",
            "remote_backup_dir": "~/tdengine_backups",
            "sudo_non_interactive": True,
        }

    def load_ssh_config(self):
        pass

    def load_db_config(self):
        config = self.get_config_callback() if self.get_config_callback else None
        if not config:
            QMessageBox.warning(self, "提示", "未找到数据库配置，请先在设备配置中配置数据库。")
            return
        self.current_db_config = config
        self.append_output("已加载 TDengine 数据库配置")

    def _run_manager_action(self, title: str, action_name: str, action_args: tuple = None):
        try:
            if self.current_task and self.current_task.isRunning():
                QMessageBox.information(self, "任务运行中", "已有备份/诊断任务正在运行，请稍后再试。")
                return
            if not self.current_db_config:
                self.load_db_config()
            if not self.current_db_config:
                return
            ssh_config = self._ssh_config()
            self.append_output(f"开始: {title}")
            self.append_output(f"SSH 配置: {ssh_config.get('host')}:{ssh_config.get('port')}@{ssh_config.get('user')}")
            self.current_task = TDengineBackupTaskThread(
                title, action_name, ssh_config, self.current_db_config, self.app_dir, action_args
            )
            self.current_task.task_result.connect(self._on_task_result)
            self.current_task.progress_signal.connect(self.append_output)
            self.current_task.finished.connect(self._on_task_finished)
            self.current_task.start()
        except Exception as e:
            self.append_output(f"失败: {e}")
            QMessageBox.warning(self, title, str(e))

    def _on_task_result(self, title: str, result: object):
        if not isinstance(result, dict):
            self.append_output(f"失败: {title} 返回结果异常")
            return
        if result.get("error"):
            self.append_output(f"失败: {result.get('error')}")
            QMessageBox.warning(self, title, result.get("error"))
            return
        if result.get("command"):
            self.append_output(f"命令: {result.get('command')}")
        if "exit_code" in result:
            self.append_output(f"退出码: {result.get('exit_code')}")
        if result.get("backup_name"):
            self.append_output(f"备份名称: {result.get('backup_name')}")
        if result.get("remote_dir"):
            self.append_output(f"远程目录: {result.get('remote_dir')}")
        if result.get("target_database"):
            self.append_output(f"恢复目标库: {result.get('target_database')}")
        if result.get("uploaded_config_files"):
            self.append_output("已上传配置文件: " + ", ".join(result["uploaded_config_files"]))
        if result.get("stdout"):
            self.append_output(result["stdout"].strip())
        if result.get("stderr"):
            self.append_output(result["stderr"].strip())
        if result.get("ok"):
            self.append_output(f"完成: {title}")
            if "备份" in title or "恢复" in title or "格式化" in title:
                QTimer.singleShot(1000, self.refresh_backup_list)
        else:
            self.append_output(f"失败: {title}")

    def _on_task_finished(self):
        self.current_task = None

    def force_unlock(self):
        if self.current_task and self.current_task.isRunning():
            self.current_task.terminate()
            self.current_task.wait(3000)
            self.current_task = None
            self.append_output("已强制终止正在运行的任务，可以继续操作")
        else:
            self.append_output("当前没有正在运行的任务，无需释放")

    def diagnose_all(self):
        self._run_manager_action("taos 服务检测", "diagnose_all")

    def restart_service(self):
        reply = QMessageBox.question(
            self,
            "确认重启 taosd",
            "将通过 SSH 执行 sudo systemctl restart taosd，可能短暂影响数据写入，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._run_manager_action("重启 taosd", "restart_taosd")

    def force_format(self):
        reply = QMessageBox.warning(
            self,
            "⚠ 高危操作确认",
            "此操作将完全删除 TDengine 的所有数据和日志，不可恢复！\n\n"
            "执行步骤：\n"
            "1. 停止 taosd 服务\n"
            "2. 强制杀死 taosd 进程\n"
            "3. 删除 /var/lib/taos/*（所有数据库数据）\n"
            "4. 删除 /var/log/taos/*（所有日志）\n"
            "5. 重新初始化并启动服务\n\n"
            "确定要继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._run_manager_action("强制格式化 taosd", "force_format")

    def backup_database(self):
        reply = QMessageBox.question(
            self,
            "确认备份",
            "将通过 SSH 在 Ubuntu 上执行 taosdump 备份当前数据库，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._run_manager_action("立即备份当前库", "backup_database")

    def restore_backup(self):
        reply = QMessageBox.question(
            self,
            "确认安全恢复",
            "将自动选择最新备份执行恢复；如果目标库已存在会拒绝覆盖，不会自动删除生产库。是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._run_manager_action("安全恢复备份", "restore_backup")

    def _open_schedule_dialog(self):
        dialog = BackupScheduleDialog(self, current_config=self.schedule_config)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        new_config = dialog.get_config()
        old_enabled = self.schedule_config.get("enabled", False)
        self.schedule_config = new_config
        self._save_schedule_config()
        self._update_schedule_status_label()

        if new_config.get("enabled", False):
            self._last_auto_backup_ts = datetime.now()
            self._start_schedule_timer()
            self.append_output("自动备份已启用")
        elif old_enabled:
            self._stop_schedule_timer()
            self.append_output("自动备份已禁用")

    def _load_schedule_config(self):
        schedule_file = Path(self.app_dir) / "backup_schedule.json"
        try:
            if schedule_file.exists():
                with open(schedule_file, "r", encoding="utf-8") as f:
                    self.schedule_config = json.load(f)
                self._update_schedule_status_label()
                if self.schedule_config.get("enabled", False):
                    self._last_auto_backup_ts = datetime.now()
                    self._start_schedule_timer()
                    self.append_output(f"自动备份已加载: {schedule_file}")
            else:
                self.schedule_config = {}
        except Exception as e:
            self.append_output(f"加载备份周期配置失败: {e}")
            self.schedule_config = {}

    def _save_schedule_config(self):
        schedule_file = Path(self.app_dir) / "backup_schedule.json"
        try:
            with open(schedule_file, "w", encoding="utf-8") as f:
                json.dump(self.schedule_config, f, indent=2, ensure_ascii=False)
            logger.info(f"【备份周期】配置已保存: {schedule_file}")
        except Exception as e:
            self.append_output(f"保存备份周期配置失败: {e}")
            logger.error(f"【备份周期】保存配置失败: {e}")

    def _start_schedule_timer(self):
        if self.schedule_timer is not None:
            return
        self.schedule_timer = QTimer(self)
        self.schedule_timer.timeout.connect(self._on_schedule_tick)
        self.schedule_timer.start(30000)
        logger.info("【备份周期】定时器已启动（每30秒检查一次）")

    def _stop_schedule_timer(self):
        if self.schedule_timer is not None:
            self.schedule_timer.stop()
            self.schedule_timer = None
            logger.info("【备份周期】定时器已停止")

    def _update_schedule_status_label(self):
        cfg = self.schedule_config
        if not cfg or not cfg.get("enabled", False):
            self.schedule_status_label.setText("自动备份: 未启用")
            self.schedule_status_label.setStyleSheet("color: #666; padding: 2px;")
            return

        status = "已启用"
        if cfg.get("mode") == "interval":
            days = cfg.get("interval_days", 0)
            hours = cfg.get("interval_hours", 0)
            minutes = cfg.get("interval_minutes", 0)
            status += f" · 每{BackupScheduleDialog._format_interval(days, hours, minutes)}"
            status += f" · 起始 {cfg.get('interval_start_time', '00:00')}"
        else:
            status += f" · 每天 {cfg.get('daily_time', '03:00')}"

        status += f" · 保留{cfg.get('max_backups', 10)}份"

        next_ts = self._calc_next_backup_ts()
        if next_ts:
            status += f" · 下次: {next_ts.strftime('%m-%d %H:%M')}"

        self.schedule_status_label.setText(status)
        self.schedule_status_label.setStyleSheet("color: #2196F3; font-weight: bold; padding: 2px;")

    def _calc_next_backup_ts(self):
        cfg = self.schedule_config
        if not cfg or not cfg.get("enabled", False):
            return None
        try:
            if cfg.get("mode") == "interval":
                days = cfg.get("interval_days", 0)
                hours = cfg.get("interval_hours", 0)
                minutes = cfg.get("interval_minutes", 0)
                total_secs = days * 86400 + hours * 3600 + minutes * 60
                if total_secs <= 0:
                    return None
                return self._calc_interval_next(cfg, total_secs)
            else:
                now = datetime.now()
                t_str = cfg.get("daily_time", "03:00")
                parts = t_str.split(":")
                target = now.replace(hour=int(parts[0]), minute=int(parts[1]), second=0, microsecond=0)
                if target <= now:
                    target += timedelta(days=1)
                return target
        except Exception:
            return None

    def _calc_interval_next(self, cfg, total_secs):
        t_str = cfg.get("interval_start_time", "00:00")
        parts = t_str.split(":")
        start_h = int(parts[0])
        start_m = int(parts[1])
        now = datetime.now()
        base = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        if base <= now:
            periods = int((now - base).total_seconds() + total_secs - 1) // total_secs
            base += timedelta(seconds=periods * total_secs)
        return base

    def _on_schedule_tick(self):
        try:
            import sip
            if sip.isdeleted(self):
                return
        except ImportError:
            pass

        if self._auto_backup_lock:
            return

        cfg = self.schedule_config
        if not cfg or not cfg.get("enabled", False):
            return

        if self.current_task and self.current_task.isRunning():
            return

        last_ts = self._last_auto_backup_ts
        if last_ts is not None:
            elapsed = (datetime.now() - last_ts).total_seconds()
            if elapsed < 60:
                return

        try:
            should_backup = False
            if cfg.get("mode") == "interval":
                days = cfg.get("interval_days", 0)
                hours = cfg.get("interval_hours", 0)
                minutes = cfg.get("interval_minutes", 0)
                total_secs = days * 86400 + hours * 3600 + minutes * 60
                if total_secs <= 0:
                    return
                if last_ts is None:
                    return
                t_str = cfg.get("interval_start_time", "00:00")
                parts = t_str.split(":")
                start_h, start_m = int(parts[0]), int(parts[1])
                now = datetime.now()
                base = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
                periods = int((now - base).total_seconds()) // total_secs
                now_slot = base + timedelta(seconds=periods * total_secs)
                if now_slot > last_ts and now_slot <= now:
                    should_backup = True
            else:
                now = datetime.now()
                t_str = cfg.get("daily_time", "03:00")
                parts = t_str.split(":")
                target_h = int(parts[0])
                target_m = int(parts[1])
                if now.hour == target_h and now.minute == target_m:
                    if last_ts is None or last_ts.date() != now.date():
                        should_backup = True

            if should_backup:
                self._execute_auto_backup()
        except Exception as e:
            logger.error(f"【备份周期】定时检查出错: {e}")

    def _execute_auto_backup(self):
        try:
            self.append_output("⏱ 自动备份触发")
            self._auto_backup_lock = True

            if not self.current_db_config:
                self.load_db_config()
            if not self.current_db_config:
                self.append_output("自动备份跳过: 无数据库配置")
                self._auto_backup_lock = False
                return

            ssh_config = self._ssh_config()
            self.current_task = TDengineBackupTaskThread(
                "自动定时备份", "backup_database", ssh_config, self.current_db_config, self.app_dir
            )
            self.current_task.task_result.connect(self._on_auto_backup_result)
            self.current_task.progress_signal.connect(self.append_output)
            self.current_task.finished.connect(self._on_auto_backup_finished)
            self.current_task.start()
        except Exception as e:
            self.append_output(f"自动备份启动失败: {e}")
            logger.error(f"【备份周期】自动备份启动失败: {e}")
            self._auto_backup_lock = False

    def _on_auto_backup_result(self, title, result):
        self._on_task_result(title, result)
        if isinstance(result, dict) and result.get("ok"):
            now = datetime.now()
            cfg = self.schedule_config
            if cfg.get("mode") == "interval":
                days = cfg.get("interval_days", 0)
                hours = cfg.get("interval_hours", 0)
                minutes = cfg.get("interval_minutes", 0)
                total_secs = days * 86400 + hours * 3600 + minutes * 60
                if total_secs > 0:
                    t_str = cfg.get("interval_start_time", "00:00")
                    parts = t_str.split(":")
                    start_h, start_m = int(parts[0]), int(parts[1])
                    base = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
                    periods = int((now - base).total_seconds()) // total_secs
                    slot = base + timedelta(seconds=periods * total_secs)
                    if slot > now:
                        slot -= timedelta(seconds=total_secs)
                    self._last_auto_backup_ts = slot
                else:
                    self._last_auto_backup_ts = now
            else:
                self._last_auto_backup_ts = now
            self._update_schedule_status_label()
            QTimer.singleShot(3000, self._cleanup_excess_backups)

    def _on_auto_backup_finished(self):
        self.current_task = None
        self._auto_backup_lock = False

    def _cleanup_excess_backups(self):
        try:
            import sip
            if sip.isdeleted(self):
                return
        except ImportError:
            pass

        max_backups = self.schedule_config.get("max_backups", 10)
        if max_backups <= 0:
            return
        manager = None
        try:
            if not self.current_db_config:
                self.load_db_config()
            if not self.current_db_config:
                return

            ssh_config = self._ssh_config()
            from tdengine_backup_manager import TDengineBackupManager
            manager = TDengineBackupManager(ssh_config, self.current_db_config, self.app_dir)
            backups = manager.list_backups()

            if len(backups) <= max_backups:
                return

            backups_sorted = sorted(backups, key=lambda x: x[1])
            excess = backups_sorted[:len(backups) - max_backups]

            remote_base = manager.resolve_remote_backup_base()
            for name, _ in excess:
                remote_dir = f"{remote_base}/{name}"
                try:
                    result = manager.run_command(f"rm -rf {shlex.quote(remote_dir)}", timeout=30)
                    if result.get("ok"):
                        self.append_output(f"已清理旧备份: {name}")
                        logger.info(f"【备份周期】已清理旧备份: {name}")
                    else:
                        self.append_output(f"清理备份失败: {name}")
                except Exception as e:
                    self.append_output(f"清理备份异常: {name} - {e}")

            self.refresh_backup_list()
        except Exception as e:
            self.append_output(f"清理过期备份失败: {e}")
            logger.error(f"【备份周期】清理过期备份失败: {e}")
        finally:
            if manager is not None:
                try:
                    manager.close()
                except Exception:
                    pass

# ========================
# 主窗口（包含配置工具和数据采集）
# ========================
class DualToolMainWindow(QMainWindow):
    """多功能主窗口：配置工具 + STRING映射工具 + 数据采集"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Modbus 配置与数据采集工具")
        self.resize(1400, 900)

        # 后台常驻设置
        self.tray_icon = None
        self._force_quit_requested = False
        self._tray_hide_notice_shown = False
        self._resources_cleaned = False
        self._pending_shutdown_threads = []

        # 创建并设置图标
        self.modbus_icon = self.create_modbus_icon()
        self.setWindowIcon(self.modbus_icon)

        logger.info(f"【主窗口】程序启动，PID: {os.getpid()}")

        self._db_alarm_active = False
        self._db_alarm_last_key = None
        self._db_alarm_last_time = 0.0
        self._db_alarm_cooldown_seconds = 600

        self._setup_system_tray()

        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # 创建标签页
        self.tab_widget = QTabWidget()

        # ========== 标签页1: 主配置工具 ==========
        if ModbusConfigTool:
            self.config_tool = ModbusConfigTool()
            # 将采集控制按钮添加到底部栏
            self._setup_collector_ui()
            # 监听配置文件变化信号，动态加载到 STRING 映射工具
            try:
                self.config_tool.config_file_changed.connect(
                    self._on_config_file_changed
                )
            except Exception as e:
                logger.warning(f"【主窗口】Config file signal hook failed: {e}")
            self.tab_widget.addTab(self.config_tool, "⚙️ 设备配置")
        else:
            error_widget = QWidget()
            error_layout = QVBoxLayout(error_widget)
            error_label = QLabel("❌ 无法加载配置工具模块")
            error_label.setStyleSheet("color: red; font-size: 14px;")
            error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            error_layout.addWidget(error_label)
            self.tab_widget.addTab(error_widget, "⚙️ 设备配置")
            self.config_tool = None

        # ========== 标签页2: STRING映射配置工具 ==========
        self.mapping_tool_widget = StringMappingToolWidget(
            save_callback=self.save_config_data
        )
        self.tab_widget.addTab(self.mapping_tool_widget, "📝 STRING映射配置")

        # ========== 标签页3: 数据库管理页面 ==========
        self.db_manager_widget = DatabaseManagerWidget(
            get_config_callback=self._get_db_config_from_file,
            alarm_callback=self.handle_database_event,
        )
        self.tab_widget.addTab(self.db_manager_widget, "🗄️ 数据库管理")

        self.backup_repair_widget = TDengineBackupRepairWidget(
            get_config_callback=self._get_db_config_from_file
        )
        self.tab_widget.addTab(self.backup_repair_widget, "🛡️ 备份与修复")

        main_layout.addWidget(self.tab_widget, 4)

        # ========== 底部：日志显示区域 ==========
        log_group = QGroupBox("📊 数据采集日志")
        log_layout = QVBoxLayout(log_group)
        log_layout.setContentsMargins(4, 8, 4, 4)
        log_layout.setSpacing(4)

        # 日志显示
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMinimumHeight(100)
        self.log_text.setPlaceholderText("数据采集日志将显示在这里...")
        log_layout.addWidget(self.log_text)

        main_layout.addWidget(log_group, 2)

        # 数据采集线程
        self.collector_thread = None

        # 热加载状态检查定时器
        self.reload_status_timer = QTimer(self)
        self.reload_status_timer.timeout.connect(self.update_hot_reload_status)
        self.reload_status_timer.setInterval(5000)  # 每5秒检查一次，减少主线程开销

        # 加载配置文件到STRING映射工具（需要在log_text创建后）
        if self.mapping_tool_widget:
            self._load_mapping_tool_config()

        # 自动启动倒计时（默认 30 秒），窗口启动时开始
        try:
            self._start_auto_countdown(30)
        except Exception as e:
            logger.warning(f"【主窗口】Auto-start countdown initialization failed: {e}")

    def _setup_collector_ui(self):
        """配置采集控制UI，将其添加到底部按钮行"""
        if not self.config_tool:
            return

        # 获取配置工具的中心部件布局
        central = self.config_tool.centralWidget()
        if not central or not central.layout():
            return

        main_layout = central.layout()

        # 查找底部部件 (通常是最后一个添加的部件)
        bottom_widget = None

        # 倒序查找包含 QHBoxLayout 的 QWidget，且里面有按钮
        count = main_layout.count()
        if count > 0:
            # 假设底部部件是最后一个
            item = main_layout.itemAt(count - 1)
            if item.widget():
                bottom_widget = item.widget()

        if not bottom_widget or not bottom_widget.layout():
            # 备用：如果没有找到，创建一个新的并添加
            bottom_widget = QWidget()
            bottom_layout = QHBoxLayout(bottom_widget)
            bottom_layout.addStretch()
            main_layout.addWidget(bottom_widget)

        bottom_layout = bottom_widget.layout()

        # 创建采集控制组件
        self.start_collector_btn = QPushButton("▶️ 启动采集")
        self.start_collector_btn.setStyleSheet(
            "QPushButton { background-color: #4CAF50; color: white; font-weight: bold; padding: 5px 15px; font-size: 14px; }"
        )
        self.start_collector_btn.setMinimumHeight(32)
        self.start_collector_btn.clicked.connect(self.start_collector)

        self.stop_collector_btn = QPushButton("⏹️ 停止采集")
        self.stop_collector_btn.setStyleSheet(
            "QPushButton { background-color: #f44336; color: white; font-weight: bold; padding: 5px 15px; font-size: 14px; }"
        )
        self.stop_collector_btn.setMinimumHeight(32)
        self.stop_collector_btn.setEnabled(False)
        self.stop_collector_btn.clicked.connect(self.stop_collector)

        self.status_label = QLabel("采集状态: 未启动")
        self.status_label.setStyleSheet(
            "font-weight: bold; color: #666; font-size: 14px; margin-left: 10px; margin-right: 10px;"
        )

        # 热加载状态标签（配置文件监测）
        self.hot_reload_label = QLabel("")
        self.hot_reload_label.setStyleSheet(
            "font-weight: bold; color: #2196F3; font-size: 12px;"
        )

        # 自动启动倒计时标签（默认隐藏，窗口初始化时会启动倒计时）
        self.auto_start_countdown_label = QLabel("")
        self.auto_start_countdown_label.setStyleSheet(
            "font-weight: bold; color: #1976D2; font-size: 12px;"
        )
        self.auto_start_countdown_label.setVisible(False)

        # 停止自动启动按钮
        self.stop_auto_start_btn = QPushButton("⏹️ 停止自动启动")
        self.stop_auto_start_btn.setStyleSheet(
            "QPushButton { background-color: #FF9800; color: white; font-weight: bold; padding: 5px 15px; font-size: 12px; }"
        )
        self.stop_auto_start_btn.setMinimumHeight(32)
        self.stop_auto_start_btn.clicked.connect(self._stop_auto_countdown)
        self.stop_auto_start_btn.setVisible(False)  # 默认隐藏，倒计时开始时才显示

        # 将组件插入到布局的最左侧
        # 显示顺序：[停止自动启动按钮] [倒计时] [启动按钮] [停止按钮] [采集状态] [热加载状态] [伸缩] [原有文件按钮...]

        # 插入索引0的位置 (最左侧)，注意后插入的显示在前面
        bottom_layout.insertWidget(0, self.hot_reload_label)
        bottom_layout.insertWidget(0, self.status_label)
        bottom_layout.insertWidget(0, self.stop_collector_btn)
        bottom_layout.insertWidget(0, self.start_collector_btn)
        # 将倒计时放在启动按钮左侧
        bottom_layout.insertWidget(0, self.auto_start_countdown_label)
        # 将停止自动启动按钮放在倒计时左侧
        bottom_layout.insertWidget(0, self.stop_auto_start_btn)

        # 如果原来有 stretch (通常在 index 0)，现在它被推到了 index 4
        # 这样布局变为: [状态] [热加载] [启动] [停止] [Stretch] [文件按钮...]
        # 这符合 "同一行" 的要求，且左右分布合理

    def _find_widget_by_title(self, parent, title):
        """递归查找指定标题的分组框"""
        # 直接查找子部件
        for child in parent.findChildren(QGroupBox):
            if title in child.title():
                return child
        return None

    def create_modbus_icon(self):
        """动态绘制 Modbus 工业风格图标"""
        size = 64
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 工业配色
        primary_color = QColor(41, 98, 255)  # 工业蓝
        secondary_color = QColor(25, 60, 150)  # 深蓝
        accent_color = QColor(255, 152, 0)  # 橙色警示
        white = QColor(255, 255, 255)

        # 绘制外框 - 工业设备/PLC形状
        painter.setBrush(QBrush(primary_color))
        painter.setPen(Qt.GlobalColor.transparent)
        painter.drawRoundedRect(4, 8, 56, 48, 6, 6)

        # 绘制顶部接口条（模拟Modbus RTU接口）
        painter.setBrush(QBrush(secondary_color))
        painter.drawRoundedRect(8, 4, 48, 8, 2, 2)

        # 绘制侧面指示灯
        painter.setBrush(QBrush(accent_color))
        for i in range(3):
            painter.drawEllipse(50, 16 + i * 12, 5, 5)

        # 绘制中央 "M" 字母（Modbus标识）
        painter.setPen(white)
        painter.setBrush(QBrush(white))
        # M的左竖
        painter.drawRect(14, 20, 6, 28)
        # M的右竖
        painter.drawRect(44, 20, 6, 28)
        # M的中间V形
        painter.drawPolygon(
            [
                QPoint(17, 20),
                QPoint(32, 38),
                QPoint(47, 20),
                QPoint(47, 28),
                QPoint(32, 46),
                QPoint(17, 28),
            ]
        )

        # 绘制底部数据流线条（模拟信号传输）
        signal_color = QColor(0, 200, 100)
        painter.setPen(signal_color)
        painter.setBrush(QBrush(signal_color))
        for i in range(3):
            y = 54 + i * 3
            painter.drawEllipse(12 + i * 18, y - 2, 4, 4)
            if i < 2:
                painter.drawLine(16 + i * 18, y, 28 + i * 18, y)

        painter.end()
        return QIcon(pixmap)

    def _setup_system_tray(self):
        """设置系统托盘图标"""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.warning("【主窗口】系统托盘不可用")
            return

        # 创建托盘图标
        self.tray_icon = QSystemTrayIcon(self)
        # 使用动态创建的 Modbus 图标
        self.tray_icon.setIcon(self.modbus_icon)
        self.tray_icon.setToolTip("Modbus 配置与数据采集工具 - 后台运行中")

        # 创建托盘菜单
        tray_menu = QMenu()

        # 显示窗口动作
        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.show_and_activate)
        tray_menu.addAction(show_action)

        tray_menu.addSeparator()

        # 启动/停止采集动作
        self.tray_start_action = QAction("启动采集", self)
        self.tray_start_action.triggered.connect(self.start_collector)
        tray_menu.addAction(self.tray_start_action)

        self.tray_stop_action = QAction("停止采集", self)
        self.tray_stop_action.triggered.connect(self.stop_collector)
        self.tray_stop_action.setEnabled(False)
        tray_menu.addAction(self.tray_stop_action)

        tray_menu.addSeparator()

        # 退出动作
        quit_action = QAction("退出程序", self)
        quit_action.triggered.connect(self._quit_application)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()
        app = QApplication.instance()
        if app:
            app.setQuitOnLastWindowClosed(False)

    def _on_tray_activated(self, reason):
        """托盘图标被激活时的处理"""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            # 单击左键显示/隐藏窗口
            if self.isVisible():
                self.hide()
            else:
                self.show_and_activate()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            # 双击显示窗口
            self.show_and_activate()

    def show_and_activate(self):
        """显示并激活窗口"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _hide_to_tray(self, show_message: bool = True):
        """隐藏主窗口到系统托盘，保持采集器继续运行。"""
        if self.tray_icon:
            self.hide()
            if show_message and not self._tray_hide_notice_shown:
                self.tray_icon.showMessage(
                    "程序仍在后台运行",
                    "已最小化到系统托盘，点击托盘图标可恢复窗口。",
                    QSystemTrayIcon.MessageIcon.Information,
                    3000,
                )
                self._tray_hide_notice_shown = True
            return True
        return False

    def _quit_application(self):
        """完全退出应用程序 - 彻底清理所有资源"""
        self._force_quit_requested = True
        # 设置保底退出定时器：3秒后如果进程还没退出就 sys.exit（允许正常清理）
        force_quit_timer = QTimer(self)
        force_quit_timer.setSingleShot(True)
        force_quit_timer.timeout.connect(self._force_quit)
        force_quit_timer.start(3000)

        self._cleanup_all_resources()
        self.close()
        app = QApplication.instance()
        if app:
            app.quit()

    def _cleanup_all_resources(self):
        """彻底清理所有资源，确保进程可以退出"""
        if self._resources_cleaned:
            return
        self._resources_cleaned = True
        logger.info("【主窗口】开始清理所有资源")

        # 1. 停止自动启动倒计时
        try:
            self._stop_auto_countdown()
        except Exception as e:
            logger.warning(f"【主窗口】Auto-start countdown stop failed: {e}")

        # 2. 停止热加载状态定时器
        try:
            if hasattr(self, "reload_status_timer"):
                self.reload_status_timer.stop()
        except Exception as e:
            logger.warning(f"【主窗口】Reload status timer stop failed: {e}")

        # 3. 停止采集线程并等待其退出（协作式，不使用 terminate）
        # 3a. 先断开所有信号连接，防止 emit 到已销毁的 widget
        if self.collector_thread:
            for signal_name in ["log_message", "collector_status", "hot_reload_status", "database_event", "finished"]:
                try:
                    sig = getattr(self.collector_thread, signal_name, None)
                    if sig:
                        sig.disconnect()
                except (TypeError, RuntimeError):
                    pass  # 信号可能已经断开或从未连接

        # 3b. 协作式停止采集线程
        if self.collector_thread and self.collector_thread.running:
            try:
                self.collector_thread.stop_collector()
                shutdown_deadline = time.time() + 2.0
                while self.collector_thread.isRunning() and time.time() < shutdown_deadline:
                    app = QApplication.instance()
                    if app:
                        app.processEvents()
                    if self.collector_thread.wait(100):
                        break
                if self.collector_thread.isRunning():
                    logger.warning("【主窗口】采集线程未在2秒内退出，可能仍在等待TDengine连接超时，继续退出流程")
                    self._pending_shutdown_threads.append(self.collector_thread)
                    self.collector_thread = None
                else:
                    self.collector_thread = None
            except KeyboardInterrupt:
                logger.warning("【主窗口】退出等待被用户中断，继续清理资源")
                if self.collector_thread and self.collector_thread.isRunning():
                    self._pending_shutdown_threads.append(self.collector_thread)
                self.collector_thread = None
            except Exception as e:
                logger.error(f"【主窗口】Collector thread shutdown failed: {e}")
                self.collector_thread = None
        else:
            self.collector_thread = None

        # 4. 关闭数据库管理页面的DB连接和探针
        try:
            if hasattr(self, "db_manager_widget") and self.db_manager_widget:
                # 取消任何活动的DB连接探针
                if (
                    hasattr(self.db_manager_widget, "db_connect_guard")
                    and self.db_manager_widget.db_connect_guard
                    and self.db_manager_widget.db_connect_guard.is_active()
                ):
                    self.db_manager_widget.db_connect_guard.cancel_probe()
                if (
                    hasattr(self.db_manager_widget, "db_client")
                    and self.db_manager_widget.db_client
                ):
                    self.db_manager_widget.db_client.close()
                    self.db_manager_widget.db_client = None
        except Exception as e:
            logger.error(f"【主窗口】Database manager cleanup failed: {e}")

        # 4.5. 停止备份周期定时器
        try:
            if hasattr(self, "backup_repair_widget") and self.backup_repair_widget:
                self.backup_repair_widget._stop_schedule_timer()
        except Exception as e:
            logger.error(f"【主窗口】Schedule timer cleanup failed: {e}")

        # 5. 隐藏并删除托盘图标
        if self.tray_icon:
            try:
                self.tray_icon.hide()
                self.tray_icon.deleteLater()
            except Exception as e:
                logger.error(f"【主窗口】Tray icon cleanup failed: {e}")
            self.tray_icon = None

        logger.info("【主窗口】资源清理完成")

    def _force_quit(self):
        """保底退出机制，在优雅关闭超时后调用。使用 sys.exit 而非 os._exit 以允许 Python 正常清理"""
        logger.critical("【主窗口】优雅关闭超时，使用 sys.exit 退出（允许正常清理）")
        sys.exit(1)

    def closeEvent(self, event):
        """关闭主窗口时默认隐藏到托盘，仅在显式退出时才真正结束程序。"""
        if self._force_quit_requested:
            event.accept()
            return

        if self._hide_to_tray(show_message=True):
            event.ignore()
            return

        try:
            self._cleanup_all_resources()
        except Exception as e:
            logger.error(f"【主窗口】Close cleanup failed: {e}")
        event.accept()

    def update_tray_menu_status(self, is_running: bool):
        """更新托盘菜单状态"""
        if hasattr(self, "tray_start_action") and hasattr(self, "tray_stop_action"):
            self.tray_start_action.setEnabled(not is_running)
            self.tray_stop_action.setEnabled(is_running)

    def _build_database_repair_steps(self, event: dict) -> str:
        host = event.get("host") or event.get("ip") or "未配置"
        port = event.get("port", "6030")
        database = event.get("database", "modbusdb")
        stage = event.get("stage", "未知阶段")
        message = event.get("message", "未提供错误信息")
        return (
            f"数据库: {host}:{port}/{database}\n"
            f"失败阶段: {stage}\n"
            f"错误信息: {message}\n\n"
            "建议按以下顺序处理:\n"
            "1. 在 Hyper-V 中确认 Ubuntu 虚拟机正在运行。\n"
            "2. 检查 Win11 到 Ubuntu 的网络是否可达，确认数据库 IP 是否变化。\n"
            "3. 通过 SSH 登录 Ubuntu，检查 TDengine 服务状态: systemctl status taosd。\n"
            "4. 如果服务停止，尝试重启: sudo systemctl restart taosd。\n"
            "5. 如果仍无法启动，查看日志: journalctl -u taosd -n 100 --no-pager。\n"
            "6. 检查 Ubuntu 磁盘空间是否已满: df -h。\n"
            "7. 如果疑似断电导致数据损坏，优先使用最近 TDengine 备份恢复到新数据库。\n"
            "8. 高风险的数据目录移动、覆盖恢复等操作不要直接执行，先做冷备并二次确认。"
        )

    def _copy_database_repair_steps(self, event: dict):
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.setText(self._build_database_repair_steps(event))
            self.log("📋 已复制 TDengine 修复步骤到剪贴板")
            QMessageBox.information(self, "已复制", "TDengine 修复步骤已复制到剪贴板。")

    def _open_backup_repair_tab(self):
        if hasattr(self, "backup_repair_widget"):
            self.tab_widget.setCurrentWidget(self.backup_repair_widget)
            self.backup_repair_widget.load_db_config()
            self.show_and_activate()
            self.log("🛡️ 已打开 TDengine 备份与修复页面")

    def _show_database_alarm_dialog(self, event: dict):
        details = self._build_database_repair_steps(event)
        title = "TDengine 数据库连接失败"
        stage = event.get("stage", "")
        if stage in ("health_check", "sql_execute"):
            title = "TDengine 数据库已断开"
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Icon.Critical)
        msg_box.setWindowTitle(title)
        msg_box.setText("TDengine 数据库连接异常，采集数据可能无法写入数据库。")
        msg_box.setInformativeText(details)
        open_btn = msg_box.addButton("打开诊断修复页", QMessageBox.ButtonRole.ActionRole)
        copy_btn = msg_box.addButton("复制修复步骤", QMessageBox.ButtonRole.ActionRole)
        msg_box.addButton("稍后处理", QMessageBox.ButtonRole.RejectRole)
        selected_action = {"value": None}
        open_btn.clicked.connect(lambda: selected_action.update({"value": "open"}))
        copy_btn.clicked.connect(lambda: selected_action.update({"value": "copy"}))
        msg_box.exec()
        clicked = msg_box.clickedButton()
        clicked_text = clicked.text() if clicked else ""
        action = selected_action.get("value")
        if action == "open" or clicked == open_btn or clicked_text == "打开诊断修复页":
            self._open_backup_repair_tab()
        elif action == "copy" or clicked == copy_btn or clicked_text == "复制修复步骤":
            self._copy_database_repair_steps(event)

    def handle_database_event(self, event: object):
        if not isinstance(event, dict):
            return
        event_type = event.get("type")
        if event_type == "connected":
            if self._db_alarm_active:
                self.log("✅ TDengine 数据库连接已恢复")
            self._db_alarm_active = False
            self._db_alarm_last_key = None
            return
        if event_type == "connectivity_summary":
            online = event.get("online", 0)
            total = event.get("total", 0)
            offline_devices = event.get("offline_devices", [])
            self.log(f"📡 设备连通性检测完成: {online}/{total} 在线")
            if offline_devices:
                for dev in offline_devices:
                    self.log(f"  ❌ {dev}")
            return
        if event_type == "device_recovered":
            msg = event.get("message", "设备已恢复上线")
            self.log(msg)
            return
        if event_type == "device_offline":
            msg = event.get("message", "设备已掉线")
            self.log(msg)
            return
        if event_type != "disconnected":
            return

        host = event.get("host") or event.get("ip") or "unknown"
        port = event.get("port", "6030")
        database = event.get("database", "modbusdb")
        stage = event.get("stage", "unknown")
        alarm_key = f"{host}:{port}/{database}:{stage}"
        now = time.time()
        should_popup = (
            not self._db_alarm_active
            or self._db_alarm_last_key != alarm_key
            or now - self._db_alarm_last_time >= self._db_alarm_cooldown_seconds
        )
        self._db_alarm_active = True
        self._db_alarm_last_key = alarm_key
        if not should_popup:
            self.log(f"⚠️ TDengine 数据库仍未恢复: {host}:{port}/{database} ({stage})")
            return
        self._db_alarm_last_time = now
        self.log(f"❌ TDengine 数据库连接异常: {host}:{port}/{database} ({stage})")
        if self.tray_icon:
            try:
                self.tray_icon.showMessage(
                    "TDengine 数据库连接异常",
                    f"{host}:{port}/{database} 连接失败，请检查 Ubuntu 和 taosd 服务。",
                    QSystemTrayIcon.MessageIcon.Critical,
                    5000,
                )
            except Exception:
                pass
        self._show_database_alarm_dialog(event)

    def log(self, message: str, level: str = "INFO"):
        """添加日志到GUI，并根据级别写入文件日志"""
        from datetime import datetime

        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        # 限制日志行数，避免QTextEdit堆积大量文本导致渲染变慢
        max_lines = 500
        doc = self.log_text.document()
        if doc.blockCount() > max_lines:
            cursor = self.log_text.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.movePosition(
                cursor.MoveOperation.Down,
                cursor.MoveMode.KeepAnchor,
                doc.blockCount() - max_lines,
            )
            cursor.removeSelectedText()
            cursor.deleteChar()  # 删除多余换行符

        # 同步写入文件日志
        level = level.upper()
        log_func = getattr(logger, level.lower(), logger.info)
        log_func(message)

        # ERROR 级别同步弹出 QMessageBox（但避免在程序退出时阻塞）
        if level == "ERROR" and not self._force_quit_requested and not self._resources_cleaned:
            try:
                QMessageBox.critical(self, "错误", message)
            except Exception:
                pass

    def save_config_data(self, config_data) -> bool:
        """保存配置数据到当前配置文件（原子保存）"""
        try:
            config_file = self.get_current_config_file()
            if not config_file:
                QMessageBox.warning(self, "警告", "未找到配置文件路径")
                return False

            config_file_name = Path(config_file).name
            logger.info(f"【主窗口】准备保存配置: {config_file_name}")

            # 调试：打印将要保存的设备信息
            for device in config_data.get("devices", [])[:2]:
                logger.debug(
                    f"【主窗口】设备: IP={device.get('ip', '?')}, Port={device.get('port', '?')}, Name={device.get('device_name', '?')}"
                )

            from modbus_collector.utils import atomic_save_json

            # 原子保存：临时文件 -> fsync -> JSON校验 -> os.replace
            atomic_save_json(config_file, config_data)

            backup_file = config_file + ".backup"
            self.log(f"✅ 配置已保存: {config_file_name}")
            logger.info(f"【主窗口】配置已保存: {config_file_name}，备份: {backup_file}")
            self._sync_string_mapping_to_config_tool(config_data)
            QMessageBox.information(
                self,
                "保存成功",
                f"配置已保存!\n(支持热加载)\n\n备份: {backup_file}",
            )
            return True

        except Exception as e:
            logger.error(f"【主窗口】保存失败: {str(e)}")
            QMessageBox.critical(
                self, "保存失败", f"保存配置时出错 (可能是文件被占用):\n{str(e)}"
            )
            return False

    def _sync_string_mapping_to_config_tool(self, config_data):
        """同步 STRING 映射到主配置工具内存数据，避免后续保存覆盖"""
        if not self.config_tool or not hasattr(self.config_tool, "devices"):
            return

        device_map = {}
        for device in self.config_tool.devices:
            key = (device.get("ip"), device.get("port"))
            device_map[key] = device

        for src_device in config_data.get("devices", []):
            key = (src_device.get("ip"), src_device.get("port"))
            target_device = device_map.get(key)
            if not target_device:
                continue

            target_regs = {
                reg.get("address"): reg for reg in target_device.get("registers", [])
            }
            for src_reg in src_device.get("registers", []):
                if src_reg.get("type") != "STRING":
                    continue
                address = src_reg.get("address")
                if address not in target_regs:
                    continue
                target_reg = target_regs[address]
                if "conversion" in src_reg:
                    target_reg["conversion"] = src_reg["conversion"]
                else:
                    target_reg.pop("conversion", None)

    def _load_mapping_tool_config(self):
        """加载当前配置文件到STRING映射工具"""
        if self.mapping_tool_widget:
            config_file = self.get_current_config_file()
            if config_file:
                self.mapping_tool_widget.set_config_file(config_file)
                self.log(f"📄 STRING映射工具已加载: {Path(config_file).name}")

    def _on_config_file_changed(self, config_path: str):
        """当 Modbus 配置工具切换配置文件时，自动加载到 STRING 映射工具"""
        if not config_path:
            return
        if self.mapping_tool_widget:
            try:
                # 强制STRING映射工具重新加载配置（避免数据混淆）
                self.mapping_tool_widget.set_config_file(config_path)
                self.log(f"🔁 STRING映射工具已切换配置: {Path(config_path).name}")
                # 刷新STRING映射工具的寄存器列表
                if hasattr(
                    self.mapping_tool_widget.mapping_tool, "update_register_list"
                ):
                    self.mapping_tool_widget.mapping_tool.update_register_list()
            except Exception as e:
                self.log(f"❌ 切换 STRING 配置失败: {e}")

    def get_current_config_file(self) -> str:
        """获取当前选中的配置文件路径"""
        if self.config_tool:
            # 从配置工具中获取当前选中的配置文件
            if hasattr(self.config_tool, "config_file_combo"):
                config_path = self.config_tool.config_file_combo.currentData()
                if config_path and Path(config_path).exists():
                    return config_path
        # 默认优先使用软件所在目录的 modbus_config.json（便于部署和编辑），不存在时回退到打包内的文件
        default_path = Path(app_dir) / "modbus_config.json"
        if default_path.exists():
            return str(default_path)
        # 回退到打包内的文件（如果存在）
        bundled_path = Path(current_dir) / "modbus_config.json"
        if bundled_path.exists():
            return str(bundled_path)
        return None

    def _get_db_config_from_file(self):
        """从配置文件中读取数据库配置"""
        try:
            config_file = self.get_current_config_file()
            if not config_file:
                return None

            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)

            return config.get("database", None)
        except Exception as e:
            print(f"读取数据库配置失败: {e}")
            return None

    def start_collector(self):
        """启动数据采集"""
        # 取消自动启动倒计时（如果存在）
        try:
            self._stop_auto_countdown(user_cancelled=False)
        except Exception as e:
            logger.warning(f"【主窗口】Auto-start countdown cancel before collection failed: {e}")

        # 获取当前选中的配置文件
        config_file = self.get_current_config_file()
        if not config_file:
            QMessageBox.warning(
                self, "警告", "配置文件不存在，请先保存配置或选择配置文件。"
            )
            logger.warning("【主窗口】启动采集失败：配置文件不存在")
            return

        # 显示正在使用的配置文件
        config_name = Path(config_file).name
        self.log(f"📄 使用配置文件: {config_name}")
        logger.info(f"【主窗口】数据采集启动，配置文件: {config_name}")

        # 启动采集线程
        self._db_alarm_active = False
        self._db_alarm_last_key = None
        self.collector_thread = CollectorThread(config_path=config_file)
        self.collector_thread.log_message.connect(self.on_collector_log)
        self.collector_thread.collector_status.connect(self.on_collector_status)
        self.collector_thread.hot_reload_status.connect(
            self.on_hot_reload_status
        )  # 连接热加载状态信号
        self.collector_thread.database_event.connect(self.handle_database_event)
        self.collector_thread.finished.connect(self.on_collector_finished)

        self.collector_thread.start()

        # 启动热加载状态检查定时器 (虽然现在通过信号更新，但保留定时器以备后用或兼容性)
        # 实际上在独立进程模式下，定时器调用 get_hot_reload_status 返回空，所以主要依赖信号
        self.reload_status_timer.start()

        # 更新UI
        self.start_collector_btn.setEnabled(False)
        self.stop_collector_btn.setEnabled(True)
        self.status_label.setText("采集状态: 启动中...")
        self.status_label.setStyleSheet("font-weight: bold; color: #2196F3;")
        self.hot_reload_label.setText("")  # Reset label
        self.log("📊 正在启动数据采集...")

    def stop_collector(self):
        """停止数据采集 - 需要输入stop确认"""
        if self.collector_thread and self.collector_thread.running:
            # 弹出输入对话框，要求输入"stop"确认
            text, ok = QInputDialog.getText(
                self,
                "确认停止采集",
                '请输入 "stop" 以确认停止数据采集：',
                QLineEdit.EchoMode.Normal,
            )
            if ok and text.strip().lower() == "stop":
                self.log("📊 正在停止数据采集...")
                logger.info("【主窗口】用户确认停止数据采集")
                self.collector_thread.stop_collector()
            else:
                # 用户取消或输入不正确，不停止采集
                if ok:
                    # 用户点击了确定但输入不正确
                    QMessageBox.warning(
                        self,
                        "输入错误",
                        '输入不正确，采集将继续运行。\n请输入 "stop" 以停止采集。',
                    )
                # 如果用户点击取消，则不执行任何操作
        else:
            self.on_collector_finished()

    def on_collector_log(self, message: str):
        """处理采集器日志"""
        self.log(message)

    def on_hot_reload_status(self, status: str):
        """处理热加载状态信号"""
        if status:
            self.hot_reload_label.setText(f" | {status}")
            # 设置颜色提示
            if "错误" in status:
                self.hot_reload_label.setStyleSheet(
                    "font-weight: bold; color: red; font-size: 12px;"
                )
            elif "监测中" in status or "更新" in status:
                self.hot_reload_label.setStyleSheet(
                    "font-weight: bold; color: #4CAF50; font-size: 12px;"
                )
            else:
                self.hot_reload_label.setStyleSheet(
                    "font-weight: bold; color: #2196F3; font-size: 12px;"
                )
        else:
            self.hot_reload_label.setText("")

    def on_collector_status(self, is_running: bool):
        """处理采集器状态变化"""
        if is_running:
            self.status_label.setText("采集状态: 运行中")
            self.status_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
            self.log("✅ 数据采集已启动")
            logger.info("【主窗口】数据采集已启动")
        else:
            self.status_label.setText("采集状态: 已停止")
            self.status_label.setStyleSheet("font-weight: bold; color: #666;")
            self.hot_reload_label.setText("")
        # 同步托盘菜单状态
        self.update_tray_menu_status(is_running)

    def on_collector_finished(self):
        """采集器线程结束"""
        self.collector_thread = None
        self.start_collector_btn.setEnabled(True)
        self.stop_collector_btn.setEnabled(False)
        self.status_label.setText("采集状态: 未启动")
        self.status_label.setStyleSheet("font-weight: bold; color: #666;")
        self.hot_reload_label.setText("")
        self.reload_status_timer.stop()

        # ✅ 修复：清理Modbus连接池，防止重启后连接失效
        try:
            from modbus_collector.modbus_client import get_connection_pool

            pool = get_connection_pool()
            # 使用公共 API 同步关闭所有连接
            pool.close_all_sync()
            self.log("🧹 已清理Modbus连接池缓存")
            logger.info("【主窗口】已清理Modbus连接池缓存")
        except Exception as e:
            self.log(f"⚠️ 清理连接池缓存时出错: {e}")
            logger.warning(f"【主窗口】清理连接池缓存时出错: {e}")

        self.log("⏹️ 数据采集已停止")
        logger.info("【主窗口】数据采集已停止")

    def update_hot_reload_status(self):
        """更新热加载状态显示（由定时器只能调用，用于补救显示，但在独立进程模式下通常返回空）"""
        if self.collector_thread:
            # 兼容：如果线程能返回状态则使用，否则保持原样（由信号控制）
            status = self.collector_thread.get_hot_reload_status()
            if status:
                current_text = self.hot_reload_label.text()
                new_text = f" | {status}"
                if current_text != new_text:
                    self.hot_reload_label.setText(new_text)

    # --------------------
    # 自动启动倒计时相关
    # --------------------
    def _start_auto_countdown(self, seconds: int = 30):
        """启动自动倒计时，倒计时结束会自动调用 start_collector"""
        try:
            if not hasattr(self, "_auto_start_timer"):
                self._auto_start_timer = QTimer(self)
                self._auto_start_timer.setInterval(1000)
                self._auto_start_timer.timeout.connect(self._auto_start_countdown_tick)
            self.auto_start_remaining = int(seconds)
            self.auto_start_countdown_label.setText(
                f"自动启动: {self.auto_start_remaining}s"
            )
            self.auto_start_countdown_label.setVisible(True)
            # 显示停止自动启动按钮
            if hasattr(self, "stop_auto_start_btn"):
                self.stop_auto_start_btn.setVisible(True)
            self._auto_start_timer.start()
            self.auto_start_active = True
            self.log(f"⏱️ 将在 {seconds} 秒后自动启动采集，点击「停止自动启动」可取消")
        except Exception as e:
            # 保护性捕获，避免影响主流程
            self.log(f"⚠️ 自动启动倒计时启动失败: {e}")

    def _stop_auto_countdown(self, user_cancelled: bool = True):
        """停止并隐藏自动倒计时

        Args:
            user_cancelled: 是否为用户主动取消（True则显示取消日志）
        """
        # 如果倒计时正在运行，记录取消日志
        was_active = getattr(self, "auto_start_active", False)
        try:
            if hasattr(self, "_auto_start_timer") and self._auto_start_timer.isActive():
                self._auto_start_timer.stop()
        except Exception as e:
            print(f"Auto-start timer stop failed: {e}")
        self.auto_start_active = False
        try:
            if hasattr(self, "auto_start_countdown_label"):
                self.auto_start_countdown_label.setVisible(False)
                self.auto_start_countdown_label.setText("")
            # 隐藏停止自动启动按钮
            if hasattr(self, "stop_auto_start_btn"):
                self.stop_auto_start_btn.setVisible(False)
            # 记录取消日志（仅在用户主动点击按钮时显示）
            if was_active and user_cancelled:
                self.log("✅ 已取消自动启动")
        except Exception as e:
            print(f"Auto-start UI reset failed: {e}")

    def _auto_start_countdown_tick(self):
        """倒计时每秒回调"""
        try:
            self.auto_start_remaining = max(
                0, int(getattr(self, "auto_start_remaining", 0)) - 1
            )
            if self.auto_start_remaining > 0:
                self.auto_start_countdown_label.setText(
                    f"自动启动: {self.auto_start_remaining}s"
                )
            else:
                # 倒计时结束
                self._stop_auto_countdown(user_cancelled=False)
                # 仅在未运行且按钮可用时自动启动
                if (
                    getattr(self, "start_collector_btn", None)
                    and self.start_collector_btn.isEnabled()
                ):
                    self.log("⏱️ 倒计时结束，自动启动采集")
                    self.start_collector()
        except Exception as e:
            self.log(f"⚠️ 自动倒计时出错: {e}")


# 全局异常钩子
def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    error_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    try:
        logger.critical(f"【未捕获异常】\n{error_msg}")
        for handler in logger.handlers:
            handler.flush()
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


sys.excepthook = handle_exception


def main():
    if not ensure_single_instance(
        "Local\\ModbusProject.ModbusTool.SingleInstance",
        "Modbus 采集工具",
    ):
        return 1

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    try:
        window = DualToolMainWindow()
        window.show()
        exit_code = app.exec()
    except Exception as e:
        print(f"程序启动失败: {e}")
        traceback.print_exc()
        exit_code = 1
    finally:
        _release_single_instance()

    # 正常退出，让 Python 解释器执行所有清理（atexit 钩子、__del__ 等）
    # 不再使用 os._exit()，避免跳过正常清理流程
    return exit_code


if __name__ == "__main__":
    # 支持 PyInstaller 打包后的多进程
    multiprocessing.freeze_support()
    sys.exit(main())
