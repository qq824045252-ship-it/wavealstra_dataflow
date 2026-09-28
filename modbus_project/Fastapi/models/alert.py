"""告警数据模型"""

from typing import Any, Optional
from pydantic import BaseModel


class AlertCreate(BaseModel):
    production_line: str
    alert_type: str  # 'warning' 或 'critical'
    title: str
    message: str
    field_name: str
    field_value: Any
    threshold_config: Optional[dict] = None


class AlertQuery(BaseModel):
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    production_line: Optional[str] = None
    alert_type: Optional[str] = None
    is_read: Optional[bool] = None
    limit: int = 100
    offset: int = 0


class AlertReadBatch(BaseModel):
    alert_ids: list[str]
