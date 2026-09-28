"""
周报表生成对话框
"""

import requests
from pathlib import Path
from datetime import datetime, timedelta
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QMessageBox, QListWidget, QListWidgetItem
)
from PyQt6.QtCore import QDate, Qt


class GenerateWeeklyReportDialog(QDialog):
    """周报表生成对话框"""
    def __init__(self, line_mapping: dict, api_server_config=None, parent=None, sorted_lines=None):
        super().__init__(parent)
        self.setWindowTitle("生成周报表")
        self.setGeometry(200, 200, 500, 500)
        self.line_mapping = line_mapping
        # API 服务器配置
        self.api_server_config = api_server_config or {"ip": "127.0.0.1", "port": 8000}
        self.api_base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"

        layout = QVBoxLayout(self)

        # 周选择
        week_group = QGroupBox("选择周")
        week_layout = QFormLayout()

        from PyQt6.QtWidgets import QDateEdit
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setMinimumWidth(150)
        week_layout.addRow("选择周一日期:", self.date_edit)

        # 快捷周选择
        quick_btn_layout = QHBoxLayout()
        this_week_btn = QPushButton("本周")
        this_week_btn.clicked.connect(self.set_this_week)
        last_week_btn = QPushButton("上周")
        last_week_btn.clicked.connect(self.set_last_week)
        quick_btn_layout.addWidget(this_week_btn)
        quick_btn_layout.addWidget(last_week_btn)
        quick_btn_layout.addStretch()
        week_layout.addRow("快捷选择:", quick_btn_layout)

        # 说明标签
        info_label = QLabel("提示: 选择周的任意一天，系统会自动计算该周的周一到周日")
        info_label.setStyleSheet("color: gray; font-size: 10px;")
        week_layout.addRow("", info_label)

        week_group.setLayout(week_layout)
        layout.addWidget(week_group)

        # 产线选择
        line_group = QGroupBox("选择产线（可拖动排序）")
        line_layout = QVBoxLayout()

        # 使用列表控件显示产线，支持拖动排序和复选框
        self.line_list = QListWidget()
        self.line_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.line_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)

        # 定义非产线数据的表名（默认不选中，支持大小写和带#后缀）
        self.non_production_tables = ['alerts', 'system_monitor', 'modbus_monitor',
                                      'ALERTS', 'SYSTEM_MONITOR', 'MODBUS_MONITOR',
                                      'alerts#', 'system_monitor#', 'modbus_monitor#',
                                      'ALERTS#', 'SYSTEM_MONITOR#', 'MODBUS_MONITOR#']

        # 填充产线列表（带复选框）- 使用传入的排序，如果没有则使用默认顺序
        if sorted_lines:
            # 使用主窗口传递的排序
            for friendly_name in sorted_lines:
                if friendly_name in self.line_mapping:
                    item = QListWidgetItem(friendly_name)
                    # 非产线数据默认不选中
                    if friendly_name in self.non_production_tables:
                        item.setCheckState(Qt.CheckState.Unchecked)
                    else:
                        item.setCheckState(Qt.CheckState.Checked)
                    self.line_list.addItem(item)
            # 添加未在排序列表中的产线
            for friendly_name in self.line_mapping.keys():
                if friendly_name not in sorted_lines:
                    item = QListWidgetItem(friendly_name)
                    # 非产线数据默认不选中
                    if friendly_name in self.non_production_tables:
                        item.setCheckState(Qt.CheckState.Unchecked)
                    else:
                        item.setCheckState(Qt.CheckState.Checked)
                    self.line_list.addItem(item)
        else:
            # 使用默认顺序（字典键的顺序）
            for friendly_name in self.line_mapping.keys():
                item = QListWidgetItem(friendly_name)
                # 非产线数据默认不选中
                if friendly_name in self.non_production_tables:
                    item.setCheckState(Qt.CheckState.Unchecked)
                else:
                    item.setCheckState(Qt.CheckState.Checked)
                self.line_list.addItem(item)

        line_layout.addWidget(self.line_list)

        # 选择/排序按钮
        select_btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(lambda: self.set_all_checked(True))
        select_none_btn = QPushButton("全不选")
        select_none_btn.clicked.connect(lambda: self.set_all_checked(False))
        select_btn_layout.addWidget(select_all_btn)
        select_btn_layout.addWidget(select_none_btn)
        select_btn_layout.addStretch()
        line_layout.addLayout(select_btn_layout)

        # 上移/下移按钮
        move_btn_layout = QHBoxLayout()
        move_up_btn = QPushButton("上移")
        move_up_btn.clicked.connect(self.move_item_up)
        move_down_btn = QPushButton("下移")
        move_down_btn.clicked.connect(self.move_item_down)
        move_btn_layout.addWidget(move_up_btn)
        move_btn_layout.addWidget(move_down_btn)
        move_btn_layout.addStretch()
        line_layout.addLayout(move_btn_layout)

        line_group.setLayout(line_layout)
        layout.addWidget(line_group)

        # 状态显示
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.status_label)

        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.generate_btn = QPushButton("生成周报表")
        self.generate_btn.setMinimumWidth(120)
        self.generate_btn.clicked.connect(self.generate_report)
        btn_layout.addWidget(self.generate_btn)

        close_btn = QPushButton("关闭")
        close_btn.setMinimumWidth(100)
        close_btn.clicked.connect(self.close)
        btn_layout.addWidget(close_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

    def set_all_checked(self, checked: bool):
        """设置所有产线选中状态"""
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if checked:
                item.setCheckState(Qt.CheckState.Checked)
            else:
                item.setCheckState(Qt.CheckState.Unchecked)

    def move_item_up(self):
        """上移选中的产线"""
        current_row = self.line_list.currentRow()
        if current_row > 0:
            item = self.line_list.takeItem(current_row)
            self.line_list.insertItem(current_row - 1, item)
            self.line_list.setCurrentRow(current_row - 1)

    def move_item_down(self):
        """下移选中的产线"""
        current_row = self.line_list.currentRow()
        if current_row >= 0 and current_row < self.line_list.count() - 1:
            item = self.line_list.takeItem(current_row)
            self.line_list.insertItem(current_row + 1, item)
            self.line_list.setCurrentRow(current_row + 1)

    def set_this_week(self):
        """设置为本周"""
        self.date_edit.setDate(QDate.currentDate())

    def set_last_week(self):
        """设置为上周"""
        self.date_edit.setDate(QDate.currentDate().addDays(-7))

    def get_selected_tables(self) -> list:
        """获取选中的产线（数据库表名）- 按列表顺序"""
        selected = []
        missing_mappings = []

        # 按列表中的顺序遍历
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                friendly_name = item.text()
                db_table = self.line_mapping.get(friendly_name)
                if db_table:
                    selected.append(db_table)
                else:
                    missing_mappings.append(friendly_name)

        # 如果有产线缺少映射，显示警告
        if missing_mappings:
            QMessageBox.warning(
                self,
                "映射缺失",
                f"以下产线缺少数据库表名映射，将被跳过：\n{', '.join(missing_mappings)}\n\n"
                f"请在'管理映射'中添加对应的映射关系。"
            )

        return selected

    def get_selected_friendly_names(self) -> list:
        """获取选中的产线友好名称 - 按列表顺序"""
        selected = []
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                selected.append(item.text())
        return selected

    def get_week_range(self, selected_date_str: str) -> tuple:
        """根据选择的日期计算该周的周一和周日

        Args:
            selected_date_str: 选择的日期字符串 (YYYY-MM-DD)

        Returns:
            (monday_date, sunday_date): 周一和周日的日期字符串
        """
        from datetime import datetime, timedelta

        selected_date = datetime.strptime(selected_date_str, "%Y-%m-%d").date()

        # 计算该周的周一 (0 = Monday, 6 = Sunday)
        days_to_monday = selected_date.weekday()
        monday = selected_date - timedelta(days=days_to_monday)
        sunday = monday + timedelta(days=6)

        return monday.strftime("%Y-%m-%d"), sunday.strftime("%Y-%m-%d")

    def generate_report(self):
        """生成周报表"""
        from PyQt6.QtWidgets import QApplication

        # 检查选择
        selected_tables = self.get_selected_tables()
        if not selected_tables:
            QMessageBox.warning(self, "提示", "请至少选择一个产线")
            return

        # 获取选择的日期
        selected_date = self.date_edit.date().toString("yyyy-MM-dd")

        # 计算周的周一和周日
        monday, sunday = self.get_week_range(selected_date)

        # 调试信息：显示选中的产线映射（按顺序）
        selected_friendly_names = self.get_selected_friendly_names()
        debug_info = "选中的产线（按顺序）：\n" + "\n".join([
            f"{name} -> {self.line_mapping.get(name, '(未映射)')}"
            for name in selected_friendly_names
        ])
        print(debug_info)  # 输出到控制台
        print(f"周范围: {monday} 至 {sunday}")

        base_url = self.api_base_url

        self.generate_btn.setEnabled(False)
        self.status_label.setText("正在生成周报表...")
        self.status_label.setStyleSheet("color: blue;")

        QApplication.processEvents()

        try:
            # 调用周报表生成API
            url = f"{base_url}/api/reports/generate/weekly"
            request_payload = {
                "sub_tables": selected_tables,
                "start_date": monday,
                "end_date": sunday
            }

            # 优先使用当前界面中的输出目录，避免未先保存配置时冗余目录不生效
            parent_tab = self.parent()
            if parent_tab and hasattr(parent_tab, "get_output_dirs"):
                try:
                    output_dirs = parent_tab.get_output_dirs()
                    if isinstance(output_dirs, list) and output_dirs:
                        request_payload["output_dirs"] = output_dirs
                except Exception:
                    pass

            response = requests.post(
                url,
                json=request_payload,
                timeout=180  # 周报数据较多，增加超时时间
            )

            if response.status_code == 200:
                result = response.json()

                if result.get("success"):
                    self.status_label.setText("✓ 周报表生成成功")
                    self.status_label.setStyleSheet("color: green;")

                    msg = f"周报表生成成功！\n\n"
                    msg += f"时间: {monday} 至 {sunday}\n"
                    msg += f"产线: {', '.join(selected_friendly_names)}\n\n"
                    msg += f"文件名: {result.get('filename')}\n"
                    msg += f"路径: {result.get('filepath')}\n\n"
                    msg += "是否打开报表目录?"

                    reply = QMessageBox.question(
                        self, "生成成功", msg,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                    )

                    if reply == QMessageBox.StandardButton.Yes:
                        import os
                        report_path = Path(result.get('filepath')).parent
                        if report_path.exists():
                            os.startfile(str(report_path.absolute()))
                        else:
                            QMessageBox.warning(self, "警告", f"目录不存在: {report_path}")
                else:
                    raise Exception(result.get('message', '未知错误'))
            else:
                error_detail = response.text
                try:
                    error_json = response.json()
                    if 'detail' in error_json:
                        error_detail = error_json['detail']
                except:
                    pass
                raise Exception(f"周报表生成失败 (HTTP {response.status_code}):\n{error_detail}")

        except requests.exceptions.ConnectionError:
            self.status_label.setText("✗ 连接失败")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", "无法连接到 FastAPI 服务\n请确保 run_fastapi.py 已启动")

        except requests.exceptions.Timeout:
            self.status_label.setText("✗ 请求超时")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", "报表生成超时")

        except Exception as e:
            self.status_label.setText("✗ 生成失败")
            self.status_label.setStyleSheet("color: red;")
            error_msg = f"报表生成失败:\n{str(e)}\n\n调试信息:\n"
            error_msg += f"选中产线: {', '.join(selected_friendly_names)}\n"
            error_msg += f"数据库表名: {', '.join(selected_tables)}\n"
            error_msg += f"周范围: {monday} 至 {sunday}"
            QMessageBox.critical(self, "错误", error_msg)

        finally:
            self.generate_btn.setEnabled(True)
