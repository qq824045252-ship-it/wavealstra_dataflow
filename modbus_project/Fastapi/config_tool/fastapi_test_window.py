"""
FastAPI测试窗口
用于测试FastAPI各个功能的连接和API调用
"""

import json
import os
from pathlib import Path
import requests

try:
    from .config import CONFIG_FILE, DEFAULT_CONFIG
except Exception:
    try:
        from config_tool.config import CONFIG_FILE, DEFAULT_CONFIG
    except Exception:
        CONFIG_FILE = None
        DEFAULT_CONFIG = {"tables": [], "merged_tables": []}
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel,
    QPushButton, QLineEdit, QTextEdit, QTabWidget, QGroupBox,
    QScrollArea, QMessageBox, QSplitter, QProgressBar, QComboBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox, QGridLayout
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QTextCursor


class APITestThread(QThread):
    """API测试线程"""
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, method, url, headers=None, data=None, params=None):
        super().__init__()
        self.method = method.upper()
        self.url = url
        self.headers = headers or {}
        self.data = data
        self.params = params

    def run(self):
        try:
            # 准备请求
            kwargs = {'headers': self.headers}

            if self.params:
                kwargs['params'] = self.params

            if self.data:
                if self.method in ['POST', 'PUT', 'PATCH']:
                    kwargs['json'] = self.data

            # 发送请求
            if self.method == 'GET':
                response = requests.get(self.url, timeout=10, **kwargs)
            elif self.method == 'POST':
                response = requests.post(self.url, timeout=10, **kwargs)
            elif self.method == 'PUT':
                response = requests.put(self.url, timeout=10, **kwargs)
            elif self.method == 'DELETE':
                response = requests.delete(self.url, timeout=10, **kwargs)
            else:
                raise Exception(f"Unsupported HTTP method: {self.method}")

            # 尝试解析JSON响应
            try:
                result_data = response.json()
            except:
                result_data = response.text

            result = {
                'success': True,
                'status_code': response.status_code,
                'data': result_data,
                'url': response.url,
                'elapsed': response.elapsed.total_seconds()
            }
            self.finished.emit(result)

        except requests.exceptions.Timeout:
            self.error.emit(f"Request timeout: {self.url}")
        except requests.exceptions.ConnectionError as e:
            self.error.emit(f"Connection error: {str(e)}")
        except Exception as e:
            self.error.emit(f"Request failed: {str(e)}")


