# ModbusToDB 架构梳理与重构蓝图

更新时间：2026-04-07  
梳理方式：基于当前代码静态分析  
范围：`ModbusToDB` 目录内当前实际存在的程序、配置、测试、工具链  
目的：为后续重构提供完整流程图、职责边界、隐性约束、拆分顺序、风险控制和回归测试基线

---

## 1. 文档定位

这份文档分成两部分：

1. 现状梳理  
2. 重构蓝图

“现状梳理”回答的是：现在这个程序到底是怎么跑起来的，谁依赖谁，哪些模块真的在执行链里，哪些模块只是存在但未接线。  
“重构蓝图”回答的是：如果要稳定地拆开它，应该先拆哪里，再拆哪里，每一步的风险在哪里，怎么验证没有拆坏。

这份文档不是产品说明书，也不是接口文档。它是“维护者视角”的程序结构地图。

---

## 2. 项目总览

`ModbusToDB` 不是单一程序，而是一个组合系统，至少包含以下几部分：

1. 配置模型
2. Modbus 采集器
3. TDengine 写入器
4. 去重与批次等处理引擎
5. 配置编辑 GUI
6. 集成主 GUI
7. Prometheus 与系统监控
8. 配置热重载
9. 连续表合并后台任务
10. 测试与若干遗留模块

当前最重要的事实是：  
这个系统的“主数据源”只有一份，就是 `modbus_config.json`。采集线程、GUI、热重载、批次恢复、字段映射、监控设备数，基本都围绕它转。

---

## 3. 目录与模块地图

### 3.1 顶层关键文件

- `run_collector.py`
- `Modbus_Tool.py`
- `modbus_config.json`
- `local_modbus_config.json`
- `alert_rules.yml`
- `analysis.md`
- `analysis_kimi.md`
- `程序框架文档.md`

### 3.2 采集器目录

- `modbus_collector/main.py`
- `modbus_collector/modbus_client.py`
- `modbus_collector/database.py`
- `modbus_collector/config_watcher.py`
- `modbus_collector/utils.py`
- `modbus_collector/processing/conversion.py`
- `modbus_collector/processing/calculation.py`
- `modbus_collector/processing/deduplication.py`
- `modbus_collector/processing/global_dedup.py`
- `modbus_collector/processing/batch.py`
- `modbus_collector/processing/accumulation.py`
- `modbus_collector/processing/table_merger.py`
- `modbus_collector/processing/device_merger.py`
- `modbus_collector/monitoring/prometheus.py`
- `modbus_collector/monitoring/system_metrics.py`
- `modbus_collector/batch_state.json`

### 3.3 配置工具目录

- `modbus_config_tool/main.py`
- `modbus_config_tool/constants.py`
- `modbus_config_tool/utils.py`
- `modbus_config_tool/widgets/device_info.py`
- `modbus_config_tool/widgets/register_table.py`
- `modbus_config_tool/dialogs/conversion.py`
- `modbus_config_tool/dialogs/deduplication.py`
- `modbus_config_tool/dialogs/accumulation.py`
- `modbus_config_tool/dialogs/calculation.py`
- `modbus_config_tool/dialogs/global_dedup.py`
- `modbus_config_tool/dialogs/batch_number.py`
- `modbus_config_tool/dialogs/table_merger.py`

### 3.4 测试目录

- `tests/test_regressions.py`

---

## 4. 当前系统的主入口

### 4.1 采集入口

`run_collector.py` 是最薄的一层入口，职责很简单：

1. 导入 `modbus_collector.main.main`
2. 使用 `asyncio.run(main())` 启动采集器

因此，采集程序真正的启动核心不是这个入口文件，而是 `modbus_collector/main.py`。

### 4.2 GUI 入口

`Modbus_Tool.py` 是集成 GUI 的主入口，职责更多：

1. 启动主窗口
2. 嵌入配置工具
3. 嵌入 STRING 映射工具
4. 嵌入数据库管理器
5. 通过 `CollectorThread` 启动采集器
6. 接收热重载状态
7. 做系统托盘与单实例控制

因此，GUI 路线和命令行采集路线，是两套并行入口，但最终共享同一个采集内核和同一份配置文件。

---

## 5. 现状总架构图

```text
                           ┌──────────────────────┐
                           │   modbus_config.json │
                           └──────────┬───────────┘
                                      │
                     ┌────────────────┼────────────────┐
                     │                │                │
                     ▼                ▼                ▼
         ┌──────────────────┐  ┌───────────────┐  ┌───────────────────┐
         │ ModbusConfigTool │  │ CollectorMain │  │ StringMappingTool │
         └────────┬─────────┘  └───────┬───────┘  └─────────┬─────────┘
                  │                    │                    │
                  │                    │                    │
                  ▼                    ▼                    ▼
      ┌────────────────────┐  ┌──────────────────┐  ┌──────────────────┐
      │ widgets / dialogs  │  │ CollectorState   │  │ value_mapping    │
      └────────┬───────────┘  └────────┬─────────┘  └────────┬─────────┘
               │                       │                     │
               │                       ▼                     │
               │              ┌──────────────────┐           │
               │              │ read_modbus_dev  │           │
               │              └────────┬─────────┘           │
               │                       │                     │
               │                       ▼                     │
               │      ┌────────────────────────────────────────────┐
               │      │ batch / global dedup / register dedup     │
               │      └──────────────────┬─────────────────────────┘
               │                         │
               │                         ▼
               │              ┌──────────────────────┐
               │              │ write_to_tdengine    │
               │              └───────┬──────────────┘
               │                      │
               │                      ├──────────────► TDengine 业务表
               │                      │
               │                      ├──────────────► monitor tables
               │                      │
               │                      └──────────────► batch restore query
               │
               └──────────────────────────────► ConfigWatcher 热重载
```

