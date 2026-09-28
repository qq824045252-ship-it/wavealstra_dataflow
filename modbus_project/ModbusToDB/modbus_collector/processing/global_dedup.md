# global_dedup.py 功能说明

## 文件定位
全局去重管理器，支持基于多个寄存器条件的组合逻辑判断，决定是否存储整组设备数据。

## 核心功能

### 1. 多条件评估
- 支持配置多个条件寄存器
- 每个条件独立评估后应用组合逻辑
- **AND 逻辑**: 所有条件满足时才存储
- **OR 逻辑**: 任意条件满足时存储

### 2. 条件类型
- `change`（变化时）: 当前值与上次读取值不同
- `equal`（等于）: 等于指定目标值
- `not_equal`（不等于）: 不等于指定目标值
- `greater`（大于）: 大于目标值
- `less`（小于）: 小于目标值
- `greater_equal`（大于等于）
- `less_equal`（小于等于）

### 3. 存储策略
- `store_first`: 总是存储第一组数据（默认启用）
- `store_on_error`: 采集错误时存储最后一组有效数据（默认启用）
- `max_interval`: 强制存储间隔（默认 300 秒），防止长时间无数据

### 4. 状态管理（DeviceDeduplicationState）
- `last_read_values`: 上次读取的值（每次读取都更新）
- `last_stored_values`: 上次存储的值（只有存储时才更新）
- `last_stored_time`: 上次存储时间戳
- `first_stored`: 是否已存储过第一组数据

### 5. 状态恢复
- `restore_device_state()`: 从预热读取结果恢复全局去重状态
- 防止重启后首次采集写入重复数据

### 6. 统计指标
- `global_skip_count`: 全局跳过次数
- `global_store_count`: 全局存储次数
- `global_skip_rate`: 全局跳过率
- `device_count`: 启用全局去重的设备数
- `condition_hits`: 各寄存器条件命中次数

## 主要类
- `GlobalDeduplicationManager`: 全局去重管理器
- `DeviceDeduplicationState`: 设备去重状态

## 依赖
- time, collections.defaultdict
