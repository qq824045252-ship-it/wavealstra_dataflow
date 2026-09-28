# main.py 功能说明

## 文件定位
采集器主程序，是 Modbus 数据采集服务的核心引擎。

## 核心功能

### 1. 配置加载与管理
- `load_config()`: 加载 JSON 配置文件
- `convert_old_config()`: 自动将旧格式配置转换为新格式
- **CollectorState 类**：线程安全的采集器状态管理器
  - 支持热加载：保留已有设备的计时器状态
  - 设备模板缓存管理

### 2. 主采集循环（async def main）
- 异步事件驱动架构
- 支持 `quiet_mode`（安静模式，减少 print 输出，避免 GUI 卡顿）
- 支持 `stop_event`（协作式停止，优雅退出）

### 3. 设备轮询
- 按配置的采样间隔轮询每个 Modbus 设备
- 支持不同设备配置不同的采样间隔
- 读取保持寄存器（Holding Registers）

### 4. 数据处理流水线
采集到的数据依次经过以下处理模块：
- **批号生成** (`BatchNumberGenerator`): 根据条件生成批次号
- **数据转换** (`ConversionProcessor`): 数值缩放、编码转换、值映射
- **去重** (`DeduplicationManager`): 避免重复数据写入
- **全局去重** (`GlobalDeduplicationManager`): 多条件组合去重
- **累加** (`AccumulationManager`): 数值累加计算
- **四则运算** (`apply_calculation`): 寄存器间运算
- **表合并** (`ContinuousTableMerger`): 多表数据合并

### 5. 数据写入
- 将处理后的数据点写入 TDengine
- 使用超级表/子表结构
- 支持批量插入优化

### 6. 热加载回调
- `set_hot_reload_callback()`: GUI 可设置热加载状态回调
- 配置热加载成功/失败时通知 GUI

### 7. 监控集成
- Prometheus 指标暴露
- 系统指标采集（CPU、内存、磁盘、网络）
- 采集周期统计和性能监控

## 主要函数
- `main(config_file, quiet_mode, stop_event)`: 主入口
- `load_config(config_file)`: 配置加载
- `CollectorState`: 状态管理器

## 依赖
- pymodbus.client.AsyncModbusTcpClient
- taos
- asyncio, threading
