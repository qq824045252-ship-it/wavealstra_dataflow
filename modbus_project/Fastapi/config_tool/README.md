# 数据库查询配置工具 - 代码重构说明

## 重构概述

原始的 `db_query_config_tool.py` 文件已被拆分为模块化结构，提高了代码的可维护性和可读性。后续新增了FastAPI测试窗口模块。

## 文件结构

```
Fastapi/
├── db_query_config.json                 # 生成的配置文件
├── fastapi_gui.py                       # 主入口文件
└── config_tool/                         # 配置工具包
    ├── __init__.py                      # 包初始化文件（25行）
    ├── config.py                        # 配置常量（38行）
    ├── dialogs.py                       # 对话框类（1579行）
    ├── fastapi_test_window.py           # FastAPI测试窗口（1407行）
    └── main_window.py                   # 主窗口类（1225行）
```

## 模块说明

### 1. `config_tool/config.py`
- **功能**: 配置常量和默认值
- **内容**:
  - `get_app_dir()`: 根据运行环境（打包/开发）返回应用根目录
  - `BASE_DIR`: 应用根目录
  - `CONFIG_FILE`: 配置文件路径常量（使用绝对路径）
  - `DEFAULT_CONFIG`: 默认配置字典
  - 包含数据库连接、表配置、产线映射配置等默认值

### 2. `config_tool/dialogs.py`
- **功能**: 所有对话框类
- **包含的类**:
  - `ColumnListWidget`: 列表控件基类
  - `ColumnConfigDialog`: 列配置对话框（显示/隐藏/排序/自定义列名）
  - `MappingConfigDialog`: 产线名称到子表映射配置对话框
  - `TableConfigDialog`: 表配置对话框（支持从数据库加载表和列）
  - `MergeTablesDialog`: 合并表配置对话框
  - `DatabaseConfigDialog`: 数据库连接配置对话框
- **辅助函数**:
  - `connect_tdengine(host, port)`: TDengine连接兼容函数
- **特点**:
  - 每个对话框都是独立的类
  - 包含完整的UI初始化和事件处理
  - 支持数据库查询超时机制（线程 + 队列）

### 3. `config_tool/main_window.py`
- **功能**: 主应用程序窗口
- **包含的类**:
  - `DBQueryConfigTool(QMainWindow)`: 主窗口类
- **主要功能**:
  - 数据库连接配置和测试
  - FastAPI服务器配置（快速设置/自定义配置）
  - 表配置管理（普通表和合并表）
  - 产线映射配置
  - 配置文件加载和保存
  - 表格显示和操作（上移/下移/编辑/删除）
  - FastAPI服务控制（清除端口/启动服务）
  - FastAPI功能测试窗口入口

### 4. `config_tool/fastapi_test_window.py`
- **功能**: FastAPI功能测试窗口
- **包含的类**:
  - `APITestThread(QThread)`: API测试线程
  - `FastAPITestWindow(QDialog)`: 测试窗口主类
- **测试选项卡**:
  - Connection Test: 基础连接测试
  - System APIs: 系统指标、Modbus监控、数据库状态
  - Production APIs: 生产表查询
  - Config APIs: 配置信息查询
  - Alert APIs: 告警管理
  - Threshold APIs: 阈值配置
  - Auth APIs: 认证相关（登录/用户信息/权限码/刷新Token）
  - Report APIs: 报表导出
  - Analytics APIs: 统计分析导出

### 5. `config_tool/__init__.py`
- **功能**: 包初始化和导出
- **导出的内容**:
  - 主窗口类 `DBQueryConfigTool`
  - 配置常量 `CONFIG_FILE`, `DEFAULT_CONFIG`
  - 所有对话框类

## 重构优势

1. **模块化**: 代码按功能分离，便于维护和测试
2. **可读性**: 每个文件职责单一，更容易理解
3. **可重用性**: 对话框和配置可以在其他项目中重用
4. **可扩展性**: 更容易添加新功能或修改现有功能
5. **团队协作**: 多人可以同时编辑不同的模块

## 使用方法

### 作为模块导入:
```python
from config_tool import DBQueryConfigTool, CONFIG_FILE, DEFAULT_CONFIG

# 创建应用实例
app = DBQueryConfigTool()
app.show()
```

### 仅使用特定对话框:
```python
from config_tool import DatabaseConfigDialog

# 创建数据库配置对话框
dialog = DatabaseConfigDialog(parent=None, db_config={})
if dialog.exec() == QDialog.DialogCode.Accepted:
    config = dialog.get_data()
```

### 使用FastAPI测试窗口:
```python
from config_tool.fastapi_test_window import FastAPITestWindow

test_window = FastAPITestWindow(parent)
test_window.exec()
```

## 兼容性

- 保持与原始代码100%功能兼容
- 所有原有功能都已保留
- 配置文件格式未改变
- API接口未改变
- 支持打包运行（PyInstaller）和开发模式

## 技术依赖

- **GUI框架**: PyQt6
- **数据库**: taos / taospy (TDengine)
- **HTTP客户端**: requests
- **标准库**: json, queue, sys, time, threading, re, pathlib, subprocess, platform

## 测试

运行测试以确保模块可以正确导入:
```bash
python -c "from config_tool import DBQueryConfigTool; print('Import successful')"
```

如果看到 "Import successful"，说明所有模块可以正确导入。

*索引更新时间: 2026-03-19*
