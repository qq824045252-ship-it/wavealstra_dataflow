# report_config_tool/__init__.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/__init__.py`
- **类型**: 包初始化文件
- **用途**: 报表服务GUI配置工具包初始化
- **行数**: 38行

## 功能描述
报表服务GUI配置工具的初始化模块，用于配置自动报表生成的参数，生成JSON配置文件，使用PyQt6构建。

## 使用方式

### 方法1: 直接运行
```bash
python -m report_config_tool
```

### 方法2: 导入主函数
```python
from report_config_tool import main
main()
```

### 方法3: 导入主窗口类
```python
from report_config_tool import ReportConfigTool
```

## 导出内容

### 主类和函数
- `ReportConfigTool` - 报表配置工具主窗口类（来自 `.main_window`）
- `main` - 主函数（来自 `.main_window`）

### 对话框类
- `ConnectionTestDialog` - 连接测试对话框
- `GenerateReportDialog` - 报表生成对话框
- `ReportPreviewDialog` - 报表预览对话框
- `ReportAnalyticsDialog` - 报表分析对话框
- `FormulaInputDialog` - 公式输入对话框
- `ReportContentEditorDialog` - 报表内容编辑器对话框

## __all__ 定义
```python
__all__ = [
    'ReportConfigTool',
    'main',
    'ConnectionTestDialog',
    'GenerateReportDialog',
    'ReportPreviewDialog',
    'ReportAnalyticsDialog',
    'FormulaInputDialog',
    'ReportContentEditorDialog'
]
```

## 依赖模块
- `.main_window` - 导入 `ReportConfigTool`, `main`
- `.dialogs` - 导入 `ConnectionTestDialog`, `GenerateReportDialog`, `ReportPreviewDialog`, `ReportAnalyticsDialog`, `FormulaInputDialog`, `ReportContentEditorDialog`

## 配置文件
- `report_config.json` - 报表配置文件
- `db_query_config.json` - 数据库查询配置

## 技术栈
- PyQt6
- JSON配置

*索引更新时间: 2026-03-19*
