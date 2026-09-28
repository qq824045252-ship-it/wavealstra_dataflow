# global_dedup.py - 全局去重对话框
"""全局去重配置对话框模块"""
from PyQt6.QtWidgets import (
    QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QLineEdit, QCheckBox, QSpinBox, QGroupBox, QPushButton,
    QScrollArea, QDialogButtonBox
)

from ..constants import (
    STYLE_HINT, STYLE_EXPLANATION, 
    CONDITION_TYPE_CN_TO_EN, CONDITION_TYPE_EN_TO_CN
)


class ConditionWidget(QWidget):
    """单个条件配置控件"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()
    
    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # 寄存器选择
        self.register_combo = QComboBox()
        self.register_combo.setMinimumWidth(200)
        layout.addWidget(QLabel("寄存器:"))
        layout.addWidget(self.register_combo)
        
        # 条件类型
        self.condition_type_combo = QComboBox()
        self.condition_type_combo.addItems(["变化时", "等于", "不等于", "大于", "小于", "大于等于", "小于等于"])
        layout.addWidget(QLabel("条件:"))
        layout.addWidget(self.condition_type_combo)
        
        # 比较值输入
        self.value_input = QLineEdit()
        self.value_input.setPlaceholderText("比较值")
        self.value_input.setEnabled(False)
        layout.addWidget(self.value_input)
        
        # 连接信号
        self.condition_type_combo.currentIndexChanged.connect(self.update_value_input_enabled)
    
    def update_value_input_enabled(self, text):
        """更新比较值输入框启用状态"""
        self.value_input.setEnabled(text != "变化时")
    
    def load_data(self, condition_data, registers):
        """加载条件数据"""
        if "register" in condition_data:
            addr = condition_data["register"]
            for i in range(self.register_combo.count()):
                if self.register_combo.itemData(i) == addr:
                    self.register_combo.setCurrentIndex(i)
                    break
        
        if "type" in condition_data:
            condition_type = condition_data["type"]
            if condition_type in CONDITION_TYPE_EN_TO_CN:
                self.condition_type_combo.setCurrentText(CONDITION_TYPE_EN_TO_CN[condition_type])
        
        if "value" in condition_data:
            self.value_input.setText(str(condition_data["value"]))
    
    def get_condition_data(self):
        """获取条件数据"""
        data = {
            "register": self.register_combo.currentData(),
            "type": CONDITION_TYPE_CN_TO_EN.get(self.condition_type_combo.currentText(), "change")
        }
        
        if data["type"] != "change":
            data["value"] = self.value_input.text()
        
        return data


class GlobalDeduplicationDialog(QDialog):
    """全局去重配置对话框 - 支持多条件和组合逻辑"""
    def __init__(self, device_data=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("全局去重配置")
        self.setModal(True)
        self.resize(900, 700)
        
        self.device_data = device_data or {}
        self.condition_widgets = []
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 启用开关
        self.enable_check = QCheckBox("✅ 启用全局去重")
        self.enable_check.setChecked(False)
        layout.addWidget(self.enable_check)
        
        # 多条件配置
        condition_group = QGroupBox("多条件配置 (支持AND/OR逻辑)")
        condition_layout = QVBoxLayout()
        
        # 条件列表区域
        condition_list_widget = QWidget()
        self.condition_list_layout = QVBoxLayout(condition_list_widget)
        self.condition_list_layout.setContentsMargins(0, 0, 0, 0)
        
        # 滚动区域
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setWidget(condition_list_widget)
        scroll_area.setMaximumHeight(200)
        condition_layout.addWidget(scroll_area)
        
        # 条件操作按钮
        condition_btn_layout = QHBoxLayout()
        self.add_condition_btn = QPushButton("➕ 添加条件")
        self.add_condition_btn.clicked.connect(self.add_condition_widget)
        self.remove_condition_btn = QPushButton("➖ 删除条件")
        self.remove_condition_btn.clicked.connect(self.remove_condition_widget)
        condition_btn_layout.addWidget(self.add_condition_btn)
        condition_btn_layout.addWidget(self.remove_condition_btn)
        condition_btn_layout.addStretch()
        condition_layout.addLayout(condition_btn_layout)
        
        # 条件组合逻辑
        logic_layout = QHBoxLayout()
        logic_layout.addWidget(QLabel("条件组合逻辑:"))
        self.logic_combo = QComboBox()
        self.logic_combo.addItems(["AND (所有条件满足)", "OR (任意条件满足)"])
        logic_layout.addWidget(self.logic_combo)
        logic_layout.addStretch()
        condition_layout.addLayout(logic_layout)
        
        condition_group.setLayout(condition_layout)
        layout.addWidget(condition_group)
        
        # 条件说明
        explanation_label = QLabel(
            "💡 条件：变化时/等于/不等于/大于/小于 | AND：所有满足 | OR：任意满足"
        )
        explanation_label.setStyleSheet(STYLE_HINT)
        explanation_label.setWordWrap(True)
        layout.addWidget(explanation_label)
        
        # 存储条件
        storage_group = QGroupBox("存储条件配置")
        storage_layout = QVBoxLayout()
        
        self.store_first_check = QCheckBox("总是存储第一组数据")
        self.store_first_check.setChecked(True)
        storage_layout.addWidget(self.store_first_check)
        
        self.enable_max_interval = QCheckBox("启用强制存储间隔")
        self.enable_max_interval.setChecked(False)
        storage_layout.addWidget(self.enable_max_interval)
        
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("间隔时间:"))
        self.max_interval = QSpinBox()
        self.max_interval.setRange(10, 86400)
        self.max_interval.setValue(300)
        self.max_interval.setSuffix(" 秒")
        self.max_interval.setEnabled(False)
        interval_layout.addWidget(self.max_interval)
        storage_layout.addLayout(interval_layout)
        
        self.store_on_error_check = QCheckBox("采集错误时存储最后一组有效数据")
        self.store_on_error_check.setChecked(True)
        storage_layout.addWidget(self.store_on_error_check)
        
        storage_group.setLayout(storage_layout)
        layout.addWidget(storage_group)
        
        # 工作原理说明
        explanation_group = QGroupBox("工作原理")
        explanation_layout = QVBoxLayout()
        explanation_text = QLabel(
            "📖 全局去重：\n"
            "• 设置多个条件寄存器，支持AND/OR逻辑\n"
            "• 只有条件满足时才存储所有寄存器数据\n"
            "• 大幅减少数据库存储量，保证关键数据完整"
        )
        explanation_text.setStyleSheet(STYLE_EXPLANATION)
        explanation_text.setWordWrap(True)
        explanation_layout.addWidget(explanation_text)
        explanation_group.setLayout(explanation_layout)
        layout.addWidget(explanation_group)
        
        # 连接信号
        self.enable_check.stateChanged.connect(self.update_enabled_state)
        self.enable_max_interval.stateChanged.connect(self.update_max_interval_enabled)
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def add_condition_widget(self):
        """添加条件控件"""
        condition_widget = ConditionWidget()
        
        registers = self.device_data.get("registers", [])
        if registers:
            condition_widget.register_combo.clear()
            for reg in registers:
                addr = reg.get("address", 0)
                name = reg.get("name", f"reg_{addr}")
                desc = reg.get("description", "")
                display_text = f"{addr}: {name}"
                if desc:
                    display_text += f" ({desc})"
                condition_widget.register_combo.addItem(display_text, addr)
        
        self.condition_widgets.append(condition_widget)
        self.condition_list_layout.addWidget(condition_widget)
        self.update_condition_buttons()
    
    def remove_condition_widget(self):
        """删除最后一个条件控件"""
        if self.condition_widgets:
            last_widget = self.condition_widgets.pop()
            last_widget.deleteLater()
            self.update_condition_buttons()
    
    def update_condition_buttons(self):
        """更新条件按钮状态"""
        has_conditions = len(self.condition_widgets) > 0
        self.add_condition_btn.setEnabled(True)
        self.remove_condition_btn.setEnabled(has_conditions)
        if not has_conditions:
            self.add_condition_widget()
    
    def update_enabled_state(self):
        """更新控件启用状态"""
        enabled = self.enable_check.isChecked()
        self.add_condition_btn.setEnabled(enabled)
        self.remove_condition_btn.setEnabled(enabled and len(self.condition_widgets) > 0)
        self.logic_combo.setEnabled(enabled)
        self.store_first_check.setEnabled(enabled)
        self.enable_max_interval.setEnabled(enabled)
        self.store_on_error_check.setEnabled(enabled)
        self.max_interval.setEnabled(enabled and self.enable_max_interval.isChecked())
        for widget in self.condition_widgets:
            widget.setEnabled(enabled)
    
    def update_max_interval_enabled(self):
        """更新强制存储间隔启用状态"""
        self.max_interval.setEnabled(self.enable_check.isChecked() and self.enable_max_interval.isChecked())
    
    def load_data(self):
        """加载现有配置"""
        for widget in self.condition_widgets:
            widget.deleteLater()
        self.condition_widgets = []
        
        if "global_deduplication" in self.device_data:
            gd = self.device_data["global_deduplication"]
            
            if "enabled" in gd:
                self.enable_check.setChecked(gd["enabled"])
            
            if "conditions" in gd:
                for condition_data in gd["conditions"]:
                    self.add_condition_widget()
                    if self.condition_widgets:
                        self.condition_widgets[-1].load_data(condition_data, self.device_data.get("registers", []))
            
            if "logic" in gd:
                self.logic_combo.setCurrentIndex(0 if gd["logic"] == "and" else 1)
            
            if "storage" in gd:
                storage = gd["storage"]
                if "store_first" in storage:
                    self.store_first_check.setChecked(storage["store_first"])
                if "max_interval" in storage:
                    self.enable_max_interval.setChecked(storage["max_interval"] > 0)
                    if storage["max_interval"] > 0:
                        self.max_interval.setValue(storage["max_interval"])
                if "store_on_error" in storage:
                    self.store_on_error_check.setChecked(storage["store_on_error"])

            self.update_condition_buttons()
            self.update_enabled_state()
            self.update_max_interval_enabled()
    
    def get_global_deduplication_config(self):
        """获取全局去重配置"""
        if not self.enable_check.isChecked():
            return None
        
        conditions = [widget.get_condition_data() for widget in self.condition_widgets]
        logic = "and" if "AND" in self.logic_combo.currentText() else "or"
        
        return {
            "enabled": True,
            "conditions": conditions,
            "logic": logic,
            "storage": {
                "store_first": self.store_first_check.isChecked(),
                "max_interval": self.max_interval.value() if self.enable_max_interval.isChecked() else 0,
                "store_on_error": self.store_on_error_check.isChecked()
            }
        }
