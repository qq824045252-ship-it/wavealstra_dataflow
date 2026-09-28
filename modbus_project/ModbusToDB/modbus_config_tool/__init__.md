# __init__.py 功能说明

## 文件定位
`modbus_config_tool` 包的初始化文件，定义包的公开接口。

## 核心功能

### 1. 模块导出
- 从 `main` 模块导入：
  - `ModbusConfigTool`: 配置工具主窗口类
  - `main`: 配置工具入口函数

### 2. 公开接口（__all__）
```python
__all__ = ['ModbusConfigTool', 'main']
```

## 说明
- 该包为 Modbus 通信配置工具，提供 PyQt6 GUI 界面用于管理设备、寄存器和数据库配置
- 通过 `from modbus_config_tool import ModbusConfigTool` 可直接使用主窗口类
