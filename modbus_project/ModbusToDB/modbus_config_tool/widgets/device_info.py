"""设备信息编辑控件模块"""

import time
import threading
import queue
from PyQt6.QtWidgets import (QWidget, QFormLayout, QLineEdit, QTextEdit, QSpinBox,
                               QGroupBox, QVBoxLayout, QHBoxLayout, QPushButton,
                               QMessageBox, QApplication, QLabel)
from PyQt6.QtCore import pyqtSignal, Qt

from ..constants import DEVICE_INFO_FIELDS


class NoWheelSpinBox(QSpinBox):
    """禁用鼠标滚轮修改的 SpinBox，只能通过键盘或点击箭头修改数值"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        # 完全拦截滚轮事件，不传递给基类，值不会改变
        event.accept()


class DeviceInfoWidget(QWidget):
    """设备信息编辑控件"""
    
    # 当IP或端口发生变化时发出信号
    connectionInfoChanged = pyqtSignal(str, int)  # ip, port
    # 当任意设备信息发生变化时发出信号
    deviceInfoChanged = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._block_change_signal = False
        self.init_ui()
    
    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # 数据来源配置组
        connection_group = QGroupBox("数据来源配置")
        connection_layout = QFormLayout()
        
        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("例如：192.0.2.10")
        self.ip_input.editingFinished.connect(self._on_connection_info_changed)
        connection_layout.addRow("IP 地址:", self.ip_input)
        
        self.port_input = NoWheelSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(502)
        self.port_input.valueChanged.connect(self._on_connection_info_changed)
        connection_layout.addRow("端口号:", self.port_input)
        
        # 测试通讯按钮和状态
        test_layout = QHBoxLayout()
        self.test_conn_btn = QPushButton("🔌 测试通讯")
        self.test_conn_btn.setStyleSheet("font-weight: bold; background-color: #FF9800; color: white;")
        self.test_conn_btn.clicked.connect(self.test_modbus_connection)
        test_layout.addWidget(self.test_conn_btn)
        self.conn_status_label = QLabel("")
        test_layout.addWidget(self.conn_status_label)
        test_layout.addStretch()
        connection_layout.addRow("", test_layout)
        
        connection_group.setLayout(connection_layout)
        main_layout.addWidget(connection_group)
        
        # 设备信息组
        device_info_group = QGroupBox("设备信息")
        layout = QFormLayout()
        
        self.device_name_input = QLineEdit()
        self.device_name_input.setPlaceholderText("如：PLC_生产线1")
        self.device_name_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("设备名称:", self.device_name_input)
        
        self.device_type_input = QLineEdit()
        self.device_type_input.setPlaceholderText("如：PLC、变频器、温控器等")
        self.device_type_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("设备类型:", self.device_type_input)
        
        self.location_input = QLineEdit()
        self.location_input.setPlaceholderText("如：车间A、B区、二楼等")
        self.location_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("安装位置:", self.location_input)
        
        self.description_input = QTextEdit()
        self.description_input.setMaximumHeight(60)
        self.description_input.setPlaceholderText("设备详细描述...")
        self.description_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("设备描述:", self.description_input)
        
        self.manufacturer_input = QLineEdit()
        self.manufacturer_input.setPlaceholderText("如：西门子、施耐德等")
        self.manufacturer_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("制造商:", self.manufacturer_input)
        
        self.model_input = QLineEdit()
        self.model_input.setPlaceholderText("如：S7-1200、ATV320等")
        self.model_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("设备型号:", self.model_input)
        
        self.group_name_input = QLineEdit()
        self.group_name_input.setPlaceholderText("如：生产线1组、动力设备组等")
        self.group_name_input.textChanged.connect(self._on_device_info_changed)
        layout.addRow("所属分组:", self.group_name_input)

        # 采样间隔配置
        from ..constants import DEFAULT_SAMPLE_INTERVAL, MIN_SAMPLE_INTERVAL, MAX_SAMPLE_INTERVAL
        self.sample_interval_input = NoWheelSpinBox()
        self.sample_interval_input.setRange(int(MIN_SAMPLE_INTERVAL * 10), int(MAX_SAMPLE_INTERVAL))  # 0.1秒到3600秒
        self.sample_interval_input.setValue(int(DEFAULT_SAMPLE_INTERVAL * 10))  # 默认1.0秒
        self.sample_interval_input.setSingleStep(5)  # 步进0.5秒
        self.sample_interval_input.setSuffix(" 秒")
        self.sample_interval_input.setToolTip(f"采样间隔范围：{MIN_SAMPLE_INTERVAL}-{MAX_SAMPLE_INTERVAL}秒\n支持小数，如0.5秒、1.5秒等")
        self.sample_interval_input.valueChanged.connect(self._on_device_info_changed)
        layout.addRow("采样间隔:", self.sample_interval_input)

        # 添加采样间隔说明标签
        interval_hint = QLabel("💡 每个设备可配置独立的采样间隔，支持0.1秒精度")
        interval_hint.setStyleSheet("color: #FF9800; font-size: 11px; padding: 2px;")
        layout.addRow("", interval_hint)

        device_info_group.setLayout(layout)
        main_layout.addWidget(device_info_group)
        
        main_layout.addStretch()
    
    def _on_connection_info_changed(self):
        """当IP或端口变化时发出信号"""
        ip = self.ip_input.text().strip()
        port = self.port_input.value()
        self.connectionInfoChanged.emit(ip, port)
        # 同时发出设备信息变化信号（如果被阻止则不发出）
        self._on_device_info_changed()
        # 清除之前的测试状态
        self.conn_status_label.setText("")
    
    def _on_device_info_changed(self):
        """当任意设备信息变化时发出信号"""
        if not self._block_change_signal:
            self.deviceInfoChanged.emit()
    
    def test_modbus_connection(self):
        """测试Modbus设备通讯（带5秒超时）"""
        ip = self.ip_input.text().strip()
        port = self.port_input.value()
        
        if not ip:
            QMessageBox.warning(self, "警告", "请输入设备IP地址")
            return
        
        # 验证IP格式
        parts = ip.split('.')
        if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            QMessageBox.warning(self, "输入错误", "IP 地址格式不正确（应为 IPv4 格式）。")
            return
        
        self.conn_status_label.setText("正在测试...")
        self.conn_status_label.setStyleSheet("color: #2196F3;")
        self.test_conn_btn.setEnabled(False)
        QApplication.processEvents()
        
        result_queue = queue.Queue()
        
        def connect_worker():
            try:
                from pymodbus.client import ModbusTcpClient
                client = ModbusTcpClient(host=ip, port=port, timeout=3)
                connected = client.connect()
                if connected:
                    try:
                        result = client.read_holding_registers(address=0, count=1, device_id=1)
                        if result.isError():
                            result_queue.put(('connected', '已连接，但读取寄存器失败'))
                        else:
                            result_queue.put(('success', '通讯成功'))
                    except Exception as e:
                        result_queue.put(('connected', f'已连接，但读取测试失败'))
                    finally:
                        client.close()
                else:
                    result_queue.put(('error', '无法建立TCP连接'))
            except Exception as e:
                result_queue.put(('error', str(e)))
        
        connect_thread = threading.Thread(target=connect_worker, daemon=True)
        connect_thread.start()
        
        timeout = 5
        start_time = time.time()
        while connect_thread.is_alive() and (time.time() - start_time) < timeout:
            QApplication.processEvents()
            time.sleep(0.1)
        
        self.test_conn_btn.setEnabled(True)
        
        if connect_thread.is_alive():
            self.conn_status_label.setText("❌ 连接超时")
            self.conn_status_label.setStyleSheet("color: #f44336; font-weight: bold;")
            QMessageBox.critical(self, "连接超时", 
                f"连接设备超时（{timeout}秒）！\n\n"
                f"设备地址: {ip}:{port}\n\n"
                f"请检查:\n"
                f"1. 设备IP地址和端口是否正确\n"
                f"2. 设备是否已开机并连接网络\n"
                f"3. 防火墙是否阻止了连接")
            return
        
        try:
            status, data = result_queue.get_nowait()
            if status == 'success':
                self.conn_status_label.setText("✅ 通讯成功")
                self.conn_status_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
                # ✅ 修复：测试成功后，重置采集连接池中该设备的缓存连接
                # 确保采集服务使用的是经过验证的全新连接
                try:
                    from modbus_collector.modbus_client import get_connection_pool
                    pool = get_connection_pool()
                    key = (ip, port)
                    if key in pool._connections:
                        old_client = pool._connections[key].get('client')
                        if old_client:
                            try:
                                pool._safe_close_sync(old_client)
                            except Exception:
                                pass
                        del pool._connections[key]
                        print(f"[连接池] 通讯测试成功，已重置连接池缓存: {ip}:{port}")
                except Exception as e:
                    print(f"[连接池] 重置连接池缓存失败: {e}")
                QMessageBox.information(self, "测试成功", 
                    f"✅ Modbus设备通讯测试成功！\n\n"
                    f"设备地址: {ip}:{port}")
            elif status == 'connected':
                self.conn_status_label.setText("🔗 TCP已连接")
                self.conn_status_label.setStyleSheet("color: #FF9800; font-weight: bold;")
                QMessageBox.information(self, "连接成功", 
                    f"🔗 TCP连接已建立\n\n"
                    f"设备地址: {ip}:{port}\n"
                    f"状态: {data}")
            else:
                self.conn_status_label.setText("❌ 连接失败")
                self.conn_status_label.setStyleSheet("color: #f44336; font-weight: bold;")
                QMessageBox.critical(self, "连接失败", 
                    f"❌ 无法连接到设备！\n\n"
                    f"设备地址: {ip}:{port}\n"
                    f"错误信息: {data}\n\n"
                    f"请检查:\n"
                    f"1. 设备IP地址和端口是否正确\n"
                    f"2. 设备是否支持Modbus TCP协议\n"
                    f"3. 网络是否可达")
        except queue.Empty:
            self.conn_status_label.setText("❌ 未知错误")
            self.conn_status_label.setStyleSheet("color: #f44336; font-weight: bold;")
    
    def get_connection_info(self):
        """获取连接信息（IP和端口）"""
        return {
            "ip": self.ip_input.text().strip(),
            "port": self.port_input.value()
        }
    
    def set_connection_info(self, ip, port):
        """设置连接信息（IP和端口）"""
        # 临时阻止信号发出，避免循环
        self.ip_input.blockSignals(True)
        self.port_input.blockSignals(True)
        
        self.ip_input.setText(ip)
        self.port_input.setValue(port)
        
        self.ip_input.blockSignals(False)
        self.port_input.blockSignals(False)
    
    def get_device_info(self):
        """获取设备信息"""
        result = {}
        for field in DEVICE_INFO_FIELDS:
            widget = getattr(self, f"{field}_input")
            result[field] = widget.toPlainText().strip() if hasattr(widget, 'toPlainText') else widget.text().strip()

        # 获取采样间隔（转换为秒，支持小数）
        result["sample_interval"] = self.sample_interval_input.value() / 10.0

        return result
    
    def set_device_info(self, info):
        """设置设备信息"""
        # 阻止变化信号
        self._block_change_signal = True
        
        # 设置连接信息
        self.set_connection_info(info.get("ip", ""), info.get("port", 502))

        # 设置其他设备信息字段
        for field in DEVICE_INFO_FIELDS:
            widget = getattr(self, f"{field}_input")
            value = info.get(field, "")
            if hasattr(widget, 'setPlainText'):
                widget.setPlainText(value)
            else:
                widget.setText(value)

        # 设置采样间隔（向后兼容，默认1.0秒）
        sample_interval = info.get("sample_interval", 1.0)
        self.sample_interval_input.setValue(int(sample_interval * 10))
        
        # 恢复变化信号
        self._block_change_signal = False

    def clear_device_info(self):
        """清空设备信息"""
        # 阻止变化信号
        self._block_change_signal = True
        
        # 清空连接信息
        self.ip_input.clear()
        self.port_input.setValue(502)

        # 清空连接状态
        self.conn_status_label.setText("")

        # 清空设备信息字段
        for field in DEVICE_INFO_FIELDS:
            widget = getattr(self, f"{field}_input")
            if hasattr(widget, 'setPlainText'):
                widget.setPlainText("")
            else:
                widget.setText("")

        # 重置采样间隔为默认值
        self.sample_interval_input.setValue(10)  # 1.0秒
        
        # 恢复变化信号
        self._block_change_signal = False

