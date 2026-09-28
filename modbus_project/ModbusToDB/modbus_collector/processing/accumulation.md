# accumulation.py 功能说明

## 文件定位
累加处理模块，管理寄存器数值的累加计算，支持多种累加模式和重置条件。

## 核心功能

### 1. 累加管理器（AccumulationManager）
- 存储每个设备的累加状态：`{device_id: {reg_address: state}}`
- 支持外部设备寄存器值和批号值的跨设备检查

### 2. 累加模式
- `continuous`（连续累加）: 每次采集都累加当前值
- `on_change`（变化时累加）: 只有值变化时才累加
- `incremental`（增量累加）: 只累加增量部分（当前值 - 上次值），负增量跳过

### 3. 重置条件
- `threshold`（阈值重置）: 累加值达到阈值时重置
- `interval`（时间间隔重置）: 按固定时间间隔重置（毫秒）
- `register`（寄存器条件重置）: 基于另一个寄存器的条件重置（需外部调用）
- `internal_batch_field`（内部批号字段重置）: 当前设备批号变化时重置
- 外部设备批号/寄存器变化触发重置

### 4. 配置参数
- `factor`: 累加因子（放大倍数，默认 1.0）
- `initial_value`: 初始值（默认 0）
- `source_address`: 累加源寄存器地址（默认当前寄存器）

### 5. 手动操作
- `reset_accumulator()`: 手动重置指定累加器
- `get_accumulation_value()`: 获取当前累加值
- `check_register_reset_condition()`: 检查外部寄存器重置条件

## 返回值
- 累加后的值（保留 3 位小数）
- 未启用或配置无效时返回 `None`

## 依赖
- time, collections.defaultdict
