"""
连接测试对话框
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QGroupBox, QTextEdit, QDialogButtonBox, QPushButton
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont


class ConnectionTestDialog(QDialog):
    """连接测试结果对话框"""
    def __init__(self, results: list, success_count: int, total_count: int, test_details: list = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("连接测试结果")
        self.setGeometry(250, 250, 700, 600)
        self.test_details = test_details or []

        layout = QVBoxLayout(self)

        # 标题和状态
        if success_count == total_count:
            status_text = "✓ 所有测试通过"
            status_color = "green"
        elif success_count > 0:
            status_text = f"⚠ 部分测试通过 ({success_count}/{total_count})"
            status_color = "orange"
        else:
            status_text = "✗ 连接失败"
            status_color = "red"

        status_label = QLabel(status_text)
        status_label.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {status_color}; padding: 10px;")
        status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(status_label)

        # 统计信息
        if test_details:
            stats_group = QGroupBox("测试统计")
            stats_layout = QVBoxLayout()

            # 计算各类测试数量
            critical_tests = [t for t in test_details if t.get('critical', False)]
            functional_tests = [t for t in test_details if not t.get('critical', False)]
            successful_tests = [t for t in test_details if t['status'] == 'success']
            failed_tests = [t for t in test_details if t['status'] == 'error']
            warning_tests = [t for t in test_details if t['status'] == 'warning']

            # 计算平均响应时间
            response_times = [t['response_time'] for t in successful_tests if 'response_time' in t]
            avg_response_time = sum(response_times) / len(response_times) if response_times else 0

            stats_text = QLabel(
                f"总测试数: {total_count} | "
                f"成功: {len(successful_tests)} | "
                f"失败: {len(failed_tests)} | "
                f"警告: {len(warning_tests)}\n"
                f"关键测试: {len(critical_tests)} | "
                f"功能测试: {len(functional_tests)} | "
                f"平均响应时间: {avg_response_time:.2f}ms"
            )
            stats_text.setStyleSheet("font-size: 12px; padding: 5px;")
            stats_layout.addWidget(stats_text)

            stats_group.setLayout(stats_layout)
            layout.addWidget(stats_group)

        # 详细结果
        result_group = QGroupBox("测试详情")
        result_layout = QVBoxLayout()

        result_text = QTextEdit()
        result_text.setReadOnly(True)
        result_text.setPlainText("\n".join(results))
        result_text.setMinimumHeight(250)

        # 设置等宽字体以便更好地显示日志
        font = QFont("Consolas", 9)
        if not font.exactMatch():
            font = QFont("Courier New", 9)
        result_text.setFont(font)

        result_layout.addWidget(result_text)

        result_group.setLayout(result_layout)
        layout.addWidget(result_group)

        # 操作按钮
        button_layout = QVBoxLayout()

        copy_btn = QPushButton("复制测试结果")
        copy_btn.clicked.connect(self.copy_results)
        button_layout.addWidget(copy_btn)

        layout.addLayout(button_layout)

        # 帮助信息
        help_group = QGroupBox("故障排查提示")
        help_layout = QVBoxLayout()

        help_text = QLabel(
            "如果连接失败，请按以下步骤排查：\n"
            "1. 服务状态：确认FastAPI服务已启动 (python run_fastapi.py)\n"
            "2. 地址配置：检查服务地址是否正确 (默认: http://127.0.0.1:8000)\n"
            "3. 网络连接：确认防火墙未阻止连接，端口未被占用\n"
            "4. 数据库：检查TDengine数据库是否正常运行\n"
            "5. 权限：验证API认证配置是否正确\n"
            "6. 日志：查看服务端日志获取详细错误信息"
        )
        help_text.setWordWrap(True)
        help_text.setStyleSheet("padding: 5px;")
        help_layout.addWidget(help_text)

        help_group.setLayout(help_layout)
        layout.addWidget(help_group)

        # 关闭按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(self.accept)
        layout.addWidget(button_box)

        # 保存结果引用以便复制
        self.results_text = "\n".join(results)

    def copy_results(self):
        """复制测试结果到剪贴板"""
        from PyQt6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        clipboard.setText(self.results_text)

        # 显示提示
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(self, "成功", "测试结果已复制到剪贴板")
