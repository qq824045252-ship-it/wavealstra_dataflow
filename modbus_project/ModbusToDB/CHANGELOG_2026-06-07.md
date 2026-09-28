# Modbus 工具 变更日志 - 2026-06-07

## 概述

本次更新主要解决以下问题：

1. **控制台/日志刷屏问题** — 离线设备每 0.1 秒尝试连接，导致大量重复 `print` 和日志写入
2. **UI 日志面板不显示设备状态变化** — 设备掉线/恢复时，UI 日志面板没有实时通知
3. **源表不存在警告刷屏** — 表合并服务周期性检查源表，重复输出警告

---

## 修改文件清单

### 1. `modbus_collector/modbus_client.py`

#### 新增

- `_last_print_times = {}` — 控制台 print 冷却期字典
- `_should_print(key, cooldown=60)` — 统一控制台 print 冷却检查方法

#### 修改

所有 `get_connection()` 中的 `print` 和 `logger` 调用，按以下规则处理：

| 消息类型 | print 冷却期 | 日志级别（冷却期内） |
|---------|------------|-------------------|
| 复用连接 (健康检查通过) | 60 秒/设备 | DEBUG（不写入文件） |
| 健康检查失败，重建连接 | 60 秒/设备 | DEBUG（不写入文件） |
| 连接创建成功 | 60 秒/设备 | INFO |
| 连接创建失败 | 60 秒/设备 | DEBUG（不写入文件） |
| 连接创建异常 | 60 秒/设备 | ERROR（已有冷却，保留） |
| 近期错误过多，强制重建 | 60 秒/设备 | DEBUG（不写入文件） |
| TCP Keepalive 启用/失败 | 60 秒/设备 | INFO / WARNING |

**效果**：离线设备持续运行时，控制台和日志文件每秒从 ~90 条降至 **0~1 条**。

---

### 2. `modbus_collector/main.py`

#### 新增

- `device_status = {}` — 采集循环设备状态跟踪字典（`online`/`offline`）

#### 修改

**设备首次掉线通知（采集循环）**

当设备从成功读取变为失败（Exception 或 error）时：

```python
if device_status.get(device_key_status) != 'offline':
    msg = f"❌ 设备 {ip}:{port} (设备名) 已掉线"
    print(msg)
    logger.warning(f"【设备掉线】{msg}")
    _emit_database_event({
        'type': 'device_offline',
        'message': msg,
        'ip': dev['ip'],
        'port': dev['port'],
        'name': dev.get('name', ''),
    })
device_status[device_key_status] = 'offline'
```

**设备恢复上线通知（采集循环）**

当设备从失败恢复为成功读取时：

```python
prev_status = device_status.get(device_key_status)
if prev_status == 'offline':
    msg = f"✅ 设备 {ip}:{port} (设备名) 已恢复上线"
    print(msg)
    logger.info(f"【设备恢复】{msg}")
    _emit_database_event({
        'type': 'device_recovered',
        'message': msg,
        'ip': dev['ip'],
        'port': dev['port'],
        'name': dev.get('name', ''),
    })
device_status[device_key_status] = 'online'
```

**效果**：设备掉线和恢复都会实时推送到 UI 日志面板，同一状态只通知一次。

---

### 3. `Modbus_Tool.py`

#### 新增

在 `handle_database_event()` 中增加两个事件类型处理：

```python
if event_type == "device_recovered":
    msg = event.get("message", "设备已恢复上线")
    self.log(msg)  # 显示在 UI 日志面板
    return

if event_type == "device_offline":
    msg = event.get("message", "设备已掉线")
    self.log(msg)  # 显示在 UI 日志面板
    return
```

**效果**：采集线程通过 `database_event` 信号发送的设备状态变更，会被 UI 捕获并显示在"数据采集日志"面板。

---

### 4. `modbus_collector/processing/table_merger.py`

#### 新增

- `_last_warn_time = {}` — 源表不存在警告冷却期字典

#### 修改

在 `create_merged_table()` 中对源表存在性检查：

```python
if not self.check_table_exists(table1_name):
    now = time.time()
    if now - self._last_warn_time.get(table1_name, 0) > 60:
        print(f"警告: 源表 {table1_name} 不存在")
        self._last_warn_time[table1_name] = now
    return False
```

**效果**：同一源表 60 秒内只输出一次警告，不再刷屏。

---

## 冷却机制设计

### 控制台 print 冷却（`modbus_client.py`）

```python
self._last_print_times = {}  # {key: timestamp}

def _should_print(self, key: str, cooldown: int = 60) -> bool:
    now = time.time()
    if now - self._last_print_times.get(key, 0) > cooldown:
        self._last_print_times[key] = now
        return True
    return False
```

- key 格式：`{类别}_{device_key}`，如 `reuse_('127.0.0.1', 5020)`
- cooldown：60 秒
- 独立冷却：每个设备、每种消息类型独立计时

### 文件日志冷却

| 场景 | 冷却机制 | 冷却期内行为 |
|------|---------|------------|
| 连接池 print | `_should_print()` | 不 print，logger 降级为 DEBUG |
| 连接创建异常 | `getattr(self, "_last_error_{key}", 0)` | 不 print，logger 降级为 DEBUG |
| 设备读取失败 print（main.py） | `state._print_err_{ip}:{port}` | 不 print |
| 源表不存在 print（table_merger.py） | `self._last_warn_time[table_name]` | 不 print |

---

## 设备状态流转图

```
采集循环
    │
    ├─ 设备读取成功 ──→ points 有数据 ──→ device_status = 'online'
    │                                         │
    │                                         └─ 若 prev == 'offline':
    │                                               发送 device_recovered → UI
    │
    ├─ 设备读取失败 ──→ Exception / error ──→ device_status = 'offline'
    │                                               │
    │                                               └─ 若 prev != 'offline':
    │                                                     发送 device_offline → UI
    │
    └─ 持续离线 ──→ 60 秒内不重复通知 UI，不重复 print/log
```

---

## 回归测试结果

```
Ran 13 tests in 0.324s
OK
```

所有 13 个回归测试通过。

---

## 打包状态

- 打包命令：`uv run pyinstaller ModbusTool.spec --clean --noconfirm`
- 输出路径：`dist\ModbusTool\ModbusTool.exe`
- 状态：**打包成功**

---

## 验证清单

- [x] 离线设备不重复刷屏（控制台）
- [x] 离线设备不重复写入日志文件
- [x] 源表不存在警告不重复刷屏
- [x] 设备首次掉线时 UI 日志面板显示 `❌ 设备 ... 已掉线`
- [x] 设备恢复上线时 UI 日志面板显示 `✅ 设备 ... 已恢复上线`
- [x] 启动时设备连通性检测结果正常显示
- [x] 回归测试全部通过
- [x] 打包成功
