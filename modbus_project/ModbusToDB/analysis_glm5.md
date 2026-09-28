# ModbusToDB 项目架构分析文档

> 文档生成时间: 2026-04-07
> 项目版本: v4.6（支持热加载功能）

---

## 目录

1. [系统概述](#1-系统概述)
2. [目录结构](#2-目录结构)
3. [系统架构](#3-系统架构)
4. [核心模块详解](#4-核心模块详解)
5. [数据处理管道](#5-数据处理管道)
6. [GUI配置工具](#6-gui配置工具)
7. [配置文件结构](#7-配置文件结构)
8. [关键技术特性](#8-关键技术特性)
9. [重构建议](#9-重构建议)

---

## 1. 系统概述

ModbusToDB 是一个工业数据采集系统，用于从 Modbus TCP 设备采集数据并存储到 TDengine 时序数据库。系统提供完整的 GUI 配置工具和后台采集服务。

### 核心功能

| 功能模块 | 描述 |
|---------|------|
| Modbus TCP 通信 | 支持 BOOL/INT16/UINT16/INT32/UINT32/FLOAT32/FLOAT64/STRING/RAW_BYTES 数据类型 |
| TDengine 存储 | 超级表模板机制，自动创建子表，支持多设备独立存储 |
| 数据去重 | 单寄存器去重 + 全局多条件去重，支持多种去重模式 |
| 批号生成 | 自动生成生产批次号，支持多种格式，程序重启后状态恢复 |
| 数据转换 | 缩放转换、编码转换、值映射 |
| 四则运算 | 支持寄存器间的加减乘除运算 |
| 累加统计 | 连续累加、变化累加、增量累加，支持多种重置条件 |
| 表合并 | 多表数据按时间戳合并 |
| 配置热加载 | 使用 watchdog 监测配置文件变化，无需重启即可生效 |
| Prometheus 监控 | 采集指标暴露，支持系统资源监控 |

---

## 2. 目录结构

```
ModbusToDB/
├── modbus_collector/                 # 采集服务核心模块
│   ├── main.py                       # 主入口，采集循环，状态管理
│   ├── database.py                   # TDengine 客户端，SQL 执行
│   ├── modbus_client.py              # Modbus 连接池，设备读取
│   ├── utils.py                      # 工具函数
│   ├── config_watcher.py             # 配置文件热加载监测
│   ├── batch_state.json              # 批号状态持久化文件
│   │
│   ├── processing/                   # 数据处理管道模块
│   │   ├── deduplication.py          # 单寄存器去重管理器
│   │   ├── global_dedup.py           # 全局多条件去重管理器
│   │   ├── batch.py                  # 批号生成管理器
│   │   ├── accumulation.py           # 累加计算管理器
│   │   ├── conversion.py             # 数据转换处理器
│   │   ├── calculation.py            # 四则运算处理器
│   │   ├── table_merger.py           # 表合并处理器
│   │   └── device_merger.py          # 设备合并处理器
│   │
│   └── monitoring/                   # 监控模块
│       ├── prometheus.py             # Prometheus 指标暴露
│       └── system_metrics.py         # 系统资源指标采集
│
├── modbus_config_tool/               # GUI 配置工具模块
│   ├── __init__.py
│   ├── main.py                       # PyQt6 主窗口
│   ├── constants.py                  # 常量定义
│   ├── utils.py                      # GUI 工具函数
│   │
│   ├── widgets/                      # 自定义控件
│   │   ├── __init__.py
│   │   ├── device_info.py            # 设备信息编辑控件
│   │   └── register_table.py         # 寄存器配置表格控件
│   │
│   └── dialogs/                      # 对话框组件
│       ├── __init__.py
│       ├── accumulation.py           # 累加配置对话框
│       ├── batch_number.py           # 批号生成配置对话框
│       ├── calculation.py            # 四则运算配置对话框
│       ├── conversion.py             # 数据转换配置对话框
│       ├── deduplication.py          # 去重配置对话框
│       ├── global_dedup.py           # 全局去重配置对话框
│       └── table_merger.py           # 表合并配置对话框
│
├── tests/                            # 测试模块
│   └── test_regressions.py           # 回归测试
│
├── modbus_config.json                # 主配置文件
├── modbus_config.json.backup         # 配置备份
├── local_modbus_config.json          # 本地配置
├── run_collector.py                  # 采集服务启动脚本
├── Modbus_Tool.py                    # 独立 GUI 工具（单文件版）
├── alert_rules.yml                   # 告警规则配置
└── new_m_icon.ico                    # 应用图标
```

---

## 3. 系统架构

### 3.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              GUI 层 (PyQt6)                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  ModbusConfigTool (main.py)                                          │   │
│  │  ├── 设备管理 (DeviceInfoWidget)                                      │   │
│  │  ├── 寄存器配置 (RegisterTableWidget)                                 │   │
│  │  └── 配置对话框 (Dedup/Conversion/Batch/Accumulation/Calculation)    │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 保存配置
┌─────────────────────────────────────────────────────────────────────────────┐
│                         配置层 (JSON + 热加载)                               │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  modbus_config.json  ←──  ConfigWatcher (watchdog)                   │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 热加载通知
┌─────────────────────────────────────────────────────────────────────────────┐
│                         采集服务层 (asyncio)                                 │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  main.py: main()                                                      │   │
│  │  ├── CollectorState (状态管理器)                                       │   │
│  │  ├── 主循环 (while not stop_event.is_set())                          │   │
│  │  └── 设备采样调度 (独立采样间隔)                                        │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 并发读取
┌─────────────────────────────────────────────────────────────────────────────┐
│                         通信层 (Modbus TCP)                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  modbus_client.py: ModbusConnectionPool (单例)                       │   │
│  │  ├── 连接复用 (避免频繁创建/销毁)                                       │   │
│  │  ├── 自动清理空闲连接 (300s)                                           │   │
│  │  └── read_modbus_device() (异步读取)                                  │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 原始数据
┌─────────────────────────────────────────────────────────────────────────────┐
│                         处理管道层                                           │
│  ┌───────────┐   ┌───────────┐   ┌───────────┐   ┌───────────┐            │
│  │  去重     │ → │  转换     │ → │  运算     │ → │  累加     │            │
│  │DedupMgr   │   │Conversion │   │Calculation│   │Accumulation│           │
│  └───────────┘   └───────────┘   └───────────┘   └───────────┘            │
│         ↑                                                                    │
│  ┌───────────┐                                                              │
│  │  批号     │ (独立于去重逻辑)                                              │
│  │BatchGen   │                                                              │
│  └───────────┘                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 处理后数据
┌─────────────────────────────────────────────────────────────────────────────┐
│                         存储层 (TDengine)                                    │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  database.py: TDengineClient                                          │   │
│  │  ├── 超级表模板 (template_xxxxxxxx)                                    │   │
│  │  ├── 子表 (设备名)                                                     │   │
│  │  ├── 线程安全 (threading.RLock)                                        │   │
│  │  └── 自动重连 (指数退避)                                               │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ 指标数据
┌─────────────────────────────────────────────────────────────────────────────┐
│                         监控层 (Prometheus)                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │  prometheus.py: PrometheusMonitor                                     │   │
│  │  ├── HTTP 服务 (:9100/metrics)                                        │   │
│  │  ├── Gauge/Counter/Histogram 指标                                     │   │
│  │  └── 系统指标采集 (psutil)                                             │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 数据流图

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│ Modbus 设备  │ ──→ │  连接池读取  │ ──→ │  批号生成    │
│ (多设备并发) │     │ (AsyncModbus)│     │ (BatchGen)   │
└──────────────┘     └──────────────┘     └──────────────┘
                                                │
                    ┌───────────────────────────┤
                    ▼                           ▼
            ┌──────────────┐           ┌──────────────┐
            │  全局去重    │           │  单寄存器去重│
            │(GlobalDedup) │           │ (DedupMgr)   │
            └──────────────┘           └──────────────┘
                    │                           │
                    └───────────┬───────────────┘
                                ▼
                    ┌──────────────────────┐
                    │      数据转换        │
                    │  - 缩放 (scaling)    │
                    │  - 编码 (encoding)   │
                    │  - 值映射 (mapping)  │
                    └──────────────────────┘
                                │
                                ▼
                    ┌──────────────────────┐
                    │      四则运算        │
                    │  (+, -, *, /)        │
                    └──────────────────────┘
                                │
                                ▼
                    ┌──────────────────────┐
                    │      累加计算        │
                    │  - 连续累加          │
                    │  - 变化累加          │
                    │  - 增量累加          │
                    └──────────────────────┘
                                │
                                ▼
                    ┌──────────────────────┐
                    │    TDengine 写入     │
                    │  - 超级表模板        │
                    │  - 子表存储          │
                    └──────────────────────┘
```

---

## 4. 核心模块详解

### 4.1 主模块 (`main.py`)

#### 4.1.1 CollectorState 类

**职责**: 采集器状态管理，支持热加载时配置更新

```python
class CollectorState:
    """采集器状态管理器（支持热加载）"""
    def __init__(self):
        self.config = None              # 当前配置
        self.devices = []               # 设备列表
        self.db_config = {}             # 数据库配置
        self.device_templates = {}      # 设备模板缓存 {(ip, port): (template_id, field_mapping)}
        self.device_timers = {}         # 设备采样计时器 {key: last_sample_time}
        self.device_intervals = {}      # 设备采样间隔 {key: interval_seconds}
        self.config_file = None         # 配置文件路径
        self._lock = threading.Lock()   # 线程安全锁
```

**关键方法**:
- `update_config(config)`: 热加载时更新配置，保留已有设备的计时器状态
- `get_devices()`: 线程安全获取设备列表
- `get_device_config(ip, port)`: 获取设备的模板和字段映射

#### 4.1.2 主函数流程

```python
async def main(config_file, quiet_mode, stop_event):
    """
    主程序入口
    
    初始化流程:
    1. 加载配置文件 (load_config)
    2. 初始化状态管理器 (CollectorState)
    3. 连接 TDengine (TDengineClient)
    4. 初始化全局去重管理器 (GlobalDeduplicationManager)
    5. 初始化单寄存器去重管理器 (DeduplicationManager)
    6. 初始化批号生成器 (BatchNumberGenerator)
       - 从数据库恢复批号状态
    7. 初始化累加管理器 (AccumulationManager)
    8. 初始化监控器 (PrometheusMonitor)
    9. 初始化表合并器 (ContinuousTableMerger)
    10. 启动配置监测 (ConfigWatcher)
    11. 预热读取 (初始化去重状态)
    
    主循环:
    while not stop_event.is_set():
        - 检查每个设备是否到达采样时间
        - 并发读取需要采样的设备
        - 应用去重逻辑
        - 写入数据库 (线程池执行)
        - 更新监控指标
        - 定期保存监控数据
    
    关闭流程:
    1. 停止配置监测
    2. 停止表合并服务
    3. 关闭 Modbus 连接池
    4. 保存监控数据
    5. 关闭数据库连接
    """
```

### 4.2 数据库模块 (`database.py`)

#### 4.2.1 TDengineClient 类

**职责**: TDengine 数据库客户端，线程安全，自动重连

```python
class TDengineClient:
    """TDengine 数据库客户端（线程安全版本）"""
    
    def __init__(self, host, port, user, password, database, ...):
        self._lock = threading.RLock()     # 可重入锁
        self.max_retries = 3               # 最大重试次数
        self.reconnect_delay = 1.0         # 重连延迟
        self.health_check_interval = 30    # 健康检查间隔
        self.created_templates = set()     # 已创建的超级表缓存
        self.created_tables = set()        # 已创建的子表缓存
```

**关键特性**:
- 线程安全: 所有数据库操作使用 RLock 保护
- 自动重连: 连接失败时指数退避重试
- 健康检查: 定期检查连接有效性
- 模板缓存: 避免重复创建超级表

#### 4.2.2 核心函数

| 函数 | 描述 |
|-----|------|
| `generate_template_id(registers)` | 根据寄存器配置生成唯一的模板ID（SHA1哈希） |
| `build_tdengine_fields(registers, batch_config)` | 构建 TDengine 字段定义SQL片段 |
| `get_field_mapping(registers, batch_config)` | 获取寄存器地址到数据库字段的映射 |
| `write_to_tdengine_sync(...)` | 同步写入数据到TDengine |
| `query_latest_batch_info(...)` | 查询最新批号信息（用于重启恢复） |

### 4.3 Modbus 客户端 (`modbus_client.py`)

#### 4.3.1 ModbusConnectionPool 类

**职责**: Modbus TCP 连接池管理器（单例模式）

```python
class ModbusConnectionPool:
    """Modbus TCP 连接池管理器"""
    _instance = None          # 单例实例
    _lock = threading.Lock()  # 单例锁
    
    def __init__(self):
        self._connections = {}          # {(ip, port): {'client': client, 'last_used': timestamp}}
        self._pool_lock = None          # asyncio.Lock
        self._sync_lock = threading.Lock()
        self._max_idle_time = 300       # 最大空闲时间（秒）
        self._cleanup_interval = 60     # 清理间隔（秒）
```

**关键特性**:
- 连接复用: 避免每次采集创建新连接
- 自动清理: 空闲超过300秒的连接自动关闭
- 异步安全: 使用 asyncio.Lock 保护并发访问
- 健康检查: 连接复用前验证有效性

#### 4.3.2 read_modbus_device 函数

**数据类型支持**:

| 类型 | 占用寄存器 | 解码方式 |
|-----|-----------|---------|
| BOOL | 1 | 取最低位 |
| INT16 | 1 | 有符号转换 |
| UINT16 | 1 | 直接使用 |
| INT32 | 2 | 大端序组合 |
| UINT32 | 2 | 大端序组合 |
| FLOAT32 | 2 | struct.unpack('>f') |
| FLOAT64 | 4 | struct.unpack('>d') |
| STRING | N | 每寄存器2字符 |
| RAW_BYTES | N | 十六进制字符串 |

### 4.4 去重模块 (`processing/deduplication.py`)

#### 4.4.1 DeduplicationManager 类

**职责**: 单寄存器级别的数据去重管理

```python
class DeduplicationManager:
    """数据去重管理器，负责管理和应用去重逻辑（支持内存限制）"""
    
    def __init__(self, max_devices=1000, max_registers_per_device=500):
        self.device_caches = OrderedDict()  # LRU 缓存
        self._lock = threading.RLock()
```

**去重模式**:

| 模式 | 描述 |
|-----|------|
| `always` | 总是存储（无去重） |
| `change_only` | 仅当值变化时存储 |
| `threshold` | 超过阈值时存储（绝对/相对） |
| `time_interval` | 基于时间间隔存储 |

**内存管理**:
- 使用 OrderedDict 实现 LRU 淘汰
- 设备缓存上限: 1000 个设备
- 每设备寄存器缓存上限: 500 个

### 4.5 全局去重模块 (`processing/global_dedup.py`)

#### 4.5.1 GlobalDeduplicationManager 类

**职责**: 多条件组合的全局去重管理

```python
class GlobalDeduplicationManager:
    """全局去重管理器，支持多条件和组合逻辑"""
    
    def evaluate_conditions(self, device_key, register_values, global_dedup_config):
        """
        评估全局去重条件
        
        支持的条件类型:
        - change: 值变化时触发
        - equal: 等于目标值
        - not_equal: 不等于目标值
        - greater: 大于目标值
        - less: 小于目标值
        - greater_equal: 大于等于
        - less_equal: 小于等于
        
        组合逻辑: AND / OR
        """
```

**状态管理**:
- `last_read_values`: 上次读取的值（每次读取都更新）
- `last_stored_values`: 上次存储的值（只有存储时才更新）
- `first_stored`: 是否已存储第一组数据

### 4.6 批号生成模块 (`processing/batch.py`)

#### 4.6.1 BatchNumberGenerator 类

**职责**: 生产批次号自动生成和状态管理

```python
class BatchNumberGenerator:
    """批号生成管理器（支持状态持久化）"""
    
    def __init__(self, state_file=None, auto_persist=True, persist_interval=60):
        self.device_states = {}           # {(ip, port): DeviceBatchState}
        self.external_register_values = {} # 跨设备重置检查
        self._lock = threading.RLock()
```

**批号格式**:

| 格式 | 示例 | 描述 |
|-----|------|------|
| `auto_increment` | `123` | 纯序号递增 |
| `date_sequence` | `20260407_00001` | 日期+序号（每日重置） |
| `timestamp_sequence` | `12345678_001` | 时间戳+序号 |
| `custom_prefix` | `BATCH_20260407_000001` | 自定义前缀+日期+序号 |

**触发模式**:

| 模式 | 描述 |
|-----|------|
| `monotonic` | 单调递增模式（值回到起始值时生成新批号） |
| `value_change` | 值改变模式（任意变化触发新批号） |

**状态持久化**:
- 后台线程定期保存状态到 JSON 文件
- 程序启动时从数据库恢复最新批号状态

### 4.7 累加模块 (`processing/accumulation.py`)

#### 4.7.1 AccumulationManager 类

**职责**: 寄存器值的累加计算

```python
class AccumulationManager:
    """累加管理器"""
    
    def __init__(self):
        self.accumulation_states = defaultdict(lambda: defaultdict(dict))
        self.external_register_values = {}  # 跨设备重置
        self.external_batch_values = {}     # 跨设备批号比较
```

**累加模式**:

| 模式 | 描述 |
|-----|------|
| `continuous` | 连续累加（每次都加当前值） |
| `on_change` | 变化时累加（值变化时才加） |
| `incremental` | 增量累加（只加增量部分） |

**重置条件**:

| 类型 | 描述 |
|-----|------|
| `threshold` | 超过阈值时重置 |
| `interval` | 时间间隔重置 |
| `register` | 基于寄存器值重置 |
| `internal_batch_field` | 内部批号变化重置 |
| `external_device` | 外部设备寄存器触发重置 |
| `external_batch_field` | 外部设备批号变化重置 |

### 4.8 转换模块 (`processing/conversion.py`)

#### 4.8.1 ConversionProcessor 类

**职责**: 数据值转换处理

```python
class ConversionProcessor:
    @staticmethod
    def process_value(value, reg_config, conversion_config):
        """处理转换配置"""
        # 1. 缩放转换: result = value * factor + offset
        # 2. 范围限制: result = max(min_val, min(max_val, result))
        # 3. 编码转换: 字符编码转换
        # 4. 值映射: 字符串值映射
```

### 4.9 四则运算模块 (`processing/calculation.py`)

```python
def apply_calculation(data_point, register_config, all_register_configs):
    """
    应用四则运算配置
    
    支持的运算符: +, -, *, /
    操作数类型:
    - 寄存器: 从 data_point 获取另一个寄存器的值
    - 常量: 直接使用配置的数值
    """
```

### 4.10 表合并模块 (`processing/table_merger.py`)

#### 4.10.1 ContinuousTableMerger 类

**职责**: 持续监控并合并 TDengine 中的两个表

```python
class ContinuousTableMerger:
    """持续表合并器"""
    
    async def run_continuous_merge(self):
        """
        持续运行合并任务
        
        合并逻辑:
        1. 获取源表1的新数据（从上次处理时间戳开始）
        2. 查询源表2在时间窗口内的数据
        3. 按时间戳匹配并合并
        4. 插入到目标表
        """
```

**关键参数**:
- `merge_interval_seconds`: 合并间隔（秒）
- `time_window_ms`: 时间窗口（毫秒），用于匹配时间戳

### 4.11 配置热加载模块 (`config_watcher.py`)

#### 4.11.1 ConfigWatcher 类

**职责**: 使用 watchdog 监测配置文件变化

```python
class ConfigWatcher:
    """配置文件监测器"""
    
    def __init__(self, config_file, reload_callback):
        self.observer = Observer()  # watchdog 观察者
```

**防抖机制**:
- 防抖间隔: 1秒（避免频繁触发）
- 外部保存检测: 保存后3秒内的变化将被忽略

### 4.12 监控模块 (`monitoring/prometheus.py`)

#### 4.12.1 PrometheusMonitor 类

**职责**: Prometheus 指标暴露和系统监控

**Modbus 采集指标**:

| 指标名 | 类型 | 描述 |
|-------|------|------|
| `modbus_collection_cycles_total` | Counter | 总采集轮次 |
| `modbus_data_points_total` | Counter | 总数据点数 |
| `modbus_device_read_errors_total` | Counter | 设备读取错误数 |
| `modbus_db_insert_success_total` | Counter | 数据库插入成功次数 |
| `modbus_devices_online` | Gauge | 在线设备数量 |
| `modbus_collection_duration_seconds` | Histogram | 采集周期耗时 |
| `modbus_deduplication_skip_rate` | Gauge | 去重跳过率 |

**系统指标** (需要 psutil):
- CPU 使用率
- 内存使用率
- 磁盘使用率
- 网络流量

---

## 5. 数据处理管道

### 5.1 处理顺序

```
原始数据
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  1. 批号生成 (独立于去重逻辑，最先执行)               │
│     - 检查触发寄存器值                               │
│     - 判断是否生成新批号                             │
│     - 更新批号状态                                   │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  2. 全局去重检查                                     │
│     - 检查是否存储第一组数据                         │
│     - 评估全局条件 (AND/OR 逻辑)                     │
│     - 满足条件则存储所有数据点                       │
└─────────────────────────────────────────────────────┘
    │ (全局条件不满足时继续)
    ▼
┌─────────────────────────────────────────────────────┐
│  3. 单寄存器去重检查                                 │
│     - 检查时间间隔                                   │
│     - 检查值变化/阈值                                │
│     - 决定是否存储单个寄存器                         │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  4. 数据转换 (写入时执行)                            │
│     - 缩放转换                                       │
│     - 编码转换                                       │
│     - 值映射                                         │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  5. 四则运算 (写入时执行)                            │
│     - 从其他寄存器获取操作数                         │
│     - 执行加减乘除运算                               │
│     - 结果可用于累加                                 │
└─────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────┐
│  6. 累加计算 (写入时执行)                            │
│     - 检查重置条件                                   │
│     - 计算累加值                                     │
│     - 更新累加状态                                   │
└─────────────────────────────────────────────────────┘
    │
    ▼
写入 TDengine
```

### 5.2 数据点结构

```python
# 采集后的数据点
point = {
    'ts': 1712476800000,              # 时间戳（毫秒）
    'reg_address': 40001,             # 寄存器地址
    'value': 123.45,                  # 原始值
    'reg_config': {...},              # 寄存器配置
    'batch_number': '20260407_00001', # 批号（可选）
    'batch_field_name': 'batch_number'
}
```

---

## 6. GUI配置工具

### 6.1 主窗口结构

```
ModbusConfigTool (QMainWindow)
│
├── 菜单栏
│   ├── 文件: 新建/打开/保存/另存为
│   ├── 设备: 添加/复制/删除/测试连接
│   └── 工具: 全局去重配置/表合并配置
│
├── 工具栏
│   ├── 设备列表 (QTreeWidget)
│   ├── 添加设备按钮
│   └── 删除设备按钮
│
├── 主内容区 (QHBoxLayout)
│   ├── 左侧面板
│   │   ├── 设备信息编辑 (DeviceInfoWidget)
│   │   └── 数据库配置
│   │
│   └── 右侧面板
│       └── 寄存器配置表格 (RegisterTableWidget)
│
├── 底部状态栏
│   ├── 配置文件路径
│   ├── 设备数量
│   └── 热加载状态
│
└── 系统托盘图标
```

### 6.2 配置对话框

| 对话框 | 功能 |
|-------|------|
| `DeduplicationDialog` | 单寄存器去重配置 |
| `GlobalDeduplicationDialog` | 全局多条件去重配置 |
| `BatchNumberGeneratorDialog` | 批号生成配置 |
| `AccumulationDialog` | 累加计算配置 |
| `ConversionDialog` | 数据转换配置 |
| `CalculationDialog` | 四则运算配置 |
| `TableMergerDialog` | 表合并配置 |
| `MergeTaskDialog` | 合并任务编辑 |

---

## 7. 配置文件结构

### 7.1 主配置文件 (`modbus_config.json`)

```json
{
  "database": {
    "ip": "localhost",
    "port": 6030,
    "user": "root",
    "password": "CHANGE_ME",
    "database": "modbusdb"
  },
  
  "devices": [
    {
      "ip": "198.51.100.100",
      "port": 502,
      "device_name": "设备1",
      "device_type": "PLC",
      "location": "车间A",
      "description": "生产设备",
      "manufacturer": "Siemens",
      "model": "S7-1200",
      "protocol": "ModbusTCP",
      "group_name": "生产线1",
      "sample_interval": 1.0,
      
      "registers": [
        {
          "address": 40001,
          "name": "温度",
          "type": "FLOAT32",
          
          "deduplication": {
            "enabled": true,
            "mode": "threshold",
            "threshold": {
              "type": "absolute",
              "value": 0.5
            }
          },
          
          "conversion": {
            "scaling": {
              "multiplier": 0.1,
              "offset": 0
            },
            "storage": {
              "store_raw": true,
              "raw_column": "temperature_raw"
            }
          },
          
          "accumulation": {
            "enabled": true,
            "mode": "incremental",
            "factor": 1.0,
            "initial_value": 0,
            "reset": {
              "enabled": true,
              "type": "internal_batch_field"
            }
          },
          
          "calculation": {
            "operations": [
              {"operator": "+", "operand_type": "寄存器", "operand": "偏移值"}
            ],
            "result_field": "温度_修正值",
            "decimals": 2
          }
        }
      ],
      
      "batch_number_generator": {
        "enabled": true,
        "trigger_register": 40001,
        "trigger_mode": "monotonic",
        "format": "date_sequence",
        "start_value": 1,
        "batch_field_name": "batch_number"
      },
      
      "global_deduplication": {
        "enabled": true,
        "logic": "or",
        "conditions": [
          {"register": 40001, "type": "change"},
          {"register": 40002, "type": "greater", "value": 100}
        ],
        "storage": {
          "store_first": true,
          "max_interval": 3600
        }
      }
    }
  ],
  
  "table_merger": {
    "enabled": true,
    "merge_interval_seconds": 1,
    "time_window_ms": 100,
    "merges": [
      {
        "name": "合并任务1",
        "source_table1": "device1",
        "source_table2": "device2",
        "target_table": "merged_table",
        "enabled": true
      }
    ]
  }
}
```

### 7.2 批号状态文件 (`batch_state.json`)

```json
{
  "device_states": {
    "198.51.100.100:502": {
      "current_batch_number": "20260407_00001",
      "batch_start_time": 1712476800000,
      "batch_trigger_value": 123,
      "sequence_number": 1,
      "last_batch_date": "20260407"
    }
  },
  "metrics": {
    "total_batches": 10
  },
  "last_saved": "2026-04-07T10:30:00"
}
```

---

## 8. 关键技术特性

### 8.1 线程安全机制

| 模块 | 锁类型 | 保护对象 |
|-----|-------|---------|
| `TDengineClient` | `threading.RLock` | 数据库连接和游标 |
| `CollectorState` | `threading.Lock` | 设备列表和配置 |
| `DeduplicationManager` | `threading.RLock` | 去重缓存 |
| `BatchNumberGenerator` | `threading.RLock` | 批号状态 |
| `ModbusConnectionPool` | `asyncio.Lock` + `threading.Lock` | 连接池 |

### 8.2 异步并发模型

```
asyncio 事件循环
    │
    ├── 主采集循环 (async)
    │   ├── 设备采样调度
    │   └── 数据库写入 (run_in_executor)
    │
    ├── 表合并任务 (async)
    │   └── run_in_executor 执行同步DB操作
    │
    └── Modbus 连接操作 (async)
        └── AsyncModbusTcpClient
```

### 8.3 错误恢复机制

| 场景 | 恢复策略 |
|-----|---------|
| 数据库连接断开 | 指数退避重试 (1s, 2s, 4s...) |
| Modbus 连接失败 | 重试2次，标记设备离线 |
| 批号状态丢失 | 从数据库查询最新记录恢复 |
| 去重缓存丢失 | 预热读取初始化状态 |

### 8.4 内存管理

| 机制 | 描述 |
|-----|------|
| LRU 缓存淘汰 | 设备/寄存器缓存超出上限时淘汰 |
| 历史值限制 | 去重历史值最多保留100条 |
| 连接池清理 | 空闲300秒的连接自动关闭 |

---

## 9. 重构建议

### 9.1 代码结构优化

1. **模块解耦**
   - 将 `database.py` 拆分为 `connection.py` 和 `schema.py`
   - 将 `main.py` 中的配置加载逻辑移至独立模块

2. **依赖注入**
   - 使用依赖注入替代全局单例（如连接池）
   - 便于单元测试和模块替换

3. **配置管理**
   - 使用 Pydantic 或 dataclass 定义配置模型
   - 增加配置验证和类型提示

### 9.2 性能优化

1. **批量写入**
   - 考虑使用 TDengine 的批量插入协议
   - 减少数据库连接开销

2. **连接池增强**
   - 实现连接预热机制
   - 增加连接健康检查频率可配置

3. **内存优化**
   - 使用 `__slots__` 减少对象内存占用
   - 考虑使用弱引用管理缓存

### 9.3 可维护性改进

1. **日志系统**
   - 使用 Python logging 模块替代 print
   - 增加日志级别控制和结构化日志

2. **单元测试**
   - 增加核心模块的单元测试覆盖
   - 使用 pytest 和 mock 进行测试

3. **文档完善**
   - 增加模块级别的 docstring
   - 使用 Type Hints 增强代码可读性

### 9.4 功能扩展建议

1. **告警系统**
   - 基于现有 `alert_rules.yml` 实现告警逻辑
   - 支持邮件/webhook 通知

2. **数据回填**
   - 支持从历史文件导入数据
   - 数据迁移工具

3. **Web 管理界面**
   - 基于 FastAPI 提供 REST API
   - 前端使用 Vue.js 或 React

---

## 附录

### A. 关键类继承关系

```
QMainWindow
    └── ModbusConfigTool

QDialog
    ├── DeduplicationDialog
    ├── GlobalDeduplicationDialog
    ├── BatchNumberGeneratorDialog
    ├── AccumulationDialog
    ├── ConversionDialog
    ├── CalculationDialog
    └── MergeTaskDialog

FileSystemEventHandler
    └── ConfigFileHandler
```

### B. 信号与槽

```python
# ModbusConfigTool
config_file_changed = pyqtSignal(str)  # 配置文件路径变化信号

# 连接示例
self.config_file_changed.connect(self.on_config_file_changed)
```

### C. 环境变量

| 变量名 | 默认值 | 描述 |
|-------|-------|------|
| `MODBUS_COLLECTOR_WATCHDOG` | `1` | 是否启用配置热加载（`0` 禁用） |

### D. 端口使用

| 服务 | 端口 | 描述 |
|-----|------|------|
| Prometheus Metrics | 9100 | HTTP 指标暴露 |
| TDengine | 6030 | 数据库服务端口 |
| Modbus TCP | 502 | 标准 Modbus 端口 |

---

*文档结束*
