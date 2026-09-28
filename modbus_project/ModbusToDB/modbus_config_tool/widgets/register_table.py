"""寄存器表格控件模块"""

from PyQt6.QtCore import Qt, pyqtSignal, QEvent, QMimeData
from PyQt6.QtWidgets import (
    QTableWidget, QHeaderView, QSpinBox, QLineEdit, QComboBox,
    QPushButton, QAbstractItemView, QMessageBox, QApplication
)
from PyQt6.QtGui import QDrag


class NoWheelSpinBox(QSpinBox):
    """禁用鼠标滚轮修改的 SpinBox，只能通过键盘或点击箭头修改数值"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        # 完全拦截滚轮事件，不传递给基类，值不会改变
        event.accept()


class NoWheelComboBox(QComboBox):
    """禁用鼠标滚轮修改的 ComboBox，只能通过点击展开选择"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event):
        # 完全拦截滚轮事件，不传递给基类，选项不会改变
        event.accept()

from ..constants import STYLE_INFO
from ..utils import clean_field_name, update_button_style
from ..dialogs.conversion import BoolConversionDialog, ConversionDialog
from ..dialogs.deduplication import DeduplicationDialog
from ..dialogs.accumulation import AccumulationDialog
from ..dialogs.calculation import CalculationDialog


