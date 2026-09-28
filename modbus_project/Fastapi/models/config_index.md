# models/config.py 代码索引

## 文件信息
- **路径**: `Fastapi/models/config.py`
- **类型**: 数据模型模块
- **用途**: 配置相关数据模型定义
- **规模**: 约65行代码

## 功能描述
定义配置相关的Pydantic数据模型，包括数据库、表、阈值等配置。

## 数据模型

### ApiServerConfig
API服务器配置
```python
class ApiServerConfig(BaseModel):
    ip: str = "localhost"     # 服务器IP
    port: int = 8000          # 服务器端口
```

### DatabaseConfig
数据库配置
```python
class DatabaseConfig(BaseModel):
    ip: str                   # 数据库IP
    port: int                 # 数据库端口
    database_name: Optional[str] = "modbusdb"  # 数据库名称
```

### TableConfig
普通表配置
```python
class TableConfig(BaseModel):
    database_name: str        # 数据库名称
    super_table: str          # 超级表名称
    sub_table: str            # 子表名称
    timestamp_column: str     # 时间戳列名
    limit: int                # 查询限制
    columns: List[dict]       # 列配置列表
    type: Optional[str] = "normal"  # 表类型
```

### MergedTableConfig
合并表配置
```python
class MergedTableConfig(BaseModel):
    name: str                 # 配置名称
    database_name: str        # 数据库名称
    super_table: str          # 超级表名称
    sub_tables: List[str]     # 子表列表
    timestamp_column: str     # 时间戳列名
    limit: int                # 查询限制
    columns: List[dict]       # 列配置列表
    type: str = "merged"      # 表类型
```

### AppConfig
应用配置（根配置）
```python
class AppConfig(BaseModel):
    api_server: Optional[ApiServerConfig] = None  # API服务器配置
    database: DatabaseConfig                      # 数据库配置
    tables: List[TableConfig]                     # 普通表列表
    merged_tables: Optional[List[MergedTableConfig]] = []  # 合并表列表
    line_to_sub_table_mapping: Optional[dict] = {}  # 产线映射
```

### ThresholdConfig
阈值配置（支持固定和动态两种模式）
```python
class ThresholdConfig(BaseModel):
    field: str                # 字段名
    name: str                 # 显示名称

    # ===== 固定阈值模式（原有）=====
    warningMin: Optional[float] = None   # 警告下限
    warningMax: Optional[float] = None   # 警告上限
    criticalMin: Optional[float] = None  # 严重下限
    criticalMax: Optional[float] = None  # 严重上限

    # ===== 动态阈值模式（新增）=====
    thresholdMode: Optional[str] = "fixed"         # "fixed" | "dynamic"
    refField: Optional[str] = None                 # 基准字段（如bzb_cn）
    warningOffsetMin: Optional[float] = None       # 警告下限偏移
    warningOffsetMax: Optional[float] = None       # 警告上限偏移
    criticalOffsetMin: Optional[float] = None      # 严重下限偏移
    criticalOffsetMax: Optional[float] = None      # 严重上限偏移

    enabled: Optional[bool] = True                 # 是否启用
```

## 阈值模式说明

### 固定模式 (fixed)
直接使用 `warningMin/warningMax/criticalMin/criticalMax` 作为阈值边界。

### 动态模式 (dynamic)
基于 `refField` 指定的基准字段值，加上偏移量计算实际阈值：
- 警告下限 = 基准值 - warningOffsetMin
- 警告上限 = 基准值 + warningOffsetMax
- 严重下限 = 基准值 - criticalOffsetMin
- 严重上限 = 基准值 + criticalOffsetMax

## 配置示例

### AppConfig JSON示例
```json
{
    "api_server": {
        "ip": "127.0.0.1",
        "port": 8000
    },
    "database": {
        "ip": "192.0.2.50",
        "port": 6030,
        "database_name": "modbusdb"
    },
    "tables": [...],
    "merged_tables": [...],
    "line_to_sub_table_mapping": {
        "CP5-1#": "cp5_1",
        "CP5-2#": "cp5_2"
    }
}
```

## 依赖
- `pydantic.BaseModel`
- `typing.List, Optional`

*索引更新时间: 2026-03-19*
