# config_tool/config.py 代码索引

## 文件信息
- **路径**: `Fastapi/config_tool/config.py`
- **类型**: 配置文件
- **用途**: 配置常量和默认值定义
- **行数**: 38行

## 功能描述
定义数据库查询配置工具使用的常量和默认配置。

## 函数定义

### get_app_dir()
```python
def get_app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent
```
根据运行环境（打包后或开发模式）返回应用根目录。打包后使用可执行文件所在目录，开发模式使用源码上级目录。

## 常量定义

### 基础路径
```python
BASE_DIR = get_app_dir()
```

### 配置文件路径
```python
CONFIG_FILE = str(BASE_DIR / "db_query_config.json")
```
使用绝对路径，解决无弹窗/后台运行时无法找到文件的问题。

### 默认配置
```python
DEFAULT_CONFIG = {
    "version": "2.0",
    "last_modified": "",
    "database": {
        "ip": "192.0.2.50",
        "port": 6030,
        "database_name": "modbusdb"
    },
    "tables": [],
    "merged_tables": [],
    "line_to_sub_table_mapping": {
        "d_127_0_0_1_5020": "cp5_1",
        "d_127_0_0_1_5021": "cp5_2",
        "d_127_0_0_1_5022": "cp5_3",
        "d_127_0_0_1_5023": "cp3",
        "d_127_0_0_1_5024": "ssp1",
        "d_127_0_0_1_5025": "ssp2",
        "d_127_0_0_1_5026": "pbp",
        "d_127_0_0_1_5027": "thf"
    }
}
```

## 配置项说明

### 数据库配置
| 字段 | 默认值 | 说明 |
|------|--------|------|
| ip | 192.0.2.50 | TDengine服务器IP |
| port | 6030 | TDengine端口 |
| database_name | modbusdb | 数据库名称 |

### 产线映射
定义设备地址到产线名称的映射关系：
- d_127_0_0_1_5020 → cp5_1 (CP5-1#)
- d_127_0_0_1_5021 → cp5_2 (CP5-2#)
- d_127_0_0_1_5022 → cp5_3 (CP5-3#)
- d_127_0_0_1_5023 → cp3 (CP3)
- d_127_0_0_1_5024 → ssp1 (SSP1#)
- d_127_0_0_1_5025 → ssp2 (SSP2#)
- d_127_0_0_1_5026 → pbp (PBP)
- d_127_0_0_1_5027 → thf (THF)

## 依赖
- `sys`
- `pathlib.Path`

*索引更新时间: 2026-03-19*
