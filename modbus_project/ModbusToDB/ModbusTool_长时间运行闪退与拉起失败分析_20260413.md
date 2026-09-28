# ModbusTool 长时间运行闪退与拉起失败分析

日期：2026-04-13

## 目的

记录本次对 ModbusTool.exe 长时间运行后闪退，以及闪退后 watchdog 未能稳定拉起的分析结论，供下次继续修复时直接接手。

## 现场信息

- 主程序：ModbusToDB/Modbus_Tool.py
- 采集主循环：ModbusToDB/modbus_collector/main.py
- 数据库写入：ModbusToDB/modbus_collector/database.py
- 连续合表：ModbusToDB/modbus_collector/processing/table_merger.py
- 监控脚本目录：/home/user/Desktop/modebus_teest
- watchdog 日志：watch_apps_user.log、watch_apps.log

## 日志现象

从 `/home/user/Desktop/modebus_teest/watch_apps_user.log` 可以确认：

- ModbusTool.exe 不是偶发退出，而是反复退出。
- 重启间隔大约在 2 到 5 分钟之间。
- 某些时刻 watchdog 本身也重新启动过，不是一直稳定存活。

典型日志片段：

- `Restarting ModbusTool.exe`
- `User-session watchdog started.`

这说明问题至少分成两层：

1. 程序本体存在导致进程退出的原因。
2. watchdog 在部分场景下没有持续、稳定地完成拉起。

## 已确认的事实

### 1. 当前版本里，QTextEdit 日志不是主要内存泄漏点

`DualToolMainWindow.log()` 已经把 GUI 日志限制为 500 行，不是无上限增长。

### 2. 当前版本里，寄存器去重缓存已经加了 LRU 限制

`modbus_collector/processing/deduplication.py` 已经有 `max_devices` 和 `max_registers_per_device`，因此“去重缓存无限增长”不是当前版本最主要的嫌疑。

### 3. 全局异常钩子没有把崩溃信息落盘

`Modbus_Tool.py` 中 `sys.excepthook` 只是 `print(traceback)`。

exe 打包后是无控制台模式，这类输出在生产环境通常看不到，因此即使 Python 层抛异常，也很可能没有任何留痕文件。

### 4. watchdog 日志可以证明有重启动作，但不能证明重启成功

当前脚本记录的是“尝试重启”，不是“启动成功并进入正常运行”。

## 当前最可疑的闪退原因

以下按优先级排序。

### 一、TAOS 连接/游标跨线程使用，可能触发 C 扩展级崩溃

这是目前最可疑的一项。

现状：

- `TDengineClient` 在主流程里创建连接和 cursor。
- 实际写库是在 `main.py` 里通过 `run_in_executor(...)` 扔到线程池执行。
- 连续合表 `ContinuousTableMerger` 也是先建连接，再把 `incremental_merge(...)` 扔到 executor 线程执行。

风险：

- Python 锁只能保证互斥，不能保证 taos 原生驱动支持“同一连接/同一 cursor 跨线程调用”。
- 如果 taos 驱动或底层连接对象线程亲和性不好，常见结果不是 Python traceback，而是进程直接消失。

重点位置：

- `ModbusToDB/modbus_collector/main.py`
- `ModbusToDB/modbus_collector/database.py`
- `ModbusToDB/modbus_collector/processing/table_merger.py`

### 二、数据库写入采用超长拼接 SQL，容易触发驱动层异常

现状：

- `write_to_tdengine_sync()` 把整批点位拼成一条大 INSERT。
- `ContinuousTableMerger.incremental_merge()` 也会拼一批 INSERT 语句。

风险：

- 当寄存器数量多、字符串字段多、某一轮数据量大时，SQL 长度和复杂度都会升高。
- taos 这类 C 扩展在长 SQL、异常字符、连接抖动情况下，可能不是抛 Python 异常，而是直接把进程打掉。

### 三、连续合表存在连接关闭竞态

现状：

- 合表循环在后台持续运行。
- `stop()` 会直接关闭 `cursor` 和 `conn`。
- 但合表任务本身可能仍在 executor 线程里执行 SQL。

风险：

- 这会形成“一个线程还在用，另一个线程已经关”的竞态。
- 这种竞态对于纯 Python 对象也许只是异常，但对 taos 驱动更可能直接退出进程。

