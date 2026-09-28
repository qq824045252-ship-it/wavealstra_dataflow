# ModbusToDB：Modbus 数据采集与 TDengine 入库维护手册

本文档的目标不是宣传功能，而是让 AI 或开发者在修改 bug、增减功能、排查运行问题时，能快速判断应该看哪个文件、改哪个函数、注意哪些约束。

如果你打算修改代码，建议先按这个顺序：

1. 先看 [文档索引.md](文档索引.md)，找到对应模块的说明文档。
2. 再看对应的 `.md` 文档。
3. 改完代码后，同步更新对应文档；如果新增文档，再回填到索引。

更完整的流程约定写在 [开发与文档同步约定.md](开发与文档同步约定.md)。

## 1. 这个目录实际做什么

`ModbusToDB/` 是 Modbus TCP 数据采集与 TDengine 入库工具。它读取 `modbus_config.json` 中配置的多个 Modbus 设备，按设备采样周期读取 Holding Register，将读取值经过去重、转换、计算、累加、批号生成等处理后写入 TDengine。

当前默认配置文件 `modbus_config.json` 包含：

- **配置版本**：`2.0`
- **设备数量**：9 个
- **寄存器定义总数**：288 个
- **默认数据库**：`192.0.2.32:6030/modbusdb`
- **表合并**：默认启用，`merge_interval_seconds=1`，`time_window_ms=100`

这个目录同时提供两种主要运行方式：

- **GUI 模式**：`Modbus_Tool.py`，PyQt6 多功能窗口，包含配置工具、STRING 映射工具、数据采集启停、数据库管理和备份相关界面。
- **命令行采集模式**：`run_collector.py`，直接启动 `modbus_collector.main.main()`，用于后台采集和表合并。

## 2. 文件地图

| 文件/目录 | 真实职责 | 修改建议 |
|---|---|---|
| `Modbus_Tool.py` | GUI 总入口。包含主窗口、采集线程、STRING 映射、数据库管理、备份任务、托盘/日志/启停控制。 | 改界面集成、采集按钮、线程停止、数据库操作面板、打包入口时看这里。 |
| `run_collector.py` | 命令行采集入口。调用 `modbus_collector.main.main()`。 | 只改无 GUI 启动提示或默认入口时看这里。 |
| `modbus_config.json` | 默认采集配置。包含数据库、设备、寄存器、去重、批号、转换、计算、累加和表合并配置。 | 改实际采集点位、字段名、采样周期、数据库连接、表合并任务时改这里或通过 GUI 保存。 |
| `local_modbus_config*.json` | 本地/历史配置样例或备份。 | 不要默认认为它们是当前运行配置。 |
| `modbus_collector/main.py` | 采集主循环。负责加载配置、初始化 TDengine、预热读取、调度采样、热加载、监控、表合并和安全关闭。 | 改采集生命周期、热加载、调度、停止顺序、监控集成时优先看这里。 |
| `modbus_collector/modbus_client.py` | Modbus TCP 异步读取和连接池。负责地址映射、读 Holding Register、类型解码、去重前数据点生成。 | 改读取协议、数据类型解码、连接复用、超时/重试策略时看这里。 |
| `modbus_collector/database.py` | TDengine 客户端、建库建表、字段映射、SQL 写入、模板 ID、数据库事件回调。 | 改入库表结构、字段顺序、SQL、安全校验、重连策略时看这里。 |
| `modbus_collector/config_watcher.py` | 配置文件监测和热加载状态。 | 改 watchdog 行为、防抖、保存后跳过重载逻辑时看这里。 |
| `modbus_collector/utils.py` | 通用工具。包含 SQL 标识符校验、字段名清洗、寄存器跨度、字符串解码、批量删除 SQL 构造。 | 改地址跨度、字段名规则、批量删除安全策略时看这里。 |
| `modbus_collector/processing/` | 数据处理模块。包含转换、计算、累加、去重、全局去重、批号生成、表合并。 | 改业务处理规则时优先改对应模块，不要塞进主循环。 |
| `modbus_collector/monitoring/` | Prometheus 和系统指标监控。 | 改采集指标、系统指标、监控落盘时看这里。 |
| `modbus_config_tool/main.py` | 独立配置工具主窗口。负责设备树、数据库配置、配置保存/加载、表合并配置入口。 | 改配置编辑界面、保存格式、设备/寄存器操作时看这里。 |
| `modbus_config_tool/dialogs/` | 各类配置对话框。包含转换、计算、累加、去重、全局去重、批号、表合并。 | 改某个高级配置 UI 时改对应对话框。 |
| `modbus_config_tool/widgets/` | 配置工具复用控件。 | 改设备信息区、寄存器表格行为时看这里。 |
| `tdengine_backup_manager.py` | TDengine 备份管理相关逻辑。 | 改数据库备份/恢复相关功能时看这里。 |
| `tests/test_regressions.py` | 回归测试。覆盖采集生命周期、热加载失败保护、TDengine 启动连接、转换失败写 NULL、停止协调、批量删除安全等。 | 改采集主循环、数据库、停止逻辑、SQL 安全逻辑后必须运行。 |
| `logs/` | 运行日志。 | 排查 GUI 或采集器长期运行问题时先看最新日志。 |
| `batch_state.json` | 批号生成器的本地状态持久化文件。 | 不要随意删除；重启恢复批号状态时会用到。 |

