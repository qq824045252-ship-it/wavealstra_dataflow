# dual_gui.py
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
import csv
import difflib
from collections import deque
from datetime import datetime
import time
from pathlib import Path

try:
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler
    WATCHDOG_AVAILABLE = True
except ImportError:
    WATCHDOG_AVAILABLE = False


def get_app_dir():
    """获取应用程序所在目录（兼容脚本和exe）"""
    if getattr(sys, "frozen", False):
        # 打包后的exe
        return Path(sys.executable).parent
    else:
        # 开发环境
        return Path(__file__).parent


def get_data_dir():
    """获取数据文件目录（兼容脚本和exe）"""
    if getattr(sys, "frozen", False):
        # 打包后的exe，数据文件在 _internal/analog_data 目录
        app_dir = get_app_dir()
        data_dir = app_dir / "_internal" / "analog_data"
        if data_dir.exists():
            return data_dir
        # 如果不存在，则尝试 analog_data 目录
        data_dir = app_dir / "analog_data"
        if data_dir.exists():
            return data_dir
        return app_dir
    else:
        # 开发环境
        return Path(__file__).parent


def get_config_path(filename: str = "modbus_config.json") -> Path:
    """获取配置文件路径，优先从exe同级目录读取"""
    if getattr(sys, "frozen", False):
        # 打包后的exe，优先从exe同级目录读取
        app_dir = get_app_dir()
        config_path = app_dir / filename
        if config_path.exists():
            return config_path
        # 如果不存在，回退到数据目录
        return get_data_dir() / filename
    else:
        # 开发环境，直接从当前目录读取
        return Path(__file__).parent / filename


from typing import Dict, List, Optional, Any

from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QSpinBox,
    QComboBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QDoubleSpinBox,
    QHeaderView,
    QMessageBox,
    QSplitter,
    QFormLayout,
    QDialog,
    QDialogButtonBox,
    QCheckBox,
    QFileDialog,
    QTextBrowser,
    QSystemTrayIcon,
    QMenu,
    QSizePolicy,
)
from PyQt6.QtCore import (
    Qt,
    QTimer,
    pyqtSignal,
    QThread,
    QObject,
    QPropertyAnimation,
    QEasingCurve,
    QPoint,
    QPointF,
)
from PyQt6.QtGui import QFont, QColor, QAction, QIcon, QPixmap, QPainter, QBrush, QPen

# pymodbus 导入
try:
    from pymodbus.datastore import (
        ModbusDeviceContext,
        ModbusSequentialDataBlock,
        ModbusServerContext,
    )
    from pymodbus.server import StartAsyncTcpServer
    from pymodbus import ModbusDeviceIdentification

    try:
        from pymodbus import __version__ as pymodbus_version
    except ImportError:
        pymodbus_version = "2.0.0"
    PYMODBUS_AVAILABLE = True
except ImportError as e:
    print(f"警告: pymodbus 导入失败: {e}")
    # 创建空的占位符，因为类初始化时还会检查
    ModbusDeviceContext = None
    ModbusSequentialDataBlock = None
    ModbusServerContext = None
    StartAsyncTcpServer = None
    ModbusDeviceIdentification = None
    pymodbus_version = "unknown"
    PYMODBUS_AVAILABLE = False


from models import DataType, UpdateMode, RegisterConfig, ProductionLine


