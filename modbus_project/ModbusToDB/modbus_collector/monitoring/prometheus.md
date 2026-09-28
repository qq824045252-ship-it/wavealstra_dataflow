# prometheus.py 功能说明

## 文件定位
Prometheus 指标监控模块，暴露 HTTP 服务供 Prometheus 抓取采集器和系统运行指标。

## 核心功能

### 1. 指标注册与防重复
- `get_or_create_metric()`: 获取已存在的指标或创建新指标
  - 先从 `REGISTRY` 查找，避免重复注册异常
  - 创建失败时回退查找
  - 未安装 `prometheus_client` 时返回 `None`

### 2. Modbus 采集指标（PrometheusMonitor 类）
- `data_buffer_size`: 数据缓冲区大小（Gauge）
- `collection_cycles_total`: 总采集轮次（Counter）
- `data_points_total`: 总数据点数（Counter）
- `device_read_errors_total`: 设备读取错误数（Counter）
- `db_insert_success_total`: 数据库插入成功次数（Counter）
- `db_insert_failures_total`: 数据库插入失败次数（Counter）
- `collection_duration_seconds`: 采集周期耗时（Histogram）
- `db_insert_duration_seconds`: 数据库插入耗时（Histogram）
- `active_devices`: 活跃设备数量（Gauge）
- `devices_online`: 在线设备数量（Gauge）
- `avg_collection_time`: 平均采集时间（Gauge）
- `data_insert_rate`: 数据插入速率（Gauge）
- `buffer_full_alerts_total`: 缓冲区满告警次数（Counter）

### 3. 去重相关指标
- `deduplication_skip_rate`: 数据去重跳过率（Gauge）
- `deduplication_skipped_total`: 去重跳过的总点数（Counter）
- `deduplication_stored_total`: 去重存储的总点数（Counter）
- `deduplication_cache_size`: 去重缓存大小（Gauge）

### 4. 全局去重指标
- `global_deduplication_skip_rate`: 全局去重跳过率（Gauge）
- `global_deduplication_skipped_total`: 全局去重跳过的总点数（Counter）
- `global_deduplication_stored_total`: 全局去重存储的总点数（Counter）
- `global_deduplication_device_count`: 启用全局去重的设备数量（Gauge）
- `global_deduplication_condition_hits`: 全局去重条件命中次数（Gauge，按寄存器标签）

### 5. HTTP 指标服务
- `start_metrics_server()`: 在后台线程启动 HTTP 服务（默认端口 8000）

### 6. 监控表初始化
- `initialize_monitor_tables()`: 在 TDengine 中创建监控表
  - `modbus_monitor`: Modbus 采集监控数据
  - `system_monitor`: 系统监控数据

### 7. 系统指标采集
- 可选集成 `SystemMetricsCollector`
- 后台线程每 10 秒采集一次系统指标

## 主要类
- `PrometheusMonitor`: 监控器主类

## 依赖
- prometheus_client（可选）
- psutil（可选，用于系统指标）
- taos
