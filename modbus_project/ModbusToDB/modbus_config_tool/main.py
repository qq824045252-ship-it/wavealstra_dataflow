"""主窗口模块"""

import sys
import os
import json
import time
import threading
import queue
import taos
from PyQt6.QtWidgets import (
    QMainWindow, QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QFormLayout, QLineEdit, QSpinBox, QCheckBox,
    QTreeWidget, QTreeWidgetItem, QPushButton, QTabWidget, QLabel, QTextEdit,
    QMessageBox, QFileDialog, QMenu, QInputDialog, QDialog, QDialogButtonBox, QComboBox, QRadioButton, QButtonGroup,
    QAbstractItemView, QListWidget, QSystemTrayIcon
)
from PyQt6.QtGui import QFont, QAction, QIcon, QPixmap, QPainter, QColor, QBrush
from PyQt6.QtCore import Qt, QPoint, pyqtSignal

from .constants import (
    CONFIG_FILE, DEVICE_INFO_FIELDS, STRING_TYPES,
    CONDITION_TYPE_EN_TO_CN
)
from .utils import (
    confirm_dialog, find_register_by_address, get_register_span,
    check_register_overlap
)
from .widgets.device_info import DeviceInfoWidget
from .widgets.register_table import RegisterTableWidget
from .dialogs.global_dedup import GlobalDeduplicationDialog
from .dialogs.batch_number import BatchNumberGeneratorDialog
from modbus_collector.utils import validate_sql_identifier


# ==================== 表合并配置相关类 ====================

class MergeTaskDialog(QDialog):
    """合并任务编辑对话框"""

    def __init__(self, parent, task_data=None, db_config=None):
        super().__init__(parent)
        self.setWindowTitle("编辑合并任务")
        self.setMinimumWidth(500)
        self.db_config = db_config or {}
        self.table_list = []

        layout = QVBoxLayout(self)

        # 表单
        form_layout = QFormLayout()

        self.name_input = QLineEdit()
        self.desc_input = QLineEdit()

        # 源表1 - 下拉框 + 刷新按钮
        table1_layout = QHBoxLayout()
        self.table1_combo = QComboBox()
        self.table1_combo.setEditable(True)
        self.refresh_table1_btn = QPushButton("刷新")
        self.refresh_table1_btn.clicked.connect(lambda: self.load_tables(self.table1_combo))
        table1_layout.addWidget(self.table1_combo)
        table1_layout.addWidget(self.refresh_table1_btn)

        # 源表2 - 下拉框 + 刷新按钮
        table2_layout = QHBoxLayout()
        self.table2_combo = QComboBox()
        self.table2_combo.setEditable(True)
        self.refresh_table2_btn = QPushButton("刷新")
        self.refresh_table2_btn.clicked.connect(lambda: self.load_tables(self.table2_combo))
        table2_layout.addWidget(self.table2_combo)
        table2_layout.addWidget(self.refresh_table2_btn)

        self.target_input = QLineEdit()
        self.enabled_checkbox = QCheckBox("启用此合并任务")
        self.enabled_checkbox.setChecked(True)

        form_layout.addRow("任务名称:", self.name_input)
        form_layout.addRow("描述:", self.desc_input)
        form_layout.addRow("源表1:", table1_layout)
        form_layout.addRow("源表2:", table2_layout)
        form_layout.addRow("目标表:", self.target_input)
        form_layout.addRow("", self.enabled_checkbox)

        layout.addLayout(form_layout)

        # 按钮
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # 如果有数据，填充
        if task_data:
            self.name_input.setText(task_data.get('name', ''))
            self.desc_input.setText(task_data.get('description', ''))
            self.table1_combo.addItem(task_data.get('source_table1', ''))
            self.table2_combo.addItem(task_data.get('source_table2', ''))
            self.table1_combo.setCurrentText(task_data.get('source_table1', ''))
            self.table2_combo.setCurrentText(task_data.get('source_table2', ''))
            self.target_input.setText(task_data.get('target_table', ''))
            self.enabled_checkbox.setChecked(task_data.get('enabled', True))
        else:
            # 新增任务时添加空选项
            self.table1_combo.addItem("")
            self.table2_combo.addItem("")

    def load_tables(self, combo_box):
        """从数据库加载表列表"""
        try:
            # 连接数据库
            try:
                from taos.connection import TaosConnection
                conn = TaosConnection(
                    host=self.db_config.get('ip', 'localhost'),
                    port=self.db_config.get('port', 6030),
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME')
                )
            except ImportError:
                # 兼容旧版本或不同的包结构
                import taos
                conn = taos.connect(
                    host=self.db_config.get('ip', 'localhost'),
                    port=self.db_config.get('port', 6030),
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME')
                )

            # 切换到数据库
            database = self.db_config.get('database', 'modbusdb')
            database = validate_sql_identifier(database)
            conn.execute(f"USE {database}")

            # 获取所有表
            result = conn.query("SHOW TABLES")
            tables = [row[0] for row in result]

            # 保存当前选中的值
            current_text = combo_box.currentText()

            # 清空并重新填充
            combo_box.clear()
            combo_box.addItem("")  # 添加空选项
            for table in sorted(tables):
                combo_box.addItem(table)

            # 恢复之前选中的值
            if current_text:
                index = combo_box.findText(current_text)
                if index >= 0:
                    combo_box.setCurrentIndex(index)
                else:
                    combo_box.setCurrentText(current_text)

            conn.close()

        except Exception as e:
            QMessageBox.warning(self, "警告", f"加载表列表失败：{e}\n请检查数据库配置")

    def get_data(self):
        """获取对话框数据"""
        return {
            'name': self.name_input.text(),
            'description': self.desc_input.text(),
            'source_table1': self.table1_combo.currentText(),
            'source_table2': self.table2_combo.currentText(),
            'target_table': self.target_input.text(),
            'enabled': self.enabled_checkbox.isChecked()
        }