---

## 6. 采集器完整执行流程

这一节只讨论命令行入口或 GUI 中的采集线程真正跑起来后的行为。

### 6.1 启动阶段

`modbus_collector/main.py` 的 `main()` 启动流程如下：

1. 接收 `config_file`、`quiet_mode`、`stop_event`
2. 如果未提供 `stop_event`，内部创建一个
3. 确定配置文件路径，默认 `modbus_config.json`
4. 输出依赖能力信息
5. 调用 `load_config()` 载入配置
6. 如果配置是旧格式，调用 `convert_old_config()` 转为新格式
7. 创建 `CollectorState`
8. 调用 `CollectorState.update_config()` 生成运行态缓存
9. 校验数据库配置和设备列表是否存在
10. 初始化主数据库客户端 `TDengineClient`
11. 执行 `connect()`、`create_database()`、`use_database()`
12. 初始化全局去重管理器 `GlobalDeduplicationManager`
13. 初始化单寄存器去重管理器 `DeduplicationManager`
14. 初始化批次号管理器 `BatchNumberGenerator`
15. 扫描设备中所有启用批次号的配置，尝试从数据库和状态文件恢复当前批次状态
16. 初始化累计量管理器 `AccumulationManager`
17. 初始化独立的监控数据库客户端
18. 初始化 `PrometheusMonitor`
19. 初始化连续表合并器 `ContinuousTableMerger`
20. 注册热重载回调 `reload_config()`
21. 如果 `watchdog` 可用，启动 `ConfigWatcher`
22. 对所有设备做一轮预热读取，恢复去重基线
23. 进入正式采集循环

### 6.2 CollectorState 的职责

`CollectorState` 是当前采集器的中心运行态对象。它持有：

- 当前完整配置
- 设备列表
- 数据库配置
- `device_templates`
- `device_timers`
- `device_intervals`
- 配置文件路径
- 异步锁

它最关键的职责不是存配置，而是把配置“加工成采集循环可直接使用的结构”。

它做的核心转换：

1. 为每个设备根据寄存器布局计算 `template_id`
2. 为每个设备生成 `field_mapping`
3. 保存每个设备的 `sample_interval`
4. 保存每个设备最近一次采样时间

因此，`CollectorState` 本质上承担了“配置编译器”的一部分功能。

### 6.3 配置热重载流程

当 `ConfigWatcher` 检测到目标配置文件被修改：

1. 先做去抖动和延迟处理
2. 过滤掉刚由 GUI 自己保存触发的短时事件
3. 进入 `reload_config()`
4. 重新 `load_config()`
5. 校验新配置是否有效
6. 用 `CollectorState.update_config()` 替换旧的运行态结构
7. 更新 Prometheus 中的活跃设备数
8. 如果启用了连续表合并，则同步更新表合并配置
9. 通过热重载状态回调把成功或失败信息通知 GUI

重要性质：

- 热重载不是重新启动进程
- 热重载不是重建所有管理器
- 热重载主要是替换配置与衍生映射
- 如果重载失败，会保留旧的可运行状态

### 6.4 预热读取流程

正式采样前，程序会静默读取所有设备一次。

预热读取的目的不是写库，而是：

1. 恢复全局去重设备级快照
2. 恢复单寄存器去重缓存
3. 避免程序刚启动时把所有当前值都当作“变化值”

这一步说明：  
去重系统不是纯逻辑判断，它依赖历史基线；而这个历史基线在当前实现中，一部分来自内存恢复，一部分来自启动预热。

### 6.5 主采样调度流程

主循环是一个“多设备、不同采样间隔”的轮询调度器。

逻辑顺序：

1. 获取当前时间
2. 遍历所有设备
3. 判断 `current_time - last_sample_time >= sample_interval`
4. 把到期设备放入 `devices_to_sample`
5. 如果没有设备到期，最多等待 100ms
6. 为每个到期设备创建 `read_modbus_device()` 异步任务
7. 等待所有任务完成
8. 汇总结果、在线数、错误数
9. 生成 `all_device_data`
10. 为每个成功设备调用 `write_to_tdengine_sync()`
11. 更新监控指标
12. 周期性持久化监控指标到数据库
13. 继续下一轮

这个调度器当前没有单独抽象成 Scheduler 类，调度逻辑直接写在 `main.py` 里。

---

## 7. 设备读取链路

设备读取主逻辑位于 `modbus_collector/modbus_client.py` 的 `read_modbus_device()`。

### 7.1 连接池

系统使用 `ModbusConnectionPool` 单例管理 TCP 连接：

- 连接键是 `(ip, port)`
- 有空闲连接检测
- 有空闲清理后台逻辑
- 有释放时是否强制关闭的控制
- 有同步和异步两种关闭方式

这意味着采集器不是每次读都重新建连接，而是按设备复用连接。

### 7.2 单设备读取顺序

读取一个设备时，当前逻辑顺序如下：

