# config_tool/__init__.py 代码索引

## 文件信息
- **路径**: `Fastapi/config_tool/__init__.py`
- **类型**: 包初始化文件
- **用途**: 数据库查询配置工具包初始化
- **行数**: 25行

## 功能描述
数据库查询配置工具包的初始化模块，用于生成 `db_query_config.json` 文件。

## 导出内容

### 主类
- `DBQueryConfigTool` - 主窗口类（来自 main_window）

### 常量
- `CONFIG_FILE` - 配置文件路径
- `DEFAULT_CONFIG` - 默认配置

### 对话框类
- `ColumnConfigDialog` - 列配置对话框
- `MappingConfigDialog` - 映射配置对话框
- `TableConfigDialog` - 表配置对话框
- `MergeTablesDialog` - 合并表配置对话框
- `DatabaseConfigDialog` - 数据库连接配置对话框

## __all__ 定义
```python
__all__ = [
    'DBQueryConfigTool',
    'CONFIG_FILE',
    'DEFAULT_CONFIG',
    'ColumnConfigDialog',
    'MappingConfigDialog',
    'TableConfigDialog',
    'MergeTablesDialog',
    'DatabaseConfigDialog'
]
```

## 依赖模块
- `.main_window`
- `.config`
- `.dialogs`

## 使用方法
```python
from config_tool import DBQueryConfigTool
from config_tool import CONFIG_FILE, DEFAULT_CONFIG
```

*索引更新时间: 2026-03-19*
