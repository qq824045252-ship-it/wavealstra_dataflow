# device_merger.py 功能说明

## 文件定位
设备数据合并模块，将多个 Modbus 设备的数据在内存中合并为一个虚拟设备的数据，然后统一写入数据库。

## 核心功能

### 1. 设备注册
- `register_device(device_key, device_config)`: 注册设备到合并器
- 维护设备配置映射：`{device_key: device_config}`

### 2. 数据缓存更新
- `update_device_data(device_key, points)`: 
  - 按时间戳和寄存器地址缓存数据点
  - 值变化时覆盖更新
  - 记录最后更新时间

### 3. 数据合并
- `get_merged_data(table_key, max_age_ms)`:
  - 根据 `table_key`（自定义表名或 IP:PORT）查找相关设备
  - 收集所有设备在相同时间戳的数据
  - 过滤超过 `max_age_ms`（默认 5000ms）的过期数据
  - 返回合并后的数据点列表，每个点包含多设备的完整字段

### 4. 过期清理
- `clear_old_data(max_age_ms)`:
  - 清理超过最大年龄的数据点（默认 30000ms）
  - 空设备缓存自动删除

### 5. 统计信息
- `get_metrics()`: 返回缓存设备数、总缓存点数、注册设备数

## 使用场景
- 多个小型设备（如传感器）需要合并为一条记录写入数据库
- 生产线多个工位数据汇总到一张表

## 主要类
- `DeviceDataMerger`: 设备数据合并器

## 依赖
- collections.defaultdict, time