## 3. 依赖与运行环境

项目根目录 `pyproject.toml` 声明：

- **Python**：`>=3.10`
- **Modbus**：`pymodbus>=3.12.0,<3.13.0`
- **TDengine Python 客户端**：`taospy>=2.8.0`
- **GUI**：`pyqt6>=6.5.0`
- **配置热加载**：`watchdog>=3.0.0`
- **监控**：`prometheus-client>=0.17.0`、`psutil>=5.9.0`
- **打包**：`pyinstaller>=6.0.0`

在 Windows 当前环境中，不要假设裸 `python` 命令可用；优先从项目根目录使用：

```powershell
uv run python ModbusToDB/Modbus_Tool.py
uv run python ModbusToDB/run_collector.py
uv run python ModbusToDB/tests/test_regressions.py
```

## 4. 快速运行

从项目根目录 `c:\Users/user\Desktop\modbus_project` 执行 GUI：

```powershell
uv sync
uv run python ModbusToDB/Modbus_Tool.py
```

只启动采集器和表合并：

```powershell
uv run python ModbusToDB/run_collector.py
```

运行回归测试：

```powershell
uv run python ModbusToDB/tests/test_regressions.py
```

禁用配置文件热加载后运行采集器：

```powershell
$env:MODBUS_COLLECTOR_WATCHDOG="0"
uv run python ModbusToDB/run_collector.py
```

## 5. 配置文件格式

入口字段主要包括：

- **`version`**：配置版本。
- **`database`**：TDengine 连接和默认存储策略。
- **`devices`**：设备列表，每个设备包含 IP、端口、寄存器和高级处理配置。
- **`table_merger`**：连续表合并配置。

最小示例：

```json
{
  "version": "2.0",
  "database": {
    "ip": "127.0.0.1",
    "port": 6030,
    "database": "modbusdb",
    "user": "root",
    "password": "CHANGE_ME",
    "default_store_raw": true
  },
  "devices": [
    {
      "ip": "127.0.0.1",
      "port": 1502,
      "protocol": "ModbusTCP",
      "sample_interval": 1.0,
      "device_name": "device_one",
      "group_name": "default",
      "registers": [
        {
          "address": 40001,
          "name": "temperature",
          "type": "UINT16",
          "description": "温度"
        }
      ]
    }
  ],
  "table_merger": {
    "enabled": true,
    "merge_interval_seconds": 1,
    "time_window_ms": 100,
    "merges": []
  }
}
```

### 5.1 database 字段

