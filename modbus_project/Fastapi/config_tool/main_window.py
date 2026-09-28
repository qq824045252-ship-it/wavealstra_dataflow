"""
主窗口模块
包含主应用程序窗口 DBQueryConfigTool
"""

import json
import queue
import sys
import time
import threading
from pathlib import Path
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QPushButton, QLabel, QGroupBox,
    QMessageBox, QFileDialog, QHeaderView, QDialog
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
import taos

from .config import CONFIG_FILE, DEFAULT_CONFIG
from .dialogs import (
    ColumnConfigDialog,
    MappingConfigDialog,
    TableConfigDialog,
    MergeTablesDialog,
    DatabaseConfigDialog
)
from .fastapi_test_window import FastAPITestWindow


class DBQueryConfigTool(QMainWindow):
    """数据库查询配置工具"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("数据库查询配置工具")
        self.setGeometry(100, 100, 1100, 700)

        self.config = self.load_config()
        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout()

        # 标题
        title_label = QLabel("数据库查询配置工具")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        main_layout.addWidget(title_label)

        # 数据库连接配置
        db_group = QGroupBox("数据库连接配置")
        db_layout = QHBoxLayout()

        self.db_info_label = QLabel()
        self.update_db_info_label()
        db_layout.addWidget(self.db_info_label)

        # 连接状态标签
        self.main_status_label = QLabel("")
        self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px;")
        db_layout.addWidget(self.main_status_label)

        db_layout.addStretch()



        # 测试连接按钮
        test_conn_btn = QPushButton("🔌 测试连接")
        test_conn_btn.setStyleSheet("font-weight: bold; background-color: #FF9800; color: white;")
        test_conn_btn.clicked.connect(self.test_database_connection)
        db_layout.addWidget(test_conn_btn)

        db_config_btn = QPushButton("⚙️  修改连接配置")
        db_config_btn.clicked.connect(self.config_database)
        db_layout.addWidget(db_config_btn)

        db_group.setLayout(db_layout)
        main_layout.addWidget(db_group)

        # FastAPI 服务器配置
        api_group = QGroupBox("FastAPI 服务器配置")
        api_layout = QHBoxLayout()

        self.api_info_label = QLabel()
        self.update_api_info_label()
        api_layout.addWidget(self.api_info_label)

        api_layout.addStretch()

        # 快速设置按钮
        quick_set_api_btn = QPushButton("🌐 快速设置API地址")
        quick_set_api_btn.setStyleSheet("font-weight: bold; background-color: #2196F3; color: white;")
        quick_set_api_btn.clicked.connect(self.quick_set_api_address)
        api_layout.addWidget(quick_set_api_btn)

        api_config_btn = QPushButton("⚙️  修改API配置")
        api_config_btn.clicked.connect(self.config_api_server)
        api_layout.addWidget(api_config_btn)

        api_group.setLayout(api_layout)
        main_layout.addWidget(api_group)

        # 表配置
        table_group = QGroupBox("表配置列表")
        table_layout = QVBoxLayout()

        # 表格
        self.table_widget = QTableWidget()
        self.table_widget.setColumnCount(7)
        self.table_widget.setHorizontalHeaderLabels([
            '排序', '名称/数据库', '超级表', '子表/合并子表', '时间戳列', '编辑/配置列', '删除'
        ])

        # 设置列宽
        header = self.table_widget.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)

        # 设置交替行颜色
        self.table_widget.setAlternatingRowColors(True)

        table_layout.addWidget(self.table_widget)

        # 按钮
        btn_layout = QHBoxLayout()

        add_btn = QPushButton("➕  添加普通表")
        add_btn.setMinimumHeight(40)
        add_btn.setMinimumWidth(150)
        add_btn.setStyleSheet("font-size: 13px; font-weight: bold;")
        add_btn.clicked.connect(self.add_table_config)
        btn_layout.addWidget(add_btn)

        # 新增：添加合并表配置按钮
        add_merge_btn = QPushButton("🔗  添加合并表")
        add_merge_btn.setMinimumHeight(40)
        add_merge_btn.setMinimumWidth(150)
        add_merge_btn.setStyleSheet("font-size: 13px; font-weight: bold; background-color: #2196F3; color: white;")
        add_merge_btn.clicked.connect(self.add_merged_table_config)
        btn_layout.addWidget(add_merge_btn)

        btn_layout.addStretch()

        # 新增：映射配置按钮
        mapping_btn = QPushButton("🔄  配置产线映射")
        mapping_btn.setMinimumHeight(40)
        mapping_btn.setMinimumWidth(150)
        mapping_btn.setStyleSheet("font-size: 13px; font-weight: bold; background-color: #9C27B0; color: white;")
        mapping_btn.clicked.connect(self.config_mapping)
        btn_layout.addWidget(mapping_btn)

        save_btn = QPushButton("💾  保存所有配置")
        save_btn.setMinimumHeight(40)
        save_btn.setMinimumWidth(150)
        save_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; font-size: 13px; padding: 8px;")
        save_btn.clicked.connect(self.save_config)
        btn_layout.addWidget(save_btn)

        load_btn = QPushButton("📂  加载配置文件")
        load_btn.setMinimumHeight(40)
        load_btn.setMinimumWidth(150)
        load_btn.setStyleSheet("font-size: 13px; font-weight: bold;")
        load_btn.clicked.connect(self.load_config_dialog)
        btn_layout.addWidget(load_btn)

        table_layout.addLayout(btn_layout)
        table_group.setLayout(table_layout)
        main_layout.addWidget(table_group)

        # FastAPI测试按钮
        test_group = QGroupBox("FastAPI功能测试")
        test_layout = QHBoxLayout()

        test_info_label = QLabel("测试FastAPI服务器的各项功能和API接口")
        test_info_label.setStyleSheet("color: #666;")
        test_layout.addWidget(test_info_label)

        test_layout.addStretch()

        fastapi_test_btn = QPushButton("🧪 打开FastAPI测试工具")
        fastapi_test_btn.setMinimumHeight(45)
        fastapi_test_btn.setMinimumWidth(200)
        fastapi_test_btn.setStyleSheet("background-color: #9C27B0; color: white; font-weight: bold; font-size: 14px; padding: 10px;")
        fastapi_test_btn.clicked.connect(self.open_fastapi_test)
        test_layout.addWidget(fastapi_test_btn)

        test_group.setLayout(test_layout)
        main_layout.addWidget(test_group)

        # FastAPI 服务控制
        service_group = QGroupBox("FastAPI 服务控制")
        service_layout = QHBoxLayout()

        service_info_label = QLabel("启动或停止 FastAPI 服务器（端口 8000）")
        service_info_label.setStyleSheet("color: #666;")
        service_layout.addWidget(service_info_label)

        service_layout.addStretch()

        # 一键清除端口按钮
        clear_port_btn = QPushButton("🔧 一键清除8000端口")
        clear_port_btn.setMinimumHeight(45)
        clear_port_btn.setMinimumWidth(180)
        clear_port_btn.setStyleSheet("""
            background-color: #FF5722;
            color: white;
            font-weight: bold;
            font-size: 13px;
            padding: 8px;
            border-radius: 4px;
        """)
        clear_port_btn.clicked.connect(self.clear_port_8000)
        service_layout.addWidget(clear_port_btn)

        # 一键运行 FastAPI 按钮
        run_fastapi_btn = QPushButton("🚀 一键运行FastAPI")
        run_fastapi_btn.setMinimumHeight(45)
        run_fastapi_btn.setMinimumWidth(180)
        run_fastapi_btn.setStyleSheet("""
            background-color: #4CAF50;
            color: white;
            font-weight: bold;
            font-size: 14px;
            padding: 10px;
            border-radius: 4px;
        """)
        run_fastapi_btn.clicked.connect(self.run_fastapi_server)
        service_layout.addWidget(run_fastapi_btn)

        service_group.setLayout(service_layout)
        main_layout.addWidget(service_group)

        # 服务状态显示
        self.status_label = QLabel("服务状态: 未启动")
        self.status_label.setStyleSheet("""
            padding: 10px;
            background-color: #f5f5f5;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 12px;
        """)
        main_layout.addWidget(self.status_label)

        central_widget.setLayout(main_layout)

        # 初始化显示
        self.refresh_table()

    def config_mapping(self):
        """配置产线名称到子表的映射"""
        # 确保映射配置存在
        if 'line_to_sub_table_mapping' not in self.config:
            self.config['line_to_sub_table_mapping'] = {}

        dialog = MappingConfigDialog(self, self.config['line_to_sub_table_mapping'], full_config=self.config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            # 更新映射配置
            self.config['line_to_sub_table_mapping'] = dialog.get_mappings()
            QMessageBox.information(self, "成功", "产线映射配置已更新")

    def update_db_info_label(self):
        """更新数据库信息标签"""
        db_config = self.config.get('database', {})
        ip = db_config.get('ip', 'N/A')
        port = db_config.get('port', 'N/A')
        self.db_info_label.setText(f"IP: {ip}  |  端口: {port}")

    def update_api_info_label(self):
        """更新FastAPI服务器信息标签"""
        api_config = self.config.get('api_server', {})
        ip = api_config.get('ip', 'N/A')
        port = api_config.get('port', 'N/A')
        self.api_info_label.setText(f"API地址: http://{ip}:{port}")

    def test_database_connection(self):
        """测试数据库连接（带超时）"""
        db_config = self.config.get('database', {})
        ip = db_config.get('ip', '192.0.2.50')
        port = db_config.get('port', 6030)

        self.main_status_label.setText("正在连接...（超时时间5秒）")
        self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #2196F3;")
        QApplication.processEvents()  # 立即更新UI

        # 使用线程和队列实现超时连接测试
        result_queue = queue.Queue()

        def connect_worker():
            try:
                conn = taos.connect(host=ip, port=port)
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
            self.main_status_label.setText("❌ 连接超时")
            self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")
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
                self.main_status_label.setText(f"✅ 连接成功！版本: {data}")
                self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #4CAF50; font-weight: bold;")
                QMessageBox.information(self, "连接成功",
                    f"成功连接到 TDengine 数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"服务器版本: {data}")
            else:
                self.main_status_label.setText("❌ 连接失败")
                self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")
                QMessageBox.critical(self, "连接失败",
                    f"无法连接到数据库！\n\n"
                    f"服务器地址: {ip}:{port}\n"
                    f"错误信息: {data}\n\n"
                    f"请检查:\n"
                    f"1. IP地址和端口是否正确\n"
                    f"2. TDengine服务是否已启动\n"
                    f"3. 网络是否可达")
        except queue.Empty:
            self.main_status_label.setText("❌ 未知错误")
            self.main_status_label.setStyleSheet("font-size: 12px; padding-left: 10px; color: #f44336; font-weight: bold;")

    def config_database(self):
        """配置数据库连接"""
        # 确保 database 配置存在
        if 'database' not in self.config:
            self.config['database'] = {
                'ip': '192.0.2.50',
                'port': 6030,
                'database_name': 'modbusdb'
            }
        dialog = DatabaseConfigDialog(self, self.config['database'])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.config['database'] = dialog.get_data()
            self.update_db_info_label()

    def add_table_config(self):
        """添加表配置"""
        dialog = TableConfigDialog(self, db_config=self.config.get('database', {}), full_config=self.config)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            table_data = dialog.get_data()
            if table_data['sub_table']:
                self.config['tables'].append(table_data)
                self.refresh_table()
                QMessageBox.information(self, "成功", "表配置已添加")
            else:
                QMessageBox.warning(self, "警告", "子表名称不能为空")

    def edit_table_config(self, idx):
        """编辑表配置"""
        if idx < len(self.config['tables']):
            table_data = self.config['tables'][idx]
            dialog = TableConfigDialog(self, table_data.copy(), db_config=self.config.get('database', {}), full_config=self.config)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.config['tables'][idx] = dialog.get_data()
                self.refresh_table()
                QMessageBox.information(self, "成功", "表配置已更新")

    def delete_table_config(self, idx):
        """删除表配置"""
        if idx < len(self.config['tables']):
            reply = QMessageBox.question(
                self, "确认删除", "确实要删除这个表配置吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.config['tables'].pop(idx)
                self.refresh_table()

    def config_table_columns(self, idx):
        """配置表的列"""
        if idx < len(self.config['tables']):
            table_data = self.config['tables'][idx]
            if not table_data.get('columns'):
                QMessageBox.warning(self, "警告", "该表没有列配置信息，请先点击编辑从数据库读取列")
                return

            dialog = ColumnConfigDialog(self, table_data['columns'])
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.config['tables'][idx]['columns'] = dialog.get_columns()
                QMessageBox.information(self, "成功", "列配置已更新")

    def add_merged_table_config(self):
        """添加合并表配置"""
        dialog = MergeTablesDialog(self, db_config=self.config.get('database', {}))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            merge_data = dialog.get_data()
            if merge_data['sub_tables']:
                if 'merged_tables' not in self.config:
                    self.config['merged_tables'] = []
                if not merge_data.get('columns'):
                    merge_data['columns'] = []
                self.config['merged_tables'].append(merge_data)
                self.refresh_table()
                QMessageBox.information(self, "成功", "合并表配置已添加")
            else:
                QMessageBox.warning(self, "警告", "请至少选择一个子表")

    def edit_merged_table_config(self, idx):
        """编辑合并表配置"""
        if idx < len(self.config.get('merged_tables', [])):
            merge_data = self.config['merged_tables'][idx].copy()
            dialog = MergeTablesDialog(self, merge_data, db_config=self.config.get('database', {}))
            if dialog.exec() == QDialog.DialogCode.Accepted:
                updated_data = dialog.get_data()
                if not updated_data.get('columns'):
                    updated_data['columns'] = []
                self.config['merged_tables'][idx] = updated_data
                self.refresh_table()
                QMessageBox.information(self, "成功", "合并表配置已更新")

    def delete_merged_table_config(self, idx):
        """删除合并表配置"""
        if idx < len(self.config.get('merged_tables', [])):
            reply = QMessageBox.question(
                self, "确认删除", "确实要删除这个合并表配置吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.config['merged_tables'].pop(idx)
                self.refresh_table()

    def config_merged_table_columns(self, idx):
        """配置合并表的列"""
        if idx < len(self.config.get('merged_tables', [])):
            merge_data = self.config['merged_tables'][idx]

            if not merge_data.get('columns'):
                sub_tables = merge_data.get('sub_tables', [])
                if not sub_tables:
                    QMessageBox.warning(self, "警告", "该合并表没有选择子表")
                    return

                try:
                    conn = taos.connect(
                        host=self.config['database'].get('ip', '192.0.2.50'),
                        port=self.config['database'].get('port', 6030)
                    )
                    cursor = conn.cursor()
                    db_name = merge_data.get('database_name', 'modbusdb')
                    cursor.execute(f"USE {db_name}")

                    all_columns = {}
                    for sub_table in sub_tables:
                        try:
                            cursor.execute(f"DESCRIBE `{sub_table}`")
                            columns_info = cursor.fetchall()

                            for col_info in columns_info:
                                col_name = col_info[0]
                                if col_name not in all_columns:
                                    all_columns[col_name] = {
                                        'name': col_name,
                                        'visible': True,
                                        'custom_name': ''
                                    }
                        except Exception as e:
                            print(f"获取表 {sub_table} 的列失败: {e}")

                    merge_data['columns'] = list(all_columns.values())

                    cursor.close()
                    conn.close()

                    if merge_data['columns']:
                        QMessageBox.information(self, "成功",
                            f"已从 {len(sub_tables)} 个子表获取 {len(merge_data['columns'])} 个列")
                    else:
                        QMessageBox.warning(self, "警告", "无法获取列信息")
                        return
                except Exception as e:
                    QMessageBox.critical(self, "错误", f"获取列信息失败: {e}")
                    return

            if merge_data.get('columns'):
                dialog = ColumnConfigDialog(self, merge_data['columns'])
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    self.config['merged_tables'][idx]['columns'] = dialog.get_columns()
                    QMessageBox.information(self, "成功", "列配置已更新")
            else:
                QMessageBox.warning(self, "警告", "无法获取列配置信息")

    def refresh_table(self):
        """刷新表显示 - 支持普通表和合并表"""
        self.table_widget.setRowCount(0)

        row = 0

        # 显示普通表配置
        for idx, table_config in enumerate(self.config.get('tables', [])):
            self.add_table_row(row, '普通表', table_config, idx, is_merged=False)
            row += 1

        # 显示合并表配置
        for idx, merge_config in enumerate(self.config.get('merged_tables', [])):
            self.add_table_row(row, '合并表', merge_config, idx, is_merged=True)
            row += 1

    def add_table_row(self, row, table_type, config, idx, is_merged=False):
        """添加一行到表格"""
        self.table_widget.insertRow(row)
        self.table_widget.setRowHeight(row, 50)

        # 排序按钮
        sort_layout = QHBoxLayout()
        sort_layout.setContentsMargins(2, 2, 2, 2)
        sort_layout.setSpacing(2)

        up_btn = QPushButton("↑")
        up_btn.setFixedSize(30, 20)
        up_btn.setStyleSheet("font-size: 14px; font-weight: bold;")
        up_btn.clicked.connect(lambda checked, i=idx, m=is_merged: self.move_table_up(i, m))
        sort_layout.addWidget(up_btn)

        down_btn = QPushButton("↓")
        down_btn.setFixedSize(30, 20)
        down_btn.setStyleSheet("font-size: 14px; font-weight: bold;")
        down_btn.clicked.connect(lambda checked, i=idx, m=is_merged: self.move_table_down(i, m))
        sort_layout.addWidget(down_btn)

        sort_widget = QWidget()
        sort_widget.setLayout(sort_layout)
        self.table_widget.setCellWidget(row, 0, sort_widget)

        # 名称/数据库名称
        if is_merged:
            # 合并表作为子表显示，使用配置的名称
            item = QTableWidgetItem(config.get('name', '未命名'))
            item.setForeground(QColor('#2196F3'))  # 蓝色表示是合并表
        else:
            item = QTableWidgetItem(config.get('database_name', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 1, item)

        # 超级表名称
        item = QTableWidgetItem(config.get('super_table', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 2, item)

        # 子表/合并子表
        if is_merged:
            sub_tables = config.get('sub_tables', [])
            if sub_tables:
                text = f"{len(sub_tables)}个子表\n" + ", ".join(sub_tables[:3])
                if len(sub_tables) > 3:
                    text += "..."
                item = QTableWidgetItem(text)
                item.setToolTip(", ".join(sub_tables))
            else:
                item = QTableWidgetItem("无子表")
        else:
            item = QTableWidgetItem(config.get('sub_table', ''))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 3, item)

        # 时间戳列
        item = QTableWidgetItem(config.get('timestamp_column', 'ts'))
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table_widget.setItem(row, 4, item)

        # 编辑/配置列按钮
        op_layout = QHBoxLayout()

        if is_merged:
            edit_btn = QPushButton("编辑")
            edit_btn.setMinimumWidth(80)
            edit_btn.setMinimumHeight(35)
            edit_btn.setStyleSheet("font-size: 12px; font-weight: bold; background-color: #2196F3; color: white;")
            edit_btn.clicked.connect(lambda checked, i=idx: self.edit_merged_table_config(i))
        else:
            edit_btn = QPushButton("编辑")
            edit_btn.setMinimumWidth(80)
            edit_btn.setMinimumHeight(35)
            edit_btn.setStyleSheet("font-size: 12px; font-weight: bold;")
            edit_btn.clicked.connect(lambda checked, i=idx: self.edit_table_config(i))

        op_layout.addWidget(edit_btn)

        if is_merged:
            col_btn = QPushButton("配置列")
            col_btn.setMinimumWidth(80)
            col_btn.setMinimumHeight(35)
            col_btn.setStyleSheet("font-size: 12px; font-weight: bold; background-color: #2196F3; color: white;")
            col_btn.clicked.connect(lambda checked, i=idx: self.config_merged_table_columns(i))
        else:
            col_btn = QPushButton("配置列")
            col_btn.setMinimumWidth(80)
            col_btn.setMinimumHeight(35)
            col_btn.setStyleSheet("font-size: 12px; font-weight: bold;")
            col_btn.clicked.connect(lambda checked, i=idx: self.config_table_columns(i))

        op_layout.addWidget(col_btn)

        op_layout.addStretch()
        op_layout.setContentsMargins(5, 5, 5, 5)

        op_widget = QWidget()
        op_widget.setLayout(op_layout)
        self.table_widget.setCellWidget(row, 5, op_widget)

        # 删除按钮
        delete_layout = QHBoxLayout()
        delete_layout.addStretch()

        if is_merged:
            delete_btn = QPushButton("删除")
            delete_btn.setMaximumWidth(80)
            delete_btn.setMinimumHeight(35)
            delete_btn.setStyleSheet("background-color: #f44336; color: white; font-size: 12px; font-weight: bold;")
            delete_btn.clicked.connect(lambda checked, i=idx: self.delete_merged_table_config(i))
        else:
            delete_btn = QPushButton("删除")
            delete_btn.setMaximumWidth(80)
            delete_btn.setMinimumHeight(35)
            delete_btn.setStyleSheet("background-color: #f44336; color: white; font-size: 12px; font-weight: bold;")
            delete_btn.clicked.connect(lambda checked, i=idx: self.delete_table_config(i))

        delete_layout.addWidget(delete_btn)
        delete_layout.addStretch()
        delete_layout.setContentsMargins(5, 5, 5, 5)

        delete_widget = QWidget()
        delete_widget.setLayout(delete_layout)
        self.table_widget.setCellWidget(row, 6, delete_widget)

    def move_table_up(self, idx, is_merged):
        """上移表配置"""
        if is_merged:
            tables = self.config.get('merged_tables', [])
            if idx > 0:
                tables[idx], tables[idx - 1] = tables[idx - 1], tables[idx]
                self.refresh_table()
        else:
            tables = self.config.get('tables', [])
            if idx > 0:
                tables[idx], tables[idx - 1] = tables[idx - 1], tables[idx]
                self.refresh_table()

    def move_table_down(self, idx, is_merged):
        """下移表配置"""
        if is_merged:
            tables = self.config.get('merged_tables', [])
            if idx < len(tables) - 1:
                tables[idx], tables[idx + 1] = tables[idx + 1], tables[idx]
                self.refresh_table()
        else:
            tables = self.config.get('tables', [])
            if idx < len(tables) - 1:
                tables[idx], tables[idx + 1] = tables[idx + 1], tables[idx]
                self.refresh_table()

    def load_config(self):
        """加载配置文件"""
        if Path(CONFIG_FILE).exists():
            try:
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 兼容性处理
                    for table in config.get('tables', []):
                        for col in table.get('columns', []):
                            if 'custom_name' not in col:
                                col['custom_name'] = ''

                    # 确保merged_tables字段存在
                    if 'merged_tables' not in config:
                        config['merged_tables'] = []

                    # 确保合并表的columns字段存在
                    for merge_table in config.get('merged_tables', []):
                        if 'columns' not in merge_table:
                            merge_table['columns'] = []
                        for col in merge_table.get('columns', []):
                            if 'custom_name' not in col:
                                col['custom_name'] = ''

                    return config
            except Exception as e:
                print(f"加载配置失败: {e}")
        return DEFAULT_CONFIG.copy()

    def save_config(self):
        """保存配置文件"""
        try:
            # 添加版本信息和时间戳
            self.config['version'] = "2.0"
            self.config['last_modified'] = time.strftime("%Y-%m-%d %H:%M:%S")

            # 确保merged_tables字段存在
            if 'merged_tables' not in self.config:
                self.config['merged_tables'] = []

            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
            QMessageBox.information(self, "成功", f"配置已保存到 {CONFIG_FILE}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存配置失败: {e}")

    def load_config_dialog(self):
        """加载配置文件对话框"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择配置文件", "", "JSON Files (*.json)"
        )
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)

                # 兼容性处理
                if 'merged_tables' not in config:
                    config['merged_tables'] = []

                self.config = config
                self.update_db_info_label()
                self.refresh_table()
                QMessageBox.information(self, "成功", "配置已加载")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"加载配置失败: {e}")

    def open_fastapi_test(self):
        """打开FastAPI测试窗口"""
        try:
            # 获取API服务器配置（不是数据库配置）
            api_config = self.config.get('api_server', {})
            default_ip = api_config.get('ip', '127.0.0.1')
            default_port = str(api_config.get('port', '8000'))

            test_window = FastAPITestWindow(self)
            test_window.ip_input.setText(str(default_ip))
            test_window.port_input.setText(default_port)
            test_window.exec()
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开测试窗口失败: {e}")

    def clear_port_8000(self):
        """一键清除8000端口"""
        import subprocess
        import platform

        try:
            system = platform.system()

            if system == "Windows":
                # Windows 系统使用 PowerShell
                ps_script = """
                $port = 8000
                $processId = (Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue).OwningProcess

                if ($processId) {
                    $processName = (Get-Process -Id $processId).Name
                    Write-Host "正在关闭占用端口 $port 的进程: $processName (PID: $processId)"
                    Stop-Process -Id $processId -Force
                    Write-Host "端口 $port 已释放"
                } else {
                    Write-Host "端口 $port 未被占用"
                }
                """

                result = subprocess.run(
                    ["powershell", "-Command", ps_script],
                    capture_output=True,
                    text=True,
                    encoding='utf-8'
                )

                # 安全地获取输出，处理 None 的情况
                output = result.stdout.strip() if result.stdout else ""
                if result.stderr:
                    stderr_output = result.stderr.strip() if result.stderr else ""
                    if stderr_output:
                        output += "\n" + stderr_output

                # 如果没有输出，提供默认消息
                if not output:
                    output = "端口检查完成"

                # 显示结果
                if "未被占用" in output:
                    QMessageBox.information(self, "端口状态", "✓ 端口 8000 未被占用，无需清理")
                    self.status_label.setText("服务状态: 端口 8000 未被占用")
                    self.status_label.setStyleSheet("""
                        padding: 10px;
                        background-color: #E8F5E9;
                        border: 1px solid #4CAF50;
                        border-radius: 4px;
                        font-size: 12px;
                        color: #2E7D32;
                    """)
                elif "已释放" in output or "已终止" in output:
                    QMessageBox.information(self, "端口清理完成", f"✓ {output}")
                    self.status_label.setText("服务状态: 端口 8000 已释放")
                    self.status_label.setStyleSheet("""
                        padding: 10px;
                        background-color: #FFF3E0;
                        border: 1px solid #FF9800;
                        border-radius: 4px;
                        font-size: 12px;
                        color: #E65100;
                    """)
                else:
                    # 其他情况也显示成功（可能是已清理但没有明确消息）
                    QMessageBox.information(self, "端口清理", f"✓ {output}")
                    self.status_label.setText("服务状态: 端口 8000 操作完成")
                    self.status_label.setStyleSheet("""
                        padding: 10px;
                        background-color: #E3F2FD;
                        border: 1px solid #2196F3;
                        border-radius: 4px;
                        font-size: 12px;
                        color: #1565C0;
                    """)

            elif system == "Linux" or system == "Darwin":  # Darwin 是 macOS
                # Linux/macOS 使用 lsof 和 kill
                result = subprocess.run(
                    ["lsof", "-ti", ":8000"],
                    capture_output=True,
                    text=True
                )

                if result.returncode == 0 and result.stdout and result.stdout.strip():
                    pid = result.stdout.strip()
                    # 杀死进程
                    subprocess.run(["kill", "-9", pid])
                    QMessageBox.information(self, "端口清理完成", f"✓ 已终止占用端口 8000 的进程 (PID: {pid})")
                    self.status_label.setText("服务状态: 端口 8000 已释放")
                    self.status_label.setStyleSheet("""
                        padding: 10px;
                        background-color: #FFF3E0;
                        border: 1px solid #FF9800;
                        border-radius: 4px;
                        font-size: 12px;
                        color: #E65100;
                    """)
                else:
                    QMessageBox.information(self, "端口状态", "✓ 端口 8000 未被占用")
                    self.status_label.setText("服务状态: 端口 8000 未被占用")
                    self.status_label.setStyleSheet("""
                        padding: 10px;
                        background-color: #E8F5E9;
                        border: 1px solid #4CAF50;
                        border-radius: 4px;
                        font-size: 12px;
                        color: #2E7D32;
                    """)
            else:
                QMessageBox.warning(self, "不支持的系统", f"当前系统 {system} 不支持一键清除端口功能")
                self.status_label.setText("服务状态: 不支持的系统")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"清除端口失败: {str(e)}")
            self.status_label.setText(f"服务状态: 清除端口失败 - {str(e)}")

    def run_fastapi_server(self):
        """一键运行 FastAPI 服务器"""
        import subprocess
        import platform
        from pathlib import Path

        try:
            # 获取当前脚本所在目录
            current_dir = Path(__file__).parent.parent
            run_fastapi_path = current_dir / "run_fastapi.py"

            if not run_fastapi_path.exists():
                QMessageBox.critical(
                    self,
                    "文件不存在",
                    f"未找到 run_fastapi.py 文件\n路径: {run_fastapi_path}"
                )
                return

            system = platform.system()

            if system == "Windows":
                # Windows: 在新窗口中运行
                # 使用 pythonw 避免显示控制台窗口，或者用 start 新开窗口
                cmd = f'start cmd /k "cd /d {current_dir} && python run_fastapi.py"'

                # 使用 subprocess.Popen 在后台启动
                process = subprocess.Popen(
                    cmd,
                    shell=True,
                    cwd=current_dir
                )

                # 不弹出提示框，直接在状态栏显示
                self.status_label.setText(
                    "服务状态: FastAPI 正在启动... (访问 http://127.0.0.1:8000)"
                )
                self.status_label.setStyleSheet("""
                    padding: 10px;
                    background-color: #E3F2FD;
                    border: 1px solid #2196F3;
                    border-radius: 4px;
                    font-size: 12px;
                    color: #1565C0;
                """)

            elif system == "Linux" or system == "Darwin":
                # Linux/macOS: 在后台运行
                process = subprocess.Popen(
                    ["python", "run_fastapi.py"],
                    cwd=current_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True  # 创建新的进程组
                )

                # 不弹出提示框，直接在状态栏显示
                self.status_label.setText(
                    "服务状态: FastAPI 正在启动... (访问 http://127.0.0.1:8000)"
                )
                self.status_label.setStyleSheet("""
                    padding: 10px;
                    background-color: #E3F2FD;
                    border: 1px solid #2196F3;
                    border-radius: 4px;
                    font-size: 12px;
                    color: #1565C0;
                """)
            else:
                QMessageBox.warning(self, "不支持的系统", f"当前系统 {system} 不支持一键运行功能")

        except Exception as e:
            QMessageBox.critical(
                self,
                "启动失败",
                f"启动 FastAPI 服务器失败:\n{str(e)}"
            )
            self.status_label.setText(f"服务状态: 启动失败 - {str(e)}")

    def quick_set_api_address(self):
        """快速设置 API 地址（预设选项）"""
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QButtonGroup, QRadioButton

        # 获取本机局域网 IP
        lan_ip = self.get_lan_ip()

        dialog = QDialog(self)
        dialog.setWindowTitle("快速设置 API 地址")
        dialog.setMinimumWidth(550)

        layout = QVBoxLayout()

        # 标题
        title = QLabel("请选择 FastAPI 服务器地址：")
        title.setStyleSheet("font-size: 14px; font-weight: bold; padding: 10px;")
        layout.addWidget(title)

        # 当前地址
        current_api = self.config.get('api_server', {})
        current_ip = current_api.get('ip', 'N/A')
        current_port = current_api.get('port', 'N/A')
        current_label = QLabel(f"当前地址: http://{current_ip}:{current_port}")
        current_label.setStyleSheet("padding: 10px; background-color: #f5f5f5; border-radius: 4px;")
        layout.addWidget(current_label)

        # 检测到局域网 IP 的提示
        if lan_ip:
            ip_hint = QLabel(f"✓ 已检测到本机局域网 IP: {lan_ip}")
            ip_hint.setStyleSheet("color: #4CAF50; font-size: 12px; padding: 5px 10px;")
            layout.addWidget(ip_hint)

        # 预设选项
        button_group = QButtonGroup()

        # 动态生成预设选项
        presets = [
            ("本机", "127.0.0.1", 8000),
        ]

        # 如果检测到局域网 IP，添加局域网选项
        if lan_ip:
            presets.append(("局域网 (本机)", lan_ip, 8000))
            presets.append(("局域网 (其他)", "192.0.2.34", 8000))
        else:
            presets.append(("局域网", "192.0.2.34", 8000))

        presets.append(("自定义...", None, None))

        for idx, (name, ip, port) in enumerate(presets):
            if name == "自定义...":
                radio = QRadioButton(name)
            else:
                radio = QRadioButton(f"{name} - http://{ip}:{port}")

            radio.setMinimumHeight(35)
            radio.setStyleSheet("font-size: 13px; padding: 5px;")
            button_group.addButton(radio, idx)
            layout.addWidget(radio)

            # 默认选中当前地址
            if ip == current_ip and port == current_port:
                radio.setChecked(True)

            # 如果是检测到的局域网 IP，默认选中它
            if lan_ip and name == "局域网 (本机)" and current_ip == "127.0.0.1":
                radio.setChecked(True)

        layout.addStretch()

        # 按钮
        btn_layout = QHBoxLayout()

        # 刷新按钮
        refresh_btn = QPushButton("🔄 重新检测")
        refresh_btn.setMinimumHeight(40)
        refresh_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; font-size: 13px;")
        refresh_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(refresh_btn)

        ok_btn = QPushButton("确定")
        ok_btn.setMinimumHeight(40)
        ok_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; font-size: 13px;")
        ok_btn.clicked.connect(dialog.accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)
        dialog.setLayout(layout)

        # 显示对话框
        result = dialog.exec()

        # 如果点击了重新检测，递归调用自己
        if result == QDialog.DialogCode.Rejected and refresh_btn.isDown():
            self.quick_set_api_address()
            return

        if result == QDialog.DialogCode.Accepted:
            checked = button_group.checkedButton()
            if checked:
                idx = button_group.id(checked)
                if idx == 0:  # 本机
                    self.set_api_address("127.0.0.1", 8000)
                elif idx == 1:  # 第一个局域网选项
                    if lan_ip:
                        self.set_api_address(lan_ip, 8000)
                    else:
                        self.set_api_address("192.0.2.34", 8000)
                elif idx == 2:  # 第二个局域网选项或自定义
                    if lan_ip:
                        self.set_api_address("192.0.2.34", 8000)
                    else:
                        self.config_api_server()
                elif idx == 3:  # 自定义（仅在有 4 个选项时）
                    self.config_api_server()

    def get_lan_ip(self):
        """获取本机在局域网的 IP 地址"""
        import socket

        try:
            # 创建一个 UDP socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

            # 尝试连接到一个外部地址（不会真正发送数据）
            # 这会触发系统选择合适的网络接口
            s.connect(("8.8.8.8", 80))

            # 获取本地 IP 地址
            local_ip = s.getsockname()[0]

            s.close()

            # 过滤掉 localhost
            if local_ip and local_ip != "127.0.0.1" and not local_ip.startswith("169.254"):
                return local_ip

            return None

        except Exception as e:
            print(f"检测局域网 IP 失败: {e}")
            return None

    def set_api_address(self, ip, port):
        """设置 API 地址"""
        if 'api_server' not in self.config:
            self.config['api_server'] = {}

        self.config['api_server']['ip'] = ip
        self.config['api_server']['port'] = port

        # 更新显示
        self.update_api_info_label()

        # 自动保存
        try:
            import time
            self.config['last_modified'] = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)

            QMessageBox.information(
                self,
                "设置成功",
                f"✓ FastAPI 地址已更新为: http://{ip}:{port}\n\n"
                f"配置已自动保存到 {CONFIG_FILE}"
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                "保存失败",
                f"地址已更新但保存配置失败:\n{e}\n\n"
                "请点击「保存所有配置」手动保存"
            )

    def config_api_server(self):
        """配置 FastAPI 服务器（自定义对话框）"""
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QLineEdit, QFormLayout

        dialog = QDialog(self)
        dialog.setWindowTitle("配置 FastAPI 服务器")
        dialog.setMinimumWidth(400)

        layout = QVBoxLayout()

        # 标题
        title = QLabel("配置 FastAPI 服务器地址：")
        title.setStyleSheet("font-size: 14px; font-weight: bold; padding: 10px;")
        layout.addWidget(title)

        # 表单
        form_layout = QFormLayout()

        current_api = self.config.get('api_server', {})

        ip_input = QLineEdit(current_api.get('ip', '127.0.0.1'))
        port_input = QLineEdit(str(current_api.get('port', 8000)))

        form_layout.addRow("服务器 IP:", ip_input)
        form_layout.addRow("端口:", port_input)

        layout.addLayout(form_layout)

        # 说明
        hint = QLabel("提示: 使用 0.0.0.0 表示监听所有网络接口")
        hint.setStyleSheet("color: #666; font-size: 11px; padding: 10px;")
        layout.addWidget(hint)

        layout.addStretch()

        # 按钮
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("保存")
        ok_btn.setMinimumHeight(40)
        ok_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; font-size: 13px;")
        ok_btn.clicked.connect(dialog.accept)
        btn_layout.addWidget(ok_btn)

        cancel_btn = QPushButton("取消")
        cancel_btn.setMinimumHeight(40)
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)

        layout.addLayout(btn_layout)
        dialog.setLayout(layout)

        # 显示对话框
        if dialog.exec() == QDialog.DialogCode.Accepted:
            ip = ip_input.text().strip()
            port_str = port_input.text().strip()

            # 验证输入
            if not ip:
                QMessageBox.warning(self, "输入错误", "请输入服务器 IP 地址")
                return

            try:
                port = int(port_str)
                if port < 1 or port > 65535:
                    raise ValueError("端口范围必须在 1-65535 之间")
            except ValueError as e:
                QMessageBox.warning(self, "输入错误", f"端口无效: {e}")
                return

            # 设置地址
            self.set_api_address(ip, port)

    # 获取虚拟机IP功能已彻底移除


