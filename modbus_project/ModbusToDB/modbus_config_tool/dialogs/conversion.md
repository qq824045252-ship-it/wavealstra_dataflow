# dialogs/conversion.py 功能说明

## 文件定位
数据转换配置对话框模块，提供布尔值转换和通用数据转换的 GUI 配置界面。

## 核心功能

### 1. 布尔值转换对话框（BoolConversionDialog）
- **窗口尺寸**: 500x450，模态对话框

#### 1.1 布尔值映射配置
- **False(0) 对应值**: 如"停止"、"关闭"、"故障"
- **True(1) 对应值**: 如"运行"、"开启"、"正常"
- **其他值映射**: 启用后可配置多行映射（格式：数值=描述）
- **默认值**: 当值不在映射表中时使用

#### 1.2 数据库存储配置
- **存储原始值**: 是否保留原始数值列
- **原始值列名**: 自动为 `fieldname_raw`
- **转换值列名**: 自动为 `fieldname_cn` 或 `fieldname_mapped`

#### 1.3 批量应用
- 如果寄存器属于分组且分组内有多于 1 个寄存器，支持将当前转换配置批量应用到同分组的所有寄存器

### 2. 通用转换对话框（ConversionDialog）
（注：文件中也包含通用 ConversionDialog 类，用于数值和字符串类型的转换配置）

#### 2.1 数值转换配置
- **缩放配置**: multiplier/factor 和 offset
- **范围限制**: 最小值、最大值

#### 2.2 字符串转换配置
- **编码转换**: 源编码 → 目标编码
- **高级处理**: 去除空格、移除 null、最大长度截断

#### 2.3 值映射配置
- 将特定值映射为其他值
- 支持 `_default` 默认值

### 3. 数据加载与保存
- `load_data()`: 从寄存器配置的 `conversion` 字段加载现有配置
- `get_conversion_config()`: 获取对话框中的配置字典

## 主要类
- `BoolConversionDialog`: 布尔值转换配置对话框
- `ConversionDialog`: 通用转换配置对话框

## 依赖
- PyQt6 (QDialog, QVBoxLayout, QFormLayout, QGroupBox, QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QLabel, QDialogButtonBox, QDoubleSpinBox)
