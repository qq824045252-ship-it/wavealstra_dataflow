# config_tool/dialogs.py 代码索引

## 文件信息
- **路径**: `Fastapi/config_tool/dialogs.py`
- **类型**: 对话框模块
- **用途**: 包含所有对话框组件
- **行数**: 1579行

## 功能描述
定义数据库查询配置工具使用的所有对话框类。

## 数据库连接函数
```python
def connect_tdengine(host, port):
    """建立TDengine连接，兼容 taos.connect 和 TaosConnection"""
    if TaosConnection:
        return TaosConnection(host=host, port=port)
    elif hasattr(taos, 'connect'):
        return taos.connect(host=host, port=port)
    else:
        raise ImportError("无法找到有效的 TDengine 连接方法 (taos.connect 或 TaosConnection)")
```

## 对话框类列表

### 1. ColumnListWidget (第37行)
列表控件基类
```python
class ColumnListWidget(QListWidget):
    def __init__(self, parent=None):
        self.setSelectionMode(self.SelectionMode.SingleSelection)
```

### 2. ColumnConfigDialog (第45行)
列配置对话框
- 显示/隐藏列设置
- 列顺序调整（上移/下移）
- 自定义列名设置（双击编辑）

**方法列表:**
- `__init__(self, parent=None, columns=None)`
- `init_ui(self)` - 初始化UI
- `refresh_list(self)` - 刷新列表
- `on_state_changed(self)` - 勾选状态变化处理
- `move_up(self)` / `move_down(self)` - 上移/下移
- `edit_current_custom_name(self)` - 编辑当前列名
- `edit_custom_name(self, item)` - 双击编辑列名
- `get_columns(self)` - 获取列配置

### 3. MappingConfigDialog (第223行)
产线名称到子表映射配置对话框
- 自动扫描产线名称
- 文件夹选择
- 从配置加载子表
- 映射关系管理
- 清空所有映射

**方法列表:**
- `__init__(self, parent=None, mappings=None, full_config=None)`
- `init_ui(self)` - 初始化UI
- `populate_table(self)` - 填充表格
- `update_sub_table_mapping(self, line_name, sub_table)` - 更新子表映射
- `add_mapping(self)` - 添加映射
- `remove_mapping(self)` - 删除映射
- `get_mappings(self)` - 获取映射数据
- `auto_scan_production_lines(self)` - 自动扫描产线名称
- `select_production_folder(self)` - 选择产线文件夹
- `extract_line_name_from_vue(self, folder_path)` - 从Vue文件提取产线名称
- `clear_all_mappings(self)` - 清空所有映射
- `load_sub_tables_from_config(self)` - 从配置加载子表

### 4. TableConfigDialog (第557行)
表配置对话框
- 数据库名称设置
- 超级表/子表选择
- 时间戳列名设置
- 显示行数限制
- 从数据库读取列
- 从配置加载子表

**方法列表:**
- `__init__(self, parent=None, table_data=None, db_config=None, full_config=None)`
- `init_ui(self)` - 初始化UI
- `_run_db_query_with_timeout(self, query_func, timeout=5)` - 带超时的数据库查询
- `load_super_tables(self)` - 加载超级表列表
- `load_sub_tables(self)` - 加载子表列表
- `load_columns_from_db(self)` - 从数据库读取列
- `load_sub_tables_from_config(self)` - 从配置加载子表
- `config_columns(self)` - 配置列
- `get_data(self)` - 获取配置数据

### 5. MergeTablesDialog (第1014行)
合并表配置对话框
- 选择多个子表合并
- 列配置
- 子表排序
- 自动获取列信息
- 加载可用表/所有表

**方法列表:**
- `__init__(self, parent=None, merge_data=None, db_config=None)`
- `init_ui(self)` - 初始化UI
- `load_available_tables(self)` - 加载可用表
- `load_all_tables(self)` - 加载所有表
- `add_selected(self)` - 添加选中项
- `remove_selected(self)` - 移除选中项
- `move_item(self, direction)` - 移动项目
- `auto_get_columns(self)` - 自动获取列信息
- `config_columns(self)` - 配置列
- `get_data(self)` - 获取配置数据

### 6. DatabaseConfigDialog (第1434行)
数据库连接配置对话框
- IP地址设置
- 端口设置
- 连接测试（带超时）

**方法列表:**
- `__init__(self, parent=None, db_config=None)`
- `init_ui(self)` - 初始化UI
- `test_connection(self)` - 测试连接（使用线程实现超时机制）
- `get_data(self)` - 获取配置数据

## 主要特性
- 带超时的数据库查询（5秒默认超时）
- 线程池实现非阻塞操作
- 自动扫描产线文件夹（从Vue文件提取产线名称）
- 配置验证和错误处理
- TDengine连接兼容（taos.connect / TaosConnection）

## 依赖
- PyQt6 (QDialog, QListWidget, QTableWidget, QComboBox 等)
- taos / taospy (TaosConnection)
- queue, time, threading, re
- pathlib.Path

*索引更新时间: 2026-03-19*