| 字段 | 类型 | 必填 | 代码位置 | 说明 |
|---|---:|:---:|---|---|
| `ip` | string | 是 | `main.py` / `database.py` | TDengine 服务地址。 |
| `port` | int | 否 | `TDengineClient.__init__` | 默认 `6030`。 |
| `database` | string | 是 | `TDengineClient.create_database` / `use_database` | 目标数据库名，会经过 SQL 标识符校验。 |
| `user` | string | 否 | `main.py` / `table_merger.py` | 默认 `root`。 |
| `password` | string | 否 | `main.py` / `table_merger.py` | 默认 `CHANGE_ME`。 |
| `default_store_raw` | bool | 否 | `database.py` | 影响转换字段是否保留原始值的默认策略。 |

### 5.2 device 字段

| 字段 | 类型 | 必填 | 代码位置 | 说明 |
|---|---:|:---:|---|---|
| `ip` | string | 是 | `read_modbus_device` | Modbus TCP 设备地址。 |
| `port` | int | 是 | `read_modbus_device` | Modbus TCP 端口。生产配置常用 `502`，本地调试建议使用高端口。 |
| `protocol` | string | 否 | 配置工具/展示 | 当前采集实现按 Modbus TCP 读取 Holding Register。 |
| `sample_interval` | float | 否 | `CollectorState.update_config` | 单设备采样周期，单位秒，默认 `1.0`。 |
| `device_name` | string | 否 | `database.py` | 用于生成 TDengine 子表名；缺省时回退到 `ip_port`。 |
| `device_type` | string | 否 | 配置工具/标签 | 设备元数据。 |
| `location` | string | 否 | 配置工具/标签 | 设备元数据。 |
| `description` | string | 否 | 配置工具/标签 | 设备说明。 |
| `manufacturer` | string | 否 | 配置工具/标签 | 设备元数据。 |
| `model` | string | 否 | 配置工具/标签 | 设备元数据。 |
| `group_name` | string | 否 | 配置工具设备树 | 用于 GUI 分组。 |
| `registers` | array | 是 | `read_modbus_device` | 寄存器列表。为空会返回“设备配置缺少寄存器列表”。 |
| `global_deduplication` | object | 否 | `GlobalDeduplicationManager` | 全局条件去重配置。 |
| `batch_number_generator` | object | 否 | `BatchNumberGenerator` | 批号生成配置。 |

### 5.3 register 字段

| 字段 | 类型 | 必填 | 代码位置 | 说明 |
|---|---:|:---:|---|---|
| `address` | int | 是 | `read_modbus_device` | UI 地址。读取时使用 `address - 40001` 作为 pymodbus offset。 |
| `name` | string | 是 | `database.py` / `utils.clean_field_name` | 数据库字段名来源，会被清洗为小写 SQL 字段。 |
| `type` | string | 是 | `read_modbus_device` / `get_register_span` | 支持 `BOOL`、`INT16`、`UINT16`、`INT32`、`UINT32`、`FLOAT32`、`FLOAT64`、`STRING`、`RAW_BYTES`。 |
| `description` | string | 否 | 配置工具/展示 | 说明文字。 |
| `note` | string | 否 | 配置工具/展示 | 备注。 |
| `length` | int | 否 | `get_register_span` / `decode_modbus_string` | `STRING` / `RAW_BYTES` 的长度相关字段。 |
| `conversion` | object | 否 | `ConversionProcessor` / `database.py` | 缩放、范围限制、编码转换、值映射、原始值/转换值存储列配置。 |
| `calculation` | object | 否 | `processing/calculation.py` / `database.py` | 四则运算和结果字段配置。 |
| `accumulation` | object | 否 | `AccumulationManager` / `database.py` | 累加字段配置，可按内部或外部批号重置。 |
| `deduplication` | object | 否 | `DeduplicationManager` | 单寄存器去重配置。 |

## 6. 支持的数据类型与读取规则

定义位置：`modbus_collector/utils.py` 的 `get_register_span`，读取逻辑：`modbus_collector/modbus_client.py` 的 `read_modbus_device`。

