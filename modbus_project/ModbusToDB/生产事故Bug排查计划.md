# ModbusToDB 生产事故 Bug 排查计划

> 范围：仅 `C:\Users/user\Desktop\modbus_project\ModbusToDB`。
> 目的：先列出已发现的生产风险 bug 与影响，再给出逐项 debug / 复现 / 验证计划。
> 说明：本文是排查计划，不是修复记录；后续修复应按 P0 -> P1 -> P2 顺序进行。

## 1. 优先级定义

- **P0 / 事故级**：可能导致采集整体中断、批号追溯断档、生产库误删、关键数据错写/漏写。
- **P1 / 高风险**：可能导致局部设备静默漏采、重复写入、表合并错误、错误数值入库。
- **P2 / 中低风险**：边界配置、性能、状态显示或大规模场景下风险，需要补防护和测试。

## 2. Bug 清单与影响

### P0 / 事故级

| ID | Bug | 触发条件 | 造成的影响 | 相关文件 |
|---|---|---|---|---|
| P0-01 | 预热读取会推进批号状态，但预热数据不写入数据库 | 采集器重启；预热时触发寄存器已发生批次变化；`read_modbus_device()` 在 warmup 中调用批号生成 | 新批号可能在预热阶段被生成并吞掉，真实采集首轮因去重不写入，导致新批次首条记录丢失、批号追溯断档 | `modbus_collector/main.py`, `modbus_collector/modbus_client.py`, `processing/batch.py` |
| P0-02 | 批号持久化后台线程关闭时未显式停止/强制 flush | GUI 停止采集后重新启动；或程序退出前 60 秒内生成了新批号 | `batch_state.json` 可能未保存最新状态；旧 daemon 线程可能继续写旧状态，重启后批号回退或重复 | `processing/batch.py`, `modbus_collector/main.py` |
| P0-03 | 设备名生成表名的清洗规则与 SQL 校验规则不一致 | `device_name` 含中文、特殊字符，或清洗后以数字开头 | `validate_sql_identifier()` 抛异常；写库 executor 异常未按设备隔离，可能导致采集主循环退出 | `modbus_collector/database.py`, `modbus_collector/main.py` |
| P0-04 | 配置中的列名未统一清洗/校验 | `value_column`、`raw_column`、`accumulation.column_name` 填中文、空格、连字符、SQL 关键字或重复列 | 建表失败、写入失败、字段错位；严重时单设备写库异常拖垮主循环 | `modbus_collector/database.py` |
| P0-05 | 备份恢复默认覆盖恢复会直接删除目标库 | 用户误点恢复、目标库配置为生产库、备份路径选错 | `DROP DATABASE IF EXISTS` 会删除现有库；生产数据永久丢失，业务中断 | `tdengine_backup_manager.py` |

### P1 / 高风险

| ID | Bug | 触发条件 | 造成的影响 | 相关文件 |
|---|---|---|---|---|
| P1-01 | 所有寄存器读取都失败时返回“无数据但无错误” | TCP 已连接但 Modbus 服务未就绪；每个寄存器 `read_holding_registers` 都异常或返回 error | 主循环不会标记设备掉线，只是跳过写库，形成静默漏采 | `modbus_collector/modbus_client.py`, `modbus_collector/main.py` |
| P1-02 | 预热失败只报警不阻断 | 重启时设备离线、响应慢、网络抖动导致 warmup 失败 | 去重状态未恢复，设备恢复后首轮可能被当作第一组数据重复写入 | `modbus_collector/main.py`, `processing/global_dedup.py` |
| P1-03 | 表合并热加载不生效 | 运行中修改 `table_merger` 配置，或禁用表合并 | `run_continuous_merge()` 启动前只读取一次配置，后续仍按旧源表/目标表合并，可能写旧表 | `processing/table_merger.py`, `modbus_collector/main.py` |
| P1-04 | 表合并连接/游标跨 executor 线程使用，停止时存在竞态 | 合并任务正在 executor 中执行；用户停止采集或主程序退出 | `stop()` 可能关闭正在使用的 cursor/conn，导致部分写入、异常、下轮重复合并 | `processing/table_merger.py`, `modbus_collector/main.py` |
| P1-05 | 四则运算除零时跳过该运算并继续写入部分结果 | 计算配置含除法，除数寄存器或常量为 0 | 结果字段写入看似正常但实际错误的数值，应为 NULL/失败却写入旧中间结果 | `processing/calculation.py` |
| P1-06 | FLOAT 解码出的 NaN/Inf 未拦截 | PLC 返回非法浮点 bit pattern；FLOAT32/FLOAT64 解码为 `nan` 或 `inf` | SQL 拼接 `nan`/`inf`，可能导致整行或整设备写入失败 | `modbus_collector/modbus_client.py`, `modbus_collector/database.py` |
| P1-07 | 备份恢复 `_db_exists()` 在部分路径下先使用数据库名再验证 | 未指定 target 时，先对 `source_database` 调用 `_db_exists()`；配置库名异常 | 命令构造不稳，存在命令失败/注入风险；恢复流程可能误判库存在状态 | `tdengine_backup_manager.py` |
| P1-08 | 表合并 DDL/INSERT 中列名来自数据库元数据但未再次验证/引用 | 源表中存在特殊列名，或之前通过反引号创建过非标准列 | 合并建表或插入 SQL 失败；极端情况下 SQL 拼接风险 | `processing/table_merger.py` |
| P1-09 | 主采集写库异常未按单设备隔离 | `write_to_tdengine_sync()` 抛异常，例如表名非法、字段非法、TDengine driver 异常 | 一个设备的异常可能跳出主循环，影响所有设备采集 | `modbus_collector/main.py`, `modbus_collector/database.py` |
| P1-10 | CollectorThread `running` 状态与真实线程状态不同步 | 用户点击停止后 `_running=False`，但线程仍在关闭 TDengine/Modbus 连接 | GUI 可能认为已停止并允许重启，造成双采集器、连接冲突或状态错乱 | `Modbus_Tool.py` |

