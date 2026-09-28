"""数据去重配置对话框模块"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QCheckBox, QComboBox, QDoubleSpinBox, QSpinBox, QLabel,
    QDialogButtonBox, QTabWidget, QWidget, QRadioButton, QButtonGroup,
    QPlainTextEdit, QTextEdit, QPushButton, QMessageBox
)

from ..constants import STYLE_EXPLANATION, STYLE_HINT, NUMERIC_TYPES


class DeduplicationDialog(QDialog):
    """数据去重配置对话框"""

    def __init__(self, register_data=None, parent=None, all_registers=None, current_group_name=None):
        super().__init__(parent)
        self.setWindowTitle("数据去重配置")
        self.setModal(True)
        self.resize(750, 750)

        self.register_data = register_data or {}
        self.all_registers = all_registers or []  # 同一分组的所有寄存器
        self.current_group_name = current_group_name  # 当前分组名称
        self.init_ui()
        self.load_data()
    
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # 检查是否启用了全局去重
        self.has_global_deduplication = self.register_data.get("_has_global_deduplication", False)
        if self.has_global_deduplication:
            warning_label = QLabel("⚠️ 注意：此设备已启用全局去重功能，单个寄存器的去重配置将被忽略")
            warning_label.setStyleSheet("color: #ff9800; font-weight: bold; background-color: #fff3cd; padding: 10px; border: 1px solid #ffeaa7;")
            warning_label.setWordWrap(True)
            layout.addWidget(warning_label)
        
        # 启用开关
        self.enable_check = QCheckBox("✅ 启用数据去重")
        self.enable_check.setChecked(True)
        self.enable_check.setEnabled(not self.has_global_deduplication)
        layout.addWidget(self.enable_check)
        
        # 数据类型信息
        type_group = QGroupBox("数据类型信息")
        type_layout = QFormLayout()
        self.data_type_label = QLabel("未设置")
        self.data_type_label.setStyleSheet("font-weight: bold; color: #007acc;")
        type_layout.addRow("数据类型:", self.data_type_label)
        
        # 数据频率提示
        self.frequency_hint = QLabel("💡 提示：根据数据变化频率选择合适的时间间隔设置")
        self.frequency_hint.setStyleSheet("color: #666; font-size: 12px;")
        type_layout.addRow("", self.frequency_hint)
        
        type_group.setLayout(type_layout)
        layout.addWidget(type_group)
        
        # 去重策略标签页
        self.tab_widget = QTabWidget()
        self.tab_widget.setEnabled(not self.has_global_deduplication)
        
        # 标签页1：基础去重
        self.basic_tab = self.create_basic_tab()
        self.tab_widget.addTab(self.basic_tab, "⚡ 基础设置")
        
        # 标签页2：高级去重
        self.advanced_tab = self.create_advanced_tab()
        self.tab_widget.addTab(self.advanced_tab, "🔧 高级设置")
        
        # 标签页3：效果预览
        self.preview_tab = self.create_preview_tab()
        self.tab_widget.addTab(self.preview_tab, "👁️ 效果预览")
        
        layout.addWidget(self.tab_widget)

        # 同分组批量应用配置
        if self.current_group_name and len(self.all_registers) > 1:
            batch_group = QGroupBox(f"批量应用 (分组: {self.current_group_name})")
            batch_layout = QVBoxLayout()

            self.apply_to_group_check = QCheckBox(f"应用到同分组的 {len(self.all_registers)} 个寄存器")
            self.apply_to_group_check.setToolTip(
                "将当前去重配置应用到同一分组的所有寄存器\n"
                "每个寄存器将保留自己的字段名，但使用相同的去重规则"
            )
            batch_layout.addWidget(self.apply_to_group_check)

            info_label = QLabel(f"💡 同分组寄存器数量: {len(self.all_registers)}")
            info_label.setStyleSheet("color: #666; font-size: 11px;")
            batch_layout.addWidget(info_label)

            batch_group.setLayout(batch_layout)
            layout.addWidget(batch_group)

        # 连接信号
        self.enable_check.stateChanged.connect(self.update_enabled_state)

        # 按钮
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
    
    def create_basic_tab(self):
        """创建基础去重标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 去重模式选择
        mode_group = QGroupBox("去重模式选择")
        mode_layout = QVBoxLayout()
        
        self.mode_group = QButtonGroup()
        
        # BOOL类型模式
        bool_mode_group = QGroupBox("BOOL类型模式")
        bool_layout = QVBoxLayout()
        self.bool_change_only = QRadioButton("只存储变化值（推荐）")
        self.bool_change_only.setChecked(True)
        bool_layout.addWidget(self.bool_change_only)
        self.bool_always_store = QRadioButton("总是存储")
        bool_layout.addWidget(self.bool_always_store)
        bool_mode_group.setLayout(bool_layout)
        mode_layout.addWidget(bool_mode_group)
        
        self.mode_group.addButton(self.bool_change_only, 1)
        self.mode_group.addButton(self.bool_always_store, 2)
        
        # STRING类型模式
        string_mode_group = QGroupBox("STRING类型模式")
        string_layout = QVBoxLayout()
        self.string_change_only = QRadioButton("只存储变化值（推荐）")
        self.string_change_only.setChecked(True)
        string_layout.addWidget(self.string_change_only)
        self.string_always_store = QRadioButton("总是存储")
        string_layout.addWidget(self.string_always_store)
        string_mode_group.setLayout(string_layout)
        mode_layout.addWidget(string_mode_group)
        
        self.mode_group.addButton(self.string_change_only, 3)
        self.mode_group.addButton(self.string_always_store, 4)
        
        # 数值类型模式
        numeric_mode_group = QGroupBox("数值类型模式（INT/FLOAT）")
        numeric_layout = QVBoxLayout()
        self.numeric_threshold = QRadioButton("阈值变化存储（推荐）")
        self.numeric_threshold.setChecked(True)
        numeric_layout.addWidget(self.numeric_threshold)
        self.numeric_always_store = QRadioButton("总是存储")
        numeric_layout.addWidget(self.numeric_always_store)
        numeric_mode_group.setLayout(numeric_layout)
        mode_layout.addWidget(numeric_mode_group)
        
        self.mode_group.addButton(self.numeric_threshold, 5)
        self.mode_group.addButton(self.numeric_always_store, 6)
        
        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)
        
        # 阈值配置（针对数值类型）
        threshold_group = QGroupBox("数值变化阈值配置")
        threshold_layout = QFormLayout()
        
        self.threshold_type_combo = QComboBox()
        self.threshold_type_combo.addItems(["绝对阈值", "相对阈值"])
        self.threshold_type_combo.currentIndexChanged.connect(self.update_threshold_type)
        threshold_layout.addRow("阈值类型:", self.threshold_type_combo)
        
        # 绝对阈值
        self.absolute_threshold = QDoubleSpinBox()
        self.absolute_threshold.setRange(0.0, 10000.0)
        self.absolute_threshold.setValue(0.1)
        self.absolute_threshold.setSingleStep(0.01)
        self.absolute_threshold.setDecimals(4)
        self.absolute_threshold.setToolTip("当数值变化超过此阈值时存储")
        threshold_layout.addRow("绝对阈值:", self.absolute_threshold)
        
        # 相对阈值
        self.relative_threshold = QDoubleSpinBox()
        self.relative_threshold.setRange(0.0, 100.0)
        self.relative_threshold.setValue(1.0)
        self.relative_threshold.setSingleStep(0.1)
        self.relative_threshold.setDecimals(2)
        self.relative_threshold.setSuffix("%")
        self.relative_threshold.setToolTip("当数值相对变化超过此百分比时存储")
        threshold_layout.addRow("相对阈值:", self.relative_threshold)
        
        # 阈值示例
        example_label = QLabel("💡 示例：温度数据，绝对阈值0.5°C 或 相对阈值2%")
        example_label.setStyleSheet("color: #666; font-size: 12px;")
        threshold_layout.addRow("", example_label)
        
        threshold_group.setLayout(threshold_layout)
        layout.addWidget(threshold_group)
        
        layout.addStretch()
        return tab
    
    def create_advanced_tab(self):
        """创建高级去重标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 时间间隔控制
        time_group = QGroupBox("时间间隔控制（可选）")
        time_layout = QFormLayout()
        
        self.min_interval_check = QCheckBox("启用最小存储间隔")
        self.min_interval_check.setChecked(False)  # 默认不启用，便于测试
        time_layout.addRow(self.min_interval_check)
        
        self.min_interval = QSpinBox()
        self.min_interval.setRange(0, 3600)  # 允许设置为0
        self.min_interval.setValue(0)  # 默认值改为0
        self.min_interval.setSuffix(" 秒")
        self.min_interval.setToolTip("两次存储之间的最小时间间隔，0表示无限制")
        time_layout.addRow("最小间隔:", self.min_interval)
        
        self.max_interval = QSpinBox()
        self.max_interval.setRange(0, 86400)  # 允许设置为0
        self.max_interval.setValue(0)  # 默认值改为0
        self.max_interval.setSuffix(" 秒")
        self.max_interval.setToolTip("超过此时间即使无变化也存储，0表示不启用")
        time_layout.addRow("强制存储间隔:", self.max_interval)
        
        # 频率建议
        frequency_tips = QLabel("💡 高频(5-30s):禁用间隔 | 中频(1-5分):设60-300s | 低频(30分+):设1800s+")
        frequency_tips.setStyleSheet(STYLE_HINT)
        frequency_tips.setWordWrap(True)
        time_layout.addRow("", frequency_tips)
        
        time_group.setLayout(time_layout)
        layout.addWidget(time_group)
        
        # 特殊处理
        special_group = QGroupBox("特殊处理选项")
        special_layout = QVBoxLayout()
        
        self.ignore_zero_check = QCheckBox("忽略零值变化（0→0不存储）")
        self.ignore_zero_check.setChecked(False)
        self.ignore_zero_check.setToolTip("当值从0变为0时，不存储")
        special_layout.addWidget(self.ignore_zero_check)
        
        self.store_first_check = QCheckBox("总是存储第一个值")
        self.store_first_check.setChecked(True)
        self.store_first_check.setToolTip("系统启动或重启后，总是存储第一个采集到的值")
        special_layout.addWidget(self.store_first_check)
        
        self.store_error_check = QCheckBox("采集错误时存储最后有效值")
        self.store_error_check.setChecked(True)
        self.store_error_check.setToolTip("当采集失败时，存储最后一次的有效值")
        special_layout.addWidget(self.store_error_check)
        
        special_group.setLayout(special_layout)
        layout.addWidget(special_group)
        
        # 缓存配置
        cache_group = QGroupBox("缓存配置")
        cache_layout = QFormLayout()
        
        self.cache_size = QSpinBox()
        self.cache_size.setRange(1, 10000)
        self.cache_size.setValue(1000)
        self.cache_size.setSuffix(" 个历史值")
        self.cache_size.setToolTip("内存中缓存的历史数据数量，用于判断变化")
        cache_layout.addRow("历史缓存大小:", self.cache_size)
        
        cache_group.setLayout(cache_layout)
        layout.addWidget(cache_group)
        
        layout.addStretch()
        return tab
    
    def create_preview_tab(self):
        """创建效果预览标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 测试说明
        test_instructions = QLabel("🧪 测试：每行输入一个测试值，建议先禁用时间间隔")
        test_instructions.setStyleSheet(STYLE_EXPLANATION)
        test_instructions.setWordWrap(True)
        layout.addWidget(test_instructions)
        
        # 快速测试按钮
        quick_test_group = QGroupBox("快速测试")
        quick_layout = QHBoxLayout()
        
        test_numeric_btn = QPushButton("数值测试")
        test_numeric_btn.clicked.connect(lambda: self.load_quick_test_data("numeric"))
        quick_layout.addWidget(test_numeric_btn)
        
        test_bool_btn = QPushButton("BOOL测试")
        test_bool_btn.clicked.connect(lambda: self.load_quick_test_data("bool"))
        quick_layout.addWidget(test_bool_btn)
        
        test_string_btn = QPushButton("字符串测试")
        test_string_btn.clicked.connect(lambda: self.load_quick_test_data("string"))
        quick_layout.addWidget(test_string_btn)
        
        quick_test_group.setLayout(quick_layout)
        layout.addWidget(quick_test_group)
        
        # 模拟数据
        layout.addWidget(QLabel("模拟数据序列（每行一个值）："))
        self.simulate_data = QPlainTextEdit()
        self.simulate_data.setPlaceholderText(
            "输入测试数据，例如：\n"
            "10.0\n10.0\n10.1\n10.1\n10.2\n10.2\n10.3\n10.3\n11.0\n11.0"
        )
        self.simulate_data.setMaximumHeight(100)
        layout.addWidget(self.simulate_data)
        
        # 当前配置显示
        self.test_config_label = QLabel("当前配置: 未加载")
        self.test_config_label.setStyleSheet("color: #2196F3; font-weight: bold; padding: 5px;")
        layout.addWidget(self.test_config_label)
        
        # 测试按钮
        test_btn = QPushButton("🚀 开始去重测试")
        test_btn.clicked.connect(self.test_deduplication)
        layout.addWidget(test_btn)
        
        # 结果展示
        layout.addWidget(QLabel("测试结果："))
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMaximumHeight(200)
        layout.addWidget(self.result_text)
        
        # 统计信息
        self.stats_label = QLabel()
        self.stats_label.setStyleSheet("font-weight: bold; color: #4CAF50; padding: 5px;")
        layout.addWidget(self.stats_label)
        
        layout.addStretch()
        return tab
    
    def load_quick_test_data(self, data_type):
        """加载快速测试数据"""
        test_data = {
            "numeric": "10.0\n10.0\n10.1\n10.1\n10.2\n10.2\n10.3\n10.3\n11.0\n11.0",
            "bool": "0\n0\n1\n1\n0\n0\n1\n1\n0\n0",
            "string": "运行\n运行\n停止\n停止\n故障\n故障\n运行\n运行\n停止\n停止"
        }
        
        if data_type in test_data:
            self.simulate_data.setPlainText(test_data[data_type])
            QMessageBox.information(self, "提示", f"已加载 {data_type} 类型测试数据")
    
    def load_data(self):
        """加载现有配置"""
        # 设置数据类型
        data_type = self.register_data.get("type", "BOOL").upper()
        self.data_type_label.setText(data_type)
        
        # 更新频率提示
        if data_type == "BOOL":
            self.frequency_hint.setText("💡 提示：BOOL类型建议使用变化存储模式，禁用时间间隔")
        elif data_type in ["STRING", "RAW_BYTES"]:
            self.frequency_hint.setText("💡 提示：STRING类型建议使用变化存储模式，可设置较长强制存储间隔")
        else:
            self.frequency_hint.setText("💡 提示：数值类型建议使用阈值存储，根据变化频率设置时间间隔")
        
        if "deduplication" in self.register_data:
            dedup = self.register_data["deduplication"]
            
            if "enabled" in dedup:
                self.enable_check.setChecked(dedup["enabled"])
            
            if "mode" in dedup:
                mode = dedup["mode"]
                if data_type == "BOOL":
                    if mode == "change_only":
                        self.bool_change_only.setChecked(True)
                    else:
                        self.bool_always_store.setChecked(True)
                elif data_type in ["STRING", "RAW_BYTES"]:
                    if mode == "change_only":
                        self.string_change_only.setChecked(True)
                    else:
                        self.string_always_store.setChecked(True)
                else:
                    if mode == "threshold":
                        self.numeric_threshold.setChecked(True)
                    else:
                        self.numeric_always_store.setChecked(True)
            
            if "threshold" in dedup:
                threshold = dedup["threshold"]
                if "type" in threshold:
                    self.threshold_type_combo.setCurrentText(
                        "绝对阈值" if threshold["type"] == "absolute" else "相对阈值"
                    )
                if "value" in threshold:
                    if threshold.get("type") == "absolute":
                        self.absolute_threshold.setValue(threshold["value"])
                    else:
                        self.relative_threshold.setValue(threshold["value"])
            
            if "time_interval" in dedup:
                interval = dedup["time_interval"]
                if "min_interval" in interval:
                    self.min_interval.setValue(interval["min_interval"])
                if "max_interval" in interval:
                    self.max_interval.setValue(interval["max_interval"])
                if "enabled" in interval:
                    self.min_interval_check.setChecked(interval["enabled"])
            
            if "special" in dedup:
                special = dedup["special"]
                if "ignore_zero" in special:
                    self.ignore_zero_check.setChecked(special["ignore_zero"])
                if "store_first" in special:
                    self.store_first_check.setChecked(special["store_first"])
                if "store_error" in special:
                    self.store_error_check.setChecked(special["store_error"])
            
            if "cache" in dedup and "size" in dedup["cache"]:
                self.cache_size.setValue(dedup["cache"]["size"])
        
        # 根据数据类型显示相应的模式
        self.update_for_data_type(data_type)
        self.update_enabled_state()
        self.update_threshold_type()  # 初始化阈值类型显示
    
    def update_for_data_type(self, data_type):
        """根据数据类型更新界面"""
        titles = {"BOOL": "BOOL", "STRING": "STRING", "RAW_BYTES": "STRING"}
        title = titles.get(data_type, "数值") if data_type in titles or data_type in NUMERIC_TYPES else "数据"
        self.setWindowTitle(f"{title}数据去重配置")
    
    def update_enabled_state(self):
        """更新控件启用状态"""
        enabled = self.enable_check.isChecked() and not self.has_global_deduplication
        self.tab_widget.setEnabled(enabled)
        
        data_type = self.register_data.get("type", "BOOL").upper()
        is_numeric = data_type in NUMERIC_TYPES
        threshold_enabled = enabled and is_numeric and self.numeric_threshold.isChecked()
        
        self.absolute_threshold.setEnabled(threshold_enabled)
        self.relative_threshold.setEnabled(threshold_enabled)
        self.threshold_type_combo.setEnabled(threshold_enabled)
    
    def update_threshold_type(self):
        """更新阈值类型显示"""
        if self.threshold_type_combo.currentText() == "绝对阈值":
            self.absolute_threshold.show()
            self.relative_threshold.hide()
        else:
            self.absolute_threshold.hide()
            self.relative_threshold.show()
    
    def test_deduplication(self):
        """测试去重效果 - 修复版"""
        try:
            # 获取模拟数据
            data_text = self.simulate_data.toPlainText()
            if not data_text.strip():
                QMessageBox.warning(self, "提示", "请先输入测试数据")
                return
            
            # 解析数据
            values = []
            for line in data_text.strip().split('\n'):
                line = line.strip()
                if line:
                    try:
                        if self.register_data.get("type") == "BOOL":
                            val = bool(int(line)) if line.isdigit() else line.lower() in ["true", "yes", "1"]
                        elif self.register_data.get("type") in ["INT16", "INT32", "UINT16", "UINT32"]:
                            val = int(float(line))
                        elif self.register_data.get("type") in ["FLOAT32", "FLOAT64"]:
                            val = float(line)
                        else:
                            val = line
                        values.append(val)
                    except (ValueError, TypeError):
                        values.append(line)
            
            if not values:
                self.result_text.setText("无法解析模拟数据")
                return
            
            # 获取配置
            config = self.get_deduplication_config()
            
            # 显示当前配置
            config_text = f"测试配置: "
            if not config["enabled"]:
                config_text += "去重未启用"
            else:
                config_text += f"模式={config.get('mode', 'always')}"
                if config.get('mode') == 'threshold':
                    threshold = config.get('threshold', {})
                    config_text += f", 阈值={threshold.get('value', 0)}"
                    if threshold.get('type') == 'absolute':
                        config_text += "(绝对)"
                    else:
                        config_text += "%(相对)"
                if config.get('time_interval', {}).get('enabled', False):
                    interval = config['time_interval']
                    config_text += f", 时间间隔={interval.get('min_interval', 0)}-{interval.get('max_interval', 0)}秒"
            
            self.test_config_label.setText(config_text)
            
            # 应用去重逻辑
            if not config["enabled"]:
                stored_indices = list(range(len(values)))
                stored_values = values
            else:
                stored_indices, stored_values = self.apply_deduplication(values, config)
            
            # 显示结果
            result_text = "📊 原始数据序列:\n"
            for i, val in enumerate(values):
                marker = "✓" if i in stored_indices else "✗"
                result_text += f"{i+1:2d}. {marker} {val}\n"
            
            result_text += f"\n✅ 去重后数据序列 (存储 {len(stored_values)}/{len(values)} 个):\n"
            for i, val in enumerate(stored_values):
                result_text += f"{i+1:2d}. {val}\n"
            
            self.result_text.setText(result_text)
            
            # 统计信息
            if len(values) > 0:
                reduction_rate = (1 - len(stored_values) / len(values)) * 100
                self.stats_label.setText(
                    f"📈 测试结果: 数据减少 {reduction_rate:.1f}% | "
                    f"原始: {len(values)}个 | 存储: {len(stored_values)}个"
                )
            else:
                self.stats_label.setText("❌ 测试结果: 无有效数据")
            
            # 滚动到结果区域
            self.tab_widget.setCurrentIndex(2)  # 切换到预览标签页
            
        except Exception as e:
            self.result_text.setText(f"❌ 测试失败:\n{str(e)}")
    
    def apply_deduplication(self, values, config):
        """应用去重逻辑（测试专用）"""
        stored_indices, stored_values = [], []
        data_type = self.register_data.get("type", "BOOL").upper()
        last_stored_value, last_stored_time = None, 0
        
        time_cfg = config.get("time_interval", {})
        time_enabled = time_cfg.get("enabled", False)
        min_interval = time_cfg.get("min_interval", 0) if time_enabled else 0
        max_interval = time_cfg.get("max_interval", 0) if time_enabled else 0
        special = config.get("special", {})
        mode = config.get("mode", "always")
        
        for i, current_value in enumerate(values):
            current_time = i + 1
            
            # 存储第一个值
            if i == 0 and special.get("store_first", True):
                stored_indices.append(i)
                stored_values.append(current_value)
                last_stored_value, last_stored_time = current_value, current_time
                continue
            
            time_since_last = current_time - last_stored_time
            
            # 检查最小时间间隔
            if min_interval > 0 and time_since_last < min_interval:
                continue
            
            # 检查最大时间间隔（强制存储）
            if max_interval > 0 and time_since_last >= max_interval:
                stored_indices.append(i)
                stored_values.append(current_value)
                last_stored_value, last_stored_time = current_value, current_time
                continue
            
            # 检查是否忽略零值变化
            if special.get("ignore_zero", False) and current_value == 0 and last_stored_value == 0:
                continue
            
            # 判断是否应该存储
            should_store = self._check_should_store(current_value, last_stored_value, data_type, mode, config)
            
            if should_store:
                stored_indices.append(i)
                stored_values.append(current_value)
                last_stored_value, last_stored_time = current_value, current_time
        
        return stored_indices, stored_values
    
    def _check_should_store(self, current_value, last_value, data_type, mode, config):
        """检查是否应该存储值"""
        if last_value is None:
            return True
        
        if mode == "always":
            return True
        elif mode == "change_only":
            if data_type == "BOOL":
                return bool(current_value) != bool(last_value)
            elif data_type in ["STRING", "RAW_BYTES"]:
                return str(current_value) != str(last_value)
            return float(current_value) != float(last_value)
        elif mode == "threshold" and data_type in ["INT16", "INT32", "UINT16", "UINT32", "FLOAT32", "FLOAT64"]:
            threshold_cfg = config.get("threshold", {})
            threshold_type = threshold_cfg.get("type", "absolute")
            threshold_value = threshold_cfg.get("value", 0.1)
            try:
                current_val, last_val = float(current_value), float(last_value)
                diff = abs(current_val - last_val)
                if threshold_type == "absolute":
                    return diff >= threshold_value
                elif last_val != 0:
                    return (diff / abs(last_val)) >= (threshold_value / 100.0)
                return current_val != 0
            except (ValueError, TypeError):
                return True
        return str(current_value) != str(last_value)
    
    def get_deduplication_config(self):
        """获取去重配置"""
        if not self.enable_check.isChecked():
            return {"enabled": False}
        
        data_type = self.register_data.get("type", "BOOL").upper()
        
        config = {"enabled": True}
        
        # 模式配置
        if data_type == "BOOL":
            if self.bool_change_only.isChecked():
                config["mode"] = "change_only"
            else:
                config["mode"] = "always"
        
        elif data_type in ["STRING", "RAW_BYTES"]:
            if self.string_change_only.isChecked():
                config["mode"] = "change_only"
            else:
                config["mode"] = "always"
        
        else:  # 数值类型
            if self.numeric_threshold.isChecked():
                config["mode"] = "threshold"
                # 阈值配置
                threshold_type = "absolute" if self.threshold_type_combo.currentText() == "绝对阈值" else "relative"
                threshold_value = (self.absolute_threshold.value() if threshold_type == "absolute" 
                                 else self.relative_threshold.value())
                config["threshold"] = {
                    "type": threshold_type,
                    "value": threshold_value
                }
            else:
                config["mode"] = "always"
        
        # 时间间隔配置
        if self.min_interval_check.isChecked():
            config["time_interval"] = {
                "enabled": True,
                "min_interval": self.min_interval.value(),
                "max_interval": self.max_interval.value()
            }
        else:
            config["time_interval"] = {
                "enabled": False,
                "min_interval": 0,
                "max_interval": 0
            }
        
        # 特殊处理配置
        config["special"] = {
            "ignore_zero": self.ignore_zero_check.isChecked(),
            "store_first": self.store_first_check.isChecked(),
            "store_error": self.store_error_check.isChecked()
        }

        # 缓存配置
        config["cache"] = {
            "size": self.cache_size.value()
        }

        return config

    def should_apply_to_group(self):
        """是否应该应用到同分组"""
        return hasattr(self, 'apply_to_group_check') and self.apply_to_group_check.isChecked()

