# services/report_scheduler.py 代码索引

## 文件信息
- **路径**: `Fastapi/services/report_scheduler.py`
- **类型**: 服务模块
- **用途**: 报表定时生成服务
- **规模**: 约3121行代码

## 功能描述
提供报表的定时生成和调度功能，支持日报、周报、月报、年报。支持PDF和CSV两种输出格式，具备配置文件热重载能力。

## PDF生成支持
```python
try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Table, Paragraph
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
```

### fpdf2 PDF支持
```python
try:
    from services.production_pdf import export_production_pdf
    FPDF2_AVAILABLE = True
except Exception:
    FPDF2_AVAILABLE = False
```

## 主要类

### ReportScheduler
报表调度器类

```python
class ReportScheduler:
    CONFIG_SYNC_JOB_ID = 'report_config_sync'
    MANAGED_JOB_IDS = [
        'daily_pdf_report', 'daily_csv_report',
        'weekly_pdf_report', 'weekly_csv_report',
        'monthly_pdf_report', 'monthly_csv_report',
        'yearly_pdf_report', 'yearly_csv_report',
    ]

    def __init__(self, config_file='report_config.json'):
        self.config_file = ...  # 配置文件路径
        self.report_dir = ...   # 报表输出目录
        self._config_mtime = None
        self.config = self._load_config()
        self.scheduler = BackgroundScheduler(timezone='Asia/Shanghai')
```

## 核心方法

### 配置管理
- `_load_config(self)` - 加载 `report_config.json` 配置文件
- `_remove_managed_jobs(self)` - 清理调度器中由报表模块管理的任务
- `sync_config_if_changed(self)` - 检测配置文件变更并自动重建调度任务
- `reload_config(self, rebuild_jobs: bool = False)` - 重载配置，可选重建调度任务

### 产线类型识别
```python
def _get_line_type(self, df: pd.DataFrame) -> str
```
**返回类型：**
- `fibc` - 太空包 (cp5-1, cp5-2, cp5-3, cp3, ssp1, ssp2)
- `pbp` - 纸袋
- `thf` - 罐充
- `unknown` - 未知

### 重量列查找
```python
def _find_weight_column(self, df: pd.DataFrame, line_type: str = None) -> str
```
根据产线类型自动查找重量列。

### 数据格式化
- `_get_field_decimals(self, line_name: str) -> dict` - 获取指定产线的字段小数位配置
- `_format_df_floats(self, df: pd.DataFrame, decimals_map: dict) -> pd.DataFrame` - 格式化DataFrame中的浮点数列

### 统计数据计算
- `_calculate_daily_statistics(self, df: pd.DataFrame) -> dict` - 计算日报表统计数据
- `_calculate_monthly_statistics(self, df: pd.DataFrame) -> list` - 计算月报表统计数据（每日日报平均值）
- `_calculate_yearly_statistics(self, df: pd.DataFrame) -> list` - 计算年报表统计数据

**日报表统计字段：**
- 总生产包数/桶数
- 最大/最小重量
- 不良数和不良率
- 平均重量
- 重量标准差
- 批次列表
- 产线类型
- 纸袋专用：A称/B称平均重量
- 罐充专用：平均灌冲静电值

### 报表输出
- `_save_report_pdf(self, df, filename, subdir, title, daily_stats)` - 保存PDF报表
- `_save_report_csv(self, df, filename, subdir, title, daily_stats)` - 保存CSV报表
- `_save_report_csv_zip(self, base_filename, subdir)` - 保存CSV压缩包
- `_save_report(self, df, base_filename, subdir, title, daily_stats)` - 保存报表（统一入口）
- `_copy_file_to_all_dirs(self, filepath, subdir)` - 复制报表到所有配置目录

### 报表生成方法
- `generate_daily_report(self, sub_tables=None, report_date=None)` - 生成日报表
- `generate_weekly_report(self, sub_tables=None, start_date=None, end_date=None)` - 生成周报表
- `generate_monthly_report(self, sub_tables=None, report_month=None)` - 生成月报表
- `generate_yearly_report(self, sub_tables=None, report_year=None)` - 生成年报表
- `generate_custom_report(self, ...)` - 生成自定义报表

