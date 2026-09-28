"""数据库连接服务"""

import logging
import socket
try:
    from fastapi import HTTPException
except Exception:
    class HTTPException(Exception):
        """FastAPI 不可用时的降级异常，兼容调度/脚本场景。"""

        def __init__(self, status_code: int, detail: str):
            self.status_code = status_code
            self.detail = detail
            super().__init__(f"HTTP {status_code}: {detail}")

from models.config import DatabaseConfig

try:
    import taos
    # 尝试导入 TaosConnection 以兼容
    try:
        from taos.connection import TaosConnection
    except ImportError:
        TaosConnection = None
except ImportError:
    taos = None
    TaosConnection = None

try:
    import taosrest
except ImportError:
    taosrest = None

logger = logging.getLogger(__name__)


def _check_tcp_reachable(host: str, port: int, timeout: float = 3.0):
    """快速探测数据库端口可达性，避免底层驱动长时间阻塞。"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"TDengine 地址不可达 {host}:{port} ({e})"
        )


def get_tdengine_connection(cfg: DatabaseConfig):
    """
    创建 TDengine 连接
    端口 6030 使用原生驱动，端口 6041 使用 REST 驱动
    """
    if cfg.port == 6030:
        # 使用原生驱动
        if taos is None:
            raise HTTPException(
                status_code=500,
                detail="taos library not installed. Install with: pip install taospy"
            )
        
        try:
            _check_tcp_reachable(cfg.ip, cfg.port, timeout=3.0)
            logger.info(f"Using native taos driver for port {cfg.port}")
            # 兼容处理
            if TaosConnection:
                return TaosConnection(
                    host=cfg.ip,
                    port=cfg.port,
                    user="root",
                    password="CHANGE_ME",
                    database=cfg.database_name
                )
            else:
                return taos.connect(
                    host=cfg.ip,
                    port=cfg.port,
                    user="root",
                    password="CHANGE_ME",
                    database=cfg.database_name
                )
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to connect to TDengine (native): {str(e)}"
            )
    else:
        # 使用 REST 驱动
        if taosrest is None:
            raise HTTPException(
                status_code=500,
                detail="taosrest library not installed. Install with: pip install taospy"
            )
        
        try:
            _check_tcp_reachable(cfg.ip, cfg.port, timeout=3.0)
            logger.info(f"Using taosrest driver for port {cfg.port}")
            conn = taosrest.connect(
                url=f"http://{cfg.ip}:{cfg.port}",
                user="root",
                password="CHANGE_ME",
                database=cfg.database_name
            )
            return conn
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to connect to TDengine (REST): {str(e)}"
            )
