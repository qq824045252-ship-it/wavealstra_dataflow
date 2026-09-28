# services/config.py 代码索引

## 文件信息
- **路径**: `Fastapi/services/config.py`
- **类型**: 服务模块
- **用途**: 配置管理服务
- **规模**: 约28行代码

## 功能描述
提供应用配置的加载和管理功能。

## 常量定义

### 应用目录
```python
def get_app_dir() -> pathlib.Path:
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).parent
    return pathlib.Path(__file__).resolve().parent.parent
```

### 配置文件路径
```python
BASE_DIR = get_app_dir()
CONFIG_PATH = BASE_DIR / "db_query_config.json"
THRESHOLD_CONFIG_DIR = BASE_DIR / "threshold_configs"
```

## 主要函数

### load_config
加载应用配置
```python
def load_config() -> AppConfig:
    """加载应用配置"""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Config not found: {CONFIG_PATH}")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    return AppConfig(**raw)
```

**返回：** `AppConfig` Pydantic模型实例

**异常：**
- `FileNotFoundError` - 配置文件不存在

## 阈值配置目录
```python
THRESHOLD_CONFIG_DIR.mkdir(exist_ok=True)
```
自动创建阈值配置目录（如果不存在）。

## 使用示例
```python
from services.config import load_config, get_app_dir, THRESHOLD_CONFIG_DIR

# 加载配置
cfg = load_config()

# 获取应用目录
app_dir = get_app_dir()

# 阈值配置文件路径
threshold_file = THRESHOLD_CONFIG_DIR / "cp5_1_threshold.json"
```

## 配置文件格式

### db_query_config.json
```json
{
    "version": "2.0",
    "last_modified": "2024-01-15 10:30:00",
    "database": {
        "ip": "192.0.2.50",
        "port": 6030,
        "database_name": "modbusdb"
    },
    "api_server": {
        "ip": "127.0.0.1",
        "port": 8000
    },
    "tables": [...],
    "merged_tables": [...],
    "line_to_sub_table_mapping": {...}
}
```

## 依赖
- `json`, `pathlib`, `sys`
- `models.config.AppConfig`

## PyInstaller支持
```python
if getattr(sys, "frozen", False):
    # PyInstaller打包后的路径处理
    return pathlib.Path(sys.executable).parent
```

*索引更新时间: 2026-03-19*
