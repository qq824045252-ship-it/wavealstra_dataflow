"""
统一配置工具 - 合并数据库查询配置和报表配置
使用 PyQt6 和 QTabWidget 实现，原生样式
"""

import sys
import os
import atexit
import ctypes
import json
import copy
import queue
import time
import threading
import logging
from logging.handlers import RotatingFileHandler
import requests
import subprocess
import platform
import socket
import multiprocessing
import shutil
import traceback
import faulthandler
from pathlib import Path
from datetime import datetime
from typing import Optional

if os.name == "nt":
    from ctypes import wintypes


from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QTableWidget, QTableWidgetItem, QPushButton, QLabel, QGroupBox,
    QMessageBox, QFileDialog, QHeaderView, QDialog, QFormLayout, QLineEdit,
    QSpinBox, QGridLayout, QListWidget, QAbstractItemView,
    QCheckBox, QRadioButton, QButtonGroup, QInputDialog, QTextEdit, QComboBox,
    QSystemTrayIcon, QMenu
)
from PyQt6.QtCore import Qt, QTimer, QPoint, pyqtSignal, QObject, QThread, QElapsedTimer
from PyQt6.QtGui import QColor, QIcon, QPixmap, QPainter, QBrush, QAction
import taos
try:
    from taos.connection import TaosConnection
except ImportError:
    TaosConnection = None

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

def connect_tdengine(host, port):
    """建立TDengine连接，兼容 taos.connect 和 TaosConnection"""
    if TaosConnection:
        return TaosConnection(host=host, port=port)
    elif hasattr(taos, 'connect'):
        return taos.connect(host=host, port=port)
    else:
        raise ImportError("无法找到有效的 TDengine 连接方法 (taos.connect 或 TaosConnection)")


# 全局样式表 - 修复鼠标悬停背景变红的问题
DEFAULT_API_PORT = 8000

def _is_dark_mode():
    """检测系统是否处于暗黑模式"""
    app = QApplication.instance()
    if app:
        palette = app.palette()
        bg = palette.color(palette.ColorRole.Window)
        # 背景亮度低于128则认为是暗黑模式
        return bg.lightness() < 128
    return False

def _get_global_stylesheet():
    """根据当前主题返回全局样式表"""
    dark = _is_dark_mode()
    if dark:
        hover_bg = "transparent"
        pressed_bg = "#1A3A5C"
        selected_bg = "#264F78"
        selected_fg = "#FFFFFF"
        hover_border = "#4FC3F7"
    else:
        hover_bg = "transparent"
        pressed_bg = "#E3F2FD"
        selected_bg = "#E3F2FD"
        selected_fg = "#000000"
        hover_border = "#2196F3"
    return f"""
/* 修复按钮悬停背景变红的问题 */
QPushButton:hover {{
    background-color: {hover_bg};
    border: 1px solid {hover_border};
}}

QPushButton:pressed {{
    background-color: {pressed_bg};
}}

/* 修复QGroupBox悬停效果 */
QGroupBox:hover {{
    background-color: transparent;
}}

/* 修复标签悬停效果 */
QLabel:hover {{
    background-color: transparent;
}}

/* 修复表格悬停效果 - 不覆盖选中状态 */
QTableWidget::item:hover:!selected {{
    background-color: transparent;
}}

/* 修复表格选中行 */
QTableWidget::item:selected {{
    background-color: {selected_bg};
    color: {selected_fg};
}}

/* 修复下拉框悬停效果 */
QComboBox:hover {{
    background-color: transparent;
}}

/* 修复SpinBox悬停效果 */
QSpinBox:hover {{
    background-color: transparent;
}}

/* 修复LineEdit悬停效果 */
QLineEdit:hover {{
    background-color: transparent;
}}
"""

# 兼容旧引用
GLOBAL_STYLESHEET = ""

# 导入对话框类
from config_tool import (
    ColumnConfigDialog, MappingConfigDialog, TableConfigDialog,
    MergeTablesDialog, DatabaseConfigDialog, CONFIG_FILE, DEFAULT_CONFIG,
    DBQueryConfigTool
)
from config_tool.fastapi_test_window import FastAPITestWindow

from report_config_tool.dialogs import (
    ConnectionTestDialog, GenerateDailyReportDialog, GenerateWeeklyReportDialog,
    GenerateMonthlyReportDialog, GenerateYearlyReportDialog,
    ReportPreviewDialog, ReportContentEditorDialog
)
from services.threshold_utils import DEFAULT_ZERO_GUARD_ABS

# Import the FastAPI process entry point
from fastapi_process import fastapi_process_entry

def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


# 配置日志写入程序所在文件夹
log_dir = get_app_dir() / "logs"
log_dir.mkdir(exist_ok=True)
log_file = log_dir / "fastapi_gui.log"

# 直接配置 root logger，避免 basicConfig 被其他导入提前占用而失效
root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(name)s - %(message)s")

# 按大小轮转，单个文件最大 10MB，保留 90 个历史文件
rotating_handler = RotatingFileHandler(
    log_file,
    maxBytes=10 * 1024 * 1024,
    backupCount=90,
    encoding="utf-8",
)
rotating_handler.setFormatter(formatter)

console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(formatter)

# 避免重复添加 handler
if not any(isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == str(log_file) for h in root_logger.handlers):
    root_logger.addHandler(rotating_handler)
if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in root_logger.handlers):
    root_logger.addHandler(console_handler)

logger = logging.getLogger(__name__)

# 启用 faulthandler，将段错误/崩溃信息输出到日志文件
faulthandler_log = log_dir / "fastapi_gui_crash.log"
try:
    faulthandler.enable(file=open(faulthandler_log, "a", encoding="utf-8"))
except Exception:
    pass


def _setup_global_exception_hook():
    """全局未捕获异常钩子，记录崩溃/意外退出信息到日志"""
    def _excepthook(exc_type, exc_value, exc_tb):
        logger.critical(
            "未捕获的异常: %s: %s\n%s",
            exc_type.__name__,
            exc_value,
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )
        # 继续调用默认钩子，保证在控制台/调试器中也有输出
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook


_setup_global_exception_hook()


def get_bundle_dir():
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).parent

def ensure_runtime_assets():
    if not getattr(sys, "frozen", False):
        return

    bundle_dir = get_bundle_dir()
    runtime_dir = get_app_dir()

    for name in (
        "db_query_config.json",
        "report_config.json",
        "report_config_backup.json",
        "data_analysis_config.json",
    ):
        src = bundle_dir / name
        dst = runtime_dir / name
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)

    src_threshold_dir = bundle_dir / "threshold_configs"
    dst_threshold_dir = runtime_dir / "threshold_configs"
    if src_threshold_dir.exists():
        for src_file in src_threshold_dir.rglob("*"):
            if not src_file.is_file():
                continue
            rel_path = src_file.relative_to(src_threshold_dir)
            dst_file = dst_threshold_dir / rel_path
            if not dst_file.exists():
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)

APP_DIR = get_app_dir()
ensure_runtime_assets()
if getattr(sys, "frozen", False):
    os.chdir(APP_DIR)


class FastAPISignals(QObject):
    """
    Signal class for thread-safe communication with the GUI.
    
    Since QTimer.singleShot cannot be safely used from child threads,
    we use Qt signals which are thread-safe by design.
    """
    log_received = pyqtSignal(str, str)  # message, level
    status_changed = pyqtSignal(str, object)  # state, data (port or message)
    error_occurred = pyqtSignal(str)  # error message


class FastAPIStopWorker(QThread):
    """
    Background worker for stopping the FastAPI child process.
    
    Implements a three-layer shutdown strategy in a QThread so the
    GUI main thread never blocks on process.join():
      1. Graceful: send stop command via cmd_queue, join(3s)
      2. Terminate: process.terminate(), join(1s)
      3. Kill: process.kill(), join(1s)
    
    Emits stop_finished signal when done, with the final state string.
    """
    stop_finished = pyqtSignal(str)   # "stopped" or "error"
    log_message = pyqtSignal(str, str)  # message, level

    def __init__(self, process: multiprocessing.Process, cmd_queue, parent=None):
        super().__init__(parent)
        self._process = process
        self._cmd_queue = cmd_queue

    def run(self):
        try:
            # Layer 1: Graceful stop via IPC
            if self._process and self._process.is_alive():
                try:
                    if self._cmd_queue:
                        self._cmd_queue.put_nowait({"cmd": "stop"})
                    self.log_message.emit("已发送优雅关闭命令，等待3秒...", "info")
                    logger.info("已发送优雅关闭命令给 FastAPI 子进程 (PID: %s)，等待3秒", self._process.pid)
                except Exception:
                    self.log_message.emit("无法发送停止命令，尝试强制终止...", "warning")
                    logger.warning("无法发送优雅关闭命令给 FastAPI 子进程 (PID: %s)，尝试强制终止", self._process.pid)

                self._process.join(timeout=3)

                if not self._process.is_alive():
                    self.log_message.emit("FastAPI服务器已优雅关闭", "info")
                    logger.info("FastAPI 子进程已优雅关闭 (PID: %s)", self._process.pid)
                    self.stop_finished.emit("stopped")
                    return
                else:
                    self.log_message.emit("优雅关闭超时，尝试强制终止...", "warning")
                    logger.warning("优雅关闭 FastAPI 子进程超时，尝试强制终止 (PID: %s)", self._process.pid)

            # Layer 2: Terminate
            if self._process and self._process.is_alive():
                try:
                    self._process.terminate()
                    self.log_message.emit("已发送终止信号，等待1秒...", "info")
                    logger.info("已发送终止信号给 FastAPI 子进程 (PID: %s)，等待1秒", self._process.pid)
                    self._process.join(timeout=1)
                except Exception as e:
                    self.log_message.emit(f"终止进程时出错: {e}", "error")
                    logger.error("终止 FastAPI 子进程时出错: %s", e)

                if not self._process.is_alive():
                    self.log_message.emit("FastAPI服务器已终止", "info")
                    logger.info("FastAPI 子进程已终止 (PID: %s)", self._process.pid)
                    self.stop_finished.emit("stopped")
                    return
                else:
                    self.log_message.emit("终止超时，强制杀死进程...", "warning")
                    logger.warning("终止 FastAPI 子进程超时，准备强制杀死 (PID: %s)", self._process.pid)

            # Layer 3: Kill
            if self._process and self._process.is_alive():
                try:
                    self._process.kill()
                    self._process.join(timeout=1)
                    self.log_message.emit("FastAPI服务器进程已强制杀死", "info")
                    logger.info("FastAPI 子进程已强制杀死 (PID: %s)", self._process.pid)
                except Exception as e:
                    self.log_message.emit(f"杀死进程时出错: {e}", "error")
                    logger.error("强制杀死 FastAPI 子进程时出错: %s", e)

            # Final verification
            if self._process and self._process.is_alive():
                self.log_message.emit("严重错误: 进程无法被杀死", "error")
                logger.critical("严重错误: FastAPI 子进程无法被杀死 (PID: %s)", self._process.pid)
                self.stop_finished.emit("error")
            else:
                logger.info("FastAPI 子进程停止流程完成")
                self.stop_finished.emit("stopped")

        except Exception as e:
            self.log_message.emit(f"停止工作线程出错: {e}", "error")
            self.stop_finished.emit("error")


