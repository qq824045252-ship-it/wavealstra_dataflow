"""
公式输入对话框
"""

import re
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QDialogButtonBox, QLineEdit, QTextEdit, QSpinBox,
    QListWidget
)
from PyQt6.QtGui import QTextCharFormat, QTextCursor


class FormulaInputDialog(QDialog):
    """公式输入对话框"""
    
    def __init__(self, column_map, parent=None):
        super().__init__(parent)
        self.setWindowTitle("添加/编辑计算列")
        
        self.column_map = column_map
        self.internal_column_names = list(self.column_map.values())
        
        layout = QVBoxLayout(self)
        
        # Main layout with formula on left, available columns on right
        main_hbox = QHBoxLayout()
        
        # Left side: Formula input
        form_layout = QFormLayout()
        self.name_edit = QLineEdit()
        form_layout.addRow("新列名(内部字段):", self.name_edit)
        
        self.display_name_edit = QLineEdit()
        self.display_name_edit.setPlaceholderText("可选：输入中文显示名")
        form_layout.addRow("显示名称(中文):", self.display_name_edit)
        
        self.formula_edit = QTextEdit()
        self.formula_edit.setPlaceholderText("示例: ({voltage} * 10) + {current}")
        self.formula_edit.textChanged.connect(self.validate_formula)
        form_layout.addRow("公式:", self.formula_edit)
        
        main_hbox.addLayout(form_layout, 2)  # Give more space to the editor

        # Right side: Available columns list
        columns_vbox = QVBoxLayout()
        columns_vbox.addWidget(QLabel("可用列 (双击插入):"))
        self.columns_list = QListWidget()
        for display_name in self.column_map.keys():
            self.columns_list.addItem(display_name)
        self.columns_list.itemDoubleClicked.connect(self.insert_column_into_formula)
        columns_vbox.addWidget(self.columns_list)
        
        main_hbox.addLayout(columns_vbox, 1)
        
        layout.addLayout(main_hbox)

        # Add display format options
        format_group = QGroupBox("显示格式")
        format_layout = QHBoxLayout()
        
        self.percentage_check = QCheckBox("以百分比显示")
        format_layout.addWidget(self.percentage_check)
        
        format_layout.addWidget(QLabel("小数位数:"))
        self.decimals_spin = QSpinBox()
        self.decimals_spin.setRange(0, 10)
        self.decimals_spin.setValue(2)
        format_layout.addWidget(self.decimals_spin)
        
        format_group.setLayout(format_layout)
        layout.addWidget(format_group)
        
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        self._is_validating = False

    def insert_column_into_formula(self, item):
        """双击列表项时，将列名插入公式"""
        display_name = item.text()
        internal_name = self.column_map.get(display_name, "")
        if internal_name:
            self.formula_edit.insertPlainText(f"{{{internal_name}}}")

    def validate_formula(self):
        """实时验证公式中的列名并添加下划线"""
        if self._is_validating:
            return
        
        self._is_validating = True
        
        cursor = self.formula_edit.textCursor()
        original_pos = cursor.position()

        # 1. 清除所有现有格式
        cursor.select(QTextCursor.SelectionType.Document)
        default_format = QTextCharFormat()
        cursor.setCharFormat(default_format)
        
        # 2. 查找并格式化所有匹配的列名
        text = self.formula_edit.toPlainText()
        underline_format = QTextCharFormat()
        underline_format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SingleUnderline)

        for match in re.finditer(r'\{([^}]+)\}', text):
            column_name = match.group(1)
            if column_name in self.internal_column_names:
                start_pos = match.start()
                end_pos = match.end()
                
                cursor.setPosition(start_pos)
                cursor.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
                cursor.mergeCharFormat(underline_format)

        # 恢复光标位置
        cursor.setPosition(original_pos)
        self.formula_edit.setTextCursor(cursor)
        
        self._is_validating = False

    def get_data(self):
        """获取输入的列名、公式和格式"""
        return (
            self.name_edit.text(), 
            self.formula_edit.toPlainText(),
            self.percentage_check.isChecked(),
            self.decimals_spin.value(),
            self.display_name_edit.text().strip()  # 返回显示名
        )

    def set_data(self, name, formula, as_percentage=False, decimals=2, display_name=''):
        """用于编辑时设置初始数据"""
        self.name_edit.setText(name)
        self.formula_edit.setText(formula)
        self.percentage_check.setChecked(as_percentage)
        self.decimals_spin.setValue(decimals)
        self.display_name_edit.setText(display_name)
        self.validate_formula()
