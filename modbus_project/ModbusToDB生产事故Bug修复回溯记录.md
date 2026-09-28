# ModbusToDB 生产事故级 Bug 修复回溯记录

## 记录目的

本文件记录本轮针对 `ModbusToDB/` 的生产事故级风险修复内容，方便后续出现采集、批号、入库、备份恢复、表合并等问题时快速回溯。

对应前置排查计划：`ModbusToDB/生产事故Bug排查计划.md`

## 修复范围

本轮修复聚焦 `ModbusToDB/`，主要覆盖：

- 批号生成与预热读取副作用
- 采集关闭时批号状态 flush/持久化线程停止
- TDengine 表名/列名清洗与 SQL 标识符校验
- 写库异常隔离，避免单设备写库异常炸掉主采集循环
- 全寄存器读取失败的显式错误返回
- `NaN/Inf`、除零、无效数值的 NULL 化处理
- 备份恢复默认覆盖生产库风险
- 表合并热加载、停止竞态、列名校验和值格式化
- GUI 采集线程 running 状态判断
- 回归测试覆盖上述关键路径

## 变更文件清单

### 1. `ModbusToDB/modbus_collector/main.py`

关键变更：

- 预热读取调用 `read_modbus_device(..., warmup_mode=True)`。
- 预热只恢复去重状态，不再推进批号生成器。
- 写库 executor 外层增加 `try/except`，单设备写库异常只记录错误，不中断主循环。
- 关闭阶段新增批号状态强制保存：
  - 如果存在 `check_and_persist`，调用 `check_and_persist(force=True)`。
  - 如果存在 `stop_persist_thread`，调用停止持久化线程。
- 批号恢复查询表名改为复用统一的 `get_device_table_name()`，避免启动恢复表名与写库表名不一致。

影响问题：

- 修复预热读取推进批号但不入库导致批号丢失/跳号风险。
- 修复关闭时批号状态可能未落盘或旧 daemon 线程残留风险。
- 修复某设备写库异常导致采集主循环异常退出风险。

### 2. `ModbusToDB/modbus_collector/modbus_client.py`

关键变更：

- `read_modbus_device()` 新增 `warmup_mode` 参数。
- 预热模式直接返回原始点位，不执行批号生成和去重状态变更。
- 寄存器地址、长度增加防御性转换和边界检查：
  - 地址无法转整数则跳过。
  - 地址 `< 40001` 则跳过。
  - 长度无法转整数时回退为 1。
- 当所有寄存器均读取失败时返回 `([], "所有寄存器读取失败")`。
- `FLOAT32/FLOAT64` 解码后如为 `NaN/Inf`，改为 `None`。
- STRING/RAW_BYTES 长度使用 `max(1, length)`。
- 统一用 `_get_register_config(addr)` 根据整数地址匹配配置，兼容 JSON 中地址为字符串的情况。
- 批号触发寄存器支持字符串形式配置。

影响问题：

- 修复设备连接成功但所有寄存器失败时静默无数据的问题。
- 修复非有限浮点值进入 SQL 的风险。
- 修复地址配置为字符串时点位/批号匹配失败的问题。

### 3. `ModbusToDB/modbus_collector/database.py`

关键变更：

- 新增 `_clean_sql_name(name, fallback)`：
  - 基于 `clean_field_name()` 清洗。
  - 去除首尾 `_`。
  - 空值使用 fallback。
  - 数字开头补 `f_`。
  - 调用 `validate_sql_identifier()` 校验。
- 新增 `get_device_table_name(device_config)`：
  - 统一设备子表名生成逻辑。
  - 兼容旧逻辑中的 `d_` 前缀去除。
- 所有来自配置的列名统一清洗/校验：
  - 批号列 `batch_field_name`
  - 转换值列 `value_column`
  - 原始值列 `raw_column`
  - 累加列 `column_name`
  - 四则运算结果列 `result_field`
- `write_to_tdengine_sync()` 使用统一表名 helper。
- `format_tdengine_value()` 增加非有限值处理：
  - `float('nan')`、`float('inf')` 写 `NULL`。
  - 字符串 `'nan'`/`'inf'` 转换后写 `NULL`。

影响问题：

- 修复设备名清洗和 SQL 校验规则不一致导致建表/写库失败风险。
- 修复列名未校验导致 DDL/INSERT 失败或 SQL 注入风险。
- 修复 NaN/Inf 导致 TDengine 写入失败风险。

### 4. `ModbusToDB/modbus_collector/processing/batch.py`

关键变更：

- 恢复后首次采样补记触发基线时调用 `mark_dirty()`。
- 正常采样中触发值变化时，更新 `batch_trigger_value` 并调用 `mark_dirty()`。

影响问题：

- 修复批号恢复后触发基线补记未持久化，重启后再次缺少基线的问题。

### 5. `ModbusToDB/modbus_collector/processing/calculation.py`

关键变更：

- 引入 `math.isfinite()` 检查。
- 主字段、寄存器操作数、常量操作数如为非有限值，返回 `None`。
- 除数为 0 时不再跳过除法，而是返回 `None`。
- 最终结果如为非有限值，返回 `None`。

影响问题：

- 修复除零后跳过运算导致结果错误的问题。
- 修复 NaN/Inf 计算结果进入数据库的问题。

### 6. `ModbusToDB/modbus_collector/processing/table_merger.py`

关键变更：

