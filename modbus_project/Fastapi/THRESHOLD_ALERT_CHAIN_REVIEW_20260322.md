# 阈值报警链路检查报告

日期: 2026-03-22

## 范围

本次检查覆盖以下链路：

- 阈值配置 GUI: `Fastapi/fastapi_gui.py`
- 阈值配置 API: `Fastapi/api/threshold.py`
- 实时告警监控: `Fastapi/services/alert_monitor.py`
- 分析页阈值判断: `Fastapi/api/analytics.py`
- 报表导出阈值判断: `Fastapi/api/reports.py`
- 报表调度阈值判断: `Fastapi/services/report_scheduler.py`
- 公共阈值判断工具: `Fastapi/services/threshold_utils.py`

## 已执行测试

执行命令：

```powershell
Set-Location "c:/Users/user/Documents/desktop/modbus_project/Fastapi"
c:/Users/user/Documents/desktop/modbus_project/py14.3/Scripts/python.exe -m unittest test_alert_monitor_dynamic_zero_guard.py test_dynamic_threshold_offset_consistency.py test_alert_monitor_dedup.py test_threshold_zero_guard_chain.py test_report_scheduler_defect_count.py
```

结果：

```text
Ran 16 tests in 0.054s

OK
```

结论：主链路 `Fastapi/` 下的阈值判断逻辑当前回归测试通过，但仍存在若干设计/部署层面的风险点。

## 发现的问题

### 1. 旧配置会被隐式套上近零保护，行为变更不可见

严重级别: 高

现象：

- `Fastapi/services/threshold_utils.py` 中 `get_dynamic_zero_guard_abs()` 对缺失值和 `null` 一律回退为 `1.0`
- 当前大量历史配置仍然是 `"dynamicZeroGuardAbs": null`
- 这意味着这些规则虽然配置文件里没有显式开启近零保护，运行时却已经按 `1.0` 生效

证据：

- `Fastapi/services/threshold_utils.py`
- `Fastapi/threshold_configs/cp3_threshold.json` 中大量规则仍为 `"dynamicZeroGuardAbs": null`

风险：

- 固定阈值现在也会被这层默认保护影响
- 对于本来就需要监控接近 0 数值的规则，会出现漏报
- 配置文件内容和运行时行为不完全一致，排查时容易误判

建议：

- 明确区分“未配置”和“默认启用”
- 如果要保持兼容，建议做一次配置迁移，把旧规则显式写成 `1.0` 或 `0`
- 如果不希望隐式变更，建议将 `null` 解释为“不启用近零保护”

### 2. `dynamicZeroGuardAbs` 命名已不准确，容易造成误解

严重级别: 中

现象：

- 该字段原本语义是“动态阈值近零保护”
- 当前固定阈值和动态阈值都使用同一个字段
- GUI 文案已经显示为通用“近零保护”，但配置模型和 JSON 字段名仍然是 `dynamicZeroGuardAbs`

证据：

- `Fastapi/models/config.py`
- `Fastapi/fastapi_gui.py`
- `Fastapi/services/threshold_utils.py`

风险：

- 配置维护人员会误以为该字段只对动态阈值生效
- 后续前端/接口联调时容易出现字段语义误读

建议：

- 将字段统一重命名为更准确的 `zeroGuardAbs`
- 读取时兼容旧字段 `dynamicZeroGuardAbs`，写入时逐步迁移到新字段

### 3. `ModbusToWeb_single` 镜像目录的阈值链路仍是旧实现

严重级别: 高

现象：

- 主目录 `Fastapi/` 已经接入新的近零保护和共享阈值工具
- `ModbusToWeb_single/Fastapi/` 仍保留旧版阈值逻辑，没有新的字段、没有共享工具、没有近零保护

证据：

- `ModbusToWeb_single/Fastapi/api/analytics.py` 仍是旧版固定阈值判断函数
- `ModbusToWeb_single/Fastapi/services/alert_monitor.py` 仍是旧版告警链路
- `ModbusToWeb_single/Fastapi/models/config.py` 中 `ThresholdConfig` 仍没有 `dynamicZeroGuardAbs`

风险：

- 如果实际部署或打包使用的是 `ModbusToWeb_single/Fastapi/`，运行行为会与主目录完全不一致
- 测试通过的主链路结论不能直接代表单配置部署包行为

建议：

- 尽快同步 `ModbusToWeb_single/Fastapi/` 的同类改动
- 或者明确停止使用该镜像目录，避免双份实现继续漂移

### 4. 报表导出链路当前主要依赖共享工具间接保障，缺少端到端断言

严重级别: 中

现象：

- 当前已有测试验证了共享工具、告警监控、分析页、报表调度
- 但 `Fastapi/api/reports.py` 的 CSV 导出结果没有独立的端到端执行断言
- 当前更多是通过源码检查和共享工具复用来保证一致性

风险：

- 若后续有人在 `reports.py` 里改动导出时的 `row_context`、列映射或计算列逻辑，可能不会立刻被现有测试拦住

建议：

- 增加一条针对 `api/reports.py` 的导出级测试
- 最少覆盖以下场景：
  - 固定阈值 + 近零保护跳过
  - 动态阈值 + 基准字段近零跳过
  - 动态阈值 + 当前字段近零跳过
  - 计算列参与阈值标记时的近零保护行为

## 当前状态总结

### 已验证正确的部分

- 主链路 `Fastapi/` 下：告警监控、分析页、报表调度已统一走共享阈值判断逻辑
- 固定阈值和动态阈值都已支持近零保护
- 现有回归测试全部通过

### 仍建议优先处理的部分

1. 明确 `null` 的近零保护语义，避免隐式行为变更
2. 同步 `ModbusToWeb_single/Fastapi/` 镜像目录
3. 评估字段改名迁移：`dynamicZeroGuardAbs` -> `zeroGuardAbs`
4. 补一条 `api/reports.py` 端到端导出测试

## 建议的下一步

1. 先决定 `null` 是表示“默认 1.0”还是“关闭近零保护”
2. 如果继续保留默认值 1.0，建议把所有历史配置批量写实，避免运行时隐式回退
3. 同步单配置版本目录，消除主目录和镜像目录行为漂移