| 配置值 | 读取寄存器数 | 解码规则 |
|---|---:|---|
| `BOOL` | 1 | 读取 Holding Register，取 `raw_regs[0] & 0x0001` 转 bool。 |
| `INT16` | 1 | 读取 1 个寄存器；若值 `>=32768`，减 `65536` 得到有符号值。 |
| `UINT16` | 1 | 读取 1 个寄存器，直接使用无符号值。 |
| `INT32` | 2 | 大端组合 `(reg0 << 16) | reg1`，再按 32 位有符号转换。 |
| `UINT32` | 2 | 大端组合 `(reg0 << 16) | reg1`。 |
| `FLOAT32` | 2 | `struct.pack('>HH')` 后 `struct.unpack('>f')`。 |
| `FLOAT64` | 4 | `struct.pack('>HHHH')` 后 `struct.unpack('>d')`。 |
| `STRING` | `(length + 1) // 2` | 每个寄存器拆高/低字节，自动尝试 GBK/GB2312、UTF-8、ASCII 等编码。 |
| `RAW_BYTES` | `(length + 1) // 2` | 每个寄存器拆高/低字节，结果写十六进制字符串。 |

地址映射：

```text
modbus_addr = address - 40001

40001 -> 0
43001 -> 3000
```

注意：当前采集读取使用 `read_holding_registers(..., device_id=1)`，不要把配置中的 `protocol` 理解成已经支持多协议读取。

## 7. 核心运行流程

命令行入口：

```text
run_collector.py
└─ asyncio.run(main())
   └─ modbus_collector.main.main()
      ├─ load_config()
      ├─ CollectorState.update_config()
      ├─ TDengineClient.connect()
      ├─ create_database()
      ├─ use_database()
      ├─ 初始化 GlobalDeduplicationManager / DeduplicationManager
      ├─ 初始化 BatchNumberGenerator，并尝试从数据库恢复批号状态
      ├─ 初始化 AccumulationManager
      ├─ 初始化 PrometheusMonitor
      ├─ ContinuousTableMerger.from_main_config()
      ├─ ConfigWatcher.start()
      ├─ 预热读取所有设备，恢复去重状态
      └─ while not stop_event.is_set()
         ├─ 根据每个设备 sample_interval 找到本轮待采样设备
         ├─ asyncio.gather(read_modbus_device(...))
         ├─ 更新批号生成器外部寄存器值
         ├─ run_in_executor(write_to_tdengine_sync(...))
         ├─ 更新监控指标
         └─ 定期清理 Modbus 连接池空闲连接
```

单设备读取流程：

```text
read_modbus_device(device_config, ...)
├─ 从连接池获取或创建 AsyncModbusTcpClient
├─ 遍历 registers
│  ├─ count = get_register_span(type, length)
│  ├─ modbus_addr = address - 40001
│  ├─ read_holding_registers(modbus_addr, count=count, device_id=1)
│  └─ 按 type 解码为 Python 值
├─ 批号生成先于去重执行
├─ 应用全局去重或单寄存器去重
└─ 返回 points_to_store, error
```

安全关闭顺序在 `main.py` 的 `finally` 中维护：

```text
停止标志
├─ 停止 ConfigWatcher
├─ 停止表合并任务
├─ 关闭 Modbus 连接池
├─ 保存监控数据
├─ 停止监控线程
└─ 关闭采集 DB 和监控 DB 连接
```

## 8. GUI 与采集核心的关系

`Modbus_Tool.py` 不是另写一套采集逻辑，而是在 `CollectorThread` 中启动核心采集器：

```text
CollectorThread.run()
├─ 创建新的 asyncio event loop
├─ 创建 stop_event
├─ 导入 modbus_collector.main.main
├─ 设置热加载回调 set_hot_reload_callback
├─ 设置数据库事件回调 set_database_event_callback
└─ collector_main(config_path, quiet_mode=True, stop_event=stop_event)
```

GUI 关键类：

| 类 | 职责 |
|---|---|
| `DualToolMainWindow` | 多功能主窗口，集成配置工具、STRING 映射工具和数据采集控制。 |
| `CollectorThread` | 在 `QThread` 中运行异步采集器，负责启动、停止、信号转发和事件循环清理。 |
| `StringMappingConfigTool` | STRING 类型寄存器值映射编辑器。 |
| `TDengineBackupTaskThread` | TDengine 备份任务线程。 |
| `DatabaseConnectionProbe` | 数据库连接探针，避免 GUI 连接测试卡死。 |
| `ModbusConfigTool` | 配置工具窗口，定义在 `modbus_config_tool/main.py`。 |

