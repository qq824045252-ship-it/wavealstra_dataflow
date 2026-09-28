# deduplication.py 功能说明

## 文件定位
数据去重管理器，基于 LRU 缓存策略避免将未变化的重复数据写入数据库，支持内存限制防止溢出。

## 核心功能

### 1. 去重策略（RegisterCache）
- **变化检测**: 对比当前值与上次存储值
- **首次存储保护**: 第一次读取的值必定存储
- **历史缓存**: 使用 `deque(maxlen=100)` 缓存历史值，用于相对阈值计算

### 2. 去重模式
- **BOOL/STRING**: 只存储变化值，或总是存储
- **数值类型**: 
  - 绝对阈值：变化超过固定值时存储
  - 相对阈值：变化超过百分比时存储

### 3. 内存限制（LRU 淘汰）
- `max_devices`: 最大设备缓存数量（默认 1000）
- `max_registers_per_device`: 每设备最大寄存器缓存（默认 500）
- 使用 `OrderedDict` 实现 LRU：
  - 设备缓存超出上限时淘汰最久未使用的设备
  - 寄存器缓存超出上限时淘汰最久未使用的寄存器
- 淘汰时打印警告日志，提示去重历史将丢失

### 4. 全局去重集成
- 如果设备启用了全局去重，单个寄存器去重配置将被忽略
- 全局去重条件不满足时，整组数据跳过存储

### 5. 状态恢复
- `restore_register_state()`: 从预热读取结果恢复去重缓存
- 防止重启后首次采集写入重复数据

### 6. 统计指标
- `total_skipped`: 跳过的总次数
- `total_stored`: 存储的总次数
- `skip_rate`: 跳过率
- `cache_size`: 当前缓存大小
- `cache_evictions`: 缓存淘汰次数

## 主要类
- `DeduplicationManager`: 去重管理器主类
- `RegisterCache`: 单个寄存器的缓存管理器

## 依赖
- time, threading, collections (deque, OrderedDict)
