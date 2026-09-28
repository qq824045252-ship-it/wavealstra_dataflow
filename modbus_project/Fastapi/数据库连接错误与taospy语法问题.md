# 数据库连接错误与taospy语法问题

*索引更新时间: 2026-03-19*

## 问题说明

当前环境安装的 taospy 库没有 `taos.connect()` 方法，而是使用 `taos.connection.TaosConnection()`。已修改所有相关文件，增加了兼容性处理，优先使用 `TaosConnection`，同时保留 `taos.connect` 作为备选。

## 已修复的文件

### FastAPI 服务端
- `Fastapi/services/database.py`: 数据库连接层兼容处理

### ModbusToDB 数据采集端
- `ModbusToDB/modbus_collector/processing/table_merger.py`: 采集器内部的表合并处理逻辑
- `ModbusToDB/modbus_config_tool/dialogs/table_merger.py`: 合并对话框中的连接操作

## 兼容连接模式

```python
try:
    from taos.connection import TaosConnection
    conn = TaosConnection(host=..., port=..., user=..., password=..., database=...)
except ImportError:
    import taos
    conn = taos.connect(host=..., port=..., user=..., password=..., database=...)
```

此兼容模式确保在不同版本的 taospy 库下均可正常建立数据库连接。