重要差异：

- **命令行模式**：直接输出日志到控制台，适合后台采集和调试采集主循环。
- **GUI 模式**：使用 `quiet_mode=True` 降低 print 频率，并通过 Qt signal 更新界面，避免频繁输出造成界面卡顿。
- **停止采集**：GUI 通过 `stop_event.set()` 协作式停止，同时有取消 asyncio task 的备用路径。

## 9. 数据处理与入库规则

### 9.1 字段名和表名

字段名处理位置：`modbus_collector/utils.py` 的 `clean_field_name`。

规则：

- 非字母、数字、下划线字符会替换成 `_`。
- 数字开头会添加 `f_` 前缀。
- 最终转为小写。

SQL 标识符安全校验位置：`validate_sql_identifier`。

规则：

- 只允许字母、数字、下划线。
- 必须以字母或下划线开头。
- 默认最大长度 `192`。

### 9.2 转换 conversion

处理位置：`processing/conversion.py` 的 `ConversionProcessor`。

常用配置：

| 子字段 | 作用 |
|---|---|
| `scaling.multiplier` / `scaling.factor` | 数值乘法缩放。 |
| `scaling.offset` | 数值偏移。 |
| `range_limit.min` / `range_limit.max` | 数值范围裁剪。 |
| `value_mapping` | 值映射，常用于状态码转中文。 |
| `encoding_conversion` | 字符串编码转换。 |
| `advanced` | 字符串 trim、去空字符、截断。 |
| `storage.store_raw` | 是否同时保存原始值。 |
| `storage.raw_column` | 原始值列名。 |
| `storage.value_column` | 转换值列名。 |

转换失败会返回 `None`，数据库写入时应表现为 `NULL`，不要把无效值伪装成 `0`。

### 9.3 计算 calculation

处理位置：`processing/calculation.py` 和 `database.py`。

典型字段：

- **`operations`**：运算步骤列表。
- **`operator`**：`+`、`-`、`*`、`/` 等。
- **`operand_type`**：例如 `寄存器`。
- **`operand`**：参与运算的字段或常量。
- **`result_field`**：结果字段名。
- **`decimals`**：结果保留小数位。
- **`store_intermediate`**：是否保存中间值。

### 9.4 累加 accumulation

处理位置：`processing/accumulation.py` 和 `database.py`。

典型字段：

- **`enabled`**：是否启用。
- **`source_type`**：`register` 或 `calculation`。
- **`column_name`**：累加结果列名。
- **`mode`**：累加模式，默认常见为 `continuous`。
- **`initial_value`**：初始值。
- **`factor`**：累加系数。
- **`reset.type`**：可按内部批号字段或外部批号字段重置。

### 9.5 去重 deduplication / global_deduplication

单寄存器去重位置：`processing/deduplication.py`。

全局去重位置：`processing/global_dedup.py`。

默认配置中多台设备启用了 `global_deduplication`，常见条件：

```json
{
  "enabled": true,
  "conditions": [
    { "register": 40037, "type": "change" },
    { "register": 40037, "type": "equal", "value": "1" }
  ],
  "logic": "and",
  "storage": {
    "store_first": true,
    "max_interval": 0,
    "store_on_error": true
  }
}
```

注意：采集启动时会先预热读取，用当前设备值恢复去重状态，避免重启后第一轮大量重复写入。

### 9.6 批号 batch_number_generator

处理位置：`processing/batch.py`，状态文件：`modbus_collector/batch_state.json`。

主循环启动时会：

1. 根据设备配置查找启用批号生成的设备。
2. 查询 TDengine 最新批号记录。
3. 调用 `restore_device_state` 恢复批号状态。
4. 采集中先生成批号，再执行去重。

不要随意删除 `batch_state.json`，否则异常退出后的本地恢复能力会下降。

### 9.7 表合并 table_merger

