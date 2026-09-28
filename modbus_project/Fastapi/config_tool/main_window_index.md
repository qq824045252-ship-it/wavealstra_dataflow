# config_tool/main_window.py 代码索引

## 文件信息
- **路径**: `Fastapi/config_tool/main_window.py`
- **类型**: 主窗口模块
- **用途**: 数据库查询配置工具主窗口
- **行数**: 1225行

## 功能描述
数据库查询配置工具的主应用程序窗口，使用PyQt6构建。

## 主类: DBQueryConfigTool (第32行)

```python
class DBQueryConfigTool(QMainWindow):
    """数据库查询配置工具"""
```

### 功能区域

#### 1. 数据库连接配置
- IP地址和端口显示
- 连接状态显示
- 测试连接按钮
- 修改连接配置

#### 2. FastAPI服务器配置
- API地址显示
- 快速设置API地址
- 修改API配置

#### 3. 表配置列表
表格列：
- 排序（上移/下移按钮）
- 名称/数据库
- 超级表
- 子表/合并子表
- 时间戳列
- 编辑/配置列
- 删除

#### 4. 按钮栏
- 添加普通表
- 添加合并表
- 配置产线映射
- 保存所有配置
- 加载配置文件

#### 5. FastAPI功能测试
- 打开FastAPI测试工具

#### 6. FastAPI服务控制
- 一键清除8000端口（支持Windows/Linux/macOS）
- 一键运行FastAPI

### 主要方法

#### 初始化
- `__init__(self)` - 构造函数
- `init_ui(self)` - 初始化UI (第43行)

#### 配置管理
- `load_config(self)` - 加载配置 (第691行)
- `save_config(self)` - 保存配置 (第720行)
- `load_config_dialog(self)` - 加载配置文件对话框 (第737行)

#### 表配置
- `add_table_config(self)` - 添加普通表 (第376行)
- `edit_table_config(self, idx)` - 编辑表 (第388行)
- `delete_table_config(self, idx)` - 删除表 (第398行)
- `add_merged_table_config(self)` - 添加合并表 (第422行)
- `edit_merged_table_config(self, idx)` - 编辑合并表 (第438行)
- `delete_merged_table_config(self, idx)` - 删除合并表 (第451行)

#### 列配置
- `config_table_columns(self, idx)` - 配置列显示/隐藏 (第409行)
- `config_merged_table_columns(self, idx)` - 配置合并表列 (第462行)

#### 表格显示
- `refresh_table(self)` - 刷新表格 (第522行)
- `add_table_row(self, row, table_type, config, idx, is_merged=False)` - 添加表格行 (第538行)
- `move_table_up(self, idx, is_merged)` - 上移表格行 (第665行)
- `move_table_down(self, idx, is_merged)` - 下移表格行 (第678行)

#### 产线映射
- `config_mapping(self)` - 配置产线名称映射 (第262行)

#### 数据库连接
- `update_db_info_label(self)` - 更新数据库信息标签 (第274行)
- `test_database_connection(self)` - 测试数据库连接 (第288行)
- `config_database(self)` - 配置数据库 (第362行)

#### 服务控制
- `clear_port_8000(self)` - 清除8000端口占用 (第773行)
- `run_fastapi_server(self)` - 启动FastAPI服务 (第892行)

#### API设置
- `update_api_info_label(self)` - 更新API信息标签 (第281行)
- `quick_set_api_address(self)` - 快速设置API地址 (第971行)
- `get_lan_ip(self)` - 获取本机局域网IP (第1092行)
- `set_api_address(self, ip, port)` - 设置API地址 (第1119行)
- `config_api_server(self)` - 配置FastAPI服务器对话框 (第1151行)

#### FastAPI测试
- `open_fastapi_test(self)` - 打开FastAPI测试窗口 (第758行)

## 数据库连接测试
```python
def test_database_connection(self):
    # 使用线程和队列实现超时连接测试
    # 超时时间: 5秒
```

## 依赖
- PyQt6 (QMainWindow, QTableWidget, QMessageBox, QFileDialog 等)
- taos
- json, queue, sys, time, threading
- pathlib.Path
- config_tool.config (CONFIG_FILE, DEFAULT_CONFIG)
- config_tool.dialogs (ColumnConfigDialog, MappingConfigDialog, TableConfigDialog, MergeTablesDialog, DatabaseConfigDialog)
- config_tool.fastapi_test_window (FastAPITestWindow)

## 相关文件
- `Fastapi/config_tool/dialogs.py` - 对话框类
- `Fastapi/config_tool/config.py` - 配置常量
- `Fastapi/config_tool/fastapi_test_window.py` - FastAPI测试窗口

*索引更新时间: 2026-03-19*
