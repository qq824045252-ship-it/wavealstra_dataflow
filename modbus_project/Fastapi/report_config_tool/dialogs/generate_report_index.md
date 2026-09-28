# report_config_tool/dialogs/generate_report.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/generate_report.py`
- **类型**: 对话框模块
- **用途**: 通用报表生成对话框
- **行数**: 540行

## 功能描述
提供通用报表生成功能的对话框界面，支持自定义时间范围、产线选择、CSV/PDF导出格式，通过HTTP请求调用FastAPI后端生成报表。

## 类: GenerateReportDialog(QDialog)

### 初始化
```python
def __init__(self, line_mapping: dict, api_server_config=None, parent=None)
```

**参数：**
- `line_mapping` - 产线名称到数据库表的映射字典
- `api_server_config` - API服务器配置 `{"ip": ..., "port": ...}`（默认 `127.0.0.1:8000`）
- `parent` - 父窗口

**窗口属性：**
- 标题: "生成报表"
- 位置/尺寸: `(200, 200, 500, 450)`

### 实例属性
- `self.line_mapping` - 产线映射字典
- `self.task_id` - 任务ID（初始化为None）
- `self.api_server_config` - API服务器配置
- `self.api_base_url` - API基础URL
- `self.output_dirs` - 输出目录列表（从 `report_config.json` 加载）
- `self.line_checkboxes` - 产线复选框字典 `{friendly_name: QCheckBox}`
- `self.format_csv` / `self.format_pdf` - 格式复选框
- `self.start_time` / `self.end_time` - QDateTimeEdit 时间选择器
- `self.status_label` - 状态标签
- `self.generate_btn` - 生成按钮

### 界面组件

#### 产线选择 (QGroupBox "选择产线")
- 每个产线一个 QCheckBox（默认全选）
- 全选/全不选按钮

#### 时间范围 (QGroupBox "时间范围")
- 开始时间 (QDateTimeEdit，日历弹出，格式 `yyyy-MM-dd HH:mm:ss`)
- 结束时间 (QDateTimeEdit)
- 快捷选择: 今天、昨天、本周、本月

#### 导出格式 (QGroupBox "导出格式")
- CSV 复选框（默认选中）
- PDF 复选框（默认未选中）

#### 状态显示
- QLabel 显示当前状态（就绪/正在生成/成功/失败）

### 方法

#### 时间设置
```python
def set_today(self)          # 设置为今天 00:00:00 ~ 23:59:59
def set_yesterday(self)      # 设置为昨天 00:00:00 ~ 23:59:59
def set_this_week(self)      # 设置为本周一 00:00:00 ~ 当前时间
def set_this_month(self)     # 设置为本月1日 00:00:00 ~ 当前时间
```

#### 产线选择
```python
def set_all_checked(self, checked: bool)   # 全选/全不选
def get_selected_tables(self) -> list      # 获取选中的产线数据库表名（带缺失映射警告）
```

#### 输出目录管理
```python
def _load_output_dirs(self) -> list                          # 从 report_config.json 加载输出目录列表（兼容旧格式）
def _save_file_to_all_dirs(self, source_file, subdir) -> list        # 将文件复制到所有配置的输出目录
def _save_file_to_all_dirs_with_filename(self, source_file, subdir, filename) -> list  # 指定文件名复制
```

#### 报表生成
```python
def generate_report(self)    # 生成报表（调用 /api/reports/export API）
```
- 生成CSV: POST `/api/reports/export` (format="csv", async_mode=False, timeout=120s, stream=True)
- 生成PDF: POST `/api/reports/export` (format="pdf", async_mode=False, timeout=600s)
- 支持 `Content-Disposition` 文件名解析（URL解码、RFC 5987 UTF-8编码）
- 文件保存到临时文件后复制到所有配置的输出目录
- 成功后提示打开报表目录

## 使用示例
```python
from report_config_tool.dialogs import GenerateReportDialog

line_mapping = {"CP5-1#": "cp5_1", "CP5-2#": "cp5_2"}
api_config = {"ip": "127.0.0.1", "port": 8000}

dialog = GenerateReportDialog(line_mapping, api_config, parent=self)
dialog.exec()
```

## 依赖
- `json`, `requests`, `pathlib.Path`, `datetime.datetime`, `shutil`, `tempfile`, `urllib.parse.unquote`
- PyQt6: `QDialog`, `QVBoxLayout`, `QHBoxLayout`, `QFormLayout`, `QLabel`, `QPushButton`, `QCheckBox`, `QGroupBox`, `QMessageBox`, `QDateTimeEdit`, `QDateTime`, `QTime`, `QDate`

*索引更新时间: 2026-03-19*
