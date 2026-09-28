# AI 运维结构化事件清单（已实现）

统一日志格式：

```text
[AIOPS] <event_type> - {field: value, ...}
```

时间戳沿用各组件原有 logging 前缀。`ops_pet` 增量解析后写入 `logs/stats.db` 的 `events` 表。

---

## 采集器 ModbusTool（`modbus_tool.log`）

| event_type | 触发 | 关键字段 | 级别 |
|------------|------|----------|------|
| `device_offline` | 设备首次掉线 | entity, ip, port, name, reason, error | WARNING |
| `device_online` | 设备恢复 | entity, ip, port, name, **offline_sec** | INFO |
| `write_fail` | 建表/插入失败或写库异常 | entity/table, ip, port, stage, code, retryable, error? | ERROR |
| `freshness` | 与心跳同频（~60s） | last_write_ok, **lag_sec**, last_write_table, last_write_points, online, devices | INFO |
| `config_changed` | 配置热加载成功/失败 | ok, config_file, devices? / error? | INFO/ERROR |

另：`[心跳] 采集运行中 - {...}` 含 `lag_sec` / `last_write_table`（与 freshness 互补）。

---

## FastAPI

| event_type | 触发 | 关键字段 | 落点 |
|------------|------|----------|------|
| `alert_fired` | 阈值告警写入成功 | alert_id, production_line, alert_type, field_name, field_value, entity | `alert_monitor` 日志（随 GUI/服务日志） |
| `slow_request` | 请求 ≥1000ms 或 HTTP≥500 | path, method, status, latency_ms | `run_fastapi` 中间件 |

`/health` 返回扩展：

```json
{"status":"ok|degraded","service":"fastapi","ts":...,"db_ok":true|false,"db_error":null|string}
```

---

## FastAPI GUI

沿用既有：

```text
[心跳] 程序运行正常 - {fastapi_status, fastapi_pid, memory_mb, ...}
```

---

## ops_pet 入库映射

| 日志 event | stats `event_type` | 日汇总影响 |
|------------|-------------------|------------|
| heartbeat | heartbeat | heartbeat_count, mem, online 估 |
| write_fail / ERROR | write_fail / error | error_count |
| device_offline / alert_fired / slow_request | 同名 | warn 侧计数 |
| freshness (lag>120s) | freshness | warn 侧 |
| config_changed ok=false | config_changed | error 侧 |
| device_online / freshness 正常 | 明细保留 | 不抬高错误 |

详情窗 **错误汇总** Tab 展示上述类型（类型列 = event_type）。

---

## 给大模型的推荐输入包

**推荐：运维宠物详情 →「复制 AI 诊断包」或「导出 AI 诊断包」**（`ops_pet/ai_diag_export.py`）。

包内自动包含：

1. `live_probe` 实时探测  
2. `daily_stats` 所选日汇总  
3. `aiops_events`（write_fail / device_* / freshness / alert…）  
4. `restarts` + lifecycle 归档头  
5. `http_health`（`/health`）  
6. `rule_hints` 规则线索 + `ai_prompt_suffix` 提问模板  

导出路径：`ops_pet/logs/diag_exports/ai_diag_*.json|.md`  

勿整文件灌 10 万行 raw log。

---

## 启用注意

- **重启采集器** 后才有 `freshness` / 新版 `device_*` / `write_fail`  
- **重启 FastAPI** 后 `/health` 与 `slow_request` 生效  
- 告警事件依赖告警监控线程写库成功  
