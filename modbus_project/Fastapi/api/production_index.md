# api/production.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/production.py`
- **类型**: API路由模块
- **用途**: 生产线数据API
- **规模**: 约1142行代码

## 功能描述
提供生产线数据的查询和管理API，支持普通表和合并表。支持浏览器HTML渲染和JSON两种响应格式。

## API端点

### 1. 获取生产线数据
```python
@production_router.get("/data")
async def get_production_data(
    request: Request,
    sub_table: str = None,
    limit: int = None,
    start_time: str = None,
    end_time: str = None,
    format: str = None,
)
```
浏览器访问时自动返回HTML表格页面，支持`?format=json`强制JSON

### 2. 获取生产线列元数据
```python
@production_router.get("/columns")
async def get_production_columns_endpoint(request: Request, sub_table: str = None, format: str = None)
```
浏览器访问时自动返回HTML卡片页面

### 3. 获取所有生产线子表
```python
@production_router.get("/tables")
async def get_production_tables_list(request: Request, format: str = None)
```
浏览器访问时自动返回HTML页面

## 核心函数

### query_production_data
```python
def query_production_data(
    cfg: AppConfig,
    sub_table_name: Optional[str] = None,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
)
```
**功能：**
- 支持产线名称映射转换（line_to_sub_table_mapping）
- 支持普通表和合并表
- 支持通过report_config.json映射查找
- 支持通过alert_monitor.PRODUCTION_LINES的config_key查找
- 传入时间范围时默认返回全部数据（不受limit截断）

### query_merged_table_data
```python
def query_merged_table_data(
    cfg: AppConfig,
    merged_table: dict,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
)
```
**功能：**
- 查询合并表数据
- 支持PBP特殊合并逻辑（时间戳3秒内合并）
- 列名映射和格式化
- 非PBP合并表使用通用合并逻辑

### get_production_columns
```python
def get_production_columns(cfg: AppConfig, sub_table_name: Optional[str] = None)
```
**功能：**
- 获取指定子表的列元数据
- 支持普通表和合并表
- 返回列配置信息，包含table_type

### get_all_production_tables
```python
def get_all_production_tables(cfg: AppConfig)
```
**功能：**
- 获取所有生产线子表配置
- 包括普通表和合并表
- 识别表类型（template_/pbp/thf等）
- 排除系统表（alerts/system_monitor/modbus_monitor）

### query_config_table_data
```python
def query_config_table_data(cfg: AppConfig, sub_table_name: Optional[str] = None, limit: Optional[int] = None)
```
根据配置查询表数据，用于动态路由。委托给 query_production_data。

## 辅助函数

### 格式化数值
```python
def format_value(value)
```
浮点数保留两位小数

### SQL字面量转义
```python
def _escape_sql_literal(value: str) -> str
```

### 构建查询子句
```python
def _build_query_clauses(
    timestamp_column: str,
    limit: Optional[int] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
)
```
返回 WHERE 和 LIMIT 子句

### 浏览器请求检测
```python
def is_browser_request(request: Request) -> bool
```

### HTML页面生成
```python
def generate_data_html(data: list, title: str, sub_table: str = None) -> str
def generate_columns_html(data: dict, title: str) -> str
def generate_tables_html(data: list, title: str) -> str
```

## PBP合并逻辑
1. 分别获取pbp1和pbp2的数据
2. 检查每个子表实际存在的列（DESCRIBE）
3. 将结果转换为字典，使用列映射
4. 以pbp1为主表，按时间戳寻找pbp2中3秒时间窗口内最接近的行
5. 合并匹配行，pbp2的列添加`pbp2_`前缀
6. 未匹配的pbp2行单独添加
7. 按时间戳排序

## 列名映射
支持两种格式：
- 字典格式：`{'name': 'col', 'visible': True, 'custom_name': '列名'}`
- 对象格式：`col.name, col.visible, col.custom_name`

## 依赖
- `logging`, `io`, `csv`, `json`, `pathlib`
- `datetime.datetime`
- `fastapi.HTTPException, Body, Request`
- `fastapi.responses.StreamingResponse, HTMLResponse`
- `models.config.AppConfig`
- `services.config.load_config, get_app_dir`
- `services.database.get_tdengine_connection`
- `services.alert_monitor`

*索引更新时间: 2026-03-19*