- 增加 `_db_lock = threading.RLock()`。
- `incremental_merge()` 使用 DB 锁包裹，避免 stop 时关闭正在 executor 中使用的 cursor/connection。
- `stop()` 关闭 cursor/connection 前获取同一 DB 锁。
- 持续合并循环每轮读取最新配置：
  - `enabled`
  - `merge_interval_seconds`
  - `time_window_ms`
  - `merges`
- 表名、列名增加 `validate_sql_identifier()` 校验。
- 新增 `_format_sql_value()`：
  - 字符串转义。
  - 空字符串写 `NULL`。
  - 布尔值写 `true/false`。
  - `NaN/Inf` 写 `NULL`。
- INSERT 列名列表再次校验。

影响问题：

- 修复表合并配置热加载后运行任务仍用旧配置的问题。
- 修复停止期间表合并线程和关闭连接之间的竞态。
- 修复表合并写入非有限值、非法列名风险。

### 7. `ModbusToDB/modbus_collector/utils.py`

关键变更：

- `get_register_span()` 对 STRING/RAW_BYTES 的 `length` 增加防御性转换：
  - 无法转整数时用 1。
  - 小于 1 时强制为 1。

影响问题：

- 修复长度配置异常导致读取跨度异常的问题。

### 8. `ModbusToDB/tdengine_backup_manager.py`

关键变更：

- `_db_exists(database)` 入口先校验数据库名。
- grep 参数使用 `shlex.quote()`，避免命令构造风险。
- `restore_backup()` 新增 `force_drop: bool = False`。
- 未指定目标库时仍使用源库名，但不再默认删除已有库。
- 如果目标库已存在且未显式 `force_drop=True`，直接抛出 `TDengineBackupError`。
- 显式拒绝 `target_database != source_database` 的改名恢复，因为当前 `taosdump -i` 路径不会真正重命名恢复，避免用户误以为恢复到新库。

影响问题：

- 修复备份恢复默认覆盖/删除生产库的高危风险。
- 修复 `_db_exists()` 在未校验库名时参与命令拼接的问题。
- 避免“按钮写新库、实际恢复原库”的误导。

### 9. `ModbusToDB/Modbus_Tool.py`

关键变更：

- `CollectorThread.running` 改为 `self._running or self.isRunning()`，避免停止中误判线程已停止。
- 备份恢复按钮文案从“从备份恢复到新库”改为“安全恢复备份”。
- 恢复弹窗说明改为：如果目标库已存在会拒绝覆盖，不会自动删除生产库。

影响问题：

- 修复停止过程中 GUI 可能误允许重复启动的问题。
- 修复备份恢复 GUI 文案和真实行为不一致的问题。

### 10. `ModbusToDB/tests/test_regressions.py`

新增/扩展回归测试：

- 字符串地址配置仍能匹配寄存器结果并触发批号。
- 设备表名清洗：中文/特殊字符/数字开头会生成合法表名。
- 非有限值写入 `NULL`。
- 除零计算返回 `None`。
- 备份恢复拒绝改名恢复。
- 备份恢复目标库已存在时默认拒绝覆盖。

## 验证命令与结果

以下命令已在仓库根目录执行并通过：

```powershell
uv run python ModbusToDB/tests/test_regressions.py
```

结果：

```text
Ran 19 tests ... OK
```

```powershell
uv run python ModbusToDB/tests/test_reconnect_fix.py
```

结果：

```text
所有测试通过 ✅ 修复已生效
```

```powershell
uv run python -m py_compile `
  ModbusToDB/tests/test_regressions.py `
  ModbusToDB/modbus_collector/main.py `
  ModbusToDB/modbus_collector/modbus_client.py `
  ModbusToDB/modbus_collector/database.py `
  ModbusToDB/modbus_collector/processing/batch.py `
  ModbusToDB/modbus_collector/processing/calculation.py `
  ModbusToDB/modbus_collector/processing/table_merger.py `
  ModbusToDB/tdengine_backup_manager.py `
  ModbusToDB/Modbus_Tool.py
```

结果：无语法错误。

```powershell
git diff --check -- ModbusToDB
```

结果：无 whitespace/error 输出。

## 当前工作区提醒

本轮修复范围是 `ModbusToDB/`。

当前工作区中还存在非本轮修复范围的 `analog_data/` 修改，请后续单独处理，不要和本轮 ModbusToDB 修复混淆：

- `analog_data/local_modbus_config.json`
- `analog_data/modbus_simulator_core.py`
- `analog_data/models.py`

另外，前置排查计划文件也处于未跟踪状态：

- `ModbusToDB/生产事故Bug排查计划.md`

## 回溯建议

如果后续出现问题，建议按以下顺序回溯：

1. 批号跳号/丢号：优先看 `main.py` 的 warmup 调用、`modbus_client.py` 的 `warmup_mode`、`processing/batch.py` 的 dirty 标记。
2. 入库失败：优先看 `database.py` 的 `_clean_sql_name()`、`get_device_table_name()`、`format_tdengine_value()`。
3. 某设备异常导致采集中断：看 `main.py` 写库 executor 外层异常隔离。
4. 设备在线但无数据：看 `modbus_client.py` 的 `所有寄存器读取失败` 返回路径。
5. 计算结果不对：看 `processing/calculation.py` 除零和非有限值处理。
6. 恢复备份失败/被拒绝：看 `tdengine_backup_manager.py` 的 `restore_backup()`，确认是否目标库已存在或是否尝试改名恢复。
7. 表合并停机卡死/写入失败：看 `processing/table_merger.py` 的 `_db_lock`、热加载循环和 `_format_sql_value()`。

## 修改时间

由 Devin 于本轮会话生成。