### P2 / 中低风险

| ID | Bug / 风险 | 触发条件 | 造成的影响 | 相关文件 |
|---|---|---|---|---|
| P2-01 | 连接池健康检查固定读取地址 0 | PLC 不支持 40001/地址 0，但支持实际配置地址 | 每次复用前健康检查失败，反复断开重连，形成连接风暴和采集延迟 | `modbus_collector/modbus_client.py` |
| P2-02 | 寄存器地址边界缺少校验 | 配置 `address < 40001` | 计算出负 Modbus 地址，读取异常或错误地址，造成漏采 | `modbus_collector/modbus_client.py` |
| P2-03 | STRING/RAW_BYTES 长度边界缺少校验 | 配置 `length <= 0` | `count` 为 0 或负数，读取失败或写入 NULL | `modbus_collector/utils.py`, `modbus_collector/modbus_client.py` |
| P2-04 | 去重缓存 LRU 淘汰会丢失去重历史 | 设备数超过 `max_devices=1000` 或寄存器数超过上限 | 被淘汰设备再次采集时被当作首次，可能重复写入 | `processing/deduplication.py` |
| P2-05 | 批号恢复格式过宽松，异常时会截取/提取 | 数据库中历史批号格式与当前配置不一致 | 可能恢复出错误 sequence，导致批号跳号、回退或重复 | `processing/batch.py`, `modbus_collector/database.py` |
| P2-06 | 累加器批号变化兼容逻辑会影响其他 reset 类型 | 累加配置启用 reset，但 type 不是 `internal_batch_field` | 即使配置了其他重置类型，批号变化仍会重置累加，可能不符合业务预期 | `processing/accumulation.py` |
| P2-07 | 表合并首次启动默认跳过历史数据 | 表合并服务重启，源表已有未合并历史数据 | 只从当前最新时间戳开始，重启期间漏掉的合并数据不会补齐 | `processing/table_merger.py` |
| P2-08 | 转换失败与原始 NULL 无法区分 | 转换配置错误或源值格式异常 | 入库都表现为 NULL，后续难判断是设备空值还是转换失败 | `processing/conversion.py`, `modbus_collector/database.py` |

## 3. Debug / 复现计划

### P0-01 预热推进批号但不入库

1. 准备一个带 `batch_number_generator.enabled=true` 和 `global_deduplication.enabled=true` 的临时配置。
2. Mock 或模拟 PLC：启动前数据库最后批号为 `20260608_00001`，触发寄存器当前值已递增到新批次。
3. 在 `main.py` warmup 前后临时记录：`current_batch_number`、`batch_trigger_value`、`sequence_number`。
4. 确认 warmup 阶段是否调用 `generate_batch_number()` 并改变状态。
5. 真实采集首轮检查数据库是否缺少新批次首条记录。
6. 预期结论：warmup 应只恢复去重基线，不应生成新批号或推进触发基线；需要 dry-run 模式或禁用 batch side effect。

### P0-02 批号持久化线程未停止/flush

1. 将 `persist_interval` 调大或保持 60 秒。
2. 启动采集，触发生成新批号后立刻停止采集。
3. 检查 `modbus_collector/batch_state.json` 是否立即包含最新批号。
4. 连续快速启停两次，记录是否存在多个后台持久化线程继续写同一文件。
5. 用日志记录 `stop_persist_thread()` 是否被调用。
6. 预期结论：关闭路径必须 `check_and_persist(force=True)`，再 `stop_persist_thread()`。

