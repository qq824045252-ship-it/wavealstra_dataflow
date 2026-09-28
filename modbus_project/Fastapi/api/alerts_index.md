# api/alerts.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/alerts.py`
- **类型**: API路由模块
- **用途**: 告警中心API
- **规模**: 约887行代码

## 功能描述
提供告警中心的完整RESTful API，包括告警的创建、查询、删除和管理。支持浏览器HTML渲染和JSON两种响应格式。

## API端点

### 1. 创建告警
```python
@alert_router.post("")
async def create_alert(alert: AlertCreate)
```
生成唯一告警ID并插入到alerts表

### 2. 查询告警（POST方式）
```python
@alert_router.post("/query")
async def query_alerts(query: AlertQuery)
```
支持分页和过滤：
- 日期范围
- 产线名称
- 告警类型
- 已读状态

### 3. 获取告警列表（GET方式）
```python
@alert_router.get("")
async def get_alerts(
    request: Request,
    production_line: Optional[str] = None,
    alert_type: Optional[str] = None,
    is_read: Optional[bool] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    format: str = None
)
```
浏览器访问时自动返回HTML页面，支持`?format=json`强制JSON

### 4. 删除告警
```python
@alert_router.delete("/{alert_id}")
async def delete_alert(alert_id: str)
```

### 5. 批量标记告警为已读
```python
@alert_router.put("/read/batch")
async def mark_alerts_as_read_batch(payload: AlertReadBatch)
```
追加写入已读归档表（alert_read_archive）

### 6. 标记告警为已读
```python
@alert_router.put("/{alert_id}/read")
async def mark_alert_as_read(alert_id: str)
```

### 7. 批量删除告警
```python
@alert_router.delete("/batch")
async def delete_alerts_batch(request: Request)
```
从request body中解析alert_ids

### 8. 标准化产线名称
```python
@alert_router.post("/normalize-production-lines")
async def normalize_production_lines()
```
产线名称映射表：
- CP5_1# -> BBPM-1#
- CP5-1# -> BBPM-1#
- cp5-3# -> CP5-3#
- cp3 -> CP3#

## 内部辅助函数

### SQL防注入
```python
def _sanitize_sql_str(value: str) -> str
```

### 已读归档表创建
```python
def _read_archive_create_sql() -> str
```

### 表存在检查
```python
def _table_exists(cursor, table_name: str) -> bool
```

### 确保告警表存在
```python
def _ensure_alert_tables(cursor) -> bool
```

### 布尔值转换
```python
def _to_bool(value) -> bool
```

### 构建WHERE子句
```python
def _build_base_where_clause(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    production_line: Optional[str] = None,
    alert_type: Optional[str] = None,
) -> str
```

### 查询已读告警ID
```python
def _fetch_read_alert_ids(cursor, alert_ids: List[str]) -> set[str]
```

### 序列化告警行
```python
def _serialize_alert_rows(rows, read_ids: set[str]) -> list[dict]
```

### 带已读归档的查询
```python
def _query_alerts_with_read_archive(
    cursor,
    *,
    start_date=None, end_date=None,
    production_line=None, alert_type=None,
    is_read=None, limit=100, offset=0,
) -> tuple[int, list[dict]]
```

### 插入已读归档记录
```python
def _insert_read_archive_records(cursor, alert_ids: List[str]) -> int
```

### 提取告警ID列表
```python
def _extract_alert_ids(payload: Any) -> list[str]
```

### 按告警ID删除行
```python
def _delete_rows_by_alert_ids(cursor, table_name: str, alert_ids: List[str]) -> int
```

### 浏览器请求检测
```python
def is_browser_request(request: Request) -> bool
```

### HTML页面生成
```python
def generate_alerts_html(data: dict, title: str) -> str
```

## 数据模型

### AlertCreate
```python
class AlertCreate(BaseModel):
    production_line: str
    alert_type: str  # 'warning' 或 'critical'
    title: str
    message: str
    field_name: str
    field_value: Any
    threshold_config: Optional[dict] = None
```

### AlertQuery
```python
class AlertQuery(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    production_line: Optional[str] = None
    alert_type: Optional[str] = None
    is_read: Optional[bool] = None
    limit: int = 100
    offset: int = 0
```

### AlertReadBatch
```python
class AlertReadBatch(BaseModel):
    alert_ids: List[str]
```

## 数据库表结构

### alerts 表
```sql
CREATE TABLE IF NOT EXISTS alerts (
    ts TIMESTAMP,
    alert_id NCHAR(64),
    production_line NCHAR(50),
    alert_type NCHAR(20),
    title NCHAR(200),
    message NCHAR(500),
    field_name NCHAR(100),
    field_value NCHAR(100),
    threshold_config NCHAR(500),
    is_read BOOL,
    created_at NCHAR(30)
)
```

### alert_read_archive 表
```sql
CREATE TABLE IF NOT EXISTS alert_read_archive (
    ts TIMESTAMP,
    alert_id NCHAR(64),
    read_at NCHAR(30)
)
```

## 常量
```python
ALERTS_TABLE = 'alerts'
ALERT_READ_ARCHIVE_TABLE = 'alert_read_archive'
```

## 错误处理
- TDengine不可用时返回503错误
- 查询错误返回空结果而非异常
- alerts表不存在时返回空结果

## 依赖
- `json`, `uuid`, `logging`
- `collections.abc.Sequence`
- `datetime.datetime`
- `taos`（可选，ImportError时设为None）
- `fastapi.HTTPException, Request`
- `fastapi.responses.HTMLResponse`
- `models.alert.AlertCreate, AlertQuery, AlertReadBatch`
- `services.config.load_config`
- `services.database.get_tdengine_connection`

*索引更新时间: 2026-03-19*