# ========================
# Toast 通知控件
# ========================
class ToastNotification(QWidget):
    """右下角非阻塞 Toast 通知"""

    closed = pyqtSignal()

    def __init__(
        self, parent, message: str, severity: str = "INFO", duration: int = 4000
    ):
        super().__init__(parent)
        self.duration = duration
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # 颜色配置
        colors = {
            "ERROR": ("#e53935", "#ffebee", "❌"),
            "WARNING": ("#ff9800", "#fff3e0", "⚠️"),
            "CRITICAL": ("#b71c1c", "#ffcdd2", "🔴"),
            "INFO": ("#1976d2", "#e3f2fd", "ℹ️"),
        }
        text_color, bg_color, icon = colors.get(severity, colors["INFO"])

        # 布局
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 内容容器
        container = QWidget()
        container.setStyleSheet(f"""
            QWidget {{
                background-color: {bg_color};
                border: 2px solid {text_color};
                border-radius: 8px;
            }}
        """)
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(12, 10, 12, 10)

        # 图标和消息
        label = QLabel(f"{icon} {message}")
        label.setStyleSheet(
            f"color: {text_color}; font-weight: bold; font-size: 12px; background: transparent; border: none;"
        )
        label.setWordWrap(True)
        label.setMaximumWidth(350)
        container_layout.addWidget(label)

        # 关闭按钮
        close_btn = QPushButton("×")
        close_btn.setFixedSize(20, 20)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: none;
                color: {text_color};
                font-size: 16px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: rgba(0,0,0,0.1);
                border-radius: 10px;
            }}
        """)
        close_btn.clicked.connect(self.close_toast)
        container_layout.addWidget(close_btn)

        layout.addWidget(container)
        self.adjustSize()

        # 自动关闭定时器
        self.close_timer = QTimer(self)
        self.close_timer.setSingleShot(True)
        self.close_timer.timeout.connect(self.close_toast)

    def show_toast(self):
        self.show()
        self.close_timer.start(self.duration)

    def close_toast(self):
        self.close_timer.stop()
        self.closed.emit()
        self.close()
        self.deleteLater()


class ToastManager:
    """管理多个 Toast 通知的堆叠显示"""

    MAX_TOASTS = 10  # Fix 19: 限制最大同时显示的 Toast 数量

    def __init__(self, parent_window):
        self.parent = parent_window
        self.toasts: List[ToastNotification] = []
        self.spacing = 10
        self.margin = 20

    def show_toast(self, message: str, severity: str = "INFO", duration: int = 4000):
        # Fix 19: 超过最大数量时移除最旧的 toast
        while len(self.toasts) >= self.MAX_TOASTS:
            oldest = self.toasts[0]
            oldest.close_toast()
            if oldest in self.toasts:
                self.toasts.remove(oldest)
        toast = ToastNotification(self.parent, message, severity, duration)
        toast.closed.connect(lambda: self._on_toast_closed(toast))
        self.toasts.append(toast)
        self._reposition_toasts()
        toast.show_toast()

    def _on_toast_closed(self, toast: ToastNotification):
        if toast in self.toasts:
            self.toasts.remove(toast)
        self._reposition_toasts()

    def _reposition_toasts(self):
        """重新计算所有 Toast 的位置"""
        if not self.parent:
            return
        parent_rect = self.parent.geometry()
        y_offset = self.margin

        for toast in self.toasts:
            toast.adjustSize()
            x = parent_rect.right() - toast.width() - self.margin
            y = parent_rect.bottom() - toast.height() - y_offset
            toast.move(x, y)
            y_offset += toast.height() + self.spacing


# ========================
# 开关控件
# ========================
class SwitchButton(QWidget):
    """自定义滑动开关控件"""

    toggled = pyqtSignal(bool)

    def __init__(self, parent=None, checked=False):
        super().__init__(parent)
        self._checked = checked
        self._track_radius = 10
        self._thumb_radius = 8
        self.setFixedSize(44, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self):
        return self._checked

    def setChecked(self, checked):
        if self._checked != checked:
            self._checked = checked
            self.toggled.emit(checked)
            self.update()

    def mousePressEvent(self, event):
        self.setChecked(not self._checked)

    def paintEvent(self, event):
        from PyQt6.QtGui import QPainter, QColor, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 绘制轨道
        track_width = self.width()
        track_height = self._track_radius * 2
        track_y = (self.height() - track_height) // 2

        if self._checked:
            track_color = QColor("#4CAF50")  # 绿色
            thumb_color = QColor("#FFFFFF")
        else:
            track_color = QColor("#CCCCCC")  # 灰色
            thumb_color = QColor("#FFFFFF")

        # 绘制轨道背景
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(
            0,
            track_y,
            track_width,
            track_height,
            self._track_radius,
            self._track_radius,
        )

        # 绘制滑块
        if self._checked:
            thumb_x = track_width - self._thumb_radius * 2 - 3
        else:
            thumb_x = 3
        thumb_y = (self.height() - self._thumb_radius * 2) // 2

        painter.setBrush(thumb_color)
        painter.setPen(QPen(QColor("#AAAAAA"), 1))
        painter.drawEllipse(
            thumb_x, thumb_y, self._thumb_radius * 2, self._thumb_radius * 2
        )


# ========================
# 信号类用于线程间通信
# ========================
class ServerSignals(QObject):
    log_message = pyqtSignal(str)
    server_status = pyqtSignal(str, bool)  # line_name, is_running
    disable_line = pyqtSignal(str, str)  # line_name, reason
    config_file_changed = pyqtSignal()  # 配置文件变化信号
    register_updated = pyqtSignal(str, str)  # key, value_str


# ========================
# Modbus服务器核心类 (继承自 modbus_simulator_core)
# ========================
from modbus_simulator_core import ModbusSimulatorCore as _CoreSimulator


class ModbusSimulatorCore(_CoreSimulator):
    """GUI 特化版本，继承核心引擎所有逻辑，仅添加 GUI 信号和日志"""

    def __init__(self, config_path: str = "modbus_config.json"):
        super().__init__(config_path)
        self.signals = ServerSignals()
        self.on_register_updated = lambda key, is_initial: self.signals.register_updated.emit(
            key, str(self.register_states.get(key, ""))
        )

    # Fix 4: 使用核心类的生命周期钩子，不再重写 start_all_servers
    def _on_starting(self):
        """Hook: 服务器启动前"""
        self.signals.log_message.emit("正在启动服务器...")

    def _on_started(self):
        """Hook: 配置加载完成，服务器即将运行"""
        production_lines = self.production_lines
        self.signals.log_message.emit(f"✅ 配置已加载，共 {len(production_lines)} 条产线")
        for name in production_lines:
            line = production_lines[name]
            self.signals.server_status.emit(name, True)
            self.signals.log_message.emit(f"🟢 启动 Modbus 服务器: {name} - {line.ip}:{line.port}")

    def _on_no_servers(self):
        """Hook: 无启用的产线"""
        self.signals.log_message.emit("⚠️ 没有启用的产线")

    def _on_stopped(self):
        """Hook: 所有服务器已停止"""
        pass

    def setup_logging(self):
        """设置日志处理器，将日志信号发送到GUI"""
        # Bug K: 先清空旧 handler，防止重复添加导致日志重复和内存泄漏
        self.logger.handlers.clear()

        # Bug 18: 保存原始 sys.stderr 以便退出时恢复
        if not hasattr(sys, '_original_stderr'):
            sys._original_stderr = sys.stderr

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

        sys.stderr = StderrToLogger(self.logger, self.current_line_ctx)

# ========================
# 配置对话框
# ========================
class RegisterConfigDialog(QDialog):
    def __init__(self, parent=None, config: RegisterConfig = None):
        super().__init__(parent)
        self.config = config or RegisterConfig("新寄存器", 40001, DataType.INT16)
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("寄存器配置")
        self.setModal(True)
        self.resize(500, 450)
        layout = QFormLayout()
        self.name_edit = QLineEdit(self.config.name)
        layout.addRow("寄存器名称:", self.name_edit)
        address_layout = QHBoxLayout()
        self.address_spin = QSpinBox()
        self.address_spin.setRange(0, 65535)
        self.address_spin.setValue(self.config.address)
        address_layout.addWidget(self.address_spin)
        address_label = QLabel("(Holding Register建议使用40001-49999)")
        address_label.setStyleSheet("color: gray; font-size: 10px;")
        address_layout.addWidget(address_label)
        layout.addRow("Modbus地址:", address_layout)
        self.type_combo = QComboBox()
        for data_type in DataType:
            self.type_combo.addItem(data_type.value, data_type)
        self.type_combo.setCurrentText(self.config.data_type.value)
        self.type_combo.currentTextChanged.connect(self.on_type_changed)
        layout.addRow("数据类型:", self.type_combo)
        self.length_spin = QSpinBox()
        self.length_spin.setRange(1, 100)
        self.length_spin.setValue(self.config.length)
        layout.addRow("长度:", self.length_spin)
        self.min_spin = QDoubleSpinBox()
        self.min_spin.setRange(-999999, 999999)
        self.min_spin.setValue(self.config.min_value)
        layout.addRow("最小值:", self.min_spin)
        self.max_spin = QDoubleSpinBox()
        self.max_spin.setRange(-999999, 999999)
        self.max_spin.setValue(self.config.max_value)
        layout.addRow("最大值:", self.max_spin)
        self.initial_edit = QLineEdit(self.config.initial_value)
        layout.addRow("初始值:", self.initial_edit)
        self.update_mode_combo = QComboBox()
        for update_mode in UpdateMode:
            self.update_mode_combo.addItem(update_mode.value, update_mode)
        self.update_mode_combo.setCurrentText(self.config.update_mode.value)
        self.update_mode_combo.currentTextChanged.connect(self.on_update_mode_changed)
        layout.addRow("更新模式:", self.update_mode_combo)
        self.scenario_steps_label = QLabel("场景步骤 (每行一个值):")
        self.scenario_steps_edit = QTextEdit()
        self.scenario_steps_edit.setMaximumHeight(80)
        steps_text = "\n".join(self.config.scenario_steps or [])
        self.scenario_steps_edit.setText(steps_text)
        layout.addRow(self.scenario_steps_label, self.scenario_steps_edit)

        # 自定义刷新时间选项
        self.custom_refresh_check = QCheckBox()
        self.custom_refresh_check.setText("自定义刷新时间")
        self.custom_refresh_check.setChecked(self.config.refresh_rate is not None)
        self.custom_refresh_check.toggled.connect(self.on_custom_refresh_toggled)
        layout.addRow("", self.custom_refresh_check)

        self.refresh_rate_spin = QDoubleSpinBox()
        self.refresh_rate_spin.setRange(0.1, 9999.99)
        self.refresh_rate_spin.setValue(
            self.config.refresh_rate if self.config.refresh_rate is not None else 1.0
        )
        self.refresh_rate_spin.setSuffix(" 秒")
        self.refresh_rate_spin.setSingleStep(0.1)
        self.refresh_rate_spin.setEnabled(self.config.refresh_rate is not None)
        layout.addRow("刷新时间:", self.refresh_rate_spin)
        self.string_options_label = QLabel("字符串选项 (每行一个):")
        self.string_options_edit = QTextEdit()
        self.string_options_edit.setMaximumHeight(80)
        options_text = "\n".join(self.config.string_options)
        self.string_options_edit.setText(options_text)
        layout.addRow(self.string_options_label, self.string_options_edit)
        self.desc_edit = QLineEdit(self.config.description)
        layout.addRow("描述:", self.desc_edit)
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)
        self.setLayout(layout)
        self.on_type_changed(self.type_combo.currentText())
        self.on_update_mode_changed(self.update_mode_combo.currentText())

    def on_type_changed(self, data_type_str):
        is_string = "字符串" in data_type_str
        is_bool = "布尔" in data_type_str
        self.length_spin.setEnabled(is_string)
        self.min_spin.setEnabled(not (is_string or is_bool))
        self.max_spin.setEnabled(not (is_string or is_bool))
        self.string_options_label.setVisible(is_string)
        self.string_options_edit.setVisible(is_string)

    def on_update_mode_changed(self, mode_str):
        is_scenario = mode_str == UpdateMode.SCENARIO.value
        self.scenario_steps_label.setVisible(is_scenario)
        self.scenario_steps_edit.setVisible(is_scenario)

    def on_custom_refresh_toggled(self, checked):
        self.refresh_rate_spin.setEnabled(checked)

    def get_config(self):
        string_options = []
        text = self.string_options_edit.toPlainText().strip()
        if text:
            string_options = [line.strip() for line in text.split("\n") if line.strip()]

        scenario_steps = []
        steps_text = self.scenario_steps_edit.toPlainText().strip()
        if steps_text:
            scenario_steps = [line.strip() for line in steps_text.split("\n") if line.strip()]

        refresh_rate = (
            self.refresh_rate_spin.value()
            if self.custom_refresh_check.isChecked()
            else None
        )

        return RegisterConfig(
            name=self.name_edit.text().strip(),
            address=self.address_spin.value(),
            data_type=self.type_combo.currentData(),
            length=self.length_spin.value(),
            min_value=self.min_spin.value(),
            max_value=self.max_spin.value(),
            initial_value=self.initial_edit.text(),
            description=self.desc_edit.text(),
            string_options=string_options,
            scenario_steps=scenario_steps,
            update_mode=self.update_mode_combo.currentData(),
            refresh_rate=refresh_rate,
        )


class ProductionLineDialog(QDialog):
    def __init__(self, parent=None, line: ProductionLine = None):
        super().__init__(parent)
        self.line = line or ProductionLine("", "127.0.0.1", 5020)
        self.parent_window = parent
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("产线配置")
        self.setModal(True)
        self.resize(400, 300)
        layout = QFormLayout()
        self.name_edit = QLineEdit(self.line.name)
        layout.addRow("产线名称:", self.name_edit)
        self.ip_edit = QLineEdit(self.line.ip)
        layout.addRow("IP地址:", self.ip_edit)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(self.line.port)
        layout.addRow("端口:", self.port_spin)
        self.slave_spin = QSpinBox()
        self.slave_spin.setRange(1, 247)
        self.slave_spin.setValue(self.line.slave_id)
        layout.addRow("从站ID:", self.slave_spin)
        self.refresh_rate_spin = QDoubleSpinBox()
        self.refresh_rate_spin.setRange(0.1, 9999.99)
        self.refresh_rate_spin.setValue(self.line.refresh_rate)
        self.refresh_rate_spin.setSuffix(" 秒")
        self.refresh_rate_spin.setSingleStep(0.1)
        layout.addRow("数据刷新率:", self.refresh_rate_spin)
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.validate_and_accept)
        button_box.rejected.connect(self.reject)
        layout.addRow(button_box)
        self.setLayout(layout)

    def validate_and_accept(self):
        """验证输入后再接受"""
        ip = self.ip_edit.text().strip()
        if self.parent_window and hasattr(self.parent_window, "is_valid_ip"):
            if not self.parent_window.is_valid_ip(ip):
                QMessageBox.warning(
                    self, "警告", "IP 地址格式无效，请输入有效的 IPv4 地址"
                )
                return
        self.accept()

    def get_line(self):
        return ProductionLine(
            name=self.name_edit.text().strip(),
            ip=self.ip_edit.text(),
            port=self.port_spin.value(),
            slave_id=self.slave_spin.value(),
            refresh_rate=self.refresh_rate_spin.value(),
            registers=self.line.registers,  # 保留原有的寄存器列表
        )


# ========================
# 服务器控制线程
# ========================
class ServerThread(QThread):
    def __init__(self, core: ModbusSimulatorCore):
        super().__init__()
        self.core = core
        self.loop = None

    def run(self):
        self.loop = None
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)

            # 设置日志处理器
            self.core.setup_logging()

            # 运行服务器
            self.loop.run_until_complete(self.core.start_all_servers())

            # 如果服务器正在运行且有服务器任务，等待停止信号
            if self.core.running and self.core.servers:
                # 创建一个监控任务，当所有服务器任务都结束时自动停止事件循环
                async def monitor_servers():
                    while self.core.running and self.core.servers:
                        # 检查是否所有任务都已完成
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

        except Exception as e:
            import traceback

            # Fix: 区分启动阶段异常和停止阶段异常，避免正常停止时显示"启动失败"
            if isinstance(e, RuntimeError) and "Event loop stopped" in str(e):
                # 这是 loop.stop() 导致的正常停止异常，忽略
                pass
            else:
                error_msg = f"ServerThread 异常: {e}\n{traceback.format_exc()}"
                print(error_msg)
                try:
                    self.core.signals.log_message.emit(f"❌ 线程启动失败: {e}")
                except Exception:
                    pass

        finally:
            # Bug A: 无论成功或异常，都确保清理事件循环资源
            if self.loop is not None:
                try:
                    pending = asyncio.all_tasks(loop=self.loop)
                    if pending:
                        for t in pending:
                            try:
                                t.cancel()
                            except Exception:
                                pass
                        # 等待挂起任务完成（最多 3 秒），用 wait_for 防止 gather 无限阻塞
                        try:
                            self.loop.run_until_complete(
                                asyncio.wait_for(
                                    asyncio.gather(*pending, return_exceptions=True),
                                    timeout=3
                                )
                            )
                        except asyncio.TimeoutError:
                            pass
                except Exception:
                    pass
                finally:
                    try:
                        self.loop.close()
                    except Exception:
                        pass

    def stop_server(self):
        """停止服务器"""
        if self.loop and self.core.running:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self.core.stop(), self.loop
                )
                try:
                    future.result(timeout=5)
                except asyncio.TimeoutError:
                    # Fix: _stop_servers 现在使用 server.shutdown() 优雅关闭，
                    # 超时后不再强制 loop.stop()，避免 RuntimeError。
                    # 如果仍有任务未结束，finally 块中的清理会处理。
                    try:
                        self.core.logger.warning("stop 未能在 5 秒内完成，将在线程结束时强制清理")
                    except Exception:
                        pass
                except Exception:
                    pass
            except Exception:
                pass


# ========================
# 主窗口
# ========================
class ModbusConfigGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.production_lines: Dict[str, ProductionLine] = {}
        self.current_line: Optional[str] = None
        self.server_core = None
        self.server_thread = None
        self.server_status: Dict[str, bool] = {}
        # 去重缓存：记录最近显示过的消息及时间戳，用于短时间内过滤重复错误
        self._recent_messages: Dict[str, float] = {}
        self._dedupe_window: float = 300.0  # 去重时间窗口（秒），可按需调整
        # 用于去抖自动保存提示，避免在批量自动禁用时频繁弹出 toast
        self._last_auto_save_toast: float = 0.0
        self._auto_save_toast_interval: float = 3.0  # 秒
        # 防重入保存配置机制，避免短时间内多次调用保存导致重复备份
        self._last_save_time: float = 0.0
        self._save_debounce_interval: float = 1.0  # 秒，保存操作防重入间隔
        # 通知开关（False 表示静默，不弹出 Toast/信息框）
        self.show_notifications: bool = False
        # Toast 通知管理器
        self.toast_manager = ToastManager(self)
        # 启动超时检测
        self._startup_timeout_timer: Optional[QTimer] = None
        self._server_start_time: float = 0.0
        self._last_server_message_time: float = 0.0
        self._startup_timeout_seconds: float = 10.0  # 启动超时时间（秒）
        self._expected_lines: List[str] = []  # 预期启动的产线名称列表
        # 配置文件监测
        # 寄存器批量操作剪贴板
        self._clipboard_registers: list[RegisterConfig] = []
        # Undo/Redo 操作栈
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._max_undo_depth = 50
        self._config_watcher_observer = None
        self._config_watcher_path = None
        self._config_watcher_signals = ServerSignals()
        self._config_watcher_signals.config_file_changed.connect(self._on_config_file_changed)
        self._config_watcher_last_modified = 0
        self._config_watcher_lock = threading.Lock()
        # Fix 10: 定期清理过期消息缓存，防止内存泄漏
        self._cleanup_timer = QTimer()
        self._cleanup_timer.timeout.connect(self._cleanup_recent_messages)
        self._cleanup_timer.start(60000)  # 每分钟清理一次
        self.init_ui()
        # 初始化配置文件列表
        self.refresh_config_files()

    def is_valid_ip(self, ip: str) -> bool:
        """验证 IP 地址格式"""
        pattern = r"^((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$"
        return re.match(pattern, ip) is not None

    def init_ui(self):
        self.setWindowTitle("Modbus模拟信号发生器")
        self.setGeometry(100, 100, 1400, 900)
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        # 配置文件选择
        config_file_layout = QHBoxLayout()
        config_file_layout.addWidget(QLabel("配置文件:"))
        self.config_combo = QComboBox()
        self.config_combo.setMinimumWidth(200)
        self.config_combo.currentTextChanged.connect(self.on_config_selected)
        config_file_layout.addWidget(self.config_combo)
        self.refresh_config_btn = QPushButton("刷新")
        self.refresh_config_btn.setMaximumWidth(60)
        self.refresh_config_btn.clicked.connect(self.refresh_config_files)
        config_file_layout.addWidget(self.refresh_config_btn)
        left_layout.addLayout(config_file_layout)

        # 产线配置组
        line_group = QGroupBox("产线配置")
        line_layout = QFormLayout(line_group)
        self.line_name_edit = QLineEdit()
        line_layout.addRow("产线名称:", self.line_name_edit)
        self.line_ip_edit = QLineEdit("127.0.0.1")
        line_layout.addRow("IP地址:", self.line_ip_edit)
        self.line_port_spin = QSpinBox()
        self.line_port_spin.setRange(1, 65535)
        self.line_port_spin.setValue(5020)
        line_layout.addRow("端口:", self.line_port_spin)
        self.line_slave_spin = QSpinBox()
        self.line_slave_spin.setRange(1, 247)
        self.line_slave_spin.setValue(1)
        line_layout.addRow("从站ID:", self.line_slave_spin)
        self.line_refresh_rate_spin = QDoubleSpinBox()
        self.line_refresh_rate_spin.setRange(0.1, 9999.99)
        self.line_refresh_rate_spin.setValue(1.0)
        self.line_refresh_rate_spin.setSuffix(" 秒")
        self.line_refresh_rate_spin.setSingleStep(0.1)
        line_layout.addRow("数据刷新率:", self.line_refresh_rate_spin)

        btn_layout = QHBoxLayout()
        self.add_line_btn = QPushButton("添加产线")
        self.add_line_btn.clicked.connect(self.add_production_line)
        btn_layout.addWidget(self.add_line_btn)
        self.edit_line_btn = QPushButton("编辑产线")
        self.edit_line_btn.clicked.connect(self.edit_production_line)
        btn_layout.addWidget(self.edit_line_btn)
        self.remove_line_btn = QPushButton("删除产线")
        self.remove_line_btn.clicked.connect(self.remove_production_line)
        btn_layout.addWidget(self.remove_line_btn)
        line_layout.addRow(btn_layout)
        left_layout.addWidget(line_group)

        # 服务器状态组（先创建，但稍后添加到布局中，便于将控件放在产线列表下方）
        server_group = QGroupBox("服务器控制")
        server_layout = QVBoxLayout(server_group)

        server_btn_layout = QHBoxLayout()
        self.start_server_btn = QPushButton("启动服务器")
        self.start_server_btn.clicked.connect(self.start_server)
        self.start_server_btn.setStyleSheet(
            "QPushButton { background-color: #4CAF50; color: white; font-weight: bold; }"
        )
        server_btn_layout.addWidget(self.start_server_btn)

        self.stop_server_btn = QPushButton("停止服务器")
        self.stop_server_btn.clicked.connect(self.stop_server)
        self.stop_server_btn.setStyleSheet(
            "QPushButton { background-color: #f44336; color: white; font-weight: bold; }"
        )
        self.stop_server_btn.setEnabled(False)
        server_btn_layout.addWidget(self.stop_server_btn)
        server_layout.addLayout(server_btn_layout)

        # 服务器状态显示
        self.server_status_label = QLabel("服务器状态: 未启动")
        self.server_status_label.setStyleSheet("font-weight: bold; color: #666;")
        server_layout.addWidget(self.server_status_label)

        # 产线列表
        self.lines_table = QTableWidget()
        self.lines_table.setColumnCount(7)
        self.lines_table.setHorizontalHeaderLabels(
            ["启用", "名称", "IP地址", "端口", "刷新率", "连接数", "状态"]
        )
        self.lines_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.lines_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Fixed
        )
        self.lines_table.setColumnWidth(0, 60)
        self.lines_table.clicked.connect(self.on_line_selected)
        left_layout.addWidget(QLabel("产线列表:"))
        left_layout.addWidget(self.lines_table)

        # 将服务器控制放到产线列表下方
        left_layout.addWidget(server_group)

        main_layout.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)

        # 当前产线和寄存器管理
        self.current_line_label = QLabel("当前产线: 无")
        self.current_line_label.setFont(QFont("Arial", 10, QFont.Weight.Bold))
        right_layout.addWidget(self.current_line_label)

        reg_group = QGroupBox("寄存器管理")
        reg_layout = QHBoxLayout(reg_group)
        self.add_reg_btn = QPushButton("添加寄存器")
        self.add_reg_btn.clicked.connect(self.add_register)
        reg_layout.addWidget(self.add_reg_btn)
        self.check_reg_btn = QPushButton("检查合法性")
        self.check_reg_btn.clicked.connect(self.check_registers_validity)
        reg_layout.addWidget(self.check_reg_btn)
        self.edit_reg_btn = QPushButton("编辑寄存器")
        self.edit_reg_btn.clicked.connect(self.edit_register)
        reg_layout.addWidget(self.edit_reg_btn)
        self.remove_reg_btn = QPushButton("删除寄存器")
        self.remove_reg_btn.clicked.connect(self.remove_register)
        reg_layout.addWidget(self.remove_reg_btn)
        self.export_reg_btn = QPushButton("导出CSV")
        self.export_reg_btn.clicked.connect(self.export_registers_csv)
        reg_layout.addWidget(self.export_reg_btn)
        self.copy_reg_btn = QPushButton("复制")
        self.copy_reg_btn.clicked.connect(self.copy_registers)
        reg_layout.addWidget(self.copy_reg_btn)
        self.paste_reg_btn = QPushButton("粘贴")
        self.paste_reg_btn.clicked.connect(self.paste_registers)
        reg_layout.addWidget(self.paste_reg_btn)
        self.undo_reg_btn = QPushButton("撤销")
        self.undo_reg_btn.clicked.connect(self.undo_registers)
        self.undo_reg_btn.setShortcut("Ctrl+Z")
        reg_layout.addWidget(self.undo_reg_btn)
        self.redo_reg_btn = QPushButton("重做")
        self.redo_reg_btn.clicked.connect(self.redo_registers)
        self.redo_reg_btn.setShortcut("Ctrl+Y")
        reg_layout.addWidget(self.redo_reg_btn)
        right_layout.addWidget(reg_group)

        # 寄存器搜索栏
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel("搜索:"))
        self.reg_search_edit = QLineEdit()
        self.reg_search_edit.setPlaceholderText("按名称、地址或描述过滤...")
        self.reg_search_edit.textChanged.connect(self.update_registers_table)
        search_layout.addWidget(self.reg_search_edit)
        self.reg_search_clear_btn = QPushButton("清除")
        self.reg_search_clear_btn.setFixedWidth(50)
        self.reg_search_clear_btn.clicked.connect(self.reg_search_edit.clear)
        search_layout.addWidget(self.reg_search_clear_btn)
        right_layout.addLayout(search_layout)

        # 寄存器表格
        self.registers_table = QTableWidget()
        self.registers_table.setColumnCount(9)
        self.registers_table.setHorizontalHeaderLabels(
            [
                "名称",
                "地址",
                "类型",
                "范围",
                "初始值",
                "选项",
                "更新模式",
                "刷新时间",
                "描述",
            ]
        )
        self.registers_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.registers_table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.registers_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.registers_table.itemSelectionChanged.connect(self._on_register_selection_changed)
        right_layout.addWidget(self.registers_table)

        # 配置控制
        config_layout = QHBoxLayout()
        self.new_config_btn = QPushButton("新建配置")
        self.new_config_btn.clicked.connect(self.new_config)
        config_layout.addWidget(self.new_config_btn)
        self.save_config_btn = QPushButton("保存配置")
        self.save_config_btn.clicked.connect(self.save_config_as_json)
        config_layout.addWidget(self.save_config_btn)
        # 快速保存按钮 - 直接保存到当前配置文件
        self.quick_save_btn = QPushButton("快速保存")
        self.quick_save_btn.clicked.connect(self.quick_save_config)
        self.quick_save_btn.setToolTip("直接保存到当前加载的配置文件（无需选择路径）")
        self.quick_save_btn.setEnabled(False)  # 初始禁用，加载配置后启用
        config_layout.addWidget(self.quick_save_btn)
        self.history_btn = QPushButton("历史版本")
        self.history_btn.clicked.connect(self.show_config_history_dialog)
        config_layout.addWidget(self.history_btn)
        right_layout.addLayout(config_layout)

        # 日志显示
        self.log_text = QTextBrowser()
        self.log_text.setMaximumHeight(250)
        self.log_text.setOpenExternalLinks(False)
        self.log_text.setReadOnly(True)
        right_layout.addWidget(QLabel("系统日志:"))
        right_layout.addWidget(self.log_text)

        # 使用分割器
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([450, 950])
        main_layout.addWidget(splitter)

        # 状态栏
        self.statusBar().showMessage("就绪")
        
        # watchdog 状态指示器（眼睛图标）
        self.watchdog_status_label = QLabel("👁️ 配置监测: 未启用")
        self.watchdog_status_label.setToolTip("配置文件热加载状态")
        self.watchdog_status_label.setStyleSheet("padding: 0 10px; color: #888;")
        self.statusBar().addPermanentWidget(self.watchdog_status_label)

        # 定时器
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.update_display)
        self.update_timer.start(1000)

        # 初始化系统托盘图标
        self.init_tray_icon()

        # 添加初始日志
        self.log("🚀 Modbus配置工具和服务器已启动")

    def start_server(self):
        """启动服务器"""
        # 清除消息去重缓存，确保本次启动的错误能正常显示（即使与上次错误相同）
        self._recent_messages.clear()

        if not self.production_lines:
            QMessageBox.warning(self, "警告", "请先配置和保存产线")
            return

        # 检查是否有启用的产线
        enabled_lines = [
            name for name, line in self.production_lines.items() if line.enabled
        ]
        if not enabled_lines:
            QMessageBox.warning(self, "警告", "没有启用的产线")
            return

        # 使用选中的配置文件路径，如果未选择则回退到默认
        selected_config = self.config_combo.currentData()
        if selected_config and Path(selected_config).exists():
            config_path = Path(selected_config)
            self.log(f"📄 使用配置文件: {config_path.name}")
        else:
            config_path = get_config_path("modbus_config.json")
            self.log(f"⚠️ 使用默认配置文件: {config_path.name}")

        self.server_core = ModbusSimulatorCore(config_path=str(config_path))

        # Fix: 将 GUI 当前内存中的产线配置（含 enabled 状态）注入 core，
        # 避免 core 从文件重新加载旧配置导致未保存的开关状态失效
        config_data = {
            "production_lines": {
                name: line.to_dict() for name, line in self.production_lines.items()
            }
        }
        self.server_core.load_config_from_dict(config_data)

        # Bug 19: 使用 UniqueConnection 防止重复连接
        self.server_core.signals.log_message.connect(self.on_server_log, Qt.ConnectionType.UniqueConnection)
        self.server_core.signals.server_status.connect(self.on_server_status, Qt.ConnectionType.UniqueConnection)
        self.server_core.signals.disable_line.connect(self.on_disable_line, Qt.ConnectionType.UniqueConnection)

        # 启动服务器线程
        self.server_thread = ServerThread(self.server_core)
        self.server_thread.finished.connect(self.on_server_finished)
        self.server_thread.start()

        # 更新UI状态
        self.start_server_btn.setEnabled(False)
        self.stop_server_btn.setEnabled(True)
        self.statusBar().showMessage("服务器正在启动...")

        self.log("🔄 服务器启动中...")

        # 启动超时检测定时器
        self._server_start_time = time.time()  # 记录启动时间
        self._last_server_message_time = time.time()
        self._expected_lines = enabled_lines.copy()  # 记录预期启动的产线
        self._startup_timeout_timer = QTimer()
        self._startup_timeout_timer.timeout.connect(self._check_startup_timeout)
        self._startup_timeout_timer.start(1000)  # 每秒检查一次

    def _check_startup_timeout(self):
        """检查服务器启动是否超时"""
        now = time.time()
        time_since_start = now - self._server_start_time

        # 检查预期的产线是否都已启动
        pending_lines = [
            ln for ln in self._expected_lines if not self.server_status.get(ln, False)
        ]

        # 如果所有预期产线都已启动，停止超时检测
        if not pending_lines:
            self._stop_startup_timeout_timer()
            return

        # 如果超时且仍有未启动的产线
        if time_since_start >= self._startup_timeout_seconds:
            self._stop_startup_timeout_timer()
            failed_lines = ", ".join(pending_lines)
            self.log(
                f"❌ 服务器启动超时：以下产线未能在 {self._startup_timeout_seconds} 秒内启动: {failed_lines}"
            )
            QMessageBox.warning(
                self,
                "启动超时",
                f"以下产线未能在 {int(self._startup_timeout_seconds)} 秒内启动：\n{failed_lines}\n\n可能原因：端口被占用、IP地址无效等。",
            )

    def _stop_startup_timeout_timer(self):
        """停止启动超时检测定时器"""
        if self._startup_timeout_timer:
            self._startup_timeout_timer.stop()
            self._startup_timeout_timer = None

    def stop_server(self):
        """停止服务器"""
        # 停止启动超时检测
        self._stop_startup_timeout_timer()

        if self.server_thread:
            self.server_thread.stop_server()
            # Fix 7: 缩短超时并处理事件，避免 GUI 完全卡死
            deadline = time.time() + 3.0
            while not self.server_thread.isFinished() and time.time() < deadline:
                QApplication.processEvents()
                time.sleep(0.05)
            if not self.server_thread.isFinished():
                self.log("⚠️ 停止服务器超时，后台线程仍在清理")
                self.statusBar().showMessage("服务器停止超时，正在等待后台清理")
                return

        # Fix 9: 确保线程结束后再清理
        if self.server_thread and self.server_thread.isFinished():
            self.server_core = None

        self.on_server_finished()

    def on_server_log(self, message):
        """处理服务器日志：显示带图标的摘要（WARNING/ERROR），并去重重复消息"""
        # 更新最后收到消息的时间（用于启动超时检测）
        self._last_server_message_time = time.time()

        try:
            # 生成短消息和 HTML
            dedupe_key, html, severity, short = self._format_server_message(message)

            now = time.time()
            last_shown = self._recent_messages.get(dedupe_key)
            if last_shown and (now - last_shown) < self._dedupe_window:
                return

            # 记录当前消息时间并修剪旧记录
            self._recent_messages[dedupe_key] = now
            cutoff = now - (self._dedupe_window * 2)

            # 额外检测：若短消息是绑定失败且能解析到产线名，自动禁用该产线（避免仅为日志级别错误但影响运行）
            # 同时，如果消息中没带产线名但能通过 IP 匹配到产线，则用统一格式显示禁用消息
            should_disable = False
            line_to_disable = None

            try:
                if severity == "ERROR" and (
                    "绑定失败" in short
                    or "Failed to bind" in short
                    or "bind" in short.lower()
                ):
                    # 尝试从 short 或 dedupe_key 中提取产线名
                    line_name = dedupe_key.split("|", 1)[0]

                    # 如果 dedupe_key 中的 line 是 None，尝试通过 IP:PORT 匹配
                    if not line_name or line_name == "None":
                        # 从 short 中提取 IP:PORT
                        m_addr = re.search(r"(\d{1,3}(?:\.\d{1,3}){3}):(\d+)", short)
                        if m_addr:
                            ip, port = m_addr.group(1), m_addr.group(2)
                            for pname, pline in self.production_lines.items():
                                if pline.ip == ip and str(pline.port) == str(port):
                                    line_name = pname
                                    # 重新生成带产线名的消息和 HTML
                                    short = self._format_bind_failed_message(
                                        line_name, ip, port
                                    )
                                    # 更新 html 和 dedupe_key
                                    time_str = datetime.now().strftime("%H:%M:%S")
                                    line_html = (
                                        f"<span title='产线: {line_name}' "
                                        f"style='background:#1565c0; color:white; padding:2px 6px; border-radius:6px; font-weight:bold; display:inline-flex; align-items:center;'>"
                                        f"<span style='display:inline-block;width:10px;height:10px;border-radius:50%;background:#fff;margin-right:6px;'></span>"
                                        f"🏭 {line_name}</span> "
                                    )
                                    html = (
                                        f"<div style='background:#ffebee; padding:6px; border-radius:6px; margin-bottom:6px;'>"
                                        f"<span style='color:#888;'>{time_str}</span> "
                                        f"{line_html}"
                                        f"<b style='color:#e53935;'>❌ {short}</b>"
                                        f"</div>"
                                    )
                                    dedupe_key = f"{line_name}|{short}"
                                    break

                    if line_name and line_name in self.production_lines:
                        should_disable = True
                        line_to_disable = line_name
            except Exception:
                pass

            # 执行禁用操作（如果需要）
            if should_disable and line_to_disable:
                self.on_disable_line(line_to_disable, short)

            for k, t in list(self._recent_messages.items()):
                if t < cutoff:
                    del self._recent_messages[k]

            # 显示富文本信息（带图标/颜色）
            self._append_log_html(html)

            # 对于重要错误使用 Toast 通知（非阻塞）
            if severity in ("ERROR", "CRITICAL"):
                if self.show_notifications:
                    self.toast_manager.show_toast(short, severity, duration=5000)
            elif severity == "WARNING":
                if self.show_notifications:
                    self.toast_manager.show_toast(short, severity, duration=3000)
        except Exception:
            # 出错时退回为直接显示原消息，避免丢失重要信息
            self.log(message)

    def _format_server_message(self, message: str):
        """解析服务器消息，返回 (dedupe_key, html, severity, short)"""
        # 识别级别（使用精确匹配避免误报，如 "The error rate is low" 不被误判为 ERROR）
        severity = "INFO"
        if re.search(r"\bERROR\b", message) or "❌" in message or "Failed" in message:
            severity = "ERROR"
        elif re.search(r"\bWARNING\b|\bWARN\b", message) or "⚠" in message:
            severity = "WARNING"
        elif re.search(r"\bCRITICAL\b", message):
            severity = "CRITICAL"

        # 提取产线前缀 [Name]
        m_line = re.match(r"^\s*\[(?P<line>[^\]]+)\]\s*(?P<rest>.*)", message)
        if m_line:
            line = m_line.group("line")
            rest = m_line.group("rest")
        else:
            line = None
            rest = message

        # 提取 IP:PORT
        m_addr = re.search(
            r"\('?(?P<ip>\d{1,3}(?:\.\d{1,3}){3})'?,\s*(?P<port>\d+)\)", rest
        )
        if m_addr:
            ip = m_addr.group("ip")
            port = m_addr.group("port")
            # 如果消息中未包含产线前缀，则尝试通过已知配置的产线映射 ip:port 找回产线名
            if not line:
                for pname, pline in getattr(self, "production_lines", {}).items():
                    try:
                        if pline.ip == ip and str(pline.port) == str(port):
                            line = pname
                            break
                    except Exception:
                        pass
            # 使用统一的格式化方法生成绑定失败消息
            short = self._format_bind_failed_message(line, ip, port)
        else:
            if "Failed to start server" in rest or "start server" in rest.lower():
                short = self._format_server_start_failed_message()
            else:
                # 截断长消息并清理时间戳
                rest_clean = re.sub(
                    r"^\s*\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2},\d+\s*", "", rest
                )
                short = rest_clean.strip()[:80]

        # 图标与颜色
        icons = {"ERROR": "❌", "WARNING": "⚠️", "CRITICAL": "🔴", "INFO": "ℹ️"}
        colors = {
            "ERROR": "#e53935",
            "WARNING": "#ff9800",
            "CRITICAL": "#b71c1c",
            "INFO": "#616161",
        }
        bg_colors = {
            "ERROR": "#ffebee",
            "WARNING": "#fff3e0",
            "CRITICAL": "#ffebee",
            "INFO": "#f5f5f5",
        }
        icon = icons.get(severity, "ℹ️")
        color = colors.get(severity, "#000")
        bg = bg_colors.get(severity, "#fff")

        time_str = datetime.now().strftime("%H:%M:%S")

        # 产线名称加强显示：加粗、深色背景、小图标，并增加提示与小白点以增强视觉识别
        safe_line = self._escape_html(line) if line else ""
        safe_short = self._escape_html(short)
        if line:
            line_html = (
                f"<span title='产线: {safe_line}' "
                f"style='background:#1565c0; color:white; padding:2px 6px; border-radius:6px; font-weight:bold; display:inline-flex; align-items:center;'>"
                f"<span style='display:inline-block;width:10px;height:10px;border-radius:50%;background:#fff;margin-right:6px;'></span>"
                f"🏭 {safe_line}</span> "
            )
        else:
            line_html = ""

        # 生成 HTML（无展开链接）
        html = (
            f"<div style='background:{bg}; padding:6px; border-radius:6px; margin-bottom:6px;'>"
            f"<span style='color:#888;'>{time_str}</span> "
            f"{line_html}"
            f"<b style='color:{color};'>{icon} {safe_short}</b>"
            f"</div>"
        )
        dedupe_key = f"{line}|{short}"
        return dedupe_key, html, severity, short

    def _append_log_html(self, html: str):
        """将 HTML 日志追加到日志视图并滚动到底部"""
        try:
            # QTextBrowser 支持 HTML，所以直接追加富文本
            self.log_text.append(html)
            self.log_text.verticalScrollBar().setValue(
                self.log_text.verticalScrollBar().maximum()
            )
        except Exception:
            # 回退到普通文本追加
            self.log(html)

    def on_server_status(self, line_name, is_running):
        """处理服务器状态变化"""
        if line_name == "all":
            # Bug P: 先清理旧条目，避免已删除/禁用产线的状态残留
            self.server_status.clear()
            for name, line in self.production_lines.items():
                if line.enabled:
                    self.server_status[name] = is_running
            self.update_server_status_display()
            return
        self.server_status[line_name] = is_running
        self.update_server_status_display()

    # ==================== 统一的消息格式化方法 ====================
    def _escape_html(self, text: str) -> str:
        """对文本进行 HTML 转义，兼容测试期望的十进制实体格式。"""
        import html as _html
        result = _html.escape(str(text), quote=True)
        # html.escape 对单引号可能输出 &#x27;（十六进制），统一为 &#39;（十进制）
        return result.replace("&#x27;", "&#39;")

    def _format_bind_failed_message(
        self, line_name: str = None, ip: str = None, port: str = None
    ) -> str:
        """格式化绑定失败消息"""
        if line_name and ip and port:
            return f"绑定失败 {line_name} {ip}:{port}"
        elif ip and port:
            return f"绑定失败 {ip}:{port}"
        return "绑定失败"

    def _format_line_disabled_message(self, line_name: str, reason: str) -> str:
        """格式化产线禁用的报错信息"""
        return f"⚠️ 产线 '{line_name}' 因错误已被自动禁用（未保存）: {reason}"

    def _cleanup_recent_messages(self):
        """Fix 10: 定期清理过期的消息去重缓存，防止内存泄漏"""
        now = time.time()
        cutoff = now - self._dedupe_window * 2
        self._recent_messages = {k: v for k, v in self._recent_messages.items() if v >= cutoff}

    def _format_server_start_failed_message(self) -> str:
        """格式化服务器启动失败消息"""
        return "服务器启动失败"

    def on_disable_line(self, line_name, reason):
        """当核心检测到严重错误时调用：将产线标记为禁用并更新 UI（日志由 on_server_log 统一显示）"""
        if line_name in self.production_lines:
            # 标记为禁用并刷新表格
            pline = self.production_lines[line_name]
            pline.enabled = False
            # 标注为自动禁用（运行时状态），但不立即持久化到磁盘，避免将短暂错误写入配置文件
            pline.auto_disabled = True
            self.server_status[line_name] = False
            self.update_server_status_display()
            self.update_lines_table()
            # 注意：不在此处显示日志，日志由 on_server_log 统一显示，避免重复

            # 如果服务器仍在运行，确保停止该产线的服务器任务
            # Bug 20: 检查 loop 存在且正在运行
            if (self.server_thread and self.server_thread.loop
                    and self.server_thread.loop.is_running()
                    and self.server_core and self.server_core.running):
                try:
                    asyncio.run_coroutine_threadsafe(
                        self.server_core.stop_single_server(line_name),
                        self.server_thread.loop,
                    )
                except RuntimeError as e:
                    logging.getLogger("ModbusGUI").warning(f"停止产线 {line_name} 服务器任务时出错: {e}")

            # 如果所有产线都已禁用，自动停止服务器（短延迟以避免竞态）
            QTimer.singleShot(300, lambda: self._maybe_stop_server_if_all_disabled())

    def update_server_status_display(self):
        """更新服务器状态显示"""
        running_count = sum(1 for status in self.server_status.values() if status)
        total_count = len(self.server_status)
        total_conn = sum(getattr(self, "_connection_counts", {}).values())

        if running_count == 0:
            self.server_status_label.setText(f"服务器状态: 未运行 | 连接: {total_conn}")
            self.server_status_label.setStyleSheet("font-weight: bold; color: #666;")
        elif running_count == total_count:
            self.server_status_label.setText(
                f"服务器状态: 全部运行中 ({running_count}/{total_count}) | 连接: {total_conn}"
            )
            self.server_status_label.setStyleSheet("font-weight: bold; color: #4CAF50;")
        else:
            self.server_status_label.setText(
                f"服务器状态: 部分运行 ({running_count}/{total_count}) | 连接: {total_conn}"
            )
            self.server_status_label.setStyleSheet("font-weight: bold; color: #FF9800;")
        # 同步刷新产线表格中的连接数列
        for i in range(self.lines_table.rowCount()):
            name_item = self.lines_table.item(i, 1)
            if name_item:
                name = name_item.text()
                conn_count = getattr(self, "_connection_counts", {}).get(name, 0)
                conn_item = self.lines_table.item(i, 5)
                if conn_item:
                    conn_item.setText(str(conn_count))

    def on_server_finished(self):
        """服务器线程结束"""
        # 停止启动超时检测
        self._stop_startup_timeout_timer()

        # Bug Q: 显式断开信号连接，避免旧 core 的引用导致低概率内存泄漏
        if self.server_core:
            try:
                self.server_core.signals.log_message.disconnect(self.on_server_log)
                self.server_core.signals.server_status.disconnect(self.on_server_status)
                self.server_core.signals.disable_line.disconnect(self.on_disable_line)
            except Exception:
                pass

        if self.server_thread:
            if not self.server_thread.isFinished():
                # asyncio 线程 quit() 无效，直接延长等待时间
                if not self.server_thread.wait(3000):
                    self.log("⚠️ 服务器线程未能在 3 秒内结束")
            self.server_thread = None

        self.server_core = None
        self.server_status.clear()

        self.start_server_btn.setEnabled(True)
        self.stop_server_btn.setEnabled(False)
        self.statusBar().showMessage("服务器已停止")

        self.update_server_status_display()
        self.log("⏹️ 服务器已停止")

    def add_production_line(self):
        name = self.line_name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "警告", "请输入产线名称")
            return
        if name in self.production_lines:
            QMessageBox.warning(self, "警告", "产线名称已存在")
            return
        ip = self.line_ip_edit.text().strip()
        if not self.is_valid_ip(ip):
            QMessageBox.warning(self, "警告", "IP 地址格式无效，请输入有效的 IPv4 地址")
            return
        line = ProductionLine(
            name=name,
            ip=ip,
            port=self.line_port_spin.value(),
            slave_id=self.line_slave_spin.value(),
            refresh_rate=self.line_refresh_rate_spin.value(),
        )
        self.production_lines[name] = line
        self.update_lines_table()
        self.log(f"✅ 添加产线: {name}")
        self.line_name_edit.clear()

    def edit_production_line(self):
        current_row = self.lines_table.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return
        line_name = self.lines_table.item(current_row, 1).text()
        line = self.production_lines[line_name]
        dialog = ProductionLineDialog(self, line)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                new_line = dialog.get_line()
            except ValueError as e:
                QMessageBox.warning(self, "输入错误", f"产线配置无效: {e}")
                return
            if new_line.name != line_name and new_line.name in self.production_lines:
                QMessageBox.warning(
                    self, "警告", f"产线名称 '{new_line.name}' 已存在"
                )
                return

            # Bug G: 如果名称改变且服务器正在运行，先停止旧产线的服务器
            if new_line.name != line_name:
                if (
                    self.server_thread
                    and self.server_core
                    and self.server_core.running
                    and line_name in self.server_core.servers
                ):
                    try:
                        asyncio.run_coroutine_threadsafe(
                            self.server_core.stop_single_server(line_name),
                            self.server_thread.loop,
                        )
                        self.log(f"⏹️ 已停止旧产线 '{line_name}' 的服务器")
                    except Exception as e:
                        import logging

                        logging.getLogger("ModbusGUI").warning(
                            f"编辑产线时停止旧服务器失败: {e}"
                        )
                del self.production_lines[line_name]
                if self.current_line == line_name:
                    self.current_line = new_line.name
                    self.current_line_label.setText(f"当前产线: {new_line.name}")
            self.production_lines[new_line.name] = new_line
            self.update_lines_table()
            self.log(f"🔄 更新产线: {new_line.name}")

    def remove_production_line(self):
        current_row = self.lines_table.currentRow()
        if current_row < 0:
            return
        line_name = self.lines_table.item(current_row, 1).text()
        reply = QMessageBox.question(self, "确认", f"删除产线 '{line_name}'?")
        if reply == QMessageBox.StandardButton.Yes:
            # Bug C: 如果该产线的服务器正在运行，先停止它
            if (
                self.server_thread
                and self.server_core
                and self.server_core.running
                and line_name in self.server_core.servers
            ):
                try:
                    asyncio.run_coroutine_threadsafe(
                        self.server_core.stop_single_server(line_name),
                        self.server_thread.loop,
                    )
                    self.log(f"⏹️ 已停止产线 '{line_name}' 的服务器")
                except Exception as e:
                    import logging

                    logging.getLogger("ModbusGUI").warning(
                        f"删除产线时停止服务器失败: {e}"
                    )

            del self.production_lines[line_name]
            if self.current_line == line_name:
                self.current_line = None
                self.current_line_label.setText("当前产线: 无")
                self.update_registers_table()
            # 清理服务器状态
            if line_name in self.server_status:
                del self.server_status[line_name]
                self.update_server_status_display()
            self.update_lines_table()
            self.log(f"🗑️ 删除产线: {line_name}")

    def _snapshot_registers(self) -> list[dict]:
        """快照当前产线的寄存器列表"""
        if not self.current_line:
            return []
        return [reg.to_dict() for reg in self.production_lines[self.current_line].registers]

    def _push_undo(self, action_type: str):
        """将当前状态压入 undo 栈"""
        snapshot = self._snapshot_registers()
        self._undo_stack.append({
            "type": action_type,
            "line": self.current_line,
            "before": snapshot,
        })
        if len(self._undo_stack) > self._max_undo_depth:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def copy_registers(self):
        """复制选中的寄存器到内部剪贴板"""
        if not self.current_line:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return
        selected = sorted(set(idx.row() for idx in self.registers_table.selectedIndexes()))
        if not selected:
            QMessageBox.information(self, "提示", "请先选中要复制的寄存器（支持 Ctrl/Shift 多选）")
            return
        registers = self.production_lines[self.current_line].registers
        self._clipboard_registers = []
        for row in selected:
            if 0 <= row < len(registers):
                reg = registers[row]
                self._clipboard_registers.append(
                    RegisterConfig.from_dict(reg.to_dict())
                )
        self.log(f"📋 复制了 {len(self._clipboard_registers)} 个寄存器到剪贴板")

    def undo_registers(self):
        """撤销最近一次寄存器操作"""
        if not self._undo_stack:
            QMessageBox.information(self, "提示", "没有可撤销的操作")
            return
        action = self._undo_stack.pop()
        line_name = action["line"]
        if line_name not in self.production_lines:
            QMessageBox.information(self, "提示", f"产线 '{line_name}' 已不存在，无法撤销")
            return
        # 保存当前状态到 redo 栈
        current_snapshot = self._snapshot_registers()
        self._redo_stack.append({
            "type": action["type"],
            "line": line_name,
            "after": current_snapshot,
        })
        # 恢复到 before 状态
        self.production_lines[line_name].registers = [
            RegisterConfig.from_dict(d) for d in action["before"]
        ]
        if self.current_line == line_name:
            self.update_registers_table()
        self.log(f"↩️ 撤销操作: {action['type']}")

    def redo_registers(self):
        """重做最近一次撤销的操作"""
        if not self._redo_stack:
            QMessageBox.information(self, "提示", "没有可重做的操作")
            return
        action = self._redo_stack.pop()
        line_name = action["line"]
        if line_name not in self.production_lines:
            QMessageBox.information(self, "提示", f"产线 '{line_name}' 已不存在，无法重做")
            return
        # 保存当前状态到 undo 栈
        current_snapshot = self._snapshot_registers()
        self._undo_stack.append({
            "type": action["type"],
            "line": line_name,
            "before": current_snapshot,
        })
        # 恢复到 after 状态
        self.production_lines[line_name].registers = [
            RegisterConfig.from_dict(d) for d in action["after"]
        ]
        if self.current_line == line_name:
            self.update_registers_table()
        self.log(f"↪️ 重做操作: {action['type']}")

    def paste_registers(self):
        """从内部剪贴板粘贴寄存器到当前产线"""
        if not self.current_line:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return
        if not self._clipboard_registers:
            QMessageBox.information(self, "提示", "剪贴板为空，请先复制寄存器")
            return
        self._push_undo("paste")
        line = self.production_lines[self.current_line]
        existing_names = {r.name for r in line.registers}
        pasted = 0
        for reg in self._clipboard_registers:
            new_reg = RegisterConfig.from_dict(reg.to_dict())
            # 自动重名避免冲突
            base_name = new_reg.name
            counter = 1
            while new_reg.name in existing_names:
                new_reg.name = f"{base_name}_副本{counter}"
                counter += 1
            existing_names.add(new_reg.name)
            # 地址冲突检查：如果冲突则跳过地址，由用户手动调整
            conflict = False
            for existing in line.registers:
                es, ee = existing.get_pymodbus_span()
                ns, ne = new_reg.get_pymodbus_span()
                if not (ne < es or ns > ee):
                    conflict = True
                    break
            if conflict:
                self.log(f"⚠️ 粘贴寄存器 '{new_reg.name}' 地址重叠，已跳过")
                continue
            line.registers.append(new_reg)
            pasted += 1
        self.update_registers_table()
        self.log(f"📎 粘贴了 {pasted} 个寄存器到产线 '{self.current_line}'")

    def on_line_selected(self):
        current_row = self.lines_table.currentRow()
        if current_row < 0:
            return
        name_item = self.lines_table.item(current_row, 1)
        if name_item:
            self.current_line = name_item.text()
            self.current_line_label.setText(f"当前产线: {self.current_line}")
            self.update_registers_table()

    def check_registers_validity(self):
        """检查当前产线所有寄存器的合法性，汇总报告。"""
        if not self.current_line:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return

        line = self.production_lines[self.current_line]
        registers = line.registers
        if not registers:
            QMessageBox.information(self, "检查结果", "当前产线没有寄存器。")
            return

        issues: list[str] = []

        # 1) 寄存器重名
        name_counts: dict[str, int] = {}
        for reg in registers:
            name_counts[reg.name] = name_counts.get(reg.name, 0) + 1
        duplicates = [name for name, count in name_counts.items() if count > 1]
        if duplicates:
            issues.append(f"发现重名寄存器: {', '.join(duplicates)}")

        # 2) 地址范围重叠（使用 pymodbus 内部地址，与运行时一致）
        for i, reg1 in enumerate(registers):
            for j, reg2 in enumerate(registers[i + 1 :], start=i + 1):
                s1, e1 = reg1.get_pymodbus_span()
                s2, e2 = reg2.get_pymodbus_span()
                if not (e1 < s2 or e2 < s1):
                    issues.append(
                        f"地址重叠: '{reg1.name}'({s1}-{e1}) 与 "
                        f"'{reg2.name}'({s2}-{e2})"
                    )

        # 3) 单个寄存器配置合法性
        for reg in registers:
            try:
                RegisterConfig.from_dict(reg.to_dict())
            except (ValueError, TypeError, KeyError) as e:
                issues.append(f"寄存器 '{reg.name}' 配置不合法: {e}")

        # 4) 产线级配置合法性（通过字典往返验证）
        try:
            ProductionLine.from_dict(line.to_dict())
        except (ValueError, TypeError, KeyError) as e:
            issues.append(f"产线整体配置不合法: {e}")

        if issues:
            detail = "\n".join(f"  {i + 1}. {issue}" for i, issue in enumerate(issues))
            QMessageBox.warning(
                self,
                "合法性检查未通过",
                f"发现 {len(issues)} 个问题:\n\n{detail}",
            )
            self.log(f"⚠️ {self.current_line} 寄存器合法性检查: 发现 {len(issues)} 个问题")
        else:
            QMessageBox.information(
                self,
                "合法性检查通过",
                f"产线 '{self.current_line}' 的 {len(registers)} 个寄存器全部合法。",
            )
            self.log(f"✅ {self.current_line} 寄存器合法性检查通过")

    def export_registers_csv(self):
        """导出当前产线寄存器配置为 CSV"""
        if not self.current_line:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return
        line = self.production_lines[self.current_line]
        registers = line.registers
        if not registers:
            QMessageBox.information(self, "提示", "当前产线没有寄存器。")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出寄存器配置", f"{line.name}_registers.csv", "CSV 文件 (*.csv)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["名称", "地址", "类型", "长度", "最小值", "最大值", "初始值", "更新模式", "刷新时间", "描述", "选项"])
                for reg in registers:
                    opts = ";".join(reg.string_options) if reg.string_options else ""
                    refresh = f"{reg.refresh_rate}秒" if reg.refresh_rate is not None else "全局"
                    writer.writerow([
                        reg.name, reg.address, reg.data_type.value, reg.length,
                        reg.min_value, reg.max_value, reg.initial_value,
                        reg.update_mode.value, refresh, reg.description, opts,
                    ])
            QMessageBox.information(self, "成功", f"已导出 {len(registers)} 个寄存器到:\n{file_path}")
            self.log(f"📤 导出寄存器 CSV: {file_path}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"导出失败: {e}")

    def add_register(self):
        if not self.current_line:
            QMessageBox.warning(self, "警告", "请先选择产线")
            return
        dialog = RegisterConfigDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                config = dialog.get_config()
            except ValueError as e:
                QMessageBox.warning(self, "输入错误", f"寄存器配置无效: {e}")
                return
            self._push_undo("add")
            # 检查名称冲突
            registers = self.production_lines[self.current_line].registers
            for existing_reg in registers:
                if existing_reg.name == config.name:
                    QMessageBox.warning(
                        self,
                        "警告",
                        f"寄存器名称 '{config.name}' 已存在",
                    )
                    return

            # 检查地址范围冲突（使用 pymodbus 内部地址，确保底层一致性）
            for existing_reg in registers:
                existing_start, existing_end = existing_reg.get_pymodbus_span()
                new_start, new_end = config.get_pymodbus_span()
                if not (new_end < existing_start or new_start > existing_end):
                    QMessageBox.warning(
                        self,
                        "警告",
                        f"地址范围 {new_start}-{new_end} 与寄存器 '{existing_reg.name}' 的范围 {existing_start}-{existing_end} 重叠",
                    )
                    return

            registers.append(config)
            self.update_registers_table()
            self.log(f"➕ 添加寄存器: {config.name} (地址: {config.address})")

    def edit_register(self):
        if not self.current_line:
            return
        row = self.registers_table.currentRow()
        if row < 0:
            return
        registers = self.production_lines[self.current_line].registers
        config = registers[row]
        dialog = RegisterConfigDialog(self, config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                new_config = dialog.get_config()
            except ValueError as e:
                QMessageBox.warning(self, "输入错误", f"寄存器配置无效: {e}")
                return
            self._push_undo("edit")
            # 检查名称冲突（排除自身）
            for i, existing_reg in enumerate(registers):
                if i != row and existing_reg.name == new_config.name:
                    QMessageBox.warning(
                        self,
                        "警告",
                        f"寄存器名称 '{new_config.name}' 已存在",
                    )
                    return

            # 检查地址范围冲突（排除自身，使用 pymodbus 内部地址）
            for i, existing_reg in enumerate(registers):
                if i != row:
                    existing_start, existing_end = existing_reg.get_pymodbus_span()
                    new_start, new_end = new_config.get_pymodbus_span()
                    if not (new_end < existing_start or new_start > existing_end):
                        QMessageBox.warning(
                            self,
                            "警告",
                            f"地址范围 {new_start}-{new_end} 与寄存器 '{existing_reg.name}' 的范围 {existing_start}-{existing_end} 重叠",
                        )
                        return
            registers[row] = new_config
            self.update_registers_table()
            self.log(f"🔄 更新寄存器: {new_config.name}")

    def remove_register(self):
        if not self.current_line:
            return
        row = self.registers_table.currentRow()
        if row < 0:
            return
        registers = self.production_lines[self.current_line].registers
        name = registers[row].name
        reply = QMessageBox.question(self, "确认", f"删除寄存器 '{name}'?")
        if reply == QMessageBox.StandardButton.Yes:
            self._push_undo("delete")
            del registers[row]
            self.update_registers_table()
            self.log(f"🗑️ 删除寄存器: {name}")

    def update_lines_table(self):
        self.lines_table.setRowCount(len(self.production_lines))
        for i, (name, line) in enumerate(self.production_lines.items()):
            # 启用开关 - 使用构造函数传入初始状态避免触发信号
            switch = SwitchButton(checked=line.enabled)
            switch.setProperty("line_name", name)
            switch.toggled.connect(
                lambda checked, ln=name: self.on_switch_toggled(ln, checked)
            )

            # 创建容器使开关居中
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

            # 显示客户端连接数
            conn_count = getattr(self, "_connection_counts", {}).get(name, 0)
            conn_item = QTableWidgetItem(str(conn_count))
            conn_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lines_table.setItem(i, 5, conn_item)

            # 显示服务器状态
            status = self.server_status.get(name, False)
            # 增加图标以便一目了然
            status_icon = "✅" if status else "❌"
            # 若产线被自动禁用，调整提示以便区分“已禁用（未保存）”的情况
            if not line.enabled and getattr(line, "auto_disabled", False):
                status_text = f"{status_icon} 未运行（自动禁用，未保存）"
                status_item = QTableWidgetItem(status_text)
                status_item.setForeground(Qt.GlobalColor.darkYellow)
                status_item.setToolTip("自动禁用：由运行时错误触发，未保存到配置。")
            else:
                status_text = (
                    f"{status_icon} 运行中" if status else f"{status_icon} 未运行"
                )
                status_item = QTableWidgetItem(status_text)
                status_item.setForeground(
                    Qt.GlobalColor.green if status else Qt.GlobalColor.red
                )
                status_item.setToolTip("运行中" if status else "未运行")
            self.lines_table.setItem(i, 6, status_item)

    def _maybe_stop_server_if_all_disabled(self):
        """如果所有产线均被禁用且服务器正在运行，则自动停止服务器。"""
        try:
            # 若没有配置产线则直接返回
            if not self.production_lines:
                return
            # 检查是否存在已启用的产线
            any_enabled = any(line.enabled for line in self.production_lines.values())
            if any_enabled:
                return
            # 如果服务器正在运行，记录日志并停止
            if (
                self.server_thread
                and self.server_core
                and getattr(self.server_core, "running", False)
            ):
                self.log("ℹ️ 所有产线已禁用，自动停止服务器")
                # 使用 stop_server() 以确保线程和 UI 状态正确更新
                try:
                    self.stop_server()
                except Exception:
                    pass
        except Exception:
            pass

    def on_switch_toggled(self, line_name: str, is_enabled: bool):
        """处理开关切换"""
        if line_name in self.production_lines:
            pl = self.production_lines[line_name]
            pl.enabled = is_enabled
            # 如果用户手动启用，清除自动禁用标记
            if is_enabled and getattr(pl, "auto_disabled", False):
                pl.auto_disabled = False
                self.log(f"🔄 产线 '{line_name}' 已被手动启用（清除自动禁用标记）")
            else:
                status_text = "启用" if is_enabled else "禁用"
                self.log(f"🔄 产线 '{line_name}' 已{status_text}")

            # 如果服务器正在运行，动态启停该产线
            if (
                self.server_thread
                and self.server_core
                and self.server_core.running
                and self.server_thread.loop
                and self.server_thread.loop.is_running()
            ):
                line = self.production_lines[line_name]
                import logging as _logging
                if is_enabled:
                    self.server_status[line_name] = True
                    self.update_server_status_display()
                    try:
                        asyncio.run_coroutine_threadsafe(
                            self.server_core.start_single_server(line),
                            self.server_thread.loop,
                        )
                    except Exception as e:
                        _logging.getLogger("ModbusGUI").warning(f"启动产线 {line_name} 服务器任务时出错: {e}")
                else:
                    self.server_status[line_name] = False
                    self.update_server_status_display()
                    try:
                        asyncio.run_coroutine_threadsafe(
                            self.server_core.stop_single_server(line_name),
                            self.server_thread.loop,
                        )
                    except Exception as e:
                        _logging.getLogger("ModbusGUI").warning(f"停止产线 {line_name} 服务器任务时出错: {e}")
                    # 如果该操作导致所有产线均被禁用，则自动停止服务器
                    # 使用短延迟以避免竞态条件（例如多线程中逐个停用）
                    QTimer.singleShot(
                        300, lambda: self._maybe_stop_server_if_all_disabled()
                    )

    def update_registers_table(self):
        if not self.current_line:
            self.registers_table.setRowCount(0)
            return
        registers = self.production_lines[self.current_line].registers
        # 搜索过滤
        filter_text = self.reg_search_edit.text().strip().lower() if hasattr(self, "reg_search_edit") else ""
        if filter_text:
            filtered = []
            for reg in registers:
                if (filter_text in reg.name.lower()
                    or filter_text in str(reg.address)
                    or filter_text in reg.description.lower()
                    or filter_text in reg.data_type.value.lower()):
                    filtered.append(reg)
            registers = filtered
        self.registers_table.setRowCount(len(registers))
        for i, reg in enumerate(registers):
            self.registers_table.setItem(i, 0, QTableWidgetItem(reg.name))
            self.registers_table.setItem(i, 1, QTableWidgetItem(str(reg.address)))
            self.registers_table.setItem(i, 2, QTableWidgetItem(reg.data_type.value))
            if reg.data_type == DataType.STRING:
                range_text = f"长度: {reg.length}"
            elif reg.data_type == DataType.BOOL:
                range_text = "True/False"
            else:
                range_text = f"{reg.min_value}~{reg.max_value}"
            self.registers_table.setItem(i, 3, QTableWidgetItem(range_text))
            self.registers_table.setItem(i, 4, QTableWidgetItem(reg.initial_value))
            if reg.data_type == DataType.STRING and reg.string_options:
                opts = reg.string_options
                text = ", ".join(opts) if len(opts) <= 3 else f"{len(opts)}个选项"
            else:
                text = ""
            self.registers_table.setItem(i, 5, QTableWidgetItem(text))
            mode_text = reg.update_mode.value
            if reg.update_mode == UpdateMode.SCENARIO and reg.scenario_steps:
                mode_text += f"({len(reg.scenario_steps)}步)"
            self.registers_table.setItem(i, 6, QTableWidgetItem(mode_text))
            # 显示刷新时间：None 表示使用全局刷新率
            if reg.refresh_rate is not None:
                refresh_text = f"{reg.refresh_rate}秒"
            else:
                refresh_text = "全局"
            self.registers_table.setItem(i, 7, QTableWidgetItem(refresh_text))
            self.registers_table.setItem(i, 8, QTableWidgetItem(reg.description))

    def _on_register_selection_changed(self):
        """表格选中变化时处理"""
        pass

    def update_display(self):
        self.update_lines_table()

    def log(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        self.log_text.verticalScrollBar().setValue(
            self.log_text.verticalScrollBar().maximum()
        )
        # Bug 27: 限制最大行数，防止内存泄漏
        max_lines = 10000
        doc = self.log_text.document()
        if doc.blockCount() > max_lines:
            cursor = QTextCursor(doc.firstBlock())
            cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
            cursor.removeSelectedText()
            cursor.deleteChar()

    # =============== XML 配置保存与导入 ===============
    def save_config_as_xml(self, filepath: str):
        """将当前配置保存为 XML 文件"""
        root = ET.Element("ModbusSimulatorConfig")
        root.set("version", "1.0")
        root.set("created", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

        for name, line in self.production_lines.items():
            line_elem = ET.SubElement(root, "ProductionLine")
            line_elem.set("name", name)

            ET.SubElement(line_elem, "IP").text = line.ip
            ET.SubElement(line_elem, "Port").text = str(line.port)
            ET.SubElement(line_elem, "SlaveID").text = str(line.slave_id)
            ET.SubElement(line_elem, "Enabled").text = str(line.enabled)
            ET.SubElement(line_elem, "RefreshRate").text = str(line.refresh_rate)

            regs_elem = ET.SubElement(line_elem, "Registers")
            for reg_config in line.registers:
                reg_elem = ET.SubElement(regs_elem, "Register")

                ET.SubElement(reg_elem, "Name").text = reg_config.name
                ET.SubElement(reg_elem, "Address").text = str(reg_config.address)
                ET.SubElement(reg_elem, "DataType").text = reg_config.data_type.value
                ET.SubElement(reg_elem, "Length").text = str(reg_config.length)
                ET.SubElement(reg_elem, "MinValue").text = str(reg_config.min_value)
                ET.SubElement(reg_elem, "MaxValue").text = str(reg_config.max_value)
                ET.SubElement(reg_elem, "InitialValue").text = reg_config.initial_value
                ET.SubElement(reg_elem, "Description").text = reg_config.description
                ET.SubElement(
                    reg_elem, "UpdateMode"
                ).text = reg_config.update_mode.value
                if reg_config.refresh_rate is not None:
                    ET.SubElement(reg_elem, "RefreshRate").text = str(
                        reg_config.refresh_rate
                    )
                if reg_config.string_options:
                    options_elem = ET.SubElement(reg_elem, "StringOptions")
                    for option in reg_config.string_options:
                        ET.SubElement(options_elem, "Option").text = option

        # 美化 XML
        if hasattr(ET, "indent"):
            ET.indent(root, space="  ", level=0)
        tree = ET.ElementTree(root)
        tree.write(filepath, encoding="utf-8", xml_declaration=True)

    def backup_xml_config(self, xml_path: str, max_backups: int = 10):
        """自动备份 XML 文件，并保留最近 max_backups 份"""
        xml_file = Path(xml_path)
        if not xml_file.exists():
            return

        backup_dir = xml_file.parent / "xml_backups"
        backup_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{xml_file.stem}_{timestamp}{xml_file.suffix}"
        backup_path = backup_dir / backup_name

        shutil.copy2(xml_file, backup_path)
        self.log(f"📁 XML 配置已备份: {backup_path.name}")

        # 清理旧备份
        backups = sorted(
            backup_dir.glob(f"{xml_file.stem}_*{xml_file.suffix}"),
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        for old_backup in backups[max_backups:]:
            old_backup.unlink()
            self.log(f"🗑️ 清理旧备份: {old_backup.name}")

    def new_config(self):
        """新建配置：清空当前所有产线配置"""
        # Bug B: 如果服务器正在运行，先停止
        if (
            self.server_thread
            and self.server_core
            and getattr(self.server_core, "running", False)
        ):
            reply = QMessageBox.question(
                self,
                "确认",
                "服务器正在运行，新建配置需要先停止服务器。是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self.stop_server()

        reply = QMessageBox.question(
            self,
            "确认",
            "确定要新建配置吗？这将清空所有当前的产线和寄存器配置。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.production_lines.clear()
            self.current_line = None
            self.current_line_label.setText("当前产线: 无")
            self.update_lines_table()
            self.update_registers_table()
            self.log("📋 新建配置：已清空所有配置")

    def refresh_config_files(self):
        """扫描程序所在目录的所有JSON配置文件并更新下拉框。

        如果找到至少一个文件，则会自动选择最新的文件并尝试加载它，
        这样用户无需手动从下拉列表中选择。
        """
        self.config_combo.blockSignals(True)
        self.config_combo.clear()
        self.config_combo.addItem("未选择")

        selected_path = None
        try:
            # 优先扫描exe同级目录，如果不存在则扫描数据目录
            app_dir = get_app_dir()
            if not any(app_dir.glob("*.json")):
                app_dir = get_data_dir()
            json_files = sorted(
                app_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True
            )

            for json_file in json_files:
                self.config_combo.addItem(json_file.name, str(json_file))

            if len(json_files) > 0:
                self.log(f"📂 发现 {len(json_files)} 个配置文件")
                # 自动设置第一个（最新）为选中项并记住其路径
                self.config_combo.setCurrentIndex(1)
                selected_path = self.config_combo.currentData()
            else:
                self.log("📂 未发现配置文件")
        except Exception as e:
            self.log(f"❌ 扫描配置文件失败: {e}")
        finally:
            self.config_combo.blockSignals(False)

        # 如果找到了文件，触发加载动作
        if selected_path:
            # on_config_selected 会处理运行中服务器停止的逻辑
            self.on_config_selected(self.config_combo.currentText())

    def on_config_selected(self, text):
        """当配置文件下拉框选项改变时"""
        if text == "未选择":
            return

        file_path = self.config_combo.currentData()
        if not file_path:
            return

        # 如果服务器正在运行，先停止服务器
        if self.server_thread and self.server_core and self.server_core.running:
            reply = QMessageBox.question(
                self,
                "确认",
                "加载新配置需要先停止当前运行的服务器，是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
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

            lines_data = data.get("production_lines", {})
            if not isinstance(lines_data, dict):
                raise ValueError(
                    f"配置文件中 production_lines 必须是字典（对象），当前类型: {type(lines_data).__name__}"
                )

            # Bug H: 先解析到临时字典，全部成功后再替换，避免部分加载
            temp_lines = {}
            for name, line_data in lines_data.items():
                temp_lines[name] = ProductionLine.from_dict(line_data)

            self.production_lines.clear()
            self.production_lines.update(temp_lines)

            # 清除服务器状态记录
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

            # 启动配置文件监测
            self._start_config_watcher(file_path)
            
            # 启用快速保存按钮
            self.quick_save_btn.setEnabled(True)
        except Exception as e:
            error_msg = f"加载配置失败: {e}"
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)

    def _backup_config(self, filepath: str):
        """保存前自动备份旧配置到 .backup 目录"""
        path = Path(filepath)
        if not path.exists():
            return
        backup_dir = path.parent / ".backup"
        backup_dir.mkdir(exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        backup_name = f"{timestamp}_{path.name}"
        shutil.copy2(filepath, backup_dir / backup_name)
        self._cleanup_backups(backup_dir)

    def _cleanup_backups(self, backup_dir: Path, keep: int = 20):
        """保留最近 N 个备份，删除旧的"""
        backups = sorted(backup_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in backups[keep:]:
            try:
                old.unlink()
            except Exception:
                pass

    def save_config_as_json(self):
        """保存配置为JSON文件，允许用户指定文件名和保存位置"""
        try:
            # 使用程序所在目录作为默认路径
            default_dir = str(get_app_dir())
            default_filename = (
                f"modbus_config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            )

            file_path, _ = QFileDialog.getSaveFileName(
                self,
                "保存配置",
                str(Path(default_dir) / default_filename),
                "JSON 文件 (*.json);;所有文件 (*)",
            )
            if not file_path:
                return

            # 如果存在自动禁用的产线，记录提示
            auto_disabled_lines = [
                name
                for name, line in self.production_lines.items()
                if getattr(line, "auto_disabled", False)
            ]
            if auto_disabled_lines:
                # Bug I: 修正误导性提示文案
                self.log(
                    f"⚠️ 注意：以下产线已自动禁用，禁用状态将保存到配置文件中：{', '.join(auto_disabled_lines)}"
                )

            self._backup_config(file_path)

            config_data = {
                "production_lines": {
                    name: line.to_dict() for name, line in self.production_lines.items()
                },
                "backup_info": {
                    "last_backup": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "config_version": "1.0",
                },
            }

            # 保存JSON到指定路径
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(config_data, f, ensure_ascii=False, indent=2)

            self.log(f"✅ 配置已保存到: {file_path}")
            if self.show_notifications:
                QMessageBox.information(self, "成功", f"配置已保存到:\n{file_path}")

            # 刷新配置文件列表
            self.refresh_config_files()
            # 选中新保存的文件
            file_name = Path(file_path).name
            index = self.config_combo.findText(file_name)
            if index >= 0:
                self.config_combo.setCurrentIndex(index)
                # 更新时间戳以避免 watchdog 误触发重载
                with self._config_watcher_lock:
                    self._config_watcher_last_modified = time.time()

        except Exception as e:
            error_msg = f"保存配置失败: {e}"
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)

    def quick_save_config(self):
        """快速保存配置到当前加载的配置文件（无需选择路径）"""
        if not self._config_watcher_path or not os.path.exists(self._config_watcher_path):
            QMessageBox.warning(self, "提示", "请先加载一个配置文件，或使用\"保存配置\"另存为新文件")
            return
        
        try:
            # 如果存在自动禁用的产线，记录提示
            auto_disabled_lines = [
                name
                for name, line in self.production_lines.items()
                if getattr(line, "auto_disabled", False)
            ]
            if auto_disabled_lines:
                # Bug I: 修正误导性提示文案
                self.log(
                    f"⚠️ 注意：以下产线已自动禁用，禁用状态将保存到配置文件中：{', '.join(auto_disabled_lines)}"
                )

            self._backup_config(self._config_watcher_path)

            config_data = {
                "production_lines": {
                    name: line.to_dict() for name, line in self.production_lines.items()
                },
                "backup_info": {
                    "last_backup": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "config_version": "1.0",
                },
            }

            # 更新时间戳以避免 watchdog 误触发重载
            with self._config_watcher_lock:
                self._config_watcher_last_modified = time.time()

            # 保存到当前配置文件
            with open(self._config_watcher_path, "w", encoding="utf-8") as f:
                json.dump(config_data, f, ensure_ascii=False, indent=2)

            self.log(f"✅ 配置已快速保存到: {os.path.basename(self._config_watcher_path)}")
            self.toast_manager.show_toast(f"配置已保存", "INFO", 2000)
            
        except Exception as e:
            error_msg = f"快速保存配置失败: {e}"
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)

    def load_config(self):
        try:
            # 使用脚本所在目录的绝对路径
            config_path = get_config_path("modbus_config.json")
            if not config_path.exists():
                self.log("📋 配置文件不存在，使用默认配置")
                return

            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.production_lines.clear()
            for name, line_data in data.get("production_lines", {}).items():
                self.production_lines[name] = ProductionLine.from_dict(line_data)

            self.current_line = None
            self.current_line_label.setText("当前产线: 无")
            self.update_lines_table()
            self.update_registers_table()

            backup_info = data.get("backup_info", {})
            last_backup = backup_info.get("last_backup", "未知")
            self.log(f"📥 配置文件已加载 (最后一次备份: {last_backup})")
            self.statusBar().showMessage("配置已加载")
        except FileNotFoundError:
            self.log("📋 配置文件不存在")
        except Exception as e:
            error_msg = f"加载配置失败: {e}"
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)

    def show_config_history_dialog(self):
        """打开配置历史版本对比对话框"""
        dialog = QDialog(self)
        dialog.setWindowTitle("配置历史版本")
        dialog.resize(900, 700)
        layout = QVBoxLayout(dialog)

        # 确定备份目录
        backup_dir = Path(get_app_dir()) / ".backup"
        if self._config_watcher_path:
            backup_dir = Path(self._config_watcher_path).parent / ".backup"
        backups = sorted(backup_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if backup_dir.exists() else []
        if not backups:
            QMessageBox.information(self, "提示", "暂无历史备份")
            return

        # 列表选择区
        select_layout = QHBoxLayout()
        self._history_list_a = QComboBox()
        self._history_list_b = QComboBox()
        for b in backups:
            label = b.name
            self._history_list_a.addItem(label, str(b))
            self._history_list_b.addItem(label, str(b))
        if len(backups) >= 2:
            self._history_list_a.setCurrentIndex(0)
            self._history_list_b.setCurrentIndex(1)
        select_layout.addWidget(QLabel("版本 A:"))
        select_layout.addWidget(self._history_list_a)
        select_layout.addWidget(QLabel("版本 B:"))
        select_layout.addWidget(self._history_list_b)
        diff_btn = QPushButton("对比")
        diff_btn.clicked.connect(lambda: self._run_config_diff(dialog))
        select_layout.addWidget(diff_btn)
        layout.addLayout(select_layout)

        # Diff 展示
        self._diff_browser = QTextBrowser()
        self._diff_browser.setOpenExternalLinks(False)
        layout.addWidget(self._diff_browser)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)
        dialog.exec()

    def _run_config_diff(self, dialog):
        path_a = self._history_list_a.currentData()
        path_b = self._history_list_b.currentData()
        if not path_a or not path_b or path_a == path_b:
            self._diff_browser.setPlainText("请选择两个不同的版本进行对比")
            return
        try:
            with open(path_a, "r", encoding="utf-8") as f:
                lines_a = f.read().splitlines()
            with open(path_b, "r", encoding="utf-8") as f:
                lines_b = f.read().splitlines()
        except Exception as e:
            self._diff_browser.setPlainText(f"读取备份文件失败: {e}")
            return
        diff = list(difflib.unified_diff(lines_a, lines_b, lineterm="", fromfile="版本A", tofile="版本B"))
        if not diff:
            self._diff_browser.setPlainText("两个版本内容完全相同")
            return
        html_lines = []
        for line in diff:
            esc = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if line.startswith("+") and not line.startswith("+++"):
                html_lines.append(f'<div style="background:#e8f5e9;color:#2e7d32;">{esc}</div>')
            elif line.startswith("-") and not line.startswith("---"):
                html_lines.append(f'<div style="background:#ffebee;color:#c62828;">{esc}</div>')
            elif line.startswith("@@"):
                html_lines.append(f'<div style="background:#e3f2fd;color:#1565c0;">{esc}</div>')
            else:
                html_lines.append(f"<div>{esc}</div>")
        self._diff_browser.setHtml("<pre style='font-family:Consolas,monospace;font-size:12px;'>" + "".join(html_lines) + "</pre>")

    def import_config(self):
        """从文件导入配置（支持 JSON 和 XML）"""
        # 使用程序所在目录作为默认路径
        default_dir = str(get_app_dir())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择配置文件",
            default_dir,
            "配置文件 (*.json *.xml);;JSON 文件 (*.json);;XML 文件 (*.xml);;所有文件 (*)",
        )
        if not file_path:
            return

        try:
            if file_path.lower().endswith(".json"):
                self.import_json_config(file_path)
            elif file_path.lower().endswith(".xml"):
                self.import_xml_config(file_path)
            else:
                QMessageBox.warning(self, "警告", "不支持的文件格式")
        except Exception as e:
            error_msg = f"导入配置失败: {e}"
            self.log(f"❌ {error_msg}")
            QMessageBox.critical(self, "错误", error_msg)

    def import_json_config(self, file_path: str):
        """从 JSON 文件导入配置"""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Bug E: 验证 production_lines 类型
        lines_data = data.get("production_lines", {})
        if not isinstance(lines_data, dict):
            raise ValueError(
                f"配置文件中 production_lines 必须是字典（对象），当前类型: {type(lines_data).__name__}"
            )

        imported_count = 0
        for name, line_data in lines_data.items():
            self.production_lines[name] = ProductionLine.from_dict(line_data)
            imported_count += 1

        self.current_line = None
        self.current_line_label.setText("当前产线: 无")
        self.update_lines_table()
        self.update_registers_table()
        self.log(
            f"📥 从 JSON 导入了 {imported_count} 条产线配置: {Path(file_path).name}"
        )

    def import_xml_config(self, file_path: str):
        """从 XML 文件导入配置"""
        # Bug 25: 禁用 XML 外部实体解析，防止 XXE
        try:
            parser = ET.XMLParser(resolve_entities=False)
        except TypeError:
            # Python 某些版本不支持 resolve_entities 参数
            parser = ET.XMLParser()
        tree = ET.parse(file_path, parser=parser)
        root = tree.getroot()

        imported_count = 0
        for line_elem in root.findall("ProductionLine"):
            try:
                name = line_elem.get("name", "")
                if not name:
                    continue

                ip = self._get_xml_text(line_elem, "IP", "127.0.0.1")
                port = int(self._get_xml_text(line_elem, "Port", "5020"))
                slave_id = int(self._get_xml_text(line_elem, "SlaveID", "1"))
                enabled = (
                    self._get_xml_text(line_elem, "Enabled", "true").lower() == "true"
                )
                refresh_rate = float(
                    self._get_xml_text(line_elem, "RefreshRate", "1.0")
                )

                registers = []
                regs_node = line_elem.find("Registers")
                if regs_node is None:
                    self.log(f"⚠️ 产线 {name} 缺少 <Registers> 元素，跳过寄存器导入")
                else:
                    for reg_elem in regs_node.findall("Register"):
                        reg_config = self._parse_register_from_xml(reg_elem)
                        if reg_config:
                            registers.append(reg_config)

                line = ProductionLine(
                    name=name,
                    ip=ip,
                    port=port,
                    slave_id=slave_id,
                    enabled=enabled,
                    refresh_rate=refresh_rate,
                    registers=registers,
                )
                self.production_lines[name] = line
                imported_count += 1
            except Exception as e:
                self.log(f"⚠️ 导入产线失败 {line_elem.get('name', 'unknown')}: {e}")

        self.current_line = None
        self.current_line_label.setText("当前产线: 无")
        self.update_lines_table()
        self.update_registers_table()
        self.log(
            f"📥 从 XML 导入了 {imported_count} 条产线配置: {Path(file_path).name}"
        )

    def _get_xml_text(self, parent_elem, tag: str, default: str = "") -> str:
        """安全获取 XML 元素文本"""
        elem = parent_elem.find(tag)
        return elem.text if elem is not None and elem.text else default

    def _parse_register_from_xml(self, reg_elem) -> Optional[RegisterConfig]:
        """从 XML 元素解析寄存器配置"""
        try:
            name = self._get_xml_text(reg_elem, "Name", "")
            address = int(self._get_xml_text(reg_elem, "Address", "40001"))

            data_type_str = self._get_xml_text(reg_elem, "DataType", "16位整数")
            data_type = None
            for dt in DataType:
                if dt.value == data_type_str:
                    data_type = dt
                    break
            if not data_type:
                data_type = DataType.INT16

            length = int(self._get_xml_text(reg_elem, "Length", "1"))
            min_value = float(self._get_xml_text(reg_elem, "MinValue", "0"))
            max_value = float(self._get_xml_text(reg_elem, "MaxValue", "100"))
            initial_value = self._get_xml_text(reg_elem, "InitialValue", "0")
            description = self._get_xml_text(reg_elem, "Description", "")

            update_mode_str = self._get_xml_text(reg_elem, "UpdateMode", "随机")
            update_mode = None
            for um in UpdateMode:
                if um.value == update_mode_str:
                    update_mode = um
                    break
            if not update_mode:
                update_mode = UpdateMode.RANDOM

            refresh_rate = None
            refresh_elem = reg_elem.find("RefreshRate")
            if refresh_elem is not None and refresh_elem.text:
                try:
                    refresh_rate = float(refresh_elem.text)
                except ValueError:
                    pass

            string_options = []
            options_elem = reg_elem.find("StringOptions")
            if options_elem is not None:
                for option_elem in options_elem.findall("Option"):
                    if option_elem.text:
                        string_options.append(option_elem.text)

            return RegisterConfig(
                name=name,
                address=address,
                data_type=data_type,
                length=length,
                min_value=min_value,
                max_value=max_value,
                initial_value=initial_value,
                description=description,
                string_options=string_options,
                update_mode=update_mode,
                refresh_rate=refresh_rate,
            )
        except Exception as e:
            self.log(f"⚠️ 解析寄存器失败: {e}")
            return None

    def create_modbus_icon(self):
        """动态绘制小机器人风格图标"""
        size = 64
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 机器人配色
        body_color = QColor(100, 181, 246)  # 机器人蓝
        head_color = QColor(66, 165, 245)  # 稍深的蓝色
        eye_color = QColor(255, 255, 255)  # 白色眼睛
        pupil_color = QColor(33, 33, 33)  # 黑色瞳孔
        antenna_color = QColor(255, 112, 67)  # 橙色天线
        accent_color = QColor(76, 175, 80)  # 绿色点缀

        # 绘制身体（椭圆）
        painter.setBrush(QBrush(body_color))
        painter.setPen(Qt.GlobalColor.transparent)
        painter.drawEllipse(12, 28, 40, 32)

        # 绘制头部（圆形）
        painter.setBrush(QBrush(head_color))
        painter.drawEllipse(16, 8, 32, 32)

        # 绘制天线
        painter.setBrush(QBrush(antenna_color))
        painter.drawRect(30, 2, 4, 10)
        painter.drawEllipse(28, 0, 8, 8)

        # 绘制眼睛
        painter.setBrush(QBrush(eye_color))
        painter.drawEllipse(22, 18, 10, 10)
        painter.drawEllipse(38, 18, 10, 10)

        # 绘制瞳孔
        painter.setBrush(QBrush(pupil_color))
        painter.drawEllipse(25, 21, 5, 5)
        painter.drawEllipse(41, 21, 5, 5)

        # 绘制微笑嘴巴
        painter.setPen(QColor(33, 33, 33))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        from PyQt6.QtCore import QRectF

        painter.drawArc(QRectF(24, 26, 16, 10), 0, -180 * 16)

        # 绘制胸前的指示灯（绿色）
        painter.setBrush(QBrush(accent_color))
        painter.setPen(Qt.GlobalColor.transparent)
        painter.drawEllipse(28, 40, 8, 8)

        painter.end()
        return QIcon(pixmap)

    def init_tray_icon(self):
        """初始化系统托盘图标"""
        self.tray_icon = QSystemTrayIcon(self)

        # 创建 Modbus 图标
        modbus_icon = self.create_modbus_icon()
        self.tray_icon.setIcon(modbus_icon)
        self.setWindowIcon(modbus_icon)  # 也设置窗口图标

        self.tray_icon.setToolTip("Modbus模拟信号发生器 - 后台运行中")

        # 创建托盘菜单
        tray_menu = QMenu()

        # 显示窗口动作
        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.show_and_activate)
        tray_menu.addAction(show_action)

        tray_menu.addSeparator()

        # 退出动作
        quit_action = QAction("退出程序", self)
        quit_action.triggered.connect(self.quit_application)
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)

        # 点击托盘图标显示窗口
        self.tray_icon.activated.connect(self.on_tray_activated)

        self.tray_icon.show()

    def on_tray_activated(self, reason):
        """处理托盘图标激活事件"""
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
        self.show()
        self.raise_()
        self.activateWindow()
        self.log("窗口已从托盘恢复")

    # ==================== 配置文件热加载 (watchdog) ====================
    def _start_config_watcher(self, config_path: str):
        """启动配置文件 watchdog 监测"""
        self._stop_config_watcher()
        if not WATCHDOG_AVAILABLE:
            self.log("⚠️ watchdog 库未安装，配置热加载不可用")
            return

        abs_path = os.path.abspath(config_path)
        self._config_watcher_path = abs_path
        config_dir = os.path.dirname(abs_path)
        if not config_dir:
            config_dir = "."

        watcher_self = self  # closure reference

        class _GuiConfigHandler(FileSystemEventHandler):
            def _process(self, event):
                check_path = os.path.abspath(event.src_path)
                dest_path = None
                if hasattr(event, 'dest_path') and event.dest_path:
                    dest_path = os.path.abspath(event.dest_path)
                is_target = (check_path == abs_path) or (dest_path and dest_path == abs_path)
                if not is_target or event.event_type == 'deleted':
                    return
                current_time = time.time()
                with watcher_self._config_watcher_lock:
                    if current_time - watcher_self._config_watcher_last_modified < 2.0:
                        return
                    watcher_self._config_watcher_last_modified = current_time
                # 延迟确保文件写入完成
                time.sleep(0.5)
                watcher_self._config_watcher_signals.config_file_changed.emit()

            def on_modified(self, event):
                self._process(event)

            def on_moved(self, event):
                self._process(event)

            def on_created(self, event):
                self._process(event)

        try:
            observer = Observer()
            observer.schedule(_GuiConfigHandler(), config_dir, recursive=False)
            observer.daemon = True
            observer.start()
            self._config_watcher_observer = observer
            self.log(f"👁️ 已启动配置文件监测: {os.path.basename(abs_path)}")
            # 更新状态栏指示器
            self.watchdog_status_label.setText(f"👁️ 配置监测: 已启用 ({os.path.basename(abs_path)})")
            self.watchdog_status_label.setStyleSheet("padding: 0 10px; color: #4CAF50; font-weight: bold;")
        except Exception as e:
            self.log(f"❌ 启动配置监测失败: {e}")
            # 更新状态栏指示器
            self.watchdog_status_label.setText("👁️ 配置监测: 启用失败")
            self.watchdog_status_label.setStyleSheet("padding: 0 10px; color: #f44336;")

    def _stop_config_watcher(self):
        """停止配置文件 watchdog 监测"""
        if self._config_watcher_observer:
            try:
                self._config_watcher_observer.stop()
                self._config_watcher_observer.join(timeout=3)
            except Exception:
                pass
            self._config_watcher_observer = None
            self._config_watcher_path = None
        # 更新状态栏指示器
        self.watchdog_status_label.setText("👁️ 配置监测: 未启用")
        self.watchdog_status_label.setStyleSheet("padding: 0 10px; color: #888;")
        # 禁用快速保存按钮
        self.quick_save_btn.setEnabled(False)

    def _on_config_file_changed(self):
        """配置文件变化时的处理（在 GUI 主线程中执行）"""
        # Bug 22: _config_watcher_path 可能为 None
        if not self._config_watcher_path:
            self.log("⚠️ 配置文件路径为空，跳过重载")
            return
        config_name = os.path.basename(self._config_watcher_path)
        self.log(f"🔄 检测到配置文件变化: {config_name}，正在重新加载...")

        try:
            with open(self._config_watcher_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            lines_data = data.get("production_lines", {})
            if not isinstance(lines_data, dict):
                raise ValueError(
                    f"配置文件中 production_lines 必须是字典（对象），当前类型: {type(lines_data).__name__}"
                )

            self.production_lines.clear()
            for name, line_data in lines_data.items():
                self.production_lines[name] = ProductionLine.from_dict(line_data)

            self.server_status.clear()
            self.update_server_status_display()
            self.current_line = None
            self.current_line_label.setText("当前产线: 无")
            self.update_lines_table()
            self.update_registers_table()
            self.log(f"✅ 配置已重新加载: {config_name}")

            # 如果服务器正在运行，提示用户需要重启
            if self.server_thread and self.server_core and self.server_core.running:
                self.log("⚠️ 服务器正在运行，配置变化将在下次启动时生效。建议重启服务器。")
                self.toast_manager.show_toast(
                    "配置文件已更新，建议重启服务器以应用新配置", "WARNING", 5000
                )
        except json.JSONDecodeError as e:
            self.log(f"❌ 配置文件格式错误: {e}")
        except Exception as e:
            self.log(f"❌ 重新加载配置失败: {e}")

    def quit_application(self):
        """完全退出应用程序（异步关闭，避免阻塞 GUI）"""
        self._stop_config_watcher()
        self.update_timer.stop()
        self.tray_icon.hide()
        self.log("👋 程序退出")
        if self.server_thread:
            self.server_thread.stop_server()
            # 异步等待服务器停止后退出
            self._wait_and_quit()
        else:
            QApplication.instance().quit()

    def _wait_and_quit(self):
        """轮询等待服务器线程结束，然后退出应用"""
        if self.server_thread and not self.server_thread.isFinished():
            QTimer.singleShot(100, self._wait_and_quit)
        else:
            QApplication.instance().quit()

    def closeEvent(self, event):
        """窗口关闭事件处理"""
        # Bug 21: 防重入
        if getattr(self, '_is_closing', False):
            event.ignore()
            return
        self._is_closing = True

        # 弹出对话框询问用户操作
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("选择操作")
        msg_box.setText("您想要如何操作？")
        msg_box.setInformativeText(
            "选择后台运行将最小化程序到系统托盘\n(点击托盘图标可恢复窗口)"
        )

        # 添加自定义按钮
        background_btn = msg_box.addButton(
            "后台运行", QMessageBox.ButtonRole.ActionRole
        )
        close_btn = msg_box.addButton(
            "直接关闭", QMessageBox.ButtonRole.DestructiveRole
        )
        cancel_btn = msg_box.addButton("取消", QMessageBox.ButtonRole.RejectRole)

        # 设置默认按钮为后台运行
        msg_box.setDefaultButton(background_btn)

        msg_box.exec()

        if msg_box.clickedButton() == background_btn:
            # 后台运行 - 隐藏窗口到托盘
            event.ignore()
            self._is_closing = False
            self.hide()
            self.log("程序已最小化到系统托盘，点击托盘图标可恢复")
        elif msg_box.clickedButton() == close_btn:
            # 直接关闭 - 异步清理避免阻塞
            event.accept()
            self._stop_config_watcher()
            self.update_timer.stop()
            self.tray_icon.hide()
            self.log("👋 程序退出")
            if self.server_thread:
                self.server_thread.stop_server()
                # 异步等待服务器停止后退出
                self._wait_and_quit()
            else:
                QApplication.instance().quit()
        else:
            # 取消 - 不执行关闭操作
            self._is_closing = False
            event.ignore()


# ========================
# 启动入口
# ========================
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # 设置应用图标和样式
    app.setApplicationName("Modbus模拟信号发生器")
    app.setApplicationVersion("2.0")

    window = ModbusConfigGUI()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
