# utils.py 功能说明

## 文件定位
Modbus 配置工具的通用工具函数模块，提供寄存器查找、对话框、样式更新和地址检查等功能。

## 核心功能

### 1. 寄存器查找
- `find_register_by_address(registers, addr)`: 根据地址查找寄存器配置

### 2. 对话框
- `confirm_dialog(parent, title, message)`: 显示确认对话框，返回布尔值

### 3. 按钮样式更新
- `update_button_style(btn, is_configured, ...)`: 
  - 根据配置状态更新按钮的样式和文本
  - 已配置时显示绿色背景和"已配置"文本
  - 未配置时恢复默认样式

### 4. 寄存器占用计算
- `get_register_span(data_type, length)`: 计算寄存器占用数量
  - 与 `modbus_collector.utils.get_register_span` 逻辑一致

### 5. 字段名清理
- `clean_field_name(name)`: 确保符合 TDengine 命名规范
  - 非法字符替换为下划线
  - 数字开头时添加 `f_` 前缀

### 6. 地址重叠检查
- `check_register_overlap(registers)`: 检查寄存器地址是否重叠
  - 地址范围验证：40001 ~ 49999
  - 区间排序后检查相邻区间是否相交
  - 返回 `(是否重叠, 错误信息)`

## 依赖
- re
- PyQt6.QtWidgets.QMessageBox
