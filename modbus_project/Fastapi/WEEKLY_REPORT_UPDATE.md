# 周报表功能添加说明

*索引更新时间: 2026-03-19*

## 更新内容

已添加生成周报表功能，并且周报表不显示数据明细，只显示统计信息。

## 修改的文件

### 1. 配置工具

#### 主窗口 (Fastapi/report_config_tool/main_window.py)
- **新增按钮**: "生成周报"按钮（约第300行）
- **新增方法**: `open_generate_weekly_report_dialog()`（约第356行）
- **周报调度配置**: 启用周报复选框、每周日定时生成时间设置（约第221-240行）

#### 周报表对话框 (Fastapi/report_config_tool/dialogs/generate_weekly_report.py)
- 选择周范围（通过选择日期，系统自动计算周一到周日）
- 快捷选择：本周、上周
- 选择产线（支持多选）
- 调用后端API生成报表

#### 对话框模块导出 (Fastapi/report_config_tool/dialogs/__init__.py)
- 添加 `GenerateWeeklyReportDialog` 导出

### 2. 后端API

#### 周报表API端点 (Fastapi/api/reports.py)
```python
POST /api/reports/generate/weekly

请求体:
{
  "sub_tables": ["cp5_1", "cp5_2"],  // 可选，产线列表
  "start_date": "2026-01-13",         // 可选，周开始日期（周一）
  "end_date": "2026-01-19"            // 可选，周结束日期（周日）
}
```

#### 周报表生成方法 (Fastapi/services/report_scheduler.py)
- `generate_weekly_report()` 方法（约第2051行）
- 支持参数：`sub_tables`, `start_date`, `end_date`
- 默认使用本周数据

### 3. 数据明细显示控制

修改了PDF生成逻辑，使周报表不显示原始数据明细：

**位置1** (约第1307行):
```python
if subdir not in ['daily', 'weekly', 'monthly', 'yearly'] and '产线' in df.columns:
```

**位置2** (约第1667行):
```python
if subdir in ['daily', 'weekly', 'monthly', 'yearly']:
    # 日报表、周报表、月报表、年报表不显示原始数据
    logger.info(f"{subdir}报表跳过原始数据显示")
```

## 各报表显示内容总结

| 报表类型 | 总体总结 | 产线总结 | 批次统计 | 统计汇总表 | 原始数据 |
|---------|---------|---------|---------|-----------|---------|
| 日报表 | 有 | 有 | 有 | 无 | 无 |
| **周报表** | 有 | 有 | 有 | 无 | 无 |
| 月报表 | 有 | 有 | 有 | 有（每日） | 无 |
| 年报表 | 有 | 有 | 有 | 有（每月） | 无 |
| 临时报表 | 有 | 有 | 有 | 无 | 有 |

## 使用方法

### 通过配置工具

1. 打开报表配置工具
2. 点击"生成周报"按钮
3. 选择日期（系统会自动计算该周的周一到周日）
4. 选择一个或多个产线
5. 点击"生成周报表"

### 通过API

```python
import requests

# 生成本周所有产线的周报表
response = requests.post(
    "http://127.0.0.1:8000/api/reports/generate/weekly"
)

# 生成指定产线和周范围的周报表
response = requests.post(
    "http://127.0.0.1:8000/api/reports/generate/weekly",
    json={
        "sub_tables": ["cp5_1"],
        "start_date": "2026-01-13",  # 周一
        "end_date": "2026-01-19"     # 周日
    }
)

result = response.json()
print(f"文件名: {result['filename']}")
print(f"路径: {result['filepath']}")
```

## 周报表特点

1. **自动计算周范围**: 选择周的任意一天，系统会自动计算该周的周一到周日
2. **不显示原始数据**: 只显示统计信息，使报表更简洁
3. **支持多产线**: 可以选择一个或多个产线生成报表
4. **层级结构**: 采用与日报表相同的三层级结构（总体总结 -> 产线总结 -> 批次统计）
5. **定时调度**: 支持在配置工具中设置每周日定时生成（默认23:59）

## 文件命名规则

周报表文件名格式：`周报表_YYYYMMDD_YYYYMMDD.pdf`
- 第一个日期：周一日期
- 第二个日期：周日日期

例如：`周报表_20260113_20260119.pdf`

## 重要提示

**必须重启 FastAPI 服务器**才能使更改生效！

1. 关闭当前的 `run_fastapi.py`
2. 重新运行 `python run_fastapi.py`