class FastAPITestWindow(QDialog):
    """FastAPI测试窗口"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("FastAPI Function Test")
        # 设置窗口标志，确保窗口可以正常移动
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setGeometry(150, 150, 1200, 700)
        # 设置最小尺寸，但允许调整大小
        self.setMinimumSize(1000, 600)

        # 默认服务器配置
        self.server_ip = "127.0.0.1"
        self.server_port = "8000"

        # 保存线程引用
        self.current_thread = None
        self.access_token = None

        self.init_ui()

    def init_ui(self):
        """初始化UI"""
        layout = QVBoxLayout()

        # 标题
        title = QLabel("FastAPI API Function Test Tool")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title.setFont(title_font)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # 服务器配置区域
        server_group = QGroupBox("Server Configuration")
        server_layout = QHBoxLayout()

        server_layout.addWidget(QLabel("IP Address:"))
        self.ip_input = QLineEdit(self.server_ip)
        self.ip_input.setMaximumWidth(150)
        server_layout.addWidget(self.ip_input)

        server_layout.addWidget(QLabel("Port:"))
        self.port_input = QLineEdit(self.server_port)
        self.port_input.setMaximumWidth(80)
        server_layout.addWidget(self.port_input)

        test_conn_btn = QPushButton("Test Connection")
        test_conn_btn.clicked.connect(self.test_server_connection)
        server_layout.addWidget(test_conn_btn)

        server_layout.addStretch()
        server_group.setLayout(server_layout)
        layout.addWidget(server_group)

        # 创建选项卡
        self.tab_widget = QTabWidget()

        # 添加各个测试选项卡
        self.create_connection_tab()
        self.create_system_apis_tab()
        self.create_production_apis_tab()
        self.create_config_apis_tab()
        self.create_alert_apis_tab()
        self.create_threshold_apis_tab()
        self.create_auth_apis_tab()
        self.create_report_apis_tab()
        self.create_analytics_apis_tab()

        layout.addWidget(self.tab_widget)

        # 创建共享的结果显示区域（在选项卡下方）
        self.create_shared_result_area(layout)

        # 底部状态栏
        self.status_bar = QLabel("Ready")
        layout.addWidget(self.status_bar)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.setLayout(layout)
        
        # 初始化加载表格列表（必须在UI初始化完成后调用）
        self.refresh_table_list()
        self.refresh_device_list()

    def create_connection_tab(self):
        """创建连接测试选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        # 连接测试说明
        info_label = QLabel("Test basic connection to FastAPI server")
        layout.addWidget(info_label)

        # 测试按钮布局
        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 根路径测试
        root_btn = QPushButton("Test Root Path (/)")
        root_btn.clicked.connect(lambda: self.test_api("GET", "/"))
        btn_layout.addWidget(root_btn)

        # 健康检查
        health_btn = QPushButton("Health Check (/health)")
        health_btn.clicked.connect(lambda: self.test_api("GET", "/health"))
        btn_layout.addWidget(health_btn)

        # 获取所有路由
        routes_btn = QPushButton("Get All API Routes (/api/routes)")
        routes_btn.clicked.connect(lambda: self.test_api("GET", "/api/routes"))
        btn_layout.addWidget(routes_btn)

        # 获取数据端点
        endpoints_btn = QPushButton("Get Data Endpoints (/api/data-endpoints)")
        endpoints_btn.clicked.connect(lambda: self.test_api("GET", "/api/data-endpoints"))
        btn_layout.addWidget(endpoints_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Connection Test")

    def create_system_apis_tab(self):
        """创建系统API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("System monitoring and performance metrics APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 系统性能指标
        sys_metrics_btn = QPushButton("Get System Metrics (/api/metrics/system)")
        sys_metrics_btn.clicked.connect(lambda: self.test_api("GET", "/api/metrics/system"))
        btn_layout.addWidget(sys_metrics_btn)

        # Modbus采集监控
        modbus_metrics_btn = QPushButton("Get Modbus Metrics (/api/metrics/modbus)")
        modbus_metrics_btn.clicked.connect(lambda: self.test_api("GET", "/api/metrics/modbus"))
        btn_layout.addWidget(modbus_metrics_btn)

        # 数据库状态
        db_status_btn = QPushButton("Get Database Status (/api/db/status)")
        db_status_btn.clicked.connect(lambda: self.test_api("GET", "/api/db/status"))
        btn_layout.addWidget(db_status_btn)

        # 服务器信息
        server_info_btn = QPushButton("Get Server Info (/api/server-info)")
        server_info_btn.clicked.connect(lambda: self.test_api("GET", "/api/server-info"))
        btn_layout.addWidget(server_info_btn)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "System APIs")

    def create_production_apis_tab(self):
        """创建生产线API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Production line data query APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 获取所有表
        tables_btn = QPushButton("Get All Production Tables (/api/production/tables)")
        tables_btn.clicked.connect(lambda: self.test_api("GET", "/api/production/tables"))
        btn_layout.addWidget(tables_btn)

        # 表格选择区域
        table_selection_layout = QHBoxLayout()
        table_selection_layout.addWidget(QLabel("Sub Table Name:"))
        
        # 下拉选择框
        self.table_combo = QComboBox()
        self.table_combo.setEditable(True)  # 允许手动输入
        self.table_combo.setMinimumWidth(150)
        table_selection_layout.addWidget(self.table_combo)
        
        # 刷新按钮
        refresh_btn = QPushButton("Refresh")
        refresh_btn.setMaximumWidth(80)
        refresh_btn.clicked.connect(self.refresh_table_list)
        table_selection_layout.addWidget(refresh_btn)
        
        table_selection_layout.addStretch()
        btn_layout.addLayout(table_selection_layout)

        # Limit 输入
        limit_layout = QHBoxLayout()
        limit_layout.addWidget(QLabel("Limit:"))
        self.limit_input = QLineEdit("10")
        self.limit_input.setMaximumWidth(100)
        limit_layout.addWidget(self.limit_input)
        limit_layout.addStretch()
        btn_layout.addLayout(limit_layout)

        # 按钮区域 - 两个按钮放在一起
        buttons_layout = QHBoxLayout()
        
        query_data_btn = QPushButton("Query Table Data (/api/production/data)")
        query_data_btn.clicked.connect(self.query_production_data)
        buttons_layout.addWidget(query_data_btn)

        columns_btn = QPushButton("Get Table Columns (/api/production/columns)")
        columns_btn.clicked.connect(self.query_production_columns)
        buttons_layout.addWidget(columns_btn)
        
        btn_layout.addLayout(buttons_layout)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Production APIs")

    def create_config_apis_tab(self):
        """创建配置API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Configuration management APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 获取配置信息
        config_info_btn = QPushButton("Get Full Config (/api/config/info)")
        config_info_btn.clicked.connect(lambda: self.test_api("GET", "/api/config/info"))
        btn_layout.addWidget(config_info_btn)

        # 获取所有配置表
        config_tables_btn = QPushButton("Get Config Tables (/api/config/tables)")
        config_tables_btn.clicked.connect(lambda: self.test_api("GET", "/api/config/tables"))
        btn_layout.addWidget(config_tables_btn)

        # 表数据查询
        table_data_layout = QHBoxLayout()
        table_data_layout.addWidget(QLabel("Table Name:"))
        
        # 下拉选择框（与 Production APIs 共享同一个数据源）
        self.config_table_combo = QComboBox()
        self.config_table_combo.setEditable(True)
        self.config_table_combo.setMinimumWidth(150)
        table_data_layout.addWidget(self.config_table_combo)
        
        # 刷新按钮
        config_refresh_btn = QPushButton("Refresh")
        config_refresh_btn.setMaximumWidth(80)
        config_refresh_btn.clicked.connect(self.refresh_table_list)
        table_data_layout.addWidget(config_refresh_btn)
        
        table_data_layout.addStretch()

        table_data_btn = QPushButton("Query Table Data (/api/config/table-data)")
        table_data_btn.clicked.connect(self.query_config_table_data)
        btn_layout.addWidget(table_data_btn)

        btn_layout.addLayout(table_data_layout)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Config APIs")

    def create_alert_apis_tab(self):
        """创建告警API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Alert center APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 获取告警列表
        alerts_list_btn = QPushButton("Get Alerts List (/api/alerts)")
        alerts_list_btn.clicked.connect(lambda: self.test_api("GET", "/api/alerts"))
        btn_layout.addWidget(alerts_list_btn)

        # 告警查询 (POST /api/alerts/query)
        query_group = QGroupBox("Query Alerts")
        query_layout = QVBoxLayout()
        
        # 过滤条件
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Limit:"))
        self.alert_limit = QLineEdit("10")
        self.alert_limit.setMaximumWidth(60)
        filter_layout.addWidget(self.alert_limit)
        
        filter_layout.addWidget(QLabel("Level:"))
        self.alert_level = QComboBox()
        self.alert_level.addItems(["", "critical", "warning", "info"])
        filter_layout.addWidget(self.alert_level)
        
        filter_layout.addStretch()
        query_layout.addLayout(filter_layout)
        
        query_btn = QPushButton("Query Alerts (POST /api/alerts/query)")
        query_btn.clicked.connect(self.query_alerts)
        query_layout.addWidget(query_btn)
        
        btn_layout.addWidget(query_group)

        # 创建告警 (POST /api/alerts)
        create_group = QGroupBox("Create Alert")
        create_layout = QVBoxLayout()
        
        input_layout = QGridLayout()
        input_layout.addWidget(QLabel("Production Line:"), 0, 0)
        self.alert_line = QLineEdit("CP5-1#")
        input_layout.addWidget(self.alert_line, 0, 1)
        
        input_layout.addWidget(QLabel("Alert Type:"), 0, 2)
        self.alert_type = QLineEdit("threshold_warning")
        input_layout.addWidget(self.alert_type, 0, 3)
        
        input_layout.addWidget(QLabel("Title:"), 1, 0)
        self.alert_title = QLineEdit("Test Alert")
        input_layout.addWidget(self.alert_title, 1, 1)
        
        input_layout.addWidget(QLabel("Message:"), 1, 2)
        self.alert_msg = QLineEdit("This is a test alert")
        input_layout.addWidget(self.alert_msg, 1, 3)
        
        create_layout.addLayout(input_layout)
        
        create_btn = QPushButton("Create Alert (POST /api/alerts)")
        create_btn.clicked.connect(self.create_alert)
        create_layout.addWidget(create_btn)
        
        btn_layout.addWidget(create_group)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Alert APIs")

    def create_threshold_apis_tab(self):
        """创建阈值API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Threshold configuration APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 获取阈值配置
        device_layout = QHBoxLayout()
        device_layout.addWidget(QLabel("Device Name:"))
        self.device_combo = QComboBox()
        self.device_combo.setEditable(True)
        self.device_combo.setMinimumWidth(200)
        device_layout.addWidget(self.device_combo)

        device_refresh_btn = QPushButton("Refresh")
        device_refresh_btn.setMaximumWidth(80)
        device_refresh_btn.clicked.connect(self.refresh_device_list)
        device_layout.addWidget(device_refresh_btn)

        threshold_get_btn = QPushButton("Get Threshold Config")
        threshold_get_btn.clicked.connect(self.get_threshold_config)
        btn_layout.addWidget(threshold_get_btn)

        # 保存阈值配置
        save_group = QGroupBox("Save Threshold Config")
        save_layout = QVBoxLayout()
        
        save_layout.addWidget(QLabel("JSON Config:"))
        self.threshold_json = QTextEdit()
        self.threshold_json.setPlaceholderText('[\n  {\n    "name": "col_1",\n    "warningMin": 10,\n    "warningMax": 90\n  }\n]')
        self.threshold_json.setMaximumHeight(150)
        save_layout.addWidget(self.threshold_json)
        
        save_btn = QPushButton("Save Config (POST /api/threshold/config/{device_id})")
        save_btn.clicked.connect(self.save_threshold_config)
        save_layout.addWidget(save_btn)
        
        btn_layout.addWidget(save_group)

        btn_layout.addLayout(device_layout)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Threshold APIs")

    def create_shared_result_area(self, parent_layout):
        """创建共享的结果显示区域"""
        result_group = QGroupBox("API Response Result")
        result_layout = QVBoxLayout()

        # 状态信息
        self.status_label = QLabel("Waiting for request...")
        self.status_label.setWordWrap(True)
        result_layout.addWidget(self.status_label)

        # 响应内容（表格显示）
        self.result_table = QTableWidget()
        self.result_table.setColumnCount(0)
        self.result_table.setRowCount(0)
        self.result_table.setAlternatingRowColors(True)
        self.result_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.result_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.result_table.setStyleSheet(
            "QTableWidget::item:selected { "
            "background-color: palette(highlight); "
            "color: palette(highlighted-text); }"
        )
        header = self.result_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        # 缩小结果显示区域
        self.result_table.setMinimumHeight(150)
        self.result_table.setMaximumHeight(180)
        result_layout.addWidget(self.result_table)

        result_group.setLayout(result_layout)
        parent_layout.addWidget(result_group)

    def get_base_url(self):
        """获取基础URL"""
        ip = self.ip_input.text().strip()
        port = self.port_input.text().strip()
        return f"http://{ip}:{port}"

    def test_server_connection(self):
        """测试服务器连接"""
        url = f"{self.get_base_url()}/health"
        self.status_bar.setText("Connecting to server...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread("GET", url)
        self.current_thread.finished.connect(self.on_connection_test_finished)
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def create_auth_apis_tab(self):
        """创建认证API选项卡 - 重构布局"""
        tab = QWidget()
        outer_layout = QVBoxLayout()
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        content_widget = QWidget()
        main_layout = QVBoxLayout()
        main_layout.setSpacing(15)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # 说明标签
        info_label = QLabel("Authentication and User APIs")
        font = QFont()
        font.setBold(True)
        font.setPointSize(10)
        info_label.setFont(font)
        main_layout.addWidget(info_label)

        # 登录测试区域
        login_group = QGroupBox("Login Test")
        login_layout = QVBoxLayout()
        login_layout.setSpacing(10)
        login_layout.setContentsMargins(15, 20, 15, 15)

        # 表单区域
        form_layout = QGridLayout()
        form_layout.setVerticalSpacing(10)
        form_layout.setHorizontalSpacing(10)
        
        user_label = QLabel("Username:")
        user_label.setFixedWidth(80)
        form_layout.addWidget(user_label, 0, 0)
        
        self.login_user = QLineEdit("admin")
        self.login_user.setMinimumHeight(30)
        form_layout.addWidget(self.login_user, 0, 1)
        
        pass_label = QLabel("Password:")
        pass_label.setFixedWidth(80)
        form_layout.addWidget(pass_label, 1, 0)
        
        self.login_pass = QLineEdit("123456")
        self.login_pass.setMinimumHeight(30)
        self.login_pass.setEchoMode(QLineEdit.EchoMode.Password)
        form_layout.addWidget(self.login_pass, 1, 1)
        
        login_layout.addLayout(form_layout)

        # 登录按钮
        login_btn = QPushButton("Login (POST /api/auth/login)")
        login_btn.setMinimumHeight(40)
        login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        login_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
        """)
        login_btn.clicked.connect(self.test_login)
        login_layout.addWidget(login_btn)

        login_group.setLayout(login_layout)

        btns_group = QGroupBox("User Actions")
        btns_layout = QVBoxLayout()
        btns_layout.setSpacing(10)
        btns_layout.setContentsMargins(15, 20, 15, 15)

        user_info_btn = QPushButton("Get User Info (GET /api/user/info)")
        user_info_btn.setMinimumHeight(35)
        user_info_btn.clicked.connect(lambda: self.test_api_with_auth("GET", "/api/user/info"))
        btns_layout.addWidget(user_info_btn)

        codes_btn = QPushButton("Get Permission Codes (GET /api/auth/codes)")
        codes_btn.setMinimumHeight(35)
        codes_btn.clicked.connect(lambda: self.test_api_with_auth("GET", "/api/auth/codes"))
        btns_layout.addWidget(codes_btn)

        refresh_btn = QPushButton("Refresh Token (POST /api/auth/refresh)")
        refresh_btn.setMinimumHeight(35)
        refresh_btn.clicked.connect(self.test_refresh_token)
        btns_layout.addWidget(refresh_btn)

        logout_btn = QPushButton("Logout (POST /api/auth/logout)")
        logout_btn.setMinimumHeight(35)
        logout_btn.clicked.connect(lambda: self.test_api_with_auth("POST", "/api/auth/logout"))
        btns_layout.addWidget(logout_btn)

        btns_group.setLayout(btns_layout)

        sections_layout = QGridLayout()
        sections_layout.setHorizontalSpacing(15)
        sections_layout.setVerticalSpacing(15)
        sections_layout.addWidget(login_group, 0, 0)
        sections_layout.addWidget(btns_group, 0, 1)
        sections_layout.setColumnStretch(0, 1)
        sections_layout.setColumnStretch(1, 1)

        main_layout.addLayout(sections_layout)
        main_layout.addStretch()

        content_widget.setLayout(main_layout)
        scroll_area.setWidget(content_widget)
        outer_layout.addWidget(scroll_area)
        tab.setLayout(outer_layout)
        self.tab_widget.addTab(tab, "Auth APIs")

    def create_report_apis_tab(self):
        """创建报表API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Report Export APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 导出测试
        export_group = QGroupBox("Export Report")
        export_layout = QVBoxLayout()
        
        # 产线选择
        line_layout = QHBoxLayout()
        line_layout.addWidget(QLabel("Sub Tables (comma sep):"))
        self.report_tables = QLineEdit("cp5_1,cp5_2")
        line_layout.addWidget(self.report_tables)
        export_layout.addLayout(line_layout)
        
        # 时间选择
        time_layout = QHBoxLayout()
        time_layout.addWidget(QLabel("Start:"))
        self.report_start = QLineEdit("2024-01-01T00:00:00")
        time_layout.addWidget(self.report_start)
        time_layout.addWidget(QLabel("End:"))
        self.report_end = QLineEdit("2024-01-31T23:59:59")
        time_layout.addWidget(self.report_end)
        export_layout.addLayout(time_layout)
        
        # 格式选择
        fmt_layout = QHBoxLayout()
        fmt_layout.addWidget(QLabel("Format:"))
        self.report_fmt = QComboBox()
        self.report_fmt.addItems(["csv", "pdf"])
        fmt_layout.addWidget(self.report_fmt)
        
        self.report_async = QCheckBox("Async Mode")
        fmt_layout.addWidget(self.report_async)
        export_layout.addLayout(fmt_layout)
        
        export_btn = QPushButton("Export Report (POST /api/reports/export)")
        export_btn.clicked.connect(self.test_export_report)
        export_layout.addWidget(export_btn)
        
        export_group.setLayout(export_layout)
        btn_layout.addWidget(export_group)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Report APIs")

    def create_analytics_apis_tab(self):
        """创建统计分析API选项卡"""
        tab = QWidget()
        layout = QVBoxLayout()

        info_label = QLabel("Analytics and Background Export APIs")
        layout.addWidget(info_label)

        btn_layout = QVBoxLayout()
        btn_layout.setSpacing(10)

        # 统计导出
        stat_group = QGroupBox("Statistics Export")
        stat_layout = QVBoxLayout()
        
        # 产线选择
        line_layout = QHBoxLayout()
        line_layout.addWidget(QLabel("Sub Tables:"))
        self.stat_tables = QLineEdit("cp5_1")
        line_layout.addWidget(self.stat_tables)
        stat_layout.addLayout(line_layout)
        
        # 格式
        fmt_layout = QHBoxLayout()
        fmt_layout.addWidget(QLabel("Format:"))
        self.stat_fmt = QComboBox()
        self.stat_fmt.addItems(["csv", "excel"])
        fmt_layout.addWidget(self.stat_fmt)
        
        self.stat_bg = QCheckBox("Background Mode")
        fmt_layout.addWidget(self.stat_bg)
        stat_layout.addLayout(fmt_layout)
        
        stat_btn = QPushButton("Export Statistics (POST /api/analytics/statistics-export)")
        stat_btn.clicked.connect(self.test_stat_export)
        stat_layout.addWidget(stat_btn)
        
        stat_group.setLayout(stat_layout)
        btn_layout.addWidget(stat_group)

        # 任务管理
        task_group = QGroupBox("Task Management")
        task_layout = QVBoxLayout()
        
        tasks_btn = QPushButton("List Tasks (GET /api/analytics/statistics-export/tasks)")
        tasks_btn.clicked.connect(lambda: self.test_api("GET", "/api/analytics/statistics-export/tasks"))
        task_layout.addWidget(tasks_btn)
        
        status_layout = QHBoxLayout()
        status_layout.addWidget(QLabel("Task ID:"))
        self.task_id_input = QLineEdit()
        status_layout.addWidget(self.task_id_input)
        
        status_btn = QPushButton("Get Status")
        status_btn.clicked.connect(self.test_task_status)
        status_layout.addWidget(status_btn)
        
        task_layout.addLayout(status_layout)
        task_group.setLayout(task_layout)
        btn_layout.addWidget(task_group)

        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        tab.setLayout(layout)
        self.tab_widget.addTab(tab, "Analytics APIs")

    def test_login(self):
        """测试登录"""
        username = self.login_user.text().strip()
        password = self.login_pass.text().strip()
        
        data = {
            "username": username,
            "password": password
        }
        
        url = f"{self.get_base_url()}/api/auth/login"
        
        def on_success(result):
            if result['success']:
                data = result.get('data')
                if isinstance(data, dict) and data.get('code') == 0:
                    token_data = data.get('data')
                    if token_data and isinstance(token_data, dict):
                        self.access_token = token_data.get('accessToken')
                        self.status_bar.setText(f"Login successful! Token saved.")
                        QMessageBox.information(self, "Success", "Login successful! Access token saved for subsequent requests.")
                    else:
                        QMessageBox.warning(self, "Warning", "Login successful but no token data found.")
                else:
                    msg = data.get('message') if isinstance(data, dict) else str(data)
                    QMessageBox.warning(self, "Login Failed", f"Login failed: {msg}")
            self.on_api_test_finished(result, "POST", "/api/auth/login")

        self.status_bar.setText(f"Logging in as {username}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=data)
        self.current_thread.finished.connect(on_success)
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def test_api_with_auth(self, method, endpoint, data=None, params=None):
        """带认证的API测试"""
        if not hasattr(self, 'access_token') or not self.access_token:
            QMessageBox.warning(self, "Warning", "Please login first to get access token")
            return
            
        headers = {"Authorization": f"Bearer {self.access_token}"}
        url = f"{self.get_base_url()}{endpoint}"
        
        self.status_bar.setText(f"Requesting (Auth): {method} {endpoint}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread(method, url, headers=headers, data=data, params=params)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, method, endpoint))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def test_refresh_token(self):
        """测试刷新令牌"""
        # Note: Refresh token is usually in cookie, APITestThread uses requests.Session? No, requests.post directly.
        # So we might need to manually handle cookies or just test the endpoint if it accepts something else.
        # The backend expects cookie "refreshToken".
        # For this simple test tool, we might skip complex cookie handling or assume the user knows.
        # But let's try to just call it, maybe cookies are preserved if we used a session, but we don't.
        # We'll just call it and see.
        self.test_api("POST", "/api/auth/refresh")

    def query_alerts(self):
        """查询告警"""
        try:
            limit = int(self.alert_limit.text().strip())
        except:
            limit = 10
            
        level = self.alert_level.currentText()
        
        data = {
            "page": 1,
            "limit": limit
        }
        if level:
            data["level"] = level
            
        url = f"{self.get_base_url()}/api/alerts/query"
        
        self.status_bar.setText(f"Querying alerts...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=data)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "POST", "/api/alerts/query"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def create_alert(self):
        """创建告警"""
        data = {
            "production_line": self.alert_line.text(),
            "alert_type": self.alert_type.text(),
            "title": self.alert_title.text(),
            "message": self.alert_msg.text(),
            "field_name": "test_field",
            "field_value": 100,
            "threshold_config": {}
        }
        
        url = f"{self.get_base_url()}/api/alerts"
        
        self.status_bar.setText(f"Creating alert...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=data)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "POST", "/api/alerts"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def save_threshold_config(self):
        """保存阈值配置"""
        if hasattr(self, 'device_combo'):
            device = self.device_combo.currentText().strip()
        else:
            device = ""
            
        if not device:
            QMessageBox.warning(self, "Warning", "Please select device first")
            return
            
        try:
            configs = json.loads(self.threshold_json.toPlainText())
        except:
            QMessageBox.warning(self, "Error", "Invalid JSON format")
            return
            
        url = f"{self.get_base_url()}/api/threshold/config/{device}"
        
        self.status_bar.setText(f"Saving threshold config...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=configs)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "POST", f"/api/threshold/config/{device}"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def test_export_report(self):
        """测试报表导出"""
        tables = [t.strip() for t in self.report_tables.text().split(",") if t.strip()]
        data = {
            "sub_tables": tables,
            "start_time": self.report_start.text(),
            "end_time": self.report_end.text(),
            "format": self.report_fmt.currentText(),
            "async_mode": self.report_async.isChecked()
        }
        
        url = f"{self.get_base_url()}/api/reports/export"
        
        self.status_bar.setText(f"Exporting report...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=data)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "POST", "/api/reports/export"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def test_stat_export(self):
        """测试统计导出"""
        tables = [t.strip() for t in self.stat_tables.text().split(",") if t.strip()]
        is_bg = self.stat_bg.isChecked()
        endpoint = "/api/analytics/statistics-export/background" if is_bg else "/api/analytics/statistics-export"
        
        data = {
            "sub_tables": tables,
            "format": self.stat_fmt.currentText()
        }
        
        url = f"{self.get_base_url()}{endpoint}"
        
        self.status_bar.setText(f"Exporting statistics...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            
        self.current_thread = APITestThread("POST", url, data=data)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "POST", endpoint))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def test_task_status(self):
        """测试任务状态"""
        task_id = self.task_id_input.text().strip()
        if not task_id:
            QMessageBox.warning(self, "Warning", "Please enter Task ID")
            return
            
        url = f"/api/analytics/statistics-export/status/{task_id}"
        self.test_api("GET", url)

    def on_connection_test_finished(self, result):
        """连接测试完成"""
        self.progress_bar.setVisible(False)

        if result['status_code'] == 200:
            self.status_bar.setText(f"Connection successful! Time: {result['elapsed']:.2f}s")
            self.status_label.setText(f"Connection successful - Status: {result['status_code']}")

            self.render_result_table(result.get('data'))
        else:
            self.status_bar.setText(f"Connection successful but status abnormal: {result['status_code']}")
            self.status_label.setText(f"Status: {result['status_code']}")
            self.render_result_table(result.get('data'))

    def test_api(self, method, endpoint):
        """测试API"""
        url = f"{self.get_base_url()}{endpoint}"
        self.status_bar.setText(f"Requesting: {method} {endpoint}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread(method, url)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, method, endpoint))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def on_api_test_finished(self, result, method, endpoint):
        """API测试完成"""
        self.progress_bar.setVisible(False)

        if result['success']:
            elapsed = result.get('elapsed', 0)
            self.status_bar.setText(f"Request successful! Time: {elapsed:.2f}s")
            self.status_label.setText(f"{method} {endpoint} - Status: {result['status_code']} (Time: {elapsed:.2f}s)")

            self.render_result_table(result.get('data'))
        else:
            self.status_bar.setText("Request failed")
            self.status_label.setText(f"{method} {endpoint} - Failed")

    def on_test_error(self, error_msg):
        """测试出错"""
        self.progress_bar.setVisible(False)
        self.status_bar.setText(f"Error: {error_msg}")
        self.status_label.setText(f"Error: {error_msg}")
        self.render_result_table({"error": error_msg})

    def render_result_table(self, data):
        """将API响应渲染为表格"""
        if not hasattr(self, 'result_table'):
            return

        table = self.result_table
        table.clear()
        table.setRowCount(0)
        table.setColumnCount(0)

        def set_headers(headers):
            table.setColumnCount(len(headers))
            table.setHorizontalHeaderLabels(headers)

        def set_cell(row, col, value):
            item = QTableWidgetItem("" if value is None else str(value))
            table.setItem(row, col, item)

        if isinstance(data, list):
            # List of dicts or values
            if data and all(isinstance(row, dict) for row in data):
                headers = []
                for row in data:
                    for key in row.keys():
                        if key not in headers:
                            headers.append(str(key))
                set_headers(headers)
                table.setRowCount(len(data))
                for r, row in enumerate(data):
                    for c, key in enumerate(headers):
                        set_cell(r, c, row.get(key))
            else:
                set_headers(["value"])
                table.setRowCount(len(data))
                for r, value in enumerate(data):
                    set_cell(r, 0, value)
            return

        def find_list_candidate(payload, depth=0):
            if depth > 2:
                return None
            if isinstance(payload, dict):
                preferred_keys = ["routes", "tables", "items", "results", "data", "configs"]
                for key in preferred_keys:
                    value = payload.get(key)
                    if isinstance(value, list):
                        return value
                for value in payload.values():
                    if isinstance(value, list):
                        return value
                for value in payload.values():
                    if isinstance(value, dict):
                        nested = find_list_candidate(value, depth + 1)
                        if nested is not None:
                            return nested
            return None

        if isinstance(data, dict):
            list_candidate = find_list_candidate(data)
            if list_candidate is not None:
                return self.render_result_table(list_candidate)

            # Key/value table for dicts
            set_headers(["key", "value"])
            table.setRowCount(len(data))
            for r, (key, value) in enumerate(data.items()):
                set_cell(r, 0, key)
                set_cell(r, 1, json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value)
            return

        # Fallback for other types
        set_headers(["value"])
        table.setRowCount(1)
        set_cell(0, 0, data)

    def refresh_device_list(self):
        """刷新设备名称列表"""
        if not hasattr(self, 'status_bar'):
            return

        device_names = []

        def add_names(names):
            for name in names:
                if name and name not in device_names:
                    device_names.append(name)

        try:
            base_dir = Path(__file__).resolve().parent.parent
            threshold_dir = base_dir / "threshold_configs"
            if threshold_dir.exists():
                for file_path in sorted(threshold_dir.glob("*_threshold.json")):
                    name = file_path.name.replace("_threshold.json", "")
                    add_names([name])

            config_data = None
            if CONFIG_FILE and os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)

            if isinstance(config_data, dict):
                mapping = config_data.get("line_to_sub_table_mapping", {})
                if isinstance(mapping, dict):
                    add_names([str(value) for value in mapping.values() if value])

                tables = config_data.get("tables", [])
                merged_tables = config_data.get("merged_tables", [])
                all_tables = list(tables) + list(merged_tables or [])
                for table in all_tables:
                    if isinstance(table, dict):
                        sub_table = table.get("sub_table") or table.get("name")
                        if sub_table:
                            add_names([str(sub_table)])

            if hasattr(self, 'device_combo'):
                current_text = self.device_combo.currentText()
                self.device_combo.clear()
                for name in device_names:
                    self.device_combo.addItem(name)
                index = self.device_combo.findText(current_text)
                if index >= 0:
                    self.device_combo.setCurrentIndex(index)
                elif self.device_combo.count() > 0:
                    self.device_combo.setCurrentIndex(0)

            if device_names:
                self.status_bar.setText(f"Device list refreshed: {len(device_names)} devices loaded")
            else:
                self.status_bar.setText("Device list is empty")
        except Exception as e:
            self.status_bar.setText(f"Failed to refresh device list: {str(e)}")

    def closeEvent(self, event):
        """窗口关闭事件处理"""
        # 停止正在运行的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()
            self.current_thread.wait(1000)

        # 调用父类关闭事件
        super().closeEvent(event)

    def refresh_table_list(self):
        """刷新表格列表 - 从 /api/production/tables API 加载所有子表名"""
        # 检查UI是否已完全初始化
        if not hasattr(self, 'status_bar'):
            return

        table_names = []
        status_message = ""

        def extract_table_names(table_items):
            names = []
            for table in table_items or []:
                if isinstance(table, str):
                    if table:
                        names.append(table)
                    continue
                if isinstance(table, dict):
                    sub_table = table.get("sub_table") or table.get("name")
                    if sub_table:
                        names.append(str(sub_table))
            # Remove duplicates while preserving order
            return list(dict.fromkeys(names))

        def update_combos(names):
            # 更新 Production APIs 下拉框
            if hasattr(self, 'table_combo'):
                current_text = self.table_combo.currentText()
                self.table_combo.clear()
                for name in names:
                    self.table_combo.addItem(name)
                # 恢复之前的选中值
                index = self.table_combo.findText(current_text)
                if index >= 0:
                    self.table_combo.setCurrentIndex(index)
                elif self.table_combo.count() > 0:
                    self.table_combo.setCurrentIndex(0)

            # 更新 Config APIs 下拉框
            if hasattr(self, 'config_table_combo'):
                current_text = self.config_table_combo.currentText()
                self.config_table_combo.clear()
                for name in names:
                    self.config_table_combo.addItem(name)
                # 恢复之前的选中值
                index = self.config_table_combo.findText(current_text)
                if index >= 0:
                    self.config_table_combo.setCurrentIndex(index)
                elif self.config_table_combo.count() > 0:
                    self.config_table_combo.setCurrentIndex(0)

        def fetch_from_endpoint(endpoint, label):
            url = f"{self.get_base_url()}{endpoint}"
            response = requests.get(url, timeout=5)
            if response.status_code != 200:
                return [], f"{label} failed: {response.status_code}"
            data = response.json()
            if isinstance(data, dict):
                tables = data.get("tables", data.get("items", []))
            elif isinstance(data, list):
                tables = data
            else:
                tables = []
            return extract_table_names(tables), ""

        try:
            table_names, status_message = fetch_from_endpoint("/api/production/tables", "production/tables")
            if not table_names:
                table_names, status_message = fetch_from_endpoint("/api/config/tables", "config/tables")

            if not table_names:
                config_data = None
                if CONFIG_FILE and os.path.exists(CONFIG_FILE):
                    with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                        config_data = json.load(f)
                else:
                    config_data = DEFAULT_CONFIG.copy()

                tables = []
                if isinstance(config_data, dict):
                    tables = config_data.get("tables", [])
                    merged_tables = config_data.get("merged_tables", [])
                    if merged_tables:
                        tables = list(tables) + list(merged_tables)

                table_names = extract_table_names(tables)
                if table_names:
                    status_message = "Table list loaded from local config"

            if table_names:
                update_combos(table_names)
                if not status_message:
                    status_message = f"Table list refreshed: {len(table_names)} tables loaded"
            else:
                if not status_message:
                    status_message = "Table list is empty"

            self.status_bar.setText(status_message)
        except Exception as e:
            self.status_bar.setText(f"Failed to refresh table list: {str(e)}")

    def query_production_data(self):
        """查询生产线数据"""
        table = self.table_combo.currentText().strip()
        limit = self.limit_input.text().strip()

        if not table:
            QMessageBox.warning(self, "Warning", "Please select or enter sub table name")
            return

        url = f"{self.get_base_url()}/api/production/data"
        params = {"sub_table": table}
        if limit:
            params["limit"] = int(limit)

        self.status_bar.setText(f"Querying data for table {table}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread("GET", url, params=params)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "GET", f"/api/production/data?sub_table={table}"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def query_production_columns(self):
        """查询生产线列信息"""
        table = self.table_combo.currentText().strip()

        if not table:
            QMessageBox.warning(self, "Warning", "Please select or enter sub table name")
            return

        url = f"{self.get_base_url()}/api/production/columns"
        params = {"sub_table": table}

        self.status_bar.setText(f"Querying columns for table {table}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread("GET", url, params=params)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "GET", f"/api/production/columns?sub_table={table}"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def query_config_table_data(self):
        """查询配置表数据"""
        table = self.config_table_combo.currentText().strip()

        if not table:
            QMessageBox.warning(self, "Warning", "Please select or enter table name")
            return

        url = f"{self.get_base_url()}/api/config/table-data"
        params = {"table": table}

        self.status_bar.setText(f"Querying config table {table}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread("GET", url, params=params)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "GET", f"/api/config/table-data?table={table}"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

    def get_threshold_config(self):
        """获取阈值配置"""
        if hasattr(self, 'device_combo'):
            device = self.device_combo.currentText().strip()
        else:
            device = ""

        if not device:
            QMessageBox.warning(self, "Warning", "Please enter device name")
            return

        url = f"{self.get_base_url()}/api/threshold/config/{device}"

        self.status_bar.setText(f"Getting threshold config for device {device}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)

        # 停止之前的线程
        if self.current_thread and self.current_thread.isRunning():
            self.current_thread.terminate()

        self.current_thread = APITestThread("GET", url)
        self.current_thread.finished.connect(lambda result: self.on_api_test_finished(result, "GET", f"/api/threshold/config/{device}"))
        self.current_thread.error.connect(self.on_test_error)
        self.current_thread.start()