1. 验证设备配置合法性
2. 从连接池获取或创建连接
3. 针对配置里的每个寄存器逐个发起读取
4. 根据寄存器类型解码
5. 把解码结果写入设备本轮结果字典
6. 如果启用批次号，先尝试生成或更新批次号
7. 如果启用全局去重，先评估是否整批存储
8. 如果全局去重未触发，再对每个寄存器执行单点去重
9. 为需要存储的点生成 point 列表
10. 返回 `(device_config, points, error, raw_results)` 之类的结果结构

### 7.3 当前支持的寄存器解码

当前代码中可见的解码类型包括：

- `BOOL`
- `INT16`
- `UINT16`
- `INT32`
- `UINT32`
- `FLOAT32`
- `FLOAT64`
- `STRING`
- `RAW_BYTES`

### 7.4 当前读取实现的重要事实

这部分是以后重构一定不能忽略的：

1. 当前实现实际依赖的是 `AsyncModbusTcpClient`
2. 配置里虽然有 `protocol`，但运行链没有真正按协议分派
3. 当前读取链里没有完整的串口 RTU 采集实现
4. 从站地址链路不完整，读操作里设备 ID 基本固定为 `1`
5. 当前是“逐寄存器读取”，不是按块合并读取

所以当前系统更准确的说法是：  
它是一个“基于 JSON 配置的 Modbus TCP 多设备轮询采集器”，而不是完整的“多协议 Modbus 采集框架”。

---

## 8. 去重链路

### 8.1 单寄存器去重

`processing/deduplication.py` 中的 `DeduplicationManager` 负责单寄存器级别的去重。

核心能力：

- 首值是否必存
- 最小时间间隔
- 最大时间间隔强制存储
- 忽略零值
- 始终存储
- 仅变化时存储
- 阈值变化时存储
- 设备和寄存器缓存上限控制

它内部维护 `RegisterCache`，记录：

- `last_value`
- `last_stored_value`
- `last_stored_time`
- `history`
- `first_value_stored`

### 8.2 全局去重

`processing/global_dedup.py` 中的 `GlobalDeduplicationManager` 是设备级去重层。

它不是针对某个寄存器，而是针对“整个设备快照”做判断。

核心能力：

- 首次整批存储
- 按条件组合判断是否整批存储
- `and` / `or` 条件组合
- 最大间隔强制整批存储
- 出错时是否强制存储

支持的条件类型：

- `change`
- `equal`
- `not_equal`
- `greater`
- `less`
- `greater_equal`
- `less_equal`

### 8.3 当前去重决策的真实分层

当前去重决策不是在一个模块里完成的，而是分散的：

1. `modbus_client.py` 决定先走全局去重还是单点去重
2. `global_dedup.py` 负责设备级判断
3. `deduplication.py` 负责寄存器级判断
4. `main.py` 在预热时还要恢复这两套状态

这说明当前“去重要不要写”是一个跨模块决策，不是单一职责对象。

---

## 9. 批次号链路

`processing/batch.py` 的 `BatchNumberGenerator` 负责批次号逻辑。

### 9.1 批次状态来源

它的状态来自两部分：

1. 本地状态文件 `batch_state.json`
2. TDengine 中业务表的最新批次记录

也就是说，批次号恢复不是单一真相源，而是双来源恢复。

### 9.2 批次号功能

支持：

- 自动递增
- 日期序列
- 时间戳序列
- 自定义前缀
- 纯时间戳

支持触发模式：

- 值变化触发
- 单调触发

支持重置条件：

- 重置为零
- 值减小
- 值变化
- 手动
- 外部设备触发

### 9.3 批次逻辑进入点

批次号不是在写库时才算，而是在 `read_modbus_device()` 读取后、去重前就参与决策。

这意味着：

- 批次号是“采样结果的一部分”
- 批次号会影响最终点是否被组装与入库
- 后续累计量和字段映射还会继续依赖它

---

## 10. 累计量链路

`processing/accumulation.py` 的 `AccumulationManager` 负责累计量逻辑。

### 10.1 累计量模式

支持：

- `continuous`
- `on_change`
- `incremental`

### 10.2 重置条件

支持：

- 阈值重置
- 本设备寄存器重置
- 外部设备寄存器重置
- 外部批次字段重置
- 内部批次字段重置
- 时间间隔重置

### 10.3 当前累计量的真实依赖

累计量并不是拿到当前寄存器值就能算，它还依赖：

1. 当前点的主值或计算值
2. 本轮全部设备的原始值
3. 当前批次号
4. 历史累计状态
5. 外部设备缓存值
6. 某些情况下的数据库查询结果

因此，累计量逻辑实际上已经跨入了“领域服务”的复杂度，不再是简单字段加工。

---

## 11. 计算与转换链路

### 11.1 转换

`processing/conversion.py` 的 `ConversionProcessor` 负责：

- 数值缩放
- 偏移
- 范围限制
- 字符串编码转换
- 去空字符
- 截断
- 值映射
- 布尔映射

### 11.2 计算

`processing/calculation.py` 的 `apply_calculation()` 负责：

- 顺序执行运算步骤
- 从寄存器或常量取操作数
- 小数位处理
- 结果字段命名
- 单位字段生成

### 11.3 当前执行位置

这两类逻辑不是在读取时完成，而主要在 `write_to_tdengine_sync()` 阶段执行。

