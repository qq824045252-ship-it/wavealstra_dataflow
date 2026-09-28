"""
报表生成对话框
"""

import json
import requests
from pathlib import Path
from datetime import datetime
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel, QPushButton,
    QCheckBox, QGroupBox, QMessageBox, QDateTimeEdit
)
from PyQt6.QtCore import QDateTime, QTime, QDate


class GenerateReportDialog(QDialog):
    """报表生成对话框"""
    def __init__(self, line_mapping: dict, api_server_config=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("生成报表")
        self.setGeometry(200, 200, 500, 450)
        self.line_mapping = line_mapping
        self.task_id = None
        # API 服务器配置
        self.api_server_config = api_server_config or {"ip": "127.0.0.1", "port": 8000}
        self.api_base_url = f"http://{self.api_server_config['ip']}:{self.api_server_config['port']}"

        # 加载报表配置以获取输出目录
        self.output_dirs = self._load_output_dirs()
        
        layout = QVBoxLayout(self)
        
        # 产线选择
        line_group = QGroupBox("选择产线")
        line_layout = QVBoxLayout()
        
        self.line_checkboxes = {}
        for friendly_name, db_table in self.line_mapping.items():
            checkbox = QCheckBox(friendly_name)
            checkbox.setChecked(True)
            self.line_checkboxes[friendly_name] = checkbox
            line_layout.addWidget(checkbox)
        
        # 全选/全不选按钮
        select_btn_layout = QHBoxLayout()
        select_all_btn = QPushButton("全选")
        select_all_btn.clicked.connect(lambda: self.set_all_checked(True))
        select_none_btn = QPushButton("全不选")
        select_none_btn.clicked.connect(lambda: self.set_all_checked(False))
        select_btn_layout.addWidget(select_all_btn)
        select_btn_layout.addWidget(select_none_btn)
        select_btn_layout.addStretch()
        line_layout.addLayout(select_btn_layout)
        
        line_group.setLayout(line_layout)
        layout.addWidget(line_group)
        
        # 时间范围
        time_group = QGroupBox("时间范围")
        time_layout = QFormLayout()
        
        self.start_time = QDateTimeEdit()
        self.start_time.setCalendarPopup(True)
        self.start_time.setDateTime(QDateTime.currentDateTime().addDays(-1))
        self.start_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        time_layout.addRow("开始时间:", self.start_time)
        
        self.end_time = QDateTimeEdit()
        self.end_time.setCalendarPopup(True)
        self.end_time.setDateTime(QDateTime.currentDateTime())
        self.end_time.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        time_layout.addRow("结束时间:", self.end_time)
        
        # 快捷时间选择
        quick_btn_layout = QHBoxLayout()
        today_btn = QPushButton("今天")
        today_btn.clicked.connect(self.set_today)
        yesterday_btn = QPushButton("昨天")
        yesterday_btn.clicked.connect(self.set_yesterday)
        this_week_btn = QPushButton("本周")
        this_week_btn.clicked.connect(self.set_this_week)
        this_month_btn = QPushButton("本月")
        this_month_btn.clicked.connect(self.set_this_month)
        quick_btn_layout.addWidget(today_btn)
        quick_btn_layout.addWidget(yesterday_btn)
        quick_btn_layout.addWidget(this_week_btn)
        quick_btn_layout.addWidget(this_month_btn)
        time_layout.addRow("快捷选择:", quick_btn_layout)
        
        time_group.setLayout(time_layout)
        layout.addWidget(time_group)
        
        # 导出格式
        format_group = QGroupBox("导出格式")
        format_layout = QHBoxLayout()
        
        self.format_csv = QCheckBox("CSV")
        self.format_csv.setChecked(True)
        self.format_pdf = QCheckBox("PDF")
        self.format_pdf.setChecked(False)
        format_layout.addWidget(self.format_csv)
        format_layout.addWidget(self.format_pdf)
        format_layout.addStretch()
        
        format_group.setLayout(format_layout)
        layout.addWidget(format_group)
        
        # 状态显示
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.status_label)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self.generate_btn = QPushButton("生成报表")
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
        for checkbox in self.line_checkboxes.values():
            checkbox.setChecked(checked)
    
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
        # 获取本周一
        days_to_monday = today.dayOfWeek() - 1
        monday = today.addDays(-days_to_monday)
        self.start_time.setDateTime(QDateTime(monday, QTime(0, 0, 0)))
        self.end_time.setDateTime(QDateTime.currentDateTime())
    
    def set_this_month(self):
        """设置为本月"""
        today = QDate.currentDate()
        first_day = QDate(today.year(), today.month(), 1)
        self.start_time.setDateTime(QDateTime(first_day, QTime(0, 0, 0)))
        self.end_time.setDateTime(QDateTime.currentDateTime())

    def _load_output_dirs(self) -> list:
        """从配置文件加载输出目录列表"""
        # 获取配置文件路径
        script_dir = Path(__file__).parent.parent.parent
        config_file = script_dir / "report_config.json"

        default_dirs = [Path("reports")]

        if not config_file.exists():
            return default_dirs

        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)

            basic = config.get("basic", {})

            # 兼容新旧格式
            if "output_dirs" in basic:
                dirs = basic["output_dirs"]
                if isinstance(dirs, list) and dirs:
                    result_dirs = []
                    for dir_path in dirs:
                        if isinstance(dir_path, str) and dir_path.strip():
                            path = Path(dir_path)
                            if not path.is_absolute():
                                path = script_dir / dir_path
                            result_dirs.append(path)
                    return result_dirs if result_dirs else default_dirs
            elif "output_dir" in basic:
                dir_path = basic["output_dir"]
                if isinstance(dir_path, str) and dir_path.strip():
                    path = Path(dir_path)
                    if not path.is_absolute():
                        path = script_dir / dir_path
                    return [path]

            return default_dirs

        except Exception as e:
            print(f"加载输出目录配置失败: {e}")
            return default_dirs

    def _save_file_to_all_dirs(self, source_file: Path, subdir: str = "temp") -> list:
        """
        将文件保存到所有配置的输出目录

        Args:
            source_file: 源文件路径（可以是临时文件）
            subdir: 子目录名 (temp, daily, weekly, etc.)

        Returns:
            成功保存的文件路径列表
        """
        saved_files = []

        for output_dir in self.output_dirs:
            target_dir = output_dir / subdir
            target_dir.mkdir(parents=True, exist_ok=True)
            target_file = target_dir / source_file.name

            try:
                import shutil
                shutil.copy2(source_file, target_file)
                saved_files.append(str(target_file))
                print(f"文件已复制到: {target_file}")
            except Exception as e:
                print(f"复制文件到 {target_file} 失败: {e}")

        return saved_files

    def _save_file_to_all_dirs_with_filename(self, source_file: Path, subdir: str, filename: str) -> list:
        """
        将文件保存到所有配置的输出目录，使用指定的文件名

        Args:
            source_file: 源文件路径（可以是临时文件）
            subdir: 子目录名 (temp, daily, weekly, etc.)
            filename: 目标文件名

        Returns:
            成功保存的文件路径列表
        """
        saved_files = []

        for output_dir in self.output_dirs:
            target_dir = output_dir / subdir
            target_dir.mkdir(parents=True, exist_ok=True)
            target_file = target_dir / filename

            try:
                import shutil
                shutil.copy2(source_file, target_file)
                saved_files.append(str(target_file))
                print(f"文件已复制到: {target_file}")
            except Exception as e:
                print(f"复制文件到 {target_file} 失败: {e}")

        return saved_files

    def get_selected_tables(self) -> list:
        """获取选中的产线（数据库表名）"""
        selected = []
        missing_mappings = []
        for friendly_name, checkbox in self.line_checkboxes.items():
            if checkbox.isChecked():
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
    
    def generate_report(self):
        """生成报表"""
        from PyQt6.QtWidgets import QApplication
        
        # 检查选择
        selected_tables = self.get_selected_tables()
        if not selected_tables:
            QMessageBox.warning(self, "提示", "请至少选择一个产线")
            return
        
        if not self.format_csv.isChecked() and not self.format_pdf.isChecked():
            QMessageBox.warning(self, "提示", "请至少选择一种导出格式")
            return
        
        # 获取时间范围
        start_time = self.start_time.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
        end_time = self.end_time.dateTime().toString("yyyy-MM-ddTHH:mm:ss")
        
        # 调试信息：显示选中的产线映射
        selected_friendly_names = [name for name, cb in self.line_checkboxes.items() if cb.isChecked()]
        debug_info = "选中的产线：\n" + "\n".join([
            f"{name} -> {self.line_mapping.get(name, '(未映射)')}" 
            for name in selected_friendly_names
        ])
        print(debug_info)  # 输出到控制台

        base_url = self.api_base_url

        self.generate_btn.setEnabled(False)
        self.status_label.setText("正在生成报表...")
        self.status_label.setStyleSheet("color: blue;")
        
        # 处理刷新界面
        QApplication.processEvents()
        
        try:
            success_files = []
            
            # 生成 CSV
            if self.format_csv.isChecked():
                self.status_label.setText("正在生成 CSV 报表...")
                QApplication.processEvents()
                
                response = requests.post(
                    f"{base_url}/api/reports/export",
                    json={
                        "sub_tables": selected_tables,
                        "start_time": start_time,
                        "end_time": end_time,
                        "format": "csv",
                        "async_mode": False
                    },
                    timeout=120,
                    stream=True
                )
                
                if response.status_code == 200:
                    # 从响应头获取文件名（CSV返回的是ZIP压缩包）
                    content_disposition = response.headers.get('content-disposition', '')
                    filename = None

                    if 'filename=' in content_disposition:
                        # 提取filename参数
                        filename_part = content_disposition.split('filename=')[-1].strip()
                        # 去除可能的引号
                        filename_part = filename_part.strip('"\' ')

                        # 尝试多种解码方式
                        try:
                            from urllib.parse import unquote
                            # 先尝试URL解码
                            filename = unquote(filename_part)

                            # 如果包含UTF-8编码 (RFC 5987)
                            if "UTF-8''" in filename_part:
                                encoding, filename = filename_part.split("''", 1)
                                from urllib.parse import unquote
                                filename = unquote(filename)

                        except Exception as decode_error:
                            print(f"文件名解码失败: {decode_error}, 使用原始文件名")
                            filename = filename_part

                    # 如果仍然没有有效的文件名，使用默认名称
                    if not filename:
                        filename = f"production_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"

                    print(f"解析的文件名: {filename}")

                    # 先保存到临时文件
                    import tempfile
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp_file:
                        for chunk in response.iter_content(chunk_size=8192):
                            tmp_file.write(chunk)
                        temp_path = Path(tmp_file.name)

                    # 复制到所有配置的输出目录，使用正确的文件名
                    saved_paths = self._save_file_to_all_dirs_with_filename(temp_path, "temp", filename)
                    success_files.extend(saved_paths)

                    # 删除临时文件
                    try:
                        temp_path.unlink()
                    except:
                        pass
                else:
                    raise Exception(f"CSV生成失败: {response.status_code} - {response.text}")
            
            # 生成 PDF
            if self.format_pdf.isChecked():
                self.status_label.setText("正在生成 PDF 报表...")
                QApplication.processEvents()

                print(f"PDF请求参数: sub_tables={selected_tables}, start={start_time}, end={end_time}")

                response = requests.post(
                    f"{base_url}/api/reports/export",
                    json={
                        "sub_tables": selected_tables,
                        "start_time": start_time,
                        "end_time": end_time,
                        "format": "pdf",
                        "async_mode": False
                    },
                    timeout=600  # 增加超时时间到10分钟
                )

                if response.status_code == 200:
                    # 后端返回FileResponse，需要保存文件内容
                    # 从响应头获取文件名
                    content_disposition = response.headers.get('content-disposition', '')
                    filename = None

                    if 'filename=' in content_disposition:
                        # 提取filename参数
                        filename_part = content_disposition.split('filename=')[-1].strip()
                        # 去除可能的引号
                        filename_part = filename_part.strip('"\' ')

                        # 尝试多种解码方式
                        try:
                            from urllib.parse import unquote
                            # 先尝试URL解码
                            filename = unquote(filename_part)

                            # 如果包含UTF-8编码 (RFC 5987)
                            if "UTF-8''" in filename_part:
                                encoding, filename = filename_part.split("''", 1)
                                from urllib.parse import unquote
                                filename = unquote(filename)

                        except Exception as decode_error:
                            print(f"文件名解码失败: {decode_error}, 使用原始文件名")
                            filename = filename_part

                    # 如果仍然没有有效的文件名，使用默认名称
                    if not filename:
                        filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

                    print(f"解析的PDF文件名: {filename}")

                    # 先保存到临时文件
                    import tempfile
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_file:
                        tmp_file.write(response.content)
                        temp_path = Path(tmp_file.name)

                    print(f"PDF生成成功 (大小: {temp_path.stat().st_size} 字节)")

                    # 复制到所有配置的输出目录，使用正确的文件名
                    saved_paths = self._save_file_to_all_dirs_with_filename(temp_path, "temp", filename)
                    success_files.extend(saved_paths)

                    # 删除临时文件
                    try:
                        temp_path.unlink()
                    except:
                        pass
                else:
                    error_detail = response.text
                    print(f"PDF生成失败: {response.status_code} - {error_detail}")
                    # 尝试解析JSON错误信息
                    try:
                        error_json = response.json()
                        if 'detail' in error_json:
                            error_detail = error_json['detail']
                    except:
                        pass
                    raise Exception(f"PDF生成失败 (HTTP {response.status_code}):\n{error_detail}")
            
            # 成功
            self.status_label.setText("✓ 报表生成成功")
            self.status_label.setStyleSheet("color: green;")

            # 显示生成的文件（只显示第一个目录的文件，避免列表过长）
            if success_files:
                # 按目录分组显示
                files_by_dir = {}
                for file_path in success_files:
                    file_path_obj = Path(file_path)
                    parent_dir = file_path_obj.parent
                    if parent_dir not in files_by_dir:
                        files_by_dir[parent_dir] = []
                    files_by_dir[parent_dir].append(file_path_obj.name)

                # 构建显示消息
                msg_parts = []
                msg_parts.append(f"报表已生成到 {len(files_by_dir)} 个目录:\n")

                for idx, (dir_path, files) in enumerate(files_by_dir.items(), 1):
                    msg_parts.append(f"\n目录 {idx}: {dir_path}")
                    for file in files:
                        msg_parts.append(f"  - {file}")

                msg = "\n".join(msg_parts)
                msg += "\n\n是否打开第一个报表目录?"

                reply = QMessageBox.question(
                    self, "生成成功", msg,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )

                if reply == QMessageBox.StandardButton.Yes:
                    import os
                    # 打开第一个配置的输出目录的temp子目录
                    first_dir = self.output_dirs[0] / "temp"
                    if first_dir.exists():
                        os.startfile(str(first_dir.absolute()))
                    else:
                        QMessageBox.warning(self, "警告", f"目录不存在: {first_dir}")
            else:
                QMessageBox.information(self, "完成", "报表生成完成，但没有文件被保存")
        
        except requests.exceptions.ConnectionError:
            self.status_label.setText("✗ 连接失败")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", "无法连接到 FastAPI 服务\n请确保 run_fastapi.py 已启动")
        
        except requests.exceptions.Timeout:
            self.status_label.setText("✗ 请求超时")
            self.status_label.setStyleSheet("color: red;")
            QMessageBox.critical(self, "错误", "报表生成超时，请尝试减少数据范围")
        
        except Exception as e:
            self.status_label.setText("✗ 生成失败")
            self.status_label.setStyleSheet("color: red;")
            error_msg = f"报表生成失败:\n{str(e)}\n\n调试信息:\n"
            error_msg += f"选中产线: {', '.join(selected_friendly_names)}\n"
            error_msg += f"数据库表名: {', '.join(selected_tables)}\n"
            error_msg += f"时间范围: {start_time} 至 {end_time}"
            QMessageBox.critical(self, "错误", error_msg)
        
        finally:
            self.generate_btn.setEnabled(True)
