# widgets/register_table.py 功能说明

## 文件定位
寄存器表格控件模块，自定义 QTableWidget，支持寄存器配置的可视化编辑和高级功能配置。

## 核心功能

### 1. 防滚轮控件
- **NoWheelSpinBox**: 禁用滚轮的 QSpinBox
- **NoWheelComboBox**: 禁用滚轮的 QComboBox

### 2. 寄存器表格（RegisterTableWidget）
继承 `QTableWidget`，11 列：
1. 寄存器地址
2. 字段名*（必填）
3. 数据类型
4. 长度
5. 中文描述
6. 单位
7. 转换配置
8. 去重配置
9. 累加配置
10. 四则运算
11. 备注

### 3. 拖拽排序
- 支持行拖拽调整顺序（影响数据库列顺序）
- 自定义 MIME 类型 `application/x-register-row`
- 拖拽时捕获 viewport 事件，确保点击行内控件也能拖拽

### 4. 高级功能配置按钮
每行内置配置按钮，点击弹出对应对话框：
- **转换配置**: 弹出 `ConversionDialog` / `BoolConversionDialog`
- **去重配置**: 弹出 `DeduplicationDialog`
- **累加配置**: 弹出 `AccumulationDialog`
- **四则运算**: 弹出 `CalculationDialog`

### 5. 配置缓存
- `conversion_configs`: 行索引 → 转换配置字典
- `deduplication_configs`: 行索引 → 去重配置字典
- `accumulation_configs`: 行索引 → 累加配置字典
- `calculation_configs`: 行索引 → 运算配置字典
- `row_global_dedup_flags`: 行索引 → 是否启用全局去重

### 6. 数据快照与恢复
- `_snapshot_rows()`: 按当前顺序采集表格数据，包括所有配置缓存
- `_restore_rows()`: 根据数据重建表格（拖拽排序后使用）

### 7. 信号
- `configChanged()`: 配置发生变化时发射

### 8. 全局去重标记
- 支持标记整行是否使用全局去重（而非单个寄存器去重）

## 主要类
- `NoWheelSpinBox`: 禁用滚轮的 SpinBox
- `NoWheelComboBox`: 禁用滚轮的 ComboBox
- `RegisterTableWidget`: 寄存器表格控件

## 依赖
- PyQt6 (QTableWidget, QHeaderView, QSpinBox, QLineEdit, QComboBox, QPushButton, QAbstractItemView, QMessageBox, QApplication, QDrag)
- PyQt6.QtCore (Qt, pyqtSignal, QEvent, QMimeData)