这意味着当前系统的“point”在读取后并不是最终值，而更像是“待写入原料”。

---

## 12. 数据库存储链路

`modbus_collector/database.py` 是当前采集器最重的存储层。

### 12.1 TDengineClient 的职责

`TDengineClient` 负责：

- 建立连接
- 重连
- 创建数据库
- 切换数据库
- 执行 SQL
- 缓存已经创建过的 stable 和 table

### 12.2 模板与字段映射

当前 schema 是动态生成的。

关键函数：

- `generate_template_id(registers)`
- `build_tdengine_fields(registers, batch_config=None)`
- `build_tdengine_tags()`
- `get_device_tags(device_config)`
- `get_field_mapping(registers, batch_config=None)`

### 12.3 字段顺序规则

字段顺序非常重要，当前顺序是：

1. 批次字段
2. 主值字段
3. 原始值字段
4. 累计量字段
5. 计算结果字段

这里不是单纯显示顺序，而是实际建表和插入字段顺序。  
只要顺序变了，stable 结构和 `field_mapping` 都会变。

### 12.4 子表命名规则

子表名当前来源于 `device_name`，会进行清洗和标准化。

这会带来几个重要后果：

1. 改设备名可能导致写入目标表变了
2. 批次恢复也会受影响
3. 历史数据延续性和设备命名绑在一起

### 12.5 写库主流程

`write_to_tdengine_sync()` 当前做了以下事情：

1. 更新累计量需要的外部设备缓存
2. 生成子表名
3. 确保 stable 存在
4. 确保 sub table 存在
5. 按时间戳分组点数据
6. 依照字段映射重建输出顺序
7. 执行转换逻辑
8. 执行计算逻辑
9. 执行累计量逻辑
10. 组装最终数据点
11. 生成 INSERT SQL
12. 执行写入
13. 更新监控写入统计

这说明它已经远超“数据库适配层”的职责。

---

## 13. 连续表合并链路

`processing/table_merger.py` 的 `ContinuousTableMerger` 是一条独立后台链路。

### 13.1 功能定位

它根据主配置中的 `table_merger` 段：

- 建 merged table
- 周期性扫描源表增量
- 根据时间窗口把两张表做近邻合并
- 把结果持续写入目标表

### 13.2 当前运行方式

它不是按需调用，而是在采集器启动后，如果配置开启，就作为一个后台 `asyncio task` 持续运行。

### 13.3 初次启动策略

它会把“最后处理时间戳”初始化到源表当前最大时间戳。  
这意味着首次启动时默认不会回补历史数据，而是从“当前以后”开始增量合并。

### 13.4 与 GUI 表合并的关系

GUI 中也有 `dialogs/table_merger.py`，但它不是同一套运行时对象。  
当前系统存在两套“表合并”概念：

1. 运行时后台连续合并
2. GUI 中的手动或配置式表合并

概念接近，但实现没有统一抽象。

---

## 14. 监控链路

### 14.1 Prometheus 监控

`monitoring/prometheus.py` 的 `PrometheusMonitor` 负责：

- 启动 Prometheus HTTP 服务
- 暴露采集器指标
- 记录去重与全局去重指标
- 记录设备在线数
- 记录采样耗时和插入速率
- 周期性将监控指标写回数据库

### 14.2 系统监控

`monitoring/system_metrics.py` 的 `SystemMetricsCollector` 负责：

- CPU
- 内存
- 交换区
- 磁盘
- 网络
- 进程线程
- 运行时长

### 14.3 监控不是纯观测层

当前监控层会：

1. 开 HTTP 服务
2. 起后台线程
3. 自己建监控表
4. 自己写数据库

所以它不只是 metrics exporter，而是一个“带持久化能力的监控子系统”。

---

## 15. GUI 体系完整结构

`Modbus_Tool.py` 不是简单外壳，而是另一个系统整合点。

### 15.1 CollectorThread

`CollectorThread` 的职责：

- 在 QThread 中启动采集器
- 创建自己的 asyncio event loop
- 传入 `stop_event`
- 捕获热重载状态
- 在停止时协同取消任务并关闭 loop

这意味着 GUI 运行采集器时，采集器不是主线程运行，而是在 Qt 线程里跑独立事件循环。

### 15.2 ModbusConfigTool

这是内嵌配置编辑器，负责维护配置文件。

### 15.3 StringMappingToolWidget

这个工具针对 STRING 寄存器的 `conversion.value_mapping` 做分组同步编辑。

它会：

1. 扫描所有 STRING 寄存器
2. 按 `(group_name, address)` 聚合
3. 统一编辑映射表
4. 批量同步到配置
5. 保存回 JSON

### 15.4 DatabaseManagerWidget

这个工具负责：

1. 连接 TDengine
2. 浏览数据库、stable、table
3. 查看数据
4. 建表
5. 删表
6. 批量删除时窗内数据

这个模块还有专门的删除安全约束，配套了 `utils.py` 的 SQL 标识符和时间戳校验。

### 15.5 DualToolMainWindow

它把这些工具组装起来，并额外负责：

- 日志区
- 启停采集按钮
- 热重载状态显示
- 配置文件切换同步
- 托盘
- 自动启动倒计时

---

## 16. 配置工具的内部结构

`modbus_config_tool/main.py` 是当前配置编辑的中心。

### 16.1 左侧区域

