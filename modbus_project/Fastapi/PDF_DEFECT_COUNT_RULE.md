# PDF 不良包数统计规则

*索引更新时间: 2026-03-19*

本文档说明 PDF 导出中”不良包数 / 不良率”的统计口径，避免后续修改破坏既有行为。

## 统计入口

- 统计逻辑位于 [Fastapi/services/report_scheduler.py](services/report_scheduler.py)
- PDF 渲染位于 [Fastapi/services/production_pdf.py](services/production_pdf.py)
- `production_pdf.py` 只负责展示，不负责判定阈值

## 当前规则

PDF 导出中的不良包数 `defect_count` 按“行”统计，不按“告警次数”统计。

具体规则如下：

1. 每一行数据代表 1 包或 1 桶。
2. 只要该行任一受检字段触发阈值告警，就记为 1 个不良。
3. 告警级别 `warning` 和 `critical` 都计入不良包数。
4. 如果同一行同时命中多个字段告警，仍然只算 1 包。
5. 如果同一行同时出现 `warning` 和 `critical`，仍然只算 1 包。

对应公式：

$$
\text{不良率} = \frac{\text{不良包数}}{\text{总包数}} \times 100\%
$$

其中：

- `总包数` = 数据行数
- `不良包数` = 触发过至少一次 `warning` 或 `critical` 的行数

## 阈值来源

阈值规则来自 [Fastapi/threshold_configs/](threshold_configs/) 目录下的各产线 JSON 配置。

支持两种模式：

1. 固定阈值 `fixed`
2. 动态阈值 `dynamic`

动态阈值规则使用参考字段 `refField` 和偏移量：

$$
\text{warningMin} = \text{refValue} - \text{warningOffsetMin}
$$

$$
\text{warningMax} = \text{refValue} + \text{warningOffsetMax}
$$

$$
\text{criticalMin} = \text{refValue} - \text{criticalOffsetMin}
$$

$$
\text{criticalMax} = \text{refValue} + \text{criticalOffsetMax}
$$

## 回归测试

已添加回归测试文件：

- [Fastapi/test_report_scheduler_defect_count.py](test_report_scheduler_defect_count.py)

覆盖场景：

1. 同一行 `warning + critical` 只计 1 包
2. 同一行命中重复规则也只计 1 包

## 运行方式

在项目根目录执行：

```powershell
python Fastapi/test_report_scheduler_defect_count.py
```

如果后续修改了 [Fastapi/services/report_scheduler.py](services/report_scheduler.py) 的阈值统计逻辑，应优先运行这条测试，确认 `defect_count` 的按行去重规则没有被破坏。