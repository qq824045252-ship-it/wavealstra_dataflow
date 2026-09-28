# report_config_tool/main_window.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/main_window.py`
- **类型**: 主窗口模块
- **用途**: 报表服务配置工具主窗口
- **行数**: 1074行

## 功能描述
报表服务配置工具的主应用程序窗口，使用PyQt6构建。提供基本配置、产线选择（可拖动排序）、报表调度配置、报表内容编辑、连接测试等功能。

## 主类: ReportConfigTool(QMainWindow)

### 初始化
```python
def __init__(self):
    self.setWindowTitle("报表服务配置工具")
    self.setGeometry(100, 100, 800, 700)

    # 配置文件路径（支持 frozen/打包模式）
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).parent
    else:
        app_dir = Path(__file__).parent.parent
    self.config_file = app_dir / "report_config.json"
    self.db_query_config_file = app_dir / "db_query_config.json"

    # 加载产线映射和API配置
    self.line_mapping = self.load_line_mapping_from_db_config()
    self.api_server_config = self.load_api_server_config()

    self.create_widgets()
    self.load_config()
```

### 实例属性
- `self.config_file` - 报表配置文件路径 (`report_config.json`)
- `self.db_query_config_file` - 数据库查询配置文件路径 (`db_query_config.json`)
- `self.line_mapping` - 产线名称 -> 数据库表名映射字典
- `self.api_server_config` - API服务器配置 `{"ip": ..., "port": ...}`
- `self.report_content_configs` - 每个产线的详细报表配置 `{ db_table: { "csv": {...}, "pdf": {...} } }`
- `self.output_dir_list` - 输出目录列表控件 (QListWidget)
- `self.line_list` - 产线列表控件 (QListWidget，支持拖动排序和复选框)
- `self.enable_csv` / `self.enable_pdf` - 报表格式复选框
- `self.enable_daily` / `self.enable_weekly` / `self.enable_monthly` / `self.enable_yearly` - 报表调度启用复选框
- `self.daily_hour` / `self.daily_minute` 等 - 调度时间 QSpinBox 控件

### 界面组件

#### 1. 基本配置 (QGroupBox)
- 报表输出目录列表 (QListWidget，支持多个目录冗余备份)
- 目录操作按钮: 添加目录、删除目录、浏览添加
- 报表格式选择: CSV / PDF 复选框

#### 2. 产线选择 (QGroupBox "产线选择（可拖动排序）")
- 可拖动排序的产线列表 (QListWidget，InternalMove模式)
- 复选框选择各产线
- 全选/全不选/上移/下移按钮
- 操作按钮: 编辑选中产线的CSV、编辑选中产线的PDF、预览选中产线

#### 3. 报表调度配置 (QGroupBox，QGridLayout)
- 日报: 启用复选框 + 每天HH:MM生成
- 周报: 启用复选框 + 每周日HH:MM生成
- 月报: 启用复选框 + 每月最后一天HH:MM生成
- 年报: 启用复选框 + 每年12月31日HH:MM生成

#### 4. 操作按钮 (QGroupBox，QGridLayout 2行4列)
- 第一行: 生成日报、生成周报、生成月报、生成年报
- 第二行: 测试连接、保存配置、加载配置、重置默认
- 退出按钮（单独一行居中）

## 主要方法

### 配置管理
- `save_config()` - 保存配置到 `report_config.json` (JSON格式，版本1.0)
- `load_config()` - 从 `report_config.json` 加载配置（兼容旧格式 output_dir -> output_dirs）
- `reset_config()` - 重置为默认配置（带确认对话框）
- `load_line_mapping_from_db_config()` - 从 `db_query_config.json` 加载产线映射（优先 `line_to_sub_table_mapping`，自动补充 `tables` 和 `merged_tables`）
- `load_api_server_config()` - 从 `db_query_config.json` 加载API服务器配置（自动将 `0.0.0.0` 转为 `127.0.0.1`）
- `get_default_report_content()` - 返回默认报表内容配置（支持多页 pages 和旧版 columns/calculations）

### 界面操作
- `create_widgets()` - 创建所有界面控件
- `add_output_dir()` - 手动添加输出目录（QInputDialog）
- `remove_output_dir()` - 删除选中的输出目录（带确认，至少保留一个）
- `browse_and_add_output_dir()` - 浏览文件夹并添加目录
- `get_output_dirs()` -> list - 获取所有输出目录列表
- `set_output_dirs(dirs)` - 设置输出目录列表
- `set_all_lines_checked(checked: bool)` - 设置所有产线选中/取消状态
- `move_line_item_up()` - 上移选中产线
- `move_line_item_down()` - 下移选中产线
- `get_selected_line_name()` -> str|None - 获取当前选中产线名称
- `get_selected_lines()` -> list - 获取选中产线的数据库表名列表（按列表顺序）
- `get_sorted_lines()` -> list - 获取当前排序的产线友好名称列表

### 对话框调用
- `test_connection()` - 测试连接（执行基础健康检查+功能性测试，显示 ConnectionTestDialog）
- `open_generate_daily_report_dialog()` - 打开日报生成对话框 (GenerateDailyReportDialog)
- `open_generate_weekly_report_dialog()` - 打开周报生成对话框 (GenerateWeeklyReportDialog)
- `open_generate_monthly_report_dialog()` - 打开月报生成对话框 (GenerateMonthlyReportDialog)
- `open_generate_yearly_report_dialog()` - 打开年报生成对话框 (GenerateYearlyReportDialog)
- `open_report_preview(line_name)` - 打开报表预览对话框 (ReportPreviewDialog)
- `open_report_content_editor(line_name, format_type="csv")` - 打开报表内容编辑器 (ReportContentEditorDialog，支持csv/pdf分离配置)
- `open_selected_line_csv_editor()` - 打开选中产线的CSV编辑器
- `open_selected_line_pdf_editor()` - 打开选中产线的PDF编辑器
- `open_selected_line_preview()` - 打开选中产线的预览

### 连接测试详情
`test_connection()` 方法执行以下测试:
- **基础测试** (critical=True): 服务健康检查 `/health`、数据库状态 `/api/db/status`
- **功能测试** (critical=False): 配置信息 `/api/config/info`、数据表列表 `/api/production/tables`、系统信息 `/api/system/server-info`、列元数据、数据查询、报表导出API

## 顶层函数

### main()
```python
def main():
    app = QApplication(sys.argv)
    window = ReportConfigTool()
    window.show()
    sys.exit(app.exec())
```

## 依赖
- `sys`, `json`, `logging`, `requests`, `pathlib.Path`, `datetime.datetime`
- PyQt6: `QMainWindow`, `QWidget`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QMessageBox`, `QLineEdit`, `QSpinBox`, `QGridLayout`, `QFileDialog`, `QApplication`, `QListWidget`, `QListWidgetItem`, `QAbstractItemView`, `Qt`, `QTimer`, `QFont`
- `report_config_tool.dialogs`: `ConnectionTestDialog`, `GenerateReportDialog`, `GenerateDailyReportDialog`, `GenerateWeeklyReportDialog`, `GenerateMonthlyReportDialog`, `GenerateYearlyReportDialog`, `ReportPreviewDialog`, `ReportContentEditorDialog`

## 配置文件
- `report_config.json` - 报表配置（输出目录、产线选择、调度配置、报表内容）
- `db_query_config.json` - 数据库查询配置（产线映射、API服务器地址）

*索引更新时间: 2026-03-19*
