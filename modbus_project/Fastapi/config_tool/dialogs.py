"""
对话框类模块
包含所有对话框组件
"""

import queue
import time
import threading
import re
from pathlib import Path
from PyQt6.QtWidgets import (
    QApplication, QDialog, QMessageBox, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QLineEdit, QSpinBox, QFileDialog, QGroupBox,
    QListWidget, QListWidgetItem, QCheckBox, QHeaderView, QInputDialog,
    QComboBox, QAbstractItemView, QHBoxLayout, QVBoxLayout
)
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QColor
import taos
try:
    from taos.connection import TaosConnection
except ImportError:
    TaosConnection = None

def connect_tdengine(host, port):
    """建立TDengine连接，兼容 taos.connect 和 TaosConnection"""
    if TaosConnection:
        return TaosConnection(host=host, port=port)
    elif hasattr(taos, 'connect'):
        return taos.connect(host=host, port=port)
    else:
        raise ImportError("无法找到有效的 TDengine 连接方法 (taos.connect 或 TaosConnection)")




class ColumnListWidget(QListWidget):
    """列表控件"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionMode(self.SelectionMode.SingleSelection)


class ColumnConfigDialog(QDialog):
    """列配置对话框"""

    def __init__(self, parent=None, columns=None):
        super().__init__(parent)
        self.setWindowTitle("列配置 - 显示/隐藏和排序")
        self.setGeometry(100, 100, 600, 600)
        # 允许窗口拉伸
        self.setSizeGripEnabled(True)

        self.columns = columns or []
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # 说明
        info_label = QLabel("勾选显示列，取消勾选隐藏列\n选中列后，使用 ↑ ↓ 按钮调整列的顺序\n双击列名可以设置自定义显示名称")
        info_label.setStyleSheet("color: #666; margin-bottom: 10px;")
        layout.addWidget(info_label)

        # 列表和按钮的水平布局
        h_layout = QHBoxLayout()

        # 左侧：列表
        self.list_widget = ColumnListWidget()
        self.list_widget.itemDoubleClicked.connect(self.edit_custom_name)
        # 设置列表的拉伸策略，使其能够随窗口大小调整
        from PyQt6.QtWidgets import QSizePolicy
        self.list_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.refresh_list()
        h_layout.addWidget(self.list_widget)

        # 右侧：上下按钮
        btn_layout = QVBoxLayout()

        up_btn = QPushButton("↑ 上移")
        up_btn.setMinimumHeight(40)
        up_btn.setMinimumWidth(80)
        up_btn.clicked.connect(self.move_up)
        btn_layout.addWidget(up_btn)

        down_btn = QPushButton("↓ 下移")
        down_btn.setMinimumHeight(40)
        down_btn.setMinimumWidth(80)
        down_btn.clicked.connect(self.move_down)
        btn_layout.addWidget(down_btn)

        btn_layout.addStretch()

        edit_name_btn = QPushButton("✏️ 编辑列名")
        edit_name_btn.setMinimumHeight(40)
        edit_name_btn.setMinimumWidth(80)
        edit_name_btn.clicked.connect(self.edit_current_custom_name)
        btn_layout.addWidget(edit_name_btn)

        h_layout.addLayout(btn_layout)
        layout.addLayout(h_layout)

        # 底部按钮
        bottom_btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.setMinimumHeight(40)
        ok_btn.setMinimumWidth(100)
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.setMinimumWidth(100)
        cancel_btn.clicked.connect(self.reject)
        bottom_btn_layout.addWidget(ok_btn)
        bottom_btn_layout.addWidget(cancel_btn)
        layout.addLayout(bottom_btn_layout)

        self.setLayout(layout)

    def refresh_list(self):
        """刷新列表"""
        self.list_widget.clear()

        for col in self.columns:
            # 获取显示名称
            display_name = col['name']
            custom_name = col.get('custom_name', '')
            if custom_name:
                display_name = f"{col['name']} → {custom_name}"

            # 创建复选框
            checkbox = QCheckBox(display_name)
            checkbox.setChecked(col.get('visible', True))
            checkbox.col_name = col['name']
            checkbox.stateChanged.connect(self.on_state_changed)

            # 添加到列表
            item = QListWidgetItem()
            item.setSizeHint(checkbox.sizeHint() + QSize(20, 10))
            item.setData(Qt.ItemDataRole.UserRole, col['name'])
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, checkbox)

    def on_state_changed(self):
        """当复选框状态改变时"""
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            checkbox = self.list_widget.itemWidget(item)
            if checkbox:
                col_name = checkbox.col_name
                for col in self.columns:
                    if col['name'] == col_name:
                        col['visible'] = checkbox.isChecked()
                        break

    def move_up(self):
        """选中的列向上移动"""
        current_row = self.list_widget.currentRow()
        if current_row <= 0:
            return

        # 交换columns中的顺序
        self.columns[current_row], self.columns[current_row - 1] = \
            self.columns[current_row - 1], self.columns[current_row]

        # 刷新列表并保持选中
        self.refresh_list()
        self.list_widget.setCurrentRow(current_row - 1)

    def move_down(self):
        """选中的列向下移动"""
        current_row = self.list_widget.currentRow()
        if current_row < 0 or current_row >= self.list_widget.count() - 1:
            return

        # 交换columns中的顺序
        self.columns[current_row], self.columns[current_row + 1] = \
            self.columns[current_row + 1], self.columns[current_row]

        # 刷新列表并保持选中
        self.refresh_list()
        self.list_widget.setCurrentRow(current_row + 1)

    def edit_current_custom_name(self):
        """编辑当前选中列的自定义名称（按钮调用）"""
        current_row = self.list_widget.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "提示", "请先选中一个列")
            return

        item = self.list_widget.item(current_row)
        if item:
            self.edit_custom_name(item)

    def edit_custom_name(self, item):
        """编辑自定义列名（双击调用）"""
        current_row = self.list_widget.row(item)
        if current_row < 0 or current_row >= len(self.columns):
            return

        col = self.columns[current_row]
        current_custom = col.get('custom_name', '')

        # 创建输入对话框
        text, ok = QInputDialog.getText(
            self,
            '设置自定义列名',
            f'原始列名: {col["name"]}\n\n请输入自定义显示名称（留空则使用原始名称）:',
            text=current_custom
        )

        if ok:
            col['custom_name'] = text.strip()
            self.refresh_list()
            self.list_widget.setCurrentRow(current_row)

    def get_columns(self):
        """获取更新后的列配置"""
        return self.columns


class MappingConfigDialog(QDialog):
    """映射配置对话框"""

    def __init__(self, parent=None, mappings=None, full_config=None):
        super().__init__(parent)
        self.setWindowTitle("产线名称到子表映射配置")
        self.setGeometry(100, 100, 800, 500)

        self.mappings = mappings or {}
        self.full_config = full_config or {}
        self.available_sub_tables = []  # 存储可用的子表列表
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # 说明
        info_label = QLabel("配置产线名称到数据库子表的映射关系\n例如：CP3# -> d_127_0_0_1_5023")
        info_label.setStyleSheet("color: #666; margin-bottom: 10px;")
        layout.addWidget(info_label)

        # 自动扫描和文件夹选择按钮
        scan_layout = QHBoxLayout()

        # 自动扫描按钮
        auto_scan_btn = QPushButton("🔍 自动扫描产线名称")
        auto_scan_btn.setMinimumHeight(40)
        auto_scan_btn.setStyleSheet("font-weight: bold; background-color: #4CAF50; color: white;")
        auto_scan_btn.clicked.connect(self.auto_scan_production_lines)
        scan_layout.addWidget(auto_scan_btn)

        # 文件夹选择按钮
        folder_btn = QPushButton("📁 选择产线文件夹")
        folder_btn.setMinimumHeight(40)
        folder_btn.setStyleSheet("font-weight: bold; background-color: #2196F3; color: white;")
        folder_btn.clicked.connect(self.select_production_folder)
        scan_layout.addWidget(folder_btn)

        # 加载数据库子表按钮
        load_db_btn = QPushButton("📋 加载数据库子表")
        load_db_btn.setMinimumHeight(40)
        load_db_btn.setStyleSheet("font-weight: bold; background-color: #FF9800; color: white;")
        load_db_btn.clicked.connect(self.load_sub_tables_from_config)
        scan_layout.addWidget(load_db_btn)

        scan_layout.addStretch()
        layout.addLayout(scan_layout)

        # 创建表格
        self.table = QTableWidget()
        self.table.setColumnCount(2)
        self.table.setHorizontalHeaderLabels(["产线名称", "数据库子表"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)

        # 填充数据
        self.populate_table()

        layout.addWidget(self.table)

        # 按钮布局
        btn_layout = QHBoxLayout()

        add_btn = QPushButton("添加映射")
        add_btn.clicked.connect(self.add_mapping)
        btn_layout.addWidget(add_btn)

        remove_btn = QPushButton("删除选中")
        remove_btn.clicked.connect(self.remove_mapping)
        btn_layout.addWidget(remove_btn)
        
        # 清空按钮
        clear_btn = QPushButton("清空所有")
        clear_btn.clicked.connect(self.clear_all_mappings)
        btn_layout.addWidget(clear_btn)

        layout.addLayout(btn_layout)

        # 底部按钮
        bottom_btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.setMinimumHeight(40)
        ok_btn.setMinimumWidth(100)
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.setMinimumWidth(100)
        cancel_btn.clicked.connect(self.reject)
        bottom_btn_layout.addWidget(ok_btn)
        bottom_btn_layout.addWidget(cancel_btn)
        layout.addLayout(bottom_btn_layout)

        self.setLayout(layout)

    def populate_table(self):
        """填充表格数据"""
        self.table.setRowCount(0)
        for line_name, sub_table in self.mappings.items():
            row = self.table.rowCount()
            self.table.insertRow(row)

            # 产线名称列
            self.table.setItem(row, 0, QTableWidgetItem(line_name))

            # 数据库子表列 - 如果有加载的子表列表,则使用下拉框
            if self.available_sub_tables:
                combo = QComboBox()
                combo.setEditable(True)  # 允许手动输入
                combo.addItem("")  # 添加空选项
                combo.addItems(self.available_sub_tables)

                # 设置当前值
                index = combo.findText(sub_table)
                if index >= 0:
                    combo.setCurrentIndex(index)
                else:
                    combo.setCurrentText(sub_table)

                # 当选择改变时,更新映射
                combo.currentTextChanged.connect(lambda text, ln=line_name: self.update_sub_table_mapping(ln, text))

                self.table.setCellWidget(row, 1, combo)
            else:
                # 没有加载子表列表,使用普通文本项
                self.table.setItem(row, 1, QTableWidgetItem(sub_table))

    def update_sub_table_mapping(self, line_name, sub_table):
        """更新产线的子表映射"""
        if line_name in self.mappings:
            self.mappings[line_name] = sub_table

    def add_mapping(self):
        """添加新映射"""
        line_name, ok1 = QInputDialog.getText(self, '添加映射', '请输入产线名称:')
        if ok1 and line_name:
            sub_table, ok2 = QInputDialog.getText(self, '添加映射', '请输入对应的数据库子表名:')
            if ok2 and sub_table:
                self.mappings[line_name] = sub_table
                self.populate_table()

    def remove_mapping(self):
        """删除选中的映射"""
        current_row = self.table.currentRow()
        if current_row >= 0:
            line_name = self.table.item(current_row, 0).text()
            if line_name in self.mappings:
                del self.mappings[line_name]
                self.table.removeRow(current_row)
        else:
            QMessageBox.warning(self, "提示", "请先选中一行")

    def get_mappings(self):
        """获取映射配置"""
        # 从表格中获取最新的映射
        updated_mappings = {}
        for row in range(self.table.rowCount()):
            line_name_item = self.table.item(row, 0)
            if line_name_item:
                line_name = line_name_item.text()

                # 获取子表值(可能是下拉框或文本项)
                sub_table_widget = self.table.cellWidget(row, 1)
                if sub_table_widget:
                    # 如果是下拉框
                    sub_table = sub_table_widget.currentText()
                else:
                    # 如果是文本项
                    sub_table_item = self.table.item(row, 1)
                    sub_table = sub_table_item.text() if sub_table_item else ""

                updated_mappings[line_name] = sub_table
        return updated_mappings

    def auto_scan_production_lines(self):
        """自动扫描产线名称"""
        try:
            # 默认的WebServer路径
            base_path = Path("c:/Users/Rich/Desktop/ModbusToWeb/WebServer/vue-vben-admin-5.5.9/apps/web-ele/src/views/production/space-pouch")
            
            if not base_path.exists():
                QMessageBox.warning(self, "提示", f"默认路径不存在：\n{base_path}")
                return
            
            # 扫描所有子文件夹
            production_folders = []
            for folder in base_path.iterdir():
                if folder.is_dir():
                    production_folders.append(folder.name)
            
            if not production_folders:
                QMessageBox.warning(self, "提示", "未找到产线文件夹")
                return
            
            # 询问用户是否要自动添加
            reply = QMessageBox.question(
                self, 
                "自动扫描", 
                f"找到 {len(production_folders)} 个产线文件夹：\n{', '.join(production_folders)}\n\n是否自动添加到映射表中？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                # 自动添加产线名称（子表需要手动填写）
                for folder_name in production_folders:
                    # 转换文件夹名称为产线名称格式
                    # 例如：cp5-1 -> CP5-1#
                    line_name = folder_name.upper() + "#"
                    if line_name not in self.mappings:
                        self.mappings[line_name] = ""  # 子表为空，需要手动填写
                
                self.populate_table()
                QMessageBox.information(self, "成功", f"已添加 {len(production_folders)} 个产线名称到映射表")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"自动扫描失败：\n{str(e)}")

    def select_production_folder(self):
        """选择产线文件夹"""
        try:
            # 打开文件夹选择对话框
            folder_path = QFileDialog.getExistingDirectory(
                self,
                "选择产线文件夹",
                "c:/Users/Rich/Desktop/ModbusToWeb",
                QFileDialog.Option.ShowDirsOnly
            )
            
            if not folder_path:
                return
            
            folder_path = Path(folder_path)
            
            # 检查文件夹中是否有 index.vue 文件
            vue_files = list(folder_path.glob("*.vue"))
            if not vue_files:
                QMessageBox.warning(self, "提示", "选择的文件夹中没有找到 .vue 文件")
                return
            
            # 尝试从 index.vue 文件中提取产线名称
            line_name = self.extract_line_name_from_vue(folder_path)
            if not line_name:
                # 使用文件夹名称作为产线名称
                line_name = folder_path.name.upper() + "#"
            
            # 添加到映射表
            if line_name not in self.mappings:
                self.mappings[line_name] = ""  # 子表为空，需要手动填写
                self.populate_table()
                QMessageBox.information(self, "成功", f"已添加产线：{line_name}")
            else:
                QMessageBox.information(self, "提示", f"产线 {line_name} 已存在")
                
        except Exception as e:
            QMessageBox.critical(self, "错误", f"选择文件夹失败：\n{str(e)}")

    def extract_line_name_from_vue(self, folder_path):
        """从 index.vue 文件中提取产线名称"""
        try:
            vue_file = folder_path / "index.vue"
            if not vue_file.exists():
                return None
            
            # 读取文件内容
            with open(vue_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 查找 h1 标签中的产线名称
            import re
            pattern = r'<h1[^>]*>([^<]+)</h1>'
            matches = re.findall(pattern, content)
            
            if matches:
                # 提取第一个 h1 标签的内容
                line_name = matches[0].strip()
                # 清理可能的 HTML 实体和多余空格
                line_name = line_name.replace('&nbsp;', ' ').strip()
                return line_name
            
            return None
            
        except Exception as e:
            print(f"提取产线名称失败：{e}")
            return None

    def clear_all_mappings(self):
        """清空所有映射"""
        reply = QMessageBox.question(
            self,
            "确认清空",
            "确定要清空所有产线映射吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.mappings.clear()
            self.populate_table()
            QMessageBox.information(self, "成功", "已清空所有映射")

    def load_sub_tables_from_config(self):
        """从配置文件中加载已添加的子表和合并表"""
        if not self.full_config:
            QMessageBox.warning(self, "警告", "没有可用的配置数据")
            return

        configured_tables = []

        # 从 tables 配置中获取子表
        tables = self.full_config.get('tables', [])
        for table in tables:
            sub_table = table.get('sub_table')
            if sub_table:
                configured_tables.append(sub_table)

        # 从 merged_tables 配置中获取合并表的名称（直接使用名称，不加前缀）
        merged_tables = self.full_config.get('merged_tables', [])
        for merged_table in merged_tables:
            name = merged_table.get('name')
            if name:
                configured_tables.append(name)  # 直接添加名称，不加前缀

        if not configured_tables:
            QMessageBox.information(self, "提示", "配置文件中没有已配置的子表")
            return

        # 保存到可用子表列表
        self.available_sub_tables = sorted(configured_tables)

        # 刷新表格,添加下拉框
        self.populate_table()

        QMessageBox.information(self, "成功", f"已加载 {len(self.available_sub_tables)} 个子表/合并表\n现在可以在表格中直接选择子表了")


class TableConfigDialog(QDialog):
    """表配置对话框"""

    def __init__(self, parent=None, table_data=None, db_config=None, full_config=None):
        super().__init__(parent)
        self.setWindowTitle("表配置")
        self.setGeometry(100, 100, 700, 500)

        self.table_data = table_data or {}
        self.db_config = db_config or {}
        self.full_config = full_config or {}
        self.columns = self.table_data.get('columns', [])
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # 数据库名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("数据库名称:"))
        self.db_name_input = QLineEdit()
        self.db_name_input.setText(self.table_data.get('database_name', 'modbusdb'))
        h_layout.addWidget(self.db_name_input)
        layout.addLayout(h_layout)

        # 超级表名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("超级表名称:"))
        self.super_table_input = QComboBox()
        self.super_table_input.setEditable(True)  # 允许手动输入
        self.super_table_input.setMinimumWidth(200)
        if self.table_data.get('super_table'):
            self.super_table_input.addItem(self.table_data.get('super_table', ''))
            self.super_table_input.setCurrentText(self.table_data.get('super_table', ''))
        h_layout.addWidget(self.super_table_input)

        # 加载超级表按钮
        load_stable_btn = QPushButton("🔍 加载超级表")
        load_stable_btn.setMaximumWidth(100)
        load_stable_btn.clicked.connect(self.load_super_tables)
        h_layout.addWidget(load_stable_btn)
        layout.addLayout(h_layout)

        # 子表名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("子表名称:"))
        self.sub_table_input = QComboBox()
        self.sub_table_input.setEditable(True)  # 允许手动输入
        self.sub_table_input.setMinimumWidth(200)
        if self.table_data.get('sub_table'):
            self.sub_table_input.addItem(self.table_data.get('sub_table', ''))
            self.sub_table_input.setCurrentText(self.table_data.get('sub_table', ''))
        h_layout.addWidget(self.sub_table_input)

        # 从配置加载按钮
        load_from_config_btn = QPushButton("📋 从配置加载")
        load_from_config_btn.setMaximumWidth(100)
        load_from_config_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold;")
        load_from_config_btn.clicked.connect(self.load_sub_tables_from_config)
        h_layout.addWidget(load_from_config_btn)

        # 加载子表按钮
        load_sub_btn = QPushButton("🔍 加载子表")
        load_sub_btn.setMaximumWidth(100)
        load_sub_btn.clicked.connect(self.load_sub_tables)
        h_layout.addWidget(load_sub_btn)

        # 从数据库读取列按钮
        load_cols_btn = QPushButton("📥 读取列")
        load_cols_btn.setMaximumWidth(80)
        load_cols_btn.clicked.connect(self.load_columns_from_db)
        h_layout.addWidget(load_cols_btn)
        layout.addLayout(h_layout)

        # 时间戳列名
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("时间戳列名:"))
        self.ts_column_input = QLineEdit()
        self.ts_column_input.setText(self.table_data.get('timestamp_column', 'ts'))
        h_layout.addWidget(self.ts_column_input)
        layout.addLayout(h_layout)

        # 显示行数
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("显示行数:"))
        self.limit_spin = QSpinBox()
        self.limit_spin.setMinimum(1)
        self.limit_spin.setMaximum(10000)
        self.limit_spin.setValue(self.table_data.get('limit', 100))
        h_layout.addWidget(self.limit_spin)
        layout.addLayout(h_layout)

        # 列配置按钮
        if self.columns:
            col_btn = QPushButton("⚙️  配置列（显示/隐藏/排序）")
            col_btn.clicked.connect(self.config_columns)
            layout.addWidget(col_btn)

        layout.addStretch()

        # 按钮
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def _run_db_query_with_timeout(self, query_func, timeout=5):
        """带超时的数据库查询通用方法"""
        result_queue = queue.Queue()

        def worker():
            try:
                result = query_func()
                result_queue.put(('success', result))
            except Exception as e:
                result_queue.put(('error', str(e)))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        start_time = time.time()
        while thread.is_alive() and (time.time() - start_time) < timeout:
            QApplication.processEvents()
            time.sleep(0.1)

        if thread.is_alive():
            return ('timeout', f'操作超时（{timeout}秒）')

        try:
            return result_queue.get_nowait()
        except queue.Empty:
            return ('error', '未知错误')

    def load_super_tables(self):
        """从数据库加载超级表和普通表列表（带超时）"""
        db_name = self.db_name_input.text().strip()
        if not db_name:
            QMessageBox.warning(self, "警告", "请先输入数据库名称")
            return

        ip = self.db_config.get('ip', '192.0.2.50')
        port = self.db_config.get('port', 6030)

        # 保存当前选中的值（在修改UI之前）
        current_text = self.super_table_input.currentText().strip()

        def query_func():
            conn = connect_tdengine(host=ip, port=port)
            cursor = conn.cursor()

            result = {'stables': [], 'normal_tables': []}

            # 获取超级表列表
            cursor.execute(f"SELECT stable_name FROM information_schema.ins_stables WHERE db_name='{db_name}'")
            stables = cursor.fetchall()
            result['stables'] = [s[0] for s in stables if s[0]]

            # 获取普通表列表（stable_name 为空的表）
            cursor.execute(f"SELECT table_name FROM information_schema.ins_tables WHERE db_name='{db_name}' AND (stable_name IS NULL OR stable_name = '')")
            normal_tables = cursor.fetchall()
            result['normal_tables'] = [t[0] for t in normal_tables if t[0]]

            cursor.close()
            conn.close()
            return result

        # 显示加载中状态
        self.super_table_input.setEnabled(False)
        self.super_table_input.setEditText("加载中...")
        QApplication.processEvents()

        status, data = self._run_db_query_with_timeout(query_func, timeout=10)

        self.super_table_input.setEnabled(True)

        if status == 'timeout':
            self.super_table_input.setEditText(current_text)
            QMessageBox.critical(self, "超时", f"加载表超时！\n\n请检查:\n1. 数据库连接是否正常\n2. 网络是否可达")
        elif status == 'error':
            self.super_table_input.setEditText(current_text)
            QMessageBox.critical(self, "错误", f"加载表失败: {data}")
        else:
            self.super_table_input.clear()

            stables = data.get('stables', [])
            normal_tables = data.get('normal_tables', [])

            # 添加超级表（带前缀标识）
            for stable in stables:
                self.super_table_input.addItem(f"[超级表] {stable}")

            # 添加普通表（带前缀标识）
            for table in normal_tables:
                self.super_table_input.addItem(f"[普通表] {table}")

            total = len(stables) + len(normal_tables)

            if total > 0:
                # 恢复之前的选中值（如果存在于新列表中）
                if current_text:
                    index = self.super_table_input.findText(current_text)
                    if index >= 0:
                        self.super_table_input.setCurrentIndex(index)

                msg = f"找到 {len(stables)} 个超级表，{len(normal_tables)} 个普通表:\n\n"
                if stables:
                    msg += "超级表:\n" + "\n".join(f"  • {s}" for s in stables) + "\n\n"
                if normal_tables:
                    msg += "普通表:\n" + "\n".join(f"  • {t}" for t in normal_tables)
                QMessageBox.information(self, "成功", msg)
            else:
                QMessageBox.information(self, "提示", "该数据库中没有表")

    def load_sub_tables(self):
        """从数据库加载子表列表（带超时）"""
        db_name = self.db_name_input.text().strip()
        super_table_raw = self.super_table_input.currentText().strip()

        # 去除前缀标识
        super_table = super_table_raw
        is_normal_table = False
        if super_table_raw.startswith('[超级表] '):
            super_table = super_table_raw.replace('[超级表] ', '')
        elif super_table_raw.startswith('[普通表] '):
            super_table = super_table_raw.replace('[普通表] ', '')
            is_normal_table = True

        if not db_name:
            QMessageBox.warning(self, "警告", "请先输入数据库名称")
            return

        # 如果选择的是普通表，直接将其作为子表
        if is_normal_table:
            self.sub_table_input.clear()
            self.sub_table_input.addItem(super_table)
            self.sub_table_input.setCurrentText(super_table)
            QMessageBox.information(self, "提示", f"已选择普通表: {super_table}")
            return

        ip = self.db_config.get('ip', '192.0.2.50')
        port = self.db_config.get('port', 6030)

        def query_func():
            conn = connect_tdengine(host=ip, port=port)
            cursor = conn.cursor()
            cursor.execute(f"USE {db_name}")

            sub_tables = []
            if super_table:
                # 查询超级表下的子表
                cursor.execute(f"SELECT table_name FROM information_schema.ins_tables WHERE db_name='{db_name}' AND stable_name='{super_table}'")
                tables = cursor.fetchall()
                sub_tables = [t[0] for t in tables if t[0]]
            else:
                # 加载所有表
                cursor.execute(f"SELECT table_name FROM information_schema.ins_tables WHERE db_name='{db_name}'")
                tables = cursor.fetchall()
                sub_tables = [t[0] for t in tables if t[0]]

            cursor.close()
            conn.close()
            return sub_tables

        # 显示加载中状态
        self.sub_table_input.setEnabled(False)
        self.sub_table_input.setEditText("加载中...")
        QApplication.processEvents()

        status, data = self._run_db_query_with_timeout(query_func)

        self.sub_table_input.setEnabled(True)

        if status == 'timeout':
            self.sub_table_input.setEditText("")
            QMessageBox.critical(self, "超时", f"加载子表超时！\n\n请检查:\n1. 数据库连接是否正常\n2. 网络是否可达")
        elif status == 'error':
            self.sub_table_input.setEditText("")
            QMessageBox.critical(self, "错误", f"加载子表失败: {data}")
        else:
            current_text = self.sub_table_input.currentText()
            if current_text == "加载中...":
                current_text = ""

            self.sub_table_input.clear()
            if data:
                for table in data:
                    self.sub_table_input.addItem(table)

                if current_text:
                    index = self.sub_table_input.findText(current_text)
                    if index >= 0:
                        self.sub_table_input.setCurrentIndex(index)

                QMessageBox.information(self, "成功", f"找到 {len(data)} 个子表")
            else:
                QMessageBox.information(self, "提示", "未找到子表")

    def load_columns_from_db(self):
        """从数据库读取列（带超时）"""
        sub_table = self.sub_table_input.currentText().strip()
        if not sub_table:
            QMessageBox.warning(self, "警告", "请先选择或输入子表名称")
            return

        db_name = self.db_name_input.text().strip()
        ip = self.db_config.get('ip', '192.0.2.50')
        port = self.db_config.get('port', 6030)

        def query_func():
            conn = connect_tdengine(host=ip, port=port)
            cursor = conn.cursor()
            cursor.execute(f"USE {db_name}")
            cursor.execute(f"DESCRIBE `{sub_table}`")
            columns_info = cursor.fetchall()
            cursor.close()
            conn.close()

            columns = []
            for col_info in columns_info:
                columns.append({
                    'name': col_info[0],
                    'visible': True,
                    'custom_name': ''
                })
            return columns

        status, data = self._run_db_query_with_timeout(query_func)

        if status == 'timeout':
            QMessageBox.critical(self, "超时", f"读取列信息超时！\n\n请检查:\n1. 数据库连接是否正常\n2. 网络是否可达")
        elif status == 'error':
            QMessageBox.critical(self, "错误", f"读取数据库列失败: {data}")
        else:
            if data:
                # 保留已有的 custom_name 和 visible 设置
                old_columns_map = {col['name']: col for col in self.columns}

                # 更新列配置，保留已有配置
                for new_col in data:
                    col_name = new_col['name']
                    if col_name in old_columns_map:
                        # 保留已有的 custom_name 和 visible 设置
                        old_col = old_columns_map[col_name]
                        new_col['custom_name'] = old_col.get('custom_name', '')
                        new_col['visible'] = old_col.get('visible', True)

                self.columns = data
                QMessageBox.information(self, "成功", f"读取到 {len(self.columns)} 列数据\n已保留原有的列名配置")
            else:
                QMessageBox.warning(self, "警告", "表不存在或没有列")

    def load_sub_tables_from_config(self):
        """从配置文件中加载已配置的子表和合并表"""
        if not self.full_config:
            QMessageBox.warning(self, "警告", "没有可用的配置数据")
            return

        # 获取已配置的子表
        configured_sub_tables = []
        
        # 从 tables 配置中获取子表
        tables = self.full_config.get('tables', [])
        for table in tables:
            sub_table = table.get('sub_table')
            if sub_table:
                configured_sub_tables.append(sub_table)
        
        # 从 merged_tables 配置中获取合并表（直接使用名称，不加前缀）
        merged_tables = self.full_config.get('merged_tables', [])
        for merged_table in merged_tables:
            name = merged_table.get('name')
            if name:
                configured_sub_tables.append(name)  # 直接添加名称，不加前缀
        
        # 从 line_to_sub_table_mapping 中获取映射的子表
        line_mapping = self.full_config.get('line_to_sub_table_mapping', {})
        for line_name, sub_table in line_mapping.items():
            if line_name and line_name not in configured_sub_tables:
                configured_sub_tables.append(f"[产线] {line_name}")
            if sub_table and sub_table not in configured_sub_tables:
                configured_sub_tables.append(f"[映射表] {sub_table}")

        if not configured_sub_tables:
            QMessageBox.information(self, "提示", "配置文件中没有已配置的子表")
            return

        # 保存当前选中的值
        current_text = self.sub_table_input.currentText().strip()

        # 清空并添加配置的子表
        self.sub_table_input.clear()
        for table in sorted(configured_sub_tables):
            self.sub_table_input.addItem(table)

        # 恢复之前的选中值（如果存在于新列表中）
        if current_text:
            index = self.sub_table_input.findText(current_text)
            if index >= 0:
                self.sub_table_input.setCurrentIndex(index)

        QMessageBox.information(self, "成功", f"从配置中加载了 {len(configured_sub_tables)} 个子表/合并表")

    def config_columns(self):
        """配置列"""
        dialog = ColumnConfigDialog(self, self.columns)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.columns = dialog.get_columns()
            QMessageBox.information(self, "成功", "列配置已更新")

    def get_data(self):
        """获取配置数据"""
        # 去除超级表前缀
        super_table = self.super_table_input.currentText()
        if super_table.startswith('[超级表] '):
            super_table = super_table.replace('[超级表] ', '')
        elif super_table.startswith('[普通表] '):
            super_table = super_table.replace('[普通表] ', '')

        # 处理子表名称，去除前缀
        sub_table = self.sub_table_input.currentText()
        original_sub_table = sub_table  # 保存原始值用于判断

        # 检查是否是合并表（从配置中查找）
        is_merged_table = False
        if self.full_config:
            merged_tables = self.full_config.get('merged_tables', [])
            for mt in merged_tables:
                if mt.get('name') == sub_table:
                    is_merged_table = True
                    break

        # 去除前缀（用于向后兼容）
        if sub_table.startswith('[合并表] '):
            sub_table = sub_table.replace('[合并表] ', '')
        elif sub_table.startswith('[映射表] '):
            sub_table = sub_table.replace('[映射表] ', '')
        elif sub_table.startswith('[产线] '):
            sub_table = sub_table.replace('[产线] ', '')

        return {
            'database_name': self.db_name_input.text(),
            'super_table': super_table,
            'sub_table': sub_table,
            'timestamp_column': self.ts_column_input.text(),
            'limit': self.limit_spin.value(),
            'columns': self.columns,
            'type': 'merged' if is_merged_table else 'normal'  # 根据是否是合并表标记类型
        }


class MergeTablesDialog(QDialog):
    """合并表配置对话框"""

    def __init__(self, parent=None, merge_data=None, db_config=None):
        super().__init__(parent)
        self.setWindowTitle("合并表配置")
        self.setGeometry(100, 100, 800, 600)

        self.merge_data = merge_data or {}
        self.db_config = db_config or {}
        self.available_tables = []
        self.selected_tables = self.merge_data.get('sub_tables', [])
        self.columns = self.merge_data.get('columns', [])
        self.init_ui()

        # 初始化时自动加载所有表
        if self.db_name_input.text().strip():
            self.load_all_tables()
        elif self.merge_data.get('super_table'):
            self.load_available_tables()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # 配置名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("配置名称:"))
        self.name_input = QLineEdit()
        self.name_input.setText(self.merge_data.get('name', '合并表'))
        self.name_input.setPlaceholderText("请输入合并表的显示名称")
        h_layout.addWidget(self.name_input)
        layout.addLayout(h_layout)

        # 数据库名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("数据库名称:"))
        self.db_name_input = QLineEdit()
        self.db_name_input.setText(self.merge_data.get('database_name', 'modbusdb'))
        h_layout.addWidget(self.db_name_input)
        layout.addLayout(h_layout)

        # 超级表名称
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("超级表名称:"))
        self.super_table_input = QLineEdit()
        self.super_table_input.setText(self.merge_data.get('super_table', ''))
        h_layout.addWidget(self.super_table_input)

        load_btn = QPushButton("🔍 查找子表")
        load_btn.setMaximumWidth(100)
        load_btn.clicked.connect(self.load_available_tables)
        h_layout.addWidget(load_btn)

        # 添加"加载所有表"按钮
        load_all_btn = QPushButton("📋 加载所有表")
        load_all_btn.setMaximumWidth(120)
        load_all_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold;")
        load_all_btn.clicked.connect(self.load_all_tables)
        h_layout.addWidget(load_all_btn)
        layout.addLayout(h_layout)

        # 两个列表的布局
        h_layout = QHBoxLayout()

        # 左侧：可用子表
        left_group = QGroupBox("可用子表")
        left_layout = QVBoxLayout()
        self.available_list = QListWidget()
        self.available_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        left_layout.addWidget(self.available_list)

        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(lambda: self.available_list.selectAll())
        left_layout.addWidget(select_all_btn)

        left_group.setLayout(left_layout)
        h_layout.addWidget(left_group)

        # 中间：操作按钮
        btn_layout = QVBoxLayout()
        btn_layout.addStretch()

        add_btn = QPushButton(">> 添加")
        add_btn.setMinimumHeight(40)
        add_btn.clicked.connect(self.add_selected)
        btn_layout.addWidget(add_btn)

        remove_btn = QPushButton("<< 移除")
        remove_btn.setMinimumHeight(40)
        remove_btn.clicked.connect(self.remove_selected)
        btn_layout.addWidget(remove_btn)

        btn_layout.addStretch()
        h_layout.addLayout(btn_layout)

        # 右侧：已选子表
        right_group = QGroupBox("已选子表（将合并显示）")
        right_layout = QVBoxLayout()
        self.selected_list = QListWidget()
        self.selected_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)

        for table in self.selected_tables:
            self.selected_list.addItem(QListWidgetItem(table))

        right_layout.addWidget(self.selected_list)

        move_layout = QHBoxLayout()
        up_btn = QPushButton("↑ 上移")
        up_btn.clicked.connect(lambda: self.move_item(-1))
        down_btn = QPushButton("↓ 下移")
        down_btn.clicked.connect(lambda: self.move_item(1))
        move_layout.addWidget(up_btn)
        move_layout.addWidget(down_btn)
        right_layout.addLayout(move_layout)

        right_group.setLayout(right_layout)
        h_layout.addWidget(right_group)

        layout.addLayout(h_layout)

        # 列配置部分
        col_group = QGroupBox("列配置")
        col_layout = QVBoxLayout()

        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("时间戳列名:"))
        self.ts_column_input = QLineEdit()
        self.ts_column_input.setText(self.merge_data.get('timestamp_column', 'ts'))
        h_layout.addWidget(self.ts_column_input)
        col_layout.addLayout(h_layout)

        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("显示行数:"))
        self.limit_spin = QSpinBox()
        self.limit_spin.setMinimum(1)
        self.limit_spin.setMaximum(10000)
        self.limit_spin.setValue(self.merge_data.get('limit', 100))
        h_layout.addWidget(self.limit_spin)
        col_layout.addLayout(h_layout)

        # 添加"获取所有列"按钮（始终显示）
        get_cols_btn = QPushButton("📥 获取所有子表的列")
        get_cols_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        get_cols_btn.clicked.connect(self.auto_get_columns)
        col_layout.addWidget(get_cols_btn)

        if self.columns:
            col_btn = QPushButton("⚙️  配置列（显示/隐藏/排序）")
            col_btn.clicked.connect(self.config_columns)
            col_layout.addWidget(col_btn)

        col_group.setLayout(col_layout)
        layout.addWidget(col_group)

        # 按钮
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.setMinimumHeight(40)
        ok_btn.setMinimumWidth(100)
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.setMinimumWidth(100)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def load_available_tables(self):
        """加载可用子表"""
        super_table = self.super_table_input.text().strip()
        if not super_table:
            # 如果没有输入超级表名，直接加载所有表
            self.load_all_tables()
            return

        try:
            conn = connect_tdengine(
                host=self.db_config.get('ip', '192.0.2.50'),
                port=self.db_config.get('port', 6030)
            )
            cursor = conn.cursor()

            db_name = self.db_name_input.text().strip()
            cursor.execute(f"USE {db_name}")

            available_tables = []

            # 尝试多种查询方式
            try:
                # 方法1: 使用反引号包裹超级表名
                cursor.execute(f"SELECT DISTINCT tbname FROM `{super_table}`")
                tables = cursor.fetchall()
                available_tables = [table[0] for table in tables if table[0]]
            except Exception as e1:
                try:
                    # 方法2: 使用 information_schema
                    cursor.execute(f"SELECT tbname FROM information_schema.ins_tables WHERE db_name='{db_name}' AND stable_name='{super_table}'")
                    tables = cursor.fetchall()
                    available_tables = [table[0] for table in tables if table[0]]
                except Exception as e2:
                    print(f"查找子表失败: {e2}")

            if not available_tables:
                # 如果找不到，提示并加载所有表
                QMessageBox.information(self, "提示",
                    f"超级表 '{super_table}' 下未找到子表\n将为您加载数据库中的所有表")
                self.load_all_tables()
                cursor.close()
                conn.close()
                return

            # 更新列表
            self.available_list.clear()
            for table in available_tables:
                item = QListWidgetItem(table)
                if table in self.selected_tables:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self.available_list.addItem(item)

            cursor.close()
            conn.close()

            QMessageBox.information(self, "成功", f"找到 {len(available_tables)} 个子表")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载子表失败: {e}\n将尝试加载所有表")
            self.load_all_tables()

    def load_all_tables(self):
        """加载数据库中所有的表"""
        try:
            conn = connect_tdengine(
                host=self.db_config.get('ip', '192.0.2.50'),
                port=self.db_config.get('port', 6030)
            )
            cursor = conn.cursor()

            db_name = self.db_name_input.text().strip()
            if not db_name:
                QMessageBox.warning(self, "警告", "请先输入数据库名称")
                return

            cursor.execute(f"USE {db_name}")
            cursor.execute("SHOW TABLES")
            all_tables = cursor.fetchall()

            available_tables = [table[0] for table in all_tables if table[0]]

            # 更新列表
            self.available_list.clear()
            for table in available_tables:
                item = QListWidgetItem(table)
                if table in self.selected_tables:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                    item.setBackground(QColor('#e0e0e0'))
                self.available_list.addItem(item)

            cursor.close()
            conn.close()

            if available_tables:
                QMessageBox.information(self, "成功", f"找到 {len(available_tables)} 个表\n（包括普通表和子表）")
            else:
                QMessageBox.warning(self, "提示", "数据库中没有找到任何表")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载所有表失败: {e}")

    def add_selected(self):
        """添加选中的子表"""
        selected_items = self.available_list.selectedItems()
        for item in selected_items:
            table_name = item.text()
            if table_name not in self.selected_tables:
                self.selected_tables.append(table_name)
                self.selected_list.addItem(QListWidgetItem(table_name))
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)

    def remove_selected(self):
        """移除选中的子表"""
        selected_items = self.selected_list.selectedItems()
        rows_to_remove = []

        for item in selected_items:
            table_name = item.text()
            if table_name in self.selected_tables:
                self.selected_tables.remove(table_name)
                row = self.selected_list.row(item)
                rows_to_remove.append(row)

        for row in sorted(rows_to_remove, reverse=True):
            self.selected_list.takeItem(row)

        self.load_available_tables()

    def move_item(self, direction):
        """上下移动已选子表"""
        current_row = self.selected_list.currentRow()
        if current_row < 0:
            return

        new_row = current_row + direction
        if 0 <= new_row < self.selected_list.count():
            item = self.selected_list.takeItem(current_row)
            self.selected_list.insertItem(new_row, item)
            self.selected_list.setCurrentRow(new_row)

            table_name = self.selected_tables.pop(current_row)
            self.selected_tables.insert(new_row, table_name)

    def auto_get_columns(self):
        """自动获取所有子表的列"""
        if not self.selected_tables:
            QMessageBox.warning(self, "警告", "请先选择至少一个子表")
            return

        try:
            conn = connect_tdengine(
                host=self.db_config.get('ip', '192.0.2.50'),
                port=self.db_config.get('port', 6030)
            )
            cursor = conn.cursor()

            db_name = self.db_name_input.text()
            cursor.execute(f"USE {db_name}")

            # 保存已有的列配置
            old_columns_map = {col['name']: col for col in self.columns}

            all_columns = {}
            column_sources = {}  # 记录每个列来自哪些表

            for sub_table in self.selected_tables:
                try:
                    cursor.execute(f"DESCRIBE `{sub_table}`")
                    columns_info = cursor.fetchall()

                    for col_info in columns_info:
                        col_name = col_info[0]
                        if col_name not in all_columns:
                            # 如果该列之前存在配置，保留配置
                            if col_name in old_columns_map:
                                old_col = old_columns_map[col_name]
                                all_columns[col_name] = {
                                    'name': col_name,
                                    'visible': old_col.get('visible', True),
                                    'custom_name': old_col.get('custom_name', '')
                                }
                            else:
                                all_columns[col_name] = {
                                    'name': col_name,
                                    'visible': True,
                                    'custom_name': ''
                                }
                            column_sources[col_name] = []
                        column_sources[col_name].append(sub_table)
                except Exception as e:
                    print(f"获取表 {sub_table} 的列失败: {e}")

            if not all_columns:
                QMessageBox.warning(self, "警告", "无法获取任何表的列信息")
                return

            self.columns = list(all_columns.values())

            cursor.close()
            conn.close()

            # 构建详细的消息
            msg = f"✓ 成功获取列信息！\n\n"
            msg += f"子表数量: {len(self.selected_tables)}\n"
            msg += f"总列数: {len(self.columns)}\n\n"
            msg += "获取到的列:\n"

            # 显示所有列名（最多显示前20个）
            display_cols = self.columns[:20] if len(self.columns) > 20 else self.columns
            for i, col in enumerate(display_cols, 1):
                sources = column_sources.get(col['name'], [])
                msg += f"  {i}. {col['name']} (来自 {len(sources)} 个表)\n"

            if len(self.columns) > 20:
                msg += f"  ... 还有 {len(self.columns) - 20} 个列\n"

            msg += "\n已保留原有的列名中文配置"

            QMessageBox.information(self, "成功", msg)

        except Exception as e:
            QMessageBox.critical(self, "错误", f"获取列结构失败: {e}")

    def config_columns(self):
        """配置列"""
        if not self.columns:
            self.auto_get_columns()
            if not self.columns:
                return

        dialog = ColumnConfigDialog(self, self.columns)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.columns = dialog.get_columns()
            QMessageBox.information(self, "成功", f"列配置已更新（共 {len(self.columns)} 列）")

    def get_data(self):
        """获取配置数据"""
        return {
            'name': self.name_input.text(),
            'database_name': self.db_name_input.text(),
            'super_table': self.super_table_input.text(),
            'sub_tables': self.selected_tables.copy(),
            'timestamp_column': self.ts_column_input.text(),
            'limit': self.limit_spin.value(),
            'columns': self.columns,
            'type': 'merged'  # 标记为合并表
        }


class DatabaseConfigDialog(QDialog):
    """数据库连接配置对话框"""

    def __init__(self, parent=None, db_config=None):
        super().__init__(parent)
        self.setWindowTitle("数据库连接配置")
        self.setGeometry(100, 100, 500, 300)

        self.db_config = db_config or {}
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # IP地址
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("数据库IP:"))
        self.ip_input = QLineEdit()
        self.ip_input.setText(self.db_config.get('ip', '192.0.2.50'))
        h_layout.addWidget(self.ip_input)
        layout.addLayout(h_layout)

        # 端口号
        h_layout = QHBoxLayout()
        h_layout.addWidget(QLabel("端口号:"))
        self.port_spin = QSpinBox()
        self.port_spin.setMinimum(1)
        self.port_spin.setMaximum(65535)
        self.port_spin.setValue(self.db_config.get('port', 6030))
        h_layout.addWidget(self.port_spin)
        layout.addLayout(h_layout)

        # 测试连接按钮
        test_layout = QHBoxLayout()
        test_btn = QPushButton("🔌 测试连接")
        test_btn.setMinimumHeight(40)
        test_btn.setMinimumWidth(150)
        test_btn.setStyleSheet("font-size: 13px; font-weight: bold; background-color: #FF9800; color: white;")
        test_btn.clicked.connect(self.test_connection)
        test_layout.addWidget(test_btn)

        # 连接状态标签
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px;")
        test_layout.addWidget(self.status_label)
        test_layout.addStretch()
        layout.addLayout(test_layout)

        layout.addStretch()

        # 按钮
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.clicked.connect(self.accept)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

    def test_connection(self):
        """测试数据库连接（带超时）"""
        ip = self.ip_input.text().strip()
        port = self.port_spin.value()

        if not ip:
            QMessageBox.warning(self, "警告", "请输入数据库IP地址")
            return

        self.status_label.setText("正在连接...（超时时间5秒）")
        self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #2196F3;")
        QApplication.processEvents()  # 立即更新UI

        # 使用线程和队列实现超时连接测试
        result_queue = queue.Queue()

        def connect_worker():
            try:
                conn = connect_tdengine(host=ip, port=port)
                cursor = conn.cursor()
                cursor.execute("SELECT SERVER_VERSION()")
                version_info = cursor.fetchone()
                cursor.close()
                conn.close()
                result_queue.put(('success', version_info[0] if version_info else '未知'))
            except Exception as e:
                result_queue.put(('error', str(e)))

        # 启动连接线程
        connect_thread = threading.Thread(target=connect_worker, daemon=True)
        connect_thread.start()

        # 等待最多5秒
        timeout = 5
        start_time = time.time()
        while connect_thread.is_alive() and (time.time() - start_time) < timeout:
            QApplication.processEvents()  # 保持UI响应
            time.sleep(0.1)

        if connect_thread.is_alive():
            # 超时
            self.status_label.setText("❌ 连接超时")
            self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")
            QMessageBox.critical(self, "连接超时",
                f"连接数据库超时（{timeout}秒）！\n\n"
                f"服务器地址: {ip}:{port}\n\n"
                f"请检查:\n"
                f"1. IP地址是否正确\n"
                f"2. 网络是否可达\n"
                f"3. TDengine服务是否已启动")
            return

        # 获取结果
        try:
            status, data = result_queue.get_nowait()
            if status == 'success':
                self.status_label.setText(f"✅ 连接成功！服务器版本: {data}")
                self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #4CAF50; font-weight: bold;")
                QMessageBox.information(self, "连接成功",
                    f"成功连接到 TDengine 数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"服务器版本: {data}")
            else:
                self.status_label.setText("❌ 连接失败")
                self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")
                QMessageBox.critical(self, "连接失败",
                    f"无法连接到数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"错误信息: {data}\n\n"
                    f"请检查:\n"
                    f"1. IP地址和端口是否正确\n"
                    f"2. TDengine服务是否已启动\n"
                    f"3. 网络是否可达")
        except queue.Empty:
            self.status_label.setText("❌ 未知错误")
            self.status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")

    def get_data(self):
        """获取配置数据"""
        return {
            'ip': self.ip_input.text(),
            'port': self.port_spin.value()
        }
