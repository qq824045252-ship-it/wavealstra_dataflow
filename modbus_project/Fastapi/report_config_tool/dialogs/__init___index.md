# report_config_tool/dialogs/__init__.py 代码索引

## 文件信息
- **路径**: `Fastapi/report_config_tool/dialogs/__init__.py`
- **类型**: 对话框包初始化
- **用途**: 报表配置工具对话框模块初始化
- **行数**: 27行

## 功能描述
报表配置工具所有对话框类的导出模块。

## 导出对话框类

### 连接测试
- `ConnectionTestDialog` - 连接测试结果对话框

### 报表生成
- `GenerateReportDialog` - 通用报表生成对话框
- `GenerateDailyReportDialog` - 日报生成对话框
- `GenerateWeeklyReportDialog` - 周报生成对话框
- `GenerateMonthlyReportDialog` - 月报生成对话框
- `GenerateYearlyReportDialog` - 年报生成对话框

### 报表预览
- `ReportPreviewDialog` - 报表预览对话框
- `ReportAnalyticsDialog` - 报表分析对话框

### 报表编辑
- `FormulaInputDialog` - 公式输入对话框
- `ReportContentEditorDialog` - 报表内容编辑器对话框

## __all__ 定义
```python
__all__ = [
    'ConnectionTestDialog',
    'GenerateReportDialog',
    'GenerateDailyReportDialog',
    'GenerateWeeklyReportDialog',
    'GenerateMonthlyReportDialog',
    'GenerateYearlyReportDialog',
    'ReportPreviewDialog',
    'ReportAnalyticsDialog',
    'FormulaInputDialog',
    'ReportContentEditorDialog'
]
```

## 导入来源
- `.connection_test` -> `ConnectionTestDialog`
- `.generate_report` -> `GenerateReportDialog`
- `.generate_daily_report` -> `GenerateDailyReportDialog`
- `.generate_weekly_report` -> `GenerateWeeklyReportDialog`
- `.generate_monthly_report` -> `GenerateMonthlyReportDialog`
- `.generate_yearly_report` -> `GenerateYearlyReportDialog`
- `.report_preview` -> `ReportPreviewDialog`, `ReportAnalyticsDialog`
- `.formula_input` -> `FormulaInputDialog`
- `.report_content_editor` -> `ReportContentEditorDialog`

## 使用示例
```python
from report_config_tool.dialogs import (
    ConnectionTestDialog,
    GenerateReportDialog,
    FormulaInputDialog
)

# 使用对话框
dialog = ConnectionTestDialog(results, success_count, total_count, test_details)
dialog.exec()
```

## 相关文件
- `Fastapi/report_config_tool/dialogs/connection_test.py`
- `Fastapi/report_config_tool/dialogs/generate_report.py`
- `Fastapi/report_config_tool/dialogs/generate_daily_report.py`
- `Fastapi/report_config_tool/dialogs/generate_weekly_report.py`
- `Fastapi/report_config_tool/dialogs/generate_monthly_report.py`
- `Fastapi/report_config_tool/dialogs/generate_yearly_report.py`
- `Fastapi/report_config_tool/dialogs/report_preview.py`
- `Fastapi/report_config_tool/dialogs/formula_input.py`
- `Fastapi/report_config_tool/dialogs/report_content_editor.py`

*索引更新时间: 2026-03-19*
