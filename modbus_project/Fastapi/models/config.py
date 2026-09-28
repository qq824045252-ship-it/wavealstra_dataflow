"""配置数据模型"""

from typing import List, Optional
from pydantic import BaseModel


class ApiServerConfig(BaseModel):
    ip: str = "localhost"
    port: int = 8000


class DatabaseConfig(BaseModel):
    ip: str
    port: int
    database_name: Optional[str] = "modbusdb"


class TableConfig(BaseModel):
    database_name: str
    super_table: str
    sub_table: str
    timestamp_column: str
    limit: int
    columns: List[dict]
    type: Optional[str] = "normal"


class MergedTableConfig(BaseModel):
    name: str
    database_name: str
    super_table: str
    sub_tables: List[str]
    timestamp_column: str
    limit: int
    columns: List[dict]
    type: str = "merged"


class AppConfig(BaseModel):
    api_server: Optional[ApiServerConfig] = None
    database: DatabaseConfig
    tables: List[TableConfig]
    merged_tables: Optional[List[MergedTableConfig]] = []
    line_to_sub_table_mapping: Optional[dict] = {}


class ThresholdConfig(BaseModel):
    field: str
    name: str

    # ===== 固定阈值模式（原有）=====
    warningMin: Optional[float] = None
    warningMax: Optional[float] = None
    criticalMin: Optional[float] = None
    criticalMax: Optional[float] = None

    # ===== 动态阈值模式（新增）=====
    thresholdMode: Optional[str] = "fixed"         # "fixed" | "dynamic"
    refField: Optional[str] = None                 # 基准字段（如bzb_cn）
    warningOffsetMin: Optional[float] = None       # 警告下限偏移
    warningOffsetMax: Optional[float] = None       # 警告上限偏移
    criticalOffsetMin: Optional[float] = None      # 严重下限偏移
    criticalOffsetMax: Optional[float] = None      # 严重上限偏移
    zeroGuardAbs: Optional[float] = None

    enabled: Optional[bool] = True
