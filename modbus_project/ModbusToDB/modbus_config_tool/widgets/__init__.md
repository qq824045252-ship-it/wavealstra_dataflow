# widgets/__init__.py 功能说明

## 文件定位
`modbus_config_tool.widgets` 子包的初始化文件，统一导出所有自定义控件类。

## 核心功能

### 1. 模块导入
- `DeviceInfoWidget`: 设备信息编辑控件
- `RegisterTableWidget`: 寄存器表格控件

### 2. 公开接口（__all__）
```python
__all__ = [
    'DeviceInfoWidget',
    'RegisterTableWidget'
]
```

## 说明
- 这些自定义控件被 `main.py` 的主窗口直接使用
- `DeviceInfoWidget` 负责左侧设备基础信息输入
- `RegisterTableWidget` 负责右侧寄存器列表的表格展示和编辑
