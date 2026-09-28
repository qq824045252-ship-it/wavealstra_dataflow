# api/__init__.py 代码索引

## 文件信息
- **路径**: `Fastapi/api/__init__.py`
- **类型**: API路由包初始化
- **用途**: FastAPI路由包初始化
- **规模**: 约34行代码

## 功能描述
FastAPI路由包的初始化模块，创建和导出所有API路由。

## 路由定义

### 系统监控路由
```python
system_router = APIRouter(prefix="/api", tags=["系统监控"])
```

### 生产线数据路由
```python
production_router = APIRouter(prefix="/api/production", tags=["生产线数据"])
```

### 配置管理路由
```python
config_router = APIRouter(prefix="/api", tags=["配置管理"])
```

### 阈值配置路由
```python
threshold_router = APIRouter(prefix="/api/threshold", tags=["阈值配置"])
```

### 告警中心路由
```python
alert_router = APIRouter(prefix="/api/alerts", tags=["告警中心"])
```

### 报表路由
```python
from .reports import router as reports_router
# prefix="/api/reports", tags=["reports"]
```

### 统计分析路由
```python
from .analytics import router as analytics_router
# prefix="/api/analytics", tags=["analytics"]
```

### 认证路由
```python
from .auth import router as auth_router
# prefix="/api", tags=["认证"]
```

## 路由模块导入
```python
from . import system, production, config, threshold, alerts
```

## __all__ 定义
```python
__all__ = [
    'system_router',
    'production_router',
    'config_router',
    'threshold_router',
    'alert_router',
    'reports_router',
    'analytics_router',
    'auth_router',
]
```

## 依赖
- `fastapi.APIRouter`

## 相关文件
- `api/system.py` - 系统监控API
- `api/production.py` - 生产线数据API
- `api/config.py` - 配置管理API
- `api/threshold.py` - 阈值配置API
- `api/alerts.py` - 告警中心API
- `api/reports.py` - 报表API
- `api/analytics.py` - 统计分析API
- `api/auth.py` - 认证API

*索引更新时间: 2026-03-19*