### 报表查询
- `list_reports(self, report_type: Optional[str] = None) -> List[dict]` - 列出已生成的报表
- `get_report_file(self, report_type, filename) -> Optional[Path]` - 获取报表文件路径

### 数据查询
- `_query_production_data(self, sub_tables, start_time, end_time, format_type) -> pd.DataFrame` - 查询生产数据
- `_merge_pbp_data(self, data, columns) -> list` - 合并纸袋数据

### 阈值检查
- `_get_threshold_rules(self, line: str) -> list` - 获取产线阈值规则
- `_normalize_threshold_key(self, value) -> str` - 归一化阈值键
- `_rule_matches_column(self, rule: dict, column_name: str) -> bool` - 检查规则是否匹配列
- `_get_row_value_by_aliases(self, row_context, aliases: list)` - 按别名列表获取行值
- `_check_threshold_level(self, value, rule: dict, row_context=None) -> str` - 检查阈值级别

### 辅助方法
- `_get_configured_lines(self) -> List[str]` - 获取已配置的产线列表
- `_convert_line_name(self, line: str) -> str` - 转换产线名称
- `_find_batch_column(self, df: pd.DataFrame) -> Optional[str]` - 查找批号列
- `_get_report_config_for_format(self, sub_table, format_type) -> dict` - 获取报表格式配置
- `_get_pdf_format_styles(self, df, page) -> list` - 获取PDF格式样式

### 调度任务
- `_setup_scheduled_jobs(self)` - 设置定时任务
- `_generate_daily_pdf(self)` / `_generate_daily_csv(self)` - 日报表调度回调
- `_generate_weekly_pdf(self)` / `_generate_weekly_csv(self)` - 周报表调度回调
- `_generate_monthly_pdf(self)` / `_generate_monthly_csv(self)` - 月报表调度回调
- `_generate_yearly_pdf(self)` / `_generate_yearly_csv(self)` - 年报表调度回调
- `_generate_report_csv(self, report_type: str)` - 通用CSV报表生成

## 全局调度器实例
```python
_scheduler: Optional[ReportScheduler] = None

def get_scheduler() -> ReportScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = ReportScheduler()
    return _scheduler

def start_report_scheduler():
    scheduler = get_scheduler()
    if not scheduler.scheduler.running:
        scheduler.reload_config(rebuild_jobs=True)
        scheduler.scheduler.add_job(
            scheduler.sync_config_if_changed,
            'interval', seconds=30,
            id=ReportScheduler.CONFIG_SYNC_JOB_ID,
            replace_existing=True, coalesce=True, max_instances=1,
        )
        scheduler.scheduler.start()
    else:
        scheduler.reload_config(rebuild_jobs=True)
    return scheduler

def stop_report_scheduler():
    global _scheduler
    if _scheduler and _scheduler.scheduler.running:
        _scheduler.scheduler.shutdown(wait=False)
        _scheduler = None
```

## 依赖
- `apscheduler` - 定时任务调度
- `pandas` - 数据处理
- `reportlab` - PDF生成（可选）
- `services.production_pdf` - fpdf2 PDF导出（可选）
- `services.config.load_config, get_app_dir`
- `services.database.get_tdengine_connection`
- `json`, `logging`, `os`, `datetime`, `pathlib`

## 配置文件
**report_config.json**
```json
{
    "schedules": {
        "daily": {"enabled": true, "hour": 23, "minute": 59, "formats": ["pdf"]},
        "weekly": {"enabled": true, "day": 0, "hour": 23, "minute": 0},
        "monthly": {"enabled": true, "day": 1, "hour": 0, "minute": 0},
        "yearly": {"enabled": true, "month": 1, "day": 1, "hour": 0}
    },
    "report_contents": {
        "cp5_1": {...},
        "pbp": {...}
    }
}
```

*索引更新时间: 2026-03-19*