- 配置文件选择
- 数据库配置
- 设备树

### 16.2 右侧区域

- 设备基础信息
- 寄存器配置表
- 全局去重配置
- 批次号配置
- 表合并配置

### 16.3 寄存器表

`widgets/register_table.py` 负责寄存器行级别配置。

每一行除了可见字段，还维护多组隐藏配置：

- `conversion_configs`
- `deduplication_configs`
- `accumulation_configs`
- `calculation_configs`

也就是说，界面中的一行寄存器不是简单表格行，而是一个“配置聚合实体”。

### 16.4 保存行为

保存时，工具会把界面状态重新汇总为配置 JSON：

- 顶层写 `version`
- 顶层写 `database`
- 顶层写 `devices`
- 顶层写 `table_merger`

每个设备写：

- 设备连接信息
- 元数据
- `registers`
- `global_deduplication`
- `batch_number_generator`

每个寄存器写：

- 基本字段
- `conversion`
- `deduplication`
- `accumulation`
- `calculation`

### 16.5 配置工具对运行语义的直接影响

配置工具不仅在“保存数据”，还在“裁决语义”。

例子：

- 当设备启用全局去重时，单寄存器去重不再保存
- v1 到 v2 配置会自动迁移
- 旧 global dedup 格式会被自动转换成新格式

这意味着：  
配置工具当前不是纯编辑器，而是半个“配置迁移与语义整形器”。

---

## 17. 配置数据模型

当前主配置文件可抽象成：

```text
Config
├── version
├── database
│   ├── ip
│   ├── port
│   ├── database
│   └── default_store_raw
├── devices[]
│   ├── ip
│   ├── port
│   ├── protocol
│   ├── sample_interval
│   ├── device_name
│   ├── device_type
│   ├── location
│   ├── group_name
│   ├── global_deduplication
│   ├── batch_number_generator
│   └── registers[]
│       ├── address
│       ├── name
│       ├── type
│       ├── description
│       ├── note
│       ├── conversion
│       ├── deduplication
│       ├── accumulation
│       └── calculation
└── table_merger
```

当前运行时会把这个 JSON 进一步衍生成：

1. 设备调度状态
2. 字段映射
3. 模板 ID
4. 去重缓存
5. 批次状态
6. 累计量状态
7. 监控状态

因此，现状是“一个配置模型驱动多个运行时模型”。

---

## 18. 当前真正处于执行链的模块与非执行链模块

### 18.1 确认处于执行链的模块

- `run_collector.py`
- `Modbus_Tool.py`
- `modbus_collector/main.py`
- `modbus_collector/modbus_client.py`
- `modbus_collector/database.py`
- `modbus_collector/config_watcher.py`
- `modbus_collector/utils.py`
- `modbus_collector/processing/conversion.py`
- `modbus_collector/processing/calculation.py`
- `modbus_collector/processing/deduplication.py`
- `modbus_collector/processing/global_dedup.py`
- `modbus_collector/processing/batch.py`
- `modbus_collector/processing/accumulation.py`
- `modbus_collector/processing/table_merger.py`
- `modbus_collector/monitoring/prometheus.py`
- `modbus_collector/monitoring/system_metrics.py`
- `modbus_config_tool/main.py`
- `modbus_config_tool/widgets/*.py`
- `modbus_config_tool/dialogs/*.py`
- `tests/test_regressions.py`

### 18.2 当前存在但未进入主执行链的模块或资源

- `modbus_collector/processing/device_merger.py`
- `alert_rules.yml`
- 历史分析文档类文件

其中：

- `device_merger.py` 当前没有看到被主流程引用
- `alert_rules.yml` 当前没有看到被运行时代码接入

因此，这两者目前更像“遗留能力”或“未来预留”，而不是当前功能闭环的一部分。

---

## 19. 当前系统的隐性约束

这部分是重构最容易漏掉、但最危险的地方。

### 19.1 `device_name` 承担了多个角色

它当前同时影响：

- GUI 显示
- 设备标签
- TDengine 子表名生成
- 批次恢复查询定位

改名不是 UI 变更，而可能是存储语义变更。

### 19.2 寄存器顺序会影响表结构

`template_id` 和字段生成都依赖寄存器顺序。  
所以“调整寄存器顺序”在现状中不是无害操作，而可能意味着 schema 变化。

### 19.3 协议字段不等于协议能力

配置有 `protocol`，但当前真正实现主要是 TCP。  
以后如果重构时只看配置不看运行链，会误判系统已具备协议抽象。

### 19.4 去重和批次都依赖历史状态

它们不是纯函数。  
不把恢复逻辑一起搬走，就会在重构后出现“启动后首轮大量误写”或“批次跳号”的问题。

### 19.5 监控层带数据库副作用

监控不是只读。  
它会自己写监控表，所以拆分时不能当作纯观测插件直接拔掉。

### 19.6 连续表合并和主采集器共享数据库语义

表合并是后台并发任务，会和业务表同时存在。  
拆库或拆线程模型时要一起考虑。

### 19.7 GUI 不是纯前端

GUI 当前会：

- 迁移配置
- 筛选配置
- 决定某些配置是否保存
- 控制热重载回避策略

因此 GUI 已经带了部分业务规则。

---

## 20. 当前最值得优先警惕的问题

