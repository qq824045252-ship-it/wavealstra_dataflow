"""
数据库查询配置工具包
用于生成 db_query_config.json 文件
"""

from .main_window import DBQueryConfigTool
from .config import CONFIG_FILE, DEFAULT_CONFIG
from .dialogs import (
    ColumnConfigDialog,
    MappingConfigDialog,
    TableConfigDialog,
    MergeTablesDialog,
    DatabaseConfigDialog
)

__all__ = [
    'DBQueryConfigTool',
    'CONFIG_FILE',
    'DEFAULT_CONFIG',
    'ColumnConfigDialog',
    'MappingConfigDialog',
    'TableConfigDialog',
    'MergeTablesDialog',
    'DatabaseConfigDialog'
]
