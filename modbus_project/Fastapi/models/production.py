"""生产线数据模型"""

from typing import Optional
from pydantic import BaseModel


class ProductionLinePoint(BaseModel):
    ts: str
    batch_id: Optional[str]
    mbxh: Optional[str]
    bzb: Optional[float]
    bzzl: Optional[float]
    bzzl_cumulative: Optional[float]
    lzs: Optional[int]
    zbylxz: Optional[str]
    bclyl: Optional[str]
    lot: Optional[str]
    silo: Optional[str]
    pj: Optional[str]
    bsws: Optional[str]
    bznrsm: Optional[str]
    tkbgys: Optional[str]
    tdg: Optional[str]
    zkg: Optional[str]
    xcg: Optional[str]
    jdr: Optional[str]
    zbzg: Optional[str]
    ycwyc: Optional[str]
    tkbgg: Optional[str]
    zbyl: Optional[str]
    fcz: Optional[str]
    pczsd: Optional[str]
    lzscf: Optional[str]
    group_name: Optional[str]