class ModbusConfigTool(QMainWindow):
    # 信号：配置文件已更改（外部可以连接以响应）
    config_file_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Modbus 通信配置工具 v4.5（新增四则运算功能）")
        self.resize(1400, 900)
        
        # ===== 配置修改状态跟踪 =====
        self._config_modified = False  # 标记配置是否被修改
        self._last_save_time = 0  # 上次保存时间戳

        font = QFont("Microsoft YaHei", 10)
        QApplication.setFont(font)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # ========== 上部：主内容区 ==========
        content_widget = QWidget()
        content_layout = QHBoxLayout(content_widget)
        
        # 左侧：设备管理 + 数据库配置
        left_layout = QVBoxLayout()

        # 配置文件选择
        config_file_group = QGroupBox("配置文件")
        config_file_layout = QHBoxLayout()
        self.config_file_combo = QComboBox()
        self.config_file_combo.setMinimumWidth(250)
        self.config_file_combo.currentIndexChanged.connect(self.on_config_file_changed)
        self.refresh_files_btn = QPushButton("🔄 刷新")
        self.refresh_files_btn.clicked.connect(self.refresh_config_files)
        config_file_layout.addWidget(QLabel("选择配置:"))
        config_file_layout.addWidget(self.config_file_combo)
        config_file_layout.addWidget(self.refresh_files_btn)
        config_file_group.setLayout(config_file_layout)
        left_layout.addWidget(config_file_group)

        # 数据库配置
        db_group = QGroupBox("数据库配置（TDengine）")
        db_layout = QFormLayout()
        self.db_ip_input = QLineEdit()
        self.db_ip_input.setPlaceholderText("例如：192.0.2.230")
        self.db_port_input = QSpinBox()
        self.db_port_input.setRange(1, 65535)
        self.db_port_input.setValue(6030)
        self.db_database_input = QLineEdit()
        self.db_database_input.setPlaceholderText("例如：modbusdb")
        self.db_database_input.setText("modbusdb")
        
        self.default_store_raw = QCheckBox("默认存储原始值")
        self.default_store_raw.setChecked(True)
        db_layout.addRow("IP地址:", self.db_ip_input)
        db_layout.addRow("端口号:", self.db_port_input)
        db_layout.addRow("数据库名:", self.db_database_input)

        # 默认存储原始值 + 测试连接按钮放在同一行
        store_raw_test_layout = QHBoxLayout()
        store_raw_test_layout.addWidget(self.default_store_raw)
        store_raw_test_layout.addSpacing(20)
        self.test_db_btn = QPushButton("🔌 测试连接")
        self.test_db_btn.setStyleSheet("font-weight: bold; background-color: #FF9800; color: white;")
        self.test_db_btn.clicked.connect(self.test_database_connection)
        store_raw_test_layout.addWidget(self.test_db_btn)
        self.db_status_label = QLabel("")
        store_raw_test_layout.addWidget(self.db_status_label)
        store_raw_test_layout.addStretch()
        db_layout.addRow("", store_raw_test_layout)
        
        db_group.setLayout(db_layout)
        left_layout.addWidget(db_group)

        # 设备树形列表
        device_group = QGroupBox("Modbus 设备管理")
        device_layout = QVBoxLayout()

        # 创建树形控件
        self.device_tree = QTreeWidget()
        self.device_tree.setHeaderLabels(["设备名称"])
        self.device_tree.setMinimumWidth(280)
        self.device_tree.setAlternatingRowColors(True)
        self.device_tree.setRootIsDecorated(True)
        self.device_tree.setDragEnabled(True)
        self.device_tree.setAcceptDrops(True)
        self.device_tree.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)

        # 连接信号
        self.device_tree.currentItemChanged.connect(self.on_tree_selection_changed)
        self.device_tree.itemChanged.connect(self.on_tree_item_changed)
        self.device_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.device_tree.customContextMenuRequested.connect(self.show_tree_context_menu)

        device_layout.addWidget(self.device_tree)

        # 按钮布局
        btn_layout = QHBoxLayout()
        add_group_btn = QPushButton("➕ 添加分组")
        add_group_btn.clicked.connect(self.add_group)
        add_device_btn = QPushButton("➕ 添加设备")
        add_device_btn.clicked.connect(self.add_device)
        del_btn = QPushButton("🗑️ 删除")
        del_btn.clicked.connect(self.delete_selected_item)
        rename_btn = QPushButton("🔄 重命名")
        rename_btn.clicked.connect(self.rename_selected_item)

        btn_layout.addWidget(add_group_btn)
        btn_layout.addWidget(add_device_btn)
        btn_layout.addWidget(del_btn)
        btn_layout.addWidget(rename_btn)
        device_layout.addLayout(btn_layout)

        device_group.setLayout(device_layout)
        left_layout.addWidget(device_group)

        content_layout.addLayout(left_layout, 1)

        # ========== 右侧：设备详细配置 ==========
        right_widget = QTabWidget()
        
        self.device_info_widget = DeviceInfoWidget()
        self.device_info_widget.connectionInfoChanged.connect(self.on_connection_info_changed)
        self.device_info_widget.deviceInfoChanged.connect(self.mark_config_modified)
        right_widget.addTab(self.device_info_widget, "📋 设备信息")
        
        # 寄存器配置标签页
        reg_tab = QWidget()
        reg_layout = QVBoxLayout(reg_tab)
        
        reg_group = QGroupBox("寄存器配置（支持增强全局去重功能）")
        reg_group_layout = QVBoxLayout()
        
        # 全局去重按钮
        global_dedup_layout = QHBoxLayout()
        global_dedup_btn = QPushButton("⚙️ 配置全局去重（多条件）")
        global_dedup_btn.clicked.connect(self.open_global_deduplication_dialog)
        self.global_dedup_status = QLabel("未配置")
        self.global_dedup_status.setStyleSheet("color: #666; font-style: italic;")
        global_dedup_layout.addWidget(global_dedup_btn)
        global_dedup_layout.addWidget(self.global_dedup_status)
        global_dedup_layout.addStretch()
        reg_group_layout.addLayout(global_dedup_layout)
        
        # 批号生成配置按钮
        batch_number_layout = QHBoxLayout()
        batch_number_btn = QPushButton("📊 配置批号生成")
        batch_number_btn.clicked.connect(self.open_batch_number_generator_dialog)
        self.batch_number_status = QLabel("未配置")
        self.batch_number_status.setStyleSheet("color: #666; font-style: italic;")
        batch_number_layout.addWidget(batch_number_btn)
        batch_number_layout.addWidget(self.batch_number_status)
        batch_number_layout.addStretch()
        reg_group_layout.addLayout(batch_number_layout)
        
        hint_label = QLabel("注：字段名为必填项，将作为数据库列名使用（英文字母、数字、下划线）")
        hint_label.setStyleSheet("color: #666666; font-size: 12px; padding: 5px;")
        reg_group_layout.addWidget(hint_label)


        
        self.reg_table = RegisterTableWidget()
        self.reg_table.configChanged.connect(self.on_register_data_changed)
        reg_group_layout.addWidget(self.reg_table)
        
        calc_hint = QLabel("📝 数据处理功能说明：\n" +
                          "• 数据去重：BOOL类型只存储状态变化、数值类型可设置阈值、支持全局多条件去重\n" +
                          "• 数据累加：可选择任意寄存器地址进行累加，支持连续累加/变化累加/增量累加\n" +
                          "• 累加功能：每多一个累加地址，就多一列数据，每列只针对一个地址累加\n" +
                          "• 四则运算：支持寄存器之间或与常量进行加减乘除运算，可多步运算\n" +
                          "• 批号生成：支持自动递增、时间戳+序号等多种格式\n" +
                          "• 点击相应按钮进行详细配置")
        calc_hint.setStyleSheet("color: #007acc; font-size: 12px; padding: 5px; background-color: #f0f8ff; border: 1px solid #d0e8ff; border-radius: 4px;")
        calc_hint.setWordWrap(True)
        reg_group_layout.addWidget(calc_hint)
        
        reg_btn_layout = QHBoxLayout()
        add_reg_btn = QPushButton("➕ 添加寄存器")
        add_reg_btn.clicked.connect(self.add_register)
        del_reg_btn = QPushButton("🗑️ 删除寄存器")
        del_reg_btn.clicked.connect(self.delete_register)
        move_up_btn = QPushButton("⬆️ 上移")
        move_up_btn.clicked.connect(lambda: self.move_register_row(-1))
        move_down_btn = QPushButton("⬇️ 下移")
        move_down_btn.clicked.connect(lambda: self.move_register_row(1))
        clear_conv_btn = QPushButton("🗑️ 清除所有转换")
        clear_conv_btn.clicked.connect(self.clear_all_conversions)
        clear_dedup_btn = QPushButton("🗑️ 清除所有去重")
        clear_dedup_btn.clicked.connect(self.clear_all_deduplications)
        clear_acc_btn = QPushButton("🗑️ 清除所有累加")
        clear_acc_btn.clicked.connect(self.clear_all_accumulations)
        clear_calc_btn = QPushButton("🗑️ 清除所有运算")
        clear_calc_btn.clicked.connect(self.clear_all_calculations)
        clear_global_dedup_btn = QPushButton("🗑️ 清除全局去重")
        clear_global_dedup_btn.clicked.connect(self.clear_global_deduplication)
        
        reg_btn_layout.addWidget(add_reg_btn)
        reg_btn_layout.addWidget(del_reg_btn)
        reg_btn_layout.addWidget(move_up_btn)
        reg_btn_layout.addWidget(move_down_btn)
        reg_btn_layout.addWidget(clear_conv_btn)
        reg_btn_layout.addWidget(clear_dedup_btn)
        reg_btn_layout.addWidget(clear_acc_btn)
        reg_btn_layout.addWidget(clear_calc_btn)
        reg_btn_layout.addWidget(clear_global_dedup_btn)
        reg_btn_layout.addStretch()
        
        reg_group_layout.addLayout(reg_btn_layout)
        reg_group.setLayout(reg_group_layout)
        reg_layout.addWidget(reg_group)
        
        right_widget.addTab(reg_tab, "⚙️ 寄存器")

        # ========== 表合并配置标签页 ==========
        merge_tab = QWidget()
        merge_layout = QVBoxLayout(merge_tab)

        # 基本配置
        merge_basic_group = QGroupBox("基本配置")
        merge_basic_layout = QFormLayout()
        self.merge_enabled_checkbox = QCheckBox("启用表合并功能")
        self.merge_interval_input = QSpinBox()
        self.merge_interval_input.setRange(1, 3600)
        self.merge_interval_input.setValue(1)
        self.merge_interval_input.setSuffix(" 秒")
        self.time_window_input = QSpinBox()
        self.time_window_input.setRange(1, 10000)
        self.time_window_input.setValue(100)
        self.time_window_input.setSuffix(" 毫秒")
        merge_basic_layout.addRow(self.merge_enabled_checkbox)
        merge_basic_layout.addRow("合并间隔:", self.merge_interval_input)
        merge_basic_layout.addRow("时间窗口:", self.time_window_input)
        merge_basic_group.setLayout(merge_basic_layout)
        merge_layout.addWidget(merge_basic_group)

        # 合并任务列表
        merge_tasks_group = QGroupBox("合并任务")
        merge_tasks_layout = QVBoxLayout()
        self.merge_list = QListWidget()
        self.merge_list.setMinimumHeight(200)
        merge_tasks_layout.addWidget(self.merge_list)

        # 按钮区
        merge_btn_layout = QHBoxLayout()
        self.add_merge_btn = QPushButton("添加合并任务")
        self.add_merge_btn.clicked.connect(self.add_merge_task)
        self.edit_merge_btn = QPushButton("编辑合并任务")
        self.edit_merge_btn.clicked.connect(self.edit_merge_task)
        self.remove_merge_btn = QPushButton("删除合并任务")
        self.remove_merge_btn.clicked.connect(self.remove_merge_task)
        merge_btn_layout.addWidget(self.add_merge_btn)
        merge_btn_layout.addWidget(self.edit_merge_btn)
        merge_btn_layout.addWidget(self.remove_merge_btn)
        merge_btn_layout.addStretch()
        merge_tasks_layout.addLayout(merge_btn_layout)

        merge_tasks_group.setLayout(merge_tasks_layout)
        merge_layout.addWidget(merge_tasks_group)

        # 说明文字
        merge_hint = QLabel("💡 提示：表合并配置将随 Modbus 配置一起保存到 modbus_config.json 文件中")
        merge_hint.setStyleSheet("color: #666; font-size: 11px; padding: 5px;")
        merge_layout.addWidget(merge_hint)

        # 存储表合并配置数据
        self.merge_config_data = {}

        right_widget.addTab(merge_tab, "🔗 表合并配置")

        # 预览标签页
        preview_tab = QWidget()
        preview_layout = QVBoxLayout(preview_tab)
        
        config_preview_group = QGroupBox("配置预览")
        config_preview_layout = QVBoxLayout()
        self.config_preview_text = QTextEdit()
        self.config_preview_text.setReadOnly(True)
        self.config_preview_text.setFont(QFont("Consolas", 10))
        config_preview_layout.addWidget(self.config_preview_text)
        config_preview_group.setLayout(config_preview_layout)
        
        preview_layout.addWidget(config_preview_group)
        right_widget.addTab(preview_tab, "👁️ 预览")
        
        content_layout.addWidget(right_widget, 2)
        
        main_layout.addWidget(content_widget, 1)

        # ========== 底部：保存/加载按钮 ==========
        bottom_widget = QWidget()
        bottom_layout = QHBoxLayout(bottom_widget)

        new_config_btn = QPushButton("📄 新建配置")
        new_config_btn.clicked.connect(self.new_config)
        save_as_btn = QPushButton("💾 另存为...")
        save_as_btn.clicked.connect(self.save_config_as)
        save_btn = QPushButton("💾 保存配置")
        save_btn.clicked.connect(self.save_config)
        load_btn = QPushButton("📂 加载配置")
        load_btn.clicked.connect(self.load_config)

        bottom_layout.addStretch()
        bottom_layout.addWidget(new_config_btn)
        bottom_layout.addWidget(save_as_btn)
        bottom_layout.addWidget(save_btn)
        bottom_layout.addWidget(load_btn)

        main_layout.addWidget(bottom_widget)

        self.devices = []
        self.current_device_index = -1

        # 初始化配置文件列表
        self.refresh_config_files()

        # 自动加载同级目录的第一个配置文件
        if self.config_file_combo.count() > 0:
            # 阻塞信号，避免在初始化时触发加载
            self.config_file_combo.blockSignals(True)

            # 优先加载 modbus_config.json，如果不存在则加载第一个文件
            found_default = False
            file_to_load = None
            for i in range(self.config_file_combo.count()):
                file_path = self.config_file_combo.itemData(i)
                if os.path.basename(file_path) == CONFIG_FILE:
                    self.config_file_combo.setCurrentIndex(i)
                    file_to_load = file_path
                    found_default = True
                    break

            if not found_default:
                # 没有找到默认配置文件，加载第一个
                self.config_file_combo.setCurrentIndex(0)
                file_to_load = self.config_file_combo.currentData()

            # 恢复信号
            self.config_file_combo.blockSignals(False)

            # 手动加载配置文件
            if file_to_load and os.path.exists(file_to_load):
                self.load_config_from_file(file_to_load)

    # ==================== 配置文件选择 ====================
    def get_script_dir(self):
        """获取程序根目录（支持PyInstaller打包后的exe）"""
        if getattr(sys, 'frozen', False):
            # PyInstaller打包后的exe运行
            return os.path.dirname(sys.executable)
        else:
            # 普通Python脚本运行（脚本所在目录的上级目录）
            script_dir = os.path.dirname(os.path.abspath(__file__))
            return os.path.dirname(script_dir)

    def refresh_config_files(self):
        """刷新配置文件列表（只扫描当前目录）"""
        current_dir = self.get_script_dir()

        # 只搜索当前目录下的所有json文件
        json_files = []
        if os.path.exists(current_dir):
            for f in os.listdir(current_dir):
                if f.endswith('.json'):
                    full_path = os.path.join(current_dir, f)
                    json_files.append(full_path)

        # 排序
        json_files = sorted(json_files)

        # 保存当前选中的文件
        current_file = self.config_file_combo.currentData()
        current_index = self.config_file_combo.currentIndex()

        # 阻塞信号，避免在刷新时触发加载
        self.config_file_combo.blockSignals(True)

        # 清空并重新填充
        self.config_file_combo.clear()
        for file_path in json_files:
            file_name = os.path.basename(file_path)
            self.config_file_combo.addItem(file_name, file_path)

        # 尝试恢复之前选中的文件
        if current_file:
            index = self.config_file_combo.findData(current_file)
            if index >= 0:
                self.config_file_combo.setCurrentIndex(index)
            elif current_index < self.config_file_combo.count():
                self.config_file_combo.setCurrentIndex(current_index)

        # 恢复信号
        self.config_file_combo.blockSignals(False)

    def set_current_config_file(self, file_path):
        """设置当前配置文件"""
        self.config_file_combo.blockSignals(True)
        for i in range(self.config_file_combo.count()):
            if self.config_file_combo.itemData(i) == file_path:
                self.config_file_combo.setCurrentIndex(i)
                break
            elif os.path.basename(self.config_file_combo.itemData(i)) == os.path.basename(file_path):
                self.config_file_combo.setCurrentIndex(i)
                break
        self.config_file_combo.blockSignals(False)

    def mark_config_modified(self, modified=True):
        """标记配置已修改状态"""
        self._config_modified = modified
        # 更新窗口标题显示修改状态
        title = "Modbus 通信配置工具 v4.5（新增四则运算功能）"
        if modified:
            title += " *"
        self.setWindowTitle(title)

    def mark_config_saved(self):
        """标记配置已保存，记录保存时间戳"""
        self._config_modified = False
        self._last_save_time = time.time()
        # 更新窗口标题
        self.setWindowTitle("Modbus 通信配置工具 v4.5（新增四则运算功能）")

    def on_config_file_changed(self, index):
        """配置文件选择变化时的处理（如果配置已修改，询问是否保存）"""
        # 忽略无效索引
        if index < 0:
            return
        
        # 检查是否有未保存的修改
        if self._config_modified:
            reply = QMessageBox.question(
                self, "未保存的修改",
                "当前配置已被修改，是否保存后再切换？\n\n选择「是」保存并切换\n选择「否」不保存直接切换\n选择「取消」留在当前配置",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                # 先保存当前配置
                self.save_config()
                # 保存后继续加载新配置
            elif reply == QMessageBox.StandardButton.Cancel:
                # 取消切换，恢复之前的选中项
                # 这里需要重新设置下拉框，避免信号循环
                return
            # 如果选择「否」，直接加载新配置（丢弃当前修改）
        
        file_path = self.config_file_combo.currentData()
        if file_path and os.path.exists(file_path):
            # 加载配置文件
            self.load_config_from_file(file_path)
            # 通知外部（例如主窗口）配置已改变
            try:
                self.config_file_changed.emit(file_path)
            except Exception as e:
                print(f"Config file change signal emit failed: {e}")

    # ==================== 数据库连接测试 ====================
    # 获取本机IP功能已移除

    def test_database_connection(self):
        """测试数据库连接（带超时）"""
        ip = self.db_ip_input.text().strip()
        port = self.db_port_input.value()
        
        if not ip:
            QMessageBox.warning(self, "警告", "请输入数据库IP地址")
            return
        
        self.db_status_label.setText("正在连接...")
        self.db_status_label.setStyleSheet("color: #2196F3;")
        self.test_db_btn.setEnabled(False)
        QApplication.processEvents()
        
        result_queue = queue.Queue()
        
        def connect_worker():
            try:
                try:
                    from taos.connection import TaosConnection
                    conn = TaosConnection(host=ip, port=port, user="root", password="CHANGE_ME")
                except ImportError:
                    import taos
                    conn = taos.connect(host=ip, port=port, user="root", password="CHANGE_ME")
                
                cursor = conn.cursor()
                cursor.execute("SELECT SERVER_VERSION()")
                version_info = cursor.fetchone()
                cursor.close()
                conn.close()
                result_queue.put(('success', version_info[0] if version_info else '未知'))
            except Exception as e:
                result_queue.put(('error', str(e)))
        
        connect_thread = threading.Thread(target=connect_worker, daemon=True)
        connect_thread.start()
        
        timeout = 5
        start_time = time.time()
        while connect_thread.is_alive() and (time.time() - start_time) < timeout:
            QApplication.processEvents()
            time.sleep(0.1)
        
        self.test_db_btn.setEnabled(True)
        
        if connect_thread.is_alive():
            self.db_status_label.setText("❌ 连接超时")
            self.db_status_label.setStyleSheet("color: #f44336; font-weight: bold;")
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
                self.db_status_label.setText(f"✅ 连接成功！版本: {data}")
                self.db_status_label.setStyleSheet("color: #4CAF50; font-weight: bold;")
                QMessageBox.information(self, "连接成功", 
                    f"成功连接到 TDengine 数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"服务器版本: {data}")
            else:
                self.db_status_label.setText("❌ 连接失败")
                self.db_status_label.setStyleSheet("color: #f44336; font-weight: bold;")
                QMessageBox.critical(self, "连接失败", 
                    f"无法连接到数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"错误信息: {data}\n\n"
                    f"请检查:\n"
                    f"1. IP地址和端口是否正确\n"
                    f"2. TDengine服务是否已启动\n"
                    f"3. 网络是否可达")
        except queue.Empty:
            self.db_status_label.setText("❌ 未知错误")
            self.db_status_label.setStyleSheet("color: #f44336; font-weight: bold;")

    # ==================== 设备操作 ====================
    def add_group(self):
        """添加新分组"""
        group_name, ok = QInputDialog.getText(self, "添加分组", "请输入分组名称:")
        if ok and group_name.strip():
            group_item = QTreeWidgetItem(self.device_tree)
            group_item.setText(0, f"📁 {group_name.strip()}")
            group_item.setData(0, Qt.ItemDataRole.UserRole, {"type": "group", "name": group_name.strip()})
            group_item.setFlags(group_item.flags() | Qt.ItemIsEditable)
            self.device_tree.expandItem(group_item)
            self.mark_config_modified()
            self.update_preview()

    def add_device(self):
        """添加设备到当前选中的分组（支持复制已有设备配置）"""
        current_item = self.device_tree.currentItem()

        # 确定目标分组
        if current_item:
            item_data = current_item.data(0, Qt.ItemDataRole.UserRole)
            if item_data and item_data.get("type") == "group":
                group_item = current_item
            else:
                group_item = current_item.parent()
        else:
            # 如果没有选中项，添加到第一个分组或创建默认分组
            if self.device_tree.topLevelItemCount() == 0:
                # 创建默认分组
                group_item = QTreeWidgetItem(self.device_tree)
                group_item.setText(0, "📁 默认分组")
                group_item.setData(0, Qt.ItemDataRole.UserRole, {"type": "group", "name": "default"})
            else:
                group_item = self.device_tree.topLevelItem(0)

        if not group_item:
            QMessageBox.warning(self, "操作提示", "请先选择或创建一个分组")
            return

        # 打开增强的添加设备对话框
        dialog = AddDeviceDialog(self.devices, self)
        if dialog.exec():
            device_data = dialog.get_device_data()

            # 验证IP格式
            ip = device_data["ip"]
            parts = ip.split('.')
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                QMessageBox.warning(self, "输入错误", "IP 地址格式不正确")
                return

            # 获取分组名称
            group_name = group_item.data(0, Qt.ItemDataRole.UserRole)["name"]
            device_data["group_name"] = group_name

            # 如果设备名为空，生成默认名称
            if not device_data.get("device_name"):
                device_data["device_name"] = f"设备_{ip.replace('.', '_')}_{device_data['port']}"

            self.devices.append(device_data)

            # 创建树节点
            device_item = QTreeWidgetItem(group_item)
            device_index = len(self.devices) - 1
            device_item.setText(0, f"📱 {device_data['device_name']} ({ip}:{device_data['port']})")
            device_item.setData(0, Qt.ItemDataRole.UserRole, {"type": "device", "index": device_index})

            # 展开分组并选中新设备
            self.device_tree.expandItem(group_item)
            group_item.setSelected(False)
            device_item.setSelected(True)

            # 标记配置已修改
            self.mark_config_modified()
            self.update_preview()

            # 如果复制了配置，显示提示
            if device_data.get("_copied_from"):
                copied_from = device_data["_copied_from"]
                QMessageBox.information(self, "添加成功",
                    f"✅ 设备已添加！\n\n"
                    f"已复制设备 '{copied_from}' 的配置:\n"
                    f"• 寄存器配置: {len(device_data.get('registers', []))} 个\n"
                    f"• 全局去重配置: {'已复制' if device_data.get('global_deduplication') else '无'}\n"
                    f"• 批号生成配置: {'已复制' if device_data.get('batch_number_generator') else '无'}")
            else:
                QMessageBox.information(self, "添加成功", f"✅ 设备已添加！\n\nIP地址: {ip}:{device_data['port']}")

            # 清除临时标记
            device_data.pop("_copied_from", None)

    def delete_selected_item(self):
        """删除选中的项目"""
        current_item = self.device_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "操作提示", "请先选择一个设备或分组")
            return

        item_data = current_item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data:
            return

        if item_data.get("type") == "device":
            # 删除设备
            device_index = item_data.get("index", -1)
            if device_index == -1:
                return

            if confirm_dialog(self, "确认删除", "确定要删除该设备及其所有配置吗？"):
                # 从数据列表中删除
                if 0 <= device_index < len(self.devices):
                    self.devices.pop(device_index)

                    # 更新后续设备的索引
                    self.update_device_indexes_after_deletion(device_index)

                    # 从树中删除节点
                    parent = current_item.parent()
                    if parent:
                        parent.removeChild(current_item)

                    self.current_device_index = -1
                    self.reg_table.setRowCount(0)
                    # 标记配置已修改
                    self.mark_config_modified()
                    self.update_preview()
        else:
            # 删除分组
            group_name = item_data.get("name", "")
            device_count = current_item.childCount()

            if device_count > 0:
                reply = QMessageBox.question(
                    self, "确认删除",
                    f"分组 '{group_name}' 包含 {device_count} 个设备。\n"
                    f"删除分组将同时删除所有设备，确定继续吗？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.No:
                    return

            # 删除分组下的所有设备
            self.delete_group_devices(group_name)

            # 从树中删除分组节点
            root = self.device_tree.invisibleRootItem()
            root.removeChild(current_item)

            # 标记配置已修改
            self.mark_config_modified()
            self.update_preview()

    def delete_group_devices(self, group_name):
        """删除指定分组下的所有设备"""
        indices_to_remove = []
        for i, device in enumerate(self.devices):
            if device.get("group_name") == group_name:
                indices_to_remove.append(i)

        # 从后向前删除，避免索引问题
        for index in sorted(indices_to_remove, reverse=True):
            self.devices.pop(index)

    def update_device_indexes_after_deletion(self, deleted_index):
        """删除设备后更新树中设备节点的索引"""
        root = self.device_tree.invisibleRootItem()
        for i in range(root.childCount()):
            group_item = root.child(i)
            for j in range(group_item.childCount()):
                device_item = group_item.child(j)
                item_data = device_item.data(0, Qt.ItemDataRole.UserRole)
                if item_data and item_data.get("type") == "device":
                    device_index = item_data.get("index", -1)
                    if device_index > deleted_index:
                        # 更新索引
                        item_data["index"] = device_index - 1
                        device_item.setData(0, Qt.ItemDataRole.UserRole, item_data)

    def rename_selected_item(self):
        """重命名选中的项目"""
        current_item = self.device_tree.currentItem()
        if not current_item:
            QMessageBox.warning(self, "操作提示", "请先选择一个设备或分组")
            return

        item_data = current_item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data:
            return

        if item_data.get("type") == "group":
            old_name = item_data.get("name", "")
            new_name, ok = QInputDialog.getText(self, "重命名分组", "新分组名称:", text=old_name)
            if ok and new_name.strip() and new_name.strip() != old_name:
                # 更新树节点显示
                current_item.setText(0, f"📁 {new_name.strip()}")
                item_data["name"] = new_name.strip()
                current_item.setData(0, Qt.ItemDataRole.UserRole, item_data)

                # 更新该分组下所有设备的group_name字段
                for device in self.devices:
                    if device.get("group_name") == old_name:
                        device["group_name"] = new_name.strip()

                # 标记配置已修改
                self.mark_config_modified()
                self.update_preview()
        else:
            QMessageBox.information(self, "提示", "请通过右侧面板修改设备名称")

    def on_tree_selection_changed(self, current, previous):
        """树节点选择变化处理"""
        # 先保存当前设备的修改（如果有）
        if self.current_device_index != -1:
            self._save_current_device_info()

        if not current:
            self.reg_table.setRowCount(0)
            self.current_device_index = -1
            return

        item_data = current.data(0, Qt.ItemDataRole.UserRole)
        if item_data and item_data.get("type") == "device":
            device_index = item_data.get("index", -1)
            if device_index >= 0 and device_index < len(self.devices):
                self.current_device_index = device_index
                device = self.devices[device_index]

                # 加载设备信息到右侧面板
                self.device_info_widget.set_device_info(device)
                self.load_registers_to_table()
                self.update_global_deduplication_status()
                self.update_batch_number_status()
        else:
            # 选中分组节点
            self.current_device_index = -1
            self.reg_table.setRowCount(0)

    def _save_current_device_info(self):
        """保存当前设备的修改到 devices 列表"""
        if self.current_device_index < 0 or self.current_device_index >= len(self.devices):
            return

        # 获取设备信息（包括连接信息）
        device_info = self.device_info_widget.get_device_info()
        self.devices[self.current_device_index].update(device_info)

        # 同步连接信息（IP和端口）
        connection_info = self.device_info_widget.get_connection_info()
        self.devices[self.current_device_index]["ip"] = connection_info["ip"]
        self.devices[self.current_device_index]["port"] = connection_info["port"]

    def on_tree_item_changed(self, item, column):
        """树节点变化处理"""
        # 可以在这里处理节点编辑后的逻辑
        pass

    def show_tree_context_menu(self, position):
        """显示右键菜单"""
        current_item = self.device_tree.itemAt(position)
        if not current_item:
            return

        item_data = current_item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data:
            return

        menu = QMenu()

        if item_data.get("type") == "group":
            add_device_action = menu.addAction("➕ 添加设备")
            rename_action = menu.addAction("🔄 重命名分组")
            delete_action = menu.addAction("🗑️ 删除分组")

            action = menu.exec(self.device_tree.mapToGlobal(position))
            if action == add_device_action:
                self.add_device()
            elif action == rename_action:
                self.rename_selected_item()
            elif action == delete_action:
                self.delete_selected_item()
        else:
            edit_action = menu.addAction("✏️ 编辑设备")
            delete_action = menu.addAction("🗑️ 删除设备")
            move_action = menu.addMenu("🚚 移动到分组")

            # 添加移动到各个分组的选项
            root = self.device_tree.invisibleRootItem()
            current_group = current_item.parent()
            for i in range(root.childCount()):
                group_item = root.child(i)
                group_name = group_item.data(0, Qt.ItemDataRole.UserRole).get("name", "")
                if group_item != current_group:  # 不显示当前所在分组
                    move_menu_action = move_action.addAction(group_name)
                    move_menu_action.setData(group_name)

            action = menu.exec(self.device_tree.mapToGlobal(position))
            if action == edit_action:
                # 当前设备已被选中，右侧面板会自动显示
                pass
            elif action == delete_action:
                self.delete_selected_item()
            elif action and action.data():
                # 移动设备到新分组
                new_group = action.data()
                self.move_device_to_group(current_item, new_group)

    def move_device_to_group(self, device_item, new_group_name):
        """移动设备到指定分组"""
        item_data = device_item.data(0, Qt.ItemDataRole.UserRole)
        if not item_data or item_data.get("type") != "device":
            return

        device_index = item_data.get("index", -1)
        if device_index == -1 or device_index >= len(self.devices):
            return

        # 更新设备的分组名称
        self.devices[device_index]["group_name"] = new_group_name

        # 找到目标分组节点
        root = self.device_tree.invisibleRootItem()
        target_group = None
        for i in range(root.childCount()):
            group_item = root.child(i)
            group_name = group_item.data(0, Qt.ItemDataRole.UserRole).get("name", "")
            if group_name == new_group_name:
                target_group = group_item
                break

        if target_group:
            # 从旧分组中移除
            old_parent = device_item.parent()
            if old_parent:
                old_parent.removeChild(device_item)

            # 添加到新分组
            target_group.addChild(device_item)
            self.device_tree.expandItem(target_group)

            # 标记配置已修改
            self.mark_config_modified()
            self.update_preview()

    def rebuild_device_tree(self):
        """根据devices列表重建树形结构"""
        # 保存当前选中项
        current_item = self.device_tree.currentItem()
        current_device_index = self.current_device_index

        self.device_tree.clear()

        # 按分组组织设备
        groups = {}
        for device in self.devices:
            group_name = device.get("group_name", "default")
            if group_name not in groups:
                groups[group_name] = []
            groups[group_name].append(device)

        # 创建树节点
        for group_name, devices_in_group in groups.items():
            # 创建分组节点
            group_item = QTreeWidgetItem(self.device_tree)
            group_item.setText(0, f"📁 {group_name} ({len(devices_in_group)})")
            group_item.setData(0, Qt.ItemDataRole.UserRole, {"type": "group", "name": group_name})
            # 默认展开分组
            group_item.setExpanded(True)

            # 创建设备节点
            for device in devices_in_group:
                device_index = self.devices.index(device)
                device_item = QTreeWidgetItem(group_item)

                # 构建设备显示文本
                display_text = f"📱 {device.get('device_name', '未命名')} ({device['ip']}:{device['port']})"

                # 添加配置标记
                markers = []
                sample_interval = device.get("sample_interval", 1.0)
                if sample_interval != 1.0:
                    markers.append(f"⏱️{sample_interval}s")
                if "global_deduplication" in device and device["global_deduplication"].get("enabled", False):
                    markers.append("⚡")
                if "batch_number_generator" in device and device["batch_number_generator"].get("enabled", False):
                    markers.append("📊")

                if markers:
                    display_text = " ".join(markers) + " " + display_text

                device_item.setText(0, display_text)
                device_item.setData(0, Qt.ItemDataRole.UserRole, {"type": "device", "index": device_index})

        # 恢复选中项
        if current_device_index >= 0 and current_device_index < len(self.devices):
            root = self.device_tree.invisibleRootItem()
            for i in range(root.childCount()):
                group_item = root.child(i)
                for j in range(group_item.childCount()):
                    device_item = group_item.child(j)
                    item_data = device_item.data(0, Qt.ItemDataRole.UserRole)
                    if item_data and item_data.get("index") == current_device_index:
                        device_item.setSelected(True)
                        self.device_tree.expandItem(group_item)
                        return

    def add_device_old(self):
        ip = self.ip_input.text().strip()
        port = self.port_input.value()
        if not ip:
            QMessageBox.warning(self, "输入错误", "请输入有效的 IP 地址。")
            return
        parts = ip.split('.')
        if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            QMessageBox.warning(self, "输入错误", "IP 地址格式不正确（应为 IPv4 格式）。")
            return

        device = {
            "ip": ip, 
            "port": port, 
            "registers": [],
            "device_name": f"设备_{ip.replace('.', '_')}_{port}",
            "device_type": "",
            "location": "",
            "description": "",
            "manufacturer": "",
            "model": "",
            "group_name": "default"
        }
        self.devices.append(device)
        self.device_list.addItem(f"{ip}:{port}")
        self.ip_input.clear()
        
        self.update_preview()

    def on_connection_info_changed(self, ip, port):
        """当设备信息中的IP或端口变化时更新设备数据和树形显示"""
        if self.current_device_index == -1:
            return

        # 验证IP格式
        if ip:
            parts = ip.split('.')
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                return  # IP格式不正确，不更新

        device = self.devices[self.current_device_index]
        device["ip"] = ip
        device["port"] = port

        # 标记配置已修改
        self.mark_config_modified()
        
        # 更新树形显示
        self.rebuild_device_tree()

        # 更新预览
        self.update_preview()

    def load_registers_to_table(self):
        """加载寄存器到表格"""
        if self.current_device_index == -1:
            return

        device = self.devices[self.current_device_index]
        # 传递所有设备列表，用于跨设备重置配置
        self.reg_table.load_registers(device, self.devices)
        self.update_preview()

    def update_global_deduplication_status(self):
        """更新全局去重状态显示"""
        if self.current_device_index == -1:
            self.global_dedup_status.setText("未配置")
            return
        
        device = self.devices[self.current_device_index]
        if "global_deduplication" in device and device["global_deduplication"].get("enabled", False):
            gd = device["global_deduplication"]
            conditions_count = len(gd.get("conditions", []))
            logic = gd.get("logic", "and")
            
            if conditions_count == 1:
                condition = gd["conditions"][0]
                condition_addr = condition.get("register", 0)
                condition_reg = find_register_by_address(device.get("registers", []), condition_addr)
                
                if condition_reg:
                    reg_name = condition_reg.get("name", f"reg_{condition_addr}")
                    status_text = f"✅ 已启用 (1个条件: {condition_addr}:{reg_name})"
                else:
                    status_text = f"✅ 已启用 (1个条件)"
            else:
                status_text = f"✅ 已启用 ({conditions_count}个条件, {logic.upper()}逻辑)"
            
            self.global_dedup_status.setText(status_text)
            self.global_dedup_status.setStyleSheet("color: #4CAF50; font-weight: bold;")
        else:
            self.global_dedup_status.setText("未配置")
            self.global_dedup_status.setStyleSheet("color: #666; font-style: italic;")

    # ==================== 寄存器操作 ====================
    def add_register(self):
        if self.current_device_index == -1:
            QMessageBox.warning(self, "操作提示", "请先选择一个设备。")
            return

        device = self.devices[self.current_device_index]
        
        # 计算下一个可用的地址
        if not device["registers"]:
            next_addr = 40001
        else:
            last_reg = device["registers"][-1]
            addr = last_reg["address"]
            count = get_register_span(last_reg["type"], last_reg.get("length", 10))
            next_addr = addr + count
        
        if next_addr > 49999:
            QMessageBox.warning(self, "地址溢出", "寄存器地址已达上限 (49999)")
            return

        reg_data = {"address": next_addr, "type": "BOOL"}
        row = self.reg_table.add_register_row(reg_data)
        device["registers"].append(reg_data)
        
        # 标记配置已修改
        self.mark_config_modified()
        self.update_preview()

    def delete_register(self):
        row = self.reg_table.currentRow()
        if row == -1:
            QMessageBox.warning(self, "操作提示", "请先选择一行寄存器。")
            return
        if confirm_dialog(self, "确认删除", "确定要删除该寄存器配置吗？"):
            self.reg_table.removeRow(row)
            if self.current_device_index != -1:
                device = self.devices[self.current_device_index]
                if row < len(device["registers"]):
                    device["registers"].pop(row)
            # 标记配置已修改
            self.mark_config_modified()
            self.update_preview()

    def move_register_row(self, delta):
        """手动上移/下移行以调整数据库列顺序"""
        row = self.reg_table.currentRow()
        if row == -1:
            QMessageBox.information(self, "提示", "请先选中要移动的寄存器行。")
            return
        target = row + delta
        if target < 0 or target >= self.reg_table.rowCount():
            return

        rows_data = self.reg_table._snapshot_rows()
        moved = rows_data.pop(row)
        rows_data.insert(target, moved)
        self.reg_table._restore_rows(rows_data)
        self.reg_table.selectRow(target)
        # 标记配置已修改
        self.mark_config_modified()
        self.on_register_data_changed()

    def clear_all_conversions(self):
        """清除所有转换配置"""
        if self.current_device_index == -1:
            return
        
        if confirm_dialog(self, "确认清除", "确定要清除当前设备所有寄存器的转换配置吗？"):
            device = self.devices[self.current_device_index]
            for reg in device["registers"]:
                if "conversion" in reg:
                    del reg["conversion"]
            # 标记配置已修改
            self.mark_config_modified()
            self.load_registers_to_table()
            QMessageBox.information(self, "成功", "已清除所有转换配置")

    def clear_all_deduplications(self):
        """清除所有去重配置"""
        if self.current_device_index == -1:
            return
        
        if confirm_dialog(self, "确认清除", "确定要清除当前设备所有寄存器的去重配置吗？"):
            device = self.devices[self.current_device_index]
            for reg in device["registers"]:
                if "deduplication" in reg:
                    del reg["deduplication"]
            # 标记配置已修改
            self.mark_config_modified()
            self.load_registers_to_table()
            QMessageBox.information(self, "成功", "已清除所有去重配置")
    
    def clear_all_accumulations(self):
        """清除所有累加配置"""
        if self.current_device_index == -1:
            return
        
        if confirm_dialog(self, "确认清除", "确定要清除当前设备所有寄存器的累加配置吗？"):
            device = self.devices[self.current_device_index]
            for reg in device["registers"]:
                if "accumulation" in reg:
                    del reg["accumulation"]
            # 标记配置已修改
            self.mark_config_modified()
            self.load_registers_to_table()
            QMessageBox.information(self, "成功", "已清除所有累加配置")
    
    def clear_all_calculations(self):
        """清除所有四则运算配置"""
        if self.current_device_index == -1:
            return
        
        if confirm_dialog(self, "确认清除", "确定要清除当前设备所有寄存器的四则运算配置吗？"):
            device = self.devices[self.current_device_index]
            for reg in device["registers"]:
                if "calculation" in reg:
                    del reg["calculation"]
            # 标记配置已修改
            self.mark_config_modified()
            self.load_registers_to_table()
            QMessageBox.information(self, "成功", "已清除所有四则运算配置")

    def clear_global_deduplication(self):
        """清除全局去重配置"""
        if self.current_device_index == -1:
            return
        
        if confirm_dialog(self, "确认清除", "确定要清除当前设备的全局去重配置吗？"):
            device = self.devices[self.current_device_index]
            if "global_deduplication" in device:
                del device["global_deduplication"]
            # 标记配置已修改
            self.mark_config_modified()
            self.load_registers_to_table()
            self.update_global_deduplication_status()
            QMessageBox.information(self, "成功", "已清除全局去重配置")

    def open_global_deduplication_dialog(self):
        """打开全局去重配置对话框"""
        if self.current_device_index == -1:
            QMessageBox.warning(self, "操作提示", "请先选择一个设备。")
            return
        
        device = self.devices[self.current_device_index]
        dialog = GlobalDeduplicationDialog(device, self)
        
        if dialog.exec():
            global_deduplication_config = dialog.get_global_deduplication_config()
            if global_deduplication_config:
                # 保存配置
                device["global_deduplication"] = global_deduplication_config
                
                # 标记配置已修改
                self.mark_config_modified()
                
                # 更新状态显示
                self.update_global_deduplication_status()
                
                # 重新加载表格以更新去重配置的显示
                self.load_registers_to_table()
                
                QMessageBox.information(self, "成功", "全局去重配置已保存")
            else:
                # 清除配置
                if "global_deduplication" in device:
                    del device["global_deduplication"]
                # 标记配置已修改
                self.mark_config_modified()
                self.update_global_deduplication_status()

    def open_batch_number_generator_dialog(self):
        """打开批号生成配置对话框"""
        if self.current_device_index == -1:
            QMessageBox.warning(self, "操作提示", "请先选择一个设备。")
            return

        device = self.devices[self.current_device_index]
        # 传递所有设备列表，用于跨设备批号重置配置
        dialog = BatchNumberGeneratorDialog(device, self.devices, self)

        if dialog.exec():
            batch_config = dialog.get_batch_number_config()
            if batch_config:
                # 保存配置
                device["batch_number_generator"] = batch_config

                # 标记配置已修改
                self.mark_config_modified()

                # 更新状态显示
                self.update_batch_number_status()

                QMessageBox.information(self, "成功", "批号生成配置已保存")
            else:
                # 清除配置
                if "batch_number_generator" in device:
                    del device["batch_number_generator"]
                # 标记配置已修改
                self.mark_config_modified()
                self.update_batch_number_status()

    def update_batch_number_status(self):
        """更新批号生成状态显示"""
        if self.current_device_index == -1:
            self.batch_number_status.setText("未配置")
            return
        
        device = self.devices[self.current_device_index]
        if "batch_number_generator" in device and device["batch_number_generator"].get("enabled", False):
            config = device["batch_number_generator"]
            trigger_addr = config.get("trigger_register", 0)
            format_type = config.get("format", "自动递增（1, 2, 3...）")
            batch_field = config.get("batch_field_name", "batch_id")
            
            # 简化显示格式
            trigger_reg = find_register_by_address(device.get("registers", []), trigger_addr)
            
            if trigger_reg:
                reg_name = trigger_reg.get("name", f"reg_{trigger_addr}")
                status_text = f"✅ 已启用 ({format_type.split('（')[0]} | 字段: {batch_field} | 触发器: {reg_name})"
            else:
                status_text = f"✅ 已启用 ({format_type.split('（')[0]} | 字段: {batch_field})"
            
            self.batch_number_status.setText(status_text)
            self.batch_number_status.setStyleSheet("color: #FF9800; font-weight: bold;")
        else:
            self.batch_number_status.setText("未配置")
            self.batch_number_status.setStyleSheet("color: #666; font-style: italic;")

    def clear_batch_number_generator(self):
        """清除批号生成配置"""
        if self.current_device_index == -1:
            return

        if confirm_dialog(self, "确认清除", "确定要清除当前设备的批号生成配置吗？"):
            device = self.devices[self.current_device_index]
            if "batch_number_generator" in device:
                del device["batch_number_generator"]
            self.update_batch_number_status()
            QMessageBox.information(self, "成功", "已清除批号生成配置")

    # ==================== 表合并配置 ====================
    def get_shared_db_config(self):
        """获取共享的数据库配置"""
        return {
            'ip': self.db_ip_input.text().strip() or "localhost",
            'port': self.db_port_input.value(),
            'user': 'root',
            'password': 'CHANGE_ME',
            'database': self.db_database_input.text().strip() or "modbusdb"
        }

    def load_merge_config_from_data(self, merge_data):
        """从配置数据加载表合并配置到UI"""
        if not merge_data:
            merge_data = {}

        self.merge_config_data = merge_data

        # 填充UI
        self.merge_enabled_checkbox.setChecked(self.merge_config_data.get('enabled', False))
        self.merge_interval_input.setValue(self.merge_config_data.get('merge_interval_seconds', 1))
        self.time_window_input.setValue(self.merge_config_data.get('time_window_ms', 100))

        # 合并任务
        self.merge_list.clear()
        for merge in self.merge_config_data.get('merges', []):
            item_text = f"{merge.get('description', '')}: {merge.get('source_table1', '')} + {merge.get('source_table2', '')} -> {merge.get('target_table', '')}"
            if not merge.get('enabled', True):
                item_text += " [已禁用]"
            self.merge_list.addItem(item_text)

    def get_merge_config_data(self):
        """获取当前UI的表合并配置数据"""
        return {
            'enabled': self.merge_enabled_checkbox.isChecked(),
            'merge_interval_seconds': self.merge_interval_input.value(),
            'time_window_ms': self.time_window_input.value(),
            'merges': self.merge_config_data.get('merges', [])
        }

    def add_merge_task(self):
        """添加合并任务"""
        db_config = self.get_shared_db_config()
        dialog = MergeTaskDialog(self, db_config=db_config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            task_data = dialog.get_data()
            self.merge_config_data.setdefault('merges', []).append(task_data)

            # 添加到列表
            item_text = f"{task_data['description']}: {task_data['source_table1']} + {task_data['source_table2']} -> {task_data['target_table']}"
            self.merge_list.addItem(item_text)
            
            # 标记配置已修改
            self.mark_config_modified()

    def edit_merge_task(self):
        """编辑合并任务"""
        current_row = self.merge_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择要编辑的合并任务")
            return

        merges = self.merge_config_data.get('merges', [])
        if current_row >= len(merges):
            return

        # 获取数据库配置
        db_config = self.get_shared_db_config()

        # 显示编辑对话框
        dialog = MergeTaskDialog(self, merges[current_row], db_config=db_config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            task_data = dialog.get_data()
            merges[current_row] = task_data

            # 更新列表
            item_text = f"{task_data['description']}: {task_data['source_table1']} + {task_data['source_table2']} -> {task_data['target_table']}"
            if not task_data.get('enabled', True):
                item_text += " [已禁用]"
            self.merge_list.item(current_row).setText(item_text)
            
            # 标记配置已修改
            self.mark_config_modified()

    def remove_merge_task(self):
        """删除合并任务"""
        current_row = self.merge_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "警告", "请先选择要删除的合并任务")
            return

        reply = QMessageBox.question(
            self, "确认", "确定要删除这个合并任务吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            merges = self.merge_config_data.get('merges', [])
            if current_row < len(merges):
                merges.pop(current_row)
                self.merge_list.takeItem(current_row)
                # 标记配置已修改
                self.mark_config_modified()

    def on_register_data_changed(self):
        """寄存器数据变化时的处理"""
        if self.current_device_index == -1:
            return
        
        device = self.devices[self.current_device_index]
        device["registers"] = []
        
        # 从表格获取所有寄存器数据
        for row in range(self.reg_table.rowCount()):
            reg_data = self.reg_table.get_register_data(row)
            if reg_data:
                device["registers"].append(reg_data)

        # 如果有批号配置，刷新候选列表以便保持同步
        if "batch_number_generator" in device:
            dialog_like_registers = device.get("registers", [])
            # 只有在当前设备上刷新候选，避免打断其他设备的UI状态
            # 这里直接调用对话框逻辑较重，改为更新状态文字即可
            self.update_batch_number_status()
        
        # 标记配置已修改
        self.mark_config_modified()
        self.update_preview()

    # ==================== 配置保存/加载 ====================
    def save_config(self):
        if not self.devices:
            QMessageBox.warning(self, "保存提示", "没有设备可保存。")
            return
        
        # 保存当前正在编辑的寄存器数据
        if self.current_device_index != -1:
            self.on_register_data_changed()

        # 检查设备信息
        for i, dev in enumerate(self.devices):
            has_overlap, msg = check_register_overlap(dev["registers"])
            if has_overlap:
                QMessageBox.critical(self, "地址冲突", f"设备 {dev['ip']}:\n{msg}")
                return
            
            missing_names = []
            for j, reg in enumerate(dev["registers"]):
                if "name" not in reg or not reg["name"]:
                    missing_names.append(f"第{j+1}个寄存器 (地址: {reg['address']})")
            
            if missing_names:
                QMessageBox.critical(self, "字段名缺失", 
                    f"设备 {dev['ip']}:{dev['port']} 有以下寄存器未填写字段名：\n" +
                    "\n".join(missing_names))
                return
            
            field_names = [r["name"] for r in dev["registers"]]
            if len(field_names) != len(set(field_names)):
                from collections import Counter
                counter = Counter(field_names)
                duplicates = [name for name, count in counter.items() if count > 1]
                QMessageBox.critical(self, "字段名冲突", 
                    f"设备 {dev['ip']} 中存在重复的字段名：\n{', '.join(duplicates)}")
                return

        try:
            # 获取设备信息（包括连接信息）
            if self.current_device_index != -1:
                device_info = self.device_info_widget.get_device_info()
                self.devices[self.current_device_index].update(device_info)
                # 同步连接信息（IP和端口）
                connection_info = self.device_info_widget.get_connection_info()
                self.devices[self.current_device_index]["ip"] = connection_info["ip"]
                self.devices[self.current_device_index]["port"] = connection_info["port"]

            config_data = {
                "version": "2.0",  # 配置文件版本
                "database": {
                    "ip": self.db_ip_input.text().strip() or "192.0.2.230",
                    "port": self.db_port_input.value(),
                    "database": self.db_database_input.text().strip() or "modbusdb",
                    "default_store_raw": self.default_store_raw.isChecked()
                },
                "devices": []
            }

            for dev in self.devices:
                device_config = {
                    "ip": dev["ip"],
                    "port": dev["port"],
                    "protocol": "ModbusTCP",
                    "sample_interval": dev.get("sample_interval", 1.0),  # 新增：采样间隔
                    "registers": []
                }
                # 复制设备信息字段
                for field in DEVICE_INFO_FIELDS:
                    device_config[field] = dev.get(field, "" if field != "group_name" else "default")
                
                # 添加全局去重配置（支持多条件）
                if "global_deduplication" in dev:
                    device_config["global_deduplication"] = dev["global_deduplication"]
                
                # 添加批号生成配置
                if "batch_number_generator" in dev:
                    device_config["batch_number_generator"] = dev["batch_number_generator"]
                
                for reg in dev["registers"]:
                    reg_config = {"address": reg["address"], "name": reg["name"], "type": reg["type"]}
                    
                    # 可选字段
                    for field in ["description", "unit", "note"]:
                        if field in reg:
                            reg_config[field] = reg[field]
                    if reg["type"] in STRING_TYPES:
                        reg_config["length"] = reg.get("length", 10)
                    if "conversion" in reg:
                        reg_config["conversion"] = reg["conversion"]
                    # 去重配置（如果启用了全局去重，则不保存单个寄存器的去重配置）
                    if "deduplication" in reg and ("global_deduplication" not in dev or not dev["global_deduplication"].get("enabled", False)):
                        reg_config["deduplication"] = reg["deduplication"]
                    # 累加配置
                    if "accumulation" in reg:
                        reg_config["accumulation"] = reg["accumulation"]
                    # 四则运算配置
                    if "calculation" in reg:
                        reg_config["calculation"] = reg["calculation"]
                    
                    device_config["registers"].append(reg_config)

                config_data["devices"].append(device_config)

            # 添加表合并配置
            config_data["table_merger"] = self.get_merge_config_data()

            # 获取当前选中的配置文件路径
            save_path = self.config_file_combo.currentData()
            if not save_path:
                save_path = CONFIG_FILE

            from modbus_collector.utils import atomic_save_json

            # 原子保存：临时文件 -> fsync -> JSON校验 -> os.replace
            atomic_save_json(save_path, config_data)

            # 标记配置已保存
            self.mark_config_saved()
            
            # 通知文件监控器，避免保存后立即触发重载
            try:
                from modbus_collector.config_watcher import set_external_save_time
                set_external_save_time(self._last_save_time)
            except Exception as e:
                print(f"Config watcher save timestamp update failed: {e}")

            # 统计信息
            total_registers = sum(len(d['registers']) for d in self.devices)
            dedup_count = 0
            global_dedup_count = 0
            global_conditions_total = 0
            batch_number_count = 0
            accumulation_count = 0
            calculation_count = 0

            for dev in self.devices:
                for reg in dev['registers']:
                    if 'deduplication' in reg:
                        dedup_count += 1
                    if 'accumulation' in reg and reg['accumulation'].get('enabled', False):
                        accumulation_count += 1
                    if 'calculation' in reg and reg['calculation'].get('operations'):
                        calculation_count += 1
                if 'global_deduplication' in dev and dev['global_deduplication'].get('enabled', False):
                    global_dedup_count += 1
                    global_conditions_total += len(dev['global_deduplication'].get('conditions', []))
                if 'batch_number_generator' in dev and dev['batch_number_generator'].get('enabled', False):
                    batch_number_count += 1

            info_msg = (
                f"✅ 配置已保存到 {save_path}！\n"
                f"设备数: {len(self.devices)}\n"
                f"总寄存器数: {total_registers}\n"
                f"带去重配置: {dedup_count}个\n"
                f"带全局去重: {global_dedup_count}个设备\n"
                f"总条件数量: {global_conditions_total}个\n"
                f"带批号生成: {batch_number_count}个设备\n"
                f"带累加配置: {accumulation_count}个 📈\n"
                f"带四则运算: {calculation_count}个 🔢"
            )

            QMessageBox.information(self, "成功", info_msg)

        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"错误: {e}")

    def new_config(self):
        """新建空配置"""
        # 如果有未保存的修改，先询问
        if self._config_modified:
            reply = QMessageBox.question(
                self, "未保存的修改",
                "当前配置已被修改，新建配置将丢失这些修改。\n\n是否先保存当前配置？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.save_config()
            elif reply == QMessageBox.StandardButton.Cancel:
                return
        
        reply = QMessageBox.question(
            self, "确认", "新建配置将清空当前所有设备数据，确定要继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            # 清空所有数据
            self.devices = []
            self.current_device_index = -1
            self.merge_config_data = {}

            # 清空树
            self.device_tree.clear()

            # 清空寄存器表格
            self.reg_table.setRowCount(0)

            # 清空设备信息
            self.device_info_widget.clear_device_info()

            # 清空数据库配置（保留默认值）
            self.db_ip_input.clear()
            self.db_port_input.setValue(6030)
            self.db_database_input.setText("modbusdb")

            # 清空表合并配置
            self.merge_enabled_checkbox.setChecked(False)
            self.merge_interval_input.setValue(1)
            self.time_window_input.setValue(100)
            self.merge_list.clear()

            # 清空预览
            self.config_preview_text.clear()

            # 重置修改标记
            self.mark_config_saved()

            # 刷新配置文件列表
            self.refresh_config_files()

            QMessageBox.information(self, "成功", "已新建空配置，请添加设备")

    def save_config_as(self):
        """另存为配置文件"""
        if not self.devices:
            QMessageBox.warning(self, "保存提示", "没有设备可保存。")
            return

        # 保存当前正在编辑的寄存器数据
        if self.current_device_index != -1:
            self.on_register_data_changed()

        # 检查设备信息
        for i, dev in enumerate(self.devices):
            has_overlap, msg = check_register_overlap(dev["registers"])
            if has_overlap:
                QMessageBox.critical(self, "地址冲突", f"设备 {dev['ip']}:\n{msg}")
                return

            missing_names = []
            for j, reg in enumerate(dev["registers"]):
                if "name" not in reg or not reg["name"]:
                    missing_names.append(f"第{j+1}个寄存器 (地址: {reg['address']})")

            if missing_names:
                QMessageBox.warning(
                    self, "字段名称缺失",
                    f"设备 {dev['ip']}:\n以下寄存器缺少字段名称:\n" + "\n".join(missing_names)
                )
                return

        # 选择保存路径
        file_path, _ = QFileDialog.getSaveFileName(
            self, "另存为配置文件", "", "JSON 文件 (*.json);;所有文件 (*)"
        )

        if not file_path:
            return

        try:
            config_data = {
                "version": "2.0",
                "database": {
                    "ip": self.db_ip_input.text().strip(),
                    "port": self.db_port_input.value(),
                    "database": self.db_database_input.text().strip(),
                    "default_store_raw": self.default_store_raw.isChecked()
                },
                "devices": []
            }

            for dev in self.devices:
                device_config = {
                    "ip": dev["ip"],
                    "port": dev["port"],
                    "sample_interval": dev.get("sample_interval", 1.0),
                    "group_name": dev.get("group_name", "default")
                }

                # 添加设备信息字段
                for field in DEVICE_INFO_FIELDS:
                    if field in dev:
                        device_config[field] = dev[field]

                device_config["registers"] = []

                for reg in dev["registers"]:
                    reg_config = {"address": reg["address"], "name": reg["name"], "type": reg["type"]}

                    # 可选字段
                    for field in ["description", "unit", "note"]:
                        if field in reg:
                            reg_config[field] = reg[field]
                    if reg["type"] in STRING_TYPES:
                        reg_config["length"] = reg.get("length", 10)
                    if "conversion" in reg:
                        reg_config["conversion"] = reg["conversion"]
                    # 去重配置
                    if "deduplication" in reg and ("global_deduplication" not in dev or not dev["global_deduplication"].get("enabled", False)):
                        reg_config["deduplication"] = reg["deduplication"]
                    # 累加配置
                    if "accumulation" in reg:
                        reg_config["accumulation"] = reg["accumulation"]
                    # 四则运算配置
                    if "calculation" in reg:
                        reg_config["calculation"] = reg["calculation"]

                    device_config["registers"].append(reg_config)

                # 全局去重配置
                if "global_deduplication" in dev:
                    device_config["global_deduplication"] = dev["global_deduplication"]

                # 批号生成配置
                if "batch_number_generator" in dev:
                    device_config["batch_number_generator"] = dev["batch_number_generator"]

                config_data["devices"].append(device_config)

            # 添加表合并配置
            config_data["table_merger"] = self.get_merge_config_data()

            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, ensure_ascii=False, indent=2)

            # 标记配置已保存
            self.mark_config_saved()
            
            # 通知文件监控器，避免保存后立即触发重载
            try:
                from modbus_collector.config_watcher import set_external_save_time
                set_external_save_time(self._last_save_time)
            except Exception as e:
                print(f"Config watcher save timestamp update failed: {e}")

            QMessageBox.information(self, "成功", f"配置已保存到:\n{file_path}")

        except Exception as e:
            QMessageBox.critical(self, "保存失败", f"错误: {e}")

    def load_config(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "加载配置文件", "", "JSON 文件 (*.json);;所有文件 (*)"
        )
        if file_path:
            self.load_config_from_file(file_path)

    def load_config_auto(self):
        self.load_config_from_file(CONFIG_FILE)

    def load_config_from_file(self, path):
        try:
            # 先读取为文本以便更好地诊断 JSON 错误
            with open(path, 'r', encoding='utf-8') as f:
                text = f.read()
            try:
                data = json.loads(text)
            except json.JSONDecodeError as jde:
                context_start = max(0, jde.pos - 40)
                context_end = min(len(text), jde.pos + 40)
                snippet = text[context_start:context_end].replace('\n', '\\n')
                QMessageBox.critical(
                    self, "加载失败",
                    f"解析 JSON 失败: {jde.msg}\n\n文件: {path}\n位置: {jde.pos} (行 {jde.lineno} 列 {jde.colno})\n\n附近内容:\n{snippet}\n\n提示: 检查反斜杠(\\)和转义序列，或使用 JSON 校验工具修复此文件。"
                )
                return

            # 检查版本并进行兼容性处理
            version = data.get("version", "1.0")
            if version == "1.0":
                print("检测到v1.0配置文件，正在自动迁移...")
                # v1.0 → v2.0 迁移
                for device in data.get("devices", []):
                    if "sample_interval" not in device:
                        device["sample_interval"] = 1.0
                    if "group_name" not in device:
                        device["group_name"] = "default"
                data["version"] = "2.0"

            if isinstance(data, dict) and "database" in data:
                db = data["database"]
                self.db_ip_input.setText(str(db.get("ip", "")))
                self.db_port_input.setValue(int(db.get("port", 6030)))
                self.db_database_input.setText(str(db.get("database", "modbusdb")))
                self.default_store_raw.setChecked(db.get("default_store_raw", True))

                self.devices = []
                for dev in data.get("devices", []):
                    device_data = {
                        "ip": dev["ip"],
                        "port": dev["port"],
                        "sample_interval": dev.get("sample_interval", 1.0),  # 新增：采样间隔，向后兼容
                        "registers": []
                    }
                    # 加载设备信息字段
                    for field in DEVICE_INFO_FIELDS:
                        device_data[field] = dev.get(field, "" if field != "group_name" else "default")

                    # 加载全局去重配置（兼容新旧版本）
                    if "global_deduplication" in dev:
                        gd = dev["global_deduplication"]
                        if "condition_register" in gd:  # 旧版本格式转换
                            device_data["global_deduplication"] = {
                                "enabled": gd.get("enabled", False),
                                "conditions": [{"register": gd["condition_register"], "type": "change"}],
                                "logic": "and", "storage": gd.get("storage", {})
                            }
                        else:
                            device_data["global_deduplication"] = gd

                    if "batch_number_generator" in dev:
                        device_data["batch_number_generator"] = dev["batch_number_generator"]

                    for reg in dev.get("registers", []):
                        reg_data = {"address": reg["address"], "type": reg["type"], "name": reg.get("name", "")}
                        for field in ["description", "unit", "note", "length", "conversion", "deduplication", "accumulation", "calculation"]:
                            if field in reg:
                                reg_data[field] = reg[field]
                        device_data["registers"].append(reg_data)

                    self.devices.append(device_data)
            else:
                self.devices = []
                self.db_ip_input.clear()
                self.db_port_input.setValue(6030)
                self.db_database_input.setText("modbusdb")
                self.default_store_raw.setChecked(True)

            # 加载表合并配置
            self.load_merge_config_from_data(data.get("table_merger", {}))

            # 重建树形结构
            self.rebuild_device_tree()

            self.reg_table.setRowCount(0)
            self.current_device_index = -1

            # 如果有设备，加载第一个设备
            if self.devices:
                # 选树中第一个设备
                root = self.device_tree.invisibleRootItem()
                if root.childCount() > 0:
                    first_group = root.child(0)
                    if first_group.childCount() > 0:
                        first_device = first_group.child(0)
                        first_device.setSelected(True)

            # 更新下拉框选中状态
            self.set_current_config_file(path)

            # 加载完成后重置修改标记
            self.mark_config_saved()

            self.update_preview()

            # 通知外部（例如主窗口）配置已加载
            try:
                self.config_file_changed.emit(path)
            except Exception as e:
                print(f"Config file load signal emit failed: {e}")

        except Exception as e:
            QMessageBox.critical(self, "加载失败", f"无法加载配置文件：\n{e}")

    def update_preview(self):
        """更新预览"""
        preview_text = "=== 配置预览 ===\n\n"
        
        # 数据库信息
        preview_text += "📊 数据库配置:\n"
        preview_text += f"  地址: {self.db_ip_input.text() or '(未设置)'}:{self.db_port_input.value()}\n"
        preview_text += f"  库名: {self.db_database_input.text() or 'modbusdb'}\n"
        preview_text += f"  默认存储原始值: {'是' if self.default_store_raw.isChecked() else '否'}\n\n"
        
        # 设备信息
        preview_text += f"📱 设备列表 ({len(self.devices)}个):\n"
        for i, dev in enumerate(self.devices):
            prefix = "→ " if i == self.current_device_index else "  "
            display_text = dev.get('device_name', '未命名')
            if "global_deduplication" in dev and dev["global_deduplication"].get("enabled", False):
                gd = dev["global_deduplication"]
                conditions_count = len(gd.get("conditions", []))
                if conditions_count > 1:
                    display_text = f"⚡[{conditions_count}] " + display_text
                else:
                    display_text = "⚡ " + display_text
            preview_text += f"{prefix}{display_text} ({dev['ip']}:{dev['port']})\n"
            
            if i == self.current_device_index and self.current_device_index != -1:
                device_info = self.device_info_widget.get_device_info()
                for key, value in device_info.items():
                    if value:
                        preview_text += f"    {key}: {value}\n"
                
                # 全局去重信息
                if "global_deduplication" in dev and dev["global_deduplication"].get("enabled", False):
                    gd = dev["global_deduplication"]
                    conditions_count = len(gd.get("conditions", []))
                    logic = gd.get("logic", "and")
                    preview_text += f"    ⚡ 全局去重: {conditions_count}个条件，{logic.upper()}逻辑\n"
                    
                    for j, condition in enumerate(gd.get("conditions", []), 1):
                        condition_addr = condition.get("register", 0)
                        condition_type = condition.get("type", "change")
                        condition_value = condition.get("value", "")
                        
                        condition_reg = find_register_by_address(dev["registers"], condition_addr)
                        
                        if condition_reg:
                            reg_name = condition_reg.get("name", f"reg_{condition_addr}")
                            preview_text += f"       条件{j}: {condition_addr} ({reg_name}) - "
                            preview_text += f"{CONDITION_TYPE_EN_TO_CN.get(condition_type, condition_type)}"
                            if condition_value:
                                preview_text += f" {condition_value}"
                            preview_text += "\n"
                    
                    storage = gd.get("storage", {})
                    preview_text += f"       总是存储第一组: {'是' if storage.get('store_first', True) else '否'}\n"
                    max_interval = storage.get('max_interval', 0)
                    preview_text += f"       强制存储间隔: {max_interval if max_interval > 0 else '不启用'}秒\n"
                    preview_text += f"       错误时存储: {'是' if storage.get('store_on_error', True) else '否'}\n"
                
                if dev["registers"]:
                    preview_text += f"    📋 寄存器 ({len(dev['registers'])}个):\n"
                    conversion_count = 0
                    deduplication_count = 0
                    accumulation_count = 0
                    calculation_count = 0
                    for reg in dev["registers"]:
                        addr = reg['address']
                        name = reg.get('name', '未命名')
                        desc = reg.get('description', '')
                        unit = reg.get('unit', '')
                        rtype = reg['type']
                        span = get_register_span(rtype, reg.get('length', 10))
                        
                        # 检查是否是条件寄存器
                        is_condition = False
                        if "global_deduplication" in dev and dev["global_deduplication"].get("enabled", False):
                            for condition in dev["global_deduplication"].get("conditions", []):
                                if condition.get("register") == addr:
                                    is_condition = True
                                    break
                        
                        prefix_char = "⚡" if is_condition else "  "
                        preview_text += f"      {prefix_char} {addr}: {name}"
                        if desc:
                            preview_text += f" ({desc})"
                        if unit:
                            preview_text += f" [{unit}]"
                        preview_text += f" - {rtype}"
                        if rtype in ("STRING", "RAW_BYTES"):
                            preview_text += f"(长度={reg.get('length', 10)})"
                        preview_text += f" [占用{span}个寄存器]"
                        
                        # 显示转换配置
                        if "conversion" in reg:
                            conv = reg["conversion"]
                            if conv.get("scaling") or conv.get("encoding_conversion") or conv.get("value_mapping"):
                                preview_text += " 🔄"
                                conversion_count += 1
                        
                        # 显示去重配置（如果有全局去重，则显示说明）
                        if "deduplication" in reg:
                            dedup = reg["deduplication"]
                            if dedup.get("enabled", False):
                                if "global_deduplication" in dev and dev["global_deduplication"].get("enabled", False):
                                    preview_text += " ⚠️(被覆盖)"
                                else:
                                    preview_text += " ⚡"
                                    deduplication_count += 1
                        
                        # 显示累加配置
                        if "accumulation" in reg:
                            acc = reg["accumulation"]
                            if acc.get("enabled", False):
                                preview_text += " 📈"
                                accumulation_count += 1
                        
                        # 显示四则运算配置
                        if "calculation" in reg:
                            calc = reg["calculation"]
                            if calc.get("operations"):
                                preview_text += " 🔢"
                                calculation_count += 1
                        
                        preview_text += "\n"
                    
                    preview_text += f"    🔄 带转换配置的寄存器: {conversion_count}个\n"
                    if "global_deduplication" in dev and dev["global_deduplication"].get("enabled", False):
                        preview_text += f"    ⚡ 全局去重已启用（覆盖单个去重）\n"
                    else:
                        preview_text += f"    ⚡ 带去重配置的寄存器: {deduplication_count}个\n"
                    preview_text += f"    📈 带累加配置的寄存器: {accumulation_count}个\n"
                    preview_text += f"    🔢 带四则运算的寄存器: {calculation_count}个\n"
        
        self.config_preview_text.setText(preview_text)

    # ==================== 系统托盘功能 ====================
    def create_modbus_icon(self):
        """动态绘制 Modbus 工业风格图标"""
        size = 64
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 工业配色
        primary_color = QColor(41, 98, 255)      # 工业蓝
        secondary_color = QColor(25, 60, 150)    # 深蓝
        accent_color = QColor(255, 152, 0)       # 橙色警示
        metal_color = QColor(120, 140, 160)      # 金属灰
        white = QColor(255, 255, 255)

        # 绘制外框 - 工业设备/PLC形状
        painter.setBrush(QBrush(primary_color))
        painter.setPen(Qt.GlobalColor.transparent)
        painter.drawRoundedRect(4, 8, 56, 48, 6, 6)

        # 绘制顶部接口条（模拟Modbus RTU接口）
        painter.setBrush(QBrush(secondary_color))
        painter.drawRoundedRect(8, 4, 48, 8, 2, 2)

        # 绘制侧面指示灯
        painter.setBrush(QBrush(accent_color))
        for i in range(3):
            painter.drawEllipse(50, 16 + i * 12, 5, 5)

        # 绘制中央 "M" 字母（Modbus标识）
        painter.setPen(white)
        painter.setBrush(QBrush(white))
        # M的左竖
        painter.drawRect(14, 20, 6, 28)
        # M的右竖
        painter.drawRect(44, 20, 6, 28)
        # M的中间V形
        from PyQt6.QtGui import QPolygon
        painter.drawPolygon([
            QPoint(17, 20), QPoint(32, 38), QPoint(47, 20),
            QPoint(47, 28), QPoint(32, 46), QPoint(17, 28)
        ])

        # 绘制底部数据流线条（模拟信号传输）
        signal_color = QColor(0, 200, 100)
        painter.setPen(signal_color)
        painter.setBrush(QBrush(signal_color))
        for i in range(3):
            y = 54 + i * 3
            painter.drawEllipse(12 + i * 18, y - 2, 4, 4)
            if i < 2:
                painter.drawLine(16 + i * 18, y, 28 + i * 18, y)

        painter.end()
        return QIcon(pixmap)

    def init_tray_icon(self):
        """初始化系统托盘图标"""
        self.tray_icon = QSystemTrayIcon(self)

        # 创建 Modbus 图标
        modbus_icon = self.create_modbus_icon()
        self.tray_icon.setIcon(modbus_icon)
        self.setWindowIcon(modbus_icon)  # 也设置窗口图标

        self.tray_icon.setToolTip("Modbus 通信配置工具 - 后台运行中")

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

    def quit_application(self):
        """完全退出应用程序"""
        self.tray_icon.hide()
        QApplication.instance().quit()

    def closeEvent(self, event):
        """窗口关闭事件处理"""
        # 弹出对话框询问用户操作
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("选择操作")
        msg_box.setText("您想要如何操作？")
        msg_box.setInformativeText("选择后台运行将最小化程序到系统托盘\n(点击托盘图标可恢复窗口)")

        # 添加自定义按钮
        background_btn = msg_box.addButton("后台运行", QMessageBox.ButtonRole.ActionRole)
        close_btn = msg_box.addButton("直接关闭", QMessageBox.ButtonRole.DestructiveRole)
        cancel_btn = msg_box.addButton("取消", QMessageBox.ButtonRole.RejectRole)

        # 设置默认按钮为后台运行
        msg_box.setDefaultButton(background_btn)

        msg_box.exec()

        if msg_box.clickedButton() == background_btn:
            # 后台运行 - 隐藏窗口到托盘
            event.ignore()
            self.hide()
        elif msg_box.clickedButton() == close_btn:
            # 直接关闭
            self.tray_icon.hide()
            event.accept()
        else:
            # 取消 - 不执行关闭操作
            event.ignore()


class AddDeviceDialog(QDialog):
    """添加设备对话框 - 支持复制已有设备配置"""

    def __init__(self, existing_devices, parent=None):
        super().__init__(parent)
        self.existing_devices = existing_devices
        self.setWindowTitle("添加 Modbus 设备")
        self.setModal(True)
        self.setMinimumWidth(550)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # 基本信息组
        basic_group = QGroupBox("设备基本信息")
        basic_layout = QFormLayout()

        self.ip_input = QLineEdit()
        self.ip_input.setPlaceholderText("例如：192.0.2.10")
        basic_layout.addRow("IP 地址*:", self.ip_input)

        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(502)
        basic_layout.addRow("端口号*:", self.port_input)

        self.device_name_input = QLineEdit()
        self.device_name_input.setPlaceholderText("留空自动生成")
        basic_layout.addRow("设备名称:", self.device_name_input)

        self.sample_interval_input = QSpinBox()
        self.sample_interval_input.setRange(1, 3600)
        self.sample_interval_input.setValue(10)  # 默认1.0秒 (10 × 0.1)
        self.sample_interval_input.setSuffix(" ×0.1秒")
        self.sample_interval_input.setToolTip("采样间隔，支持0.1秒精度\n例如：输入10表示1.0秒，输入1表示0.1秒")
        basic_layout.addRow("采样间隔:", self.sample_interval_input)

        basic_group.setLayout(basic_layout)
        layout.addWidget(basic_group)

        # 配置复制组
        config_group = QGroupBox("配置选项")
        config_layout = QVBoxLayout()

        self.config_mode_group = QButtonGroup(self)

        # 创建新配置选项
        self.new_config_radio = QRadioButton("🆕 创建空白配置（只添加设备，寄存器需手动配置）")
        self.new_config_radio.setChecked(True)
        self.config_mode_group.addButton(self.new_config_radio, 0)
        config_layout.addWidget(self.new_config_radio)

        # 复制配置选项
        self.copy_config_radio = QRadioButton("📋 复制已有设备配置（快速创建相似设备）")
        self.config_mode_group.addButton(self.copy_config_radio, 1)
        config_layout.addWidget(self.copy_config_radio)

        # 设备选择下拉框
        device_select_layout = QHBoxLayout()
        device_select_layout.addWidget(QLabel("选择源设备:"))
        self.source_device_combo = QComboBox()
        self.source_device_combo.setEnabled(False)
        self.source_device_combo.setMinimumWidth(350)

        # 填充已有设备列表
        self._populate_device_list()

        device_select_layout.addWidget(self.source_device_combo)
        device_select_layout.addStretch()
        config_layout.addLayout(device_select_layout)

        # 复制选项复选框
        copy_options_layout = QHBoxLayout()
        self.copy_registers = QCheckBox("复制寄存器配置")
        self.copy_registers.setChecked(True)
        self.copy_registers.setEnabled(False)
        self.copy_global_dedup = QCheckBox("复制全局去重配置")
        self.copy_global_dedup.setChecked(True)
        self.copy_global_dedup.setEnabled(False)
        self.copy_batch_number = QCheckBox("复制批号生成配置")
        self.copy_batch_number.setChecked(True)
        self.copy_batch_number.setEnabled(False)

        copy_options_layout.addWidget(self.copy_registers)
        copy_options_layout.addWidget(self.copy_global_dedup)
        copy_options_layout.addWidget(self.copy_batch_number)
        copy_options_layout.addStretch()
        config_layout.addLayout(copy_options_layout)

        config_group.setLayout(config_layout)
        layout.addWidget(config_group)

        # 说明文字
        hint_label = QLabel(
            "💡 提示：复制配置功能可以快速创建多个相同类型的Modbus设备。\n"
            "例如：有多台相同型号的PLC，只需要配置一台，然后复制配置即可。"
        )
        hint_label.setStyleSheet("color: #666; font-size: 11px; padding: 5px; background-color: #f0f8ff; border-radius: 4px;")
        hint_label.setWordWrap(True)
        layout.addWidget(hint_label)

        # 按钮
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("✅ 确定")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("❌ 取消")
        cancel_btn.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        # 连接信号
        self.new_config_radio.toggled.connect(self._on_config_mode_changed)
        self.copy_config_radio.toggled.connect(self._on_config_mode_changed)
        self.source_device_combo.currentIndexChanged.connect(self._on_source_device_changed)

    def _populate_device_list(self):
        """填充源设备列表"""
        self.source_device_combo.clear()
        if not self.existing_devices:
            self.source_device_combo.addItem("（无可用设备）")
            return

        for device in self.existing_devices:
            device_name = device.get("device_name", "未命名")
            ip = device.get("ip", "")
            port = device.get("port", 502)
            reg_count = len(device.get("registers", []))
            display_text = f"{device_name} ({ip}:{port}) - {reg_count}个寄存器"
            self.source_device_combo.addItem(display_text)

        if self.existing_devices:
            self.source_device_combo.setCurrentIndex(0)

    def _on_config_mode_changed(self):
        """配置模式切换处理"""
        is_copy_mode = self.copy_config_radio.isChecked()
        self.source_device_combo.setEnabled(is_copy_mode)
        self.copy_registers.setEnabled(is_copy_mode)
        self.copy_global_dedup.setEnabled(is_copy_mode)
        self.copy_batch_number.setEnabled(is_copy_mode)

    def _on_source_device_changed(self):
        """源设备切换时更新复制选项状态"""
        if self.copy_config_radio.isChecked():
            self._update_copy_options_preview()

    def _update_copy_options_preview(self):
        """更新复制选项的可用状态"""
        current_index = self.source_device_combo.currentIndex()
        if current_index < 0 or current_index >= len(self.existing_devices):
            return

        source_device = self.existing_devices[current_index]

        # 根据源设备的配置启用/禁用相应的复选框
        has_global_dedup = bool(source_device.get("global_deduplication"))
        has_batch_number = bool(source_device.get("batch_number_generator"))

        self.copy_global_dedup.setEnabled(has_global_dedup)
        self.copy_batch_number.setEnabled(has_batch_number)

        if not has_global_dedup:
            self.copy_global_dedup.setChecked(False)
        if not has_batch_number:
            self.copy_batch_number.setChecked(False)

    def get_device_data(self):
        """获取设备配置数据"""
        ip = self.ip_input.text().strip()
        port = self.port_input.value()
        device_name = self.device_name_input.text().strip()
        sample_interval = self.sample_interval_input.value() / 10.0  # 转换为实际秒数

        device_data = {
            "ip": ip,
            "port": port,
            "sample_interval": sample_interval,
            "device_name": device_name,
            "registers": [],
            "device_type": "",
            "location": "",
            "description": "",
            "manufacturer": "",
            "model": ""
        }

        # 如果选择复制配置
        if self.copy_config_radio.isChecked():
            current_index = self.source_device_combo.currentIndex()
            if current_index >= 0 and current_index < len(self.existing_devices):
                source_device = self.existing_devices[current_index]

                # 深度复制寄存器配置
                if self.copy_registers.isChecked():
                    import copy
                    device_data["registers"] = copy.deepcopy(source_device.get("registers", []))

                # 复制全局去重配置
                if self.copy_global_dedup.isChecked() and source_device.get("global_deduplication"):
                    import copy
                    device_data["global_deduplication"] = copy.deepcopy(source_device["global_deduplication"])

                # 复制批号生成配置
                if self.copy_batch_number.isChecked() and source_device.get("batch_number_generator"):
                    import copy
                    device_data["batch_number_generator"] = copy.deepcopy(source_device["batch_number_generator"])

                # 记录源设备名称（用于提示）
                device_data["_copied_from"] = source_device.get("device_name", "未知")

        return device_data

    def accept(self):
        """确定按钮处理"""
        ip = self.ip_input.text().strip()
        if not ip:
            QMessageBox.warning(self, "输入错误", "请输入设备IP地址")
            return

        # 验证IP格式
        parts = ip.split('.')
        if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
            QMessageBox.warning(self, "输入错误", "IP 地址格式不正确")
            return

        # 如果选择复制模式但没有可用设备
        if self.copy_config_radio.isChecked():
            if not self.existing_devices:
                QMessageBox.warning(self, "操作提示", "没有可复制的设备配置")
                return

            current_index = self.source_device_combo.currentIndex()
            if current_index < 0 or current_index >= len(self.existing_devices):
                QMessageBox.warning(self, "操作提示", "请选择要复制的源设备")
                return

        super().accept()


def main():
    app = QApplication(sys.argv)
    window = ModbusConfigTool()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
