# models/production.py 代码索引

## 文件信息
- **路径**: `Fastapi/models/production.py`
- **类型**: 数据模型模块
- **用途**: 生产线数据模型定义
- **规模**: 约34行代码

## 功能描述
定义生产线数据的Pydantic数据模型，主要用于数据验证和序列化。

## 数据模型

### ProductionLinePoint
生产线数据点模型
```python
class ProductionLinePoint(BaseModel):
    ts: str                    # 时间戳
    batch_id: Optional[str]    # 批次ID
    mbxh: Optional[str]        # 膜包型号
    bzb: Optional[float]       # 包装比
    bzzl: Optional[float]      # 包装重量
    bzzl_cumulative: Optional[float]  # 包装重量累计
    lzs: Optional[int]         # 编织数
    zbylxz: Optional[str]      # 织布预留修正
    bclyl: Optional[str]       # 半成品预留量
    lot: Optional[str]         # 批次号
    silo: Optional[str]        # 料仓
    pj: Optional[str]          # 品级
    bsws: Optional[str]        # 本色污渍
    bznrsm: Optional[str]      # 包装内容说明
    tkbgys: Optional[str]      # 太空包颜色
    tdg: Optional[str]         # 天地盖
    zkg: Optional[str]         # 总开关
    xcg: Optional[str]         # 行程关
    jdr: Optional[str]         # 集袋人
    zbzg: Optional[str]        # 制袋主管
    ycwyc: Optional[str]       # 异常无忧差
    tkbgg: Optional[str]       # 太空包规格
    zbyl: Optional[str]        # 织布预留
    fcz: Optional[str]         # 粉尘值
    pczsd: Optional[str]       # 批次追溯度
    lzscf: Optional[str]       # 编织生产方
    group_name: Optional[str]  # 组名
```

## 字段说明

### 核心字段
| 字段名 | 类型 | 说明 |
|--------|------|------|
| ts | str | 时间戳（ISO格式） |
| batch_id | str | 批次ID |
| bzzl | float | 包装重量（核心指标） |
| lzs | int | 编织数 |

### 可选字段
所有Optional字段在生产数据中可能为空，使用时需要做空值检查。

## 依赖
- `pydantic.BaseModel`
- `typing.Optional`

## 使用示例
```python
from models.production import ProductionLinePoint

# 创建数据点
data_point = ProductionLinePoint(
    ts="2024-01-15T10:30:00",
    batch_id="B20240115001",
    bzzl=25.5,
    lzs=100
)

# 序列化为JSON
json_data = data_point.json()
```

## 备注
该模型字段较多，主要用于数据验证。实际查询时通常使用动态字典形式返回数据，以支持不同产线的不同字段。

*索引更新时间: 2026-03-19*
