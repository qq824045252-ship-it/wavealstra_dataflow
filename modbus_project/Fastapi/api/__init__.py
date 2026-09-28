"""API路由包"""

from fastapi import APIRouter

# 创建各模块路由
system_router = APIRouter(prefix="/api", tags=["系统监控"])
production_router = APIRouter(prefix="/api/production", tags=["生产线数据"])
config_router = APIRouter(prefix="/api", tags=["配置管理"])
threshold_router = APIRouter(prefix="/api/threshold", tags=["阈值配置"])
alert_router = APIRouter(prefix="/api/alerts", tags=["告警中心"])

# 导入报表路由
from .reports import router as reports_router

# 导入分析路由
from .analytics import router as analytics_router

# 导入认证路由
from .auth import router as auth_router

# 导入路由模块以注册路由
from . import system, production, config, threshold, alerts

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