### P0-03 设备名表名清洗不一致

1. 新建临时配置，把某设备 `device_name` 改为 `1号线#` 或 `生产线A`。
2. 使用 mock TDengine 或测试库启动采集。
3. 观察 `write_to_tdengine_sync()` 中生成的 `table_name` 和 `validate_sql_identifier()` 结果。
4. 确认异常是否冒泡到主循环并导致采集任务退出。
5. 预期结论：表名生成必须复用 `clean_field_name()` 或专用 `clean_table_name()`，并保证非空、非数字开头、ASCII。

### P0-04 配置列名未清洗/校验

1. 把某寄存器 `conversion.storage.value_column` 改为 `重量-转换` 或 `中文列`。
2. 把 `raw_column` 或 `accumulation.column_name` 改为同类非法值。
3. 运行建表路径，检查 DDL 是否失败。
4. 再测试两个列名清洗后冲突的情况，例如 `a-b` 与 `a_b`。
5. 预期结论：所有配置列名必须统一清洗、校验、去重；字段顺序生成必须单一来源。

### P0-05 备份恢复直接删除目标库

1. 在测试 TDengine 上创建临时库和测试表，写入少量数据。
2. 调用 `restore_backup(target_database=临时库)`，不要在生产库执行。
3. 确认现有库是否被直接 `DROP DATABASE IF EXISTS`。
4. 检查 GUI/调用层是否有二次确认和目标库保护。
5. 预期结论：恢复默认不能覆盖已有库；必须显式 `force_drop=True` 或 GUI 二次输入库名确认。

### P1-01 全寄存器失败静默漏采

1. Mock `read_holding_registers()`：TCP connected，但每次返回 `isError=True` 或抛异常。
2. 调用 `read_modbus_device()`。
3. 检查返回值是否为 `([], None)`。
4. 在主循环中确认设备状态是否未进入 offline。
5. 预期结论：如果 registers 非空且成功读取数为 0，应返回设备级错误，例如 `全部寄存器读取失败`。

### P1-02 预热失败继续采集

1. Mock warmup 全部返回超时。
2. 启动采集，确认只打印警告但继续进入主循环。
3. 模拟下一轮设备恢复且值与数据库最后一条相同。
4. 检查是否重复写入。
5. 预期结论：关键设备 warmup 失败时应延迟启动、重试 warmup，或从数据库恢复去重基线。

### P1-03 表合并热加载不生效

1. 启用表合并并启动采集。
2. 修改配置中的 `table_merger.enabled=false` 或修改 `target_table`。
3. 触发热加载。
4. 检查 `run_continuous_merge()` 是否仍使用启动时的 `merges`。
5. 预期结论：循环内每轮都应在锁内读取最新配置快照。

### P1-04 表合并连接/游标停止竞态

1. 在 `incremental_merge()` 大批量插入时人为增加延迟。
2. 插入中点击停止采集。
3. 检查是否出现 cursor closed、部分批次插入、下次重复合并。
4. 预期结论：停止时先设置 running=false，等待 executor 中合并结束，再关闭连接；连接使用需要线程隔离或加锁。

### P1-05 四则运算除零

1. 构造 `data_point`：被除数为 100，除数为 0。
2. 调用 `apply_calculation()`。
3. 检查当前返回是否保留中间结果。
4. 预期结论：除零应返回 None，并让入库字段写 NULL，同时记录错误。

### P1-06 NaN/Inf 入库

1. 构造 FLOAT32 寄存器原始值，例如 IEEE NaN / Inf bit pattern。
2. 调用 `read_modbus_device()` 解码。
3. 调用 `format_tdengine_value()`，确认是否返回 `nan`/`inf`。
4. 预期结论：所有数值入库前用 `math.isfinite()` 校验，非有限值写 NULL。

### P1-07 备份 `_db_exists()` 数据库名验证

1. 使用测试配置把 database 临时改成非法字符组合。
2. 调用 `restore_backup()` 未指定 target 的路径。
3. 观察 `_db_exists(source_database)` 是否先于验证执行。
4. 预期结论：`_db_exists()` 方法入口必须调用 `_validate_database_name()`；shell 中 grep 参数也要 `shlex.quote()`。

### P1-08 表合并列名验证/引用

1. 构造一个包含非标准列名的测试表。
2. 调用 `create_merged_table()` 和 `incremental_merge()`。
3. 检查 DDL / INSERT 是否失败。
4. 预期结论：列名要么严格 `validate_sql_identifier()`，要么统一反引号引用并保证来源可信。

