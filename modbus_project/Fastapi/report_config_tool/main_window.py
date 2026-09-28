"""
报表配置工具主窗口
"""

import sys
import json
import logging
import requests
from pathlib import Path
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPushButton, QCheckBox, QGroupBox, QMessageBox,
    QLineEdit, QSpinBox, QGridLayout, QFileDialog, QApplication,
    QListWidget, QListWidgetItem, QAbstractItemView
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont

from .dialogs import (
    ConnectionTestDialog,
    GenerateReportDialog,
    GenerateDailyReportDialog,
    GenerateWeeklyReportDialog,
    GenerateMonthlyReportDialog,
    GenerateYearlyReportDialog,
    ReportPreviewDialog,
    ReportContentEditorDialog
)

logger = logging.getLogger(__name__)


class ReportConfigTool(QMainWindow):
    """报表服务配置工具主窗口"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("报表服务配置工具")
        self.setGeometry(100, 100, 800, 700)

        # 获取应用程序目录作为配置文件的基础路径
        if getattr(sys, "frozen", False):
            app_dir = Path(sys.executable).parent
        else:
            app_dir = Path(__file__).parent.parent
        # 配置文件路径（使用绝对路径）
        self.config_file = app_dir / "report_config.json"
        self.db_query_config_file = app_dir / "db_query_config.json"

        # 产线映射（从 db_query_config.json 读取）
        self.line_mapping = self.load_line_mapping_from_db_config()
        # API 服务器配置（从 db_query_config.json 读取）
        self.api_server_config = self.load_api_server_config()

        self.create_widgets()
        self.load_config()
    
    def create_widgets(self):
        """创建界面控件"""
        # 创建中央部件和主布局
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # 标题
        title_label = QLabel("报表服务配置工具")
        title_font = QFont()
        title_font.setPointSize(16)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)
        
        # 1. 基本配置
        basic_group = QGroupBox("基本配置")
        basic_layout = QVBoxLayout()

        # 输出目录列表
        dir_label = QLabel("报表输出目录 (支持多个目录作为冗余备份):")
        basic_layout.addWidget(dir_label)

        # 目录列表控件
        dir_list_layout = QHBoxLayout()
        self.output_dir_list = QListWidget()
        self.output_dir_list.setMinimumHeight(100)
        self.output_dir_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        dir_list_layout.addWidget(self.output_dir_list)

        # 目录操作按钮
        dir_buttons_layout = QVBoxLayout()
        add_dir_btn = QPushButton("添加目录")
        add_dir_btn.clicked.connect(self.add_output_dir)
        dir_buttons_layout.addWidget(add_dir_btn)

        remove_dir_btn = QPushButton("删除目录")
        remove_dir_btn.clicked.connect(self.remove_output_dir)
        dir_buttons_layout.addWidget(remove_dir_btn)

        browse_dir_btn = QPushButton("浏览添加")
        browse_dir_btn.clicked.connect(self.browse_and_add_output_dir)
        dir_buttons_layout.addWidget(browse_dir_btn)

        dir_buttons_layout.addStretch()
        dir_list_layout.addLayout(dir_buttons_layout)
        basic_layout.addLayout(dir_list_layout)

        # 报表格式
        format_layout = QHBoxLayout()
        format_label = QLabel("报表格式:")
        format_layout.addWidget(format_label)
        self.enable_csv = QCheckBox("CSV")
        self.enable_csv.setChecked(True)
        self.enable_pdf = QCheckBox("PDF")
        self.enable_pdf.setChecked(True)
        format_layout.addWidget(self.enable_csv)
        format_layout.addWidget(self.enable_pdf)
        format_layout.addStretch()
        basic_layout.addLayout(format_layout)

        basic_group.setLayout(basic_layout)
        main_layout.addWidget(basic_group)
        
        # 2. 产线选择
        line_group = QGroupBox("产线选择（可拖动排序）")
        line_layout = QVBoxLayout()

        self.report_content_configs = {}  # 用于存储每个产线的详细报表配置
        # 结构: { db_table: { "csv": {...}, "pdf": {...} } }

        # 使用列表控件显示产线，支持拖动排序和复选框
        self.line_list = QListWidget()
        self.line_list.setMinimumHeight(150)
        self.line_list.setMaximumHeight(200)
        self.line_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.line_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)

        # 填充产线列表（带复选框）
        for friendly_name in self.line_mapping.keys():
            item = QListWidgetItem(friendly_name)  # 创建列表项
            item.setCheckState(Qt.CheckState.Checked)  # 默认选中
            self.line_list.addItem(item)

        line_layout.addWidget(self.line_list)

        # 选择/排序按钮
        select_btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(lambda: self.set_all_lines_checked(True))
        select_none_btn = QPushButton("全不选")
        select_none_btn.clicked.connect(lambda: self.set_all_lines_checked(False))
        select_btn_layout.addWidget(select_all_btn)
        select_btn_layout.addWidget(select_none_btn)

        # 上移/下移按钮
        move_up_btn = QPushButton("上移")
        move_up_btn.clicked.connect(self.move_line_item_up)
        move_down_btn = QPushButton("下移")
        move_down_btn.clicked.connect(self.move_line_item_down)
        select_btn_layout.addWidget(move_up_btn)
        select_btn_layout.addWidget(move_down_btn)
        select_btn_layout.addStretch()
        line_layout.addLayout(select_btn_layout)

        # 操作按钮布局
        action_buttons_layout = QHBoxLayout()
        action_buttons_layout.addStretch()

        # CSV编辑按钮
        csv_edit_btn = QPushButton("编辑选中产线的CSV")
        csv_edit_btn.clicked.connect(self.open_selected_line_csv_editor)
        action_buttons_layout.addWidget(csv_edit_btn)

        # PDF编辑按钮
        pdf_edit_btn = QPushButton("编辑选中产线的PDF")
        pdf_edit_btn.clicked.connect(self.open_selected_line_pdf_editor)
        action_buttons_layout.addWidget(pdf_edit_btn)

        # 预览按钮
        preview_btn = QPushButton("预览选中产线")
        preview_btn.clicked.connect(self.open_selected_line_preview)
        action_buttons_layout.addWidget(preview_btn)

        action_buttons_layout.addStretch()
        line_layout.addLayout(action_buttons_layout)

        line_group.setLayout(line_layout)
        main_layout.addWidget(line_group)
        
        # 3. 报表调度配置（合并为一个区域）
        schedule_group = QGroupBox("报表调度配置")
        schedule_layout = QGridLayout()
        schedule_layout.setSpacing(10)

        # 日报配置
        self.enable_daily = QCheckBox("启用日报")
        self.enable_daily.setChecked(True)
        schedule_layout.addWidget(self.enable_daily, 0, 0)

        daily_time_layout = QHBoxLayout()
        daily_time_layout.addWidget(QLabel("每天"))
        self.daily_hour = QSpinBox()
        self.daily_hour.setRange(0, 23)
        self.daily_hour.setValue(23)
        self.daily_hour.setMaximumWidth(60)
        daily_time_layout.addWidget(self.daily_hour)
        daily_time_layout.addWidget(QLabel(":"))
        self.daily_minute = QSpinBox()
        self.daily_minute.setRange(0, 59)
        self.daily_minute.setValue(59)
        self.daily_minute.setMaximumWidth(60)
        daily_time_layout.addWidget(self.daily_minute)
        daily_time_layout.addWidget(QLabel("生成"))
        daily_time_layout.addStretch()
        schedule_layout.addLayout(daily_time_layout, 0, 1)

        # 周报配置
        self.enable_weekly = QCheckBox("启用周报")
        self.enable_weekly.setChecked(True)
        schedule_layout.addWidget(self.enable_weekly, 1, 0)

        weekly_time_layout = QHBoxLayout()
        weekly_time_layout.addWidget(QLabel("每周日"))
        self.weekly_hour = QSpinBox()
        self.weekly_hour.setRange(0, 23)
        self.weekly_hour.setValue(23)
        self.weekly_hour.setMaximumWidth(60)
        weekly_time_layout.addWidget(self.weekly_hour)
        weekly_time_layout.addWidget(QLabel(":"))
        self.weekly_minute = QSpinBox()
        self.weekly_minute.setRange(0, 59)
        self.weekly_minute.setValue(59)
        self.weekly_minute.setMaximumWidth(60)
        weekly_time_layout.addWidget(self.weekly_minute)
        weekly_time_layout.addWidget(QLabel("生成"))
        weekly_time_layout.addStretch()
        schedule_layout.addLayout(weekly_time_layout, 1, 1)

        # 月报配置
        self.enable_monthly = QCheckBox("启用月报")
        self.enable_monthly.setChecked(True)
        schedule_layout.addWidget(self.enable_monthly, 2, 0)

        monthly_time_layout = QHBoxLayout()
        monthly_time_layout.addWidget(QLabel("每月最后一天"))
        self.monthly_hour = QSpinBox()
        self.monthly_hour.setRange(0, 23)
        self.monthly_hour.setValue(23)
        self.monthly_hour.setMaximumWidth(60)
        monthly_time_layout.addWidget(self.monthly_hour)
        monthly_time_layout.addWidget(QLabel(":"))
        self.monthly_minute = QSpinBox()
        self.monthly_minute.setRange(0, 59)
        self.monthly_minute.setValue(59)
        self.monthly_minute.setMaximumWidth(60)
        monthly_time_layout.addWidget(self.monthly_minute)
        monthly_time_layout.addWidget(QLabel("生成"))
        monthly_time_layout.addStretch()
        schedule_layout.addLayout(monthly_time_layout, 2, 1)

        # 年报配置
        self.enable_yearly = QCheckBox("启用年报")
        self.enable_yearly.setChecked(True)
        schedule_layout.addWidget(self.enable_yearly, 3, 0)

        yearly_time_layout = QHBoxLayout()
        yearly_time_layout.addWidget(QLabel("每年12月31日"))
        self.yearly_hour = QSpinBox()
        self.yearly_hour.setRange(0, 23)
        self.yearly_hour.setValue(23)
        self.yearly_hour.setMaximumWidth(60)
        yearly_time_layout.addWidget(self.yearly_hour)
        yearly_time_layout.addWidget(QLabel(":"))
        self.yearly_minute = QSpinBox()
        self.yearly_minute.setRange(0, 59)
        self.yearly_minute.setValue(59)
        self.yearly_minute.setMaximumWidth(60)
        yearly_time_layout.addWidget(self.yearly_minute)
        yearly_time_layout.addWidget(QLabel("生成"))
        yearly_time_layout.addStretch()
        schedule_layout.addLayout(yearly_time_layout, 3, 1)

        schedule_group.setLayout(schedule_layout)
        main_layout.addWidget(schedule_group)
        
        # 操作按钮（紧凑布局）
        button_group = QGroupBox("操作")
        button_layout = QGridLayout()
        button_layout.setSpacing(10)

        # 第一行：报表生成按钮
        generate_daily_btn = QPushButton("生成日报")
        generate_daily_btn.setMinimumWidth(100)
        generate_daily_btn.clicked.connect(self.open_generate_daily_report_dialog)
        button_layout.addWidget(generate_daily_btn, 0, 0)

        generate_weekly_btn = QPushButton("生成周报")
        generate_weekly_btn.setMinimumWidth(100)
        generate_weekly_btn.clicked.connect(self.open_generate_weekly_report_dialog)
        button_layout.addWidget(generate_weekly_btn, 0, 1)

        generate_monthly_btn = QPushButton("生成月报")
        generate_monthly_btn.setMinimumWidth(100)
        generate_monthly_btn.clicked.connect(self.open_generate_monthly_report_dialog)
        button_layout.addWidget(generate_monthly_btn, 0, 2)

        generate_yearly_btn = QPushButton("生成年报")
        generate_yearly_btn.setMinimumWidth(100)
        generate_yearly_btn.clicked.connect(self.open_generate_yearly_report_dialog)
        button_layout.addWidget(generate_yearly_btn, 0, 3)

        # 第二行：配置管理按钮
        test_conn_btn = QPushButton("测试连接")
        test_conn_btn.setMinimumWidth(100)
        test_conn_btn.clicked.connect(self.test_connection)
        button_layout.addWidget(test_conn_btn, 1, 0)

        save_btn = QPushButton("保存配置")
        save_btn.setMinimumWidth(100)
        save_btn.clicked.connect(self.save_config)
        button_layout.addWidget(save_btn, 1, 1)

        load_btn = QPushButton("加载配置")
        load_btn.setMinimumWidth(100)
        load_btn.clicked.connect(self.load_config)
        button_layout.addWidget(load_btn, 1, 2)

        reset_btn = QPushButton("重置默认")
        reset_btn.setMinimumWidth(100)
        reset_btn.clicked.connect(self.reset_config)
        button_layout.addWidget(reset_btn, 1, 3)

        button_group.setLayout(button_layout)
        main_layout.addWidget(button_group)

        # 退出按钮（单独一行）
        exit_layout = QHBoxLayout()
        exit_layout.addStretch()
        exit_btn = QPushButton("退出")
        exit_btn.setMinimumWidth(100)
        exit_btn.clicked.connect(self.close)
        exit_layout.addWidget(exit_btn)
        exit_layout.addStretch()
        main_layout.addLayout(exit_layout)

    def open_generate_daily_report_dialog(self):
        """打开日报表生成对话框"""
        # 获取当前排序的产线列表
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateDailyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_weekly_report_dialog(self):
        """打开周报表生成对话框"""
        # 获取当前排序的产线列表
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateWeeklyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_monthly_report_dialog(self):
        """打开月报表生成对话框"""
        # 获取当前排序的产线列表
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateMonthlyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def open_generate_yearly_report_dialog(self):
        """打开年报表生成对话框"""
        # 获取当前排序的产线列表
        sorted_lines = self.get_sorted_lines()
        dialog = GenerateYearlyReportDialog(self.line_mapping, self.api_server_config, self, sorted_lines)
        dialog.exec()

    def get_sorted_lines(self):
        """获取当前排序的产线友好名称列表"""
        sorted_lines = []
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            sorted_lines.append(item.text())
        return sorted_lines

    def set_all_lines_checked(self, checked: bool):
        """设置所有产线选中状态"""
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if checked:
                item.setCheckState(Qt.CheckState.Checked)
            else:
                item.setCheckState(Qt.CheckState.Unchecked)

    def move_line_item_up(self):
        """上移选中的产线"""
        current_row = self.line_list.currentRow()
        if current_row > 0:
            item = self.line_list.takeItem(current_row)
            self.line_list.insertItem(current_row - 1, item)
            self.line_list.setCurrentRow(current_row - 1)

    def move_line_item_down(self):
        """下移选中的产线"""
        current_row = self.line_list.currentRow()
        if current_row >= 0 and current_row < self.line_list.count() - 1:
            item = self.line_list.takeItem(current_row)
            self.line_list.insertItem(current_row + 1, item)
            self.line_list.setCurrentRow(current_row + 1)

    def get_selected_line_name(self):
        """获取当前选中的产线名称"""
        current_item = self.line_list.currentItem()
        if current_item:
            return current_item.text()
        return None

    def open_selected_line_csv_editor(self):
        """打开选中产线的CSV编辑器"""
        line_name = self.get_selected_line_name()
        if line_name:
            self.open_report_content_editor(line_name, "csv")
        else:
            QMessageBox.information(self, "提示", "请先选择一个产线")

    def open_selected_line_pdf_editor(self):
        """打开选中产线的PDF编辑器"""
        line_name = self.get_selected_line_name()
        if line_name:
            self.open_report_content_editor(line_name, "pdf")
        else:
            QMessageBox.information(self, "提示", "请先选择一个产线")

    def open_selected_line_preview(self):
        """打开选中产线的预览"""
        line_name = self.get_selected_line_name()
        if line_name:
            self.open_report_preview(line_name)
        else:
            QMessageBox.information(self, "提示", "请先选择一个产线")

    def test_connection(self):
        """测试与FastAPI后端服务的连接"""
        base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"
        results = []

        # 基础健康检查（必须通过的测试）
        basic_tests = [
            {
                "name": "服务健康检查",
                "url": f"{base_url}/health",
                "description": "检查FastAPI服务是否运行",
                "critical": True,
                "method": "GET"
            },
            {
                "name": "数据库状态",
                "url": f"{base_url}/api/db/status",
                "description": "检查TDengine数据库连接状态",
                "critical": True,
                "method": "GET"
            },
        ]

        # 功能性测试（可选的测试）
        functional_tests = [
            {
                "name": "配置信息",
                "url": f"{base_url}/api/config/info",
                "description": "检查配置文件是否正常加载",
                "critical": False,
                "method": "GET"
            },
            {
                "name": "数据表列表",
                "url": f"{base_url}/api/production/tables",
                "description": "检查是否能获取数据表列表",
                "critical": False,
                "method": "GET"
            },
            {
                "name": "系统信息",
                "url": f"{base_url}/api/system/server-info",
                "description": "检查系统信息API",
                "critical": False,
                "method": "GET"
            },
        ]

        # 添加第一个产线的详细测试
        if self.line_mapping:
            first_db_table = list(self.line_mapping.values())[0]
            functional_tests.extend([
                {
                    "name": "列元数据",
                    "url": f"{base_url}/api/production/columns?sub_table={first_db_table}",
                    "description": f"检查是否能获取列信息 ({first_db_table})",
                    "critical": False,
                    "method": "GET"
                },
                {
                    "name": "数据查询",
                    "url": f"{base_url}/api/production/data?sub_table={first_db_table}&limit=1",
                    "description": f"检查是否能查询数据 ({first_db_table})",
                    "critical": False,
                    "method": "GET"
                },
                {
                    "name": "报表导出API",
                    "url": f"{base_url}/api/reports/list",
                    "description": "检查报表服务是否可用",
                    "critical": False,
                    "method": "GET"
                }
            ])

        # 合并所有测试
        all_tests = basic_tests + functional_tests

        # 执行测试
        success_count = 0
        total_count = len(all_tests)
        test_details = []

        for idx, test in enumerate(all_tests, 1):
            test_name = test['name']
            test_url = test['url']
            description = test['description']
            critical = test['critical']

            # 添加测试开始标记
            results.append(f"\n[{idx}/{total_count}] 正在测试: {test_name}")
            results.append(f"  描述: {description}")
            results.append(f"  URL: {test_url}")

            try:
                import time
                start_time = time.time()

                response = requests.get(test_url, timeout=10)
                elapsed_time = (time.time() - start_time) * 1000  # 转换为毫秒

                if response.status_code == 200:
                    results.append(f"  状态: ✓ 成功 (状态码: {response.status_code}, 响应时间: {elapsed_time:.2f}ms)")
                    success_count += 1
                    test_details.append({
                        "name": test_name,
                        "status": "success",
                        "response_time": elapsed_time,
                        "critical": critical
                    })
                elif response.status_code == 404:
                    results.append(f"  状态: ⚠ 端点不存在或数据未找到 (状态码: 404)")
                    test_details.append({
                        "name": test_name,
                        "status": "warning",
                        "error": "404 Not Found",
                        "critical": critical
                    })
                elif response.status_code == 401:
                    results.append(f"  状态: ⚠ 需要认证 (状态码: 401)")
                    test_details.append({
                        "name": test_name,
                        "status": "warning",
                        "error": "401 Unauthorized",
                        "critical": critical
                    })
                else:
                    try:
                        error_detail = response.json().get('detail', response.text[:100])
                    except:
                        error_detail = response.text[:100]
                    results.append(f"  状态: ✗ 失败 (状态码: {response.status_code})")
                    results.append(f"  错误详情: {error_detail}")
                    test_details.append({
                        "name": test_name,
                        "status": "error",
                        "error": f"{response.status_code}: {error_detail}",
                        "critical": critical
                    })

            except requests.exceptions.ConnectionError as e:
                results.append(f"  状态: ✗ 连接失败")
                results.append(f"  错误: 服务未启动或地址错误")
                results.append(f"  详细信息: {str(e)}")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": "Connection failed",
                    "critical": critical
                })
                # 如果是关键测试失败，停止后续测试
                if critical:
                    results.append(f"\n⚠ 关键测试失败，停止后续测试")
                    break

            except requests.exceptions.Timeout:
                results.append(f"  状态: ✗ 连接超时 (超过10秒)")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": "Timeout",
                    "critical": critical
                })
                if critical:
                    results.append(f"\n⚠ 关键测试超时，停止后续测试")
                    break

            except requests.exceptions.RequestException as e:
                results.append(f"  状态: ✗ 请求异常")
                results.append(f"  错误: {str(e)}")
                test_details.append({
                    "name": test_name,
                    "status": "error",
                    "error": str(e),
                    "critical": critical
                })
                if critical:
                    results.append(f"\n⚠ 关键测试异常，停止后续测试")
                    break

        # 添加测试总结
        results.append("\n" + "="*60)
        results.append(f"测试完成: {success_count}/{total_count} 通过")

        # 计算平均响应时间（仅成功的测试）
        successful_tests = [t for t in test_details if t['status'] == 'success']
        if successful_tests:
            avg_response_time = sum(t['response_time'] for t in successful_tests) / len(successful_tests)
            results.append(f"平均响应时间: {avg_response_time:.2f}ms")

        # 显示结果对话框
        dialog = ConnectionTestDialog(results, success_count, total_count, test_details, self)
        dialog.exec()

    def open_report_preview(self, line_name):
        """打开报表预览对话框"""
        db_table = self.line_mapping[line_name]
        config = self.report_content_configs.get(db_table, self.get_default_report_content())

        # 使用产线映射创建预览对话框
        dialog = ReportPreviewDialog({line_name: db_table}, self.api_server_config, self)
        dialog.exec()

    def open_report_content_editor(self, line_name, format_type="csv"):
        """打开报表内容编辑器
        
        Args:
            line_name: 产线名称
            format_type: 格式类型，"csv" 或 "pdf"
        """
        db_table = self.line_mapping[line_name]
        
        # 确保产线配置结构存在
        if db_table not in self.report_content_configs:
            self.report_content_configs[db_table] = {
                "csv": self.get_default_report_content(),
                "pdf": self.get_default_report_content()
            }
        
        # 兼容旧配置格式（没有csv/pdf分离的）
        if "csv" not in self.report_content_configs[db_table] and "pdf" not in self.report_content_configs[db_table]:
            old_config = self.report_content_configs[db_table].copy()
            self.report_content_configs[db_table] = {
                "csv": old_config,
                "pdf": old_config.copy()
            }
        
        # 获取当前格式的配置
        current_config = self.report_content_configs[db_table].get(format_type, self.get_default_report_content())
        
        format_name = "CSV" if format_type == "csv" else "PDF"
        dialog = ReportContentEditorDialog(
            f"{line_name} ({format_name})",
            db_table,
            current_config,
            self.api_server_config,
            self
        )
        if dialog.exec():
            new_config = dialog.get_config()
            if new_config is not None:
                self.report_content_configs[db_table][format_type] = new_config
                # 自动保存配置到文件
                try:
                    self.save_config()
                except Exception as e:
                    QMessageBox.critical(self, "保存失败", f"配置更新成功，但保存到文件失败:\n{str(e)}\n\n配置文件路径: {self.config_file}")
                    return

    def get_default_report_content(self):
        """返回默认的报表内容配置"""
        return {
            "display_name": "",
            "include_summary": True,
            # multi-page
            "pages": [
                {
                    "name": "第1页",
                    "columns": ["voltage", "current", "temperature"],
                    "calculations": [],
                }
            ],
            # legacy single-page fields (keep for backward compatibility)
            "columns": ["voltage", "current", "temperature"],
            "calculations": [],
            "charts": [
                {"type": "line", "data": "voltage"},
                {"type": "bar", "data": "current"}
            ]
        }

    def add_output_dir(self):
        """手动添加输出目录"""
        from PyQt6.QtWidgets import QInputDialog

        dir_path, ok = QInputDialog.getText(
            self, "添加输出目录", "请输入报表输出目录路径:"
        )
        if ok and dir_path.strip():
            # 检查是否已存在
            existing_items = [self.output_dir_list.item(i).text()
                            for i in range(self.output_dir_list.count())]
            if dir_path.strip() not in existing_items:
                self.output_dir_list.addItem(dir_path.strip())
            else:
                QMessageBox.warning(self, "警告", "该目录已存在列表中！")

    def remove_output_dir(self):
        """删除选中的输出目录"""
        current_item = self.output_dir_list.currentItem()
        if current_item:
            # 确认删除
            reply = QMessageBox.question(
                self,
                "确认删除",
                f"确定要删除输出目录 '{current_item.text()}' 吗?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                # 检查是否是最后一个目录
                if self.output_dir_list.count() <= 1:
                    QMessageBox.warning(self, "警告", "至少需要保留一个输出目录！")
                    return

                # 删除选中的项
                row = self.output_dir_list.row(current_item)
                self.output_dir_list.takeItem(row)
        else:
            QMessageBox.information(self, "提示", "请先选择要删除的目录！")

    def browse_and_add_output_dir(self):
        """浏览并添加输出目录"""
        # 获取当前选中的目录作为起始路径
        current_item = self.output_dir_list.currentItem()
        start_path = current_item.text() if current_item else "reports"

        directory = QFileDialog.getExistingDirectory(
            self,
            "选择报表输出目录",
            start_path
        )
        if directory:
            # 检查是否已存在
            existing_items = [self.output_dir_list.item(i).text()
                            for i in range(self.output_dir_list.count())]
            if directory not in existing_items:
                self.output_dir_list.addItem(directory)
            else:
                QMessageBox.warning(self, "警告", "该目录已存在列表中！")

    def get_output_dirs(self):
        """获取所有输出目录列表"""
        dirs = []
        for i in range(self.output_dir_list.count()):
            dirs.append(self.output_dir_list.item(i).text())
        return dirs if dirs else ["reports"]  # 默认至少返回一个目录

    def set_output_dirs(self, dirs):
        """设置输出目录列表"""
        self.output_dir_list.clear()
        for dir_path in dirs:
            self.output_dir_list.addItem(dir_path)

    def get_selected_lines(self):
        """获取选中的产线列表（数据库表名）- 按列表顺序"""
        selected = []
        # 按列表中的顺序遍历
        for i in range(self.line_list.count()):
            item = self.line_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                friendly_name = item.text()
                db_table = self.line_mapping.get(friendly_name)
                if db_table:
                    selected.append(db_table)
                else:
                    logger.warning(f"产线 {friendly_name} 没有映射到数据库表名")
        return selected
    
    def save_config(self):
        """保存配置到JSON文件"""
        try:
            config = {
                "version": "1.0",
                "updated_at": datetime.now().isoformat(),
                "basic": {
                    "output_dirs": self.get_output_dirs(),  # 改为数组
                    "enable_csv": self.enable_csv.isChecked(),
                    "enable_pdf": self.enable_pdf.isChecked()
                },
                "production_lines": self.get_selected_lines(),
                "report_contents": self.report_content_configs,  # 详细报表内容
                "schedules": {
                    "daily": {
                        "enabled": self.enable_daily.isChecked(),
                        "hour": self.daily_hour.value(),
                        "minute": self.daily_minute.value()
                    },
                    "weekly": {
                        "enabled": self.enable_weekly.isChecked(),
                        "day_of_week": 6,  # 星期日
                        "hour": self.weekly_hour.value(),
                        "minute": self.weekly_minute.value()
                    },
                    "monthly": {
                        "enabled": self.enable_monthly.isChecked(),
                        "day": "last",  # 最后一天
                        "hour": self.monthly_hour.value(),
                        "minute": self.monthly_minute.value()
                    },
                    "yearly": {
                        "enabled": self.enable_yearly.isChecked(),
                        "month": 12,
                        "day": 31,
                        "hour": self.yearly_hour.value(),
                        "minute": self.yearly_minute.value()
                    }
                }
            }

            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)

            QMessageBox.information(self, "成功", f"配置已保存到: {self.config_file}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"保存配置失败: {str(e)}")
    
    def load_config(self):
        """从JSON文件加载配置"""
        if not self.config_file.exists():
            # 设置默认目录
            self.set_output_dirs(["reports"])
            return

        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            # 基本配置
            basic = config.get("basic", {})

            # 兼容旧格式：如果只有 output_dir (字符串)，转换为数组
            if "output_dir" in basic and "output_dirs" not in basic:
                output_dirs = [basic.get("output_dir", "reports")]
            elif "output_dirs" in basic:
                output_dirs = basic.get("output_dirs", ["reports"])
            else:
                output_dirs = ["reports"]

            self.set_output_dirs(output_dirs)
            self.enable_csv.setChecked(basic.get("enable_csv", basic.get("enable_excel", True)))
            self.enable_pdf.setChecked(basic.get("enable_pdf", True))

            # 产线选择（按照JSON配置的顺序重新排列）
            production_lines = config.get("production_lines", [])

            # 创建反向映射：数据库表名 -> 友好名称
            db_to_friendly = {v: k for k, v in self.line_mapping.items()}

            # 清空列表并按JSON配置的顺序重新添加
            self.line_list.clear()

            # 首先按JSON顺序添加已配置的产线
            for db_table in production_lines:
                friendly_name = db_to_friendly.get(db_table)
                if friendly_name:
                    item = QListWidgetItem(friendly_name)
                    item.setCheckState(Qt.CheckState.Checked)
                    self.line_list.addItem(item)

            # 然后添加未在配置中出现的产线（默认不选中）
            for friendly_name in self.line_mapping.keys():
                # 检查是否已经在列表中
                already_added = False
                for i in range(self.line_list.count()):
                    if self.line_list.item(i).text() == friendly_name:
                        already_added = True
                        break

                if not already_added:
                    item = QListWidgetItem(friendly_name)
                    item.setCheckState(Qt.CheckState.Unchecked)
                    self.line_list.addItem(item)

            # 详细报表内容
            self.report_content_configs = config.get("report_contents", {})

            # 调度配置
            schedules = config.get("schedules", {})

            daily = schedules.get("daily", {})
            self.enable_daily.setChecked(daily.get("enabled", True))
            self.daily_hour.setValue(daily.get("hour", 23))
            self.daily_minute.setValue(daily.get("minute", 59))

            weekly = schedules.get("weekly", {})
            self.enable_weekly.setChecked(weekly.get("enabled", True))
            self.weekly_hour.setValue(weekly.get("hour", 23))
            self.weekly_minute.setValue(weekly.get("minute", 59))

            monthly = schedules.get("monthly", {})
            self.enable_monthly.setChecked(monthly.get("enabled", True))
            self.monthly_hour.setValue(monthly.get("hour", 23))
            self.monthly_minute.setValue(monthly.get("minute", 59))

            yearly = schedules.get("yearly", {})
            self.enable_yearly.setChecked(yearly.get("enabled", True))
            self.yearly_hour.setValue(yearly.get("hour", 23))
            self.yearly_minute.setValue(yearly.get("minute", 59))

            QMessageBox.information(self, "成功", "配置已加载")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载配置失败: {str(e)}")
    
    def reset_config(self):
        """重置为默认配置"""
        reply = QMessageBox.question(
            self,
            "确认",
            "确定要重置为默认配置吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.set_output_dirs(["reports"])
            self.enable_csv.setChecked(True)
            self.enable_pdf.setChecked(True)

            # 重置所有产线为选中状态
            self.set_all_lines_checked(True)

            self.report_content_configs = {}  # 重置详细报表内容

            self.enable_daily.setChecked(True)
            self.daily_hour.setValue(23)
            self.daily_minute.setValue(59)

            self.enable_weekly.setChecked(True)
            self.weekly_hour.setValue(23)
            self.weekly_minute.setValue(59)

            self.enable_monthly.setChecked(True)
            self.monthly_hour.setValue(23)
            self.monthly_minute.setValue(59)

            self.enable_yearly.setChecked(True)
            self.yearly_hour.setValue(23)
            self.yearly_minute.setValue(59)

    def load_line_mapping_from_db_config(self):
        """从 db_query_config.json 加载产线映射配置

        优先使用 line_to_sub_table_mapping，如果映射不完整，
        则自动从 tables 数组中提取所有子表作为映射
        """
        default_mapping = {}

        if not self.db_query_config_file.exists():
            logger.warning(f"db_query_config.json 不存在，使用空映射")
            return default_mapping

        try:
            with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            # 1. 首先从 line_to_sub_table_mapping 读取映射（用户自定义的友好名称）
            raw_mapping = config.get("line_to_sub_table_mapping", {})

            # 过滤掉空值，只保留有效的映射
            mapping = {
                k: v for k, v in raw_mapping.items()
                if v and isinstance(v, str) and v.strip()
            }

            # 如果有被过滤的映射，记录日志
            if len(mapping) < len(raw_mapping):
                invalid = [k for k, v in raw_mapping.items() if not v or not isinstance(v, str) or not v.strip()]
                logger.warning(f"过滤了 {len(invalid)} 个无效的产线映射: {invalid}")

            # 2. 从 tables 数组中提取所有子表，确保没有遗漏
            tables = config.get("tables", [])
            for table in tables:
                sub_table = table.get("sub_table")
                if sub_table and sub_table not in mapping.values():
                    # 如果这个子表没有在映射中，添加一个默认映射
                    # 使用大写的子表名作为产线名称
                    default_line_name = sub_table.upper() + "#"
                    mapping[default_line_name] = sub_table
                    logger.info(f"自动添加产线映射: {default_line_name} -> {sub_table}")

            # 3. 从 merged_tables 数组中提取所有合并表，确保没有遗漏
            merged_tables = config.get("merged_tables", [])
            for merged_table in merged_tables:
                merged_name = merged_table.get("name")
                if merged_name and merged_name not in mapping.values():
                    # 如果这个合并表没有在映射中，添加一个默认映射
                    # 使用大写的表名作为产线名称
                    default_line_name = merged_name.upper() + "#"
                    mapping[default_line_name] = merged_name
                    logger.info(f"自动添加合并表映射: {default_line_name} -> {merged_name}")

            logger.info(f"从 db_query_config.json 加载了 {len(mapping)} 条产线映射")
            logger.debug(f"产线映射: {mapping}")
            return mapping

        except Exception as e:
            logger.error(f"加载产线映射失败: {e}")
            return default_mapping

    def load_api_server_config(self):
        """从 db_query_config.json 加载 API 服务器配置"""
        default_config = {"ip": "127.0.0.1", "port": 8000}

        if not self.db_query_config_file.exists():
            logger.warning(f"db_query_config.json 不存在，使用默认 API 配置")
            return default_config

        try:
            with open(self.db_query_config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            # 从 api_server 读取配置
            api_config = config.get("api_server", {})
            if not api_config:
                logger.warning("db_query_config.json 中没有找到 api_server 配置，使用默认值")
                return default_config

            # 0.0.0.0 是服务端绑定地址，客户端请求需改用可路由地址
            ip_value = str(api_config.get("ip", "")).strip()
            if ip_value in {"0.0.0.0", "::", "::0"}:
                api_config = dict(api_config)
                api_config["ip"] = "127.0.0.1"
                logger.info("API IP为绑定地址(0.0.0.0/::)，客户端改用127.0.0.1")

            logger.info(f"从 db_query_config.json 加载 API 配置: {api_config}")
            return api_config

        except Exception as e:
            logger.error(f"加载 API 服务器配置失败: {e}，使用默认配置")
            return default_config


def main():
    """程序入口"""
    app = QApplication(sys.argv)
    window = ReportConfigTool()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
