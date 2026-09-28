# api/config.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/config.py`
- **类型**: API路由模块
- **用途**: 配置管理API
- **规模**: 约703行代码

## 功能描述
提供配置信息的查询和管理API。支持浏览器HTML渲染和JSON两种响应格式。

## API端点

### 1. 获取完整配置信息
```python
@config_router.get("/config/info")
async def get_config_info(request: Request, format: str = None)
```
**返回内容：**
- 数据库连接信息
- 普通表配置列表
- 合并表配置列表
- 配置统计

浏览器访问时自动返回HTML页面，支持`?format=json`强制JSON

### 2. 列出所有配置的表
```python
@config_router.get("/config/tables")
async def list_all_config_tables()
```
**返回内容：**
- 表总数
- 各表详细信息（数据库、超级表、子表、时间戳列、限制行数、可见列）
- column_metadata 包含 name, display_name, custom_name, visible

### 3. 查询指定表数据
```python
@config_router.get("/config/table-data")
async def get_config_table_data(table: str, limit: Optional[int] = None)
```
调用 `query_config_table_data` 通用数据接口

### 4. 获取应用设置
```python
@config_router.get("/config/app-settings")
async def get_app_settings()
```
**用途：** 前端动态获取API服务器地址等配置（公开接口，无需认证）

**返回示例：**
```json
{
    "code": 0,
    "message": "ok",
    "data": {
        "api_server": {
            "ip": "127.0.0.1",
            "port": 8000,
            "base_url": "http://127.0.0.1:8000"
        },
        "database": {
            "ip": "192.0.2.50",
            "port": 6030
        }
    }
}
```

### 5. 批量查询多个表数据
```python
@config_router.get("/config/table-data/batch")
async def get_config_table_data_batch(tables: str, limit: Optional[int] = None)
```
**参数：** `tables=a,b,c`（逗号分隔的表名）

### 6. 数据库状态检查
```python
@config_router.get("/db/status")
async def db_status(request: Request, format: str = None)
```
**返回内容：**
- 数据库连接状态
- 各表数据量
- 最后时间戳

浏览器访问时自动返回HTML页面，支持`?format=json`强制JSON

## 辅助函数

### 浏览器请求检测
```python
def is_browser_request(request: Request) -> bool
```

### HTML页面生成
```python
def generate_db_status_html(data: dict) -> str
def generate_config_info_html(data: dict) -> str
```

## 数据模型使用

### AppConfig
```python
class AppConfig(BaseModel):
    api_server: Optional[ApiServerConfig] = None
    database: DatabaseConfig
    tables: List[TableConfig]
    merged_tables: Optional[List[MergedTableConfig]] = []
    line_to_sub_table_mapping: Optional[dict] = {}
```

## 错误处理
- 表不存在时返回404
- 批量查询时返回成功和失败的结果列表
- `tables`参数为空时返回400

## 依赖
- `logging`
- `fastapi.HTTPException, Request`
- `fastapi.responses.HTMLResponse`
- `models.config.AppConfig`
- `services.config.load_config`
- `services.database.get_tdengine_connection`
- `api.production.query_config_table_data, is_browser_request`

*索引更新时间: 2026-03-19*
