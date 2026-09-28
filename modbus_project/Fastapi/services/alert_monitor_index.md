# services/alert_monitor.py 代码索引

## 文件信息
- **路径**: `Fastapi/services/alert_monitor.py`
- **类型**: 服务模块
- **用途**: 告警监控服务
- **规模**: 约501行代码

## 功能描述
后台告警监控服务，定期检查产线数据并创建告警记录。支持固定阈值和动态阈值两种模式，具备告警去重机制。

## 核心功能

### 1. 数据库连接
```python
def get_connection(host, port, user, password, database)
```
获取TDengine连接，兼容taospy新旧API。

### 2. 记录值读取
```python
def _get_record_value(record: dict, col_mapping: dict[str, str], *field_names: str)
```
按原始字段名或显示名称从记录中读取值。

### 3. 告警记录标记构建
```python
def _build_alert_record_marker(latest_record: dict, col_mapping: dict[str, str]) -> str | None
```
为告警源记录构建稳定标记（基于时间戳和批次号等），用于去重判断。优先使用采样时间戳，确保重复轮询同一行数据时被抑制，而新行即使值相同仍会产生告警。

### 4. 产线配置获取
```python
def get_production_lines()
```
从 `db_query_config.json` 的 `line_to_sub_table_mapping` 动态获取产线配置。

### 5. 告警表初始化
```python
def init_alert_table()
```
创建 `alerts` 表和 `alert_read_archive` 表（如果不存在）。

**alerts 表结构：**
```sql
CREATE TABLE IF NOT EXISTS alerts (
    ts TIMESTAMP,
    alert_id NCHAR(64),
    production_line NCHAR(50),
    alert_type NCHAR(20),
    title NCHAR(200),
    message NCHAR(500),
    field_name NCHAR(100),
    field_value NCHAR(100),
    threshold_config NCHAR(500),
    is_read BOOL,
    created_at NCHAR(30)
)
```

**alert_read_archive 表结构：**
```sql
CREATE TABLE IF NOT EXISTS alert_read_archive (
    ts TIMESTAMP,
    alert_id NCHAR(64),
    read_at NCHAR(30)
)
```

### 6. 阈值配置加载
```python
def load_threshold_config_sync(config_key: str)
```
从 `threshold_configs/{config_key}_threshold.json` 同步加载阈值配置。

### 7. 阈值检查
```python
def get_alarm_level(config: dict, value: Any, all_fields: dict = None) -> str
```
获取告警等级，支持固定阈值和动态阈值两种模式。

**参数：**
- `config` - 阈值配置
- `value` - 当前字段值
- `all_fields` - 所有字段的最新值（动态阈值计算需要）

**告警级别：**
- `normal` - 正常
- `warning` - 警告
- `critical` - 严重

**动态阈值计算：**
- 警告下限 = 基准值 - warningOffsetMin
- 警告上限 = 基准值 + warningOffsetMax
- 严重下限 = 基准值 - criticalOffsetMin
- 严重上限 = 基准值 + criticalOffsetMax

### 8. 列名映射构建
```python
def _build_raw_name_mapping(cfg, sub_table_name: str) -> dict
```
构建 `raw_column_name -> display_name` 的映射，支持普通表和合并表。

### 9. 产线告警检查
```python
def check_line_alerts_sync(line: dict, cfg)
```
检查单条产线的告警：
- 获取最新数据
- 加载阈值配置
- 过滤启用的阈值规则
- 构建列名映射
- 检查每个字段
- 告警去重（基于记录标记和冷却时间）
- 插入告警记录到数据库

### 10. 后台监控线程
```python
def background_alert_monitor()
```
后台监控主循环：
- 每1秒检查一次
- 遍历所有产线
- 捕获异常继续运行

## 告警去重机制
```python
alert_dedup_cache = {}
ALERT_COOLDOWN_SECONDS = 60  # 冷却时间60秒
```

**去重缓存格式：**
```python
{(production_line, field_name, alert_type): {
    'record_marker': str | None,  # 记录标记
    'value': Any,                 # 告警值
    'last_alert_time': float      # 上次告警时间
}}
```

**去重逻辑：**
1. 构建记录标记（基于时间戳+批次号等）
2. 如果记录标记相同，直接跳过（同一条采样记录重复轮询）
3. 如果无法识别记录身份，退回到值+冷却时间兜底策略
4. 符合条件则跳过，否则创建告警

## 服务控制

### 启动监控
```python
def start_alert_monitor()
```
启动后台告警监控线程（daemon）。

### 停止监控
```python
def stop_alert_monitor()
```
停止后台告警监控。

## 数据库连接
支持两种连接方式：
- `TaosConnection` - taospy新API
- `taos.connect` - taospy旧API

## 依赖
- `taos` / `taospy`
- `models.alert.AlertCreate`
- `services.config.load_config, THRESHOLD_CONFIG_DIR`
- `api.production.query_production_data`
- `threading`, `uuid`, `datetime`, `json`, `logging`, `time`

*索引更新时间: 2026-03-19*
