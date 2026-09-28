# report_config_tool/dialogs/report_content_editor.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/report_content_editor.py`
- **类型**: 对话框模块
- **用途**: 报表内容编辑器对话框（包含 ReportContentEditorDialog 类）
- **行数**: 423行

## 功能描述
提供报表内容编辑功能，包括多页面管理、列选择（从API动态加载）、计算列编辑、自定义显示名称等。使用 Tab 控件组织常规设置、列选择和计算列三个配置区域。

## 类: ReportContentEditorDialog(QDialog)

### 初始化
```python
def __init__(self, line_name, db_table, config_data, api_server_config=None, parent=None)
```

**参数：**
- `line_name` - 产线显示名称（含格式标识，如 "CP5-1# (CSV)"）
- `db_table` - 数据库表名（用于API查询列信息）
- `config_data` - 当前报表内容配置字典
- `api_server_config` - API服务器配置（默认 `127.0.0.1:8000`）
- `parent` - 父窗口

**窗口属性：**
- 标题: `"编辑产线 [{line_name}] 报表内容"`
- 位置/尺寸: `(200, 200, 600, 500)`

### 实例属性
- `self.config_data` - 报表内容配置字典（包含 `pages`, `display_name`, `columns`, `calculations` 等）
- `self.line_name` - 产线显示名称
- `self.db_table` - 数据库表名
- `self.api_server_config` - API服务器配置
- `self.api_base_url` - API基础URL
- `self.current_page_index` - 当前编辑的页面索引
- `self.page_combo` - 页面选择下拉框 (QComboBox)
- `self.display_name_edit` - 自定义显示名称 (QLineEdit)
- `self.column_list_widget` - 列选择列表 (QListWidget，复选框)
- `self.column_name_map` - 列名映射 `{显示名: 内部名}`
- `self.calc_list_widget` - 计算列列表 (QListWidget)

### 界面组件

#### 页面选择栏 (QHBoxLayout)
- QComboBox 页面选择
- "新增页" 按钮
- "删除页" 按钮

#### Tab 1: 常规 (QFormLayout)
- 自定义显示名称 (QLineEdit)

#### Tab 2: 列选择 (QVBoxLayout)
- 提示标签: "请选择要显示的列:"
- QListWidget 列选择列表（带复选框，从API动态加载）

#### Tab 3: 计算列 (QVBoxLayout)
- QListWidget 计算列列表（双击编辑）
- 添加计算 / 删除计算 按钮

#### 按钮
- OK / Cancel (QDialogButtonBox)

### 方法

#### 页面管理
```python
def _ensure_pages(self)                              # 保证 config_data 具备 pages 结构（迁移旧格式 columns/calculations -> pages[0]）
def _current_page(self) -> dict                      # 获取当前页面字典
def _on_page_changed(self, idx: int)                 # 页面切换回调（保存旧页，加载新页）
def _add_page(self)                                  # 新增页面（QInputDialog 输入名称）
def _delete_page(self)                               # 删除当前页面（至少保留1页，带确认）
def _load_current_page_to_ui(self)                   # 从当前页面数据加载到UI控件
def _save_current_page_from_ui(self)                 # 从UI控件保存到当前页面数据（同时保存 column_names 显示名映射）
```

#### Tab 初始化
```python
def init_general_tab(self)                           # 初始化常规 Tab（自定义显示名称）
def init_columns_tab(self)                           # 初始化列选择 Tab（从API获取列，构建 column_name_map）
def init_calc_tab(self)                              # 初始化计算列 Tab（加载已有计算规则）
```

#### 计算列管理
```python
def load_calculations(self)                          # 加载并显示当前页的计算规则列表
def add_calculation(self)                            # 添加新计算规则（打开 FormulaInputDialog）
def edit_calculation(self, item)                     # 编辑已有计算规则（双击触发，打开 FormulaInputDialog）
def remove_calculation(self)                         # 删除选中的计算规则
```

#### 数据获取
```python
def fetch_available_columns(self) -> list            # 从 API GET /api/production/columns?sub_table={db_table} 获取可用列
def get_config(self) -> dict                         # 获取编辑后的完整配置（同步 pages[0] 回旧字段，移除废弃的 formats 字段）
```

#### 确认
```python
def _accept(self)                                    # 保存当前页后调用 accept()
```

### 列名处理
`init_columns_tab` 从 API 获取列数据后:
- 支持字典格式: `{"name": ..., "display_name": ..., "custom_name": ..., "comment": ...}`
- 支持字符串格式: 直接使用列名
- 优先级: `display_name` > `custom_name` > `comment` > `name`
- 构建 `column_name_map` 映射 `{显示名: 内部名}`

### 配置数据结构
```json
{
    "display_name": "自定义名称",
    "pages": [
        {
            "name": "第1页",
            "columns": ["col1", "col2"],
            "column_names": [{"field": "col1", "display": "列1"}, "col2"],
            "calculations": [
                {
                    "new_column": "calc1",
                    "formula": "{col1} + {col2}",
                    "as_percentage": false,
                    "decimals": 2,
                    "display_name": "计算列1"
                }
            ]
        }
    ],
    "columns": ["col1", "col2"],
    "column_names": [...],
    "calculations": [...]
}
```

## 使用示例
```python
from report_config_tool.dialogs import ReportContentEditorDialog

dialog = ReportContentEditorDialog(
    "CP5-1# (CSV)",
    "cp5_1",
    current_config,
    api_server_config,
    parent=self
)
if dialog.exec():
    new_config = dialog.get_config()
```

## 依赖
- `requests`
- PyQt6: `QDialog`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QMessageBox`, `QTabWidget`, `QWidget`, `QComboBox`, `QLineEdit`, `QListWidget`, `QListWidgetItem`, `QDialogButtonBox`, `QInputDialog`, `Qt`
- `.formula_input.FormulaInputDialog`

*索引更新时间: 2026-03-19*
