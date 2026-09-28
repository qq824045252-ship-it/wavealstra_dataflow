# report_config_tool/dialogs/generate_weekly_report.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/generate_weekly_report.py`
- **类型**: 对话框模块
- **用途**: 周报生成对话框
- **行数**: 350行

## 功能描述
专门用于生成周报表的独立对话框（直接继承 QDialog，不继承 GenerateReportDialog），支持周日期选择、自动计算周一到周日范围、产线拖动排序和非产线数据自动过滤。

## 类: GenerateWeeklyReportDialog(QDialog)

### 初始化
```python
def __init__(self, line_mapping: dict, api_server_config=None, parent=None, sorted_lines=None)
```

**参数：**
- `line_mapping` - 产线名称到数据库表的映射字典
- `api_server_config` - API服务器配置（默认 `127.0.0.1:8000`）
- `parent` - 父窗口
- `sorted_lines` - 主窗口传递的产线排序列表（可选）

**窗口属性：**
- 标题: "生成周报表"
- 位置/尺寸: `(200, 200, 500, 500)`

### 实例属性
- `self.line_mapping` - 产线映射字典
- `self.api_server_config` - API服务器配置
- `self.api_base_url` - API基础URL
- `self.date_edit` - 日期选择器 (QDateEdit，日历弹出，格式 `yyyy-MM-dd`，最小宽度150)
- `self.line_list` - 产线列表 (QListWidget，支持拖动排序和复选框)
- `self.non_production_tables` - 非产线数据表名列表
- `self.status_label` - 状态标签
- `self.generate_btn` - "生成周报表" 按钮

### 界面组件

#### 周选择 (QGroupBox "选择周")
- QDateEdit 日期选择器（选择周的任意一天，系统自动计算周一到周日）
- 快捷选择: 本周、上周
- 提示标签: "选择周的任意一天，系统会自动计算该周的周一到周日"

#### 产线选择 (QGroupBox "选择产线（可拖动排序）")
- QListWidget（SingleSelection + InternalMove 拖动排序）
- 复选框选择（非产线数据默认不选中）
- 按 `sorted_lines` 排序
- 全选/全不选/上移/下移按钮

### 方法

#### 选择操作
```python
def set_all_checked(self, checked: bool)              # 设置所有产线选中状态
def get_selected_tables(self) -> list                  # 获取选中的产线数据库表名（按列表顺序）
def get_selected_friendly_names(self) -> list          # 获取选中的产线友好名称（按列表顺序）
```

#### 排序操作
```python
def move_item_up(self)     # 上移选中项
def move_item_down(self)   # 下移选中项
```

#### 周设置
```python
def set_this_week(self)    # 设置为本周（当前日期）
def set_last_week(self)    # 设置为上周（当前日期减7天）
```

#### 周范围计算
```python
def get_week_range(self, selected_date_str: str) -> tuple
```
根据选择的日期计算该周的周一和周日日期。
- **参数**: `selected_date_str` - 日期字符串 (YYYY-MM-DD)
- **返回**: `(monday_date, sunday_date)` - 周一和周日的日期字符串

#### 报表生成
```python
def generate_report(self)  # 生成周报表
```
- 调用 POST `/api/reports/generate/weekly`
- 请求参数: `{"sub_tables": [...], "start_date": "yyyy-MM-dd", "end_date": "yyyy-MM-dd"}`
- 超时: 180秒（周报数据较多）
- 成功后显示文件名/路径，可选打开报表目录

## 使用示例
```python
from report_config_tool.dialogs import GenerateWeeklyReportDialog

sorted_lines = ["CP5-1#", "CP5-2#"]
dialog = GenerateWeeklyReportDialog(line_mapping, api_config, parent=self, sorted_lines=sorted_lines)
dialog.exec()
```

## 依赖
- `requests`, `pathlib.Path`, `datetime.datetime`, `datetime.timedelta`
- PyQt6: `QDialog`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QMessageBox`, `QDateEdit`, `QListWidget`, `QListWidgetItem`, `QDate`, `Qt`

*索引更新时间: 2026-03-19*
