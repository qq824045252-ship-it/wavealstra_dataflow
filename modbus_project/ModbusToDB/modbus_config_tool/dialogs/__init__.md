# dialogs/__init__.py 功能说明

## 文件定位
`modbus_config_tool.dialogs` 子包的初始化文件，统一导出所有配置对话框类。

## 核心功能

### 1. 模块导入
从各对话框模块导入：
- `BatchNumberGeneratorDialog`: 批号生成配置对话框
- `BoolConversionDialog`, `ConversionDialog`: 布尔值转换/通用转换配置对话框
- `DeduplicationDialog`: 数据去重配置对话框
- `GlobalDeduplicationDialog`: 全局去重配置对话框
- `AccumulationDialog`: 累加配置对话框
- `CalculationDialog`: 四则运算配置对话框

### 2. 公开接口（__all__）
```python
__all__ = [
    'BatchNumberGeneratorDialog',
    'BoolConversionDialog',
    'ConversionDialog',
    'DeduplicationDialog',
    'GlobalDeduplicationDialog',
    'AccumulationDialog',
    'CalculationDialog'
]
```

## 说明
- 所有对话框均为 PyQt6 QDialog 子类
- 用于在配置工具中弹出模态窗口编辑高级功能配置
- 通过 `from modbus_config_tool.dialogs import XxxDialog` 统一导入
