# config_tool/fastapi_test_window.py 代码索引

## 文件信息
- **路径**: `Fastapi/config_tool/fastapi_test_window.py`
- **类型**: 测试窗口模块
- **用途**: FastAPI功能测试窗口，测试各个API接口
- **行数**: 1407行

## 功能描述
用于测试FastAPI服务器的各项功能和API调用的GUI工具。

## 主要组件

### 1. APITestThread (第29行)
API测试线程类
```python
class APITestThread(QThread):
    finished = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, method, url, headers=None, data=None, params=None):
        # 支持 GET/POST/PUT/DELETE
```

### 2. FastAPITestWindow (第89行)
FastAPI测试窗口主类

**构造方法:**
```python
def __init__(self, parent=None):
```

## 测试选项卡

### Connection Test (第180行)
- 根路径测试 (/)
- 健康检查 (/health)
- 获取所有路由 (/api/routes)
- 获取数据端点 (/api/data-endpoints)

### System APIs (第219行)
- 系统性能指标 (/api/metrics/system)
- Modbus监控 (/api/metrics/modbus)
- 数据库状态 (/api/db/status)
- 服务器信息 (/api/server-info)

### Production APIs (第256行)
- 获取所有表 (/api/production/tables)
- 查询表数据 (/api/production/data?sub_table={table})
- 获取列信息 (/api/production/columns?sub_table={table})
- 子表名称下拉选择
- 刷新表列表按钮

### Config APIs (第319行)
- 获取配置信息 (/api/config/info)
- 获取配置表 (/api/config/tables)
- 查询表数据 (/api/config/table-data?table={table})

### Alert APIs (第370行)
- 获取告警列表 (/api/alerts)
- 查询告警 (/api/alerts/query)
- 创建告警 (/api/alerts)

### Threshold APIs (第446行)
- 获取阈值配置 (/api/threshold/config/{device})
- 保存阈值配置 (POST /api/threshold/config/{device})

### Auth APIs (第554行)
- 登录测试 (POST /api/auth/login)
- 获取用户信息 (/api/user/info)
- 获取权限码 (/api/auth/codes)
- 刷新令牌 (POST /api/auth/refresh)
- 退出登录 (POST /api/auth/logout)

### Report APIs (第673行)
- 导出报表 (POST /api/reports/export)

### Analytics APIs (第729行)
- 统计导出 (/api/analytics/statistics-export)
- 后台统计导出 (/api/analytics/statistics-export/background)
- 任务列表 (/api/analytics/statistics-export/tasks)
- 任务状态查询 (/api/analytics/statistics-export/status/{task_id})

## 主要方法

### UI构建
- `init_ui(self)` - 初始化UI
- `create_connection_tab(self)` - 创建连接测试选项卡
- `create_system_apis_tab(self)` - 创建系统API选项卡
- `create_production_apis_tab(self)` - 创建生产API选项卡
- `create_config_apis_tab(self)` - 创建配置API选项卡
- `create_alert_apis_tab(self)` - 创建告警API选项卡
- `create_threshold_apis_tab(self)` - 创建阈值API选项卡
- `create_auth_apis_tab(self)` - 创建认证API选项卡
- `create_report_apis_tab(self)` - 创建报表API选项卡
- `create_analytics_apis_tab(self)` - 创建分析API选项卡
- `create_shared_result_area(self, parent_layout)` - 创建共享结果展示区域

### API测试
- `get_base_url(self)` - 获取基础URL
- `test_server_connection(self)` - 测试服务器连接
- `test_api(self, method, endpoint)` - 通用API测试
- `test_api_with_auth(self, method, endpoint, data=None, params=None)` - 带认证的API测试
- `test_login(self)` - 登录测试
- `test_refresh_token(self)` - 刷新Token
- `query_alerts(self)` - 查询告警
- `create_alert(self)` - 创建告警
- `save_threshold_config(self)` - 保存阈值配置
- `test_export_report(self)` - 测试导出报表
- `test_stat_export(self)` - 测试统计导出
- `test_task_status(self)` - 测试任务状态查询
- `query_production_data(self)` - 查询生产数据
- `query_production_columns(self)` - 查询生产表列信息
- `query_config_table_data(self)` - 查询配置表数据
- `get_threshold_config(self)` - 获取阈值配置

### 结果处理
- `on_connection_test_finished(self, result)` - 连接测试完成回调
- `on_api_test_finished(self, result, method, endpoint)` - API测试完成回调
- `on_test_error(self, error_msg)` - 测试错误回调
- `render_result_table(self, data)` - 表格形式渲染结果

### 数据刷新
- `refresh_device_list(self)` - 刷新设备列表
- `refresh_table_list(self)` - 刷新表列表
- `closeEvent(self, event)` - 窗口关闭事件

## 主要功能
- 多线程API测试（QThread）
- 表格形式展示结果
- 支持认证Token（登录后自动保存）
- 自动刷新设备/表格列表
- 支持从配置文件加载表信息

## 使用方法
```python
from config_tool.fastapi_test_window import FastAPITestWindow

test_window = FastAPITestWindow(parent)
test_window.exec()
```

## 依赖
- PyQt6 (QDialog, QTabWidget, QThread, pyqtSignal 等)
- requests
- json, os
- pathlib.Path
- config_tool.config (CONFIG_FILE, DEFAULT_CONFIG)

*索引更新时间: 2026-03-19*