1. 采集、领域处理、存储适配严重缠绕在一起
2. `write_to_tdengine_sync()` 过胖
3. 去重决策散落多个文件
4. 配置工具兼做迁移器和语义裁决器
5. 表名、批次、设备名耦合过深
6. `protocol`、`slave_id` 等概念和真实能力不一致
7. 连续表合并与主采集器没有清晰边界
8. 监控、主采集、GUI 都会触碰数据库

---

## 21. 重构目标

重构不是“文件拆小”，而是把当前系统拆成清晰边界。

建议目标状态如下：

1. 配置模型独立
2. 运行时状态独立
3. 领域处理独立
4. 存储适配独立
5. 设备协议适配独立
6. GUI 与业务规则解耦
7. 监控与主流程解耦
8. 遗留模块和未接线模块明确处置

---

## 22. 目标模块边界图

建议未来目标架构：

```text
┌───────────────────────────────────────────────────────────┐
│                      Application Layer                   │
├───────────────────────────┬───────────────────────────────┤
│ Collector App             │ Desktop GUI App              │
│ CLI / Service             │ Config / Mapping / DB Tool   │
└───────────────┬───────────┴───────────────┬──────────────┘
                │                           │
                ▼                           ▼
┌───────────────────────────┐   ┌───────────────────────────┐
│      Use Case Layer       │   │   Config Editing Layer    │
├───────────────────────────┤   ├───────────────────────────┤
│ load config               │   │ form state                │
│ schedule devices          │   │ validation                │
│ sample once               │   │ config migration          │
│ process sample            │   │ serialization             │
│ persist sample            │   └───────────────────────────┘
│ reload config             │
└───────────────┬───────────┘
                │
                ▼
┌───────────────────────────────────────────────────────────┐
│                      Domain Layer                         │
├───────────────────────────────────────────────────────────┤
│ DeviceSnapshot │ DedupPolicy │ BatchService │ CalcService │
│ Conversion     │ Accumulation │ TableMergePolicy          │
└───────────────┬───────────────────────────────────────────┘
                │
                ▼
┌───────────────────────────────────────────────────────────┐
│                    Infrastructure Layer                   │
├───────────────────────────────────────────────────────────┤
│ Modbus adapter │ TDengine adapter │ Prometheus adapter    │
│ Config file    │ Batch state store│ Watchdog adapter      │
└───────────────────────────────────────────────────────────┘
```

这个目标架构的核心思想是：

- 读取设备是基础设施
- 去重/批次/累计量是领域逻辑
- 写 TDengine 是基础设施
- 调度和流程编排是应用层
- GUI 只负责编辑和触发，不负责领域裁决

---

## 23. 推荐拆分模块清单

### 23.1 Config Domain

职责：

- 定义标准配置模型
- 做配置版本迁移
- 负责 JSON 序列化和反序列化
- 统一校验规则

从现有代码中可抽出的来源：

- `modbus_collector/main.py` 中 `load_config()`、`convert_old_config()`
- `modbus_config_tool/main.py` 中配置保存和迁移逻辑

### 23.2 Sampling Domain

职责：

- 定义单设备采样结果
- 定义整轮采样结果
- 管理采样调度状态

来源：

- `CollectorState`
- `main.py` 中的调度循环

### 23.3 Device Adapter

职责：

- 连接池
- 协议分发
- 实际设备读取
- 原始寄存器解码

来源：

- `modbus_client.py`

### 23.4 Processing Domain

职责：

- 转换
- 计算
- 批次
- 去重
- 累计量

来源：

- `processing/*.py`

### 23.5 Persistence Domain / Adapter

职责：

- 模板和字段映射
- stable/table 管理
- 写入 SQL 生成
- 查询恢复数据

来源：

- `database.py`

### 23.6 Monitoring Module

职责：

- 指标采集
- 指标暴露
- 指标持久化

来源：

- `monitoring/*.py`

### 23.7 Runtime Services

职责：

- 热重载
- 连续表合并后台任务
- 优雅停机

来源：

- `config_watcher.py`
- `table_merger.py`
- `main.py` 关闭流程

### 23.8 GUI Layer

职责：

- 编辑配置
- 展示状态
- 启停采集
- 数据库管理工具

来源：

- `Modbus_Tool.py`
- `modbus_config_tool/*`

---

## 24. 推荐拆分顺序

这里的顺序按“最小风险优先”设计，不按代码量设计。

### 第 0 阶段：冻结基线

目标：

- 先固定当前行为边界
- 不做结构变化
- 防止“边拆边漂移”

执行内容：

1. 确认这份文档为当前架构基线
2. 补一份当前配置样例说明
3. 确认哪些文件属于遗留未接线模块
4. 运行并记录现有回归测试结果

产出：

- 架构基线文档
- 回归测试基线
- 遗留模块清单

风险：

- 风险低

### 第 1 阶段：抽离配置域

目标：

- 把配置加载、迁移、校验、保存变成统一入口

建议动作：

1. 新建统一 `config schema / config service`
2. 把 `load_config()` 和 GUI 的迁移逻辑合并
3. 把 JSON 保存、原子保存、外部保存时间标记抽成统一 API
4. 让采集器和 GUI 都只依赖这个配置服务

完成标志：

- 采集器不再自己做旧格式转换
- GUI 不再自己持有一套不同的保存规则
- `save` 和 `save as` 语义统一

风险：

- GUI 保存后热重载可能行为变化
- 老配置兼容性可能出问题