### 四、PyInstaller 打包参数可能放大稳定性问题

现状：

- `ModbusTool.spec` 是 `console=False`
- `disable_windowed_traceback=False`
- `upx=True`

风险：

- PyQt6 + taos + watchdog + 原生扩展，本来就不是最稳的组合。
- 再叠加 UPX 压缩，现场稳定性可能进一步下降。
- 如果用户使用的是 PyInstaller 产物而不是 Nuitka 产物，这一项值得高度怀疑。

### 五、Python 3.13 与第三方原生扩展组合存在稳定性风险

当前虚拟环境为：

- Python 3.13.12
- taospy 2.8.9
- PyQt6 6.11.0
- pymodbus 3.12.1

这组版本能跑，不代表适合长时间值守。对于 taos 这类原生扩展，Python 3.13 的生产稳定性要谨慎评估。

### 六、主动强退逻辑会制造“像崩溃”的退出

`DualToolMainWindow._quit_application()` 里设置了 3 秒保底退出定时器，超时会执行 `sys.exit(1)`。

这更像“关闭阶段异常退出”，不是当前长时间运行后自动闪退的第一嫌疑，但它会让现象更混乱。

## 为什么 watchdog 没有稳定拉起来

### 一、单实例互斥逻辑会把重启卡在 MessageBox

现状：

- `ensure_single_instance()` 使用 Windows Mutex。
- 如果发现已有实例，会弹 `MessageBoxW` 提示“已经在运行”。

风险：

- 如果上一个进程异常退出后互斥体状态异常，或程序卡在某种半死不活状态，新实例会被判定为“已运行”。
- 新实例这时不是静默退出，而是卡在弹窗等待人工点击。
- watchdog 看到进程存在，就不会继续重启。

这会直接造成“看起来在拉起，但实际上没真正恢复服务”。

### 二、watchdog 自己也不是绝对稳定

日志里多次出现 `User-session watchdog started.`，说明：

- watchdog 自己也重新起来过。
- 它不是一个从头到尾稳定运行的守护进程。

### 三、watchdog 的安装方式依赖用户登录会话

当前安装脚本创建的是“用户登录触发、Interactive 会话”的计划任务。

这意味着：

- 用户没登录时，它不一定存在。
- 用户会话异常、中断、锁屏、资源异常时，守护能力有限。

它更像“用户态自启动脚本”，不是严格意义上的系统级守护。

### 四、当前 watchdog 只记录尝试重启，没有记录成功状态、退出码、异常细节

因此现在只能知道：

- 它尝试启动了 ModbusTool.exe

但还不知道：

- 启动后是否立刻退出
- 启动后是否卡在单实例弹窗
- 启动后是否因为缺少依赖/目录/权限而失败

## 当前结论

本次分析后，最值得优先修的不是 GUI 小问题，而是下面四项：

1. TAOS 连接与游标跨线程使用。
2. 单实例弹框阻塞自动拉起。
3. 崩溃信息未落盘，导致现场无法追因。
4. watchdog 自身的健壮性和可观测性不足。

## 下次修复建议顺序

### 第一阶段：先让问题可观测

1. 给 `sys.excepthook` 增加崩溃日志文件输出。
2. 重定向 `stdout/stderr` 到日志文件。
3. watchdog 记录每次启动的结果、退出码、启动后持续时间。

### 第二阶段：先修最可能的根因

1. 禁止跨线程共享 taos 连接和 cursor。
2. 数据库写入改成更保守的方式，避免超长 SQL。
3. 连续合表 stop 流程改为先停循环，再等待 executor 任务结束，再关闭连接。

### 第三阶段：再修拉起失败

1. 单实例检测改为静默退出，不弹 MessageBox。
2. watchdog 增加“启动后短时间内再次退出”的识别和重试策略。
3. 如有必要，改为更稳定的服务化守护方案。

## 暂未执行的修复

本次仅完成分析与记录，尚未改代码。

下次可直接从以下几个文件开始改：

- `ModbusToDB/Modbus_Tool.py`
- `ModbusToDB/modbus_collector/main.py`
- `ModbusToDB/modbus_collector/database.py`
- `ModbusToDB/modbus_collector/processing/table_merger.py`
- `/home/user/Desktop/modebus_teest/watch_apps_user.ps1`
- `/home/user/Desktop/modebus_teest/install_watch_apps_task.bat`
