# services/database.py 代码索引

## 文件信息
- **路径**: `Fastapi/services/database.py`
- **类型**: 服务模块
- **用途**: 数据库连接服务
- **规模**: 约109行代码

## 功能描述
提供TDengine数据库连接管理，支持原生驱动和REST驱动。包含TCP端口可达性预检查，避免底层驱动长时间阻塞。

## 驱动支持

### 原生驱动 (taos/taospy)
```python
import taos
try:
    from taos.connection import TaosConnection
except ImportError:
    TaosConnection = None
```

### REST驱动 (taosrest)
```python
try:
    import taosrest
except ImportError:
    taosrest = None
```

### FastAPI降级支持
```python
try:
    from fastapi import HTTPException
except Exception:
    class HTTPException(Exception):
        """FastAPI 不可用时的降级异常，兼容调度/脚本场景。"""
        def __init__(self, status_code: int, detail: str):
            ...
```
当FastAPI不可用时（如在脚本/调度场景），使用降级异常类替代。

## 核心函数

### _check_tcp_reachable
TCP端口可达性检查
```python
def _check_tcp_reachable(host: str, port: int, timeout: float = 3.0)
```
快速探测数据库端口可达性，避免底层驱动长时间阻塞。超时时间默认3秒。

### get_tdengine_connection
创建TDengine连接
```python
def get_tdengine_connection(cfg: DatabaseConfig)
```

**连接逻辑：**

| 端口 | 驱动类型 | 说明 |
|------|----------|------|
| 6030 | 原生驱动 | 高性能原生协议 |
| 其他 | REST驱动 | HTTP REST API |

**原生驱动连接：**
```python
if TaosConnection:
    return TaosConnection(
        host=cfg.ip,
        port=cfg.port,
        user="root",
        password="CHANGE_ME",
        database=cfg.database_name
    )
else:
    return taos.connect(...)
```

**REST驱动连接：**
```python
conn = taosrest.connect(
    url=f"http://{cfg.ip}:{cfg.port}",
    user="root",
    password="CHANGE_ME",
    database=cfg.database_name
)
```

## 默认连接参数
- **用户名:** root
- **密码:** CHANGE_ME
- **默认端口:** 6030 (原生) / 6041 (REST)

## 错误处理

### 端口不可达
```python
raise HTTPException(
    status_code=500,
    detail=f"TDengine 地址不可达 {host}:{port} ({e})"
)
```

### 驱动未安装
```python
if taos is None:
    raise HTTPException(
        status_code=500,
        detail="taos library not installed. Install with: pip install taospy"
    )
```

### 连接失败
```python
except Exception as e:
    raise HTTPException(
        status_code=500,
        detail=f"Failed to connect to TDengine (native): {str(e)}"
    )
```

## 使用示例
```python
from services.database import get_tdengine_connection
from services.config import load_config

# 加载配置
cfg = load_config()

# 获取连接
conn = get_tdengine_connection(cfg.database)

# 使用连接
cursor = conn.cursor()
cursor.execute("SELECT * FROM table")
rows = cursor.fetchall()
cursor.close()
conn.close()
```

## 依赖
- `taos` / `taospy` (可选)
- `taosrest` (可选)
- `fastapi.HTTPException` (可选，有降级替代)
- `models.config.DatabaseConfig`
- `logging`, `socket`

## 安装命令
```bash
# 原生驱动
pip install taospy

# REST驱动
pip install taos-ws-py  # 或
pip install taospy[rest]
```

*索引更新时间: 2026-03-19*
