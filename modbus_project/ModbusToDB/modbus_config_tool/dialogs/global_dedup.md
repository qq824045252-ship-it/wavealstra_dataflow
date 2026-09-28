# dialogs/global_dedup.py 功能说明

## 文件定位
全局去重配置对话框模块，配置基于多个寄存器条件的组合逻辑去重策略。

## 核心功能

### 1. 全局去重配置对话框（GlobalDeduplicationDialog）
- **窗口尺寸**: 900x700，模态对话框

### 2. 启用开关
- 是否启用全局去重功能

### 3. 多条件配置
- **条件列表区域**（可滚动）:
  - 每个条件包含：寄存器选择、条件类型（变化时/等于/不等于/大于/小于/大于等于/小于等于）、比较值输入
  - 条件类型为"变化时"时，比较值输入框禁用
- **条件操作按钮**: 添加条件、删除条件
- **条件组合逻辑**: AND（所有条件满足）/ OR（任意条件满足）

### 4. 单个条件控件（ConditionWidget）
- 寄存器下拉选择框（最小宽度 200px）
- 条件类型下拉框
- 比较值输入框（根据条件类型启用/禁用）
- `load_data()`: 加载已有条件数据
- `get_condition_data()`: 获取条件配置字典

### 5. 存储条件配置
- **总是存储第一组数据**: 默认启用
- **启用强制存储间隔**: 防止长时间无数据写入
  - 间隔时间范围：10 ~ 86400 秒（默认 300 秒）
- **采集错误时存储最后一组有效数据**: 默认启用

### 6. 工作原理说明
- 设置多个条件寄存器，支持 AND/OR 逻辑
- 只有条件满足时才存储所有寄存器数据
- 大幅减少数据库存储量，保证关键数据完整

### 7. 数据加载与保存
- `load_data()`: 从设备配置的 `global_deduplication` 字段加载
- `add_condition_widget()`: 动态添加条件控件
- `remove_condition_widget()`: 动态删除条件控件
- `update_enabled_state()`: 根据启用开关更新界面状态

## 主要类
- `ConditionWidget`: 单个条件配置控件
- `GlobalDeduplicationDialog`: 全局去重配置对话框

## 依赖
- PyQt6 (QWidget, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QLineEdit, QCheckBox, QSpinBox, QGroupBox, QPushButton, QScrollArea, QDialogButtonBox)
