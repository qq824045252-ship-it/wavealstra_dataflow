# system_metrics.py 功能说明

## 文件定位
系统指标采集模块，采集主机 CPU、内存、磁盘、网络等系统级指标并暴露给 Prometheus。

## 核心功能

### 1. CPU 指标
- `collect_cpu_metrics()`:
  - 每核 CPU 使用率百分比
  - 平均 CPU 使用率
  - CPU 频率（MHz，percpu）

### 2. 内存指标
- `collect_memory_metrics()`:
  - 内存使用率百分比
  - 已用内存字节数
  - 可用内存字节数
  - 交换内存使用率
  - 交换内存已用字节数

### 3. 磁盘指标
- `collect_disk_metrics()`:
  - 各分区使用率、已用、空闲字节数
  - 磁盘读写总字节数（Counter，差值递增）
  - 磁盘读写次数（Counter）

### 4. 网络指标
- `collect_network_metrics()`:
  - 各接口发送/接收字节数（Counter，差值递增）
  - 各接口发送/接收包数（Counter）

### 5. 系统指标
- `collect_system_metrics()`:
  - 系统运行时间（秒）
  - 系统启动时间戳
  - 进程数量
  - 线程数量
  - 1/5/15 分钟负载（Linux）

### 6. 容器检测
- `collect_container_metrics()`: 检测是否运行在 Docker/Container 环境中

### 7. 统一接口
- `collect_all_metrics()`: 一键采集所有系统指标
- `get_current_metrics_dict()`: 获取当前指标的字典形式（用于写入 TDengine）

## 主要类
- `SystemMetricsCollector`: 系统指标采集器

## 依赖
- psutil（可选，未安装时所有采集函数为空操作）
- prometheus_client（可选）
- socket, platform, time, os