回归重点：

- 老配置能否正常打开
- 普通保存和另存为是否都能被采集器读取
- GUI 保存后是否误触发多次热重载

### 第 2 阶段：抽离领域处理层

目标：

- 把转换、计算、去重、批次、累计量，从采集器和数据库层剥离

建议动作：

1. 定义统一输入输出模型，例如 `RawSample`、`ProcessedSample`
2. 让 `ConversionProcessor`、`BatchNumberGenerator`、`DeduplicationManager`、`AccumulationManager` 不直接依赖数据库客户端
3. 明确“读取后处理”的标准流水线

建议流水线：

```text
Raw Registers
-> Decode
-> Batch Evaluate
-> Dedup Evaluate
-> Convert
-> Calculate
-> Accumulate
-> Persistence Payload
```

完成标志：

- `write_to_tdengine_sync()` 不再负责业务计算
- `modbus_client.py` 不再深度持有领域判断

风险：

- 去重时机变化会导致写入量变化
- 批次号进入时机变化会导致批次错位
- 累计量跨设备重置可能失效

回归重点：

- 首次启动后写入量是否异常
- 批次切换是否保持旧行为
- 累计量是否与旧版本一致

### 第 3 阶段：抽离存储适配层

目标：

- 让 TDengine 成为真正的适配器，不再承载领域判断

建议动作：

1. 把模板生成与字段映射抽成独立 schema mapper
2. 把 insert payload 生成独立出来
3. 把 SQL 执行与错误重试留在 adapter 中
4. 把批次恢复查询与普通写入查询分别抽成 query service

完成标志：

- `database.py` 只做 schema、query、insert、reconnect
- 业务规则不再散落其中

风险：

- 字段顺序错位
- stable/table 重建行为异常
- NULL 格式化与字符串转义回归

回归重点：

- 建表结构是否一致
- 同一配置下写入列顺序是否一致
- 非法值是否仍写入 NULL

### 第 4 阶段：抽离调度与运行时编排

目标：

- 把 `main.py` 从大脚本变成 orchestrator

建议动作：

1. 抽出 Scheduler
2. 抽出 SampleCycle use case
3. 抽出 ShutdownCoordinator
4. 抽出 ReloadCoordinator

完成标志：

- `main.py` 只负责组装服务和启动
- 调度、热重载、停机有各自对象

风险：

- 停机时资源未收干净
- 表合并任务取消不彻底
- 停止过程中还有新任务提交

回归重点：

- 停止时是否还有 lingering task
- 关闭顺序是否仍安全
- 热重载失败时是否仍保留旧配置

### 第 5 阶段：抽离 GUI 业务规则

目标：

- GUI 只做编辑与显示，不再负责隐藏语义裁决

建议动作：

1. 把配置迁移逻辑移出 GUI
2. 把保存过滤规则移到配置层
3. 把 STRING 映射同步变成配置服务上的批量操作
4. 让 GUI 通过 service 接口拿和存配置

完成标志：

- GUI 不再拥有独立配置语义
- 命令行和 GUI 使用同一份配置 API

风险：

- 某些表单行为与旧界面不一致
- 用户感觉“保存后内容变了”

回归重点：

- GUI 编辑后 JSON 是否稳定
- STRING 批量同步是否还正确
- 多工具切换配置文件时是否仍同步

### 第 6 阶段：协议和设备抽象升级

目标：

- 为未来支持 RTU、多 slave、多读取策略打基础

建议动作：

1. 把 `protocol` 变成真正的 adapter 分派字段
2. 明确 `unit_id/slave_id`
3. 区分“逐点读取”和“按块读取”策略
4. 定义统一设备驱动接口

完成标志：

- 系统能力和配置字段语义一致

风险：

- 与现有 TCP 行为不兼容
- 配置迁移复杂

回归重点：

- 现有 TCP 设备无感升级
- 旧配置默认值兼容

### 第 7 阶段：清理遗留与统一概念

目标：

- 清理未接线模块
- 统一重复概念

建议动作：

1. 判断 `device_merger.py` 保留还是删除
2. 判断 `alert_rules.yml` 进入实现还是归档
3. 统一“表合并”概念和入口
4. 更新 README 和程序文档

完成标志：

- 仓库中每个模块都有明确地位

风险：

- 删除遗留代码时误删被间接依赖内容

回归重点：

- 搜索引用链
- 跑完整回归测试

---

## 25. 每一步拆分时的具体风险清单

### 25.1 配置域风险

- 老版本配置字段丢失
- `sample_interval` 默认值变化
- `group_name` 迁移不一致
- 保存顺序变化导致 diff 噪声
- GUI 保存后的热重载风暴

### 25.2 去重风险

- 首值策略变化
- 最小间隔和最大间隔判断边界变化
- 全局去重与单点去重优先级变化
- 启动预热不完整导致首轮大量写入

### 25.3 批次风险

- 批次恢复时机变了
- 触发值基线没恢复
- `restored_without_trigger_baseline` 语义丢失
- 外部设备触发路径失效

### 25.4 累计量风险

- 跨设备缓存未更新
- 按批次重置失效
- 计算结果作为累计来源时顺序出错
- 增量模式把负值变化算错

### 25.5 TDengine 风险

- stable 字段顺序变化
- 子表名生成规则变化
- 插入列和值错位
- 字符串清洗规则变化
- 非法数值不再落 NULL

