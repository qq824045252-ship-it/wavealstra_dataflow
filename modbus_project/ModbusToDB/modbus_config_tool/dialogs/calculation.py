"""寄存器间四则运算配置对话框模块"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QComboBox, QLineEdit, QLabel, QDialogButtonBox, QPushButton,
    QListWidget, QMessageBox, QDoubleSpinBox, QCheckBox, QTextEdit
)
from PyQt6.QtCore import Qt


class CalculationDialog(QDialog):
    """寄存器间四则运算配置对话框"""
    
    def __init__(self, all_registers=None, current_register=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("寄存器四则运算配置")
        self.setModal(True)
        self.resize(700, 600)
        
        self.all_registers = all_registers or []
        self.current_register = current_register or {}
        self.operations = []  # 存储运算配置
        
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 说明信息
        info_label = QLabel(
            "💡 配置寄存器间的四则运算，支持加减乘除，可以多步运算。\n"
            "例如：(寄存器A + 寄存器B) * 2 - 10\n"
            "运算结果将存储为新的字段。"
        )
        info_label.setStyleSheet(
            "color: #007acc; font-size: 12px; padding: 8px; "
            "background-color: #f0f8ff; border: 1px solid #d0e8ff; "
            "border-radius: 4px;"
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)
        
        # 当前寄存器信息
        current_group = QGroupBox("当前寄存器")
        current_layout = QFormLayout()
        self.current_name_label = QLabel(self.current_register.get("name", "未知"))
        self.current_name_label.setStyleSheet("font-weight: bold; color: #2196F3;")
        current_layout.addRow("寄存器名称:", self.current_name_label)
        current_group.setLayout(current_layout)
        layout.addWidget(current_group)
        
        # 运算配置
        calc_group = QGroupBox("运算配置")
        calc_layout = QVBoxLayout()
        
        # 已配置的运算列表
        list_label = QLabel("已配置的运算步骤:")
        calc_layout.addWidget(list_label)
        
        self.operation_list = QListWidget()
        self.operation_list.setMaximumHeight(150)
        calc_layout.addWidget(self.operation_list)
        
        # 运算列表操作按钮
        list_btn_layout = QHBoxLayout()
        self.move_up_btn = QPushButton("⬆️ 上移")
        self.move_up_btn.clicked.connect(self.move_operation_up)
        self.move_down_btn = QPushButton("⬇️ 下移")
        self.move_down_btn.clicked.connect(self.move_operation_down)
        self.delete_btn = QPushButton("🗑️ 删除")
        self.delete_btn.clicked.connect(self.delete_operation)
        list_btn_layout.addWidget(self.move_up_btn)
        list_btn_layout.addWidget(self.move_down_btn)
        list_btn_layout.addWidget(self.delete_btn)
        list_btn_layout.addStretch()
        calc_layout.addLayout(list_btn_layout)
        
        # 添加新运算
        add_op_group = QGroupBox("添加新运算步骤")
        add_op_layout = QVBoxLayout()
        
        # 运算符选择
        operator_layout = QHBoxLayout()
        operator_layout.addWidget(QLabel("运算类型:"))
        self.operator_combo = QComboBox()
        self.operator_combo.addItems([
            "+ 加法", "- 减法", "* 乘法", "/ 除法"
        ])
        self.operator_combo.currentIndexChanged.connect(self.update_operand_visibility)
        operator_layout.addWidget(self.operator_combo)
        operator_layout.addStretch()
        add_op_layout.addLayout(operator_layout)
        
        # 操作数类型选择
        operand_type_layout = QHBoxLayout()
        operand_type_layout.addWidget(QLabel("操作数类型:"))
        self.operand_type_combo = QComboBox()
        self.operand_type_combo.addItems([
            "寄存器", "常量"
        ])
        self.operand_type_combo.currentIndexChanged.connect(self.update_operand_visibility)
        operand_type_layout.addWidget(self.operand_type_combo)
        operand_type_layout.addStretch()
        add_op_layout.addLayout(operand_type_layout)
        
        # 寄存器选择（当操作数类型为寄存器时）
        self.register_layout = QHBoxLayout()
        self.register_layout.addWidget(QLabel("选择寄存器:"))
        self.register_combo = QComboBox()
        self.update_register_list()
        self.register_layout.addWidget(self.register_combo)
        self.register_layout.addStretch()
        add_op_layout.addLayout(self.register_layout)
        
        # 常量输入（当操作数类型为常量时）
        self.constant_layout = QHBoxLayout()
        self.constant_layout.addWidget(QLabel("常量值:"))
        self.constant_input = QDoubleSpinBox()
        self.constant_input.setRange(-1e9, 1e9)
        self.constant_input.setDecimals(6)
        self.constant_input.setValue(0.0)
        self.constant_layout.addWidget(self.constant_input)
        self.constant_layout.addStretch()
        add_op_layout.addLayout(self.constant_layout)
        
        # 添加按钮
        add_btn = QPushButton("➕ 添加运算步骤")
        add_btn.clicked.connect(self.add_operation)
        add_op_layout.addWidget(add_btn)
        
        add_op_group.setLayout(add_op_layout)
        calc_layout.addWidget(add_op_group)
        
        calc_group.setLayout(calc_layout)
        layout.addWidget(calc_group)
        
        # 结果配置
        result_group = QGroupBox("运算结果配置")
        result_layout = QFormLayout()
        
        self.result_field_input = QLineEdit()
        self.result_field_input.setPlaceholderText("例如: total_value, calculated_result")
        result_layout.addRow("结果字段名:", self.result_field_input)
        
        self.result_unit_input = QLineEdit()
        self.result_unit_input.setPlaceholderText("例如: kg, m³, ℃")
        result_layout.addRow("结果单位:", self.result_unit_input)
        
        self.result_decimals_input = QDoubleSpinBox()
        self.result_decimals_input.setRange(0, 10)
        self.result_decimals_input.setValue(2)
        result_layout.addRow("小数位数:", self.result_decimals_input)
        
        self.store_intermediate = QCheckBox("存储中间结果")
        self.store_intermediate.setChecked(False)
        result_layout.addRow(self.store_intermediate)
        
        result_group.setLayout(result_layout)
        layout.addWidget(result_group)
        
        # 表达式预览
        preview_group = QGroupBox("运算表达式预览")
        preview_layout = QVBoxLayout()
        self.expression_preview = QTextEdit()
        self.expression_preview.setReadOnly(True)
        self.expression_preview.setMaximumHeight(80)
        self.expression_preview.setStyleSheet(
            "background-color: #f5f5f5; font-family: Consolas, monospace;"
        )
        preview_layout.addWidget(self.expression_preview)
        preview_group.setLayout(preview_layout)
        layout.addWidget(preview_group)
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # 初始更新
        self.update_operand_visibility()
        self.update_expression_preview()
    
    def update_register_list(self):
        """更新可用寄存器列表"""
        self.register_combo.clear()
        current_name = self.current_register.get("name", "")
        
        for reg in self.all_registers:
            reg_name = reg.get("name", "")
            # 可以选择所有寄存器（包括当前寄存器本身，用于累加等操作）
            display_text = f"{reg_name} (地址: {reg.get('address', '?')})"
            if reg_name == current_name:
                display_text += " [当前]"
            self.register_combo.addItem(display_text, reg_name)
    
    def update_operand_visibility(self):
        """根据操作数类型更新界面显示"""
        is_register = self.operand_type_combo.currentText() == "寄存器"
        
        # 显示/隐藏寄存器选择控件
        for i in range(self.register_layout.count()):
            widget = self.register_layout.itemAt(i).widget()
            if widget:
                widget.setVisible(is_register)
        
        # 显示/隐藏常量输入控件
        for i in range(self.constant_layout.count()):
            widget = self.constant_layout.itemAt(i).widget()
            if widget:
                widget.setVisible(not is_register)
    
    def add_operation(self):
        """添加运算步骤"""
        operator = self.operator_combo.currentText()[0]  # 取第一个字符作为运算符
        operand_type = self.operand_type_combo.currentText()
        
        operation = {
            "operator": operator,
            "operand_type": operand_type
        }
        
        if operand_type == "寄存器":
            register_name = self.register_combo.currentData()
            if not register_name:
                QMessageBox.warning(self, "警告", "请选择一个寄存器")
                return
            operation["operand"] = register_name
            display_text = f"{operator} {register_name}"
        else:  # 常量
            constant_value = self.constant_input.value()
            operation["operand"] = constant_value
            display_text = f"{operator} {constant_value}"
        
        self.operations.append(operation)
        self.operation_list.addItem(display_text)
        self.update_expression_preview()
    
    def move_operation_up(self):
        """上移运算步骤"""
        current_row = self.operation_list.currentRow()
        if current_row > 0:
            # 交换operations列表中的元素
            self.operations[current_row], self.operations[current_row - 1] = \
                self.operations[current_row - 1], self.operations[current_row]
            # 重新加载列表
            self.refresh_operation_list()
            self.operation_list.setCurrentRow(current_row - 1)
            self.update_expression_preview()
    
    def move_operation_down(self):
        """下移运算步骤"""
        current_row = self.operation_list.currentRow()
        if 0 <= current_row < len(self.operations) - 1:
            # 交换operations列表中的元素
            self.operations[current_row], self.operations[current_row + 1] = \
                self.operations[current_row + 1], self.operations[current_row]
            # 重新加载列表
            self.refresh_operation_list()
            self.operation_list.setCurrentRow(current_row + 1)
            self.update_expression_preview()
    
    def delete_operation(self):
        """删除运算步骤"""
        current_row = self.operation_list.currentRow()
        if current_row >= 0:
            del self.operations[current_row]
            self.operation_list.takeItem(current_row)
            self.update_expression_preview()
    
    def refresh_operation_list(self):
        """刷新运算步骤列表显示"""
        self.operation_list.clear()
        for op in self.operations:
            operator = op["operator"]
            operand = op["operand"]
            if op["operand_type"] == "寄存器":
                display_text = f"{operator} {operand}"
            else:
                display_text = f"{operator} {operand}"
            self.operation_list.addItem(display_text)
    
    def update_expression_preview(self):
        """更新表达式预览"""
        if not self.operations:
            self.expression_preview.setText("暂无运算配置")
            return
        
        current_name = self.current_register.get("name", "当前寄存器")
        expression = f"结果 = {current_name}"
        
        for op in self.operations:
            operator = op["operator"]
            operand = op["operand"]
            expression += f" {operator} {operand}"
        
        result_field = self.result_field_input.text() or "未命名"
        unit = self.result_unit_input.text()
        decimals = int(self.result_decimals_input.value())
        
        preview_text = f"表达式: {expression}\n"
        preview_text += f"结果字段: {result_field}"
        if unit:
            preview_text += f" (单位: {unit})"
        preview_text += f"\n小数位数: {decimals}"
        
        self.expression_preview.setText(preview_text)
    
    def load_data(self):
        """加载现有配置"""
        if "calculation" in self.current_register:
            calc = self.current_register["calculation"]
            
            # 加载运算步骤
            if "operations" in calc:
                self.operations = calc["operations"].copy()
                self.refresh_operation_list()
            
            # 加载结果配置
            if "result_field" in calc:
                self.result_field_input.setText(calc["result_field"])
            if "unit" in calc:
                self.result_unit_input.setText(calc["unit"])
            if "decimals" in calc:
                self.result_decimals_input.setValue(calc["decimals"])
            if "store_intermediate" in calc:
                self.store_intermediate.setChecked(calc["store_intermediate"])
            
            self.update_expression_preview()
    
    def get_calculation_config(self):
        """获取运算配置"""
        if not self.operations:
            return None
        
        result_field = self.result_field_input.text().strip()
        if not result_field:
            QMessageBox.warning(self, "警告", "请输入结果字段名")
            return None
        
        config = {
            "operations": self.operations.copy(),
            "result_field": result_field,
            "decimals": int(self.result_decimals_input.value()),
            "store_intermediate": self.store_intermediate.isChecked()
        }
        
        unit = self.result_unit_input.text().strip()
        if unit:
            config["unit"] = unit
        
        return config
