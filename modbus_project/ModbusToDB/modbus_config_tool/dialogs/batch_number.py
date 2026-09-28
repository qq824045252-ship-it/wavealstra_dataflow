"""批号生成配置对话框模块"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QGroupBox,
    QCheckBox, QComboBox, QLineEdit, QSpinBox, QLabel,
    QDialogButtonBox, QHBoxLayout
)

# Handle imports that work both when run as module and as a script
try:
    from ..constants import STYLE_EXPLANATION
    from ..utils import clean_field_name
except ImportError:
    # Fallback for when the file is run directly
    import sys
    import os
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from constants import STYLE_EXPLANATION
    from utils import clean_field_name


class BatchNumberGeneratorDialog(QDialog):
    """批号生成配置对话框 - 根据指定寄存器的值变化生成批号"""

    def __init__(self, device_data=None, all_devices=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("批号生成配置")
        self.setModal(True)
        self.resize(950, 750)

        self.device_data = device_data or {}
        self.all_devices = all_devices or [device_data] if device_data else []
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 启用开关
        self.enable_check = QCheckBox("✅ 启用批号生成功能")
        self.enable_check.setChecked(False)
        layout.addWidget(self.enable_check)
        
        # 批号基础配置
        base_group = QGroupBox("批号基础配置")
        base_layout = QFormLayout()
        
        # 批号字段名（可编辑下拉，支持自由输入）
        self.batch_field_name = QComboBox()
        self.batch_field_name.setEditable(True)
        self.batch_field_name.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.batch_field_name.setMinimumWidth(220)
        self.batch_field_name.lineEdit().setPlaceholderText("例如：batch_id、batch_no等")
        self.batch_field_name.setEditText("batch_id")
        base_layout.addRow("批号字段名（数据库列名）:", self.batch_field_name)
        
        # 批号格式
        self.batch_format_combo = QComboBox()
        self.batch_format_combo.addItems([
            "自动递增（1, 2, 3...）",
            "时间戳+序号（TS20250606_001）",
            "日期+序号（20250606_001）",
            "自定义前缀+序号"
        ])
        base_layout.addRow("批号格式:", self.batch_format_combo)
        
        # 自定义前缀
        self.batch_prefix_input = QLineEdit()
        self.batch_prefix_input.setPlaceholderText("例如：BATCH_、LOT_等")
        self.batch_prefix_input.setText("BATCH_")
        self.batch_prefix_input.setEnabled(False)
        base_layout.addRow("自定义前缀（若选择自定义）:", self.batch_prefix_input)
        
        # 连接格式变化信号
        self.batch_format_combo.currentIndexChanged.connect(self.update_prefix_enabled)
        
        base_group.setLayout(base_layout)
        layout.addWidget(base_group)
        
        # 批号触发条件配置
        trigger_group = QGroupBox("批号触发条件")
        trigger_layout = QFormLayout()
        
        # 选择触发寄存器
        self.trigger_register_combo = QComboBox()
        self.trigger_register_combo.setMinimumWidth(300)
        trigger_layout.addRow("选择批号更新依据寄存器:", self.trigger_register_combo)
        
        # 初始值提示
        self.initial_value_hint = QLabel("当选定寄存器从0或1开始增长时，生成新批号")
        self.initial_value_hint.setStyleSheet("color: #666; font-size: 12px; font-style: italic;")
        trigger_layout.addRow("", self.initial_value_hint)
        
        # 触发模式（新增）
        self.trigger_mode_combo = QComboBox()
        self.trigger_mode_combo.addItems([
            "单调递增模式（0/1 → n，适合计数器）",
            "值改变模式（任意变化触发，支持所有数据类型）"
        ])
        self.trigger_mode_combo.setToolTip(
            "单调递增模式：监控寄存器值从起始值递增，适合每包序号等场景\n"
            "值改变模式：寄存器值发生任意变化就触发新批号，支持INT/FLOAT/STRING/BOOL等所有类型"
        )
        trigger_layout.addRow("触发模式:", self.trigger_mode_combo)
        
        # 连接触发模式变化信号
        self.trigger_mode_combo.currentIndexChanged.connect(self.update_trigger_mode_controls)
        
        # 起始值配置
        self.start_value_combo = QComboBox()
        self.start_value_combo.addItems(["0", "1", "0或1", "其他"])
        trigger_layout.addRow("起始值:", self.start_value_combo)
        
        self.start_value_input = QSpinBox()
        self.start_value_input.setRange(-1000, 1000)
        self.start_value_input.setValue(0)
        self.start_value_input.setEnabled(False)
        trigger_layout.addRow("自定义起始值:", self.start_value_input)
        
        # 连接起始值变化信号
        self.start_value_combo.currentIndexChanged.connect(self.update_start_value_enabled)
        
        # 增长方向
        self.growth_direction_combo = QComboBox()
        self.growth_direction_combo.addItems([
            "单调递增（0/1 → n）",
            "递增或递减（允许双向变化）",
            "仅当值大于上次时（自动追踪最大值）"
        ])
        trigger_layout.addRow("增长方向:", self.growth_direction_combo)
        
        # 重置条件
        self.reset_condition_combo = QComboBox()
        self.reset_condition_combo.addItems([
            "值回到起始值（自动重置）",
            "值小于上次值（视为新批号）",
            "值改变时生成新批号（每次变化+1）",
            "基于外部设备寄存器重置",
            "手动重置"
        ])
        trigger_layout.addRow("重置条件:", self.reset_condition_combo)

        # 外部设备重置配置
        external_reset_layout = QHBoxLayout()

        self.external_device_combo = QComboBox()
        self.external_device_combo.setEnabled(False)
        external_reset_layout.addWidget(QLabel("外部设备:"))
        external_reset_layout.addWidget(self.external_device_combo)

        self.external_register_combo = QComboBox()
        self.external_register_combo.setEnabled(False)
        external_reset_layout.addWidget(QLabel("寄存器:"))
        external_reset_layout.addWidget(self.external_register_combo)

        trigger_layout.addRow("外部重置配置:", external_reset_layout)

        # 外部重置条件
        self.external_reset_condition = QComboBox()
        self.external_reset_condition.addItems(["等于1", "大于0", "变化为True"])
        self.external_reset_condition.setEnabled(False)
        trigger_layout.addRow("外部重置条件:", self.external_reset_condition)

        # 连接信号
        self.reset_condition_combo.currentIndexChanged.connect(self.update_reset_controls)
        self.external_device_combo.currentIndexChanged.connect(self.update_external_registers)
        
        trigger_group.setLayout(trigger_layout)
        layout.addWidget(trigger_group)
        
        # 数据存储配置
        storage_group = QGroupBox("数据存储配置")
        storage_layout = QVBoxLayout()
        
        self.store_trigger_value_check = QCheckBox("存储触发寄存器的值（作为追踪序列）")
        self.store_trigger_value_check.setChecked(True)
        self.store_trigger_value_check.setToolTip("存储批号对应的触发寄存器的值，用于追踪批号变化")
        storage_layout.addWidget(self.store_trigger_value_check)
        
        self.trigger_value_field_name = QLineEdit()
        self.trigger_value_field_name.setPlaceholderText("例如：batch_trigger_value")
        self.trigger_value_field_name.setText("batch_trigger_value")
        storage_layout.addWidget(QLabel("触发值字段名:"))
        storage_layout.addWidget(self.trigger_value_field_name)
        
        self.store_batch_start_time_check = QCheckBox("存储批号开始时间（TIMESTAMP）")
        self.store_batch_start_time_check.setChecked(True)
        self.store_batch_start_time_check.setToolTip("记录该批号从何时开始的")
        storage_layout.addWidget(self.store_batch_start_time_check)
        
        storage_group.setLayout(storage_layout)
        layout.addWidget(storage_group)
        
        # 工作原理说明
        explanation_group = QGroupBox("工作原理")
        explanation_layout = QVBoxLayout()
        
        explanation_text = QLabel(
            "📖 批号生成：\n"
            "• 选择寄存器作为批号更新依据\n"
            "• 当值从起始值开始增长时，生成新批号\n"
            "• 支持多种批号格式，便于追溯分析"
        )
        explanation_text.setStyleSheet(STYLE_EXPLANATION)
        explanation_text.setWordWrap(True)
        explanation_layout.addWidget(explanation_text)
        
        explanation_group.setLayout(explanation_layout)
        layout.addWidget(explanation_group)
        
        # 连接信号
        self.enable_check.stateChanged.connect(self.update_enabled_state)
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def refresh_batch_field_candidates(self, registers):
        """根据寄存器名生成可选批号字段名，保持当前输入不被覆盖"""
        current_text = self.batch_field_name.currentText().strip() if hasattr(self.batch_field_name, "currentText") else "batch_id"
        if not current_text:
            current_text = "batch_id"
        self.batch_field_name.blockSignals(True)
        self.batch_field_name.clear()
        candidates = [current_text, "batch_id", "batch_no", "lot_no"]
        for reg in registers:
            name = reg.get("name")
            if name:
                candidates.append(f"{name}_batch")
                candidates.append(f"{name}_id")
        seen = set()
        unique = []
        for c in candidates:
            if c and c not in seen:
                unique.append(c)
                seen.add(c)
        self.batch_field_name.addItems(unique)
        self.batch_field_name.setEditText(current_text)
        self.batch_field_name.blockSignals(False)

    def load_data(self):
        """加载现有配置"""
        # 阻止信号以防止循环
        self.external_device_combo.blockSignals(True)

        # 加载寄存器列表
        registers = self.device_data.get("registers", [])
        self.refresh_batch_field_candidates(registers)
        self.trigger_register_combo.clear()
        for reg in registers:
            addr = reg.get("address", 0)
            name = reg.get("name", "未命名")
            self.trigger_register_combo.addItem(f"{name} (地址: {addr})", addr)

        # 填充外部设备列表
        self.external_device_combo.clear()
        current_ip = self.device_data.get("ip", "")
        current_port = self.device_data.get("port", "")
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
            self.external_device_combo.addItem(
                f"{device_name} ({ip}:{port})",
                (ip, port, device_name)
            )

        # 加载批号配置
        if "batch_number_generator" in self.device_data:
            config = self.device_data["batch_number_generator"]
            self.enable_check.setChecked(config.get("enabled", False))
            self.batch_field_name.setEditText(config.get("batch_field_name", "batch_id"))

            format_text = config.get("format", "自动递增（1, 2, 3...）")
            index = self.batch_format_combo.findText(format_text)
            if index >= 0:
                self.batch_format_combo.setCurrentIndex(index)

            self.batch_prefix_input.setText(config.get("prefix", "BATCH_"))

            trigger_reg = config.get("trigger_register")
            if trigger_reg is not None:
                index = self.trigger_register_combo.findData(trigger_reg)
                if index >= 0:
                    self.trigger_register_combo.setCurrentIndex(index)

            # 加载触发模式（新增）
            trigger_mode = config.get("trigger_mode", "monotonic")
            if trigger_mode == "value_change":
                self.trigger_mode_combo.setCurrentIndex(1)  # 值改变模式
            else:
                self.trigger_mode_combo.setCurrentIndex(0)  # 单调递增模式

            start_mode = config.get("trigger_start_value_mode", "exact")
            start_val = config.get("start_value", 0)
            if start_mode == "zero_or_one":
                self.start_value_combo.setCurrentIndex(2)
            elif start_val == 0:
                self.start_value_combo.setCurrentIndex(0)
            elif start_val == 1:
                self.start_value_combo.setCurrentIndex(1)
            else:
                self.start_value_combo.setCurrentIndex(3)
                self.start_value_input.setValue(start_val)

            growth_text = config.get("growth_direction", "单调递增（0/1 → n）")
            index = self.growth_direction_combo.findText(growth_text)
            if index >= 0:
                self.growth_direction_combo.setCurrentIndex(index)

            reset_text = config.get("reset_condition", "值回到起始值（自动重置）")
            index = self.reset_condition_combo.findText(reset_text)
            if index >= 0:
                self.reset_condition_combo.setCurrentIndex(index)

            # 外部设备重置配置
            if "external_device_reset" in config:
                ext_cfg = config["external_device_reset"]
                ext_ip = ext_cfg.get("ip", "")
                ext_port = ext_cfg.get("port", "")
                ext_addr = ext_cfg.get("address", "")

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

                condition = ext_cfg.get("condition", "equal_1")
                condition_map = {"equal_1": 0, "greater_0": 1, "change_true": 2}
                cond_idx = condition_map.get(condition, 0)
                self.external_reset_condition.setCurrentIndex(cond_idx)

            storage = config.get("storage", {})
            self.store_trigger_value_check.setChecked(storage.get("store_trigger_value", True))
            self.trigger_value_field_name.setText(storage.get("trigger_value_field_name", "batch_trigger_value"))
            self.store_batch_start_time_check.setChecked(storage.get("store_start_time", True))

        # 恢复信号
        self.external_device_combo.blockSignals(False)

        self.update_enabled_state()
        self.update_reset_controls()
    
    def update_enabled_state(self):
        """更新控件启用状态"""
        enabled = self.enable_check.isChecked()
        self.batch_field_name.setEnabled(enabled)
        self.batch_format_combo.setEnabled(enabled)
        self.batch_prefix_input.setEnabled(enabled and "自定义" in self.batch_format_combo.currentText())
        self.trigger_register_combo.setEnabled(enabled)
        self.trigger_mode_combo.setEnabled(enabled)
        
        # 根据触发模式更新相关控件
        trigger_mode = self.trigger_mode_combo.currentText()
        is_monotonic = "单调递增" in trigger_mode
        
        self.start_value_combo.setEnabled(enabled and is_monotonic)
        self.start_value_input.setEnabled(enabled and is_monotonic and self.start_value_combo.currentText() == "其他")
        self.growth_direction_combo.setEnabled(enabled and is_monotonic)
        self.reset_condition_combo.setEnabled(enabled and is_monotonic)
        self.store_trigger_value_check.setEnabled(enabled)
        self.trigger_value_field_name.setEnabled(enabled and self.store_trigger_value_check.isChecked())
        self.store_batch_start_time_check.setEnabled(enabled)
        
        # 更新外部重置控件状态
        self.update_reset_controls()
    
    def update_prefix_enabled(self):
        """更新前缀输入框启用状态"""
        is_custom = "自定义" in self.batch_format_combo.currentText()
        self.batch_prefix_input.setEnabled(is_custom and self.enable_check.isChecked())

    def update_start_value_enabled(self):
        """更新自定义起始值输入框启用状态"""
        is_custom = self.start_value_combo.currentText() == "其他"
        self.start_value_input.setEnabled(is_custom and self.enable_check.isChecked())

    def update_trigger_mode_controls(self):
        """根据触发模式更新相关控件"""
        trigger_mode = self.trigger_mode_combo.currentText()
        is_monotonic = "单调递增" in trigger_mode
        enabled = self.enable_check.isChecked()
        
        # 单调递增模式：显示起始值、增长方向、重置条件
        # 值改变模式：隐藏这些选项（值改变时自动触发）
        self.start_value_combo.setEnabled(enabled and is_monotonic)
        self.start_value_input.setEnabled(enabled and is_monotonic and self.start_value_combo.currentText() == "其他")
        self.growth_direction_combo.setEnabled(enabled and is_monotonic)
        self.reset_condition_combo.setEnabled(enabled and is_monotonic)
        
        # 更新提示文字
        if is_monotonic:
            self.initial_value_hint.setText("当选定寄存器从起始值开始增长时，生成新批号")
        else:
            self.initial_value_hint.setText("⚡ 寄存器值发生任意变化时，批号自动+1（支持INT/FLOAT/STRING/BOOL）")

    def update_reset_controls(self):
        """更新重置条件控件状态"""
        reset_text = self.reset_condition_combo.currentText()
        is_external = "外部设备" in reset_text
        enabled = self.enable_check.isChecked() and is_external

        self.external_device_combo.setEnabled(enabled)
        self.external_register_combo.setEnabled(enabled)
        self.external_reset_condition.setEnabled(enabled)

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
    
    def get_batch_number_config(self):
        """获取批号生成配置"""
        if not self.enable_check.isChecked():
            return None

        # 获取起始值
        start_val_text = self.start_value_combo.currentText()
        if start_val_text == "0":
            start_value = 0
            trigger_start_value_mode = "exact"
        elif start_val_text == "1":
            start_value = 1
            trigger_start_value_mode = "exact"
        elif start_val_text == "0或1":
            start_value = self.device_data.get("batch_number_generator", {}).get(
                "start_value", 0
            )
            trigger_start_value_mode = "zero_or_one"
        else:
            start_value = self.start_value_input.value()
            trigger_start_value_mode = "exact"

        batch_field = clean_field_name(self.batch_field_name.currentText().strip()) or "batch_id"

        # 获取触发模式
        trigger_mode_text = self.trigger_mode_combo.currentText()
        if "值改变" in trigger_mode_text:
            trigger_mode = "value_change"
        else:
            trigger_mode = "monotonic"

        config = {
            "enabled": True,
            "batch_field_name": batch_field,
            "format": self.batch_format_combo.currentText(),
            "prefix": self.batch_prefix_input.text().strip(),
            "trigger_register": self.trigger_register_combo.currentData(),
            "trigger_mode": trigger_mode,  # 新增触发模式
            "start_value": start_value,
            "trigger_start_value_mode": trigger_start_value_mode,
            "growth_direction": self.growth_direction_combo.currentText(),
            "reset_condition": self.reset_condition_combo.currentText(),
            "storage": {
                "store_trigger_value": self.store_trigger_value_check.isChecked(),
                "trigger_value_field_name": self.trigger_value_field_name.text().strip(),
                "store_start_time": self.store_batch_start_time_check.isChecked()
            }
        }

        # 外部设备重置配置
        if "外部设备" in self.reset_condition_combo.currentText():
            ext_reg_data = self.external_register_combo.currentData()
            if ext_reg_data:
                config["external_device_reset"] = {
                    "ip": ext_reg_data[0],
                    "port": ext_reg_data[1],
                    "address": ext_reg_data[2],
                    "condition": ["equal_1", "greater_0", "change_true"][
                        self.external_reset_condition.currentIndex()
                    ]
                }

        return config
