"""数据库表合并功能对话框

支持将两个子表的数据合并到一个新子表。
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
    QGroupBox, QLineEdit, QComboBox, QPushButton, QLabel,
    QMessageBox, QProgressBar, QCheckBox, QTextEdit,
    QRadioButton, QButtonGroup
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont
import taos
from modbus_collector.utils import validate_sql_identifier


class TableMergeWorker(QThread):
    """表合并工作线程"""
    progress = pyqtSignal(str)  # 进度信息
    finished = pyqtSignal(bool, str)  # 完成信号 (成功, 消息)
    error = pyqtSignal(str)  # 错误信息

    def __init__(self, db_config, source_table1, source_table2, target_table,
                 merge_mode='append', time_range=None):
        super().__init__()
        self.db_config = db_config
        self.source_table1 = source_table1
        self.source_table2 = source_table2
        self.target_table = target_table
        self.merge_mode = merge_mode  # 'append' 或 'merge'
        self.time_range = time_range  # (start_time, end_time) 或 None

    def run(self):
        """执行合并操作"""
        conn = None
        try:
            source_table1 = validate_sql_identifier(self.source_table1)
            source_table2 = validate_sql_identifier(self.source_table2)
            target_table = validate_sql_identifier(self.target_table)
            # 连接数据库
            self.progress.emit(f"正在连接数据库 {self.db_config['ip']}:{self.db_config['port']}...")
            try:
                from taos.connection import TaosConnection
                conn = TaosConnection(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            except ImportError:
                conn = taos.connect(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            cursor = conn.cursor()

            # 检查源表是否存在
            self.progress.emit("检查源表...")
            cursor.execute(f"SHOW TABLES LIKE '{source_table1}'")
            if not cursor.fetchall():
                raise ValueError(f"源表 {self.source_table1} 不存在")

            cursor.execute(f"SHOW TABLES LIKE '{source_table2}'")
            if not cursor.fetchall():
                raise ValueError(f"源表 {self.source_table2} 不存在")

            # 获取源表的超级表名称（不是完整的CREATE语句）
            self.progress.emit("获取源表结构...")
            cursor.execute(f"SELECT STABLE_NAME FROM INFORMATION_SCHEMA.INS_TABLES WHERE TABLE_NAME='{source_table1}'")
            result1 = cursor.fetchone()
            stable1 = result1[0] if result1 else None

            cursor.execute(f"SELECT STABLE_NAME FROM INFORMATION_SCHEMA.INS_TABLES WHERE TABLE_NAME='{source_table2}'")
            result2 = cursor.fetchone()
            stable2 = result2[0] if result2 else None

            if stable1:
                self.progress.emit(f"源表1使用超级表: {stable1}")
            if stable2:
                self.progress.emit(f"源表2使用超级表: {stable2}")

            # 检查两个源表是否使用相同的超级表
            cross_stable_merge = False
            common_col_list = None
            if stable1 and stable2 and stable1 != stable2:
                stable1 = validate_sql_identifier(stable1)
                stable2 = validate_sql_identifier(stable2)
                # 比较数据列结构（排除TAG列）
                cursor.execute(f"DESCRIBE {stable1}")
                cols1 = [(row[0], str(row[1]).upper()) for row in cursor.fetchall()
                          if not (len(row) > 3 and row[3] and str(row[3]) == "TAG")]
                cursor.execute(f"DESCRIBE {stable2}")
                cols2 = [(row[0], str(row[1]).upper()) for row in cursor.fetchall()
                          if not (len(row) > 3 and row[3] and str(row[3]) == "TAG")]

                cross_stable_merge = True
                if cols1 == cols2:
                    self.progress.emit(f"⚠️ 源表使用不同超级表，但列结构完全兼容（{len(cols1)}列），继续合并...")
                else:
                    # 取公共列（按源表1的顺序保留）
                    cols2_dict = {c[0]: c[1] for c in cols2}
                    common_cols = [(name, typ) for name, typ in cols1
                                   if name in cols2_dict and cols2_dict[name] == typ]
                    if not common_cols or common_cols[0][0] != 'ts':
                        error_msg = (
                            f"❌ 无法合并：源表列结构没有兼容的公共列！\n\n"
                            f"源表1: {self.source_table1} → {stable1} ({len(cols1)}列)\n"
                            f"源表2: {self.source_table2} → {stable2} ({len(cols2)}列)"
                        )
                        self.progress.emit(error_msg)
                        self.error.emit(error_msg)
                        return
                    common_col_list = ", ".join(f"`{c[0]}`" for c in common_cols)
                    only1 = {c[0] for c in cols1} - {c[0] for c in common_cols}
                    only2 = {c[0] for c in cols2} - {c[0] for c in common_cols}
                    self.progress.emit(
                        f"⚠️ 源表使用不同超级表且列结构不同，将使用 {len(common_cols)} 个公共列合并"
                    )
                    if only1:
                        self.progress.emit(f"   仅源表1有的列（将忽略）: {', '.join(sorted(only1))}")
                    if only2:
                        self.progress.emit(f"   仅源表2有的列（将忽略）: {', '.join(sorted(only2))}")

            # 创建目标表（使用第一个源表的超级表）
            use_stable = stable1 or stable2
            if use_stable:
                use_stable = validate_sql_identifier(use_stable)
                self.progress.emit(f"创建目标表 {self.target_table}...")
                # 获取超级表的TAG定义
                cursor.execute(f"DESCRIBE {use_stable}")
                tags_info = cursor.fetchall()

                # 提取TAG名称和类型
                tag_names = []
                tag_values = []
                for row in tags_info:
                    col_name = row[0]
                    col_type = row[1]
                    col_note = row[3] if len(row) > 3 else ""
                    if col_note == 'TAG':
                        tag_names.append(col_name)
                        # 根据类型生成默认值
                        if 'NCHAR' in col_type.upper() or 'CHAR' in col_type.upper() or 'VARCHAR' in col_type.upper():
                            tag_values.append("'merged'")
                        elif 'INT' in col_type.upper():
                            tag_values.append("0")
                        elif 'FLOAT' in col_type.upper() or 'DOUBLE' in col_type.upper():
                            tag_values.append("0.0")
                        elif 'BOOL' in col_type.upper():
                            tag_values.append("0")
                        else:
                            tag_values.append("'merged'")

                tags_str = ', '.join(tag_values)
                create_sql = f"CREATE TABLE IF NOT EXISTS {target_table} USING {use_stable} TAGS ({tags_str})"
                self.progress.emit(f"执行: {create_sql}")
                cursor.execute(create_sql)

            # 统计源表数据量
            self.progress.emit("统计源表数据...")
            if self.time_range:
                start_ts, end_ts = self.time_range
                cursor.execute(f"SELECT COUNT(*) FROM {source_table1} WHERE ts >= {start_ts} AND ts <= {end_ts}")
                count1 = cursor.fetchone()[0]
                cursor.execute(f"SELECT COUNT(*) FROM {source_table2} WHERE ts >= {start_ts} AND ts <= {end_ts}")
                count2 = cursor.fetchone()[0]
            else:
                cursor.execute(f"SELECT COUNT(*) FROM {source_table1}")
                count1 = cursor.fetchone()[0]
                cursor.execute(f"SELECT COUNT(*) FROM {source_table2}")
                count2 = cursor.fetchone()[0]

            total_count = count1 + count2
            self.progress.emit(f"源表1数据量: {count1} 条，源表2数据量: {count2} 条，总计: {total_count} 条")

            # 复制数据
            self.progress.emit("开始复制数据...")

            # 根据时间范围构建SQL
            time_filter = ""
            if self.time_range:
                start_ts, end_ts = self.time_range
                time_filter = f" WHERE ts >= {start_ts} AND ts <= {end_ts}"

            # 跨超级表合并时，构建显式列名列表
            col_select = "*"
            col_insert = ""
            if cross_stable_merge:
                if common_col_list:
                    # 列结构不同，使用公共列
                    col_select = common_col_list
                    col_insert = f" ({common_col_list})"
                else:
                    # 列结构相同，获取完整列名列表
                    cursor.execute(f"DESCRIBE {use_stable}")
                    data_cols = [row[0] for row in cursor.fetchall()
                                 if not (len(row) > 3 and row[3] and str(row[3]) == "TAG")]
                    col_list = ", ".join(f"`{c}`" for c in data_cols)
                    col_select = col_list
                    col_insert = f" ({col_list})"

            # 复制第一个表的数据
            if self.merge_mode == 'append':
                # 追加模式：直接插入
                sql1 = f"INSERT INTO {target_table}{col_insert} SELECT {col_select} FROM {source_table1}{time_filter}"
                self.progress.emit(f"复制表1数据 ({count1} 条)...")
                cursor.execute(sql1)
                affected1 = cursor.rowcount
                conn.commit()

                # 复制第二个表的数据
                sql2 = f"INSERT INTO {target_table}{col_insert} SELECT {col_select} FROM {source_table2}{time_filter}"
                self.progress.emit(f"复制表2数据 ({count2} 条)...")
                cursor.execute(sql2)
                affected2 = cursor.rowcount
                conn.commit()

                self.progress.emit(f"已复制 {affected1 + affected2} 条数据到目标表")

            else:  # merge mode
                # 合并模式：按时间戳排序后插入
                sql1 = f"INSERT INTO {target_table}{col_insert} SELECT {col_select} FROM {source_table1}{time_filter} ORDER BY ts"
                self.progress.emit(f"复制表1数据 ({count1} 条)...")
                cursor.execute(sql1)
                affected1 = cursor.rowcount
                conn.commit()

                sql2 = f"INSERT INTO {target_table}{col_insert} SELECT {col_select} FROM {source_table2}{time_filter} ORDER BY ts"
                self.progress.emit(f"复制表2数据 ({count2} 条)...")
                cursor.execute(sql2)
                affected2 = cursor.rowcount
                conn.commit()

                self.progress.emit(f"已合并 {affected1 + affected2} 条数据到目标表")

            # 验证结果
            self.progress.emit("验证合并结果...")
            cursor.execute(f"SELECT COUNT(*) FROM {target_table}")
            final_count = cursor.fetchone()[0]

            cursor.close()
            conn.close()

            success_msg = (
                f"✅ 表合并完成！\n\n"
                f"源表1: {self.source_table1} ({count1} 条)\n"
                f"源表2: {self.source_table2} ({count2} 条)\n"
                f"目标表: {self.target_table} ({final_count} 条)\n\n"
                f"合并模式: {'追加' if self.merge_mode == 'append' else '时间排序'}"
            )
            self.finished.emit(True, success_msg)

        except Exception as e:
            if conn:
                try:
                    conn.close()
                except Exception as close_error:
                    print(f"Table merge connection cleanup failed: {close_error}")
            error_msg = f"合并失败: {str(e)}"
            self.error.emit(error_msg)
            self.finished.emit(False, error_msg)


class TableMergeDialog(QDialog):
    """表合并对话框"""

    def __init__(self, db_config, parent=None):
        super().__init__(parent)
        self.db_config = db_config
        self.setWindowTitle("数据库表合并工具")
        self.setModal(True)
        self.setMinimumWidth(700)
        self.init_ui()
        self.load_table_list()

    def init_ui(self):
        layout = QVBoxLayout(self)

        # 数据库连接信息
        db_info_group = QGroupBox("数据库连接")
        db_info_layout = QFormLayout()
        db_info_label = QLabel(f"{self.db_config['ip']}:{self.db_config['port']} / {self.db_config['database']}")
        db_info_label.setStyleSheet("font-weight: bold; color: #2196F3;")
        db_info_layout.addRow("当前连接:", db_info_label)
        db_info_group.setLayout(db_info_layout)
        layout.addWidget(db_info_group)

        # 源表选择
        source_group = QGroupBox("源表选择")
        source_layout = QFormLayout()

        self.source_table1_combo = QComboBox()
        self.source_table1_combo.setMinimumWidth(400)
        self.source_table1_combo.currentIndexChanged.connect(self.on_table1_changed)
        source_layout.addRow("源表 1*:", self.source_table1_combo)

        self.source_table2_combo = QComboBox()
        self.source_table2_combo.setMinimumWidth(400)
        self.source_table2_combo.currentIndexChanged.connect(self.on_table2_changed)
        source_layout.addRow("源表 2*:", self.source_table2_combo)

        # 表信息显示
        self.table1_info_label = QLabel("未选择")
        self.table1_info_label.setStyleSheet("color: #666; font-size: 11px;")
        source_layout.addRow("", self.table1_info_label)

        self.table2_info_label = QLabel("未选择")
        self.table2_info_label.setStyleSheet("color: #666; font-size: 11px;")
        source_layout.addRow("", self.table2_info_label)

        source_group.setLayout(source_layout)
        layout.addWidget(source_group)

        # 目标表配置
        target_group = QGroupBox("目标表配置")
        target_layout = QFormLayout()

        self.target_table_input = QLineEdit()
        self.target_table_input.setPlaceholderText("例如：merged_device_data")
        target_layout.addRow("目标表名*:", self.target_table_input)

        # 合并模式选择
        self.merge_mode_group = QButtonGroup(self)
        append_radio = QRadioButton("追加模式（保留所有数据，包括重复时间戳）")
        merge_radio = QRadioButton("合并模式（按时间戳排序，保留所有数据）")
        append_radio.setChecked(True)
        self.merge_mode_group.addButton(append_radio, 0)
        self.merge_mode_group.addButton(merge_radio, 1)
        target_layout.addRow("", append_radio)
        target_layout.addRow("", merge_radio)

        target_group.setLayout(target_layout)
        layout.addWidget(target_group)

        # 时间范围过滤（可选）
        time_group = QGroupBox("时间范围过滤（可选）")
        time_layout = QHBoxLayout()

        self.enable_time_filter = QCheckBox("启用时间范围过滤")
        self.enable_time_filter.toggled.connect(self.on_time_filter_toggled)
        time_layout.addWidget(self.enable_time_filter)

        self.start_time_input = QLineEdit()
        self.start_time_input.setPlaceholderText("开始时间戳 (毫秒)")
        self.start_time_input.setEnabled(False)
        time_layout.addWidget(QLabel("开始:"))
        time_layout.addWidget(self.start_time_input)

        self.end_time_input = QLineEdit()
        self.end_time_input.setPlaceholderText("结束时间戳 (毫秒)")
        self.end_time_input.setEnabled(False)
        time_layout.addWidget(QLabel("结束:"))
        time_layout.addWidget(self.end_time_input)

        time_layout.addStretch()
        time_group.setLayout(time_layout)
        layout.addWidget(time_group)

        # 进度和日志
        progress_group = QGroupBox("执行进度")
        progress_layout = QVBoxLayout()

        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setMaximum(0)  # 不确定进度
        progress_layout.addWidget(self.progress_bar)

        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(150)
        self.log_text.setFont(QFont("Consolas", 9))
        progress_layout.addWidget(self.log_text)

        progress_group.setLayout(progress_layout)
        layout.addWidget(progress_group)

        # 说明
        hint_label = QLabel(
            "💡 使用说明：\n"
            "• 选择两个源表，将其数据合并到一个新表\n"
            "• 支持不同超级表的源表合并（使用公共列）\n"
            "• 追加模式：保留所有数据，包括重复的时间戳\n"
            "• 合并模式：按时间戳排序，同样保留所有数据\n"
            "• 目标表必须是新表，如果已存在会报错\n"
            "• 可以指定时间范围来限制合并的数据"
        )
        hint_label.setStyleSheet("color: #666; font-size: 11px; padding: 5px; background-color: #f0f8ff; border-radius: 4px;")
        hint_label.setWordWrap(True)
        layout.addWidget(hint_label)

        # 按钮
        btn_layout = QHBoxLayout()
        self.merge_btn = QPushButton("🚀 开始合并")
        self.merge_btn.setStyleSheet("font-weight: bold; background-color: #4CAF50; color: white;")
        self.merge_btn.clicked.connect(self.start_merge)
        self.merge_btn.setEnabled(False)

        refresh_btn = QPushButton("🔄 刷新表列表")
        refresh_btn.clicked.connect(self.load_table_list)

        close_btn = QPushButton("❌ 关闭")
        close_btn.clicked.connect(self.reject)

        btn_layout.addWidget(self.merge_btn)
        btn_layout.addWidget(refresh_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(close_btn)
        layout.addLayout(btn_layout)

    def load_table_list(self):
        """加载表列表"""
        try:
            try:
                from taos.connection import TaosConnection
                conn = TaosConnection(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            except ImportError:
                import taos
                conn = taos.connect(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            cursor = conn.cursor()

            # 获取所有子表
            cursor.execute("SHOW TABLES")
            tables = [row[0] for row in cursor.fetchall()]

            cursor.close()
            conn.close()

            # 更新下拉框
            current1 = self.source_table1_combo.currentText()
            current2 = self.source_table2_combo.currentText()

            self.source_table1_combo.clear()
            self.source_table2_combo.clear()

            self.source_table1_combo.addItems(tables)
            self.source_table2_combo.addItems(tables)

            # 恢复之前的选择
            if current1 and current1 in tables:
                index = self.source_table1_combo.findText(current1)
                if index >= 0:
                    self.source_table1_combo.setCurrentIndex(index)

            if current2 and current2 in tables:
                index = self.source_table2_combo.findText(current2)
                if index >= 0:
                    self.source_table2_combo.setCurrentIndex(index)

            self.log_message(f"✅ 已加载 {len(tables)} 个表")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"加载表列表失败：{str(e)}")
            self.log_message(f"❌ 加载失败: {str(e)}")

    def on_table1_changed(self, table_name):
        """表1选择变化"""
        if table_name:
            self.update_table_info(table_name, self.table1_info_label)
        self.check_merge_ready()

    def on_table2_changed(self, table_name):
        """表2选择变化"""
        if table_name:
            self.update_table_info(table_name, self.table2_info_label)
        self.check_merge_ready()

    def update_table_info(self, table_name, label_widget):
        """更新表信息显示"""
        try:
            try:
                from taos.connection import TaosConnection
                conn = TaosConnection(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            except ImportError:
                import taos
                conn = taos.connect(
                    host=self.db_config['ip'],
                    port=self.db_config['port'],
                    user=self.db_config.get('user', 'root'),
                    password=self.db_config.get('password', 'CHANGE_ME'),
                    database=self.db_config['database']
                )
            cursor = conn.cursor()

            # 获取超级表名称
            table_name = validate_sql_identifier(table_name)
            cursor.execute(f"SELECT STABLE_NAME FROM INFORMATION_SCHEMA.INS_TABLES WHERE TABLE_NAME='{table_name}'")
            result = cursor.fetchone()
            stable_name = result[0] if result else "未知"

            # 获取记录数
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            count = cursor.fetchone()[0]

            # 获取时间范围
            cursor.execute(f"SELECT FIRST(ts) FROM {table_name}")
            first_ts = cursor.fetchone()[0]
            cursor.execute(f"SELECT LAST(ts) FROM {table_name}")
            last_ts = cursor.fetchone()[0]

            cursor.close()
            conn.close()

            info_text = f"📊 数据量: {count} 条 | 时间范围: {first_ts} ~ {last_ts}"
            label_widget.setText(info_text)

        except Exception as e:
            label_widget.setText(f"❌ 获取信息失败: {str(e)}")

    def on_time_filter_toggled(self, checked):
        """时间过滤开关切换"""
        self.start_time_input.setEnabled(checked)
        self.end_time_input.setEnabled(checked)

    def check_merge_ready(self):
        """检查是否可以开始合并"""
        table1 = self.source_table1_combo.currentText()
        table2 = self.source_table2_combo.currentText()
        target = self.target_table_input.text().strip()

        ready = bool(table1 and table2 and target and table1 != table2)
        self.merge_btn.setEnabled(ready)

    def log_message(self, message):
        """添加日志"""
        self.log_text.append(message)
        # 滚动到底部
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def start_merge(self):
        """开始合并"""
        table1 = self.source_table1_combo.currentText()
        table2 = self.source_table2_combo.currentText()
        target = self.target_table_input.text().strip()

        # 验证输入
        if not table1 or not table2 or not target:
            QMessageBox.warning(self, "输入错误", "请选择源表并填写目标表名")
            return

        if table1 == table2:
            QMessageBox.warning(self, "输入错误", "两个源表不能相同")
            return

        if table1 == target or table2 == target:
            QMessageBox.warning(self, "输入错误", "目标表不能与源表相同")
            return

        # 检查表名是否合法
        if not target.replace('_', '').replace('-', '').isalnum():
            QMessageBox.warning(self, "输入错误", "目标表名只能包含字母、数字、下划线和连字符")
            return

        # 获取时间范围
        try:
            table1 = validate_sql_identifier(table1)
            table2 = validate_sql_identifier(table2)
            target = validate_sql_identifier(target)
        except ValueError as e:
            QMessageBox.warning(self, "杈撳叆閿欒", str(e))
            return

        time_range = None
        if self.enable_time_filter.isChecked():
            try:
                start_ts = int(self.start_time_input.text().strip())
                end_ts = int(self.end_time_input.text().strip())
                time_range = (start_ts, end_ts)
            except ValueError:
                QMessageBox.warning(self, "输入错误", "时间戳必须是整数（毫秒）")
                return

        # 获取合并模式
        merge_mode = 'append' if self.merge_mode_group.checkedId() == 0 else 'merge'

        # 确认操作
        reply = QMessageBox.question(
            self, "确认合并",
            f"确定要合并以下表吗？\n\n"
            f"源表1: {table1}\n"
            f"源表2: {table2}\n"
            f"目标表: {target}\n"
            f"模式: {'追加' if merge_mode == 'append' else '合并'}\n\n"
            f"⚠️ 此操作将创建新表并复制数据，无法撤销！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.No:
            return

        # 清空日志
        self.log_text.clear()
        self.progress_bar.setRange(0, 0)  # 不确定进度
        self.merge_btn.setEnabled(False)

        # 启动工作线程
        self.worker = TableMergeWorker(
            self.db_config, table1, table2, target, merge_mode, time_range
        )
        self.worker.progress.connect(self.log_message)
        self.worker.finished.connect(self.on_merge_finished)
        self.worker.error.connect(self.on_merge_error)
        self.worker.start()

    def on_merge_finished(self, success, message):
        """合并完成"""
        self.progress_bar.setRange(0, 1)  # 停止进度条
        self.progress_bar.setValue(1)
        self.merge_btn.setEnabled(True)

        if success:
            QMessageBox.information(self, "合并完成", message)
        else:
            QMessageBox.critical(self, "合并失败", message)

    def on_merge_error(self, error_msg):
        """合并错误"""
        self.log_message(f"❌ {error_msg}")
        self.progress_bar.setRange(0, 1)
        self.merge_btn.setEnabled(True)
