# report_config_tool/dialogs/report_preview.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/report_preview.py`
- **类型**: 对话框模块
- **用途**: 报表预览和数据分析对话框
- **行数**: 327行

## 功能描述
提供报表预览功能（数据查询和表格展示）和数据分析功能（趋势、统计、异常检测、对比分析，开发中）的两个对话框。

## 类1: ReportPreviewDialog(QDialog)

### 初始化
```python
def __init__(self, line_mapping: dict, api_server_config=None, parent=None)
```

**参数：**
- `line_mapping` - 产线名称到数据库表的映射字典
- `api_server_config` - API服务器配置（默认 `127.0.0.1:8000`）
- `parent` - 父窗口

**窗口属性：**
- 标题: "预览报表"
- 位置/尺寸: `(150, 150, 1200, 700)`

### 实例属性
- `self.line_mapping` - 产线映射字典
- `self.api_server_config` - API服务器配置
- `self.api_base_url` - API基础URL
- `self.line_combo` - 产线下拉选择 (QComboBox)
- `self.start_time` / `self.end_time` - 时间选择器 (QDateTimeEdit)
- `self.result_table` - 结果表格 (QTableWidget，交替行色)
- `self.stat_label` - 统计信息标签
- `self.status_label` - 状态标签

### 界面组件

#### 左侧面板 - 查询选项 (QGroupBox, QSplitter 300px)
- 产线选择 (QComboBox)
- 时间范围 (QDateTimeEdit，格式 `yyyy-MM-dd HH:mm:ss`)
- 快捷时间选择: 今天、昨天、本周
- 查询数据按钮（最小高度40px）
- 状态标签

#### 右侧面板 - 查询结果 (QGroupBox, QSplitter 900px)
- QTableWidget 数据表格（交替行色）
- 统计信息标签（共 N 行, M 列）

### 方法

#### 时间设置
```python
def set_today(self)        # 设置为今天 00:00:00 ~ 23:59:59
def set_yesterday(self)    # 设置为昨天 00:00:00 ~ 23:59:59
def set_this_week(self)    # 设置为本周一 00:00:00 ~ 当前时间
```

#### 数据查询
```python
def query_data(self)       # 查询报表数据
```
- 调用 GET `/api/production/data?sub_table={db_table}&limit=1000`
- 超时: 60秒
- 转换数据格式为 `{line_name: {"data": [...], "columns": [...]}}`

#### 数据显示
```python
def display_data(self, data: dict, line_name: str)
```
- 在 QTableWidget 中填充数据
- 自动调整列宽 (ResizeToContents)
- 更新统计信息

---

## 类2: ReportAnalyticsDialog(QDialog)

### 初始化
```python
def __init__(self, line_mapping: dict, parent=None)
```

**窗口属性：**
- 标题: "数据分析"
- 位置/尺寸: `(150, 150, 1000, 600)`

### 界面组件

#### 分析类型选择 (QGroupBox "分析类型")
- QComboBox: "趋势分析", "统计汇总", "异常检测", "对比分析"

#### 参数设置 (QGroupBox "参数设置")
- 产线选择 (QComboBox)
- 开始时间 (QDateTimeEdit，默认7天前)
- 结束时间 (QDateTimeEdit，默认当前)

#### 分析结果 (QGroupBox "分析结果")
- QTableWidget 结果表格（交替行色）

### 方法
```python
def run_analysis(self)     # 执行分析（当前为占位，显示"数据分析功能开发中..."）
```

## 使用示例
```python
from report_config_tool.dialogs import ReportPreviewDialog, ReportAnalyticsDialog

# 预览报表
preview_dialog = ReportPreviewDialog(line_mapping, api_config, parent=self)
preview_dialog.exec()

# 数据分析
analytics_dialog = ReportAnalyticsDialog(line_mapping, parent=self)
analytics_dialog.exec()
```

## 依赖
- `requests`, `json`, `pathlib.Path`, `datetime.datetime`
- PyQt6: `QDialog`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QMessageBox`, `QDateTimeEdit`, `QTableWidget`, `QTableWidgetItem`, `QComboBox`, `QHeaderView`, `QSplitter`, `QDateTime`, `QTime`, `QDate`, `Qt`

*索引更新时间: 2026-03-19*