### P1-09 写库异常按设备隔离

1. Mock `write_to_tdengine_sync()` 对第一个设备抛异常，第二个设备正常。
2. 运行一轮主循环。
3. 检查第二个设备是否仍能继续采集入库。
4. 预期结论：每个设备写库应 try/except，异常只影响该设备，并计入错误指标。

### P1-10 GUI running 状态不同步

1. 启动 GUI 采集。
2. 点击停止后立即观察 `_running`、`isRunning()` 和按钮状态。
3. 在采集线程仍关闭资源时尝试再次启动。
4. 预期结论：`running` 应表达真实线程生命周期或引入状态机：STARTING/RUNNING/STOPPING/STOPPED。

### P2-01 连接池固定读地址 0

1. Mock PLC：地址 0 返回错误，配置地址 3000 正常。
2. 复用连接时观察健康检查是否导致连接重建。
3. 预期结论：健康检查应使用设备配置中的第一个有效寄存器，或只检查 TCP connected/轻量请求可配置。

### P2-02 / P2-03 配置边界校验

1. 配置 `address=100`，确认 `modbus_addr=-39901`。
2. 配置 `STRING length=0` 和 `length=-1`，确认 count 为 0 或负数。
3. 预期结论：配置加载阶段应拒绝非法地址和非法长度，不应等到采集时失败。

### P2-04 去重 LRU 淘汰

1. 单元测试构造 `DeduplicationManager(max_devices=2)`。
2. 依次采集 3 个设备，再回到第 1 个设备。
3. 检查第 1 个设备是否被当作首次采集。
4. 预期结论：生产配置应暴露 max_devices 参数；关键场景考虑持久化去重状态或禁用淘汰。

### P2-05 批号恢复格式宽松

1. 在测试库插入异常批号：`20260608_000001`、`BATCH_20260608_00001`、包含控制字符的 NCHAR。
2. 重启采集器，观察恢复出的 sequence。
3. 预期结论：恢复格式应严格按当前配置解析；解析失败应报警并进入安全策略，而不是截断。

### P2-06 累加器批号变化兼容逻辑

1. 构造累加配置 reset type 为 `threshold` 或 `external_device`。
2. 改变 batch_number，观察是否仍触发内部批号重置。
3. 预期结论：只有明确配置 `internal_batch_field` 时才应按内部批号重置；兼容逻辑需受配置开关控制。

### P2-07 表合并跳过历史数据

1. 源表写入历史数据后启动表合并。
2. 检查目标表是否没有历史合并数据。
3. 模拟服务停机期间源表新增数据，再重启表合并。
4. 预期结论：需要配置 `merge_from_latest_on_start`；默认是否跳历史应明确，停机期间数据需要补偿策略。

### P2-08 转换失败与 NULL 区分

1. 构造转换配置错误，例如数值映射缺失或编码转换异常。
2. 对比原始 NULL 和转换失败后的入库结果。
3. 预期结论：至少要有错误计数/日志/可选质量列，避免数据分析时无法区分。

## 4. 建议修复顺序

1. **第一批 P0**：P0-01、P0-02、P0-03、P0-04、P0-05。
2. **第二批 P1 数据正确性**：P1-01、P1-02、P1-05、P1-06、P1-09。
3. **第三批 表合并/备份安全**：P1-03、P1-04、P1-07、P1-08、P2-07。
4. **第四批 边界和可观测性**：P1-10、P2-01 到 P2-06、P2-08。

## 5. 建议测试和验证命令

从仓库根目录执行：

```powershell
uv run python ModbusToDB/tests/test_regressions.py
uv run python ModbusToDB/tests/test_reconnect_fix.py
```

建议新增或补充的测试用例：

- warmup 不应推进批号状态。
- 停止采集时批号状态必须强制 flush，并停止持久化线程。
- 非法/中文/数字开头设备名不会导致主循环崩溃。
- 非法列名配置在加载或保存阶段被拒绝。
- 全寄存器读取失败返回设备级错误。
- 预热失败后不允许静默重复写入。
- 除零计算写 NULL。
- NaN/Inf 写 NULL。
- 表合并热加载实时生效。
- 表合并停止时等待在途 executor 完成。
- 备份恢复覆盖已有库必须二次确认或显式 force。

## 6. Debug 记录模板

每修一个 bug，建议记录：

```text
Bug ID:
复现配置:
复现步骤:
实际结果:
期望结果:
根因:
修复方案:
回归测试:
验证命令:
是否影响配置兼容:
是否需要更新 GUI 校验:
```
