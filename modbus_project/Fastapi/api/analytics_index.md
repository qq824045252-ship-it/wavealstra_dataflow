# api/analytics.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/analytics.py`
- **类型**: API路由模块
- **用途**: 统计分析与报表导出API
- **规模**: 约819行代码

## 功能描述
专门处理大数据量的统计导出任务，支持流式传输和后台异步处理。包含阈值检查功能，在导出数据时自动标记超阈值项。

## API端点

### 1. 统计数据流式导出
```python
@router.post("/statistics-export")
async def statistics_export(request: ExportRequest)
```
**特点：**
- 流式传输，不占用大量内存
- 分批查询（BATCH_SIZE=5000），避免数据库压力
- 支持大数据量导出
- 导出时自动添加报警列

**参数：**
- sub_tables: 子表列表
- start_time: 开始时间 (ISO格式)
- end_time: 结束时间 (ISO格式)
- columns: 导出列（可选）
- filter_field: 过滤字段（可选）
- filter_value: 过滤值（可选）
- max_rows: 最大导出行数（可选）
- format: 导出格式 (csv)

### 2. 后台异步导出
```python
@router.post("/statistics-export/background")
async def statistics_export_background(request: BackgroundExportRequest)
```
**特点：**
- 异步执行，不阻塞请求
- 支持Excel和CSV格式
- 可查询导出进度
- 完成后下载文件

### 3. 查询导出任务状态
```python
@router.get("/statistics-export/status/{task_id}")
async def get_export_status(task_id: str)
```

### 4. 下载导出文件
```python
@router.get("/statistics-export/download/{task_id}")
async def download_export_file(task_id: str)
```

### 5. 列出所有导出任务
```python
@router.get("/statistics-export/tasks")
async def list_export_tasks()
```

### 6. 删除导出任务
```python
@router.delete("/statistics-export/tasks/{task_id}")
async def delete_export_task(task_id: str)
```

## 阈值检查功能

### 加载阈值配置
```python
def load_threshold_config(device_id: str) -> dict
```
从 `THRESHOLD_CONFIG_DIR / {device_id}_threshold.json` 加载阈值配置

### 子表到设备ID映射
```python
def normalize_device_id(sub_table: str) -> str
```
```python
table_to_device = {
    'd_127_0_0_1_5020': 'cp5_1',   # CP5-1#
    'd_127_0_0_1_5021': 'cp5_2',   # CP5-2#
    'd_127_0_0_1_5022': 'cp5_3',   # CP5-3#
    'd_127_0_0_1_5023': 'cp3',     # CP3
    'd_127_0_0_1_5024': 'ssp1',    # SSP1#
    'd_127_0_0_1_5025': 'ssp2',    # SSP2#
}
```

### 获取阈值规则
```python
def get_threshold_rules(sub_table: str, column_mapping: dict) -> dict
```
支持固定阈值模式（fixed）和动态阈值模式（dynamic）

### 构建报警列名
```python
def build_alarm_column_name(display_col: str) -> str
```
返回 `"{display_col}报警"`

### 阈值检查
```python
def check_threshold(value, rule: dict, row_context: Optional[dict] = None) -> str
```
返回告警级别：`'critical'`、`'warning'` 或 `''`

支持两种阈值模式：
- **fixed**: 使用固定的 warningMin/Max, criticalMin/Max
- **dynamic**: 基于参考字段值 + 偏移量计算动态阈值

### 告警符号
```python
def get_alarm_symbol(value, col_name: str, threshold_rules: dict, row_context: Optional[dict] = None) -> str
```
- **critical**: 返回 `'⚠⚠'`
- **warning**: 返回 `'⚠'`
- **normal**: 返回 `''`

## 后台导出实现
```python
def _do_background_export(task_id: str, request_data: dict, cfg)
```
- 在线程池中执行导出任务
- 支持Excel（openpyxl）和CSV格式
- 更新任务进度和状态

## 数据模型

### ExportRequest
```python
class ExportRequest(BaseModel):
    sub_tables: List[str]
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    columns: Optional[List[str]] = None
    filter_field: Optional[str] = None
    filter_value: Optional[str] = None
    max_rows: Optional[int] = None
    format: str = "csv"
```

### BackgroundExportRequest
```python
class BackgroundExportRequest(BaseModel):
    sub_tables: List[str]
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    columns: Optional[List[str]] = None
    filter_field: Optional[str] = None
    filter_value: Optional[str] = None
    max_rows: Optional[int] = None
    format: str = "excel"
```

## 后台任务存储
```python
_export_tasks: Dict[str, Dict[str, Any]] = {}
_executor = ThreadPoolExecutor(max_workers=4)
```

## CSV导出表头
```python
header_row = ["序号", "产线", "时间戳"]
# 之后为每个数据列添加: [显示列名, 显示列名+"报警"]
```

## 依赖
- `asyncio`, `csv`, `io`, `json`, `uuid`, `logging`
- `pathlib.Path`
- `concurrent.futures.ThreadPoolExecutor`
- `fastapi.APIRouter, Body, HTTPException`
- `fastapi.responses.StreamingResponse, FileResponse`
- `pydantic.BaseModel`
- `services.config.load_config, THRESHOLD_CONFIG_DIR, get_app_dir`
- `services.database.get_tdengine_connection`

*索引更新时间: 2026-03-19*
