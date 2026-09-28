# Modbus 配置工具 使用说明

## 简介
本工具为 Modbus 配置 GUI，位于工程目录 `ModbusToDB/modbus_config_tool`。主要用于编辑 Modbus 设备与寄存器的采集配置并生成 `modbus_config.json` 配置文件，供采集程序（如 `run_collector.py`）使用。

工具支持完整的设备管理、寄存器配置、数据转换、去重、累加、四则运算、批号生成、全局去重及表合并配置功能。

## 模块结构

```
ModbusToDB/modbus_config_tool/
├── __init__.py
├── main.py              — 主窗口 ModbusConfigTool (2623行)
├── constants.py         — 常量定义 (CONFIG_FILE, 样式, 数据类型等)
├── utils.py             — 公共工具函数 (confirm_dialog, check_register_overlap等)
├── widgets/
│   ├── __init__.py
│   ├── device_info.py   — DeviceInfoWidget (设备信息编辑, 含 connectionInfoChanged 信号)
│   └── register_table.py — RegisterTableWidget (寄存器表格, 11列, 含拖拽排序)
└── dialogs/
    ├── __init__.py
    ├── conversion.py    — ConversionDialog + BoolConversionDialog (数据转换配置)
    ├── deduplication.py — DeduplicationDialog (寄存器级去重配置)
    ├── accumulation.py  — AccumulationDialog (累加计算配置)
    ├── calculation.py   — CalculationDialog (四则运算配置)
    ├── global_dedup.py  — GlobalDeduplicationDialog (全局去重配置)
    ├── batch_number.py  — BatchNumberGeneratorDialog (批号生成器配置)
    └── table_merger.py  — MergeTaskDialog (表合并任务编辑)
```

## 主要文件
- 配置工具主程序：`ModbusToDB/modbus_config_tool/main.py` — ModbusConfigTool (QMainWindow)
- 设备信息控件：`ModbusToDB/modbus_config_tool/widgets/device_info.py` — DeviceInfoWidget
- 寄存器表格控件：`ModbusToDB/modbus_config_tool/widgets/register_table.py` — RegisterTableWidget
- 启动脚本：`ModbusToDB/run_tool.py` — 独立运行配置工具入口
- 多功能主窗口：`ModbusToDB/Modbus_Tool.py` — DualToolMainWindow（嵌入 ModbusConfigTool + STRING 映射 + 数据库管理 + 采集控制）
- 运行时配置文件：`ModbusToDB/modbus_config.json`

## 核心功能

### 设备管理
- 设备列表以**树形分组**（QTreeWidget）显示，支持分组增删改名、设备拖拽排序
- 每个设备包含：IP 地址、端口号、协议 (ModbusTCP/RTU)、采样间隔、Slave ID、设备名称、设备类型、安装位置、描述、制造商、型号、分组名称
- 在"设备信息"标签页修改 IP 或端口时会触发 `connectionInfoChanged` 信号实时同步

### 寄存器管理
- 11 列表格：寄存器地址、字段名、数据类型、长度、中文描述、单位、转换配置、去重配置、累加配置、四则运算、备注
- 支持拖拽排序、地址范围重叠检测（考虑 INT32 占 2 个寄存器）
- 数据类型支持：INT16, INT32, UINT16, UINT32, FLOAT32, FLOAT64, BOOL, STRING, RAW_BYTES
- 每列配置按钮以**彩色指示**显示配置状态（已配置=彩色，未配置=灰色）

### 高级配置对话框
- **数据转换** (ConversionDialog)：缩放 (multiplier + offset)、值映射、编码转换 (UTF-8/GBK/Latin-1)、BOOL 独立对话框
- **寄存器去重** (DeduplicationDialog)：变化/阈值/时间间隔/始终存储模式，含去重效果模拟测试
- **累加计算** (AccumulationDialog)：连续/变化时/增量模式，6 种重置条件
- **四则运算** (CalculationDialog)：多步骤 +/-/*/，寄存器引用或常量，表达式预览
- **批号生成** (BatchNumberGeneratorDialog)：多种格式与触发模式
- **全局去重** (GlobalDeduplicationDialog)：多条件组合，AND/OR 逻辑
- **表合并** (MergeTaskDialog)：源表选择、目标表、合并间隔、时间窗口

## 使用说明

### 独立运行配置工具
```powershell
cd ModbusToDB
python run_tool.py
```

### 使用多功能主窗口（推荐）
```powershell
cd ModbusToDB
python Modbus_Tool.py
```
此模式额外包含：STRING 映射配置工具、数据库管理器、数据采集控制、系统托盘与自动启动。

### 配置流程
1. 在左侧"Modbus 设备列表"选择或添加设备。
2. 在右侧切换到"设备信息"标签页，配置 IP 地址、端口号等基础信息。
3. 在"寄存器"标签页添加/编辑寄存器，通过彩色按钮配置转换/去重/累加/运算。
4. 在"高级"标签页配置全局去重、批号生成器。
5. 在"表合并"标签页管理合并任务。
6. 点击底部的"保存配置"按钮，生成或覆盖 `modbus_config.json`。

## 保存后配置结构（示例片段）
保存的 `modbus_config.json` 中设备条目示例：

```json
{
  "ip": "192.0.2.10",
  "port": 502,
  "protocol": "ModbusTCP",
  "device_name": "PLC_生产线1",
  "slave_id": 1,
  "sample_interval": 1.0,
  "registers": [
    { "address": 40001, "name": "status", "type": "BOOL" }
  ]
}
```

整个配置文件包含 `database` 区块、`devices` 列表及 `table_merger` 区块，工具会按当前 UI 状态导出所有设备和寄存器配置。

## 常见问题
- Q: 修改 IP 后未生效？
  - A: 请确保输入的 IP 为有效 IPv4（格式如 `192.0.2.10`），工具会在失焦或端口变化时触发同步；保存时也会再次同步当前控件的 IP/端口。
- Q: 保存后没有写入文件？
  - A: 保存操作会把 JSON 写入 `ModbusToDB/modbus_config.json`（由常量 `CONFIG_FILE` 指定）。请确认程序有写权限并查看错误弹窗提示。

## 开发/调试提示
- 若需要定位 IP/端口同步逻辑，查看 `DeviceInfoWidget` 中的信号 `connectionInfoChanged` 和 `ModbusConfigTool.on_connection_info_changed()` 的实现。
  - `ModbusToDB/modbus_config_tool/widgets/device_info.py`
  - `ModbusToDB/modbus_config_tool/main.py`
- 寄存器表格的配置按钮逻辑在 `RegisterTableWidget` 中，各对话框在 `dialogs/` 目录下。
- 常量和样式定义在 `constants.py`，修改数据类型或字段列表时请同步更新。

---

*索引更新时间: 2026-03-19*
