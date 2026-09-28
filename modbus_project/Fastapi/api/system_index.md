# api/system.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/system.py`
- **类型**: API路由模块
- **用途**: 系统监控API
- **规模**: 约389行代码

## 功能描述
提供系统性能监控和Modbus采集监控的API。支持浏览器HTML渲染和JSON两种响应格式。

## API端点

### 1. 获取服务器信息
```python
@system_router.get("/server-info")
async def get_server_info()
```
**返回内容：**
- 服务器base_url
- API服务器配置（ip, port）
- 数据库配置（ip, port）
- 产线映射关系（line_to_sub_table_mapping）

### 2. 获取系统性能指标
```python
@system_router.get("/metrics/system")
async def get_system_metrics(request: Request, format: str = None)
```
**数据表：** system_monitor

浏览器访问时自动返回HTML表格页面，支持`?format=json`强制JSON

**指标包括：**
- CPU使用率 (cpu_usage)
- 内存使用率 (memory_usage)
- 内存使用GB (memory_used_gb)
- Swap使用率 (swap_usage)
- 磁盘使用率 (disk_usage)
- 运行时间 (uptime_hours)
- 进程数 (process_count)
- 1分钟负载 (load_1min)
- 网络发送Mbps (network_sent_mbps)
- 网络接收Mbps (network_recv_mbps)

### 3. 获取Modbus监控指标
```python
@system_router.get("/metrics/modbus")
async def get_modbus_monitor(request: Request, format: str = None)
```
**数据表：** modbus_monitor

浏览器访问时自动返回HTML表格页面，支持`?format=json`强制JSON

**指标包括：**
- 数据缓冲区大小 (data_buffer_size)
- 采集周期数 (collection_cycles)
- 数据点总数 (data_points_total)
- 设备读取错误数 (device_read_errors)
- 数据库插入成功数 (db_insert_success)
- 数据库插入失败数 (db_insert_failures)
- 活跃设备数 (active_devices)
- 缓冲区满告警数 (buffer_full_alerts)
- 在线设备数 (devices_online)
- 平均采集时间 (avg_collection_time)
- 数据插入速率 (data_insert_rate)
- 去重跳过率 (deduplication_skip_rate)
- 去重跳过数 (deduplication_skipped)
- 去重存储数 (deduplication_stored)
- 去重缓存大小 (deduplication_cache_size)
- 全局去重跳过率 (global_deduplication_skip_rate)
- 全局去重跳过数 (global_deduplication_skipped)
- 全局去重存储数 (global_deduplication_stored)
- 全局去重设备数 (global_deduplication_device_count)

## 核心函数

### query_system_metrics
```python
def query_system_metrics(cfg: AppConfig) -> List[SystemMetricPoint]
```
查询system_monitor表数据，返回时间正序排列

### query_modbus_monitor
```python
def query_modbus_monitor(cfg: AppConfig) -> List[ModbusMonitorPoint]
```
查询modbus_monitor表数据，返回时间正序排列

### build_mock_line_status
```python
def build_mock_line_status() -> List[LineStatus]
```
**产线：**
- CP5_1#: running, uptime=92, output=1280
- CP5-2#: warning, uptime=76, output=1030
- cp5-3#: running, uptime=88, output=1190
- cp3: down, uptime=35, output=420

## 辅助函数

### 浏览器请求检测
```python
def is_browser_request(request: Request) -> bool
```

### HTML页面生成
```python
def generate_metrics_html(data: list, title: str, metric_type: str) -> str
```
支持 metric_type="system" 和 metric_type="modbus" 两种字段布局，HTML表格最多显示最近50条记录

## 数据模型

### SystemMetricPoint
```python
class SystemMetricPoint(BaseModel):
    ts: str
    cpu_usage: float
    memory_usage: float
    memory_used_gb: float
    swap_usage: float
    disk_usage: float
    uptime_hours: float
    process_count: int
    load_1min: float
    network_sent_mbps: float
    network_recv_mbps: float
```

### ModbusMonitorPoint
```python
class ModbusMonitorPoint(BaseModel):
    ts: str
    data_buffer_size: int
    collection_cycles: int
    data_points_total: int
    device_read_errors: int
    db_insert_success: int
    db_insert_failures: int
    active_devices: int
    buffer_full_alerts: int
    devices_online: int
    avg_collection_time: float
    data_insert_rate: float
    deduplication_skip_rate: float
    deduplication_skipped: int
    deduplication_stored: int
    deduplication_cache_size: int
    global_deduplication_skip_rate: float
    global_deduplication_skipped: int
    global_deduplication_stored: int
    global_deduplication_device_count: int
```

### LineStatus
```python
class LineStatus(BaseModel):
    name: str
    status: str  # running | warning | down
    uptime: float
    output: float
```

## 依赖
- `logging`, `random`
- `datetime.datetime, timedelta`
- `fastapi.HTTPException, Request`
- `fastapi.responses.HTMLResponse`
- `models.system.SystemMetricPoint, ModbusMonitorPoint, LineStatus`
- `models.config.AppConfig`
- `services.config.load_config`
- `services.database.get_tdengine_connection`

*索引更新时间: 2026-03-19*