处理位置：`processing/table_merger.py`。

主配置字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---:|---:|---|
| `enabled` | bool | `true` | 是否启动后台连续合并任务。 |
| `merge_interval_seconds` | number | `1` | 合并循环间隔。 |
| `time_window_ms` | number | `100` | 时间窗口匹配范围。 |
| `merges` | array | `[]` | 合并任务列表。 |

表合并器使用自己的 TDengine 连接。关闭时必须先停表合并任务，再关闭数据库连接。

## 10. 常见修改任务应该改哪里

### 10.1 新增一种寄存器数据类型

必须同步修改：

1. `modbus_collector/utils.py`
   - `get_register_span` 增加读取寄存器跨度。
2. `modbus_collector/modbus_client.py`
   - `read_modbus_device` 增加解码逻辑。
3. `modbus_config_tool/widgets/register_table.py`
   - 如需在配置表中显示或编辑新类型，更新类型选项。
4. `modbus_config_tool/dialogs/*`
   - 如果新类型影响转换、计算、累加或去重 UI，需要同步调整。
5. `tests/test_regressions.py`
   - 增加读取、转换和入库边界测试。

### 10.2 改地址映射规则

优先修改：

- `modbus_collector/modbus_client.py`：`modbus_addr = addr_ui - 40001`
- `modbus_collector/utils.py`：如果跨度规则受影响，改 `get_register_span`

同时检查：

- 默认配置中是否存在 `40001`、`43001` 等 4xxxx 地址。
- 客户端设备文档是使用 0-based offset 还是 4xxxx 逻辑地址。
- 测试中对 `40001 -> 0` 的隐含假设。

### 10.3 改 TDengine 表结构或字段顺序

优先修改：

- `modbus_collector/database.py`
  - `generate_template_id`
  - `get_field_mapping`
  - `create_stable_if_not_exists`
  - `create_table_if_not_exists`
  - `write_to_tdengine_sync`

修改后重点验证：

- 同一个设备已有子表是否兼容新字段。
- 字段顺序是否和配置工具拖拽顺序一致。
- 转换字段是否同时写 raw/value 两列。
- 计算、累加、批号字段是否进入模板。

### 10.4 改配置格式

必须同步修改：

- `modbus_collector/main.py` 的 `load_config` / `convert_old_config`
- `modbus_config_tool/main.py` 的 `save_config` / `load_config_from_file`
- 对应的 `modbus_config_tool/dialogs/*`
- `modbus_config.json` 样例
- `tests/test_regressions.py` 中的 `build_config` 和相关测试

注意：采集器支持旧格式转换，但不要只改 GUI 保存，不改采集器读取。

### 10.5 改采集启停或长期运行稳定性

重点看：

- `modbus_collector/main.py` 的主循环和 `finally` 关闭顺序
- `Modbus_Tool.py` 的 `CollectorThread.run`
- `Modbus_Tool.py` 的 `CollectorThread.stop_collector`
- `Modbus_Tool.py` 的 `DualToolMainWindow.start_collector`
- `Modbus_Tool.py` 的 `DualToolMainWindow.stop_collector`
- `modbus_collector/modbus_client.py` 的连接池关闭和空闲清理

不要只改按钮状态，还要确认：

- `stop_event` 是否设置。
- 新采样任务是否停止创建。
- `run_in_executor` 写库任务是否避免在停止后继续提交。
- 表合并任务是否先于 DB 连接关闭。
- 事件循环关闭前 pending task 是否被处理。

### 10.6 改去重、批号、累加或计算

优先改对应模块：

- 去重：`processing/deduplication.py`
- 全局去重：`processing/global_dedup.py`
- 批号：`processing/batch.py`
- 累加：`processing/accumulation.py`
- 计算：`processing/calculation.py`
- 转换：`processing/conversion.py`

同时检查：

- `modbus_collector/database.py` 是否需要新增字段。
- `modbus_config_tool/dialogs/*` 是否需要支持新配置项。
- `modbus_config.json` 是否需要升级示例。

## 11. 常见故障与定位

### 11.1 启动后 TDengine 连接失败