class RegisterTableWidget(QTableWidget):
    """自定义寄存器表格控件"""
    configChanged = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(0, 11, parent)  # 增加一列用于四则运算配置
        self.setHorizontalHeaderLabels([
            "寄存器地址", "字段名*", "数据类型", "长度", "中文描述", "单位", "转换配置", "去重配置", "累加配置", "四则运算", "备注"
        ])

        # 存储当前设备引用
        self.current_device = None
        self.all_devices = []  # 存储所有设备列表，用于跨设备重置配置
        
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(9, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(10, QHeaderView.ResizeMode.Stretch)
        
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragDropOverwriteMode(False)
        self.setDropIndicatorShown(True)
        self.viewport().setAcceptDrops(True)
        self._drag_start_pos = None
        self.row_global_dedup_flags = {}
        self.viewport().installEventFilter(self)
        
        # 存储转换配置、去重配置、累加配置和四则运算配置
        self.conversion_configs = {}
        self.deduplication_configs = {}
        self.accumulation_configs = {}
        self.calculation_configs = {}

    def eventFilter(self, obj, event):
        """捕获viewport事件，确保点击行内控件也能拖拽"""
        if obj == self.viewport():
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_start_pos = event.pos()
            elif event.type() == QEvent.Type.MouseMove and (event.buttons() & Qt.MouseButton.LeftButton) and self._drag_start_pos:
                distance = (event.pos() - self._drag_start_pos).manhattanLength()
                if distance >= QApplication.startDragDistance():
                    start_row = self.rowAt(self._drag_start_pos.y())
                    if start_row >= 0:
                        self._start_row_drag(start_row)
                        return True
        return super().eventFilter(obj, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat("application/x-register-row"):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat("application/x-register-row"):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        """支持拖拽行以调整数据库列顺序"""
        if not event.mimeData().hasFormat("application/x-register-row"):
            super().dropEvent(event)
            return

        rows_data = self._snapshot_rows()
        if not rows_data:
            event.accept()
            return

        source_row = int(bytes(event.mimeData().data("application/x-register-row")).decode())
        try:
            drop_pos = event.position().toPoint()
        except AttributeError:
            drop_pos = event.pos()
        target_row = self.rowAt(drop_pos.y())
        if target_row == -1:
            target_row = self.rowCount() - 1

        if target_row == source_row:
            event.accept()
            return

        moved = rows_data.pop(source_row)
        rows_data.insert(target_row, moved)
        self._restore_rows(rows_data)
        self.selectRow(target_row)
        self.configChanged.emit()
        self._drag_start_pos = None
        event.acceptProposedAction()

    def _start_row_drag(self, row):
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData("application/x-register-row", str(row).encode())
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)
        self._drag_start_pos = None

    def _snapshot_rows(self):
        """按当前顺序采集表格数据，用于重排"""
        rows_data = []
        for row in range(self.rowCount()):
            addr_spin = self.cellWidget(row, 0)
            name_input = self.cellWidget(row, 1)
            type_combo = self.cellWidget(row, 2)
            len_spin = self.cellWidget(row, 3)
            desc_input = self.cellWidget(row, 4)
            unit_input = self.cellWidget(row, 5)
            note_input = self.cellWidget(row, 10)  # 备注现在是第11列

            row_data = {
                "address": addr_spin.value() if addr_spin else 40001,
                "name": name_input.text() if name_input else "",
                "type": type_combo.currentText() if type_combo else "BOOL",
                "length": len_spin.value() if len_spin else 10,
                "description": desc_input.text() if desc_input else "",
                "unit": unit_input.text() if unit_input else "",
                "note": note_input.text() if note_input else ""
            }

            if row in self.conversion_configs:
                row_data["conversion"] = self.conversion_configs[row]
            if row in self.deduplication_configs:
                row_data["deduplication"] = self.deduplication_configs[row]
            if row in self.accumulation_configs:
                row_data["accumulation"] = self.accumulation_configs[row]
            if row in self.calculation_configs:
                row_data["calculation"] = self.calculation_configs[row]
            if self.row_global_dedup_flags.get(row, False):
                row_data["_has_global_deduplication"] = True

            rows_data.append(row_data)

        return rows_data

    def _restore_rows(self, rows_data):
        """根据数据重建表格"""
        self.setRowCount(0)
        self.conversion_configs.clear()
        self.deduplication_configs.clear()
        self.accumulation_configs.clear()
        self.calculation_configs.clear()
        self.row_global_dedup_flags.clear()

        for row_data in rows_data:
            new_row = self.add_register_row(row_data)
            self.row_global_dedup_flags[new_row] = row_data.get("_has_global_deduplication", False)
        
    def add_register_row(self, reg_data=None):
        """添加一行寄存器配置"""
        row = self.rowCount()
        self.insertRow(row)
        
        # 寄存器地址
        addr_spin = NoWheelSpinBox()
        addr_spin.setRange(40001, 49999)
        addr_spin.setValue(reg_data.get("address", 40001) if reg_data else 40001)
        self.setCellWidget(row, 0, addr_spin)
        
        # 字段名（必填）
        name_input = QLineEdit()
        if reg_data and "name" in reg_data:
            name_input.setText(reg_data["name"])
        else:
            name_input.setPlaceholderText("必填项，如：temperature")
        self.setCellWidget(row, 1, name_input)
        
        # 数据类型 - 添加BOOL类型
        type_combo = NoWheelComboBox()
        type_combo.addItems(["INT16", "INT32", "FLOAT32", "STRING", "BOOL", "UINT16", "UINT32", "FLOAT64"])
        if reg_data:
            type_combo.setCurrentText(reg_data.get("type", "BOOL"))
        self.setCellWidget(row, 2, type_combo)
        
        # 长度（仅STRING/RAW_BYTES可用）
        len_spin = NoWheelSpinBox()
        len_spin.setRange(1, 100)
        len_spin.setValue(reg_data.get("length", 10) if reg_data else 10)
        len_spin.setEnabled(reg_data.get("type", "BOOL") in ("STRING", "RAW_BYTES") if reg_data else False)
        self.setCellWidget(row, 3, len_spin)
        
        # 中文描述
        desc_input = QLineEdit()
        if reg_data:
            desc_input.setText(reg_data.get("description", ""))
        desc_input.setPlaceholderText("如：温度、压力等")
        self.setCellWidget(row, 4, desc_input)
        
        # 单位
        unit_input = QLineEdit()
        if reg_data:
            unit_input.setText(reg_data.get("unit", ""))
        unit_input.setPlaceholderText("如：°C、MPa等")
        self.setCellWidget(row, 5, unit_input)
        
        # 转换配置按钮
        conv_btn = QPushButton("配置转换")
        conv_btn.clicked.connect(lambda: self.open_conversion_dialog(row))
        self.setCellWidget(row, 6, conv_btn)
        self.update_conversion_button(row, reg_data)

        # 去重配置按钮
        dedup_btn = QPushButton("配置去重")
        dedup_btn.clicked.connect(lambda: self.open_deduplication_dialog(row))
        self.setCellWidget(row, 7, dedup_btn)
        self.update_deduplication_button(row, reg_data)

        # 累加配置按钮
        acc_btn = QPushButton("配置累加")
        acc_btn.clicked.connect(lambda: self.open_accumulation_dialog(row))
        self.setCellWidget(row, 8, acc_btn)
        self.update_accumulation_button(row, reg_data)

        # 四则运算配置按钮
        calc_btn = QPushButton("配置运算")
        calc_btn.clicked.connect(lambda: self.open_calculation_dialog(row))
        self.setCellWidget(row, 9, calc_btn)
        self.update_calculation_button(row, reg_data)
        
        # 备注
        note_input = QLineEdit()
        if reg_data:
            note_input.setText(reg_data.get("note", ""))
        note_input.setPlaceholderText("可填写额外信息")
        self.setCellWidget(row, 10, note_input)
        
        # 存储配置
        if reg_data and "conversion" in reg_data:
            self.conversion_configs[row] = reg_data["conversion"]
        
        if reg_data and "deduplication" in reg_data:
            self.deduplication_configs[row] = reg_data["deduplication"]
        
        if reg_data and "accumulation" in reg_data:
            self.accumulation_configs[row] = reg_data["accumulation"]
        
        if reg_data and "calculation" in reg_data:
            self.calculation_configs[row] = reg_data["calculation"]

        # 记录全局去重标记
        self.row_global_dedup_flags[row] = bool(reg_data.get("_has_global_deduplication", False)) if reg_data else False
        
        # 连接信号
        def update_data():
            self.configChanged.emit()

        addr_spin.valueChanged.connect(update_data)
        name_input.textChanged.connect(update_data)
        # 使用 currentIndexChanged 替代 currentTextChanged (PyQt6 兼容性)
        type_combo.currentIndexChanged.connect(lambda: self.update_length_enabled(type_combo.currentText(), row))
        type_combo.currentIndexChanged.connect(update_data)
        len_spin.valueChanged.connect(update_data)
        desc_input.textChanged.connect(update_data)
        unit_input.textChanged.connect(update_data)
        note_input.textChanged.connect(update_data)
        
        # 初始化长度控件状态
        self.update_length_enabled(type_combo.currentText(), row)
        
        return row
    
    def update_conversion_button(self, row, reg_data=None):
        """更新转换配置按钮状态"""
        btn = self.cellWidget(row, 6)
        if not btn:
            return
        
        has_real_conversion = False
        if reg_data and "conversion" in reg_data:
            conv = reg_data["conversion"]
            has_real_conversion = bool(conv.get("scaling") or conv.get("encoding_conversion") or conv.get("value_mapping"))
        
        update_button_style(btn, has_real_conversion, "已配置", "配置转换")
    
    def update_deduplication_button(self, row, reg_data=None):
        """更新去重配置按钮状态"""
        btn = self.cellWidget(row, 7)
        if not btn:
            return
        
        has_deduplication = reg_data and "deduplication" in reg_data and reg_data["deduplication"].get("enabled", False)
        update_button_style(btn, has_deduplication, "已配置", "配置去重", STYLE_INFO)
    
    def open_conversion_dialog(self, row):
        """打开转换配置对话框"""
        reg_data = self.get_register_data(row)
        if reg_data is None:
            QMessageBox.warning(self.parent(), "警告", "请先填写字段名")
            return

        # 添加当前行的转换配置
        if row in self.conversion_configs:
            reg_data["conversion"] = self.conversion_configs[row]

        # 获取同分组的所有寄存器
        all_registers = []
        current_group_name = None
        if self.current_device:
            current_group_name = self.current_device.get("group_name", None)
            for r in range(self.rowCount()):
                other_reg = self.get_register_data(r)
                if other_reg and r != row:  # 排除当前行
                    all_registers.append(other_reg)

        # 根据数据类型选择不同的对话框
        data_type = reg_data.get("type", "UINT16").upper()

        if data_type == "BOOL":
            dialog = BoolConversionDialog(reg_data, self, all_registers, current_group_name)
        else:
            # 非 BOOL 类型使用通用转换对话框（支持缩放/编码/映射）
            dialog = ConversionDialog(reg_data, self, all_registers, current_group_name)

        if dialog.exec():
            conversion_config = dialog.get_conversion_config()
            btn = self.cellWidget(row, 6)
            if conversion_config:
                update_button_style(btn, True, "已配置", "配置转换")
                self.conversion_configs[row] = conversion_config

                # 如果用户选择应用到同分组,则批量应用配置
                if dialog.should_apply_to_group():
                    self._apply_conversion_to_group(reg_data, conversion_config, row)
            else:
                update_button_style(btn, False, "已配置", "配置转换")
                if row in self.conversion_configs:
                    del self.conversion_configs[row]
            self.configChanged.emit()

    def _apply_conversion_to_group(self, source_reg_data, conversion_config, source_row):
        """将转换配置应用到同分组的其他寄存器"""
        if not self.current_device:
            return

        applied_count = 0
        for row in range(self.rowCount()):
            if row == source_row:
                continue  # 跳过源行

            reg_data = self.get_register_data(row)
            if not reg_data:
                continue

            # 为每个寄存器创建独立的转换配置(保留自己的字段名)
            import copy
            individual_config = copy.deepcopy(conversion_config)

            # 更新列名为当前寄存器的名称
            if "storage" in individual_config:
                storage = individual_config["storage"]
                base_name = reg_data.get("name", "")
                if base_name:
                    # 更新原始值列名
                    if storage.get("raw_column"):
                        storage["raw_column"] = f"{base_name}_raw"
                    # 更新转换值列名
                    if storage.get("value_column"):
                        # 根据转换类型使用不同的后缀
                        if individual_config.get("value_mapping"):
                            storage["value_column"] = f"{base_name}_cn"
                        elif individual_config.get("scaling"):
                            storage["value_column"] = f"{base_name}_scaled"
                        elif individual_config.get("encoding_conversion"):
                            storage["value_column"] = f"{base_name}_encoded"
                        else:
                            storage["value_column"] = f"{base_name}_converted"

            # 保存配置
            self.conversion_configs[row] = individual_config

            # 更新按钮状态
            btn = self.cellWidget(row, 6)
            if btn:
                update_button_style(btn, True, "已配置", "配置转换")

            applied_count += 1

        if applied_count > 0:
            # 显示提示信息
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self,
                "批量应用成功",
                f"✅ 已将转换配置应用到同分组的 {applied_count} 个寄存器\n\n"
                f"每个寄存器保留自己的字段名,但使用相同的转换规则。"
            )
    
    def open_deduplication_dialog(self, row):
        """打开去重配置对话框"""
        reg_data = self.get_register_data(row)
        if reg_data is None:
            QMessageBox.warning(self.parent(), "警告", "请先填写字段名")
            return

        # 添加当前行的去重配置
        if row in self.deduplication_configs:
            reg_data["deduplication"] = self.deduplication_configs[row]

        # 检查是否启用了全局去重
        if "_has_global_deduplication" in reg_data and reg_data["_has_global_deduplication"]:
            QMessageBox.warning(self.parent(), "注意",
                               "此设备已启用全局去重功能，单个寄存器的去重配置将被忽略。\n"
                               "如需配置单个寄存器去重，请先禁用全局去重功能。")
            return

        # 获取同分组的所有寄存器
        all_registers = []
        current_group_name = None
        if self.current_device:
            current_group_name = self.current_device.get("group_name", None)
            for r in range(self.rowCount()):
                other_reg = self.get_register_data(r)
                if other_reg and r != row:  # 排除当前行
                    all_registers.append(other_reg)

        dialog = DeduplicationDialog(reg_data, self, all_registers, current_group_name)

        if dialog.exec():
            deduplication_config = dialog.get_deduplication_config()
            btn = self.cellWidget(row, 7)
            if deduplication_config["enabled"]:
                update_button_style(btn, True, "已配置", "配置去重", STYLE_INFO)
                self.deduplication_configs[row] = deduplication_config

                # 如果用户选择应用到同分组,则批量应用配置
                if dialog.should_apply_to_group():
                    self._apply_deduplication_to_group(deduplication_config, row)
            else:
                update_button_style(btn, False, "已配置", "配置去重", STYLE_INFO)
                if row in self.deduplication_configs:
                    del self.deduplication_configs[row]
            self.configChanged.emit()

    def _apply_deduplication_to_group(self, deduplication_config, source_row):
        """将去重配置应用到同分组的其他寄存器"""
        if not self.current_device:
            return

        applied_count = 0
        for row in range(self.rowCount()):
            if row == source_row:
                continue  # 跳过源行

            reg_data = self.get_register_data(row)
            if not reg_data:
                continue

            # 为每个寄存器创建独立的去重配置(复制配置)
            import copy
            individual_config = copy.deepcopy(deduplication_config)

            # 保存配置
            self.deduplication_configs[row] = individual_config

            # 更新按钮状态
            btn = self.cellWidget(row, 7)
            if btn:
                update_button_style(btn, True, "已配置", "配置去重", STYLE_INFO)

            applied_count += 1

        if applied_count > 0:
            # 显示提示信息
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self,
                "批量应用成功",
                f"✅ 已将去重配置应用到同分组的 {applied_count} 个寄存器\n\n"
                f"每个寄存器使用相同的去重规则。"
            )
    
    def update_accumulation_button(self, row, reg_data=None):
        """更新累加配置按钮状态"""
        btn = self.cellWidget(row, 8)
        if not btn:
            return
        
        has_accumulation = reg_data and "accumulation" in reg_data and reg_data["accumulation"].get("enabled", False)
        update_button_style(btn, has_accumulation, "已配置", "配置累加", STYLE_INFO)
    
    def open_accumulation_dialog(self, row):
        """打开累加配置对话框"""
        reg_data = self.get_register_data(row)
        if reg_data is None:
            QMessageBox.warning(self.parent(), "警告", "请先填写字段名")
            return
        
        # 检查数据类型是否支持累加（只有数值类型可以累加）
        data_type = reg_data.get("type", "").upper()
        if data_type not in ("INT16", "INT32", "UINT16", "UINT32", "FLOAT32", "FLOAT64"):
            QMessageBox.warning(self.parent(), "警告", 
                               f"累加功能只支持数值类型，当前类型 {data_type} 不支持累加。")
            return
        
        # 添加当前行的累加配置
        if row in self.accumulation_configs:
            reg_data["accumulation"] = self.accumulation_configs[row]
        
        # 获取所有寄存器信息用于地址选择
        all_registers = []
        for r in range(self.rowCount()):
            other_reg = self.get_register_data(r)
            if other_reg:
                all_registers.append(other_reg)
        
        dialog = AccumulationDialog(reg_data, all_registers, self.current_device, self.all_devices, self)
        
        if dialog.exec():
            accumulation_config = dialog.get_accumulation_config()
            btn = self.cellWidget(row, 8)
            if accumulation_config.get("enabled", False):
                update_button_style(btn, True, "已配置", "配置累加", STYLE_INFO)
                self.accumulation_configs[row] = accumulation_config
            else:
                update_button_style(btn, False, "已配置", "配置累加", STYLE_INFO)
                if row in self.accumulation_configs:
                    del self.accumulation_configs[row]
            self.configChanged.emit()
    
    def update_calculation_button(self, row, reg_data=None):
        """更新四则运算配置按钮状态"""
        btn = self.cellWidget(row, 9)
        if not btn:
            return
        
        has_calculation = reg_data and "calculation" in reg_data and reg_data["calculation"].get("operations")
        update_button_style(btn, has_calculation, "已配置", "配置运算", STYLE_INFO)
    
    def open_calculation_dialog(self, row):
        """打开四则运算配置对话框"""
        reg_data = self.get_register_data(row)
        if reg_data is None:
            QMessageBox.warning(self.parent(), "警告", "请先填写字段名")
            return
        
        # 添加当前行的四则运算配置
        if row in self.calculation_configs:
            reg_data["calculation"] = self.calculation_configs[row]
        
        # 获取所有寄存器信息用于运算
        all_registers = []
        for r in range(self.rowCount()):
            other_reg = self.get_register_data(r)
            if other_reg:
                all_registers.append(other_reg)
        
        dialog = CalculationDialog(all_registers, reg_data, self)
        
        if dialog.exec():
            calculation_config = dialog.get_calculation_config()
            btn = self.cellWidget(row, 9)
            if calculation_config:
                update_button_style(btn, True, "已配置", "配置运算", STYLE_INFO)
                self.calculation_configs[row] = calculation_config
            else:
                update_button_style(btn, False, "已配置", "配置运算", STYLE_INFO)
                if row in self.calculation_configs:
                    del self.calculation_configs[row]
            self.configChanged.emit()
    
    def get_conversion_config(self, row):
        """获取指定行的转换配置"""
        return self.conversion_configs.get(row)
    
    def get_deduplication_config(self, row):
        """获取指定行的去重配置"""
        return self.deduplication_configs.get(row)
    
    def get_accumulation_config(self, row):
        """获取指定行的累加配置"""
        return self.accumulation_configs.get(row)
    
    def get_calculation_config(self, row):
        """获取指定行的四则运算配置"""
        return self.calculation_configs.get(row)
    
    def update_length_enabled(self, data_type, row=None):
        """更新长度控件启用状态"""
        if row is None:
            row = self.currentRow()
        if row < 0:
            return
        
        len_spin = self.cellWidget(row, 3)
        if len_spin:
            len_spin.setEnabled(data_type in ("STRING", "RAW_BYTES"))
    
    def get_register_data(self, row):
        """获取指定行的寄存器数据"""
        addr_spin = self.cellWidget(row, 0)
        name_input = self.cellWidget(row, 1)
        type_combo = self.cellWidget(row, 2)
        len_spin = self.cellWidget(row, 3)
        desc_input = self.cellWidget(row, 4)
        unit_input = self.cellWidget(row, 5)
        note_input = self.cellWidget(row, 9)  # 备注现在是第10列
        
        data = {
            "address": addr_spin.value() if addr_spin else 40001,
            "type": type_combo.currentText() if type_combo else "BOOL"
        }
        
        # 字段名（必填，手动填写）
        name = name_input.text().strip() if name_input else ""
        if not name:
            return None
        data["name"] = clean_field_name(name)
        
        # 长度（仅对STRING/RAW_BYTES）
        if data["type"] in ("STRING", "RAW_BYTES"):
            data["length"] = len_spin.value() if len_spin else 10
        
        # 描述
        desc = desc_input.text().strip() if desc_input else ""
        if desc:
            data["description"] = desc
        
        # 单位
        unit = unit_input.text().strip() if unit_input else ""
        if unit:
            data["unit"] = unit
        
        # 备注
        note = note_input.text().strip() if note_input else ""
        if note:
            data["note"] = note
        
        # 转换配置
        if row in self.conversion_configs:
            data["conversion"] = self.conversion_configs[row]
        
        # 去重配置
        if row in self.deduplication_configs:
            data["deduplication"] = self.deduplication_configs[row]
        
        # 累加配置
        if row in self.accumulation_configs:
            data["accumulation"] = self.accumulation_configs[row]
        
        # 四则运算配置
        if row in self.calculation_configs:
            data["calculation"] = self.calculation_configs[row]

        # 全局去重标记（用于弹窗提示）
        if self.row_global_dedup_flags.get(row, False):
            data["_has_global_deduplication"] = True
        
        return data
    
    def load_registers(self, device, all_devices=None):
        """加载寄存器配置

        Args:
            device: 当前设备配置
            all_devices: 所有设备的列表，用于跨设备重置配置
        """
        import copy

        self.setRowCount(0)
        self.conversion_configs.clear()
        self.deduplication_configs.clear()
        self.accumulation_configs.clear()
        self.calculation_configs.clear()
        self.row_global_dedup_flags.clear()

        # 保存当前设备引用和所有设备列表
        self.current_device = device
        self.all_devices = all_devices if all_devices else [device]  # 如果未提供，默认只包含当前设备

        if not device or "registers" not in device:
            return

        # 检查是否启用了全局去重
        has_global_dedup = "global_deduplication" in device and device["global_deduplication"].get("enabled", False)

        for reg in device["registers"]:
            # 使用深拷贝以确保嵌套字典（如calculation配置）也被正确复制
            reg_data = copy.deepcopy(reg)
            if has_global_dedup:
                reg_data["_has_global_deduplication"] = True
            self.add_register_row(reg_data)
