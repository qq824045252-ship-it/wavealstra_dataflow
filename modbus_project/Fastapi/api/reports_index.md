# api/reports.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/reports.py`
- **类型**: API路由模块
- **用途**: 报表API
- **规模**: 约1594行代码

## 功能描述
提供报表导出、生成和管理的完整API，由ReportScheduler负责具体实现。支持CSV流式导出、Excel/PDF异步导出，以及日报/周报/月报/年报的生成。

## API端点

### 1. 导出报表
```python
@router.post("/export")
async def export_report(request: ReportExportRequest)
```
**参数：**
- sub_tables: 产线列表
- start_time: 开始时间 (ISO格式)
- end_time: 结束时间 (ISO格式)
- format: 导出格式 (excel, pdf, both, csv)
- async_mode: 是否异步模式（Excel/PDF推荐使用）

**特点：**
- CSV使用流式导出（调用 export_csv_streaming）
- Excel/PDF支持同步和异步模式
- 异步模式创建后台导出任务

### 2. 查询导出任务状态
```python
@router.get("/export/status/{task_id}")
async def get_export_status(task_id: str)
```

### 3. 下载导出文件
```python
@router.get("/export/download/{task_id}")
async def download_export_file(task_id: str)
```

### 4. 获取报表列表
```python
@router.get("/list")
async def list_reports(report_type: Optional[str] = None)
```
**类型：** daily, weekly, monthly, yearly, temp

### 5. 下载报表
```python
@router.get("/download/{report_type}/{filename}")
async def download_report(report_type: str, filename: str)
```

### 6. 删除报表
```python
@router.delete("/delete/{report_type}/{filename}")
async def delete_report(report_type: str, filename: str)
```

### 7. 生成日报表
```python
@router.post("/generate/daily")
async def generate_daily_report(request: dict = None)
```
**参数：**
- sub_tables: 产线列表（可选）
- report_date: 报表日期 YYYY-MM-DD（可选，默认今日）

### 8. 生成月报表
```python
@router.post("/generate/monthly")
async def generate_monthly_report(request: dict = None)
```
**参数：**
- sub_tables: 产线列表（可选）
- report_month: 报表月份 YYYY-MM（可选，默认本月）

### 9. 生成年报表
```python
@router.post("/generate/yearly")
async def generate_yearly_report(request: dict = None)
```
**参数：**
- sub_tables: 产线列表（可选）
- report_year: 报表年份 YYYY 或整数（可选，默认本年）

### 10. 生成周报表
```python
@router.post("/generate/weekly")
async def generate_weekly_report(request: dict = None)
```
**参数：**
- sub_tables: 产线列表（可选）
- start_date: 开始日期 YYYY-MM-DD（可选，默认本周周一）
- end_date: 结束日期 YYYY-MM-DD（可选，默认本周周日）

## 内部函数

### 创建异步导出任务
```python
async def create_export_task(request: ReportExportRequest)
```
在线程池中执行Excel/PDF导出

### CSV流式导出
```python
async def export_csv_streaming(request: ReportExportRequest)
```
大型CSV导出功能，包含：
- 阈值检查和报警标记
- PBP合并表处理
- Pages配置支持（多页面导出）
- 计算列支持（公式解析 `{column_name}`）
- 分批查询（BATCH_SIZE=5000）

## 数据模型

### ReportExportRequest
```python
class ReportExportRequest(BaseModel):
    sub_tables: List[str]       # 产线列表
    start_time: str             # 开始时间 ISO格式
    end_time: str               # 结束时间 ISO格式
    format: str = "excel"       # 导出格式: excel, pdf, both 或 csv
    async_mode: bool = False    # 是否使用异步模式
```

## CSV导出功能

### 阈值检查
- 加载阈值配置
- 检查值是否超出阈值
- 添加告警标记 (⚠ / ⚠⚠)

### PBP合并逻辑
- 从pbp1和pbp2查询数据
- 3秒时间窗口内合并
- 处理时间戳解析

### 计算列支持
- 公式解析 `{column_name}`
- 百分比显示
- 小数位数控制

### Pages配置支持
- 多页面导出
- 每页独立列配置
- 计算列配置

## 后台任务管理
```python
_export_tasks: Dict[str, Dict[str, Any]] = {}
_executor = ThreadPoolExecutor(max_workers=4)
```

## 依赖
- `sys`, `os`, `csv`, `io`, `json`, `re`, `uuid`, `logging`
- `zipfile`, `tempfile`, `shutil`
- `concurrent.futures.ThreadPoolExecutor`
- `datetime.datetime`
- `pathlib.Path`
- `urllib.parse.quote`
- `fastapi.APIRouter, HTTPException`
- `fastapi.responses.FileResponse, StreamingResponse, Response`
- `pydantic.BaseModel`
- `pandas`
- `services.report_scheduler.get_scheduler`
- `services.database.get_tdengine_connection`
- `services.config.load_config, get_app_dir`

*索引更新时间: 2026-03-19*
