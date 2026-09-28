# services/__init__.py 代码索引

## 文件信息
- **路径**: `Fastapi/services/__init__.py`
- **类型**: 服务层包初始化
- **用途**: 服务层包初始化，导出所有服务
- **规模**: 约18行代码

## 功能描述
服务层包的初始化模块，导出所有服务功能和常量。

## 导出内容

### 配置服务
- `load_config` - 加载应用配置
- `CONFIG_PATH` - 配置文件路径
- `THRESHOLD_CONFIG_DIR` - 阈值配置目录

### 数据库服务
- `get_tdengine_connection` - 获取TDengine连接

### 告警监控服务
- `start_alert_monitor` - 启动告警监控
- `stop_alert_monitor` - 停止告警监控
- `init_alert_table` - 初始化告警表

### 报表调度服务
- `start_report_scheduler` - 启动报表调度器
- `stop_report_scheduler` - 停止报表调度器

## __all__ 定义
```python
__all__ = [
    'load_config',
    'CONFIG_PATH',
    'THRESHOLD_CONFIG_DIR',
    'get_tdengine_connection',
    'start_alert_monitor',
    'stop_alert_monitor',
    'init_alert_table',
    'start_report_scheduler',
    'stop_report_scheduler',
]
```

## 依赖模块
- `.config`
- `.database`
- `.alert_monitor`
- `.report_scheduler`

## 使用示例
```python
from services import (
    load_config,
    get_tdengine_connection,
    start_alert_monitor,
    stop_alert_monitor,
    start_report_scheduler,
    stop_report_scheduler
)

# 加载配置
cfg = load_config()

# 获取数据库连接
conn = get_tdengine_connection(cfg.database)

# 启动服务
start_alert_monitor()
start_report_scheduler()

# 停止服务
stop_alert_monitor()
stop_report_scheduler()
```

*索引更新时间: 2026-03-19*
