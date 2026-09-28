"""
报表预览对话框
"""

import requests
import json
from pathlib import Path
from datetime import datetime
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QMessageBox, QDateTimeEdit, QTableWidget,
    QTableWidgetItem, QComboBox, QHeaderView, QSplitter
)
from PyQt6.QtCore import QDateTime, QTime, QDate, Qt


class ReportPreviewDialog(QDialog):
    """报表预览对话框"""
    def __init__(self, line_mapping: dict, api_server_config=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("预览报表")
        self.setGeometry(150, 150, 1200, 700)
        self.line_mapping = line_mapping
        # API 服务器配置
        self.api_server_config = api_server_config or {"ip": "127.0.0.1", "port": 8000}
        self.api_base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"
        
        layout = QVBoxLayout(self)
        
        # 创建分割器，左侧是查询选项，右侧是结果
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 左侧面板 - 查询选项
        left_widget = QGroupBox("查询选项")
        left_layout = QVBoxLayout()
        
        # 产线选择
        line_label = QLabel("选择产线:")
        self.line_combo = QComboBox()
        for friendly_name in self.line_mapping.keys():
            self.line_combo.addItem(friendly_name)
        
        left_layout.addWidget(line_label)
        left_layout.addWidget(self.line_combo)
        
        # 时间范围
        time_group = QGroupBox("时间范围")
        time_layout = QFormLayout()
        
        self.start_time = QDateTimeEdit()
        self.start_time.setCalendarPopup(True)
        self.start_time.setDateTime(QDateTime.currentDateTime().addDays(-1))
        self.start_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        time_layout.addRow("开始:", self.start_time)
        
        self.end_time = QDateTimeEdit()
        self.end_time.setCalendarPopup(True)
        self.end_time.setDateTime(QDateTime.currentDateTime())
        self.end_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        time_layout.addRow("结束:", self.end_time)
        
        # 快捷时间选择
        today_btn = QPushButton("今天")
        today_btn.clicked.connect(self.set_today)
        yesterday_btn = QPushButton("昨天")
        yesterday_btn.clicked.connect(self.set_yesterday)
        this_week_btn = QPushButton("本周")
        this_week_btn.clicked.connect(self.set_this_week)
        
        quick_layout = QHBoxLayout()
        quick_layout.addWidget(today_btn)
        quick_layout.addWidget(yesterday_btn)
        quick_layout.addWidget(this_week_btn)
        time_layout.addRow("快捷:", quick_layout)
        
        time_group.setLayout(time_layout)
        left_layout.addWidget(time_group)
        
        # 查询按钮
        query_btn = QPushButton("查询数据")
        query_btn.setMinimumHeight(40)
        query_btn.clicked.connect(self.query_data)
        left_layout.addWidget(query_btn)
        
        # 状态
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: gray;")
        left_layout.addWidget(self.status_label)
        
        left_layout.addStretch()
        left_widget.setLayout(left_layout)
        
        # 右侧面板 - 结果表格
        right_widget = QGroupBox("查询结果")
        right_layout = QVBoxLayout()
        
        self.result_table = QTableWidget()
        self.result_table.setAlternatingRowColors(True)
        right_layout.addWidget(self.result_table)
        
        # 统计信息
        self.stat_label = QLabel("")
        right_layout.addWidget(self.stat_label)
        
        right_widget.setLayout(right_layout)
        
        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([300, 900])
        
        layout.addWidget(splitter)
        
        # 底部按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
    
    def set_today(self):
        """设置为今天"""
        today = QDateTime.currentDateTime()
        self.start_time.setDateTime(QDateTime(today.date(), QTime(0, 0, 0)))
        self.end_time.setDateTime(QDateTime(today.date(), QTime(23, 59, 59)))
    
    def set_yesterday(self):
        """设置为昨天"""
        yesterday = QDateTime.currentDateTime().addDays(-1)
        self.start_time.setDateTime(QDateTime(yesterday.date(), QTime(0, 0, 0)))
        self.end_time.setDateTime(QDateTime(yesterday.date(), QTime(23, 59, 59)))
    
    def set_this_week(self):
        """设置为本周"""
        today = QDate.currentDate()
        days_to_monday = today.dayOfWeek() - 1
        monday = today.addDays(-days_to_monday)
        self.start_time.setDateTime(QDateTime(monday, QTime(0, 0, 0)))
        self.end_time.setDateTime(QDateTime.currentDateTime())
    
    def query_data(self):
        """查询报表数据"""
        from PyQt6.QtWidgets import QApplication

        friendly_name = self.line_combo.currentText()
        db_table = self.line_mapping.get(friendly_name)

        if not db_table:
            QMessageBox.warning(self, "提示", "请选择有效的产线")
            return

        self.status_label.setText("正在查询...")
        self.status_label.setStyleSheet("color: blue;")
        QApplication.processEvents()

        try:
            # 使用现有的数据查询 API
            # 注意：当前API不支持时间范围，只使用limit参数
            response = requests.get(
                f"{self.api_base_url}/api/production/data",
                params={
                    "sub_table": db_table,
                    "limit": 1000  # 预览限制1000条
                },
                timeout=60
            )

            if response.status_code == 200:
                data = response.json()
                # 转换数据格式以匹配 display_data 期望的格式
                formatted_data = {
                    friendly_name: {
                        "data": data if isinstance(data, list) else [],
                        "columns": list(data[0].keys()) if data and isinstance(data, list) and len(data) > 0 else []
                    }
                }
                self.display_data(formatted_data, friendly_name)
                self.status_label.setText(f"✓ 查询成功 (共{len(data)}条)")
                self.status_label.setStyleSheet("color: green;")
            else:
                raise Exception(f"API 返回错误: {response.status_code} - {response.text}")

        except requests.exceptions.ConnectionError:
            self.status_label.setText("✗ 连接失败")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", "无法连接到 FastAPI 服务")

        except Exception as e:
            self.status_label.setText("✗ 查询失败")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", f"查询失败:\n{str(e)}")
    
    def display_data(self, data: dict, line_name: str):
        """显示查询数据"""
        # 获取指定产线的数据
        line_data = None
        for key, value in data.items():
            if line_name in key or key in line_name:
                line_data = value
                break
        
        if not line_data:
            # 如果没有找到匹配的，取第一个
            if data:
                line_data = list(data.values())[0]
        
        if not line_data or "data" not in line_data:
            QMessageBox.information(self, "提示", "没有找到数据")
            return
        
        df_data = line_data["data"]
        columns = line_data.get("columns", [])
        
        if not df_data or not columns:
            QMessageBox.information(self, "提示", "数据为空")
            return
        
        # 设置表格
        self.result_table.clear()
        self.result_table.setColumnCount(len(columns))
        self.result_table.setHorizontalHeaderLabels(columns)
        self.result_table.setRowCount(len(df_data))
        
        # 填充数据
        for row_idx, row_data in enumerate(df_data):
            for col_idx, col_name in enumerate(columns):
                value = row_data.get(col_name, "")
                if value is None:
                    value = ""
                item = QTableWidgetItem(str(value))
                self.result_table.setItem(row_idx, col_idx, item)
        
        # 调整列宽
        header = self.result_table.horizontalHeader()
        for i in range(len(columns)):
            header.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        
        # 更新统计信息
        self.stat_label.setText(f"共 {len(df_data)} 行, {len(columns)} 列")


class ReportAnalyticsDialog(QDialog):
    """报表数据分析对话框"""
    def __init__(self, line_mapping: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("数据分析")
        self.setGeometry(150, 150, 1000, 600)
        self.line_mapping = line_mapping
        
        layout = QVBoxLayout(self)
        
        # 分析类型选择
        type_group = QGroupBox("分析类型")
        type_layout = QHBoxLayout()
        
        self.type_combo = QComboBox()
        self.type_combo.addItems([
            "趋势分析",
            "统计汇总",
            "异常检测",
            "对比分析"
        ])
        type_layout.addWidget(QLabel("分析类型:"))
        type_layout.addWidget(self.type_combo)
        type_layout.addStretch()
        
        type_group.setLayout(type_layout)
        layout.addWidget(type_group)
        
        # 参数设置
        param_group = QGroupBox("参数设置")
        param_layout = QFormLayout()
        
        # 产线选择
        self.line_combo = QComboBox()
        for friendly_name in self.line_mapping.keys():
            self.line_combo.addItem(friendly_name)
        param_layout.addRow("产线:", self.line_combo)
        
        # 时间范围
        self.start_time = QDateTimeEdit()
        self.start_time.setCalendarPopup(True)
        self.start_time.setDateTime(QDateTime.currentDateTime().addDays(-7))
        self.start_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        param_layout.addRow("开始时间:", self.start_time)
        
        self.end_time = QDateTimeEdit()
        self.end_time.setCalendarPopup(True)
        self.end_time.setDateTime(QDateTime.currentDateTime())
        self.end_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        param_layout.addRow("结束时间:", self.end_time)
        
        param_group.setLayout(param_layout)
        layout.addWidget(param_group)
        
        # 结果显示区域
        result_group = QGroupBox("分析结果")
        result_layout = QVBoxLayout()
        
        self.result_table = QTableWidget()
        self.result_table.setAlternatingRowColors(True)
        result_layout.addWidget(self.result_table)
        
        result_group.setLayout(result_layout)
        layout.addWidget(result_group)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        analyze_btn = QPushButton("开始分析")
        analyze_btn.setMinimumWidth(120)
        analyze_btn.clicked.connect(self.run_analysis)
        btn_layout.addWidget(analyze_btn)
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
    
    def run_analysis(self):
        """执行分析"""
        QMessageBox.information(self, "提示", "数据分析功能开发中...")
