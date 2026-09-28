# zeroGuardAbs 修复说明

日期: 2026-03-22

## 当前结论

`Fastapi/` 主链路已完全取消对旧字段 `dynamicZeroGuardAbs` 的兼容，只接受 `zeroGuardAbs`。

## 本次收口内容

1. 删除运行时对旧字段的 fallback 读取
2. 删除配置模型对旧字段的别名兼容
3. 删除 GUI、分析页、报表、调度、实时告警中的旧字段回退逻辑
4. 将现存阈值配置文件中的旧字段迁移为 `zeroGuardAbs`
5. 增加回归断言，确保核心运行时代码中不再出现 `dynamicZeroGuardAbs`
6. 增加 `reports.py` CSV 导出端到端测试，直接校验 ZIP 内报警列输出

## 生效语义

- 规则中未配置 `zeroGuardAbs` 或值为 `null`：视为未启用近零保护
- 规则中显式配置正数 `zeroGuardAbs`：当字段值绝对值小于等于该阈值时跳过阈值报警判断
- 动态阈值额外要求：基准字段值接近 0 时也会跳过

## 影响范围

- `Fastapi/models/config.py`
- `Fastapi/services/threshold_utils.py`
- `Fastapi/services/alert_monitor.py`
- `Fastapi/api/analytics.py`
- `Fastapi/api/reports.py`
- `Fastapi/services/report_scheduler.py`
- `Fastapi/fastapi_gui.py`
- `Fastapi/threshold_configs/cp3_threshold.json`
- `Fastapi/test_reports_export_csv_thresholds.py`

## 不再支持的旧设计

- 不再读取 `dynamicZeroGuardAbs`
- 不再接受旧字段通过 API 模型入库
- 不再依赖“重新保存一次再迁移”的兼容策略

## 备注

`ModbusToWeb_single/Fastapi/` 镜像目录未纳入这次主链路收口，若后续仍用于部署，需要单独同步同样改动。

## 回归测试

执行命令：

```powershell
Set-Location "c:/Users/user/Documents/desktop/modbus_project/Fastapi"
c:/Users/user/Documents/desktop/modbus_project/py14.3/Scripts/python.exe -m unittest discover -p "test_*.py"
```

结果：

```text
Ran 19 tests in 0.090s

OK
```

新增覆盖：

- `test_reports_export_csv_thresholds.py`
- 直接调用 `export_csv_streaming()`
- 解压导出的 ZIP
- 校验 CSV 中“包装重量(kg)报警”“复称值(kg)报警”列在近零保护、warning、critical 三种场景下的实际输出
