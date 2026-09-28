"""
配置常量和默认值
"""

import sys
from pathlib import Path

def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_app_dir()

# 配置文件路径 (使用绝对路径，解决无弹窗/后台运行时无法找到文件的问题)
CONFIG_FILE = str(BASE_DIR / "db_query_config.json")

DEFAULT_CONFIG = {
    "version": "2.0",
    "last_modified": "",
    "database": {
        "ip": "192.0.2.50",
        "port": 6030,
        "database_name": "modbusdb"
    },
    "tables": [],
    "merged_tables": [],  # 新增：合并表配置
    "line_to_sub_table_mapping": {  # 新增：产线名称到子表的映射
        "d_127_0_0_1_5020": "cp5_1",  # 示例映射
        "d_127_0_0_1_5021": "cp5_2",
        "d_127_0_0_1_5022": "cp5_3",
        "d_127_0_0_1_5023": "cp3",
        "d_127_0_0_1_5024": "ssp1",
        "d_127_0_0_1_5025": "ssp2",
        "d_127_0_0_1_5026": "pbp",
        "d_127_0_0_1_5027": "thf"
    }
}
