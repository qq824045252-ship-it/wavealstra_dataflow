# report_config_tool/dialogs/formula_input.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/formula_input.py`
- **类型**: 对话框模块
- **用途**: 公式输入对话框，用于添加/编辑计算列
- **行数**: 142行

## 功能描述
提供公式输入界面，支持从可用列中选择并构建计算公式，包含实时语法高亮验证。

## 类: FormulaInputDialog(QDialog)

### 初始化
```python
def __init__(self, column_map, parent=None)
```

**参数：**
- `column_map` - 列名映射 `{显示名称: 内部字段名}`
- `parent` - 父窗口

### 实例属性
- `self.column_map` - 列名映射字典
- `self.internal_column_names` - 内部列名列表 (`list(column_map.values())`)
- `self.name_edit` - 新列名输入 (QLineEdit)
- `self.display_name_edit` - 显示名称输入 (QLineEdit，placeholder: "可选：输入中文显示名")
- `self.formula_edit` - 公式编辑框 (QTextEdit，placeholder: "示例: ({voltage} * 10) + {current}")
- `self.columns_list` - 可用列列表 (QListWidget)
- `self.percentage_check` - 百分比显示复选框 (QCheckBox)
- `self.decimals_spin` - 小数位数 (QSpinBox，范围 0-10，默认 2)
- `self._is_validating` - 验证锁标志

### 界面布局

#### 左侧：公式编辑 (QFormLayout，比例 2)
- **新列名(内部字段)** - QLineEdit
- **显示名称(中文)** - QLineEdit（可选）
- **公式** - QTextEdit（支持 `{column}` 语法）

#### 右侧：可用列列表 (QVBoxLayout，比例 1)
- 标签: "可用列 (双击插入):"
- QListWidget 列表（显示 column_map 的所有 key）
- 双击插入到公式

#### 底部：格式选项 (QGroupBox "显示格式")
- **百分比显示** - QCheckBox "以百分比显示"
- **小数位数** - QSpinBox (0-10，默认 2)

#### 按钮
- OK / Cancel (QDialogButtonBox)

### 公式语法
使用 `{column_name}` 引用列（使用内部字段名）：
```
({voltage} * 10) + {current}
{bzzl} / {bzzl_cumulative} * 100
```

### 方法

#### 插入列
```python
def insert_column_into_formula(self, item)
```
双击列表项时，将列名以 `{internal_name}` 格式插入公式编辑框。

#### 实时验证
```python
def validate_formula(self)
```
- 清除所有现有格式
- 用正则 `\{([^}]+)\}` 查找所有花括号引用
- 如果引用的列名在 `internal_column_names` 中，添加下划线高亮
- 使用 `_is_validating` 标志防止递归调用
- 保持光标位置不变

#### 获取数据
```python
def get_data(self) -> tuple
```
**返回：** `(name, formula, as_percentage, decimals, display_name)`

#### 设置数据
```python
def set_data(self, name, formula, as_percentage=False, decimals=2, display_name='')
```
用于编辑时设置初始数据，设置完后触发 `validate_formula()`。

## 使用示例
```python
from report_config_tool.dialogs import FormulaInputDialog

column_map = {
    "包装重量": "bzzl",
    "累计重量": "bzzl_cumulative",
    "电压": "voltage",
    "电流": "current"
}

dialog = FormulaInputDialog(column_map, parent=self)
if dialog.exec() == QDialog.DialogCode.Accepted:
    name, formula, is_percent, decimals, display_name = dialog.get_data()
```

## 依赖
- `re` - 正则表达式
- PyQt6: `QDialog`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QDialogButtonBox`, `QLineEdit`, `QTextEdit`, `QSpinBox`, `QListWidget`, `QTextCharFormat`, `QTextCursor`

## 特色功能
- 实时语法高亮（有效列名加下划线）
- 双击插入列名
- 支持显示名称（中文）和内部字段名分离

*索引更新时间: 2026-03-19*