### 25.6 调度与停机风险

- 停止后仍发起写入
- 合并任务取消不干净
- 连接池未完全关闭
- 监控线程未完全停止

### 25.7 GUI 风险

- 配置编辑器和运行时使用不同配置语义
- STRING 映射工具同步范围改变
- 数据库管理器误删保护退化

---

## 26. 回归测试清单

下面这份清单建议作为重构期间的持续回归基线。

### 26.1 现有测试必须持续保留

当前 `tests/test_regressions.py` 已覆盖的重要点：

1. 采集器优雅关闭
2. 热重载失败后保留最后有效配置
3. 数据库初始化顺序正确
4. 非法转换值写入 NULL
5. 停机期间不再提交新工作
6. 批量删除 SQL 安全性

### 26.2 建议新增的配置域测试

1. v1 配置迁移到 v2 的结果快照测试
2. 普通保存与另存为生成结果一致测试
3. GUI 保存后 `set_external_save_time()` 行为测试
4. 全局去重开启时单点去重是否被正确省略

### 26.3 建议新增的去重测试

1. 首值存储
2. 忽略零值
3. 最小间隔拦截
4. 最大间隔强制存储
5. 阈值变化判定
6. 全局去重 `and` 逻辑
7. 全局去重 `or` 逻辑
8. 预热恢复后首轮无异常爆量写入

### 26.4 建议新增的批次测试

1. 状态文件恢复
2. 数据库最新批次恢复
3. 无 trigger 基线时的首次样本行为
4. 外部设备重置
5. 手动重置条件
6. 日期序列与时间戳序列边界

### 26.5 建议新增的累计量测试

1. continuous 模式
2. on_change 模式
3. incremental 模式
4. 阈值重置
5. 本寄存器重置
6. 外部设备重置
7. 内部批次字段重置
8. 外部批次字段重置

### 26.6 建议新增的存储测试

1. `template_id` 对寄存器顺序敏感的快照测试
2. `field_mapping` 顺序快照测试
3. 子表名清洗规则测试
4. BOOL / STRING / RAW_BYTES / FLOAT 系列格式化测试
5. 相同输入在重构前后生成的 insert payload 一致性测试

### 26.7 建议新增的调度测试

1. 多设备不同采样周期调度
2. 停止信号到达后不再创建新采样任务
3. 热重载期间采样不中断
4. 连续表合并任务与主采样协同停止

### 26.8 建议新增的 GUI 测试

1. GUI 打开旧配置并保存后配置仍可运行
2. STRING 批量同步正确传播到同组同地址寄存器
3. 配置文件切换后内嵌工具状态同步
4. 删除数据库数据时窗口校验仍生效

---

## 27. 建议的执行节奏

如果按可落地方案推进，建议节奏如下：

### 第 1 周

- 固化基线文档
- 补配置域测试
- 补去重与批次的关键快照测试

### 第 2 周

- 抽配置域
- 统一保存与迁移逻辑
- 接通 GUI 与采集器的共享配置服务

### 第 3 周

- 抽处理域
- 把转换、计算、批次、去重、累计量整理成标准流水线

### 第 4 周

- 抽存储适配
- 缩瘦 `write_to_tdengine_sync()`
- 做 payload 一致性对比

### 第 5 周

- 抽调度与停机协同
- 把 `main.py` 变成 orchestrator

### 第 6 周

- 清理 GUI 业务规则
- 清理遗留模块
- 更新文档

---

## 28. 推荐第一批交付物

如果现在就开始进入实操阶段，建议先做下面这些交付物：

1. `docs/` 或当前目录下保留这份架构文档
2. 一份统一配置模型定义文档
3. 一组字段映射与 payload 的快照测试
4. 一组去重、批次、累计量的纯逻辑测试
5. 一份遗留模块处置决议清单

---

## 29. 现阶段最推荐的重构起手式

最推荐的起手方式不是直接改 `main.py`，而是先做两件事：

1. 把配置模型统一
2. 把处理流水线标准化

原因：

- 这两步收益最大
- 对现有外部行为影响相对可控
- 能立刻降低 GUI 和采集器的双重语义问题
- 能为后续拆 `database.py` 和 `main.py` 创造清晰边界

不建议第一刀就去做：

- 协议抽象升级
- 全量 GUI 改造
- 直接重写写库层

因为这些动作跨度太大，容易把现有隐性语义一起打散。

---

## 30. 最终结论

当前 `ModbusToDB` 的本质不是“一个 Modbus 采集脚本”，而是一个：

“配置驱动的多设备 Modbus TCP 采集系统，内含去重、批次号、累计量、动态 schema 映射、TDengine 写入、监控、热重载与 GUI 管理能力。”

它当前最大的问题不是功能缺失，而是边界不清：

- 配置、领域、调度、存储、GUI 都有交叉职责
- 多个模块共享同一语义，却没有统一抽象
- 若直接大改，最容易把批次、去重、字段顺序、热重载这些隐性规则改坏

因此，正确重构路径应当是：

1. 先冻结现状语义
2. 再抽配置域
3. 再抽处理域
4. 再抽存储适配
5. 最后处理调度和 GUI

只有这样，才是在“不丢功能、不打乱行为、不破坏历史数据语义”的前提下，把这个系统真正整理成长期可维护的框架。
