"""数据转换配置对话框模块"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QGroupBox,
    QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QLabel,
    QDialogButtonBox, QDoubleSpinBox
)

from ..constants import NUMERIC_TYPES, STRING_TYPES


class BoolConversionDialog(QDialog):
    """布尔值转换配置对话框"""

    def __init__(self, register_data=None, parent=None, all_registers=None, current_group_name=None):
        super().__init__(parent)
        self.setWindowTitle("布尔值转换配置")
        self.setModal(True)
        self.resize(500, 450)

        self.register_data = register_data or {}
        self.all_registers = all_registers or []  # 同一分组的所有寄存器
        self.current_group_name = current_group_name  # 当前分组名称
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 布尔值映射配置
        mapping_group = QGroupBox("布尔值映射配置")
        mapping_layout = QFormLayout()
        
        # 0值（false）对应的描述
        self.false_value_input = QLineEdit()
        self.false_value_input.setPlaceholderText("例如：停止、关闭、故障等")
        mapping_layout.addRow("False(0) 对应值:", self.false_value_input)
        
        # 1值（true）对应的描述
        self.true_value_input = QLineEdit()
        self.true_value_input.setPlaceholderText("例如：运行、开启、正常等")
        mapping_layout.addRow("True(1) 对应值:", self.true_value_input)
        
        # 其他值映射（可选）
        self.enable_other_values = QCheckBox("启用其他值映射")
        mapping_layout.addRow(self.enable_other_values)
        
        self.other_values_text = QPlainTextEdit()
        self.other_values_text.setPlaceholderText("每行一个映射，格式：数值=描述\n例如：2=警告\n3=紧急")
        self.other_values_text.setMaximumHeight(80)
        mapping_layout.addRow("其他值映射:", self.other_values_text)
        
        mapping_group.setLayout(mapping_layout)
        layout.addWidget(mapping_group)
        
        # 默认值配置
        default_group = QGroupBox("默认值配置")
        default_layout = QFormLayout()
        
        self.default_value_input = QLineEdit()
        self.default_value_input.setPlaceholderText("当值不在映射表中时使用的默认值")
        default_layout.addRow("默认值:", self.default_value_input)
        
        default_group.setLayout(default_layout)
        layout.addWidget(default_group)
        
        # 存储配置
        storage_group = QGroupBox("数据库存储配置")
        storage_layout = QFormLayout()

        self.store_raw_check = QCheckBox("存储原始值")
        self.store_raw_check.setChecked(True)
        storage_layout.addRow(self.store_raw_check)

        self.raw_column_name = QLineEdit()
        self.raw_column_name.setPlaceholderText("自动生成: fieldname_raw")
        storage_layout.addRow("原始值列名:", self.raw_column_name)

        self.value_column_name = QLineEdit()
        self.value_column_name.setPlaceholderText("自动生成: fieldname_cn")
        storage_layout.addRow("转换值列名:", self.value_column_name)

        storage_group.setLayout(storage_layout)
        layout.addWidget(storage_group)

        # 同分组批量应用配置
        if self.current_group_name and len(self.all_registers) > 1:
            batch_group = QGroupBox(f"批量应用 (分组: {self.current_group_name})")
            batch_layout = QVBoxLayout()

            self.apply_to_group_check = QCheckBox(f"应用到同分组的 {len(self.all_registers)} 个寄存器")
            self.apply_to_group_check.setToolTip(
                "将当前转换配置应用到同一分组的所有寄存器\n"
                "每个寄存器将保留自己的字段名，但使用相同的转换规则"
            )
            batch_layout.addWidget(self.apply_to_group_check)

            info_label = QLabel(f"💡 同分组寄存器数量: {len(self.all_registers)}")
            info_label.setStyleSheet("color: #666; font-size: 11px;")
            batch_layout.addWidget(info_label)

            batch_group.setLayout(batch_layout)
            layout.addWidget(batch_group)

        # 连接信号
        self.enable_other_values.stateChanged.connect(self.update_other_values_enabled)

        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def load_data(self):
        """加载现有配置"""
        if "name" in self.register_data:
            base_name = self.register_data["name"]

            # 检查是否有转换配置（值映射、缩放、编码转换等）
            has_conversion = False
            if "conversion" in self.register_data:
                conv = self.register_data["conversion"]
                has_conversion = bool(conv.get("scaling") or conv.get("encoding_conversion") or conv.get("value_mapping"))

            # 自动生成列名
            if not self.raw_column_name.text():
                if has_conversion:
                    # 有转换：原始值使用 _raw 后缀
                    self.raw_column_name.setText(f"{base_name}_raw")
                else:
                    # 无转换：保持默认列名（不额外创建 _raw 列）
                    self.raw_column_name.setText("")

            if not self.value_column_name.text():
                if has_conversion:
                    # 有转换：转换后的值使用 _mapped 或 _cn 后缀
                    # 对于字符串值映射，使用 _cn；对于数值缩放，使用 _scaled
                    conv = self.register_data.get("conversion", {})
                    if conv.get("value_mapping"):
                        self.value_column_name.setText(f"{base_name}_cn")
                    elif conv.get("scaling") or conv.get("encoding_conversion"):
                        self.value_column_name.setText(f"{base_name}_scaled")
                    else:
                        self.value_column_name.setText(f"{base_name}_mapped")
                else:
                    # 无转换：不创建转换值列
                    self.value_column_name.setText("")
        
        if "conversion" in self.register_data:
            conv = self.register_data["conversion"]
            
            if "value_mapping" in conv:
                mapping = conv["value_mapping"]
                # 加载布尔映射
                if "0" in mapping:
                    self.false_value_input.setText(mapping["0"])
                if "1" in mapping:
                    self.true_value_input.setText(mapping["1"])
                
                # 加载其他映射
                other_mappings = []
                for key, value in mapping.items():
                    if key not in ("0", "1", "_default"):
                        other_mappings.append(f"{key}={value}")
                if other_mappings:
                    self.enable_other_values.setChecked(True)
                    self.other_values_text.setPlainText("\n".join(other_mappings))
                
                # 加载默认值
                if "_default" in mapping:
                    self.default_value_input.setText(mapping["_default"])
            
            if "storage" in conv:
                storage = conv["storage"]
                if "store_raw" in storage:
                    self.store_raw_check.setChecked(storage["store_raw"])
                if "raw_column" in storage:
                    self.raw_column_name.setText(storage["raw_column"])
                if "value_column" in storage:
                    self.value_column_name.setText(storage["value_column"])
        
        self.update_other_values_enabled()
    
    def update_other_values_enabled(self):
        """更新其他值映射控件启用状态"""
        enabled = self.enable_other_values.isChecked()
        self.other_values_text.setEnabled(enabled)
    
    def get_conversion_config(self):
        """获取转换配置"""
        config = {}
        mapping_data = {}

        # 添加布尔映射
        false_val = self.false_value_input.text().strip()
        true_val = self.true_value_input.text().strip()

        if false_val:
            mapping_data["0"] = false_val
        if true_val:
            mapping_data["1"] = true_val

        # 添加其他映射
        if self.enable_other_values.isChecked():
            other_text = self.other_values_text.toPlainText().strip()
            if other_text:
                for line in other_text.split('\n'):
                    line = line.strip()
                    if '=' in line:
                        key, value = line.split('=', 1)
                        mapping_data[key.strip()] = value.strip()

        # 添加默认值
        default_val = self.default_value_input.text().strip()
        if default_val:
            mapping_data["_default"] = default_val

        if mapping_data:
            config["value_mapping"] = mapping_data

        # 如果有映射配置，自动生成列名（如果用户未手动指定）
        if config:
            # 自动生成原始值列名（如果用户未填写）
            raw_col = self.raw_column_name.text().strip()
            if not raw_col and self.register_data.get("name"):
                base_name = self.register_data["name"]
                raw_col = f"{base_name}_raw"

            # 自动生成转换值列名（如果用户未填写）
            value_col = self.value_column_name.text().strip()
            if not value_col and self.register_data.get("name"):
                base_name = self.register_data["name"]
                value_col = f"{base_name}_cn"

            config["storage"] = {
                "store_raw": self.store_raw_check.isChecked(),
                "raw_column": raw_col,
                "value_column": value_col
            }
            return config
        else:
            return None

    def should_apply_to_group(self):
        """是否应该应用到同分组"""
        return hasattr(self, 'apply_to_group_check') and self.apply_to_group_check.isChecked()


class ConversionDialog(QDialog):
    """通用转换配置对话框（用于数值/字符串等非 BOOL 类型）"""

    def __init__(self, register_data=None, parent=None, all_registers=None, current_group_name=None):
        super().__init__(parent)
        self.setWindowTitle("通用转换配置")
        self.setModal(True)
        self.resize(600, 520)

        self.register_data = register_data or {}
        self.all_registers = all_registers or []  # 同一分组的所有寄存器
        self.current_group_name = current_group_name  # 当前分组名称
        self.init_ui()
        self.load_data()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # 缩放配置（数值类型常用）
        scaling_group = QGroupBox("缩放/偏移 (数值类型)")
        scaling_layout = QFormLayout()
        self.multiplier_input = QDoubleSpinBox()
        self.multiplier_input.setRange(-1e9, 1e9)
        self.multiplier_input.setDecimals(6)
        self.multiplier_input.setValue(1.0)
        scaling_layout.addRow("乘数 (multiplier):", self.multiplier_input)

        self.offset_input = QDoubleSpinBox()
        self.offset_input.setRange(-1e9, 1e9)
        self.offset_input.setDecimals(6)
        self.offset_input.setValue(0.0)
        scaling_layout.addRow("偏移 (offset):", self.offset_input)

        scaling_group.setLayout(scaling_layout)
        layout.addWidget(scaling_group)

        # 编码/字符集转换 (字符串类型)
        encoding_group = QGroupBox("编码/格式转换 (字符串)")
        encoding_layout = QFormLayout()
        self.enable_encoding = QCheckBox("启用编码/格式转换")
        encoding_layout.addRow(self.enable_encoding)
        self.encoding_combo = QComboBox()
        self.encoding_combo.addItems(["utf-8", "gbk", "latin-1", "ascii"]) 
        self.encoding_combo.setEnabled(False)
        encoding_layout.addRow("目标编码:", self.encoding_combo)
        encoding_group.setLayout(encoding_layout)
        layout.addWidget(encoding_group)
        self.enable_encoding.stateChanged.connect(lambda: self.encoding_combo.setEnabled(self.enable_encoding.isChecked()))

        # 编码建议标签（基于字符串长度）
        self.encoding_suggestion_label = QLabel("")
        self.encoding_suggestion_label.setStyleSheet("color: #666; font-size: 12px;")
        layout.addWidget(self.encoding_suggestion_label)

        # 值映射（通用）
        mapping_group = QGroupBox("值映射 (每行: 原值=目标值)")
        mapping_layout = QVBoxLayout()
        self.mapping_text = QPlainTextEdit()
        self.mapping_text.setPlaceholderText("例如：\n0=停止\n1=运行\n2=故障")
        self.mapping_text.setMaximumHeight(120)
        mapping_layout.addWidget(self.mapping_text)
        # 映射键类型信息（数字/文本/混合）
        self.mapping_key_info_label = QLabel("")
        self.mapping_key_info_label.setStyleSheet("color: #666; font-size: 12px;")
        mapping_layout.addWidget(self.mapping_key_info_label)
        mapping_group.setLayout(mapping_layout)
        layout.addWidget(mapping_group)

        # 存储配置（与 BoolConversionDialog 保持一致）
        storage_group = QGroupBox("数据库存储配置")
        storage_layout = QFormLayout()
        self.store_raw_check = QCheckBox("存储原始值")
        self.store_raw_check.setChecked(True)
        storage_layout.addRow(self.store_raw_check)

        self.raw_column_name = QLineEdit()
        self.raw_column_name.setPlaceholderText("自动生成: fieldname_raw")
        storage_layout.addRow("原始值列名:", self.raw_column_name)

        self.value_column_name = QLineEdit()
        self.value_column_name.setPlaceholderText("自动生成: fieldname_cn")
        storage_layout.addRow("转换值列名:", self.value_column_name)

        storage_group.setLayout(storage_layout)
        layout.addWidget(storage_group)

        # 同分组批量应用配置
        if self.current_group_name and len(self.all_registers) > 1:
            batch_group = QGroupBox(f"批量应用 (分组: {self.current_group_name})")
            batch_layout = QVBoxLayout()

            self.apply_to_group_check = QCheckBox(f"应用到同分组的 {len(self.all_registers)} 个寄存器")
            self.apply_to_group_check.setToolTip(
                "将当前转换配置应用到同一分组的所有寄存器\n"
                "每个寄存器将保留自己的字段名，但使用相同的转换规则"
            )
            batch_layout.addWidget(self.apply_to_group_check)

            info_label = QLabel(f"💡 同分组寄存器数量: {len(self.all_registers)}")
            info_label.setStyleSheet("color: #666; font-size: 11px;")
            batch_layout.addWidget(info_label)

            batch_group.setLayout(batch_layout)
            layout.addWidget(batch_group)

        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        # 连接映射文本变化以检测键类型
        self.mapping_text.textChanged.connect(self.update_mapping_key_info)

    def load_data(self):
        data_type = (self.register_data.get("type") or "").upper()
        is_numeric = data_type in NUMERIC_TYPES
        is_string = data_type in STRING_TYPES

        self.mapping_text.setEnabled(True)
        self.multiplier_input.setEnabled(is_numeric)
        self.offset_input.setEnabled(is_numeric)
        self.enable_encoding.setEnabled(is_string)
        self.encoding_combo.setEnabled(is_string and self.enable_encoding.isChecked())

        conv = self.register_data.get("conversion") or {}
        if conv:
            # 缩放
            scaling = conv.get("scaling") or {}
            if "multiplier" in scaling:
                self.multiplier_input.setValue(float(scaling.get("multiplier", 1.0)))
            if "offset" in scaling:
                self.offset_input.setValue(float(scaling.get("offset", 0.0)))

            # 编码
            enc = conv.get("encoding_conversion")
            if enc and isinstance(enc, dict) and enc.get("to"):
                self.enable_encoding.setChecked(True)
                self.encoding_combo.setCurrentText(enc.get("to", "utf-8"))

            # 值映射
            vm = conv.get("value_mapping")
            if vm and isinstance(vm, dict):
                self.mapping_text.setPlainText("\n".join(f"{k}={v}" for k, v in vm.items()))

            # 存储配置
            storage = conv.get("storage") or {}
            if storage:
                self.store_raw_check.setChecked(bool(storage.get("store_raw", True)))
                self.raw_column_name.setText(storage.get("raw_column", ""))
                self.value_column_name.setText(storage.get("value_column", ""))
            else:
                # 如果已有转换配置但未配置列名，自动生成
                if "name" in self.register_data:
                    base_name = self.register_data["name"]
                    if not self.raw_column_name.text():
                        self.raw_column_name.setText(f"{base_name}_raw")
                    if not self.value_column_name.text():
                        # 根据转换类型生成不同的后缀
                        if conv.get("value_mapping"):
                            self.value_column_name.setText(f"{base_name}_cn")
                        elif conv.get("scaling"):
                            self.value_column_name.setText(f"{base_name}_scaled")
                        elif conv.get("encoding_conversion"):
                            self.value_column_name.setText(f"{base_name}_encoded")

        # 编码建议
        if is_string:
            length = int(self.register_data.get("length", 0) or 0)
            self.encoding_suggestion_label.setText(
                "建议：UTF-8（长文本）" if length >= 32 else "建议：GBK（短文本）"
            )
        else:
            self.encoding_suggestion_label.setText("")

        self.update_mapping_key_info()

    def get_conversion_config(self):
        config = {}

        # 缩放
        m = float(self.multiplier_input.value())
        o = float(self.offset_input.value())
        if m != 1.0 or o != 0.0:
            config["scaling"] = {"multiplier": m, "offset": o}

        # 编码
        if self.enable_encoding.isChecked():
            config["encoding_conversion"] = {"to": self.encoding_combo.currentText()}

        # 值映射
        mapping_raw = self.mapping_text.toPlainText().strip()
        if mapping_raw:
            mapping = {}
            for line in mapping_raw.splitlines():
                if '=' in line:
                    k, v = line.split('=', 1)
                    mapping[k.strip()] = v.strip()
            if mapping:
                config["value_mapping"] = mapping

        # 存储相关配置
        # 如果有转换配置，自动生成列名（如果用户未手动指定）
        if config:  # 只在有转换配置时添加存储配置
            # 自动生成原始值列名（如果用户未填写）
            raw_col = self.raw_column_name.text().strip()
            if not raw_col and self.register_data.get("name"):
                base_name = self.register_data["name"]
                raw_col = f"{base_name}_raw"

            # 自动生成转换值列名（如果用户未填写）
            value_col = self.value_column_name.text().strip()
            if not value_col and self.register_data.get("name"):
                base_name = self.register_data["name"]
                # 根据转换类型生成不同的后缀
                if config.get("value_mapping"):
                    value_col = f"{base_name}_cn"
                elif config.get("scaling"):
                    value_col = f"{base_name}_scaled"
                elif config.get("encoding_conversion"):
                    value_col = f"{base_name}_encoded"
                else:
                    value_col = f"{base_name}_converted"

            storage = {
                "store_raw": bool(self.store_raw_check.isChecked()),
                "raw_column": raw_col if raw_col else None,
                "value_column": value_col if value_col else None
            }
            config["storage"] = storage

        return config if config else None

    def update_mapping_key_info(self):
        """解析映射文本并在 UI 上显示键类型信息（数字/文本/混合）"""
        try:
            raw = self.mapping_text.toPlainText().strip()
            if not raw:
                self.mapping_key_info_label.setText("")
                return
            keys = []
            for line in raw.splitlines():
                line = line.strip()
                if not line or '=' not in line:
                    continue
                k, _ = line.split('=', 1)
                keys.append(k.strip())

            if not keys:
                self.mapping_key_info_label.setText("")
                return

            all_numeric = all(k.lstrip('-').isdigit() for k in keys)
            all_text = all(not k.lstrip('-').isdigit() for k in keys)

            if all_numeric:
                self.mapping_key_info_label.setText("检测到：键均为数字（建议保持数字键）")
            elif all_text:
                self.mapping_key_info_label.setText("检测到：键均为文本（将以字符串保存）")
            else:
                self.mapping_key_info_label.setText("检测到：混合键（数字/文本共存）")
        except Exception:
            self.mapping_key_info_label.setText("")

    def should_apply_to_group(self):
        """是否应该应用到同分组"""
        return hasattr(self, 'apply_to_group_check') and self.apply_to_group_check.isChecked()
