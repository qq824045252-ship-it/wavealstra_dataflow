# dialogs/deduplication.py 功能说明

## 文件定位
数据去重配置对话框模块，提供 GUI 界面配置单个寄存器的数据去重策略。

## 核心功能

### 1. 去重配置对话框（DeduplicationDialog）
- **窗口尺寸**: 750x750，模态对话框
- **全局去重检测**: 如果设备已启用全局去重，显示警告并禁用单个寄存器去重配置

### 2. 基础去重标签页
- **BOOL 类型模式**:
  - 只存储变化值（推荐）
  - 总是存储
- **STRING 类型模式**:
  - 只存储变化值（推荐）
  - 总是存储
- **数值类型模式（INT/FLOAT）**:
  - 阈值变化存储（推荐）
  - 总是存储

### 3. 阈值配置
- **阈值类型**: 绝对阈值 / 相对阈值
- **绝对阈值**: 固定数值变化量（如 0.1）
- **相对阈值**: 变化百分比（如 1%）

### 4. 高级去重标签页
- 更精细的去重策略配置
- 支持按数据类型定制规则

### 5. 效果预览标签页
- 预览去重策略的效果

### 6. 批量应用
- 如果寄存器属于分组且分组内有多于 1 个寄存器，支持将当前去重配置批量应用到同分组的所有寄存器

### 7. 数据加载与保存
- `load_data()`: 从寄存器配置的 `deduplication` 字段加载现有配置
- `create_basic_tab()`: 创建基础去重设置界面
- `create_advanced_tab()`: 创建高级去重设置界面
- `create_preview_tab()`: 创建效果预览界面

## 主要类
- `DeduplicationDialog`: 数据去重配置对话框

## 依赖
- PyQt6 (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QCheckBox, QComboBox, QDoubleSpinBox, QSpinBox, QLabel, QDialogButtonBox, QTabWidget, QWidget, QRadioButton, QButtonGroup, QPlainTextEdit, QTextEdit, QPushButton, QMessageBox)
