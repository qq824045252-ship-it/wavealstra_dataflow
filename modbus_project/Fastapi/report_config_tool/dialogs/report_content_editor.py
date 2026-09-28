"""
报表内容编辑器对话框
"""

import requests
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QMessageBox, QTabWidget, QWidget, QComboBox,
    QLineEdit, QListWidget, QListWidgetItem, QDialogButtonBox, QInputDialog
)
from PyQt6.QtCore import Qt

from .formula_input import FormulaInputDialog


class ReportContentEditorDialog(QDialog):
    """报表内容编辑器对话框"""

    def __init__(self, line_name, db_table, config_data, api_server_config=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"编辑产线 [{line_name}] 报表内容")
        self.setGeometry(200, 200, 600, 500)

        self.config_data = config_data
        self.line_name = line_name
        self.db_table = db_table  # 保存数据库表名
        # API 服务器配置
        self.api_server_config = api_server_config or {"ip": "127.0.0.1", "port": 8000}
        self.api_base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"

        self._ensure_pages()
        self.current_page_index = 0

        layout = QVBoxLayout(self)

        # 页面选择栏
        page_bar = QHBoxLayout()
        page_bar.addWidget(QLabel("页面:"))
        self.page_combo = QComboBox()
        self.page_combo.addItems([p.get('name', f"第{i+1}页") for i, p in enumerate(self.config_data['pages'])])
        self.page_combo.currentIndexChanged.connect(self._on_page_changed)
        page_bar.addWidget(self.page_combo)

        add_page_btn = QPushButton("新增页")
        add_page_btn.clicked.connect(self._add_page)
        page_bar.addWidget(add_page_btn)

        del_page_btn = QPushButton("删除页")
        del_page_btn.clicked.connect(self._delete_page)
        page_bar.addWidget(del_page_btn)

        page_bar.addStretch()
        layout.addLayout(page_bar)
        
        # 创建Tab控件
        tabs = QTabWidget()
        layout.addWidget(tabs)
        
        # 创建各个Tab页面
        self.general_tab = QWidget()
        self.columns_tab = QWidget()
        self.calc_tab = QWidget()
        
        tabs.addTab(self.general_tab, "常规")
        tabs.addTab(self.columns_tab, "列选择")
        tabs.addTab(self.calc_tab, "计算列")
        
        # 初始化每个Tab的内容
        self.init_general_tab()
        self.init_columns_tab()
        self.init_calc_tab()
        
        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self._accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def _ensure_pages(self):
        """保证 config_data 具备 pages 结构，并把旧字段迁移到 pages[0]。"""
        if not isinstance(self.config_data, dict):
            self.config_data = {}
        pages = self.config_data.get('pages')
        if isinstance(pages, list) and pages:
            for page in pages:
                if isinstance(page, dict):
                    page.pop('formats', None)
            return

        legacy = {
            "name": "第1页",
            "columns": self.config_data.get('columns', []),
            "calculations": self.config_data.get('calculations', []),
        }
        # 如果旧配置没有 columns，则给一个空列表（避免只显示一列的误解）
        if not isinstance(legacy.get('columns'), list):
            legacy['columns'] = []
        self.config_data['pages'] = [legacy]
        for page in self.config_data['pages']:
            page.pop('formats', None)

    def _current_page(self) -> dict:
        pages = self.config_data.get('pages')
        if not isinstance(pages, list) or not pages:
            self._ensure_pages()
            pages = self.config_data.get('pages', [])
        if not pages:
            return {}

        if not (0 <= self.current_page_index < len(pages)):
            self.current_page_index = max(0, min(self.current_page_index, len(pages) - 1))

        return pages[self.current_page_index]

    def _accept(self):
        self._save_current_page_from_ui()
        self.accept()

    def _on_page_changed(self, idx: int):
        pages = self.config_data.get('pages', [])
        if idx == self.current_page_index:
            return
        if not isinstance(pages, list) or not pages:
            self._ensure_pages()
            pages = self.config_data.get('pages', [])

        # 只有旧索引有效时才保存（避免删除页后旧索引越界导致崩溃）
        if isinstance(pages, list) and 0 <= self.current_page_index < len(pages):
            self._save_current_page_from_ui()

        if isinstance(pages, list) and 0 <= idx < len(pages):
            self.current_page_index = idx
        else:
            self.current_page_index = 0
        self._load_current_page_to_ui()

    def _add_page(self):
        name, ok = QInputDialog.getText(self, "新增页", "请输入页面名称:", text=f"第{len(self.config_data['pages'])+1}页")
        if not ok:
            return
        self._save_current_page_from_ui()
        page = {
            "name": name or f"第{len(self.config_data['pages'])+1}页",
            "columns": [],
            "calculations": [],
        }
        self.config_data['pages'].append(page)
        new_idx = len(self.config_data['pages']) - 1
        self.page_combo.blockSignals(True)
        try:
            self.page_combo.addItem(page['name'])
            self.current_page_index = new_idx
            self.page_combo.setCurrentIndex(new_idx)
        finally:
            self.page_combo.blockSignals(False)
        self._load_current_page_to_ui()

    def _delete_page(self):
        if len(self.config_data['pages']) <= 1:
            QMessageBox.warning(self, "不能删除", "至少需要保留1页。")
            return
        reply = QMessageBox.question(
            self,
            "确认",
            f"确定要删除当前页 [{self._current_page().get('name', '')}] 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        idx = self.current_page_index
        del self.config_data['pages'][idx]
        new_idx = max(0, min(idx - 1, len(self.config_data['pages']) - 1))
        self.page_combo.blockSignals(True)
        try:
            self.page_combo.removeItem(idx)
            self.current_page_index = new_idx
            self.page_combo.setCurrentIndex(new_idx)
        finally:
            self.page_combo.blockSignals(False)
        self._load_current_page_to_ui()

    def _load_current_page_to_ui(self):
        page = self._current_page()

        # columns
        selected_columns = page.get('columns', [])
        for i in range(self.column_list_widget.count()):
            item = self.column_list_widget.item(i)
            display_name = item.text()
            internal_name = self.column_name_map.get(display_name, display_name)
            item.setCheckState(Qt.CheckState.Checked if internal_name in selected_columns else Qt.CheckState.Unchecked)

        # calculations
        self.load_calculations()

    def _save_current_page_from_ui(self):
        page = self._current_page()
        selected_columns = []
        selected_column_names = []  # 新增：保存显示名
        for i in range(self.column_list_widget.count()):
            item = self.column_list_widget.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                display_name = item.text()
                internal_name = self.column_name_map.get(display_name, display_name)
                selected_columns.append(internal_name)
                # 保存显示名和内部名的映射
                if display_name != internal_name:
                    selected_column_names.append({"field": internal_name, "display": display_name})
                else:
                    selected_column_names.append(internal_name)
        page['columns'] = selected_columns
        page['column_names'] = selected_column_names  # 新增：保存显示名映射
        # 移除已废弃的格式化配置
        page.pop('formats', None)

    def init_general_tab(self):
        """初始化常规Tab"""
        layout = QFormLayout(self.general_tab)
        
        # 自定义产线名称
        self.display_name_edit = QLineEdit()
        self.display_name_edit.setText(self.config_data.get("display_name", self.line_name))
        layout.addRow("自定义显示名称:", self.display_name_edit)

    def init_columns_tab(self):
        """初始化列选择Tab"""
        layout = QVBoxLayout(self.columns_tab)
        layout.addWidget(QLabel("请选择要显示的列:"))
        
        self.column_list_widget = QListWidget()
        layout.addWidget(self.column_list_widget)
        
        available_columns = self.fetch_available_columns()
        selected_columns = self._current_page().get("columns", [])
        
        # 清空并重建列名映射
        self.column_name_map = {}

        for col_data in available_columns:
            display_name = ""
            internal_name = ""

            if isinstance(col_data, dict):
                internal_name = col_data.get('name', '')
                # API 返回的 display_name 已经处理好了（如果有 custom_name 就用，否则用 name）
                # 优先使用 display_name, 其次是非空的 custom_name, 最后是 name
                display_name = (col_data.get('display_name') or 
                               col_data.get('custom_name') or 
                               col_data.get('comment') or 
                               internal_name)
            elif isinstance(col_data, str):
                internal_name = display_name = col_data
            
            if not internal_name:
                continue

            self.column_name_map[display_name] = internal_name
            
            item = QListWidgetItem(display_name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            # 检查内部名称是否在已选列表中
            item.setCheckState(Qt.CheckState.Checked if internal_name in selected_columns else Qt.CheckState.Unchecked)
            self.column_list_widget.addItem(item)

    def init_calc_tab(self):
        """初始化计算列Tab"""
        layout = QVBoxLayout(self.calc_tab)
        
        self.calc_list_widget = QListWidget()
        layout.addWidget(self.calc_list_widget)
        
        self.calc_list_widget.itemDoubleClicked.connect(self.edit_calculation)
        
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("添加计算")
        add_btn.clicked.connect(self.add_calculation)
        remove_btn = QPushButton("删除计算")
        remove_btn.clicked.connect(self.remove_calculation)
        btn_layout.addWidget(add_btn)
        btn_layout.addWidget(remove_btn)
        layout.addLayout(btn_layout)
        
        self.load_calculations()

    def load_calculations(self):
        """加载已有的计算规则"""
        self.calc_list_widget.clear()
        for calc in self._current_page().get("calculations", []):
            # 显示计算列的中文名（如果有）
            calc_col_name = calc.get('display_name') or calc['new_column']
            item_text = f"{calc_col_name} = {calc['formula']}"
            
            # 添加格式信息到显示文本
            formats = []
            if calc.get('as_percentage'):
                formats.append("%")
            if 'decimals' in calc:
                formats.append(f"{calc['decimals']} dec")
            
            if formats:
                item_text += f" ({', '.join(formats)})"

            self.calc_list_widget.addItem(QListWidgetItem(item_text))

    def add_calculation(self):
        """添加新的计算规则"""
        dialog = FormulaInputDialog(self.column_name_map, self)
        if dialog.exec():
            new_col, formula, as_percentage, decimals, display_name = dialog.get_data()
            if new_col and formula:
                calc = {
                    "new_column": new_col, 
                    "formula": formula,
                    "as_percentage": as_percentage,
                    "decimals": decimals
                }
                # 如果有显示名，保存它
                if display_name and display_name != new_col:
                    calc["display_name"] = display_name
                self._current_page().setdefault("calculations", []).append(calc)
                self.load_calculations()

    def edit_calculation(self, item):
        """编辑已有的计算规则"""
        row = self.calc_list_widget.row(item)
        calc_to_edit = self._current_page()["calculations"][row]
        
        dialog = FormulaInputDialog(self.column_name_map, self)
        dialog.set_data(
            calc_to_edit['new_column'], 
            calc_to_edit['formula'],
            calc_to_edit.get('as_percentage', False),
            calc_to_edit.get('decimals', 2),
            calc_to_edit.get('display_name', '')
        )
        
        if dialog.exec():
            new_col, formula, as_percentage, decimals, display_name = dialog.get_data()
            if new_col and formula:
                calc = {
                    "new_column": new_col, 
                    "formula": formula,
                    "as_percentage": as_percentage,
                    "decimals": decimals
                }
                # 如果有显示名，保存它
                if display_name and display_name != new_col:
                    calc["display_name"] = display_name
                self._current_page()["calculations"][row] = calc
                self.load_calculations()

    def remove_calculation(self):
        """删除选中的计算规则"""
        selected_item = self.calc_list_widget.currentItem()
        if selected_item:
            row = self.calc_list_widget.row(selected_item)
            del self._current_page()["calculations"][row]
            self.load_calculations()

    def fetch_available_columns(self):
        """从FastAPI获取可用列"""
        try:
            # FastAPI端点URL（使用配置的 API 服务器地址）
            url = f"{self.api_base_url}/api/production/columns?sub_table={self.db_table}"
            response = requests.get(url, timeout=5)
            response.raise_for_status()  # 如果请求失败则引发HTTPError
            data = response.json()

            # 假设API返回的格式是 {"columns": ["col1", "col2", ...]}
            # 或者直接是 ["col1", "col2", ...]
            if isinstance(data, dict) and "columns" in data:
                return data["columns"]
            elif isinstance(data, list):
                return data
            else:
                QMessageBox.warning(self, "API格式错误", f"从API获取的列数据格式不正确: {data}")
                return []

        except requests.exceptions.JSONDecodeError as e:
            QMessageBox.critical(
                self,
                "API响应错误",
                f"FastAPI返回的不是有效的JSON格式\n\n"
                f"URL: {url}\n"
                f"状态码: {response.status_code if 'response' in locals() else 'N/A'}\n"
                f"响应内容: {response.text[:200] if 'response' in locals() else 'N/A'}\n\n"
                f"请检查：\n"
                f"1. FastAPI服务是否正在运行\n"
                f"2. 表名 '{self.db_table}' 是否存在于 db_query_config.json 中"
            )
            return []
        except requests.exceptions.RequestException as e:
            QMessageBox.critical(
                self,
                "API请求失败",
                f"无法从FastAPI获取列名\n\n"
                f"URL: {url}\n"
                f"错误: {e}\n\n"
                f"请检查：\n"
                f"1. FastAPI服务是否正在运行 (http://127.0.0.1:8000)\n"
                f"2. 表名 '{self.db_table}' 是否正确"
            )
            return []

    def get_config(self):
        """获取编辑后的配置"""
        self.config_data["display_name"] = self.display_name_edit.text()

        # 保存当前页 UI -> page
        self._save_current_page_from_ui()

        # 兼容旧消费者：把第一页同步回旧字段（包括 column_names）
        first = self.config_data['pages'][0] if self.config_data.get('pages') else {}
        self.config_data['columns'] = first.get('columns', [])
        self.config_data['column_names'] = first.get('column_names', [])  # 同步中文名映射
        self.config_data['calculations'] = first.get('calculations', [])

        # 移除已废弃的格式化字段
        self.config_data.pop('formats', None)

        return self.config_data
