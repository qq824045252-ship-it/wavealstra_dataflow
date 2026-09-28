# models/alert.py 代码索引

## 文件信息
- **路径**: `Fastapi/models/alert.py`
- **类型**: 数据模型模块
- **用途**: 告警数据模型定义
- **规模**: 约28行代码

## 功能描述
定义告警相关的Pydantic数据模型。

## 数据模型

### AlertCreate
告警创建模型
```python
class AlertCreate(BaseModel):
    production_line: str      # 产线名称
    alert_type: str           # 告警类型: 'warning' 或 'critical'
    title: str                # 告警标题
    message: str              # 告警消息
    field_name: str           # 字段名
    field_value: Any          # 字段值
    threshold_config: Optional[dict] = None  # 阈值配置
```

**用途：** 创建新告警时使用的数据模型

### AlertQuery
告警查询模型
```python
class AlertQuery(BaseModel):
    start_date: Optional[str] = None      # 开始日期 YYYY-MM-DD
    end_date: Optional[str] = None        # 结束日期 YYYY-MM-DD
    production_line: Optional[str] = None # 产线名称
    alert_type: Optional[str] = None      # 告警类型
    is_read: Optional[bool] = None        # 是否已读
    limit: int = 100                      # 返回数量限制
    offset: int = 0                       # 偏移量
```

**用途：** 查询告警列表时的过滤条件

### AlertReadBatch
告警批量已读模型
```python
class AlertReadBatch(BaseModel):
    alert_ids: list[str]      # 告警ID列表
```

**用途：** 批量标记告警为已读时使用的数据模型

## 字段说明

### alert_type 取值
- `warning` - 警告级别
- `critical` - 严重级别

### threshold_config 结构
```json
{
    "name": "包装重量",
    "field": "bzzl",
    "warningMin": 10,
    "warningMax": 90,
    "criticalMin": 5,
    "criticalMax": 95
}
```

## 依赖
- `pydantic.BaseModel`
- `typing.Any, Optional`

## 使用示例
```python
from models.alert import AlertCreate, AlertQuery, AlertReadBatch

# 创建告警
alert = AlertCreate(
    production_line="CP5-1#",
    alert_type="warning",
    title="温度警告",
    message="温度超出正常范围",
    field_name="temperature",
    field_value=85.5
)

# 查询告警
query = AlertQuery(
    production_line="CP5-1#",
    alert_type="critical",
    limit=50
)

# 批量标记已读
batch = AlertReadBatch(
    alert_ids=["id1", "id2", "id3"]
)
```

*索引更新时间: 2026-03-19*
