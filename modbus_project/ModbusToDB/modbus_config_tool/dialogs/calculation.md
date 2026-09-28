# dialogs/calculation.py 功能说明

## 文件定位
寄存器间四则运算配置对话框模块，提供 GUI 界面配置寄存器间的多步运算。

## 核心功能

### 1. 四则运算配置对话框（CalculationDialog）
- **窗口尺寸**: 700x600，模态对话框

### 2. 运算步骤管理
- **已配置运算列表**: 显示所有运算步骤
- **列表操作**: 上移、下移、删除运算步骤
- **添加新运算步骤**:
  - 运算类型: + 加法 / - 减法 / * 乘法 / / 除法
  - 操作数类型: 寄存器 / 常量
  - 寄存器选择: 从所有寄存器中选取（含当前寄存器标记）
  - 常量输入: 使用 QDoubleSpinBox（范围 ±1e9，6 位小数）

### 3. 运算结果配置
- **结果字段名**: 运算结果存储的数据库列名（必填）
- **结果单位**: 如 kg、m³、℃
- **小数位数**: 0~10，默认 2
- **存储中间结果**: 是否保存每步中间结果

### 4. 表达式预览
- 实时显示运算表达式预览
- 只读文本框，等宽字体显示

### 5. 数据加载与保存
- `load_data()`: 加载已有运算配置
- `update_register_list()`: 根据当前设备更新可用寄存器列表
- `update_operand_visibility()`: 根据操作数类型切换控件可见性
- `update_expression_preview()`: 更新表达式预览

## 主要类
- `CalculationDialog`: 四则运算配置对话框

## 依赖
- PyQt6 (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QComboBox, QLineEdit, QLabel, QDialogButtonBox, QPushButton, QListWidget, QMessageBox, QDoubleSpinBox, QCheckBox, QTextEdit)
- PyQt6.QtCore.Qt
