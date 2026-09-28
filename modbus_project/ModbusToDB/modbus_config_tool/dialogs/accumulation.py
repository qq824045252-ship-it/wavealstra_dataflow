"""累加配置对话框模块"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QGroupBox,
    QCheckBox, QComboBox, QLineEdit, QLabel,
    QDialogButtonBox, QSpinBox, QTextEdit, QHBoxLayout
)
from PyQt6.QtCore import Qt


class AccumulationDialog(QDialog):
    """累加配置对话框

    可以选择任意一个地址进行累加，每多一个累加地址，就多一列数据。
    每列数据只针对一个地址累加。
    """

    def __init__(self, register_data=None, all_registers=None, current_device=None, all_devices=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("累加配置")
        self.setModal(True)
        self.resize(700, 600)

        self.register_data = register_data or {}
        self.all_registers = all_registers or []
        self.current_device = current_device or {}
        self.all_devices = all_devices or []  # 所有设备的列表
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 说明信息
        info_label = QLabel(
            "📊 累加功能说明：\n"
            "• 可以为选中的寄存器配置累加功能\n"
            "• 每个配置会在数据库中生成一个新的累加列\n"
            "• 累加列会持续累加该地址的数值\n"
            "• 可以配置多个累加列，每列针对一个地址\n"
            "• 支持重置条件：手动重置或达到阈值自动重置\n"
            "• 支持选择寄存器地址或运算生成的列作为累加来源"
        )
        info_label.setStyleSheet(
            "color: #007acc; font-size: 12px; padding: 10px; "
            "background-color: #f0f8ff; border: 1px solid #d0e8ff; border-radius: 4px;"
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)
        
        # 基本配置
        basic_group = QGroupBox("基本配置")
        basic_layout = QFormLayout()
        
        # 启用累加
        self.enable_accumulation = QCheckBox("启用累加功能")
        basic_layout.addRow(self.enable_accumulation)
        
        # 累加源类型选择
        self.source_type_combo = QComboBox()
        self.source_type_combo.addItems(["寄存器地址", "运算生成的列"])
        self.source_type_combo.currentIndexChanged.connect(self.update_source_options)
        basic_layout.addRow("累加源类型:", self.source_type_combo)

        # 累加源地址选择
        self.source_address_combo = QComboBox()
        self.source_address_combo.setEditable(False)
        basic_layout.addRow("累加源地址:", self.source_address_combo)

        # 运算列选择
        self.calculation_column_combo = QComboBox()
        self.calculation_column_combo.setEditable(False)
        self.calculation_column_combo.setVisible(False)
        basic_layout.addRow("运算列:", self.calculation_column_combo)
        
        # 累加列名
        self.accumulation_column = QLineEdit()
        self.accumulation_column.setPlaceholderText("例如：total_volume, cumulative_count 等")
        basic_layout.addRow("累加列名*:", self.accumulation_column)
        
        # 累加列描述
        self.accumulation_description = QLineEdit()
        self.accumulation_description.setPlaceholderText("例如：总流量、累计数量等")
        basic_layout.addRow("累加列描述:", self.accumulation_description)
        
        # 累加列单位
        self.accumulation_unit = QLineEdit()
        self.accumulation_unit.setPlaceholderText("例如：m³、个、kg等")
        basic_layout.addRow("累加列单位:", self.accumulation_unit)
        
        basic_group.setLayout(basic_layout)
        layout.addWidget(basic_group)
        
        # 累加选项
        options_group = QGroupBox("累加选项")
        options_layout = QFormLayout()
        
        # 累加模式
        self.accumulation_mode = QComboBox()
        self.accumulation_mode.addItems([
            "连续累加（每次采集都累加）",
            "变化时累加（只有值变化时才累加）",
            "增量累加（只累加增量部分）"
        ])
        options_layout.addRow("累加模式:", self.accumulation_mode)
        
        # 初始值
        self.initial_value = QSpinBox()
        self.initial_value.setRange(-999999999, 999999999)
        self.initial_value.setValue(0)
        options_layout.addRow("初始值:", self.initial_value)
        
        # 累加因子（放大倍数）
        self.accumulation_factor = QLineEdit()
        self.accumulation_factor.setText("1.0")
        self.accumulation_factor.setPlaceholderText("例如：1.0, 0.001等")
        options_layout.addRow("累加因子:", self.accumulation_factor)
        
        options_group.setLayout(options_layout)
        layout.addWidget(options_group)
        
        # 重置条件
        reset_group = QGroupBox("重置条件")
        reset_layout = QFormLayout()

        # 启用自动重置
        self.enable_reset = QCheckBox("启用自动重置")
        reset_layout.addRow(self.enable_reset)

        # 重置条件类型
        self.reset_condition_type = QComboBox()
        self.reset_condition_type.addItems([
            "达到阈值时重置",
            "基于另一个寄存器条件重置",
            "基于外部设备寄存器重置",
            "基于外部设备批号字段重置",
            "基于内部批号字段重置（当前设备）",
            "定时重置（按时间间隔）"
        ])
        self.reset_condition_type.setEnabled(False)
        reset_layout.addRow("重置条件:", self.reset_condition_type)

        # 阈值设置
        self.reset_threshold = QLineEdit()
        self.reset_threshold.setPlaceholderText("例如：1000, 999999等")
        self.reset_threshold.setEnabled(False)
        reset_layout.addRow("重置阈值:", self.reset_threshold)

        # 本设备重置寄存器地址
        self.reset_register_combo = QComboBox()
        self.reset_register_combo.setEnabled(False)
        reset_layout.addRow("重置寄存器(本设备):", self.reset_register_combo)

        # 本设备重置寄存器条件
        self.reset_register_condition = QComboBox()
        self.reset_register_condition.addItems(["等于1", "大于0", "变化为True"])
        self.reset_register_condition.setEnabled(False)
        reset_layout.addRow("重置条件:", self.reset_register_condition)

        # 外部设备选择
        external_device_layout = QHBoxLayout()

        self.external_device_combo = QComboBox()
        self.external_device_combo.setEnabled(False)
        external_device_layout.addWidget(QLabel("设备:"))
        external_device_layout.addWidget(self.external_device_combo)

        self.external_register_combo = QComboBox()
        self.external_register_combo.setEnabled(False)
        external_device_layout.addWidget(QLabel("寄存器:"))
        external_device_layout.addWidget(self.external_register_combo)

        reset_layout.addRow("外部设备重置:", external_device_layout)

        # 外部设备重置条件
        self.external_reset_condition = QComboBox()
        self.external_reset_condition.addItems(["等于1", "大于0", "变化为True"])
        self.external_reset_condition.setEnabled(False)
        reset_layout.addRow("外部重置条件:", self.external_reset_condition)

        # 外部设备批号字段配置
        external_batch_layout = QHBoxLayout()

        self.external_batch_device_combo = QComboBox()
        self.external_batch_device_combo.setEnabled(False)
        external_batch_layout.addWidget(QLabel("设备:"))
        external_batch_layout.addWidget(self.external_batch_device_combo)

        self.external_batch_field_name = QLineEdit()
        self.external_batch_field_name.setEnabled(False)
        self.external_batch_field_name.setPlaceholderText("例如：batch_id, batch_number 等")
        external_batch_layout.addWidget(QLabel("批号字段:"))
        external_batch_layout.addWidget(self.external_batch_field_name)

        reset_layout.addRow("外部批号字段:", external_batch_layout)

        # 重置时间间隔（秒）
        self.reset_interval = QSpinBox()
        self.reset_interval.setRange(1, 999999)
        self.reset_interval.setValue(3600)
        self.reset_interval.setSuffix(" 秒")
        self.reset_interval.setEnabled(False)
        reset_layout.addRow("重置间隔:", self.reset_interval)

        # 内部批号字段配置
        internal_batch_layout = QHBoxLayout()

        # 添加说明标签
        self.internal_batch_info_label = QLabel("当当前设备的批号变化时自动重置累加器")
        self.internal_batch_info_label.setStyleSheet("color: #666; font-size: 11px;")
        self.internal_batch_info_label.setEnabled(False)

        reset_layout.addRow("内部批号说明:", self.internal_batch_info_label)

        reset_group.setLayout(reset_layout)
        layout.addWidget(reset_group)
        
        # 连接信号
        self.enable_accumulation.stateChanged.connect(self.update_controls_enabled)
        self.enable_reset.stateChanged.connect(self.update_reset_controls)
        self.reset_condition_type.currentIndexChanged.connect(self.update_reset_controls)
        self.external_device_combo.currentIndexChanged.connect(self.update_external_registers)
        self.external_batch_device_combo.currentIndexChanged.connect(self.update_external_batch_fields)
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def update_source_options(self):
        """根据源类型更新可用的累加源选项"""
        source_type = self.source_type_combo.currentText()

        if source_type == "寄存器地址":
            self.source_address_combo.setVisible(True)
            self.calculation_column_combo.setVisible(False)
        else:  # 运算生成的列
            self.source_address_combo.setVisible(False)
            self.calculation_column_combo.setVisible(True)

    def update_external_registers(self):
        """根据选择的外部设备更新寄存器列表"""
        self.external_register_combo.blockSignals(True)
        self.external_register_combo.clear()
        self.external_register_combo.blockSignals(False)

        device_data = self.external_device_combo.currentData()
        if not device_data:
            return

        ip, port, device_name = device_data

        # 查找该设备的配置
        for device in self.all_devices:
            if device.get("ip") == ip and device.get("port") == port:
                registers = device.get("registers", [])
                for reg in registers:
                    addr = reg.get("address")
                    reg_name = reg.get("name", f"reg_{addr}")
                    reg_type = reg.get("type", "").upper()
                    # 只有数值和BOOL类型可以作为重置条件
                    if reg_type in ("INT16", "INT32", "UINT16", "UINT32", "FLOAT32", "FLOAT64", "BOOL"):
                        # 存储 (ip, port, address)
                        self.external_register_combo.addItem(
                            f"{addr} - {reg_name} ({reg_type})",
                            (ip, port, addr)
                        )
                break

    def update_external_batch_fields(self):
        """根据选择的外部设备更新批号字段建议"""
        device_data = self.external_batch_device_combo.currentData()
        if not device_data:
            return

        ip, port, device_name = device_data

        # 查找该设备的批号配置
        for device in self.all_devices:
            if device.get("ip") == ip and device.get("port") == port:
                batch_config = device.get("batch_number_generator", {})
                if batch_config.get("enabled", False):
                    # 自动填充批号字段名
                    batch_field_name = batch_config.get("batch_field_name", "batch_number")
                    self.external_batch_field_name.setText(batch_field_name)
                break

    def load_data(self):
        """加载现有配置"""
        # 阻止信号以防止触发 update 方法
        self.external_device_combo.blockSignals(True)
        self.external_batch_device_combo.blockSignals(True)

        # 填充可用的寄存器地址
        current_address = self.register_data.get("address", 40001)
        self.source_address_combo.clear()

        # 添加当前寄存器作为默认选项
        current_name = self.register_data.get("name", f"reg_{current_address}")
        self.source_address_combo.addItem(
            f"{current_address} - {current_name} (当前)",
            current_address
        )

        # 添加其他数值类型的寄存器
        for reg in self.all_registers:
            addr = reg.get("address")
            reg_type = reg.get("type", "").upper()
            # 只有数值类型才能累加
            if reg_type in ("INT16", "INT32", "UINT16", "UINT32", "FLOAT32", "FLOAT64"):
                if addr != current_address:
                    reg_name = reg.get("name", f"reg_{addr}")
                    self.source_address_combo.addItem(
                        f"{addr} - {reg_name}",
                        addr
                    )

        # 填充运算生成的列
        self.calculation_column_combo.clear()
        # 添加所有配置了四则运算的寄存器生成的列
        for reg in self.all_registers:
            if "calculation" in reg and reg["calculation"].get("operations"):
                calc = reg["calculation"]
                result_field = calc.get("result_field", "")
                reg_name = reg.get("name", "")
                reg_addr = reg.get("address", "?")

                if result_field:
                    display_text = f"{result_field} (来自 {reg_name}@{reg_addr})"
                    # 存储为元组: (type, register_name, result_field)
                    self.calculation_column_combo.addItem(
                        display_text,
                        ("calculation", reg_name, result_field)
                    )

        # 填充重置寄存器选项
        self.reset_register_combo.clear()
        for reg in self.all_registers:
            addr = reg.get("address")
            reg_name = reg.get("name", f"reg_{addr}")
            reg_type = reg.get("type", "").upper()
            self.reset_register_combo.addItem(
                f"{addr} - {reg_name} ({reg_type})",
                addr
            )

        # 填充外部设备列表
        self.external_device_combo.clear()
        self.external_batch_device_combo.clear()
        current_ip = self.current_device.get("ip", "")
        current_port = self.current_device.get("port", "")
        current_device_key = f"{current_ip}:{current_port}"

        for device in self.all_devices:
            ip = device.get("ip", "")
            port = device.get("port", "")
            device_name = device.get("device_name", f"{ip}:{port}")
            device_key = f"{ip}:{port}"

            # 跳过当前设备
            if device_key == current_device_key:
                continue

            # 存储 (ip, port, device_name)
            device_data = (ip, port, device_name)
            display_text = f"{device_name} ({ip}:{port})"
            self.external_device_combo.addItem(display_text, device_data)
            self.external_batch_device_combo.addItem(display_text, device_data)
        
        # 加载已有的累加配置
        if "accumulation" in self.register_data:
            acc = self.register_data["accumulation"]
            self.enable_accumulation.setChecked(acc.get("enabled", False))

            # 设置累加源类型和源
            source_type = acc.get("source_type", "register")

            if source_type == "calculation":
                # 运算生成的列
                self.source_type_combo.setCurrentIndex(1)  # "运算生成的列"

                source_calc = acc.get("source_calculation", {})
                reg_name = source_calc.get("register_name", "")
                result_field = source_calc.get("result_field", "")

                # 查找匹配的运算列
                for i in range(self.calculation_column_combo.count()):
                    data = self.calculation_column_combo.itemData(i)
                    if data and data[0] == "calculation" and data[1] == reg_name and data[2] == result_field:
                        self.calculation_column_combo.setCurrentIndex(i)
                        break
            else:
                # 寄存器地址（默认）
                self.source_type_combo.setCurrentIndex(0)  # "寄存器地址"

                # 设置累加源地址
                source_addr = acc.get("source_address", current_address)
                idx = self.source_address_combo.findData(source_addr)
                if idx >= 0:
                    self.source_address_combo.setCurrentIndex(idx)
            
            # 基本配置
            if "column_name" in acc:
                self.accumulation_column.setText(acc["column_name"])
            if "description" in acc:
                self.accumulation_description.setText(acc["description"])
            if "unit" in acc:
                self.accumulation_unit.setText(acc["unit"])
            
            # 累加选项
            mode_map = {
                "continuous": 0,
                "on_change": 1,
                "incremental": 2
            }
            mode_idx = mode_map.get(acc.get("mode", "continuous"), 0)
            self.accumulation_mode.setCurrentIndex(mode_idx)
            
            self.initial_value.setValue(acc.get("initial_value", 0))
            self.accumulation_factor.setText(str(acc.get("factor", 1.0)))
            
            # 重置条件
            if "reset" in acc:
                reset_cfg = acc["reset"]
                self.enable_reset.setChecked(reset_cfg.get("enabled", False))

                reset_type_map = {
                    "threshold": 0,
                    "register": 1,
                    "external_device": 2,
                    "external_batch_field": 3,
                    "internal_batch_field": 4,
                    "interval": 5
                }
                reset_type = reset_cfg.get("type", "threshold")
                reset_idx = reset_type_map.get(reset_type, 0)
                self.reset_condition_type.setCurrentIndex(reset_idx)

                if "threshold" in reset_cfg:
                    self.reset_threshold.setText(str(reset_cfg["threshold"]))

                if "register" in reset_cfg:
                    reset_addr = reset_cfg["register"]
                    idx = self.reset_register_combo.findData(reset_addr)
                    if idx >= 0:
                        self.reset_register_combo.setCurrentIndex(idx)

                    condition = reset_cfg.get("condition", "equal_1")
                    condition_map = {"equal_1": 0, "greater_0": 1, "change_true": 2}
                    cond_idx = condition_map.get(condition, 0)
                    self.reset_register_condition.setCurrentIndex(cond_idx)

                # 外部设备重置配置
                if "external_device" in reset_cfg:
                    external_cfg = reset_cfg["external_device"]
                    ext_ip = external_cfg.get("ip", "")
                    ext_port = external_cfg.get("port", "")
                    ext_addr = external_cfg.get("address", "")

                    # 查找设备
                    for i in range(self.external_device_combo.count()):
                        dev_data = self.external_device_combo.itemData(i)
                        if dev_data and dev_data[0] == ext_ip and dev_data[1] == ext_port:
                            self.external_device_combo.setCurrentIndex(i)
                            # 触发更新寄存器列表
                            self.update_external_registers()
                            # 查找寄存器
                            for j in range(self.external_register_combo.count()):
                                reg_data = self.external_register_combo.itemData(j)
                                if reg_data and reg_data[0] == ext_ip and reg_data[1] == ext_port and reg_data[2] == ext_addr:
                                    self.external_register_combo.setCurrentIndex(j)
                                    break
                            break

                    condition = external_cfg.get("condition", "equal_1")
                    condition_map = {"equal_1": 0, "greater_0": 1, "change_true": 2}
                    cond_idx = condition_map.get(condition, 0)
                    self.external_reset_condition.setCurrentIndex(cond_idx)

                # 外部设备批号字段重置配置
                if "external_batch_field" in reset_cfg:
                    external_batch_cfg = reset_cfg["external_batch_field"]
                    ext_ip = external_batch_cfg.get("ip", "")
                    ext_port = external_batch_cfg.get("port", "")
                    batch_field = external_batch_cfg.get("batch_field_name", "")

                    # 查找设备
                    for i in range(self.external_batch_device_combo.count()):
                        dev_data = self.external_batch_device_combo.itemData(i)
                        if dev_data and dev_data[0] == ext_ip and dev_data[1] == ext_port:
                            self.external_batch_device_combo.setCurrentIndex(i)
                            # 触发更新批号字段名
                            self.update_external_batch_fields()
                            # 覆盖批号字段名（如果配置中有）
                            if batch_field:
                                self.external_batch_field_name.setText(batch_field)
                            break

                if "interval" in reset_cfg:
                    self.reset_interval.setValue(reset_cfg["interval"])
        else:
            # 默认设置列名
            if "name" in self.register_data:
                base_name = self.register_data["name"]
                self.accumulation_column.setText(f"{base_name}_cumulative")

        # 恢复信号
        self.external_device_combo.blockSignals(False)
        self.external_batch_device_combo.blockSignals(False)

        self.update_controls_enabled()
        self.update_reset_controls()
    
    def update_controls_enabled(self):
        """更新控件启用状态"""
        enabled = self.enable_accumulation.isChecked()
        self.source_type_combo.setEnabled(enabled)
        self.source_address_combo.setEnabled(enabled)
        self.calculation_column_combo.setEnabled(enabled)
        self.accumulation_column.setEnabled(enabled)
        self.accumulation_description.setEnabled(enabled)
        self.accumulation_unit.setEnabled(enabled)
        self.accumulation_mode.setEnabled(enabled)
        self.initial_value.setEnabled(enabled)
        self.accumulation_factor.setEnabled(enabled)
        self.enable_reset.setEnabled(enabled)

        if not enabled:
            self.enable_reset.setChecked(False)

        # 根据源类型更新可见性
        self.update_source_options()
    
    def update_reset_controls(self):
        """更新重置条件控件状态"""
        reset_enabled = self.enable_accumulation.isChecked() and self.enable_reset.isChecked()
        self.reset_condition_type.setEnabled(reset_enabled)

        if not reset_enabled:
            self.reset_threshold.setEnabled(False)
            self.reset_register_combo.setEnabled(False)
            self.reset_register_condition.setEnabled(False)
            self.external_device_combo.setEnabled(False)
            self.external_register_combo.setEnabled(False)
            self.external_reset_condition.setEnabled(False)
            self.external_batch_device_combo.setEnabled(False)
            self.external_batch_field_name.setEnabled(False)
            self.internal_batch_info_label.setEnabled(False)
            self.reset_interval.setEnabled(False)
            return

        # 根据重置类型启用对应控件
        reset_type_idx = self.reset_condition_type.currentIndex()

        self.reset_threshold.setEnabled(reset_type_idx == 0)  # 阈值
        self.reset_register_combo.setEnabled(reset_type_idx == 1)  # 本设备寄存器
        self.reset_register_condition.setEnabled(reset_type_idx == 1)  # 本设备寄存器条件
        self.external_device_combo.setEnabled(reset_type_idx == 2)  # 外部设备
        self.external_register_combo.setEnabled(reset_type_idx == 2)  # 外部设备寄存器
        self.external_reset_condition.setEnabled(reset_type_idx == 2)  # 外部设备条件
        self.external_batch_device_combo.setEnabled(reset_type_idx == 3)  # 外部设备批号字段
        self.external_batch_field_name.setEnabled(reset_type_idx == 3)  # 批号字段名
        self.internal_batch_info_label.setEnabled(reset_type_idx == 4)  # 内部批号字段（仅说明）
        self.reset_interval.setEnabled(reset_type_idx == 5)  # 时间间隔
    
    def get_accumulation_config(self):
        """获取累加配置"""
        if not self.enable_accumulation.isChecked():
            return {"enabled": False}

        config = {
            "enabled": True,
            "source_type": "register" if self.source_type_combo.currentIndex() == 0 else "calculation",
            "column_name": self.accumulation_column.text().strip(),
            "mode": ["continuous", "on_change", "incremental"][self.accumulation_mode.currentIndex()],
            "initial_value": self.initial_value.value(),
            "factor": float(self.accumulation_factor.text().strip() or "1.0")
        }

        # 根据源类型设置不同的源信息
        if self.source_type_combo.currentIndex() == 0:  # 寄存器地址
            config["source_address"] = self.source_address_combo.currentData()
        else:  # 运算生成的列
            calc_data = self.calculation_column_combo.currentData()
            if calc_data and calc_data[0] == "calculation":
                config["source_calculation"] = {
                    "register_name": calc_data[1],
                    "result_field": calc_data[2]
                }
        
        # 可选字段
        desc = self.accumulation_description.text().strip()
        if desc:
            config["description"] = desc
        
        unit = self.accumulation_unit.text().strip()
        if unit:
            config["unit"] = unit
        
        # 重置条件
        if self.enable_reset.isChecked():
            reset_config = {
                "enabled": True,
                "type": ["threshold", "register", "external_device", "external_batch_field", "internal_batch_field", "interval"][self.reset_condition_type.currentIndex()]
            }

            reset_type = reset_config["type"]
            if reset_type == "threshold":
                threshold = self.reset_threshold.text().strip()
                if threshold:
                    try:
                        reset_config["threshold"] = float(threshold)
                    except ValueError:
                        reset_config["threshold"] = 999999
            elif reset_type == "register":
                reset_config["register"] = self.reset_register_combo.currentData()
                reset_config["condition"] = ["equal_1", "greater_0", "change_true"][
                    self.reset_register_condition.currentIndex()
                ]
            elif reset_type == "external_device":
                # 外部设备重置配置
                ext_reg_data = self.external_register_combo.currentData()
                if ext_reg_data:
                    reset_config["external_device"] = {
                        "ip": ext_reg_data[0],
                        "port": ext_reg_data[1],
                        "address": ext_reg_data[2],
                        "condition": ["equal_1", "greater_0", "change_true"][
                            self.external_reset_condition.currentIndex()
                        ]
                    }
            elif reset_type == "external_batch_field":
                # 外部设备批号字段重置配置
                ext_batch_dev_data = self.external_batch_device_combo.currentData()
                batch_field_name = self.external_batch_field_name.text().strip()
                if ext_batch_dev_data and batch_field_name:
                    reset_config["external_batch_field"] = {
                        "ip": ext_batch_dev_data[0],
                        "port": ext_batch_dev_data[1],
                        "batch_field_name": batch_field_name
                    }
            elif reset_type == "internal_batch_field":
                # 内部批号字段重置配置（使用当前设备的批号）
                # 不需要额外配置，只需要标记类型
                pass
            elif reset_type == "interval":
                reset_config["interval"] = self.reset_interval.value()

            config["reset"] = reset_config

        return config