常见原因：

- `database.ip` 或 `database.port` 不正确。
- TDengine 服务未启动。
- 网络不可达或端口被防火墙阻断。
- 用户名/密码未配置且默认 `root/CHANGE_ME` 不适用。

定位文件：

- `modbus_collector/main.py`：初始化 `TDengineClient`
- `modbus_collector/database.py`：`TDengineClient.connect`
- `Modbus_Tool.py`：GUI 数据库连接探针和错误展示

### 11.2 Modbus 设备读取失败

常见原因：

- 设备 IP 或端口不通。
- 生产端口 `502` 被防火墙拦截。
- 设备不支持 Holding Register 或地址不是 4xxxx 逻辑地址。
- `address - 40001` 后 offset 不符合设备实际文档。
- 读取长度过大或字符串 `length` 配置不对。

定位文件：

- `modbus_collector/modbus_client.py`：连接池、读取和解码逻辑
- `modbus_collector/utils.py`：`get_register_span`、`decode_modbus_string`

### 11.3 修改 JSON 后没有生效

先区分运行方式：

- **采集器正在运行且 watchdog 可用**：`ConfigWatcher` 会监听配置文件变化，触发热加载。
- **设置了 `MODBUS_COLLECTOR_WATCHDOG=0`**：热加载禁用，需要重启采集器。
- **GUI 保存后短时间内**：`config_watcher.py` 会通过 `set_external_save_time` 跳过刚保存触发的重载，避免重复重载。

定位文件：

- `modbus_collector/config_watcher.py`
- `modbus_collector/main.py` 中的 `reload_config`
- `modbus_config_tool/main.py` 的保存逻辑

### 11.4 入库字段缺失或顺序不对

检查顺序：

1. `register.name` 是否被 `clean_field_name` 清洗后改变。
2. 是否启用了 `conversion.storage.store_raw`，导致生成 raw/value 两列。
3. 是否有 `calculation.result_field`。
4. 是否有 `accumulation.column_name`。
5. 是否启用了批号字段。
6. `generate_template_id` 是否因为寄存器顺序变化生成了新模板。

定位文件：

- `modbus_collector/database.py`
- `modbus_collector/utils.py`
- `modbus_config_tool/widgets/register_table.py`

### 11.5 转换后值异常或写成 NULL

常见原因：

- 数值转换字段收到字符串或非法值。
- `scaling.multiplier` / `factor` 配错。
- `value_mapping` key 与实际值类型或空格不匹配。
- `STRING` 解码结果包含不可见字符。

定位文件：

- `processing/conversion.py`
- `modbus_collector/modbus_client.py` 的字符串解码
- `modbus_collector/database.py` 的写入 SQL 构造

### 11.6 停止采集时卡住或闪退

重点检查：

- `stop_event` 是否已经 set。
- `read_modbus_device` 是否卡在连接或读取超时。
- 连接池是否能在 3 秒超时内关闭。
- 表合并任务是否先停止。
- GUI 接收端销毁后是否还在发射 Qt 信号。

定位文件：

- `modbus_collector/main.py` 的 `finally`
- `modbus_collector/modbus_client.py` 的 `ModbusConnectionPool`
- `Modbus_Tool.py` 的 `CollectorThread._safe_emit`
- `tests/test_regressions.py` 的停止协调测试

## 12. 代码不变量

修改时必须保持这些约束，否则容易引入隐蔽 bug：

- **配置入口**：采集器主配置以 `database`、`devices`、`table_merger` 为核心。
- **地址映射**：当前读取默认使用 `address - 40001`。
- **读取功能码**：当前代码读取 Holding Register。
- **从站 ID**：当前读取固定使用 `device_id=1`。
- **设备采样周期**：`sample_interval` 是按设备独立调度，不是全局固定 sleep。
- **字段名安全**：进入 SQL 的数据库名、表名、字段名必须经过清洗或校验。
- **转换失败**：无效转换值应写 `NULL`，不要静默写 `0`。
- **批号顺序**：批号生成先于去重执行。
- **预热读取**：启动时要恢复去重状态，避免重启首轮重复写入。
- **表合并关闭顺序**：先停合并任务，再关数据库连接。
- **GUI 线程**：不要从采集线程直接操作 Qt 控件，使用 signal。
- **停止逻辑**：停止后不要再创建新的采样任务或提交新的 executor 写库任务。
- **本地状态**：不要随意删除 `modbus_collector/batch_state.json`。

