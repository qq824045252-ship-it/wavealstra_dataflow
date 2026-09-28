"""系统监控数据模型"""

from pydantic import BaseModel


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


class LineStatus(BaseModel):
    name: str
    status: str  # running | warning | down
    uptime: float
    output: float
