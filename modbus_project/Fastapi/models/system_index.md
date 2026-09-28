# models/system.py 代码索引

## 文件信息
- **路径**: `Fastapi/models/system.py`
- **类型**: 数据模型模块
- **用途**: 系统监控数据模型定义
- **规模**: 约47行代码

## 功能描述
定义系统监控相关的Pydantic数据模型，包括系统性能指标、Modbus监控指标和产线状态。

## 数据模型

### SystemMetricPoint
系统性能指标点
```python
class SystemMetricPoint(BaseModel):
    ts: str                    # 时间戳
    cpu_usage: float           # CPU使用率
    memory_usage: float        # 内存使用率
    memory_used_gb: float      # 内存使用GB
    swap_usage: float          # Swap使用率
    disk_usage: float          # 磁盘使用率
    uptime_hours: float        # 运行时间（小时）
    process_count: int         # 进程数
    load_1min: float           # 1分钟负载
    network_sent_mbps: float   # 网络发送Mbps
    network_recv_mbps: float   # 网络接收Mbps
```

### ModbusMonitorPoint
Modbus监控指标点
```python
class ModbusMonitorPoint(BaseModel):
    ts: str                              # 时间戳
    data_buffer_size: int               # 数据缓冲区大小
    collection_cycles: int              # 采集周期数
    data_points_total: int              # 数据点总数
    device_read_errors: int             # 设备读取错误数
    db_insert_success: int              # 数据库插入成功数
    db_insert_failures: int             # 数据库插入失败数
    active_devices: int                 # 活跃设备数
    buffer_full_alerts: int             # 缓冲区满告警数
    devices_online: int                 # 在线设备数
    avg_collection_time: float          # 平均采集时间
    data_insert_rate: float             # 数据插入速率
    deduplication_skip_rate: float      # 去重跳过率
    deduplication_skipped: int          # 去重跳过数
    deduplication_stored: int           # 去重存储数
    deduplication_cache_size: int       # 去重缓存大小
    global_deduplication_skip_rate: float    # 全局去重跳过率
    global_deduplication_skipped: int        # 全局去重跳过数
    global_deduplication_stored: int         # 全局去重存储数
    global_deduplication_device_count: int   # 全局去重设备数
```

### LineStatus
产线状态
```python
class LineStatus(BaseModel):
    name: str        # 产线名称
    status: str      # 状态: running | warning | down
    uptime: float    # 运行时间百分比
    output: float    # 产出数量
```

## 状态说明

### LineStatus.status 取值
- `running` - 正常运行
- `warning` - 警告状态
- `down` - 停机状态

## 数据来源

### SystemMetricPoint
数据表：`system_monitor`

### ModbusMonitorPoint
数据表：`modbus_monitor`

### LineStatus
目前为模拟数据，可从其他数据源获取

## 依赖
- `pydantic.BaseModel`

## 使用示例
```python
from models.system import SystemMetricPoint, ModbusMonitorPoint, LineStatus

# 系统指标
metric = SystemMetricPoint(
    ts="2024-01-15T10:30:00Z",
    cpu_usage=45.5,
    memory_usage=60.2,
    memory_used_gb=8.5,
    # ... 其他字段
)

# 产线状态
line = LineStatus(
    name="CP5-1#",
    status="running",
    uptime=92.5,
    output=1280
)
```

*索引更新时间: 2026-03-19*