## 13. 建议的 AI 修改流程

当 AI 接到这个目录的任务时，按下面流程做，不要盲改：

1. **先判断任务类型**
   - 配置问题：看 `modbus_config.json` 和 `modbus_config_tool/main.py`。
   - 采集读取问题：看 `modbus_collector/modbus_client.py`。
   - 入库问题：看 `modbus_collector/database.py`。
   - GUI 问题：看 `Modbus_Tool.py` 和 `modbus_config_tool/`。
   - 去重/转换/计算/累加/批号问题：看 `modbus_collector/processing/`。
   - 表合并问题：看 `processing/table_merger.py`。
2. **定位权威逻辑**
   - 不要以 README 为准，以代码为准。
   - 地址映射和类型解码以 `modbus_client.py` 为准。
   - 字段名、模板和写库 SQL 以 `database.py` 为准。
   - 配置保存格式以 `modbus_config_tool/main.py` 为准。
3. **最小修改**
   - 不要顺手重构大型 GUI 文件。
   - 不要把业务处理规则塞进采集主循环。
   - 不要绕过 `validate_sql_identifier` 拼 SQL。
4. **补测试**
   - 改生命周期、停止、热加载、数据库写入、安全 SQL 时补 `tests/test_regressions.py`。
   - 改解码或业务处理时增加针对性单元测试。
5. **运行验证**
   - 至少运行 `uv run python ModbusToDB/tests/test_regressions.py`。
   - 需要真实设备或数据库时，先复制本地配置，避免直接连接生产 IP。

## 14. 当前默认配置的风险点

`modbus_config.json` 中很多设备绑定的是 `192.168.0.xxx:502`，数据库指向 `192.0.2.32:6030/modbusdb`。这在开发机上经常会失败，因为本机网络未必能访问这些地址。

如果只是本地调试，建议复制一份配置，例如：

```text
local_debug_modbus_config.json
```

并将设备改成：

```json
"ip": "127.0.0.1",
"port": 1502
```

同时将数据库改成测试 TDengine：

```json
"database": {
  "ip": "127.0.0.1",
  "port": 6030,
  "database": "modbusdb_test",
  "user": "root",
  "password": "CHANGE_ME"
}
```

多台本地模拟设备同时运行时，端口必须不同，例如 `1502`、`1503`、`1504`。

## 15. 最小排错命令

从项目根目录执行回归测试：

```powershell
uv run python ModbusToDB/tests/test_regressions.py
```

只启动采集器：

```powershell
uv run python ModbusToDB/run_collector.py
```

启动 GUI：

```powershell
uv run python ModbusToDB/Modbus_Tool.py
```

如果启动失败，优先检查日志里的：

- `TDengine连接失败`
- `配置文件中缺少数据库配置`
- `配置文件中没有找到设备配置`
- `连接失败（已重试）`
- `读取异常`
- `配置热加载失败`
- `SQL标识符包含非法字符`
- `数据采集线程崩溃`

## 16. 不要做的事

- 不要把 `local_modbus_config*.json` 当作唯一真实配置；默认采集入口读的是 `modbus_config.json`。
- 不要在没有确认网络和数据库环境的情况下直接启动生产配置。
- 不要绕过 `validate_sql_identifier` 手写数据库名或表名 SQL。
- 不要把转换失败的值写成 `0` 来掩盖错误。
- 不要删除启动预热读取逻辑。
- 不要随意删除或重置 `batch_state.json`。
- 不要在 GUI 线程外直接操作 Qt 控件。
- 不要只改 GUI 保存格式，不改采集器读取格式。
- 不要改变关闭顺序为“先关数据库再停表合并”。
- 不要在停止后继续提交新的采样或写库任务。
