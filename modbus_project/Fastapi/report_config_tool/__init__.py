"""
报表服务GUI配置工具
用于配置自动报表生成的参数，生成JSON配置文件
使用PyQt6构建

用法:
    # 方法1: 直接运行
    python -m report_config_tool
    
    # 方法2: 导入主函数
    from report_config_tool import main
    main()
    
    # 方法3: 导入主窗口类
    from report_config_tool import ReportConfigTool
"""

from .main_window import ReportConfigTool, main
from .dialogs import (
    ConnectionTestDialog,
    GenerateReportDialog,
    ReportPreviewDialog,
    ReportAnalyticsDialog,
    FormulaInputDialog,
    ReportContentEditorDialog
)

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