class DBQueryTab(QWidget):
    """数据库查询配置标签页 - 使用多进程隔离FastAPI服务器"""
    
    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        # 默认不加载配置文件，使用默认配置
        self.config = DEFAULT_CONFIG.copy()
        
        # Multiprocessing components for FastAPI isolation (Queue-based IPC)
        self.fastapi_process: Optional[multiprocessing.Process] = None
        self.msg_queue: Optional[multiprocessing.Queue] = None
        self.cmd_queue: Optional[multiprocessing.Queue] = None
        self._stop_worker: Optional[FastAPIStopWorker] = None
        
        # IPC communication timer (non-blocking poll)
        self.ipc_timer = QTimer(self)
        self.ipc_timer.setInterval(50)  # 50ms poll interval
        self.ipc_timer.timeout.connect(self._poll_ipc_messages)
        
        # Signals for thread-safe GUI updates
        self.signals = FastAPISignals()
        self.signals.log_received.connect(self._on_log_received)
        self.signals.status_changed.connect(self._on_status_changed)
        self.signals.error_occurred.connect(self._on_error_occurred)
        
        # State tracking
        self.log_buffer = []
        self.is_fastapi_running = False
        self.auto_start_stopped = False
        self._shutdown_in_progress = False
        
        # Error popup cooldown (2s between popups)
        self._last_error_timer = QElapsedTimer()
        self._last_error_timer.start()
        # Force initial elapsed > 2000 so first error always shows
        self._error_cooldown_ms = 2000
        
        # Auto-start countdown timer
        self.startup_timer = QTimer(self)
        self.startup_timer.setInterval(1000)
        self.startup_timer.timeout.connect(self._on_startup_countdown_tick)
        
        self.init_ui()
    
    def init_ui(self):
        """初始化UI"""
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # ========== 配置操作按钮栏 ==========
        button_layout = QHBoxLayout()
        button_layout.setSpacing(5)
        
        # 配置文件下拉选择
        self.config_combo = QComboBox()
        self.config_combo.setMinimumWidth(200)
        self.config_combo.currentTextChanged.connect(self.load_selected_config)
        button_layout.addWidget(self.config_combo)

        # 刷新配置列表按钮
        refresh_config_btn = QPushButton("刷新")
        refresh_config_btn.setToolTip("刷新配置文件列表")
        refresh_config_btn.clicked.connect(self.refresh_config_list)
        button_layout.addWidget(refresh_config_btn)

        new_config_btn = QPushButton("新建配置")
        new_config_btn.clicked.connect(self.new_config)
        button_layout.addWidget(new_config_btn)
        
        save_as_config_btn = QPushButton("配置另存为")
        save_as_config_btn.clicked.connect(self.save_config_as)
        button_layout.addWidget(save_as_config_btn)
        
        save_all_btn = QPushButton("保存所有配置")
        save_all_btn.clicked.connect(self.save_all_config)
        button_layout.addWidget(save_all_btn)
        
        load_config_btn = QPushButton("加载配置文件")
        load_config_btn.clicked.connect(self.load_config_dialog)
        button_layout.addWidget(load_config_btn)
        
        button_layout.addStretch()
        
        main_layout.addLayout(button_layout)

        # 数据库连接配置 和 FastAPI 服务器配置 放在同一行
        config_row_layout = QHBoxLayout()

        # 数据库连接配置
        db_group = QGroupBox("数据库连接配置")
        db_layout = QHBoxLayout()

        self.db_info_label = QLabel()
        self.update_db_info_label()
        db_layout.addWidget(self.db_info_label)

        # 连接状态标签
        self.main_status_label = QLabel("")
        db_layout.addWidget(self.main_status_label)

        db_layout.addStretch()

        # 测试连接按钮
        test_conn_btn = QPushButton("测试连接")
        test_conn_btn.clicked.connect(self.test_database_connection)
        db_layout.addWidget(test_conn_btn)

        db_config_btn = QPushButton("修改连接配置")
        db_config_btn.clicked.connect(self.config_database)
        db_layout.addWidget(db_config_btn)

        db_group.setLayout(db_layout)
        config_row_layout.addWidget(db_group)

        # FastAPI 服务器配置
        api_group = QGroupBox("FastAPI 服务器配置")
        api_layout = QHBoxLayout()

        self.api_info_label = QLabel()
        self.update_api_info_label()
        api_layout.addWidget(self.api_info_label)

        api_layout.addStretch()

        # 快速设置按钮
        quick_set_api_btn = QPushButton("快速设置API地址")
        quick_set_api_btn.clicked.connect(self.quick_set_api_address)
        api_layout.addWidget(quick_set_api_btn)

        api_config_btn = QPushButton("修改API配置")
        api_config_btn.clicked.connect(self.config_api_server)
        api_layout.addWidget(api_config_btn)

        api_group.setLayout(api_layout)
        config_row_layout.addWidget(api_group)

        main_layout.addLayout(config_row_layout)

        # 表配置
        table_group = QGroupBox("表配置列表")
        table_layout = QVBoxLayout()

        # 表格
        self.table_widget = QTableWidget()
        self.table_widget.setColumnCount(7)
        self.table_widget.setHorizontalHeaderLabels([
            '排序', '名称/数据库', '超级表', '子表/合并子表', '时间戳列', '编辑/配置列', '删除'
        ])

        # 设置列宽
        header = self.table_widget.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)

        # 设置交替行颜色
        self.table_widget.setAlternatingRowColors(True)

        table_layout.addWidget(self.table_widget)

        # 按钮
        btn_layout = QHBoxLayout()

        add_btn = QPushButton("添加普通表")
        add_btn.clicked.connect(self.add_table_config)
        btn_layout.addWidget(add_btn)

        add_merge_btn = QPushButton("添加合并表")
        add_merge_btn.clicked.connect(self.add_merged_table_config)
        btn_layout.addWidget(add_merge_btn)

        btn_layout.addStretch()

        mapping_btn = QPushButton("配置产线映射")
        mapping_btn.clicked.connect(self.config_mapping)
        btn_layout.addWidget(mapping_btn)

        table_layout.addLayout(btn_layout)
        table_group.setLayout(table_layout)
        main_layout.addWidget(table_group)

        # FastAPI 服务控制 - 紧凑布局
        service_group = QGroupBox("FastAPI 服务终端")
        service_group.setMaximumHeight(240)  # 调整包括终端显示的高度
        service_group.setStyleSheet("""
            QGroupBox {
                border: 1px solid #ccc;
                border-radius: 3px;
                margin-top: 8px; /* 为标题预留空间 */
                padding-top: 0px;
                padding-bottom: 4px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 8px;
                top: 0px; /* 标题上调 */
                padding: 0 3px;
            }
        """)
        service_layout = QVBoxLayout()
        service_layout.setSpacing(2)
        # 调整边距：顶部尽量小但要避开标题，底部 4px
        service_layout.setContentsMargins(6, 10, 6, 4)

        # 第一行：标题、状态和控制按钮
        top_row = QHBoxLayout()
        top_row.setSpacing(4)

        # 左侧：信息标签
        self.service_info_label = QLabel(f"端口: {self._get_api_port()}")
        top_row.addWidget(self.service_info_label)

        # 分隔线
        separator = QLabel("|")
        separator.setStyleSheet("color: #666;")
        top_row.addWidget(separator)

        # 服务状态显示
        self.status_label = QLabel("未启动")
        self.status_label.setStyleSheet("color: #f44336;")  # 红色表示未启动
        top_row.addWidget(self.status_label)

        top_row.addStretch()

        # 启动倒计时显示（原生样式）
        self.start_countdown_seconds = 30
        self.countdown_label = QLabel("自动启动: 30s")
        self.countdown_label.setVisible(False)  # 初始隐藏
        top_row.addWidget(self.countdown_label)

        stop_countdown_btn = QPushButton("停止自动启动")
        stop_countdown_btn.setFixedWidth(88)
        stop_countdown_btn.setFixedHeight(24)
        stop_countdown_btn.clicked.connect(self.stop_auto_start_countdown)
        stop_countdown_btn.setVisible(False)  # 初始隐藏
        top_row.addWidget(stop_countdown_btn)
        self.stop_countdown_btn = stop_countdown_btn

        # 控制按钮
        run_fastapi_btn = QPushButton("启动服务")
        run_fastapi_btn.setFixedWidth(70)  # 宽度略微减小
        run_fastapi_btn.setFixedHeight(24)  # 高度 24px
        run_fastapi_btn.clicked.connect(self.run_fastapi_server)
        top_row.addWidget(run_fastapi_btn)
        self.run_fastapi_btn = run_fastapi_btn  # Store reference

        stop_fastapi_btn = QPushButton("停止服务")
        stop_fastapi_btn.setFixedWidth(70)
        stop_fastapi_btn.setFixedHeight(24)
        stop_fastapi_btn.clicked.connect(self.stop_fastapi_server)
        stop_fastapi_btn.setEnabled(False)
        top_row.addWidget(stop_fastapi_btn)
        self.stop_fastapi_btn = stop_fastapi_btn

        clear_port_btn = QPushButton("清除端口")
        clear_port_btn.setFixedWidth(65)  # 宽度略微减小
        clear_port_btn.setFixedHeight(24)  # 高度 24px
        clear_port_btn.clicked.connect(self.clear_port_8000)
        top_row.addWidget(clear_port_btn)

        fastapi_test_btn = QPushButton("测试工具")
        fastapi_test_btn.setFixedWidth(65)  # 宽度略微减小
        fastapi_test_btn.setFixedHeight(24)  # 高度 24px
        fastapi_test_btn.clicked.connect(self.open_fastapi_test)
        top_row.addWidget(fastapi_test_btn)

        service_layout.addLayout(top_row)

        # 日志区域（模拟终端显示）
        self.log_text_edit = QTextEdit()
        self.log_text_edit.setReadOnly(True)
        self.log_text_edit.setFixedHeight(180)  # 增加高度
        self.log_text_edit.setPlaceholderText("等待服务启动...")
        
        # 终端样式：深色背景，绿色/白色文字，等宽字体
        self.log_text_edit.setStyleSheet("""
            QTextEdit { 
                background-color: #1E1E1E; 
                color: #D4D4D4; 
                font-family: Consolas, "Courier New", monospace;
                font-size: 11px; 
                border: 1px solid #333;
                padding: 4px;
            }
        """)
        self.log_text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        service_layout.addWidget(self.log_text_edit)

        service_group.setLayout(service_layout)
        main_layout.addWidget(service_group)

        # 初始化显示
        self.refresh_table()
        self.start_fastapi_countdown()

    # ============= 数据库查询配置相关方法 =============
    
    def config_mapping(self):
        """配置产线名称到子表的映射"""
        if 'line_to_sub_table_mapping' not in self.config:
            self.config['line_to_sub_table_mapping'] = {}

        dialog = MappingConfigDialog(self, self.config['line_to_sub_table_mapping'], full_config=self.config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config['line_to_sub_table_mapping'] = dialog.get_mappings()
            QMessageBox.information(self, "成功", "产线映射配置已更新")

    def update_db_info_label(self):
        """更新数据库信息标签"""
        db_config = self.config.get('database', {})
        ip = db_config.get('ip', 'N/A')
        port = db_config.get('port', 'N/A')
        self.db_info_label.setText(f"IP: {ip}  |  端口: {port}")

    def update_api_info_label(self):
        """更新FastAPI服务器信息标签"""
        api_config = self.config.get('api_server', {})
        ip = api_config.get('ip', 'N/A')
        port = api_config.get('port', DEFAULT_API_PORT)
        self.api_info_label.setText(f"API地址: http://{ip}:{port}")
        if hasattr(self, 'service_info_label'):
            self.service_info_label.setText(f"端口: {port}")

    def _get_api_port(self):
        api_config = self.config.get('api_server', {})
        port = api_config.get('port')
        return port if isinstance(port, int) else DEFAULT_API_PORT

    def test_database_connection(self):
        """测试数据库连接（带超时）"""
        db_config = self.config.get('database', {})
        ip = db_config.get('ip', '192.0.2.50')
        port = db_config.get('port', 6030)
        logger.info("开始测试数据库连接: %s:%s", ip, port)

        self.main_status_label.setText("正在连接...（超时时间5秒）")
        QApplication.processEvents()

        result_queue = queue.Queue()

        def connect_worker():
            conn = None
            try:
                conn = connect_tdengine(host=ip, port=port)
                cursor = conn.cursor()
                cursor.execute("SELECT SERVER_VERSION()")
                version_info = cursor.fetchone()
                cursor.close()
                result_queue.put(('success', version_info[0] if version_info else '未知'))
            except Exception as e:
                result_queue.put(('error', str(e)))
            finally:
                if conn:
                    try:
                        conn.close()
                    except Exception:
                        pass

        connect_thread = threading.Thread(target=connect_worker, daemon=True)
        connect_thread.start()

        timeout = 5
        start_time = time.time()
        while connect_thread.is_alive() and (time.time() - start_time) < timeout:
            QApplication.processEvents()
            time.sleep(0.1)

        if connect_thread.is_alive():
            self.main_status_label.setText("连接超时")
            logger.warning("数据库连接超时: %s:%s", ip, port)
            QMessageBox.critical(self, "连接超时",
                f"连接数据库超时（{timeout}秒）！\n\n"
                f"服务器地址: {ip}:{port}\n\n"
                f"请检查:\n"
                f"1. IP地址是否正确\n"
                f"2. 网络是否可达\n"
                f"3. TDengine服务是否已启动")
            return

        try:
            status, data = result_queue.get_nowait()
            if status == 'success':
                self.main_status_label.setText(f"连接成功！版本: {data}")
                logger.info("数据库连接成功: %s:%s, 版本: %s", ip, port, data)
                QMessageBox.information(self, "连接成功",
                    f"成功连接到 TDengine 数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"服务器版本: {data}")
            else:
                self.main_status_label.setText("连接失败")
                logger.error("数据库连接失败: %s:%s, 错误: %s", ip, port, data)
                QMessageBox.critical(self, "连接失败",
                    f"无法连接到数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"错误信息: {data}\n\n"
                    f"请检查:\n"
                    f"1. IP地址和端口是否正确\n"
                    f"2. TDengine服务是否已启动\n"
                    f"3. 网络是否可达")
        except queue.Empty:
            self.main_status_label.setText("未知错误")
            logger.error("数据库连接测试返回未知错误: %s:%s", ip, port)

    def config_database(self):
        """配置数据库连接"""
        if 'database' not in self.config:
            self.config['database'] = {
                'ip': '192.0.2.50',
                'port': 6030,
                'database_name': 'modbusdb'
            }
        dialog = DatabaseConfigDialog(self, self.config['database'])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config['database'] = dialog.get_data()
            self.update_db_info_label()

    def add_table_config(self):
        """添加表配置"""
        dialog = TableConfigDialog(self, db_config=self.config.get('database', {}), full_config=self.config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            table_data = dialog.get_data()
            if table_data['sub_table']:
                self.config['tables'].append(table_data)
                self.refresh_table()
                QMessageBox.information(self, "成功", "表配置已添加")
            else:
                QMessageBox.warning(self, "警告", "子表名称不能为空")

    def edit_table_config(self, idx):
        """编辑表配置"""
        if idx < len(self.config['tables']):
            table_data = self.config['tables'][idx]
            dialog = TableConfigDialog(self, table_data.copy(), db_config=self.config.get('database', {}), full_config=self.config)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.config['tables'][idx] = dialog.get_data()
                self.refresh_table()
                QMessageBox.information(self, "成功", "表配置已更新")

    def delete_table_config(self, idx):
        """删除表配置"""
        if idx < len(self.config['tables']):
            reply = QMessageBox.question(
                self, "确认删除", "确实要删除这个表配置吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.config['tables'].pop(idx)
                self.refresh_table()

    def config_table_columns(self, idx):
        """配置表的列"""
        if idx < len(self.config['tables']):
            table_data = self.config['tables'][idx]
            if not table_data.get('columns'):
                QMessageBox.warning(self, "警告", "该表没有列配置信息，请先点击编辑从数据库读取列")
                return

            dialog = ColumnConfigDialog(self, table_data['columns'])
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.config['tables'][idx]['columns'] = dialog.get_columns()
                QMessageBox.information(self, "成功", "列配置已更新")

    def add_merged_table_config(self):
        """添加合并表配置"""
        dialog = MergeTablesDialog(self, db_config=self.config.get('database', {}))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            merge_data = dialog.get_data()
            if merge_data['sub_tables']:
                if 'merged_tables' not in self.config:
                    self.config['merged_tables'] = []
                if not merge_data.get('columns'):
                    merge_data['columns'] = []
                self.config['merged_tables'].append(merge_data)
                self.refresh_table()
                QMessageBox.information(self, "成功", "合并表配置已添加")
            else:
                QMessageBox.warning(self, "警告", "请至少选择一个子表")

    def edit_merged_table_config(self, idx):
        """编辑合并表配置"""
        if idx < len(self.config.get('merged_tables', [])):
            merge_data = self.config['merged_tables'][idx].copy()
            dialog = MergeTablesDialog(self, merge_data, db_config=self.config.get('database', {}))
            if dialog.exec() == QDialog.DialogCode.Accepted:
                updated_data = dialog.get_data()
                if not updated_data.get('columns'):
                    updated_data['columns'] = []
                self.config['merged_tables'][idx] = updated_data
                self.refresh_table()
                QMessageBox.information(self, "成功", "合并表配置已更新")

    def delete_merged_table_config(self, idx):
        """删除合并表配置"""
        if idx < len(self.config.get('merged_tables', [])):
            reply = QMessageBox.question(
                self, "确认删除", "确实要删除这个合并表配置吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.config['merged_tables'].pop(idx)
                self.refresh_table()

    def config_merged_table_columns(self, idx):
        """配置合并表的列"""
        if idx < len(self.config.get('merged_tables', [])):
            merge_data = self.config['merged_tables'][idx]

            if not merge_data.get('columns'):
                sub_tables = merge_data.get('sub_tables', [])
                if not sub_tables:
                    QMessageBox.warning(self, "警告", "该合并表没有选择子表")
                    return

                try:
                    conn = connect_tdengine(
                        host=self.config['database'].get('ip', '192.0.2.50'),
                        port=self.config['database'].get('port', 6030)
                    )
                    cursor = conn.cursor()
                    db_name = merge_data.get('database_name', 'modbusdb')
                    cursor.execute(f"USE {db_name}")

                    all_columns = {}
                    for sub_table in sub_tables:
                        try:
                            cursor.execute(f"DESCRIBE `{sub_table}`")
                            columns_info = cursor.fetchall()

                            for col_info in columns_info:
                                col_name = col_info[0]
                                if col_name not in all_columns:
                                    all_columns[col_name] = {
                                        'name': col_name,
                                        'visible': True,
                                        'custom_name': ''
                                    }
                        except Exception as e:
                            print(f"获取表 {sub_table} 的列失败: {e}")

                    merge_data['columns'] = list(all_columns.values())

                    cursor.close()
                    conn.close()

                    if merge_data['columns']:
                        QMessageBox.information(self, "成功",
                            f"已从 {len(sub_tables)} 个子表获取 {len(merge_data['columns'])} 个列")
                    else:
                        QMessageBox.warning(self, "警告", "无法获取列信息")
                        return
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"获取列信息失败: {e}")
                    return

            if merge_data.get('columns'):
                dialog = ColumnConfigDialog(self, merge_data['columns'])
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    self.config['merged_tables'][idx]['columns'] = dialog.get_columns()
                    QMessageBox.information(self, "成功", "列配置已更新")
            else:
                QMessageBox.warning(self, "警告", "无法获取列配置信息")

    def refresh_table(self):
        """刷新表显示 - 支持普通表和合并表"""
        self.table_widget.setRowCount(0)

        row = 0

        # 显示普通表配置
        for idx, table_config in enumerate(self.config.get('tables', [])):
            self.add_table_row(row, '普通表', table_config, idx, is_merged=False)
            row += 1

        # 显示合并表配置
        for idx, merge_config in enumerate(self.config.get('merged_tables', [])):
            self.add_table_row(row, '合并表', merge_config, idx, is_merged=True)
            row += 1

    def add_table_row(self, row, table_type, config, idx, is_merged=False):
        """添加一行到表格"""
        self.table_widget.insertRow(row)
        self.table_widget.setRowHeight(row, 40)

        # 排序按钮
        sort_layout = QHBoxLayout()
        sort_layout.setContentsMargins(2, 2, 2, 2)
        sort_layout.setSpacing(2)

        up_btn = QPushButton("↑")
        up_btn.setFixedSize(30, 20)
        up_btn.clicked.connect(lambda checked, i=idx, m=is_merged: self.move_table_up(i, m))
        sort_layout.addWidget(up_btn)

        down_btn = QPushButton("↓")
        down_btn.setFixedSize(30, 20)
        down_btn.clicked.connect(lambda checked, i=idx, m=is_merged: self.move_table_down(i, m))
        sort_layout.addWidget(down_btn)

        sort_widget = QWidget()
        sort_widget.setLayout(sort_layout)
        self.table_widget.setCellWidget(row, 0, sort_widget)

        # 名称/数据库名称
        if is_merged:
            item = QTableWidgetItem(config.get('name', '未命名'))
            item.setForeground(QColor('#2196F3'))
        else:
            item = QTableWidgetItem(config.get('database_name', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 1, item)

        # 超级表名称
        item = QTableWidgetItem(config.get('super_table', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 2, item)

        # 子表/合并子表
        if is_merged:
            sub_tables = config.get('sub_tables', [])
            if sub_tables:
                text = f"{len(sub_tables)}个子表\n" + ", ".join(sub_tables[:3])
                if len(sub_tables) > 3:
                    text += "..."
                item = QTableWidgetItem(text)
                item.setToolTip(", ".join(sub_tables))
            else:
                item = QTableWidgetItem("无子表")
        else:
            item = QTableWidgetItem(config.get('sub_table', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 3, item)

        # 时间戳列
        item = QTableWidgetItem(config.get('timestamp_column', 'ts'))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 4, item)

        # 编辑/配置列按钮
        op_layout = QHBoxLayout()

        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(lambda checked, i=idx: self.edit_merged_table_config(i) if is_merged else self.edit_table_config(i))
        op_layout.addWidget(edit_btn)

        col_btn = QPushButton("配置列")
        col_btn.clicked.connect(lambda checked, i=idx: self.config_merged_table_columns(i) if is_merged else self.config_table_columns(i))
        op_layout.addWidget(col_btn)

        op_layout.addStretch()
        op_layout.setContentsMargins(5, 5, 5, 5)

        op_widget = QWidget()
        op_widget.setLayout(op_layout)
        self.table_widget.setCellWidget(row, 5, op_widget)

        # 删除按钮
        delete_layout = QHBoxLayout()
        delete_layout.addStretch()

        delete_btn = QPushButton("删除")
        delete_btn.clicked.connect(lambda checked, i=idx: self.delete_merged_table_config(i) if is_merged else self.delete_table_config(i))

        delete_layout.addWidget(delete_btn)
        delete_layout.addStretch()
        delete_layout.setContentsMargins(5, 5, 5, 5)

        delete_widget = QWidget()
        delete_widget.setLayout(delete_layout)
        self.table_widget.setCellWidget(row, 6, delete_widget)

    def move_table_up(self, idx, is_merged):
        """上移表配置"""
        if is_merged:
            tables = self.config.get('merged_tables', [])
            if idx > 0:
                tables[idx], tables[idx - 1] = tables[idx - 1], tables[idx]
                self.refresh_table()
        else:
            tables = self.config.get('tables', [])
            if idx > 0:
                tables[idx], tables[idx - 1] = tables[idx - 1], tables[idx]
                self.refresh_table()

    def move_table_down(self, idx, is_merged):
        """下移表配置"""
        if is_merged:
            tables = self.config.get('merged_tables', [])
            if idx < len(tables) - 1:
                tables[idx], tables[idx + 1] = tables[idx + 1], tables[idx]
                self.refresh_table()
        else:
            tables = self.config.get('tables', [])
            if idx < len(tables) - 1:
                tables[idx], tables[idx + 1] = tables[idx + 1], tables[idx]
                self.refresh_table()

    def load_config(self):
        """加载配置文件"""
        if Path(CONFIG_FILE).exists():
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 兼容性处理
                    for table in config.get('tables', []):
                        for col in table.get('columns', []):
                            if 'custom_name' not in col:
                                col['custom_name'] = ''

                    # 确保merged_tables字段存在
                    if 'merged_tables' not in config:
                        config['merged_tables'] = []

                    # 确保合并表的columns字段存在
                    for merge_table in config.get('merged_tables', []):
                        if 'columns' not in merge_table:
                            merge_table['columns'] = []
                        for col in merge_table.get('columns', []):
                            if 'custom_name' not in col:
                                col['custom_name'] = ''

                    logger.info("加载配置文件成功: %s", CONFIG_FILE)
                    return config
            except Exception as e:
                logger.error("加载配置文件失败: %s, 错误: %s", CONFIG_FILE, e)
                print(f"加载配置失败: {e}")
        else:
            logger.info("配置文件不存在，使用默认配置: %s", CONFIG_FILE)
        return DEFAULT_CONFIG.copy()

    def save_config(self):
        """保存配置文件"""
        try:
            self.config['version'] = "2.0"
            self.config['last_modified'] = time.strftime("%Y-%m-%d %H:%M:%S")

            if 'merged_tables' not in self.config:
                self.config['merged_tables'] = []

            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
            logger.info("保存配置文件成功: %s", CONFIG_FILE)
            QMessageBox.information(self, "成功", f"配置已保存到 {CONFIG_FILE}")
        except Exception as e:
            logger.error("保存配置文件失败: %s, 错误: %s", CONFIG_FILE, e)
            QMessageBox.critical(self, "错误", f"保存配置失败: {e}")

    def load_config_from_file(self, file_path):
        """从指定文件加载配置"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            if 'merged_tables' not in config:
                config['merged_tables'] = []
            
            # 兼容性处理
            for table in config.get('tables', []):
                for col in table.get('columns', []):
                    if 'custom_name' not in col:
                        col['custom_name'] = ''
            
            # 确保合并表的columns字段存在
            for merge_table in config.get('merged_tables', []):
                if 'columns' not in merge_table:
                    merge_table['columns'] = []
                for col in merge_table.get('columns', []):
                    if 'custom_name' not in col:
                        col['custom_name'] = ''

            self.config = config
            self.update_db_info_label()
            self.update_api_info_label()
            self.refresh_table()
            # self.statusBar().showMessage("配置已加载", 3000) # DBQueryTab doesn't have statusBar
            return True, "配置已加载"
        except Exception as e:
            msg = f"加载配置失败: {e}"
            logger.error(msg)
            return False, msg

    def load_config_dialog(self):
        """加载配置文件对话框"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择配置文件", "", "JSON Files (*.json)"
        )
        if file_path:
            success, msg = self.load_config_from_file(file_path)
            if success:
                QMessageBox.information(self, "成功", msg)
                if self.parent_window:
                    self.parent_window.statusBar().showMessage("配置文件已加载")
            else:
                QMessageBox.critical(self, "错误", msg)

    def refresh_config_list(self, force_refresh=False):
        """刷新配置文件列表
        
        Args:
            force_refresh: 是否强制重新扫描目录，默认为False使用缓存
        """
        # 使用缓存避免重复扫描（除非强制刷新）
        if not force_refresh and hasattr(self, '_config_files_cache') and self._config_files_cache:
            config_files = self._config_files_cache
            self.config_combo.blockSignals(True)
            self.config_combo.clear()
            for f in config_files:
                self.config_combo.addItem(f)
            self.config_combo.blockSignals(False)
            
            # 如果有配置文件，默认加载第一个
            if config_files:
                self.config_combo.setCurrentIndex(0)
                self.load_selected_config(config_files[0])
            return
        
        self.config_combo.blockSignals(True)
        self.config_combo.clear()

        current_dir = APP_DIR
        # 获取所有 json 文件
        json_files = list(current_dir.glob("*.json"))

        # 排除非配置文件
        config_files = []
        for f in json_files:
            if f.name == "package.json":
                continue
            if "db" not in f.stem.lower():
                continue
            config_files.append(f.name)
            self.config_combo.addItem(f.name)

        self.config_combo.blockSignals(False)
        
        # 缓存结果
        self._config_files_cache = config_files

        # 如果有配置文件，默认加载第一个
        if config_files:
            self.config_combo.setCurrentIndex(0)
            # 手动加载第一个配置
            self.load_selected_config(config_files[0])

    def load_selected_config(self, text):
        """加载选中的配置文件"""
        if not text:
            return

        current_dir = APP_DIR
        file_path = str(current_dir / text)

        success, msg = self.load_config_from_file(file_path)
        if success:
            if self.parent_window:
                self.parent_window.statusBar().showMessage(f"已加载配置: {text}", 3000)
        else:
            QMessageBox.critical(self, "错误", msg)

    def new_config(self):
        """新建配置"""
        reply = QMessageBox.question(
            self,
            "新建配置",
            "确定要创建新的配置吗？这将清除当前的所有配置并恢复到默认状态。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # 使用默认配置
                default_config = DEFAULT_CONFIG
                # 保存到配置文件
                with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                    json.dump(default_config, f, ensure_ascii=False, indent=2)
                
                # 重新加载配置
                self.config = self.load_config()
                self.update_db_info_label()
                self.update_api_info_label()
                self.refresh_table()
                
                QMessageBox.information(
                    self,
                    "新建配置成功",
                    "已创建新的默认配置并清空所有表配置。"
                )
                if self.parent_window:
                    self.parent_window.statusBar().showMessage("新建配置成功")
                
            except Exception as e:
                QMessageBox.critical(
                    self,
                    "新建配置失败",
                    f"创建新配置时出错：{str(e)}"
                )
                logger.error(f"新建配置失败：{e}")

    def save_config_as(self):
        """配置另存为"""
        script_dir = APP_DIR
        default_path = str(script_dir / "db_query_config_backup.json")
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "配置另存为",
            default_path,
            "JSON配置文件 (*.json)"
        )
        
        if not file_path:
            return
        
        try:
            # 保存当前界面/内存中的配置，而不是重新读取默认配置文件
            current_config = copy.deepcopy(self.config)
            current_config['version'] = "2.0"
            current_config['last_modified'] = time.strftime("%Y-%m-%d %H:%M:%S")
            if 'merged_tables' not in current_config:
                current_config['merged_tables'] = []
            
            # 保存到新文件
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(current_config, f, ensure_ascii=False, indent=2)
            
            QMessageBox.information(
                self,
                "配置另存为成功",
                f"配置已成功保存到：\n{file_path}"
            )
            if self.parent_window:
                self.parent_window.statusBar().showMessage(f"配置已保存到：{file_path}")
            
        except Exception as e:
            QMessageBox.critical(
                self,
                "配置另存为失败",
                f"保存配置时出错：{str(e)}"
            )
            logger.error(f"配置另存为失败：{e}")

    def save_all_config(self):
        """保存所有配置"""
        try:
            self.save_config()
            if self.parent_window:
                self.parent_window.statusBar().showMessage("所有配置已保存")
        except Exception as e:
            QMessageBox.critical(
                self,
                "保存配置失败",
                f"保存配置时出错：{str(e)}"
            )
            logger.error(f"保存所有配置失败：{e}")

    def open_fastapi_test(self):
        """打开FastAPI测试窗口"""
        try:
            api_config = self.config.get('api_server', {})
            api_ip = str(api_config.get('ip', '127.0.0.1')).strip() or '127.0.0.1'
            api_port = api_config.get('port', self._get_api_port())
            test_window = FastAPITestWindow(self)
            test_window.ip_input.setText(api_ip)
            test_window.port_input.setText(str(api_port))
            test_window.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开测试窗口失败: {e}")

    def clear_port_8000(self):
        """Clear port 8000"""
        try:
            port = self._get_api_port()
            current_pid = os.getpid()
            logger.info("开始清理端口占用: port=%s, current_pid=%s", port, current_pid)
            self.update_log(f"Checking and clearing port {port}...")

            # Terminate current FastAPI process (if exists)
            if self.fastapi_process:
                child_pid = self.fastapi_process.pid
                try:
                    self.update_log("Terminating FastAPI service process...")
                    self.fastapi_process.terminate()
                    self.fastapi_process.join(timeout=3)
                    if self.fastapi_process.is_alive():
                        self.fastapi_process.kill()
                        self.fastapi_process.join(timeout=1)
                    logger.info("已终止当前FastAPI子进程 (PID: %s)", child_pid)
                    self.update_log("FastAPI service process terminated")
                    self._cleanup_process()
                    self.fastapi_process = None
                except Exception as proc_e:
                    logger.error("终止FastAPI子进程失败: %s", proc_e)
                    self.update_log(f"Error terminating process: {str(proc_e)}")

            system = platform.system()

            if system == "Windows":
                query_script = (
                    f"$port = {port};"
                    "$conn = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1;"
                    "if ($conn) { $pid = $conn.OwningProcess;"
                    "$name = (Get-Process -Id $pid -ErrorAction SilentlyContinue).Name;"
                    "Write-Output \"$pid|$name\" }"
                )

                result = subprocess.run(
                    ["powershell", "-Command", query_script],
                    capture_output=True,
                    text=True,
                    encoding="utf-8"
                )

                output = result.stdout.strip() if result.stdout else ""
                pid = None
                process_name = ""
                if output and "|" in output:
                    pid_str, process_name = output.split("|", 1)
                    try:
                        pid = int(pid_str)
                    except ValueError:
                        pid = None

                if not pid:
                    QMessageBox.information(self, "Port Status", f"Port {port} is not in use, no cleanup needed")
                    self.status_label.setText("Not in use")
                    self.status_label.setStyleSheet("color: #666;")
                    self.update_log(f"Port {port} is not in use")
                elif pid == current_pid:
                    QMessageBox.warning(
                        self,
                        "Port In Use",
                        f"Port {port} is used by the current GUI process (PID: {pid}).\n"
                        "Stop the service from the GUI or close the app to release the port."
                    )
                    self.status_label.setText("In use")
                    self.status_label.setStyleSheet("color: #ff9800;")
                    self.update_log(f"Port {port} is owned by current process; skipped kill")
                else:
                    kill_script = f"Stop-Process -Id {pid} -Force"
                    subprocess.run(["powershell", "-Command", kill_script], capture_output=True, text=True)
                    QMessageBox.information(
                        self,
                        "Port Cleanup Completed",
                        f"Closed process using port {port}: {process_name} (PID: {pid})"
                    )
                    self.status_label.setText("Stopped")
                    self.status_label.setStyleSheet("color: #f44336;")
                    self.update_log(f"Port {port} has been released successfully")

            elif system == "Linux" or system == "Darwin":
                result = subprocess.run(
                    ["lsof", "-ti", f":{port}"],
                    capture_output=True,
                    text=True
                )

                pids = [p for p in result.stdout.split() if p.strip()] if result.stdout else []
                pids = [p for p in pids if p.isdigit()]
                pids = [p for p in pids if int(p) != current_pid]

                if pids:
                    for pid in pids:
                        subprocess.run(["kill", "-9", pid])
                    QMessageBox.information(
                        self,
                        "Port Cleanup Completed",
                        f"Processes using port {port} have been terminated (PIDs: {', '.join(pids)})"
                    )
                    self.status_label.setText("Stopped")
                    self.status_label.setStyleSheet("color: #f44336;")
                    self.update_log(f"Processes using port {port} have been terminated (PIDs: {', '.join(pids)})")
                elif result.returncode == 0:
                    QMessageBox.information(self, "Port Status", f"Port {port} is not in use")
                    self.status_label.setText("Not in use")
                    self.status_label.setStyleSheet("color: #666;")
                    self.update_log(f"Port {port} is not in use")
                else:
                    QMessageBox.information(self, "Port Status", f"Port {port} status check failed")
                    self.status_label.setText("Unknown")
                    self.status_label.setStyleSheet("color: #666;")
                    self.update_log(f"Port {port} status check failed")
            else:
                QMessageBox.warning(self, "Unsupported System", f"Current system {system} does not support one-click port clearing")
                self.status_label.setText("Not Supported")
                self.status_label.setStyleSheet("color: #f44336;")
                self.update_log(f"Unsupported system: {system}")

        except Exception as e:
            logger.exception("清理端口失败: port=%s, 错误: %s", port, e)
            QMessageBox.critical(self, "Error", f"Failed to clear port: {str(e)}")
            self.status_label.setText("Error")
            self.status_label.setStyleSheet("color: #f44336;")
            self.update_log(f"Failed to clear port: {str(e)}")

    def update_log(self, message, level="info"):
        """更新日志显示（线程安全）- 支持颜色编码"""
        # 使用信号确保在主线程中执行
        self.signals.log_received.emit(message, level)
    
    def _on_log_received(self, message: str, level: str):
        """处理从子进程接收到的日志（信号槽，在主线程执行）"""
        try:
            # 应用颜色编码
            color = "#D4D4D4"  # Default light gray
            if level == "error":
                color = "#FF6B6B"  # Red
            elif level == "warning":
                color = "#FFA500"  # Orange
            elif level == "info":
                color = "#D4D4D4"  # Light gray (default)

            # 格式化带颜色的HTML日志
            colored_message = f'<span style="color: {color};">{self._escape_html(message)}</span>'

            # 添加到缓冲区
            self.log_buffer.append({"message": message, "level": level, "html": colored_message})

            # 保持日志缓冲区大小 (最大5000行，超过时保留最新3000条并重建显示)
            if len(self.log_buffer) > 5000:
                self.log_buffer = self.log_buffer[-3000:]
                try:
                    self.log_text_edit.clear()
                    # 批量重建：用 HTML 拼接后一次性设置
                    html_lines = "<br>".join(entry["html"] for entry in self.log_buffer)
                    self.log_text_edit.setHtml(html_lines)
                except RuntimeError:
                    return  # widget 已销毁
            else:
                # 正常追加
                self.log_text_edit.append(colored_message)

            # 滚动到底部
            scrollbar = self.log_text_edit.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())
        except RuntimeError:
            pass  # widget 已销毁，忽略
    
    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters"""
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
                .replace("'", "&#x27;"))
    
    def _on_status_changed(self, state: str, data):
        """Handle child-process status updates on the GUI thread."""
        if state == "running":
            self.is_fastapi_running = True
            self.status_label.setText("运行中")
            self.status_label.setStyleSheet("color: #4caf50;")
            self.run_fastapi_btn.setEnabled(False)
            self.stop_fastapi_btn.setEnabled(True)
            self.stop_fastapi_countdown("自动启动: 运行中")
        elif state == "starting":
            self.status_label.setText("启动中...")
            self.status_label.setStyleSheet("color: #ff9800;")
        elif state == "stopping":
            self.status_label.setText("停止中...")
            self.status_label.setStyleSheet("color: #ff9800;")
        elif state == "stopped":
            self.is_fastapi_running = False
            self.status_label.setText("已停止")
            self.status_label.setStyleSheet("color: #f44336;")
            self.run_fastapi_btn.setEnabled(True)
            self.stop_fastapi_btn.setEnabled(False)
            self._cleanup_process()
        elif state == "error":
            self.is_fastapi_running = False
            error_msg = data if isinstance(data, str) else "未知错误"
            self.status_label.setText("启动失败")
            self.status_label.setStyleSheet("color: #f44336;")
            self.run_fastapi_btn.setEnabled(True)
            self.stop_fastapi_btn.setEnabled(False)
            self.update_log(f"错误: {error_msg}", "error")
            self._cleanup_process()
            if "in use" in error_msg.lower() or "端口" in error_msg or "port" in error_msg.lower():
                reply = QMessageBox.question(
                    self,
                    "端口被占用",
                    f"FastAPI 服务启动失败:\n{error_msg}\n\n是否强制释放端口？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    self.clear_port_8000()
            else:
                QMessageBox.critical(self, "启动失败", f"FastAPI 服务启动失败:\n{error_msg}")

        self._refresh_countdown_button_state()
        self._sync_tray_status()

    def _on_error_occurred(self, message: str):
        """处理错误信号（在主线程执行）- 带2秒冷却机制"""
        if self._last_error_timer.elapsed() > self._error_cooldown_ms:
            logger.error("FastAPI 进程错误: %s", message)
            self.update_log(f"错误: {message}", "error")
            QMessageBox.critical(self, "错误", f"FastAPI 进程错误:\n{message}")
            self._last_error_timer.restart()
        else:
            # 冷却期内只记录到日志区，不弹窗
            logger.warning("[抑制] FastAPI 进程错误: %s", message)
            self.update_log(f"[抑制] {message}", "error")

    def start_fastapi_countdown(self):
        """启动FastAPI自动启动倒计时"""
        self.start_countdown_seconds = 30
        self.auto_start_stopped = False
        self._update_countdown_label()
        if self.startup_timer.isActive():
            self.startup_timer.stop()
        self.startup_timer.start()
        self._refresh_countdown_button_state()
        self._sync_tray_status()

    def stop_fastapi_countdown(self, label_text=None, manual=False):
        """停止FastAPI自动启动倒计时"""
        if self.startup_timer.isActive():
            self.startup_timer.stop()
        self.auto_start_stopped = manual
        if label_text and hasattr(self, 'countdown_label'):
            self.countdown_label.setText(label_text)
        self._refresh_countdown_button_state()
        self._sync_tray_status()

    def stop_auto_start_countdown(self):
        """手动停止自动启动倒计时"""
        if self.is_fastapi_running:
            return
        if not self.startup_timer.isActive():
            self.stop_fastapi_countdown("自动启动: 已停止", manual=True)
            return
        self.update_log("已手动停止自动启动倒计时")
        self.stop_fastapi_countdown("自动启动: 已停止", manual=True)

    def _refresh_countdown_button_state(self):
        """同步倒计时控制按钮和标签显示状态"""
        is_counting = self.startup_timer.isActive() and not self.is_fastapi_running
        if hasattr(self, 'stop_countdown_btn'):
            self.stop_countdown_btn.setVisible(is_counting)
        if hasattr(self, 'countdown_label'):
            self.countdown_label.setVisible(is_counting)

    def _update_countdown_label(self):
        if hasattr(self, 'countdown_label'):
            self.countdown_label.setText(f"自动启动: {self.start_countdown_seconds}s")
        self._sync_tray_status()

    def _get_tray_status_text(self):
        """返回托盘提示中应显示的状态文本"""
        if hasattr(self, 'status_label'):
            status_text = self.status_label.text().strip()
            if status_text in {"启动中...", "运行中", "启动失败", "已停止"}:
                return status_text
        if self.startup_timer.isActive():
            return f"自动启动 {self.start_countdown_seconds}s"
        if self.auto_start_stopped:
            return "自动启动已停止"
        return "未启动"

    def _sync_tray_status(self):
        """同步托盘提示与菜单状态"""
        if hasattr(self, 'parent_window') and self.parent_window:
            try:
                self.parent_window.update_tray_service_status(
                    self.is_fastapi_running,
                    self._get_tray_status_text(),
                )
            except Exception:
                pass

    def _on_startup_countdown_tick(self):
        if self.is_fastapi_running:
            self.stop_fastapi_countdown("自动启动: 运行中")
            return
        if self.start_countdown_seconds <= 0:
            self.stop_fastapi_countdown("自动启动: 启动中")
            self.run_fastapi_server()
            return
        self.start_countdown_seconds -= 1
        self._update_countdown_label()

    def run_fastapi_server(self):
        """Start FastAPI in a dedicated child process."""
        try:
            if self.is_fastapi_running:
                logger.warning("FastAPI 服务器已在运行中，重复启动被忽略")
                self.update_log("FastAPI 服务器已在运行中", "warning")
                self._sync_tray_status()
                return

            self.stop_fastapi_countdown("自动启动: 已手动启动")
            logger.info("开始启动 FastAPI 服务器（多进程模式）")
            self.update_log("正在启动 FastAPI 服务器（多进程模式）...")

            if self.fastapi_process and self.fastapi_process.is_alive():
                logger.warning("检测到残留 FastAPI 子进程，先执行清理")
                self.update_log("检测到残留 FastAPI 子进程，先执行清理...", "warning")
                self.stop_fastapi_thread()

            self._cleanup_process()

            self.msg_queue = multiprocessing.Queue(maxsize=1000)
            self.cmd_queue = multiprocessing.Queue(maxsize=100)

            api_config = self.config.get('api_server', {})
            host = api_config.get('ip', '0.0.0.0')
            port = api_config.get('port', DEFAULT_API_PORT)

            logger.info("FastAPI 服务器配置: host=%s, port=%s", host, port)
            self.update_log(f"服务器配置: {host}:{port}")

            try:
                self.fastapi_process = multiprocessing.Process(
                    target=fastapi_process_entry,
                    args=(self.msg_queue, self.cmd_queue),
                    daemon=False,
                )
                self.fastapi_process.start()
                logger.info("FastAPI 子进程已创建 (PID: %s)", self.fastapi_process.pid)
                self.update_log(f"FastAPI 子进程已创建 (PID: {self.fastapi_process.pid})")
            except Exception as proc_e:
                logger.error("创建 FastAPI 子进程失败: %s", proc_e)
                raise RuntimeError(f"创建子进程失败: {proc_e}")

            self.ipc_timer.start()

            start_cmd = {
                "cmd": "start",
                "config": {
                    "host": host,
                    "port": port,
                    "app_module": "run_fastapi",
                    "app_attr": "app",
                },
            }
            self._send_ipc_message(start_cmd)

            self.status_label.setText("启动中...")
            self.status_label.setStyleSheet("color: #ff9800;")
            self.run_fastapi_btn.setEnabled(False)
            self.stop_fastapi_btn.setEnabled(True)
            self._refresh_countdown_button_state()
            self._sync_tray_status()

            self.update_log("FastAPI 服务启动命令已发送")

        except Exception as e:
            error_msg = f"启动 FastAPI 服务失败: {str(e)}"
            logger.critical("启动 FastAPI 服务失败: %s\n%s", e, traceback.format_exc())
            self.update_log(error_msg, "error")
            self.update_log(f"详细堆栈: {traceback.format_exc()}", "error")
            QMessageBox.critical(self, "启动错误", error_msg)
            self._handle_fastapi_crash()

    def _send_ipc_message(self, message: dict):
        """发送IPC消息到子进程（通过cmd_queue）"""
        try:
            if self.cmd_queue:
                self.cmd_queue.put_nowait(message)
                return True
        except Exception as e:
            self.update_log(f"发送IPC消息失败: {e}", "error")
        return False
    
    def _poll_ipc_messages(self):
        """轮询IPC消息（由QTimer定时调用，非阻塞）

        防护措施：
        - get_nowait() 非阻塞读取
        - 单次最多处理 20 条消息，防止消息风暴阻塞主线程
        - 检测子进程异常退出
        """
        if not self.msg_queue:
            return

        try:
            # 限制单次最多处理的消息数量
            msg_count = 0
            max_msgs_per_tick = 20

            while msg_count < max_msgs_per_tick:
                try:
                    message = self.msg_queue.get_nowait()
                    self._handle_ipc_message(message)
                    msg_count += 1
                except (EOFError, OSError):
                    # Queue 已关闭
                    self._cleanup_process()
                    break
                except Exception:
                    # queue.Empty - no more messages
                    break
        except Exception as e:
            self.update_log(f"轮询IPC消息出错: {e}", "error")

        # 检测子进程异常退出（僵尸进程检测）
        if self.fastapi_process and not self.fastapi_process.is_alive():
            if self.is_fastapi_running:
                self.update_log("检测到子进程异常退出", "error")
                self.signals.status_changed.emit("error", "子进程异常退出")
            self._cleanup_process()
    
    def _handle_ipc_message(self, message: dict):
        """处理从子进程接收到的IPC消息"""
        msg_type = message.get("type")
        
        if msg_type == "log":
            level = message.get("level", "info")
            msg_text = message.get("message", "")
            # 同时写入文件日志，确保子进程的 error/warning 不被遗漏
            if level == "error":
                logger.error("[子进程] %s", msg_text)
            elif level == "warning":
                logger.warning("[子进程] %s", msg_text)
            elif level == "critical":
                logger.critical("[子进程] %s", msg_text)
            elif level == "debug":
                logger.debug("[子进程] %s", msg_text)
            else:
                logger.info("[子进程] %s", msg_text)
            self.signals.log_received.emit(msg_text, level)

        elif msg_type == "status":
            state = message.get("state", "unknown")
            port = message.get("port")
            self.signals.status_changed.emit(state, port)

        elif msg_type == "error":
            error_msg = message.get("message", "未知错误")
            logger.error("[子进程错误] %s", error_msg)
            self.signals.error_occurred.emit(error_msg)

        else:
            logger.warning("[子进程] 收到未知消息类型: %s", msg_type)
            self.update_log(f"收到未知消息类型: {msg_type}", "warning")
    
    def _close_queues(self):
        """安全关闭所有 Queue（在所有关闭路径中都被调用）"""
        for q_name in ("msg_queue", "cmd_queue"):
            q = getattr(self, q_name, None)
            if q:
                try:
                    q.close()
                except Exception:
                    pass
            setattr(self, q_name, None)

    def _cleanup_process(self):
        # 停止IPC轮询
        if self.ipc_timer.isActive():
            self.ipc_timer.stop()
        
        # 关闭队列
        self._close_queues()
        
        # 清理进程对象（仅在进程确认已死后）
        if self.fastapi_process:
            if self.fastapi_process.is_alive():
                logger.warning("_cleanup_process: FastAPI 子进程仍在运行，未释放引用 (PID: %s)", self.fastapi_process.pid)
                self.update_log("警告: 进程仍在运行，未释放引用", "warning")
            else:
                logger.info("_cleanup_process: FastAPI 子进程已确认死亡，清理引用 (PID: %s)", self.fastapi_process.pid)
                self.fastapi_process = None

    def stop_fastapi_server(self):
        if not self.is_fastapi_running and not self.fastapi_process:
            logger.info("停止FastAPI服务被忽略，服务未在运行")
            self.update_log("FastAPI服务器未在运行")
            self.status_label.setText("未启动")
            self.status_label.setStyleSheet("color: #f44336;")
            self.run_fastapi_btn.setEnabled(True)
            self.stop_fastapi_btn.setEnabled(False)
            self._sync_tray_status()
            return

        if self._shutdown_in_progress:
            logger.warning("停止FastAPI服务被忽略，停止操作已在进行中")
            self.update_log("停止操作已在进行中", "warning")
            return

        self._shutdown_in_progress = True
        logger.info("开始停止 FastAPI 服务器")
        self.update_log("正在停止FastAPI服务器...")
        self.status_label.setText("停止中...")
        self.status_label.setStyleSheet("color: #ff9800;")
        self.stop_fastapi_btn.setEnabled(False)

        # 使用 FastAPIStopWorker 在后台线程执行停止逻辑
        self._stop_worker = FastAPIStopWorker(
            self.fastapi_process, self.cmd_queue, parent=self
        )
        self._stop_worker.log_message.connect(self.update_log)
        self._stop_worker.stop_finished.connect(self._on_stop_finished)
        self._stop_worker.start()

    def _on_stop_finished(self, result: str):
        """StopWorker 完成后的回调（在主线程执行）"""
        logger.info("FastAPI 停止工作线程完成，结果: %s", result)
        self._stop_worker = None
        self._finalize_stop()
        self.is_fastapi_running = False
        self._shutdown_in_progress = False
        self.status_label.setText("已停止")
        self.status_label.setStyleSheet("color: #f44336;")
        self.run_fastapi_btn.setEnabled(True)
        self.stop_fastapi_btn.setEnabled(False)
        self._refresh_countdown_button_state()
        self._sync_tray_status()

    def _finalize_stop(self):
        """完成停止流程，清理资源"""
        try:
            # 验证进程确实已死
            if self.fastapi_process and self.fastapi_process.is_alive():
                logger.error("_finalize_stop 时 FastAPI 子进程仍存活")
                self.update_log("错误: _finalize_stop 时进程仍存活", "error")
            self._cleanup_process()
        except Exception as e:
            logger.error("清理进程资源出错: %s", e)
            self.update_log(f"清理进程资源出错: {e}", "warning")
        finally:
            # 确保 Queue 在所有路径中都被关闭
            self._close_queues()
            # 强制清理进程引用
            self.fastapi_process = None
        self.is_fastapi_running = False
        self._shutdown_in_progress = False
        self.status_label.setText("已停止")
        self.status_label.setStyleSheet("color: #f44336;")
        self.run_fastapi_btn.setEnabled(True)
        self.stop_fastapi_btn.setEnabled(False)

    def stop_fastapi_thread(self):
        """优雅地停止FastAPI进程，用于应用程序关闭时（同步阻塞版本）"""
        if self.is_fastapi_running or (self.fastapi_process and self.fastapi_process.is_alive()):
            logger.info("应用程序关闭，同步停止 FastAPI 服务器")
            self.update_log("应用程序关闭，正在停止FastAPI服务器...")
            # 应用关闭时使用同步停止（不走QThread，因为事件循环即将退出）
            if self.fastapi_process and self.fastapi_process.is_alive():
                try:
                    if self.cmd_queue:
                        self.cmd_queue.put_nowait({"cmd": "stop"})
                    self.fastapi_process.join(timeout=3)
                except Exception as e:
                    logger.warning("发送停止命令或等待子进程时出错: %s", e)
                if self.fastapi_process and self.fastapi_process.is_alive():
                    try:
                        logger.warning("子进程未在3秒内退出，执行 terminate")
                        self.fastapi_process.terminate()
                        self.fastapi_process.join(timeout=1)
                    except Exception:
                        pass
                if self.fastapi_process and self.fastapi_process.is_alive():
                    try:
                        self.fastapi_process.kill()
                        self.fastapi_process.join(timeout=1)
                    except Exception:
                        pass
            self._finalize_stop()

    def _handle_fastapi_crash(self):
        """处理 FastAPI 进程崩溃"""
        logger.error("FastAPI 服务启动失败，触发崩溃处理")
        self.status_label.setText("启动失败")
        self.status_label.setStyleSheet("color: #f44336;")
        self.run_fastapi_btn.setEnabled(True)
        self.stop_fastapi_btn.setEnabled(False)
        self._refresh_countdown_button_state()
        self._sync_tray_status()
        QMessageBox.critical(
            self,
            "启动失败",
            "FastAPI 服务启动失败！\n\n"
            "可能的原因:\n"
            "1. 端口 8000 已被其他程序占用\n"
            "2. Python 环境缺少依赖包\n"
            "3. run_fastapi.py 文件有语法错误\n\n"
            "请检查日志输出或先点击「清除端口」按钮释放端口。"
        )

    def _handle_fastapi_exit(self):
        """处理 FastAPI 进程退出"""
        # 恢复按钮状态
        self.run_fastapi_btn.setEnabled(True)
        self.stop_fastapi_btn.setEnabled(False)
        
        if self.status_label.text() == "启动中...":
            self.status_label.setText("已停止")
            self.status_label.setStyleSheet("color: #f44336;")
        self._refresh_countdown_button_state()
        self._sync_tray_status()

    def quick_set_api_address(self):
        """快速设置 API 地址（预设选项）"""
        lan_ip = self.get_lan_ip()

        dialog = QDialog(self)
        dialog.setWindowTitle("快速设置 API 地址")
        dialog.setMinimumWidth(450)

        layout = QVBoxLayout()

        title = QLabel("请选择 FastAPI 服务器地址：")
        layout.addWidget(title)

        current_api = self.config.get('api_server', {})
        current_ip = current_api.get('ip', 'N/A')
        current_port = current_api.get('port', 'N/A')
        current_label = QLabel(f"当前地址: http://{current_ip}:{current_port}")
        layout.addWidget(current_label)

        if lan_ip:
            ip_hint = QLabel(f"已检测到本机局域网 IP: {lan_ip}")
            layout.addWidget(ip_hint)

        button_group = QButtonGroup()

        presets = [("本机", "127.0.0.1", DEFAULT_API_PORT)]

        if lan_ip:
            presets.append(("局域网 (本机)", lan_ip, DEFAULT_API_PORT))
            presets.append(("局域网 (其他)", "192.0.2.34", DEFAULT_API_PORT))
        else:
            presets.append(("局域网", "192.0.2.34", DEFAULT_API_PORT))

        presets.append(("自定义...", None, None))

        for idx, (name, ip, port) in enumerate(presets):
            if name == "自定义...":
                radio = QRadioButton(name)
            else:
                radio = QRadioButton(f"{name} - http://{ip}:{port}")

            button_group.addButton(radio, idx)
            layout.addWidget(radio)

            if ip == current_ip and port == current_port:
                radio.setChecked(True)

            if lan_ip and name == "局域网 (本机)" and current_ip == "127.0.0.1":
                radio.setChecked(True)

        layout.addStretch()

        btn_layout = QHBoxLayout()

        refresh_btn = QPushButton("重新检测")
        refresh_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(refresh_btn)

        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(dialog.accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)
        dialog.setLayout(layout)

        result = dialog.exec()

        if result == QDialog.DialogCode.Rejected and refresh_btn.isDown():
            self.quick_set_api_address()
            return

        if result == QDialog.DialogCode.Accepted:
            checked = button_group.checkedButton()
            if checked:
                idx = button_group.id(checked)
                if idx == 0:
                    self.set_api_address("127.0.0.1", DEFAULT_API_PORT)
                elif idx == 1:
                    if lan_ip:
                        self.set_api_address(lan_ip, DEFAULT_API_PORT)
                    else:
                        self.set_api_address("192.0.2.34", DEFAULT_API_PORT)
                elif idx == 2:
                    if lan_ip:
                        self.set_api_address("192.0.2.34", DEFAULT_API_PORT)
                    else:
                        self.config_api_server()
                elif idx == 3:
                    self.config_api_server()

    def get_lan_ip(self):
        """获取本机在局域网的 IP 地址"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
            s.close()

            if local_ip and local_ip != "127.0.0.1" and not local_ip.startswith("169.254"):
                return local_ip

            return None

        except Exception as e:
            print(f"检测局域网 IP 失败: {e}")
            return None

    def set_api_address(self, ip, port):
        """设置 API 地址"""
        if 'api_server' not in self.config:
            self.config['api_server'] = {}

        self.config['api_server']['ip'] = ip
        self.config['api_server']['port'] = port

        self.update_api_info_label()

        try:
            self.config['last_modified'] = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)

            QMessageBox.information(
                self,
                "设置成功",
                f"FastAPI 地址已更新为: http://{ip}:{port}\n\n"
                f"配置已自动保存到 {CONFIG_FILE}"
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                "保存失败",
                f"地址已更新但保存配置失败:\n{e}\n\n"
                "请点击「保存所有配置」手动保存"
            )

    def config_api_server(self):
        """配置 FastAPI 服务器（自定义对话框）"""
        dialog = QDialog(self)
        dialog.setWindowTitle("配置 FastAPI 服务器")
        dialog.setMinimumWidth(400)

        layout = QVBoxLayout()

        title = QLabel("配置 FastAPI 服务器地址：")
        layout.addWidget(title)

        form_layout = QFormLayout()

        current_api = self.config.get('api_server', {})

        ip_input = QLineEdit(current_api.get('ip', '127.0.0.1'))
        port_input = QLineEdit(str(current_api.get('port', DEFAULT_API_PORT)))

        form_layout.addRow("服务器 IP:", ip_input)
        form_layout.addRow("端口:", port_input)

        layout.addLayout(form_layout)

        hint = QLabel("提示: 使用 0.0.0.0 表示监听所有网络接口")
        layout.addWidget(hint)

        layout.addStretch()

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.clicked.connect(dialog.accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)
        dialog.setLayout(layout)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            ip = ip_input.text().strip()
            port_str = port_input.text().strip()

            if not ip:
                QMessageBox.warning(self, "输入错误", "请输入服务器 IP 地址")
                return

            try:
                port = int(port_str)
                if port < 1 or port > 65535:
                    raise ValueError("端口范围必须在 1-65535 之间")
            except ValueError as e:
                QMessageBox.warning(self, "输入错误", f"端口无效: {e}")
                return

            self.set_api_address(ip, port)


class ReportConfigTab(QWidget):
    """报表配置标签页"""
    
    def __init__(self, shared_config=None, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self._initialized = False  # 懒加载标志
        self._shared_config = shared_config  # 共享配置缓存
        
        script_dir = APP_DIR
        self.config_file = script_dir / "report_config.json"
        self.db_query_config_file = script_dir / "db_query_config.json"
        
        # 如果共享配置缺字段，回退到本地配置文件，避免标签页显示为空
        if shared_config:
            self.line_mapping = shared_config.get('line_mapping') or self.load_line_mapping_from_db_config()
            self.api_server_config = shared_config.get('api_server_config') or self.load_api_server_config()
        else:
            self.line_mapping = self.load_line_mapping_from_db_config()
            self.api_server_config = self.load_api_server_config()
        
        self.create_widgets()
        
        # 延迟初始化：立即加载第一个配置
        self.refresh_config_list()
    
    def create_widgets(self):
        """创建界面控件"""
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # ========== 配置操作按钮栏 ==========
        button_layout = QHBoxLayout()
        button_layout.setSpacing(5)
        
        # 配置文件下拉选择
        self.config_combo = QComboBox()
        self.config_combo.setMinimumWidth(200)
        self.config_combo.currentTextChanged.connect(self.load_selected_config)
        button_layout.addWidget(self.config_combo)

        # 刷新配置列表按钮
        refresh_config_btn = QPushButton("刷新")
        refresh_config_btn.setToolTip("刷新配置文件列表")
        refresh_config_btn.clicked.connect(self.refresh_config_list)
        button_layout.addWidget(refresh_config_btn)

        new_config_btn = QPushButton("新建配置")
        new_config_btn.clicked.connect(self.new_config)
        button_layout.addWidget(new_config_btn)
        
        save_as_config_btn = QPushButton("配置另存为")
        save_as_config_btn.clicked.connect(self.save_config_as)
        button_layout.addWidget(save_as_config_btn)
        
        save_all_btn = QPushButton("保存所有配置")
        save_all_btn.clicked.connect(self.save_all_config)
        button_layout.addWidget(save_all_btn)
        
        load_config_btn = QPushButton("加载配置文件")
        load_config_btn.clicked.connect(self.load_config_dialog)
        button_layout.addWidget(load_config_btn)
        
        # 预览按钮（预览报表，加载所有勾选的产线）
        preview_btn = QPushButton("预览")
        preview_btn.setToolTip("预览报表（加载所有勾选的产线）")
        preview_btn.clicked.connect(self.open_selected_line_preview)
        button_layout.addWidget(preview_btn)
        
        button_layout.addStretch()
        
        main_layout.addLayout(button_layout)
        
        # 1. 基本配置
        basic_group = QGroupBox("基本配置")
        basic_layout = QVBoxLayout()

        # 输出目录列表
        dir_label = QLabel("报表输出目录 (支持多个目录作为冗余备份):")
        basic_layout.addWidget(dir_label)

        # 目录列表控件
        dir_list_layout = QHBoxLayout()
        self.output_dir_list = QListWidget()
        self.output_dir_list.setMinimumHeight(80)
        self.output_dir_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        dir_list_layout.addWidget(self.output_dir_list)

        # 目录操作按钮
        dir_buttons_layout = QVBoxLayout()
        browse_dir_btn = QPushButton("浏览添加")
        browse_dir_btn.clicked.connect(self.browse_and_add_output_dir)
        dir_buttons_layout.addWidget(browse_dir_btn)

        remove_dir_btn = QPushButton("删除目录")
        remove_dir_btn.clicked.connect(self.remove_output_dir)
        dir_buttons_layout.addWidget(remove_dir_btn)

        dir_buttons_layout.addStretch()
        dir_list_layout.addLayout(dir_buttons_layout)
        basic_layout.addLayout(dir_list_layout)

        # 报表格式
        format_layout = QHBoxLayout()
        format_label = QLabel("报表格式:")
        format_layout.addWidget(format_label)
        self.enable_csv = QCheckBox("CSV")
        self.enable_csv.setChecked(True)
        self.enable_pdf = QCheckBox("PDF")
        self.enable_pdf.setChecked(True)
        format_layout.addWidget(self.enable_csv)
        format_layout.addWidget(self.enable_pdf)
        format_layout.addStretch()
        basic_layout.addLayout(format_layout)

        basic_group.setLayout(basic_layout)
        main_layout.addWidget(basic_group)
        
        # 2. 产线选择
        line_group = QGroupBox("产线选择")
        line_layout = QVBoxLayout()

        self.report_content_configs = {}

        # 选择按钮（仅保留全选/全不选）
        select_btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(lambda: self.set_all_lines_checked(True))
        select_none_btn = QPushButton("全不选")
        select_none_btn.clicked.connect(lambda: self.set_all_lines_checked(False))
        select_btn_layout.addWidget(select_all_btn)
        select_btn_layout.addWidget(select_none_btn)
        
        # 添加刷新产线按钮
        refresh_lines_btn = QPushButton("刷新产线")
        refresh_lines_btn.setToolTip("从数据库配置重新加载产线列表")
        refresh_lines_btn.clicked.connect(self.refresh_line_mapping)
        select_btn_layout.addWidget(refresh_lines_btn)
        
        select_btn_layout.addStretch()
        line_layout.addLayout(select_btn_layout)

        # 使用流式布局显示产线选择
        self.line_flow_widget = QWidget()
        self.line_flow_layout = QGridLayout()
        self.line_flow_layout.setSpacing(5)
        self.line_flow_widget.setLayout(self.line_flow_layout)
        
        # 创建复选框列表
        self.line_checkboxes = []
        for idx, friendly_name in enumerate(self.line_mapping.keys()):
            checkbox = QCheckBox(friendly_name)
            checkbox.setChecked(True)
            self.line_checkboxes.append((friendly_name, checkbox))
        
        self.refresh_line_checkbox_layout()
        line_layout.addWidget(self.line_flow_widget)

        line_group.setLayout(line_layout)
        main_layout.addWidget(line_group)
        
        # 3. 报表调度配置
        schedule_group = QGroupBox("报表调度配置")
        schedule_layout = QGridLayout()
        schedule_layout.setSpacing(10)

        # 日报配置
        self.enable_daily = QCheckBox("启用日报")
        self.enable_daily.setChecked(True)
        schedule_layout.addWidget(self.enable_daily, 0, 0)

        daily_time_layout = QHBoxLayout()
        daily_time_layout.addWidget(QLabel("每天"))
        self.daily_hour = QSpinBox()
        self.daily_hour.setRange(0, 23)
        self.daily_hour.setValue(23)
        daily_time_layout.addWidget(self.daily_hour)
        daily_time_layout.addWidget(QLabel(":"))
        self.daily_minute = QSpinBox()
        self.daily_minute.setRange(0, 59)
        self.daily_minute.setValue(59)
        daily_time_layout.addWidget(self.daily_minute)
        generate_daily_btn = QPushButton("生成日报")
        generate_daily_btn.clicked.connect(self.open_generate_daily_report_dialog)
        daily_time_layout.addWidget(generate_daily_btn)
        daily_time_layout.addStretch()
        schedule_layout.addLayout(daily_time_layout, 0, 1)

        # 周报配置
        self.enable_weekly = QCheckBox("启用周报")
        self.enable_weekly.setChecked(True)
        schedule_layout.addWidget(self.enable_weekly, 1, 0)

        weekly_time_layout = QHBoxLayout()
        weekly_time_layout.addWidget(QLabel("每周日"))
        self.weekly_hour = QSpinBox()
        self.weekly_hour.setRange(0, 23)
        self.weekly_hour.setValue(23)
        weekly_time_layout.addWidget(self.weekly_hour)
        weekly_time_layout.addWidget(QLabel(":"))
        self.weekly_minute = QSpinBox()
        self.weekly_minute.setRange(0, 59)
        self.weekly_minute.setValue(59)
        weekly_time_layout.addWidget(self.weekly_minute)
        generate_weekly_btn = QPushButton("生成周报")
        generate_weekly_btn.clicked.connect(self.open_generate_weekly_report_dialog)
        weekly_time_layout.addWidget(generate_weekly_btn)
        weekly_time_layout.addStretch()
        schedule_layout.addLayout(weekly_time_layout, 1, 1)

        # 月报配置
        self.enable_monthly = QCheckBox("启用月报")
        self.enable_monthly.setChecked(True)
        schedule_layout.addWidget(self.enable_monthly, 2, 0)

        monthly_time_layout = QHBoxLayout()
        monthly_time_layout.addWidget(QLabel("每月最后一天"))
        self.monthly_hour = QSpinBox()
        self.monthly_hour.setRange(0, 23)
        self.monthly_hour.setValue(23)
        monthly_time_layout.addWidget(self.monthly_hour)
        monthly_time_layout.addWidget(QLabel(":"))
        self.monthly_minute = QSpinBox()
        self.monthly_minute.setRange(0, 59)
        self.monthly_minute.setValue(59)
        monthly_time_layout.addWidget(self.monthly_minute)
        generate_monthly_btn = QPushButton("生成月报")
        generate_monthly_btn.clicked.connect(self.open_generate_monthly_report_dialog)
        monthly_time_layout.addWidget(generate_monthly_btn)
        monthly_time_layout.addStretch()
        schedule_layout.addLayout(monthly_time_layout, 2, 1)

        # 年报配置
        self.enable_yearly = QCheckBox("启用年报")
        self.enable_yearly.setChecked(True)
        schedule_layout.addWidget(self.enable_yearly, 3, 0)

        yearly_time_layout = QHBoxLayout()
        yearly_time_layout.addWidget(QLabel("每年12月31日"))
        self.yearly_hour = QSpinBox()
        self.yearly_hour.setRange(0, 23)
        self.yearly_hour.setValue(23)
        yearly_time_layout.addWidget(self.yearly_hour)
        yearly_time_layout.addWidget(QLabel(":"))
        self.yearly_minute = QSpinBox()
        self.yearly_minute.setRange(0, 59)
        self.yearly_minute.setValue(59)
        yearly_time_layout.addWidget(self.yearly_minute)
        generate_yearly_btn = QPushButton("生成年报")
        generate_yearly_btn.clicked.connect(self.open_generate_yearly_report_dialog)
        yearly_time_layout.addWidget(generate_yearly_btn)
        yearly_time_layout.addStretch()
        schedule_layout.addLayout(yearly_time_layout, 3, 1)

        schedule_group.setLayout(schedule_layout)
        main_layout.addWidget(schedule_group)

    # ============= 报表配置相关方法 =============
    
    def open_generate_daily_report_dialog(self):
        """打开日报表生成对话框"""
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateDailyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_weekly_report_dialog(self):
        """打开周报表生成对话框"""
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateWeeklyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_monthly_report_dialog(self):
        """打开月报表生成对话框"""
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateMonthlyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_yearly_report_dialog(self):
        """打开年报表生成对话框"""
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateYearlyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def get_sorted_lines(self):
        """获取当前排序的产线友好名称列表"""
        return [name for name, _ in self.line_checkboxes]

    def set_all_lines_checked(self, checked: bool):
        """设置所有产线选中状态"""
        for friendly_name, checkbox in self.line_checkboxes:
            checkbox.setChecked(checked)

    def refresh_line_mapping(self):
        """从 db_query_config.json 重新加载产线映射并刷新复选框"""
        try:
            # 重新加载产线映射
            self.line_mapping = self.load_line_mapping_from_db_config()
            
            # 清除现有复选框
            for friendly_name, checkbox in self.line_checkboxes:
                checkbox.setParent(None)
                checkbox.deleteLater()
            self.line_checkboxes.clear()
            
            # 创建新的复选框列表（默认全部选中）
            for idx, friendly_name in enumerate(self.line_mapping.keys()):
                checkbox = QCheckBox(friendly_name)
                checkbox.setChecked(True)
                self.line_checkboxes.append((friendly_name, checkbox))
            
            # 重新布局
            self.refresh_line_checkbox_layout()
            
            QMessageBox.information(self, "刷新成功", f"已加载 {len(self.line_mapping)} 个产线")
            
        except Exception as e:
            QMessageBox.critical(self, "刷新失败", f"刷新产线列表失败: {str(e)}")
            logger.error(f"刷新产线列表失败: {e}")

    def refresh_line_checkbox_layout(self):
        """根据窗口宽度重新布局产线复选框"""
        # 清除现有布局
        while self.line_flow_layout.count():
            item = self.line_flow_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        
        # 计算每行显示的列数（假设每个复选框约120像素宽）
        widget_width = self.line_flow_widget.width()
        if widget_width > 0:
            cols = max(1, widget_width // 140)
        else:
            cols = 4  # 默认4列
        
        # 重新布局
        for idx, (friendly_name, checkbox) in enumerate(self.line_checkboxes):
            row = idx // cols
            col = idx % cols
            self.line_flow_layout.addWidget(checkbox, row, col)

    def resizeEvent(self, event):
        """窗口大小改变时重新布局产线复选框"""
        super().resizeEvent(event)
        if hasattr(self, 'line_flow_widget') and self.line_flow_widget:
            self.refresh_line_checkbox_layout()

    def move_line_item_up(self):
        """上移选中的产线（不再使用）"""
        pass

    def move_line_item_down(self):
        """下移选中的产线（不再使用）"""
        pass

    def get_selected_line_name(self):
        """获取当前选中的产线名称"""
        for friendly_name, checkbox in self.line_checkboxes:
            if checkbox.isChecked():
                return friendly_name
        return None

    def open_selected_line_csv_editor(self):
        """打开选中产线的CSV编辑器"""
        line_name = self.get_selected_line_name()
        if line_name:
            self.open_report_content_editor(line_name, "csv")
        else:
            QMessageBox.information(self, "提示", "请先选择一个产线")

    def open_selected_line_pdf_editor(self):
        """打开选中产线的PDF编辑器"""
        line_name = self.get_selected_line_name()
        if line_name:
            self.open_report_content_editor(line_name, "pdf")
        else:
            QMessageBox.information(self, "提示", "请先选择一个产线")

    def open_selected_line_preview(self):
        """打开产线预览（加载所有勾选的产线）"""
        line_mapping = self.get_selected_line_mapping()
        if line_mapping:
            self.open_report_preview_with_mapping(line_mapping)
        else:
            QMessageBox.information(self, "提示", "请先勾选至少一个产线")

    def test_connection(self):
        """测试与FastAPI后端服务的连接"""
        # 每次测试前重新加载最新API配置，避免端口修改后仍使用旧值
        self.api_server_config = self.load_api_server_config()
        base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"
        results = []

        basic_tests = [
            {
                "name": "服务健康检查",
                "url": f"{base_url}/health",
                "description": "检查FastAPI服务是否运行",
                "critical": True,
                "method": "GET"
            },
            {
                "name": "数据库状态",
                "url": f"{base_url}/api/db/status",
                "description": "检查TDengine数据库连接状态",
                "critical": True,
                "method": "GET"
            },
        ]

        functional_tests = [
            {
                "name": "配置信息",
                "url": f"{base_url}/api/config/info",
                "description": "检查配置文件是否正常加载",
                "critical": False,
                "method": "GET"
            },
            {
                "name": "数据表列表",
                "url": f"{base_url}/api/production/tables",
                "description": "检查是否能获取数据表列表",
                "critical": False,
                "method": "GET"
            },
            {
                "name": "系统信息",
                "url": f"{base_url}/api/system/server-info",
                "description": "检查系统信息API",
                "critical": False,
                "method": "GET"
            },
        ]

        if self.line_mapping:
            first_db_table = list(self.line_mapping.values())[0]
            functional_tests.extend([
                {
                    "name": "列元数据",
                    "url": f"{base_url}/api/production/columns?sub_table={first_db_table}",
                    "description": f"检查是否能获取列信息 ({first_db_table})",
                    "critical": False,
                    "method": "GET"
                },
                {
                    "name": "数据查询",
                    "url": f"{base_url}/api/production/data?sub_table={first_db_table}&limit=1",
                    "description": f"检查是否能查询数据 ({first_db_table})",
                    "critical": False,
                    "method": "GET"
                },
                {
                    "name": "报表导出API",
                    "url": f"{base_url}/api/reports/list",
                    "description": "检查报表服务是否可用",
                    "critical": False,
                    "method": "GET"
                }
            ])

        all_tests = basic_tests + functional_tests

        success_count = 0
        total_count = len(all_tests)
        test_details = []

        for idx, test in enumerate(all_tests, 1):
            test_name = test['name']
            test_url = test['url']
            description = test['description']
            critical = test['critical']

            results.append(f"\n[{idx}/{total_count}] 正在测试: {test_name}")
            results.append(f"  描述: {description}")
            results.append(f"  URL: {test_url}")

            try:
                start_time = time.time()

                response = requests.get(test_url, timeout=10)
                elapsed_time = (time.time() - start_time) * 1000

                if response.status_code == 200:
                    results.append(f"  状态: 成功 (状态码: {response.status_code}, 响应时间: {elapsed_time:.2f}ms)")
                    success_count += 1
                    test_details.append({
                        "name": test_name,
                        "status": "success",
                        "response_time": elapsed_time,
                        "critical": critical
                    })
                elif response.status_code == 404:
                    results.append(f"  状态: 端点不存在或数据未找到 (状态码: 404)")
                    test_details.append({
                        "name": test_name,
                        "status": "warning",
                        "error": "404 Not Found",
                        "critical": critical
                    })
                elif response.status_code == 401:
                    results.append(f"  状态: 需要认证 (状态码: 401)")
                    test_details.append({
                        "name": test_name,
                        "status": "warning",
                        "error": "401 Unauthorized",
                        "critical": critical
                    })
                else:
                    try:
                        error_detail = response.json().get('detail', response.text[:100])
                    except:
                        error_detail = response.text[:100]
                    results.append(f"  状态: 失败 (状态码: {response.status_code})")
                    results.append(f"  错误详情: {error_detail}")
                    test_details.append({
                        "name": test_name,
                        "status": "error",
                        "error": f"{response.status_code}: {error_detail}",
                        "critical": critical
                    })

            except requests.exceptions.ConnectionError as e:
                results.append(f"  状态: 连接失败")
                results.append(f"  错误: 无法连接到 {base_url}（常见原因：服务未启动或端口不一致）")
                results.append("  排查建议: 1) 启动FastAPI服务 2) 检查IP/端口配置 3) 确认防火墙未拦截")
                results.append(f"  详细信息: {str(e)[:300]}")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": "Connection failed",
                    "critical": critical
                })
                if critical:
                    results.append(f"\n关键测试失败，停止后续测试")
                    break

            except requests.exceptions.Timeout:
                results.append(f"  状态: 连接超时 (超过10秒)")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": "Timeout",
                    "critical": critical
                })
                if critical:
                    results.append(f"\n关键测试超时，停止后续测试")
                    break

            except requests.exceptions.RequestException as e:
                results.append(f"  状态: 请求异常")
                results.append(f"  错误: {str(e)}")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": str(e),
                    "critical": critical
                })
                if critical:
                    results.append(f"\n关键测试异常，停止后续测试")
                    break

        results.append("\n" + "="*60)
        results.append(f"测试完成: {success_count}/{total_count} 通过")

        successful_tests = [t for t in test_details if t['status'] == 'success']
        if successful_tests:
            avg_response_time = sum(t['response_time'] for t in successful_tests) / len(successful_tests)
            results.append(f"平均响应时间: {avg_response_time:.2f}ms")

        dialog = ConnectionTestDialog(results, success_count, total_count, test_details, self)
        dialog.exec()

    def open_report_preview(self, line_name):
        """打开报表预览对话框（单个产线）"""
        db_table = self.line_mapping[line_name]
        config = self.report_content_configs.get(db_table, self.get_default_report_content())

        dialog = ReportPreviewDialog({line_name: db_table}, self.api_server_config, self)
        dialog.exec()

    def open_report_preview_with_mapping(self, line_mapping):
        """打开报表预览对话框（多个产线）"""
        dialog = ReportPreviewDialog(line_mapping, self.api_server_config, self)
        dialog.exec()

    def open_report_content_editor(self, line_name, format_type="csv"):
        """打开报表内容编辑器"""
        db_table = self.line_mapping[line_name]
        
        if db_table not in self.report_content_configs:
            self.report_content_configs[db_table] = {
                "csv": self.get_default_report_content(),
                "pdf": self.get_default_report_content()
            }
        
        if "csv" not in self.report_content_configs[db_table] and "pdf" not in self.report_content_configs[db_table]:
            old_config = self.report_content_configs[db_table].copy()
            self.report_content_configs[db_table] = {
                "csv": old_config,
                "pdf": old_config.copy()
            }
        
        current_config = self.report_content_configs[db_table].get(format_type, self.get_default_report_content())
        
        format_name = "CSV" if format_type == "csv" else "PDF"
        dialog = ReportContentEditorDialog(
            f"{line_name} ({format_name})",
            db_table,
            current_config,
            self.api_server_config,
            self
        )
        if dialog.exec():
            new_config = dialog.get_config()
            if new_config is not None:
                self.report_content_configs[db_table][format_type] = new_config
                try:
                    self.save_config()
                except Exception as e:
                    QMessageBox.critical(self, "保存失败", f"配置更新成功，但保存到文件失败:\n{str(e)}")

    def get_default_report_content(self):
        """返回默认的报表内容配置"""
        return {
            "display_name": "",
            "include_summary": True,
            "pages": [
                {
                    "name": "第1页",
                    "columns": ["voltage", "current", "temperature"],
                    "calculations": [],
                }
            ],
            "columns": ["voltage", "current", "temperature"],
            "calculations": [],
            "charts": [
                {"type": "line", "data": "voltage"},
                {"type": "bar", "data": "current"}
            ]
        }

    def add_output_dir(self):
        """手动添加输出目录"""
        dir_path, ok = QInputDialog.getText(
            self, "添加输出目录", "请输入报表输出目录路径:"
        )
        if ok and dir_path.strip():
            existing_items = [self.output_dir_list.item(i).text()
                            for i in range(self.output_dir_list.count())]
            if dir_path.strip() not in existing_items:
                self.output_dir_list.addItem(dir_path.strip())
            else:
                QMessageBox.warning(self, "警告", "该目录已存在列表中！")

    def remove_output_dir(self):
        """删除选中的输出目录"""
        current_item = self.output_dir_list.currentItem()
        if current_item:
            reply = QMessageBox.question(
                self,
                "确认删除",
                f"确定要删除输出目录 '{current_item.text()}' 吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                if self.output_dir_list.count() <= 1:
                    QMessageBox.warning(self, "警告", "至少需要保留一个输出目录！")
                    return

                row = self.output_dir_list.row(current_item)
                self.output_dir_list.takeItem(row)
        else:
            QMessageBox.information(self, "提示", "请先选择要删除的目录！")

    def browse_and_add_output_dir(self):
        """浏览并添加输出目录"""
        current_item = self.output_dir_list.currentItem()
        start_path = current_item.text() if current_item else "reports"

        directory = QFileDialog.getExistingDirectory(
            self,
            "选择报表输出目录",
            start_path
        )
        if directory:
            existing_items = [self.output_dir_list.item(i).text()
                            for i in range(self.output_dir_list.count())]
            if directory not in existing_items:
                self.output_dir_list.addItem(directory)
            else:
                QMessageBox.warning(self, "警告", "该目录已存在列表中！")

    def get_output_dirs(self):
        """获取所有输出目录列表"""
        dirs = []
        for i in range(self.output_dir_list.count()):
            dirs.append(self.output_dir_list.item(i).text())
        return dirs if dirs else ["reports"]

    def set_output_dirs(self, dirs):
        """设置输出目录列表"""
        self.output_dir_list.clear()
        for dir_path in dirs:
            self.output_dir_list.addItem(dir_path)

    def get_selected_lines(self):
        """获取选中的产线列表（数据库表名）- 按列表顺序"""
        selected = []
        for friendly_name, checkbox in self.line_checkboxes:
            if checkbox.isChecked():
                db_table = self.line_mapping.get(friendly_name)
                if db_table:
                    selected.append(db_table)
                else:
                    logger.warning(f"产线 {friendly_name} 没有映射到数据库表名")
        return selected

    def get_selected_line_mapping(self):
        """获取选中的产线映射（友好名称: 数据库表名）- 按列表顺序"""
        mapping = {}
        for friendly_name, checkbox in self.line_checkboxes:
            if checkbox.isChecked():
                db_table = self.line_mapping.get(friendly_name)
                if db_table:
                    mapping[friendly_name] = db_table
                else:
                    logger.warning(f"产线 {friendly_name} 没有映射到数据库表名")
        return mapping

    def collect_config(self):
        """从当前界面状态收集报表配置"""
        return {
            "version": "1.0",
            "updated_at": datetime.now().isoformat(),
            "basic": {
                "output_dirs": self.get_output_dirs(),
                "enable_csv": self.enable_csv.isChecked(),
                "enable_pdf": self.enable_pdf.isChecked()
            },
            "production_lines": self.get_selected_lines(),
            "report_contents": copy.deepcopy(self.report_content_configs),
            "schedules": {
                "daily": {
                    "enabled": self.enable_daily.isChecked(),
                    "hour": self.daily_hour.value(),
                    "minute": self.daily_minute.value()
                },
                "weekly": {
                    "enabled": self.enable_weekly.isChecked(),
                    "day_of_week": 6,
                    "hour": self.weekly_hour.value(),
                    "minute": self.weekly_minute.value()
                },
                "monthly": {
                    "enabled": self.enable_monthly.isChecked(),
                    "day": "last",
                    "hour": self.monthly_hour.value(),
                    "minute": self.monthly_minute.value()
                },
                "yearly": {
                    "enabled": self.enable_yearly.isChecked(),
                    "month": 12,
                    "day": 31,
                    "hour": self.yearly_hour.value(),
                    "minute": self.yearly_minute.value()
                }
            }
        }
    
    def save_config(self):
        """保存配置到JSON文件"""
        try:
            config = self.collect_config()

            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)

            logger.info("报表配置保存成功: %s", self.config_file)
            QMessageBox.information(self, "成功", f"配置已保存到: {self.config_file}")
        except Exception as e:
            logger.error("报表配置保存失败: %s, 错误: %s", self.config_file, e)
            QMessageBox.critical(self, "错误", f"保存配置失败: {str(e)}")

    def load_config(self):
        """从JSON文件加载配置"""
        if not self.config_file.exists():
            logger.info("报表配置文件不存在，使用默认配置: %s", self.config_file)
            self.set_output_dirs(["reports"])
            return

        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            basic = config.get("basic", {})

            if "output_dir" in basic and "output_dirs" not in basic:
                output_dirs = [basic.get("output_dir", "reports")]
            elif "output_dirs" in basic:
                output_dirs = basic.get("output_dirs", ["reports"])
            else:
                output_dirs = ["reports"]

            self.set_output_dirs(output_dirs)
            self.enable_csv.setChecked(basic.get("enable_csv", basic.get("enable_excel", True)))
            self.enable_pdf.setChecked(basic.get("enable_pdf", True))

            production_lines = config.get("production_lines", [])

            db_to_friendly = {v: k for k, v in self.line_mapping.items()}

            # 更新复选框状态
            for friendly_name, checkbox in self.line_checkboxes:
                db_table = self.line_mapping.get(friendly_name)
                if db_table in production_lines:
                    checkbox.setChecked(True)
                else:
                    checkbox.setChecked(False)

            self.report_content_configs = config.get("report_contents", {})

            schedules = config.get("schedules", {})

            daily = schedules.get("daily", {})
            self.enable_daily.setChecked(daily.get("enabled", True))
            self.daily_hour.setValue(daily.get("hour", 23))
            self.daily_minute.setValue(daily.get("minute", 59))

            weekly = schedules.get("weekly", {})
            self.enable_weekly.setChecked(weekly.get("enabled", True))
            self.weekly_hour.setValue(weekly.get("hour", 23))
            self.weekly_minute.setValue(weekly.get("minute", 59))

            monthly = schedules.get("monthly", {})
            self.enable_monthly.setChecked(monthly.get("enabled", True))
            self.monthly_hour.setValue(monthly.get("hour", 23))
            self.monthly_minute.setValue(monthly.get("minute", 59))

            yearly = schedules.get("yearly", {})
            self.enable_yearly.setChecked(yearly.get("enabled", True))
            self.yearly_hour.setValue(yearly.get("hour", 23))
            self.yearly_minute.setValue(yearly.get("minute", 59))

            logger.info("报表配置加载成功: %s", self.config_file)
            # self.statusBar().showMessage("配置已加载", 3000)
        except Exception as e:
            logger.error("报表配置加载失败: %s, 错误: %s", self.config_file, e)

    def reset_config(self):
        """重置为默认配置"""
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要重置为默认配置吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.set_output_dirs(["reports"])
            self.enable_csv.setChecked(True)
            self.enable_pdf.setChecked(True)

            self.set_all_lines_checked(True)

            self.report_content_configs = {}

            self.enable_daily.setChecked(True)
            self.daily_hour.setValue(23)
            self.daily_minute.setValue(59)

            self.enable_weekly.setChecked(True)
            self.weekly_hour.setValue(23)
            self.weekly_minute.setValue(59)

            self.enable_monthly.setChecked(True)
            self.monthly_hour.setValue(23)
            self.monthly_minute.setValue(59)

            self.enable_yearly.setChecked(True)
            self.yearly_hour.setValue(23)
            self.yearly_minute.setValue(59)

    def refresh_config_list(self):
        """刷新配置文件列表"""
        self.config_combo.blockSignals(True)
        self.config_combo.clear()

        current_dir = APP_DIR
        # 获取所有 json 文件
        json_files = list(current_dir.glob("*.json"))

        # 排除非配置文件
        config_files = []
        for f in json_files:
            if f.name == "package.json":
                continue
            if "report" not in f.stem.lower():
                continue
            config_files.append(f.name)
            self.config_combo.addItem(f.name)

        self.config_combo.blockSignals(False)

        # 如果有配置文件，默认加载第一个
        if config_files:
            self.config_combo.setCurrentIndex(0)
            # 手动加载第一个配置
            self.load_selected_config(config_files[0])

    def load_selected_config(self, text):
        """加载选中的配置文件"""
        if not text:
            return

        current_dir = APP_DIR
        file_path = current_dir / text

        if not file_path.exists():
            QMessageBox.critical(self, "错误", f"配置文件不存在: {text}")
            return

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            # 验证是否是报表配置
            if "basic" not in config or "schedules" not in config:
                QMessageBox.warning(self, "警告", "选择的文件不是有效的报表配置文件")
                return

            # 备份当前配置
            backup_config = self.config_file
            # 临时修改配置路径
            original_config_file = self.config_file
            self.config_file = file_path
            
            # 加载配置
            self.load_config()
            
            # 恢复原始配置路径（保持save_config使用原路径）
            self.config_file = original_config_file

            # 显示成功消息
            if self.parent() and hasattr(self.parent(), 'statusBar'):
                self.parent().statusBar().showMessage(f"已加载配置: {text}", 3000)

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载配置失败: {str(e)}")
            logger.error("加载选中报表配置失败: %s, 错误: %s", text, e)

    def new_config(self):
        """新建配置"""
        reply = QMessageBox.question(
            self,
            "新建配置",
            "确定要创建新的配置吗？这将重置所有报表配置到默认状态。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            try:
                # 先刷新产线列表（从 db_query_config.json 重新加载）
                self.refresh_line_mapping()
                
                # 重置为默认配置
                self.reset_config()
                
                # 保存到配置文件
                self.save_config()
                
                QMessageBox.information(
                    self,
                    "新建配置成功",
                    "已创建新的默认报表配置。"
                )
                if self.parent() and hasattr(self.parent(), 'statusBar'):
                    self.parent().statusBar().showMessage("新建配置成功")
                
            except Exception as e:
                QMessageBox.critical(
                    self,
                    "新建配置失败",
                    f"创建新配置时出错：{str(e)}"
                )
                logger.error(f"新建配置失败：{e}")

    def save_config_as(self):
        """配置另存为"""
        script_dir = APP_DIR
        default_path = str(script_dir / "report_config_backup.json")
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "配置另存为",
            default_path,
            "JSON配置文件 (*.json)"
        )
        
        if not file_path:
            return
        
        try:
            # 收集当前配置
            config = self.collect_config()
            
            # 保存到新文件
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            QMessageBox.information(
                self,
                "配置另存为成功",
                f"配置已成功保存到：\n{file_path}"
            )
            if self.parent() and hasattr(self.parent(), 'statusBar'):
                self.parent().statusBar().showMessage(f"配置已保存到：{file_path}")
            
        except Exception as e:
            QMessageBox.critical(
                self,
                "配置另存为失败",
                f"保存配置时出错：{str(e)}"
            )
            logger.error(f"配置另存为失败：{e}")

    def save_all_config(self):
        """保存所有配置"""
        try:
            self.save_config()
            if self.parent() and hasattr(self.parent(), 'statusBar'):
                self.parent().statusBar().showMessage("所有配置已保存")
        except Exception as e:
            QMessageBox.critical(
                self,
                "保存配置失败",
                f"保存配置时出错：{str(e)}"
            )
            logger.error(f"保存所有配置失败：{e}")

    def load_config_dialog(self):
        """加载配置文件对话框"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择配置文件", "", "JSON Files (*.json)"
        )
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)

                # 验证是否是报表配置
                if "basic" not in config or "schedules" not in config:
                    QMessageBox.warning(self, "警告", "选择的文件不是有效的报表配置文件")
                    return

                # 加载配置
                original_config_file = self.config_file
                self.config_file = Path(file_path)
                self.load_config()
                self.config_file = original_config_file

                QMessageBox.information(self, "成功", "配置已加载")
                if self.parent() and hasattr(self.parent(), 'statusBar'):
                    self.parent().statusBar().showMessage("配置文件已加载")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"加载配置失败: {str(e)}")
                logger.error(f"加载配置文件失败：{e}")

    def load_line_mapping_from_db_config(self):
        """从 db_query_config.json 加载产线映射配置"""
        default_mapping = {}

        if not self.db_query_config_file.exists():
            logger.warning(f"db_query_config.json 不存在，使用空映射")
            return default_mapping

        try:
            with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            raw_mapping = config.get("line_to_sub_table_mapping", {})

            mapping = {
                k: v for k, v in raw_mapping.items()
                if v and isinstance(v, str) and v.strip()
            }

            if len(mapping) < len(raw_mapping):
                invalid = [k for k, v in raw_mapping.items() if not v or not isinstance(v, str) or not v.strip()]
                logger.warning(f"过滤了 {len(invalid)} 个无效的产线映射: {invalid}")

            tables = config.get("tables", [])
            for table in tables:
                sub_table = table.get("sub_table")
                if sub_table and sub_table not in mapping.values():
                    default_line_name = sub_table.upper() + "#"
                    mapping[default_line_name] = sub_table
                    logger.info(f"自动添加产线映射: {default_line_name} -> {sub_table}")

            merged_tables = config.get("merged_tables", [])
            for merged_table in merged_tables:
                merged_name = merged_table.get("name")
                if merged_name and merged_name not in mapping.values():
                    default_line_name = merged_name.upper() + "#"
                    mapping[default_line_name] = merged_name
                    logger.info(f"自动添加合并表映射: {default_line_name} -> {merged_name}")

            logger.info(f"从 db_query_config.json 加载了 {len(mapping)} 条产线映射")
            return mapping

        except Exception as e:
            logger.error(f"加载产线映射失败: {e}")
            return default_mapping

    def load_api_server_config(self):
        """从 db_query_config.json 加载 API 服务器配置"""
        default_config = {"ip": "127.0.0.1", "port": 8000}

        if not self.db_query_config_file.exists():
            logger.warning(f"db_query_config.json 不存在，使用默认 API 配置")
            return default_config

        try:
            with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            api_config = config.get("api_server", {})
            if not api_config:
                logger.warning("db_query_config.json 中没有找到 api_server 配置，使用默认值")
                return default_config

            # 0.0.0.0 是服务端绑定地址，客户端请求需改用可路由地址
            ip_value = str(api_config.get("ip", "")).strip()
            if ip_value in {"0.0.0.0", "::", "::0"}:
                api_config = dict(api_config)
                api_config["ip"] = "127.0.0.1"
                logger.info("API IP为绑定地址(0.0.0.0/::)，客户端改用127.0.0.1")

            logger.info(f"从 db_query_config.json 加载 API 配置: {api_config}")
            return api_config

        except Exception as e:
            logger.error(f"加载 API 服务器配置失败: {e}，使用默认配置")
            return default_config


class ThresholdConfigTab(QWidget):
    """阈值配置标签页"""

    def __init__(self, shared_config=None, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self._initialized = False  # 懒加载标志
        self._shared_config = shared_config  # 共享配置缓存
        
        self.threshold_dir = APP_DIR / "threshold_configs"
        self.threshold_dir.mkdir(exist_ok=True)
        self.db_query_config_file = APP_DIR / "db_query_config.json"
        
        # 如果有共享配置，直接使用；否则从文件加载
        if shared_config:
            self.api_server_config = shared_config.get('api_server_config', {})
        else:
            self.api_server_config = self.load_api_server_config()
        
        self.api_base_url = f"http://{self.api_server_config.get('ip', '127.0.0.1')}:{self.api_server_config.get('port', 8000)}"
        self.available_columns = []
        self.init_ui()
        self.refresh_device_list()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        header_layout = QHBoxLayout()

        header_layout.addWidget(QLabel("设备/产线:"))
        self.device_combo = QComboBox()
        self.device_combo.setEditable(True)
        self.device_combo.setMinimumWidth(200)
        header_layout.addWidget(self.device_combo)


        refresh_btn = QPushButton("刷新列表")
        refresh_btn.clicked.connect(self.refresh_device_list)
        header_layout.addWidget(refresh_btn)

        load_btn = QPushButton("加载")
        load_btn.clicked.connect(self.load_selected_config)
        header_layout.addWidget(load_btn)

        read_btn = QPushButton("读取")
        read_btn.clicked.connect(self.read_from_config_dir)
        header_layout.addWidget(read_btn)

        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self.save_config)
        header_layout.addWidget(save_btn)

        save_as_btn = QPushButton("另存为")
        save_as_btn.clicked.connect(self.save_config_as)
        header_layout.addWidget(save_as_btn)

        header_layout.addStretch()
        main_layout.addLayout(header_layout)

        effective_layout = QHBoxLayout()
        effective_layout.addWidget(QLabel("生效时间:"))
        self.effective_time_label = QLabel("未加载")
        self.effective_time_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        effective_layout.addWidget(self.effective_time_label)
        effective_layout.addStretch()
        main_layout.addLayout(effective_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(14)
        self.table.setHorizontalHeaderLabels([
            "启用", "field", "name", "阈值模式", "基准字段",
            "近零保护", "警告偏移(小)", "警告偏移(大)", "严重偏移(小)", "严重偏移(大)",
            "warningMin", "warningMax", "criticalMin", "criticalMax"
        ])
        # 设置列宽
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        # 为"近零保护"列添加提示说明
        header_item = self.table.horizontalHeaderItem(5)
        if header_item:
            header_item.setToolTip(
                "当值大于0时启用近零保护:\n"
                "• 动态阈值: 基准字段或测量字段接近0时不报警\n"
                "• 固定阈值: 测量字段接近0时不报警"
            )
        self.table.setColumnWidth(0, 50)
        self.table.setColumnWidth(3, 80)   # 阈值模式
        self.table.setColumnWidth(4, 120)  # 基准字段
        self.table.setColumnWidth(5, 90)   # 近零保护
        self.table.setColumnWidth(6, 90)   # 警告偏移(小)
        self.table.setColumnWidth(7, 90)   # 警告偏移(大)
        self.table.setColumnWidth(8, 90)   # 严重偏移(小)
        self.table.setColumnWidth(9, 90)   # 严重偏移(大)
        self.table.setAlternatingRowColors(True)
        main_layout.addWidget(self.table)

        row_btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(self.select_all_rows)
        row_btn_layout.addWidget(select_all_btn)

        select_none_btn = QPushButton("全不选")
        select_none_btn.clicked.connect(self.select_none_rows)
        row_btn_layout.addWidget(select_none_btn)

        row_btn_layout.addStretch()
        main_layout.addLayout(row_btn_layout)

    def load_api_server_config(self):
        """从 db_query_config.json 加载 API 服务器配置"""
        default_config = {"ip": "127.0.0.1", "port": 8000}

        if not self.db_query_config_file.exists():
            return default_config

        try:
            with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            api_config = config.get("api_server", {})
            if not api_config:
                return default_config

            ip_value = str(api_config.get("ip", "")).strip()
            if ip_value in {"0.0.0.0", "::", "::0"}:
                api_config = dict(api_config)
                api_config["ip"] = "127.0.0.1"

            return api_config
        except Exception:
            return default_config


    def refresh_device_list(self):
        device_names = []

        def add_names(names):
            for name in names:
                if name and name not in device_names:
                    device_names.append(name)

        try:
            if self.threshold_dir.exists():
                for file_path in sorted(self.threshold_dir.glob("*_threshold.json")):
                    name = file_path.name.replace("_threshold.json", "")
                    add_names([name])

            config_data = None
            if self.db_query_config_file.exists():
                with open(self.db_query_config_file, "r", encoding="utf-8") as f:
                    config_data = json.load(f)

            if isinstance(config_data, dict):
                mapping = config_data.get("line_to_sub_table_mapping", {})
                if isinstance(mapping, dict):
                    add_names([str(value) for value in mapping.values() if value])

                tables = config_data.get("tables", [])
                merged_tables = config_data.get("merged_tables", [])
                for table in list(tables) + list(merged_tables or []):
                    if isinstance(table, dict):
                        sub_table = table.get("sub_table") or table.get("name")
                        if sub_table:
                            add_names([str(sub_table)])

            current_text = self.device_combo.currentText()
            self.device_combo.blockSignals(True)
            self.device_combo.clear()
            for name in device_names:
                self.device_combo.addItem(name)
            self.device_combo.blockSignals(False)

            if current_text:
                index = self.device_combo.findText(current_text)
                if index >= 0:
                    self.device_combo.setCurrentIndex(index)
        except Exception as e:
            QMessageBox.warning(self, "刷新失败", f"刷新设备列表失败: {str(e)}")

    def _create_enabled_checkbox(self, row, checked=True):
        """为指定行创建启用复选框"""
        checkbox = QCheckBox()
        checkbox.setChecked(checked)
        checkbox.setStyleSheet("QCheckBox { margin-left: 15px; }")
        self.table.setCellWidget(row, 0, checkbox)
        return checkbox

    def _is_row_enabled(self, row):
        """检查指定行是否启用"""
        widget = self.table.cellWidget(row, 0)
        if widget and isinstance(widget, QCheckBox):
            return widget.isChecked()
        return True

    def _set_row_enabled(self, row, enabled):
        """设置指定行的启用状态"""
        widget = self.table.cellWidget(row, 0)
        if widget and isinstance(widget, QCheckBox):
            widget.setChecked(enabled)

    def select_all_rows(self):
        """全选所有行"""
        for row in range(self.table.rowCount()):
            self._set_row_enabled(row, True)

    def select_none_rows(self):
        """全不选所有行"""
        for row in range(self.table.rowCount()):
            self._set_row_enabled(row, False)

    def new_config(self):
        device_id = self._get_device_id_from_user()
        if not device_id:
            return
        self.device_combo.setEditText(device_id)
        self.table.setRowCount(0)
        self._set_effective_time_display(None, is_new_config=True)

    def load_selected_config(self):
        device_id = self.device_combo.currentText().strip()
        if not device_id:
            QMessageBox.information(self, "提示", "请输入设备/产线名称")
            return

        # 先尝试通过 API 加载
        try:
            import urllib.request
            import urllib.error

            url = f"{self.api_base_url}/api/threshold/config/{device_id}"
            req = urllib.request.Request(url, method='GET')
            req.add_header('Accept', 'application/json')

            with urllib.request.urlopen(req, timeout=3) as response:
                data = json.loads(response.read().decode('utf-8'))
                configs = data.get("configs", [])
                if not configs:
                    # API 返回空配置，询问是否新建
                    self._ask_create_new_config(device_id)
                    return
                self._load_configs_into_table(configs, data.get("updated_at"))
                return  # API 成功，直接返回

        except urllib.error.HTTPError as e:
            if e.code == 404:
                # API 返回 404，配置不存在，询问是否新建
                self._ask_create_new_config(device_id)
                return
            # 其他 HTTP 错误，继续回退到文件
        except Exception:
            pass  # API 调用失败，回退到本地文件

        # 回退到本地文件加载
        config_file = self.threshold_dir / f"{device_id}_threshold.json"
        if not config_file.exists():
            # 本地文件也不存在，询问是否新建
            self._ask_create_new_config(device_id)
            return

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            configs = data.get("configs", []) if isinstance(data, dict) else []
            updated_at = data.get("updated_at") if isinstance(data, dict) else None
            self._load_configs_into_table(configs, updated_at)
        except Exception as e:
            QMessageBox.critical(self, "加载失败", f"加载配置失败: {str(e)}")

    def read_from_config_dir(self):
        """从阈值配置文件夹直接读取 JSON 文件"""
        device_id = self.device_combo.currentText().strip()
        if not device_id:
            QMessageBox.information(self, "提示", "请输入设备/产线名称")
            return

        config_file = self.threshold_dir / f"{device_id}_threshold.json"

        if not config_file.exists():
            QMessageBox.information(
                self, "提示",
                f"未找到配置文件:\n{config_file}\n\n请先点击'加载'按钮创建新配置。"
            )
            return

        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            configs = data.get("configs", []) if isinstance(data, dict) else []
            updated_at = data.get("updated_at") if isinstance(data, dict) else None
            self._load_configs_into_table(configs, updated_at)

            QMessageBox.information(
                self, "成功",
                f"已从配置文件读取:\n{config_file}\n共 {len(configs)} 条规则"
            )
        except Exception as e:
            QMessageBox.critical(self, "读取失败", f"读取配置文件失败: {str(e)}")

    def _ask_create_new_config(self, device_id: str):
        """Ask whether to create a new threshold config for the selected device."""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("配置不存在")
        msg_box.setText(f"未找到设备 '{device_id}' 的阈值配置")
        msg_box.setInformativeText("是否要为该设备创建新的配置？")
        msg_box.setIcon(QMessageBox.Icon.Question)

        create_btn = msg_box.addButton("创建新配置", QMessageBox.ButtonRole.ActionRole)
        msg_box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        msg_box.setDefaultButton(create_btn)
        msg_box.exec()

        if msg_box.clickedButton() == create_btn:
            self.table.setRowCount(0)
            self._set_effective_time_display(None, is_new_config=True)
            self._auto_generate_field_rows(device_id)

    def _auto_generate_field_rows(self, device_id: str):
        """根据数据库配置自动生成所有字段的阈值配置行"""
        fields = self._get_fields_for_device(device_id)

        if not fields:
            # 如果无法获取字段，添加一行空白行供用户手动填写
            row = self.table.rowCount()
            self.table.insertRow(row)
            self._create_enabled_checkbox(row, True)  # 启用列
            self._set_row_combo(row, 1)  # field 列
            self._set_row_combo(row, 2)  # name 列
            QMessageBox.information(
                self, "新建配置",
                f"已为设备 '{device_id}' 创建新配置。\n\n"
                f"未找到字段配置，请手动添加阈值规则。"
            )
            return

        # 为每个字段添加一行
        for field_info in fields:
            row = self.table.rowCount()
            self.table.insertRow(row)
            # 启用列（默认启用）
            self._create_enabled_checkbox(row, True)
            # field 列
            self._set_row_combo(row, 1, field_info.get("name", ""))
            # name 列（显示名称）
            self._set_row_combo(row, 2, field_info.get("custom_name") or field_info.get("name", ""))
            # 阈值模式列（默认固定阈值）
            self._set_threshold_mode_combo(row, 3, "fixed")
            # 基准字段列（动态阈值使用）
            self._set_ref_field_combo(row, 4, "")
            # 动态阈值近零保护列
            self._set_table_item(row, 5, DEFAULT_ZERO_GUARD_ABS)
            # 偏移量列留空
            self._set_table_item(row, 6, "")  # warningOffsetMin
            self._set_table_item(row, 7, "")  # warningOffsetMax
            self._set_table_item(row, 8, "")  # criticalOffsetMin
            self._set_table_item(row, 9, "")  # criticalOffsetMax
            # 固定阈值列留空
            self._set_table_item(row, 10, "")  # warningMin
            self._set_table_item(row, 11, "") # warningMax
            self._set_table_item(row, 12, "") # criticalMin
            self._set_table_item(row, 13, "") # criticalMax
            # 连接阈值模式切换信号
            self._connect_mode_change_signal(row)

        # 自动生成完成后，刷新所有基准字段下拉框选项
        self._refresh_all_ref_field_combos()

        QMessageBox.information(
            self, "新建配置",
            f"已为设备 '{device_id}' 自动生成 {len(fields)} 个字段的阈值配置。\n\n"
            f"请填写各字段的警告/严重阈值范围后点击'保存'按钮。"
        )

    def _get_fields_for_device(self, device_id: str) -> list:
        """从数据库配置中获取指定设备的所有字段列表（数值类型）"""
        try:
            if not self.db_query_config_file.exists():
                return []

            with open(self.db_query_config_file, "r", encoding="utf-8") as f:
                config_data = json.load(f)

            if not isinstance(config_data, dict):
                return []

            # 查找匹配的表配置
            tables = config_data.get("tables", [])
            merged_tables = config_data.get("merged_tables", [])

            # 首先尝试直接匹配 sub_table
            for table in list(tables) + list(merged_tables or []):
                if not isinstance(table, dict):
                    continue
                sub_table = table.get("sub_table") or table.get("name")
                if sub_table == device_id:
                    columns = table.get("columns", [])
                    # 过滤出数值类型的字段
                    numeric_fields = []
                    for col in columns:
                        if isinstance(col, dict):
                            col_name = col.get("name", "")
                            custom_name = col.get("custom_name", "")

                            # 排除时间戳和非数值字段
                            if col_name in ["ts", "日期时间", "timestamp", "id", "batch_id", "created_at", "group_name"]:
                                continue

                            # 排除明显的字符串字段
                            if col_name in ["silo", "pj", "lot"]:
                                continue

                            # 数值字段特征（字段名包含这些关键字）
                            numeric_indicators = ["_cn", "_cumulative", "weight", "value", "val", "num", "count", "sum", "total", "zl", "bzzl", "bzb", "lzs", "fcz", "hj", "bzt", "hjzl"]
                            is_numeric = False

                            # 检查字段名是否包含数值特征
                            if any(ind in col_name.lower() for ind in numeric_indicators):
                                is_numeric = True

                            # 如果 custom_name 包含单位 (kg) 或数值相关描述
                            if custom_name and ("(kg)" in custom_name or "重量" in custom_name or "数值" in custom_name or "累计" in custom_name):
                                is_numeric = True

                            # 如果字段有 type 属性且为数值类型
                            col_type = col.get("type", "").lower()
                            if col_type in ["float", "double", "int", "bigint", "smallint", "tinyint"]:
                                is_numeric = True

                            if is_numeric:
                                numeric_fields.append(col)

                    return numeric_fields

            # 如果没有直接匹配，尝试通过映射查找
            mapping = config_data.get("line_to_sub_table_mapping", {})
            for line_name, mapped_device in mapping.items():
                if mapped_device == device_id:
                    # 找到了映射，递归查找对应表的字段
                    return self._get_fields_for_device(line_name)

            return []
        except Exception as e:
            print(f"获取字段列表失败: {e}")
            return []

    def save_config(self):
        device_id = self.device_combo.currentText().strip()
        if not device_id:
            device_id = self._get_device_id_from_user()
            if not device_id:
                return
            self.device_combo.setEditText(device_id)

        configs = self._collect_configs_from_table()
        if configs is None:
            return

        # 先尝试通过 API 保存
        try:
            import urllib.request
            import urllib.error

            url = f"{self.api_base_url}/api/threshold/config/{device_id}"
            payload = json.dumps(configs).encode('utf-8')
            updated_at = datetime.now().isoformat()

            req = urllib.request.Request(url, data=payload, method='POST')
            req.add_header('Content-Type', 'application/json')
            req.add_header('Accept', 'application/json')

            with urllib.request.urlopen(req, timeout=5) as response:
                result = json.loads(response.read().decode('utf-8'))
                if result.get('success'):
                    self._set_effective_time_display(result.get('updated_at') or updated_at)
                    QMessageBox.information(
                        self, "成功",
                        f"配置已保存到服务器\n文件: {result.get('file', 'N/A')}\n条目数: {result.get('count', 0)}\n生效时间: {self.effective_time_label.text()}"
                    )
                    return  # API 成功，直接返回

        except urllib.error.HTTPError as e:
            # HTTP 错误，回退到本地文件
            pass
        except Exception:
            # 连接失败等，回退到本地文件
            pass

        # 回退到本地文件保存
        config_file = self.threshold_dir / f"{device_id}_threshold.json"
        updated_at = datetime.now().isoformat()
        payload = {
            "device_id": device_id,
            "configs": configs,
            "updated_at": updated_at
        }

        try:
            with open(config_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            self._set_effective_time_display(updated_at)
            QMessageBox.information(
                self, "成功",
                f"API 不可用，已保存到本地文件:\n{config_file}\n生效时间: {self.effective_time_label.text()}"
            )
        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"保存配置失败: {str(e)}")

    def save_config_as(self):
        device_id = self.device_combo.currentText().strip() or "device"
        default_path = str(self.threshold_dir / f"{device_id}_threshold.json")
        file_path, _ = QFileDialog.getSaveFileName(
            self, "阈值配置另存为", default_path, "JSON配置文件 (*.json)"
        )
        if not file_path:
            return

        configs = self._collect_configs_from_table()
        if configs is None:
            return

        updated_at = datetime.now().isoformat()
        payload = {
            "device_id": device_id,
            "configs": configs,
            "updated_at": updated_at
        }

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            self._set_effective_time_display(updated_at)
            QMessageBox.information(self, "成功", f"已保存: {file_path}\n生效时间: {self.effective_time_label.text()}")
        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"保存配置失败: {str(e)}")

    def _get_device_id_from_user(self):
        device_id, ok = QInputDialog.getText(self, "设备名称", "请输入设备/产线名称:")
        return device_id.strip() if ok and device_id.strip() else ""

    def _load_configs_into_table(self, configs, updated_at=None):
        self.table.setRowCount(0)
        for cfg in configs or []:
            row = self.table.rowCount()
            self.table.insertRow(row)
            # 启用列（默认启用，如果配置中有 enabled 字段则使用，否则为 True）
            self._create_enabled_checkbox(row, cfg.get("enabled", True))
            self._set_row_combo(row, 1, cfg.get("field"))
            self._set_row_combo(row, 2, cfg.get("name"))
            # 阈值模式列
            self._set_threshold_mode_combo(row, 3, cfg.get("thresholdMode", "fixed"))
            # 基准字段列
            self._set_ref_field_combo(row, 4, cfg.get("refField", ""))
            # 近零保护列
            self._set_table_item(row, 5, cfg.get("zeroGuardAbs"))
            # 动态阈值偏移量列
            self._set_table_item(row, 6, cfg.get("warningOffsetMin"))
            self._set_table_item(row, 7, cfg.get("warningOffsetMax"))
            self._set_table_item(row, 8, cfg.get("criticalOffsetMin"))
            self._set_table_item(row, 9, cfg.get("criticalOffsetMax"))
            # 固定阈值列
            self._set_table_item(row, 10, cfg.get("warningMin"))
            self._set_table_item(row, 11, cfg.get("warningMax"))
            self._set_table_item(row, 12, cfg.get("criticalMin"))
            self._set_table_item(row, 13, cfg.get("criticalMax"))
            # 连接阈值模式切换信号
            self._connect_mode_change_signal(row)
            # 根据当前模式更新列的显示状态
            self._update_row_visibility(row)

        # 所有行加载完成后，刷新所有基准字段下拉框选项
        self._refresh_all_ref_field_combos()
        self._set_effective_time_display(updated_at)

    def _format_effective_time(self, updated_at):
        if not updated_at:
            return "未设置"

        text = str(updated_at).strip()
        if not text:
            return "未设置"

        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone().replace(tzinfo=None)
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return text

    def _set_effective_time_display(self, updated_at, is_new_config=False):
        if is_new_config:
            self.effective_time_label.setText("新配置，保存后生效")
            return

        self.effective_time_label.setText(self._format_effective_time(updated_at))

    def _set_table_item(self, row, col, value):
        text = "" if value is None else str(value)
        self.table.setItem(row, col, QTableWidgetItem(text))

    def _set_row_combo(self, row, col, value=None):
        combo = QComboBox()
        combo.addItems(self.available_columns)
        if value:
            index = combo.findText(str(value))
            if index >= 0:
                combo.setCurrentIndex(index)
            else:
                combo.insertItem(0, str(value))
                combo.setCurrentIndex(0)
        self.table.setCellWidget(row, col, combo)

    def _refresh_row_combos(self):
        for row in range(self.table.rowCount()):
            for col in (1, 2):
                current_value = self._get_cell_text(row, col)
                self._set_row_combo(row, col, current_value)

    def _collect_configs_from_table(self):
        configs = []
        for row in range(self.table.rowCount()):
            field = self._get_cell_text(row, 1)
            name = self._get_cell_text(row, 2)
            if not field and not name:
                continue
            if not field:
                field = name
            if not name:
                name = field

            # 获取阈值模式
            threshold_mode = self._get_cell_text(row, 3) or "fixed"

            try:
                zero_guard_abs = self._parse_float_cell(row, 5, "zeroGuardAbs")
                # 动态阈值偏移量
                warning_offset_min = self._parse_float_cell(row, 6, "warningOffsetMin")
                warning_offset_max = self._parse_float_cell(row, 7, "warningOffsetMax")
                critical_offset_min = self._parse_float_cell(row, 8, "criticalOffsetMin")
                critical_offset_max = self._parse_float_cell(row, 9, "criticalOffsetMax")
                # 固定阈值
                warning_min = self._parse_float_cell(row, 10, "warningMin")
                warning_max = self._parse_float_cell(row, 11, "warningMax")
                critical_min = self._parse_float_cell(row, 12, "criticalMin")
                critical_max = self._parse_float_cell(row, 13, "criticalMax")
            except ValueError as e:
                QMessageBox.critical(self, "数值错误", str(e))
                return None

            # 获取基准字段（动态阈值使用）
            ref_field = self._get_cell_text(row, 4) if threshold_mode == "dynamic" else None

            # 保存所有行，包括未启用的，通过 enabled 字段标记状态
            config = {
                "field": field,
                "name": name,
                "thresholdMode": threshold_mode,
                "refField": ref_field if ref_field else None,
                "zeroGuardAbs": zero_guard_abs,
                "warningMin": warning_min,
                "warningMax": warning_max,
                "criticalMin": critical_min,
                "criticalMax": critical_max,
                "warningOffsetMin": warning_offset_min,
                "warningOffsetMax": warning_offset_max,
                "criticalOffsetMin": critical_offset_min,
                "criticalOffsetMax": critical_offset_max,
                "enabled": self._is_row_enabled(row)
            }
            configs.append(config)

        return configs

    def _get_cell_text(self, row, col):
        widget = self.table.cellWidget(row, col)
        if isinstance(widget, QComboBox):
            data = widget.currentData()
            if data is not None:
                return str(data).strip()
            return widget.currentText().strip()
        item = self.table.item(row, col)
        return item.text().strip() if item else ""

    def _parse_float_cell(self, row, col, label):
        text = self._get_cell_text(row, col)
        if text == "":
            return None
        try:
            return float(text)
        except ValueError as e:
            raise ValueError(f"第 {row + 1} 行 {label} 不是有效数字: {text}") from e

    def _set_threshold_mode_combo(self, row, col, value="fixed"):
        """为指定行创建阈值模式下拉框"""
        combo = QComboBox()
        combo.addItem("固定阈值", "fixed")
        combo.addItem("动态阈值", "dynamic")
        if value in ("dynamic", "动态阈值"):
            combo.setCurrentIndex(1)
        else:
            combo.setCurrentIndex(0)
        self.table.setCellWidget(row, col, combo)
        return combo

    def _set_ref_field_combo(self, row, col, value=""):
        """为指定行创建基准字段下拉框（用于动态阈值），显示中文name，存储field"""
        combo = QComboBox()
        combo.addItem("", "")  # 空选项
        # 添加所有可用的数值字段（排除当前行的field，防止自引用）
        current_field = self._get_cell_text(row, 1) if row < self.table.rowCount() else None
        field_pairs = self._get_numeric_field_pairs(exclude_field=current_field)
        for field, name in field_pairs:
            combo.addItem(name or field, field)  # 显示name，存储field
        # 设置当前值（按data匹配field）
        if value:
            index = combo.findData(str(value))
            if index >= 0:
                combo.setCurrentIndex(index)
        self.table.setCellWidget(row, col, combo)
        return combo

    def _get_numeric_fields(self, exclude_field=None):
        """获取所有可用的数值字段列表

        :param exclude_field: 要排除的字段（防止自引用）
        :return: 排序后的字段列表
        """
        return [field for field, _ in self._get_numeric_field_pairs(exclude_field)]

    def _get_numeric_field_pairs(self, exclude_field=None):
        """获取所有可用的数值字段 (field, name) 对列表

        :param exclude_field: 要排除的字段（防止自引用）
        :return: 排序后的 (field, name) 列表，按name排序
        """
        pairs = {}
        for row in range(self.table.rowCount()):
            field = self._get_cell_text(row, 1)
            name = self._get_cell_text(row, 2)
            if field and field != exclude_field:
                pairs[field] = name or field
        return sorted(pairs.items(), key=lambda x: x[1])

    def _refresh_all_ref_field_combos(self):
        """刷新所有行的基准字段下拉框选项"""
        for row in range(self.table.rowCount()):
            self._refresh_ref_field_combo_for_row(row)

    def _refresh_ref_field_combo_for_row(self, row):
        """刷新指定行的基准字段下拉框选项

        :param row: 表格行号
        """
        combo = self.table.cellWidget(row, 4)
        if not isinstance(combo, QComboBox):
            return

        # 保存当前选中的值（使用data，即field内部名）
        current_value = combo.currentData() or combo.currentText()
        # 获取当前行的field，作为排除项（防止自引用）
        current_field = self._get_cell_text(row, 1)
        # 清空并重新填充
        combo.clear()
        combo.addItem("", "")  # 空选项
        # 获取所有可用字段对（排除当前字段）
        field_pairs = self._get_numeric_field_pairs(exclude_field=current_field)
        for field, name in field_pairs:
            combo.addItem(name or field, field)  # 显示name，存储field
        # 恢复之前的选中值（按data匹配field）
        if current_value:
            index = combo.findData(str(current_value))
            if index >= 0:
                combo.setCurrentIndex(index)

    def _connect_mode_change_signal(self, row):
        """连接阈值模式切换信号"""
        mode_combo = self.table.cellWidget(row, 3)
        if isinstance(mode_combo, QComboBox):
            mode_combo.currentIndexChanged.connect(
                lambda _idx, r=row: self._on_threshold_mode_changed(r)
            )

    def _on_threshold_mode_changed(self, row):
        """阈值模式切换时的处理"""
        self._update_row_visibility(row)

    def _update_row_visibility(self, row):
        """根据阈值模式更新行的列显示状态"""
        mode_combo = self.table.cellWidget(row, 3)
        if not isinstance(mode_combo, QComboBox):
            return

        mode = mode_combo.currentData()
        is_dynamic = (mode == "dynamic")

        if self._get_cell_text(row, 5) == "":
            self._set_table_item(row, 5, DEFAULT_ZERO_GUARD_ABS)

        # 根据主题选择颜色
        dark = _is_dark_mode()
        editable_bg = QColor(45, 45, 45) if dark else QColor(255, 255, 255)
        disabled_bg = QColor(60, 60, 60) if dark else QColor(240, 240, 240)

        # 近零保护列（5列）对所有阈值模式都生效
        guard_item = self.table.item(row, 5)
        if guard_item:
            guard_item.setBackground(editable_bg)
            guard_item.setFlags(guard_item.flags() | Qt.ItemFlag.ItemIsEditable)

        # 动态阈值列（6-9列）：偏移量
        # 固定阈值列（10-13列）：warningMin, warningMax, criticalMin, criticalMax

        # 设置列的背景色和启用状态
        for col in range(6, 10):  # 动态阈值相关列
            item = self.table.item(row, col)
            if item:
                if is_dynamic:
                    item.setBackground(editable_bg)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setBackground(disabled_bg)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        for col in range(10, 14):  # 固定阈值相关列
            item = self.table.item(row, col)
            if item:
                if not is_dynamic:
                    item.setBackground(editable_bg)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setBackground(disabled_bg)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)

        # 基准字段列启用/禁用，并在切换到动态模式时刷新选项
        ref_combo = self.table.cellWidget(row, 4)
        if isinstance(ref_combo, QComboBox):
            ref_combo.setEnabled(is_dynamic)
            if is_dynamic:
                # 刷新该行的基准字段下拉框选项
                self._refresh_ref_field_combo_for_row(row)


class DataConfigTab(QWidget):
    """数据配置标签页 - 管理各产线字段小数位数"""

    def __init__(self, shared_config=None, parent_window=None):
        super().__init__()
        self.parent_window = parent_window
        self._initialized = False  # 懒加载标志
        self._shared_config = shared_config  # 共享配置缓存

        self.config_file = APP_DIR / "report_config.json"
        self.db_query_config_file = APP_DIR / "db_query_config.json"
        self.config = None  # report_config.json 内容（小数位数配置）
        self.db_config = None  # db_query_config.json 内容（字段结构）
        self.current_line = None
        self.modified = False
        self.init_ui()
        # 加载配置
        self._load_all_configs()

    def _load_all_configs(self):
        """加载所有配置"""
        # 加载 report_config.json（小数位数配置）
        self.config = self._load_report_config()
        # 加载 db_query_config.json（字段结构）
        self.db_config = self._load_db_query_config()
        # 填充产线下拉框（从 db_query_config.json）
        self._populate_line_combo_from_db()

    def _load_report_config(self):
        """加载 report_config.json，如果不存在返回空结构"""
        default_config = {
            "version": "1.0",
            "data_configs": {}  # 只存小数位数配置
        }
        try:
            if self.config_file.exists():
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            return default_config
        except Exception as e:
            logger.warning(f"加载 report_config.json 失败: {e}")
            return default_config

    def _load_db_query_config(self):
        """加载 db_query_config.json"""
        try:
            if self.db_query_config_file.exists():
                with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            return {}
        except Exception as e:
            logger.warning(f"加载 db_query_config.json 失败: {e}")
            return {}

    def _populate_line_combo_from_db(self):
        """从 db_query_config.json 填充产线下拉框"""
        self.line_combo.clear()

        # 从 line_to_sub_table_mapping 获取产线名称
        line_mapping = self.db_config.get("line_to_sub_table_mapping", {})
        production_lines = list(line_mapping.keys())

        if production_lines:
            self.line_combo.addItems(production_lines)
        else:
            # 如果没有产线映射，尝试从 tables/merged_tables 获取
            tables = self.db_config.get("tables", [])
            merged_tables = self.db_config.get("merged_tables", [])
            for table in tables + merged_tables:
                sub_table = table.get("sub_table") or table.get("name", "")
                if sub_table:
                    self.line_combo.addItem(sub_table)

    def _get_fields_for_line(self, line_name: str) -> list:
        """从 db_query_config.json 获取指定产线的字段列表"""
        if not self.db_config:
            return []

        # 获取产线对应的子表名
        line_mapping = self.db_config.get("line_to_sub_table_mapping", {})
        sub_table = line_mapping.get(line_name)

        # 如果没有映射，直接用产线名作为子表名
        if not sub_table:
            sub_table = line_name

        # 在 tables 和 merged_tables 中查找
        tables = self.db_config.get("tables", [])
        merged_tables = self.db_config.get("merged_tables", [])

        for table in list(tables) + list(merged_tables or []):
            table_sub_table = table.get("sub_table", "")
            table_name = table.get("name", "")

            # 匹配子表名或表名
            if table_sub_table == sub_table or table_name == sub_table:
                columns = table.get("columns", [])
                fields = []
                for col in columns:
                    field_name = col.get("name", "")
                    field_type = col.get("type", "").upper()
                    comment = col.get("comment", "")

                    # 只包含数值类型字段
                    numeric_types = ("FLOAT", "DOUBLE", "INT", "BIGINT", "SMALLINT", "TINYINT", "DECIMAL")
                    is_numeric = any(t in field_type for t in numeric_types)

                    fields.append({
                        "field": field_name,
                        "display": comment or field_name,
                        "type": field_type,
                        "is_numeric": is_numeric
                    })
                return fields

        return []

    def _get_saved_config(self, line_name: str, field_name: str) -> dict:
        """获取已保存的小数位数配置"""
        data_configs = self.config.get("data_configs", {})
        line_config = data_configs.get(line_name, {})
        field_config = line_config.get(field_name, {})
        return {
            "decimals": field_config.get("decimals", 2),
            "is_float": field_config.get("is_float", True)
        }

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(10, 10, 10, 10)

        # 说明文字
        desc = QLabel("配置各产线浮点数字段的小数位数（0-6位），用于CSV和PDF导出时的格式控制")
        if _is_dark_mode():
            desc.setStyleSheet("color: #aaa; padding: 5px; background: #2d2d2d; border-radius: 3px;")
        else:
            desc.setStyleSheet("color: #666; padding: 5px; background: #f5f5f5; border-radius: 3px;")
        layout.addWidget(desc)

        # 产线选择区域
        line_group = QGroupBox("选择产线")
        line_layout = QHBoxLayout()

        self.line_combo = QComboBox()
        self.line_combo.setMinimumWidth(150)
        self.line_combo.currentTextChanged.connect(self.on_line_changed)
        line_layout.addWidget(QLabel("产线:"))
        line_layout.addWidget(self.line_combo)

        line_layout.addStretch()

        # 快速操作按钮
        self.apply_all_btn = QPushButton("应用到所有产线")
        self.apply_all_btn.setToolTip("将当前产线的配置应用到其他所有产线")
        self.apply_all_btn.clicked.connect(self.apply_to_all_lines)
        line_layout.addWidget(self.apply_all_btn)

        self.reset_default_btn = QPushButton("恢复默认(2位)")
        self.reset_default_btn.clicked.connect(self.reset_to_default)
        line_layout.addWidget(self.reset_default_btn)

        line_group.setLayout(line_layout)
        layout.addWidget(line_group)

        # 字段配置表格
        table_group = QGroupBox("字段小数位配置")
        table_layout = QVBoxLayout()

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels([
            "字段名", "显示名称", "是否浮点数", "小数位数"
        ])

        # 设置列宽
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)

        self.table.setAlternatingRowColors(True)
        self.table.itemChanged.connect(self.on_item_changed)
        table_layout.addWidget(self.table)

        table_group.setLayout(table_layout)
        layout.addWidget(table_group)

        # 保存按钮区域
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.save_btn = QPushButton("保存配置")
        self.save_btn.setStyleSheet("""
            QPushButton {
                font-size: 14px;
                font-weight: bold;
                padding: 8px 20px;
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.save_btn.clicked.connect(self.save_config)
        self.save_btn.setEnabled(False)
        btn_layout.addWidget(self.save_btn)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #666; margin-left: 10px;")
        btn_layout.addWidget(self.status_label)

        layout.addLayout(btn_layout)

    def on_line_changed(self, line_name):
        """切换产线时刷新表格"""
        if not line_name:
            return

        self.current_line = line_name
        self.refresh_table()
        self.modified = False
        self.save_btn.setEnabled(False)
        self.status_label.setText("")

    def refresh_table(self):
        """刷新字段表格 - 从 db_query_config.json 读取字段，合并 report_config.json 的小数位数"""
        self.table.blockSignals(True)

        # 从 db_query_config.json 获取字段
        fields = self._get_fields_for_line(self.current_line)

        # 合并 report_config.json 的小数位数配置
        column_names = []
        for field in fields:
            saved = self._get_saved_config(self.current_line, field["field"])
            column_names.append({
                "field": field["field"],
                "display": field["display"],
                "decimals": saved["decimals"],
                "is_float": saved["is_float"] if field["is_numeric"] else False
            })

        self.table.setRowCount(len(column_names))

        for row, col_config in enumerate(column_names):
            field_name = col_config.get("field", "")
            display_name = col_config.get("display", field_name)
            decimals = col_config.get("decimals", 2)
            is_float = col_config.get("is_float", False)

            # 字段名（只读）
            field_item = QTableWidgetItem(field_name)
            field_item.setFlags(field_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, field_item)

            # 显示名称（只读）
            display_item = QTableWidgetItem(display_name)
            display_item.setFlags(display_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 1, display_item)

            # 是否浮点数（复选框）
            check_item = QTableWidgetItem()
            check_item.setFlags(check_item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            check_item.setCheckState(Qt.CheckState.Checked if is_float else Qt.CheckState.Unchecked)
            check_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 2, check_item)

            # 小数位数（可编辑，仅当勾选浮点数时）
            dec_item = QTableWidgetItem(str(decimals) if is_float else "-")
            if not is_float:
                dec_item.setFlags(dec_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            else:
                dec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 3, dec_item)

        self.table.blockSignals(False)

    def on_item_changed(self, item):
        """表格内容修改时触发"""
        row = item.row()
        col = item.column()

        if col == 2:  # 复选框列
            # 复选框状态变化
            is_checked = item.checkState() == Qt.CheckState.Checked

            # 更新小数位列
            dec_item = self.table.item(row, 3)
            if is_checked:
                dec_item.setFlags(dec_item.flags() | Qt.ItemFlag.ItemIsEditable)
                if dec_item.text() == "-":
                    dec_item.setText("2")
                dec_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            else:
                dec_item.setFlags(dec_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                dec_item.setText("-")

            self.modified = True
            self.save_btn.setEnabled(True)
            self.status_label.setText("有未保存的修改")
            self.status_label.setStyleSheet("color: #ff9800; margin-left: 10px;")

        elif col == 3:  # 小数位列
            try:
                value = item.text()
                if value != "-":
                    dec = int(value)
                    if dec < 0 or dec > 6:
                        raise ValueError()
                    item.setText(str(dec))
            except:
                item.setText("2")

            self.modified = True
            self.save_btn.setEnabled(True)
            self.status_label.setText("有未保存的修改")
            self.status_label.setStyleSheet("color: #ff9800; margin-left: 10px;")

    def save_config(self):
        """保存小数位数配置到 report_config.json"""
        if not self.modified or not self.current_line:
            return

        try:
            # 确保 data_configs 存在
            if "data_configs" not in self.config:
                self.config["data_configs"] = {}

            # 保存当前产线的配置
            line_config = {}
            for row in range(self.table.rowCount()):
                field_name = self.table.item(row, 0).text()
                is_float = self.table.item(row, 2).checkState() == Qt.CheckState.Checked

                line_config[field_name] = {
                    "is_float": is_float
                }

                if is_float:
                    decimals_text = self.table.item(row, 3).text()
                    try:
                        decimals = int(decimals_text)
                    except:
                        decimals = 2
                    line_config[field_name]["decimals"] = decimals

            self.config["data_configs"][self.current_line] = line_config
            self.config["version"] = "1.0"
            self.config["updated_at"] = datetime.now().isoformat()

            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)

            self.modified = False
            self.save_btn.setEnabled(False)
            self.status_label.setText("保存成功")
            self.status_label.setStyleSheet("color: #4CAF50; margin-left: 10px;")

            QTimer.singleShot(3000, lambda: self.status_label.setText(""))

        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"保存配置时出错: {e}")

    def apply_to_all_lines(self):
        """将当前产线配置应用到所有产线"""
        if not self.current_line:
            return

        reply = QMessageBox.question(
            self, "确认",
            f"将产线 [{self.current_line}] 的小数位配置应用到所有其他产线？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        # 获取当前产线的配置
        current_config = {}
        for row in range(self.table.rowCount()):
            field_name = self.table.item(row, 0).text()
            is_float = self.table.item(row, 2).checkState() == Qt.CheckState.Checked
            if is_float:
                decimals_text = self.table.item(row, 3).text()
                try:
                    decimals = int(decimals_text)
                except:
                    decimals = 2
                current_config[field_name] = {
                    "is_float": True,
                    "decimals": decimals
                }

        # 应用到所有产线
        if "data_configs" not in self.config:
            self.config["data_configs"] = {}

        # 获取所有产线
        line_mapping = self.db_config.get("line_to_sub_table_mapping", {})
        all_lines = list(line_mapping.keys())

        for line in all_lines:
            if line == self.current_line:
                continue

            # 获取目标产线的字段
            target_fields = self._get_fields_for_line(line)
            target_line_config = {}

            for field in target_fields:
                field_name = field["field"]
                if field_name in current_config:
                    target_line_config[field_name] = current_config[field_name].copy()

            if target_line_config:
                self.config["data_configs"][line] = target_line_config

        self.modified = True
        self.save_btn.setEnabled(True)
        self.status_label.setText("已应用到所有产线（需保存）")
        QMessageBox.information(self, "完成", "配置已应用到所有产线，请点击保存按钮保存")

    def reset_to_default(self):
        """重置为默认2位小数"""
        if not self.current_line:
            return

        reply = QMessageBox.question(
            self, "确认",
            f"将产线 [{self.current_line}] 的所有勾选字段重置为2位小数？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        self.table.blockSignals(True)
        for row in range(self.table.rowCount()):
            is_float = self.table.item(row, 2).checkState() == Qt.CheckState.Checked
            if is_float:
                self.table.item(row, 3).setText("2")
        self.table.blockSignals(False)

        self.modified = True
        self.save_btn.setEnabled(True)
        self.status_label.setText("已重置（需保存）")


class UnifiedConfigTool(QMainWindow):
    _force_quit = False
    """统一配置工具主窗口"""
    
    def __init__(self):
        super().__init__()
        logger.info("统一配置工具启动")
        self._force_quit = False
        self._tray_hide_notice_shown = False
        self.setWindowTitle("统一配置工具 - 数据库查询 & 报表配置")
        self.setGeometry(100, 100, 1200, 800)
        
        # 应用全局样式表 - 修复鼠标悬停背景变红的问题
        self.setStyleSheet(_get_global_stylesheet())
        
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # 创建标签页控件
        self.tab_widget = QTabWidget()
        
        # 预加载共享配置，避免每个标签页独立读取
        self._shared_config = self._load_shared_config()
        
        # 创建数据库查询配置标签页（传入主窗口引用）
        self.db_query_tab = DBQueryTab(parent_window=self)
        self.tab_widget.addTab(self.db_query_tab, "数据库查询配置")
        
        # 创建报表配置标签页（传入共享配置）
        self.report_config_tab = ReportConfigTab(shared_config=self._shared_config, parent_window=self)
        self.tab_widget.addTab(self.report_config_tab, "报表配置")

        # 创建阈值配置标签页（传入共享配置）
        self.threshold_config_tab = ThresholdConfigTab(shared_config=self._shared_config, parent_window=self)
        self.tab_widget.addTab(self.threshold_config_tab, "阈值配置")

        # 创建数据配置标签页（传入共享配置）
        self.data_config_tab = DataConfigTab(shared_config=self._shared_config, parent_window=self)
        self.tab_widget.addTab(self.data_config_tab, "数据配置")

        # 连接标签页切换信号，实现懒加载
        self.tab_widget.currentChanged.connect(self._on_tab_changed)

        main_layout.addWidget(self.tab_widget)

        # 刷新配置文件列表并默认加载第一个（必须在标签页创建之后）
        self.db_query_tab.refresh_config_list()
        
        # 设置应用图标并创建系统托盘（用于后台运行）
        try:
            self.fastapi_icon = self.create_fastapi_icon()
            self.setWindowIcon(self.fastapi_icon)
            self._setup_system_tray()
        except Exception as e:
            logger.exception("初始化系统托盘失败: %s", e)

        # 启动心跳日志定时器（每60秒记录一次程序状态）
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(60_000)
        self._heartbeat_timer.timeout.connect(self._log_heartbeat)
        self._heartbeat_timer.start()
        self._log_heartbeat()

    def _log_heartbeat(self):
        """记录心跳日志，输出当前程序关键状态"""
        try:
            dbq = getattr(self, 'db_query_tab', None)
            fastapi_status = "未知"
            fastapi_pid = None
            if dbq:
                fastapi_status = "运行中" if getattr(dbq, 'is_fastapi_running', False) else "未启动"
                proc = getattr(dbq, 'fastapi_process', None)
                if proc and proc.is_alive():
                    fastapi_pid = proc.pid

            mem_mb = None
            try:
                import psutil
                p = psutil.Process()
                mem_mb = p.memory_info().rss / 1024 / 1024
            except Exception:
                pass

            heartbeat_info = {
                "fastapi_status": fastapi_status,
                "fastapi_pid": fastapi_pid,
                "current_tab": self.tab_widget.tabText(self.tab_widget.currentIndex()) if hasattr(self, 'tab_widget') else "N/A",
                "memory_mb": round(mem_mb, 2) if mem_mb is not None else None,
            }
            logger.info("[心跳] 程序运行正常 - %s", heartbeat_info)
        except Exception as e:
            logger.warning("[心跳] 记录状态失败: %s", e)

    def _load_shared_config(self):
        """加载共享配置，供所有标签页使用"""
        config = {}
        db_query_config_file = APP_DIR / "db_query_config.json"
        
        try:
            if db_query_config_file.exists():
                with open(db_query_config_file, 'r', encoding='utf-8') as f:
                    db_config = json.load(f)
                
                # 提取产线映射，兼容旧版 production_lines 和新版 line_to_sub_table_mapping
                line_mapping = {}

                raw_mapping = db_config.get("line_to_sub_table_mapping", {})
                if isinstance(raw_mapping, dict):
                    for friendly_name, db_table in raw_mapping.items():
                        if db_table and isinstance(db_table, str) and db_table.strip():
                            line_mapping[friendly_name] = db_table

                if not line_mapping:
                    production_lines = db_config.get("production_lines", {})
                    if isinstance(production_lines, dict):
                        for line_name, line_data in production_lines.items():
                            if isinstance(line_data, dict):
                                friendly_name = line_data.get("friendly_name", line_name)
                                db_table = line_data.get("db_table", "")
                                if db_table:
                                    line_mapping[friendly_name] = db_table

                if not line_mapping:
                    tables = db_config.get("tables", [])
                    for table in tables:
                        sub_table = table.get("sub_table")
                        if sub_table and sub_table not in line_mapping.values():
                            line_mapping[f"{sub_table.upper()}#"] = sub_table

                    merged_tables = db_config.get("merged_tables", [])
                    for merged_table in merged_tables:
                        merged_name = merged_table.get("name")
                        if merged_name and merged_name not in line_mapping.values():
                            line_mapping[f"{merged_name.upper()}#"] = merged_name
                
                config['line_mapping'] = line_mapping
                
                # 提取API服务器配置
                api_config = db_config.get("api_server", {})
                if api_config:
                    ip = api_config.get("ip", "127.0.0.1")
                    if ip in {"0.0.0.0", "::", "::0"}:
                        ip = "127.0.0.1"
                    config['api_server_config'] = {
                        "ip": ip,
                        "port": api_config.get("port", 8000)
                    }
                else:
                    config['api_server_config'] = {"ip": "127.0.0.1", "port": 8000}
                
                config['db_config'] = db_config
        except Exception as e:
            logger.warning(f"加载共享配置失败: {e}")
            config['api_server_config'] = {"ip": "127.0.0.1", "port": 8000}
            config['line_mapping'] = {}
        
        # 加载报表配置
        report_config_file = APP_DIR / "report_config.json"
        try:
            if report_config_file.exists():
                with open(report_config_file, 'r', encoding='utf-8') as f:
                    config['report_config'] = json.load(f)
        except Exception as e:
            logger.warning(f"加载报表配置失败: {e}")
        
        return config
    
    def refresh_config_cache(self):
        """刷新共享配置缓存"""
        self._shared_config = self._load_shared_config()
        # 更新各个标签页的共享配置引用
        if hasattr(self.report_config_tab, '_shared_config'):
            self.report_config_tab._shared_config = self._shared_config
        if hasattr(self.threshold_config_tab, '_shared_config'):
            self.threshold_config_tab._shared_config = self._shared_config
        if hasattr(self.data_config_tab, '_shared_config'):
            self.data_config_tab._shared_config = self._shared_config
    
    def _on_tab_changed(self, index):
        """处理标签页切换事件，实现懒加载"""
        tab_widget = self.tab_widget.widget(index)
        if tab_widget and hasattr(tab_widget, '_initialized') and not tab_widget._initialized:
            # 延迟初始化未初始化的标签页
            if hasattr(tab_widget, 'initialize'):
                tab_widget.initialize()
            tab_widget._initialized = True

        # 设置系统托盘与图标
    def create_fastapi_icon(self, size: int = 64):
        """使用 QPainter 绘制一个带字母 F 的 FastAPI 风格图标"""
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        bg_color = QColor(30, 136, 229)  # FastAPI 风格的蓝色调
        painter.setBrush(QBrush(bg_color))
        painter.setPen(Qt.GlobalColor.transparent)
        painter.drawRoundedRect(4, 8, size - 8, size - 16, 8, 8)

        # 绘制白色的 F 字母（简洁图形）
        painter.setPen(QColor(255, 255, 255))
        painter.setBrush(QBrush(QColor(255, 255, 255)))
        # 左竖
        painter.drawRect(int(size*0.28), int(size*0.25), int(size*0.08), int(size*0.5))
        # 上横
        painter.drawRect(int(size*0.28), int(size*0.22), int(size*0.36), int(size*0.08))
        # 中横
        painter.drawRect(int(size*0.28), int(size*0.42), int(size*0.3), int(size*0.08))

        painter.end()
        return QIcon(pixmap)

    def _setup_system_tray(self):
        """初始化系统托盘图标与菜单"""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.info("系统托盘不可用，跳过托盘初始化")
            return

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(self.fastapi_icon)
        self.tray_icon.setToolTip("FastAPI 配置工具 - 后台运行")

        tray_menu = QMenu(self)

        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.show_and_activate)
        tray_menu.addAction(show_action)

        tray_menu.addSeparator()

        self.tray_start_action = QAction("启动 FastAPI", self)
        self.tray_start_action.triggered.connect(self._start_fastapi_from_tray)
        tray_menu.addAction(self.tray_start_action)

        self.tray_stop_action = QAction("停止 FastAPI", self)
        self.tray_stop_action.triggered.connect(self._stop_fastapi_from_tray)
        self.tray_stop_action.setEnabled(False)
        tray_menu.addAction(self.tray_stop_action)

        tray_menu.addSeparator()

        quit_action = QAction("退出程序", self)
        quit_action.triggered.connect(self._quit_application)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()
        app = QApplication.instance()
        if app:
            app.setQuitOnLastWindowClosed(False)
        # 将当前服务状态同步到托盘菜单
        try:
            self.update_tray_service_status(getattr(self.db_query_tab, 'is_fastapi_running', False))
        except Exception:
            pass

    def _on_tray_activated(self, reason):
        """托盘被激活（点击/双击）"""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show_and_activate()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_and_activate()

    def show_and_activate(self):
        """显示并激活主窗口"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _hide_to_tray(self, show_message: bool = True):
        """Hide the main window while keeping the tray application alive."""
        if hasattr(self, 'tray_icon') and self.tray_icon:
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

    def _start_fastapi_from_tray(self):
        """从托盘菜单启动 FastAPI"""
        try:
            if hasattr(self, 'db_query_tab'):
                self.db_query_tab.run_fastapi_server()
        except Exception as e:
            logger.exception("托盘启动FastAPI失败: %s", e)

    def _stop_fastapi_from_tray(self):
        """从托盘菜单停止 FastAPI"""
        try:
            if hasattr(self, 'db_query_tab'):
                self.db_query_tab.stop_fastapi_server()
        except Exception as e:
            logger.exception("托盘停止FastAPI失败: %s", e)

    def update_tray_service_status(self, is_running: bool, status_text: str = None):
        """根据服务状态更新托盘菜单和提示"""
        try:
            if hasattr(self, 'tray_start_action') and hasattr(self, 'tray_stop_action'):
                self.tray_start_action.setEnabled(not is_running)
                self.tray_stop_action.setEnabled(is_running)
            if hasattr(self, 'tray_icon') and self.tray_icon:
                tip_status = status_text or ("运行中" if is_running else "未启动")
                tip = f"FastAPI 配置工具 - {tip_status}"
                self.tray_icon.setToolTip(tip)
                # 仅在状态变化时给出通知
                # self.tray_icon.showMessage("服务状态", tip)
        except Exception:
            pass

    def _quit_application(self):
        """退出应用并隐藏托盘图标"""
        logger.info("用户主动退出应用程序")
        try:
            self._force_quit = True
            if hasattr(self, 'db_query_tab') and self.db_query_tab:
                self.db_query_tab.stop_fastapi_thread()
            if hasattr(self, 'tray_icon') and self.tray_icon:
                self.tray_icon.hide()
        except Exception as e:
            logger.exception("退出应用程序时发生异常: %s", e)
        finally:
            self.close()
            QApplication.instance().quit()

    def closeEvent(self, event):
        """Keep the GUI resident in the tray unless we are explicitly quitting."""
        if self._force_quit:
            if hasattr(self, 'tray_icon') and self.tray_icon:
                self.tray_icon.hide()
            logger.info("应用程序关闭事件已接受（强制退出）")
            event.accept()
            return
        if self._hide_to_tray(show_message=True):
            logger.info("应用程序最小化到系统托盘")
            event.ignore()
            return

        logger.info("应用程序关闭事件已接受，正在停止FastAPI服务...")
        if hasattr(self, 'db_query_tab') and self.db_query_tab:
            self.db_query_tab.stop_fastapi_thread()
        event.accept()


def main():
    """主函数 - 统一配置工具"""
    multiprocessing.freeze_support()
    logger.info("程序入口启动")
    if not ensure_single_instance(
        "Local\\ModbusProject.FastapiGui.SingleInstance",
        "FastAPI 配置工具",
    ):
        logger.warning("检测到程序已运行，本次启动被阻止（单实例限制）")
        return 1

    exit_code = 0
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)

        window = UnifiedConfigTool()
        window.show()
        exit_code = app.exec()
    except Exception as e:
        logger.critical("主程序异常退出: %s\n%s", e, traceback.format_exc())
        exit_code = 1
    finally:
        logger.info("应用程序退出，退出码: %s", exit_code)
        _release_single_instance()
    return exit_code


def main_report_config():
    """报表配置工具独立启动入口（原 report_config_tool_app.py）"""
    from report_config_tool import main as _report_main
    _report_main()


def main_db_query_config():
    """数据库查询配置工具独立启动入口（原 db_query_config_tool.py）"""
    app = QApplication(sys.argv)
    window = DBQueryConfigTool()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    multiprocessing.freeze_support()
    sys.exit(main())
