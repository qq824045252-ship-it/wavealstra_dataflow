# 运维宠物（ops_pet）

独立进程，**只做外部探测**，不改 `ModbusToDB` / `Fastapi` / 前端业务代码。

实体机上业务程序闪退后，桌面右下角宠物会变色、闪烁、托盘通知，方便值守人员立刻发现。

## 监控什么

默认配置（`pet_config.json`）：

| 目标 | 探测方式 | 关键 |
|------|----------|------|
| 采集器 ModbusTool | 进程名/路径 + `http://127.0.0.1:9100/metrics` | 是 |
| FastAPI 服务 | `http://127.0.0.1:8000/health` | 是 |
| FastAPI GUI | 进程名/路径 | 否（异常只「担心」） |
| 模拟器 | 进程（默认关闭） | 否 |

**合成规则（同一目标配置了多项时）**：

- 进程 / HTTP / TCP 为结构证据；日志「退出信号」为硬失败  
- 结构证据全过 → OK（日志仅过期/找不到不判死；采集稳态可能长时间不写日志）  
- 结构证据部分过 → WARN  
- 结构证据全挂且无存活日志 → FAIL  
- HTTP 探测**强制直连**，忽略系统 `HTTP_PROXY`（避免 Clash 等对本机端口回 502）  

连续失败达到 `fail_threshold`（默认 2）才确认告警，减轻偶发抖动误报。

## 启动

仓库根目录：

```powershell
# GUI 宠物
uv run python -m ops_pet

# 指定配置
uv run python -m ops_pet --config ops_pet/pet_config.json

# 无界面单次巡检（脚本验收 / CI）
uv run python -m ops_pet --once -v
```

Windows 也可双击：`启动运维宠物.bat`。

## 界面

- **悬浮窗**：可拖拽、双击打开详情；**右键 → 配置**；底部中文状态条；告警时自动显示并闪边框  
- **托盘**：右键菜单（显示/隐藏/详情/**配置**/立即巡检/退出）；双击打开详情  
- **配置窗**：手动为各目标选择日志**文件**或**目录**（打包后选 exe 旁 `logs`）；可调巡检间隔/声音/置顶；保存写回 `pet_config.json` 并立即生效  
- **分目标通知**：采集 / API服务 / API界面 / 模拟器各自独立弹窗，标题标明类型，正文写清进程/接口/日志问题；多条排队依次弹出，不互相覆盖  
- **生命周期检测**：扫业务日志中的「退出/停止 → 再次启动」；特别归档片段 + `lifecycle_events.jsonl`；托盘提示 `【采集】退出并重启`  
- **详情窗多 Tab**：实时诊断 / **日总览** / **按日汇总** / **心跳明细** / **重启记录** / **错误汇总**（全表格）  
- **日志统计**：增量读业务日志 + 心跳 → SQLite `logs/stats.db`（明细与日汇总均保留 **365 天**）  
- **AI 诊断包**：详情「复制/导出 AI 诊断包」→ 结构化 JSON（探测+日汇总+AIOPS+重启+health），粘贴给大模型做根因分析；文件在 `logs/diag_exports/`  

日志目录：`ops_pet/logs/`  
- `pet.log` / `pet_alerts.log` — 宠物自身  
- `stats.db` — 心跳/事件/日汇总 SQLite  
- `lifecycle_events.jsonl` — 退出/重启事件索引  
- `lifecycle_archives/*.log` — 退出并重启前后文特别存储  

规划文档：`ops_pet/docs/日志心跳日统计规划.md`  
AI 运维事件：`ops_pet/docs/AIOPS事件清单.md`（`[AIOPS] event - {…}` 结构化日志 + stats 入库）  




## 配置说明

编辑 `ops_pet/pet_config.json`（打包后改 exe 同目录的同名文件）：

```json
{
  "poll_interval_sec": 15,
  "fail_threshold": 2,
  "recover_threshold": 1,
  "always_on_top": true,
  "sound": true,
  "targets": [
    {
      "id": "api",
      "name": "FastAPI 服务",
      "enabled": true,
      "critical": true,
      "http": { "urls": ["http://127.0.0.1:8000/health"], "timeout_sec": 3 }
    }
  ]
}
```

字段要点：

- `critical: true` → 失败会让宠物 **sick/dead**  
- `critical: false` → 最多 **worried**  
- `process.names` + `process.path_contains`：开发机用 `python.exe` 时靠路径关键字区分  
- 现场只跑打包 exe 时，可把 `names` 改成仅 `ModbusTool.exe` / `FastAPIGUI.exe`，去掉 python  

**端口**：采集 Prometheus 默认 `9100`，API 默认 `8000`。若现场改过，同步改配置里的 URL。

## 与业务程序的关系

```text
ops_pet ──探测──► ModbusTool 进程 / :9100
       ──探测──► FastAPI :8000/health
       ──探测──► FastAPIGUI 进程
```

不写入心跳、不注入代码、不依赖 TDengine 驱动。  
因此：**进程假死但端口仍响应**、**进程在但采集线程已停且 metrics 仍旧** 等边界情况，本版可能漏报——那是二期「业务心跳 / 数据新鲜度」的范围。

## 打包

```powershell
# 仓库根目录
uv run python -m PyInstaller VirtualPet.spec --clean --noconfirm
```

产物：`dist/VirtualPet/VirtualPet.exe` 或 `dist_new/VirtualPet/VirtualPet.exe`（onedir，约 100MB，含 PyQt6）。

图标：`ops_pet/assets/pixel_cat/virtual_pet.ico`（由 `happy.png` 生成，脚本 `ops_pet/tools/make_pet_icon.py`）。

现场：

- 配置：`dist/VirtualPet/pet_config.json`（exe 同目录，可改端口/目标）
- 日志/统计：`dist/VirtualPet/logs/`
- 也可双击同目录 `启动运维宠物.bat`


## 验收建议

1. 启动宠物 → 暖机 1～2 轮后，若本机服务在应变绿  
2. 停止 FastAPI → 约 2 个巡检周期内变橙/红并托盘通知  
3. 结束 ModbusTool → 采集目标 FAIL（若 metrics 与进程都不可见）  
4. `uv run python -m ops_pet --once` 打印各目标明细  

## 诊断目标：软件是否在运行（含日志分析）

**其它软件零改动。** 猫主动读日志尾部并解析时间戳 / 关键字。

| 软件 | 日志 | 规则 | 辅证 |
|------|------|------|------|
| ModbusTool 采集 | `ModbusToDB/logs/modbus_tool.log` | `activity`：最近 120s 内有日志；识别停止类关键字 | 进程名 |
| FastAPI GUI | `Fastapi/logs/fastapi_gui.log` | `pattern`：`[心跳] 程序运行正常` 在 180s 内 | 进程名 |
| FastAPI 服务 | 同上 GUI 日志心跳 + | `/health` HTTP | HTTP |
| 模拟器 | — | 默认关闭 | 进程 |

配置见 `pet_config.json` 的 `log.paths` / `alive_regex` / `dead_regex` / `max_age_sec`。

连续 2 次确认后才改表情。日志过期、退出关键字、进程消失任一失败 → 该项 FAIL。

| 诊断结论 | 表情 | 含义 |
|----------|------|------|
| 暖机 | `sleepy.png` | 去抖确认中 |
| 均在运行 | `happy.png` | 健康 |
| 可选软件未运行 | `worried.png` | 非关键 |
| 关键软件未运行 | `dead.png` | 危急 |

## 不做的事（本版）

- 不自动拉起业务进程  
- 不改采集 / API 源码  
- 不做跨机器 agent  
- 不做前端网页宠物  
