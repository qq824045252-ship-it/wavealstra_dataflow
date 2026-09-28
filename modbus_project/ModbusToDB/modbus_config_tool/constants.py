# constants.py - 常量定义
"""Modbus配置工具常量定义"""

# 配置文件名
CONFIG_FILE = "modbus_config.json"

# 样式常量
STYLE_HINT = "color: #666; font-size: 12px;"
STYLE_SUCCESS = "background-color: #4CAF50; color: white;"
STYLE_INFO = "background-color: #2196F3; color: white;"
STYLE_WARNING = "color: #ff9800; font-weight: bold; background-color: #fff3cd; padding: 10px;"
STYLE_EXPLANATION = "color: #444; font-size: 12px; padding: 10px; background-color: #f0f8ff; border-radius: 4px;"

# 条件类型映射
CONDITION_TYPE_CN_TO_EN = {
    "变化时": "change", "等于": "equal", "不等于": "not_equal",
    "大于": "greater", "小于": "less", "大于等于": "greater_equal", "小于等于": "less_equal"
}
CONDITION_TYPE_EN_TO_CN = {v: k for k, v in CONDITION_TYPE_CN_TO_EN.items()}

# 数据类型分类
NUMERIC_TYPES = ("INT16", "INT32", "UINT16", "UINT32", "FLOAT32", "FLOAT64")
STRING_TYPES = ("STRING", "RAW_BYTES")

# 设备信息字段列表
DEVICE_INFO_FIELDS = ["device_name", "device_type", "location", "description", "manufacturer", "model", "group_name"]

# 采样间隔配置
SAMPLE_INTERVAL_FIELD = "sample_interval"
DEFAULT_SAMPLE_INTERVAL = 1.0  # 默认采样间隔（秒）
MIN_SAMPLE_INTERVAL = 0.1  # 最小采样间隔（秒）
MAX_SAMPLE_INTERVAL = 3600  # 最大采样间隔（秒，1小时）
