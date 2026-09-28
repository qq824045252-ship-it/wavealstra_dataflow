# api/threshold.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/threshold.py`
- **类型**: API路由模块
- **用途**: 阈值配置API
- **规模**: 约59行代码

## 功能描述
提供设备阈值配置的读取和保存API。

## API端点

### 1. 获取阈值配置
```python
@threshold_router.get("/config/{device_id}")
async def get_threshold_config(device_id: str)
```
**参数：**
- device_id: 设备ID（如 cp5_1, cp5_2, cp5_3, cp3, ssp1, ssp2 等）

**返回：**
```json
{
    "configs": [
        {
            "field": "bzzl",
            "name": "包装重量",
            "warningMin": 10.0,
            "warningMax": 90.0,
            "criticalMin": 5.0,
            "criticalMax": 95.0
        }
    ]
}
```

**配置文件路径：**
```
THRESHOLD_CONFIG_DIR/{device_id}_threshold.json
```
如果配置文件不存在，返回 `{"configs": []}`

### 2. 保存阈值配置
```python
@threshold_router.post("/config/{device_id}")
async def save_threshold_config(device_id: str, configs: List[ThresholdConfig])
```
**请求体：**
```json
[
    {
        "field": "bzzl",
        "name": "包装重量",
        "warningMin": 10.0,
        "warningMax": 90.0,
        "criticalMin": 5.0,
        "criticalMax": 95.0
    }
]
```

**配置文件格式：**
```json
{
    "device_id": "cp5_1",
    "configs": [...],
    "updated_at": "2024-01-15T10:30:00"
}
```
使用 `config.model_dump()` 进行序列化

## 数据模型

### ThresholdConfig
```python
class ThresholdConfig(BaseModel):
    field: str          # 字段名
    name: str           # 显示名称
    warningMin: Optional[float] = None   # 警告下限
    warningMax: Optional[float] = None   # 警告上限
    criticalMin: Optional[float] = None  # 严重下限
    criticalMax: Optional[float] = None  # 严重上限
```

## 阈值规则说明

### 告警级别判断
1. **正常**：值在 [warningMin, warningMax] 范围内
2. **警告**：值超出警告阈值但在严重阈值内
3. **严重**：值超出 [criticalMin, criticalMax] 范围

### 示例
```python
warningMin = 10, warningMax = 90
criticalMin = 5, criticalMax = 95

# 值 = 85 -> 正常
# 值 = 92 -> 警告 (超出warningMax但在criticalMax内)
# 值 = 97 -> 严重 (超出criticalMax)
```

## 依赖
- `json`, `logging`
- `datetime.datetime`
- `fastapi.HTTPException`
- `models.config.ThresholdConfig`
- `services.config.THRESHOLD_CONFIG_DIR`

## 相关文件
- `threshold_configs/` 目录下的各设备配置文件

*索引更新时间: 2026-03-19*
