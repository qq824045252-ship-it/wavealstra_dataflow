# widgets/device_info.py 功能说明

## 文件定位
设备信息编辑控件模块，提供设备连接参数和元信息的输入界面。

## 核心功能

### 1. 防滚轮 SpinBox（NoWheelSpinBox）
- 继承 `QSpinBox`
- **完全拦截滚轮事件**，只能通过键盘或点击箭头修改数值
- 避免因误触滚轮导致数值意外变化

### 2. 设备信息控件（DeviceInfoWidget）
继承 `QWidget`，包含以下编辑区域：

#### 2.1 数据来源配置
- **IP 地址**: QLineEdit，带 IPv4 格式占位提示（如 192.0.2.10）
- **端口号**: NoWheelSpinBox，范围 1~65535，默认 502
- **测试通讯按钮**: 
  - 5 秒超时 Modbus TCP 连接测试
  - 在独立线程中执行，避免阻塞 UI
  - 状态标签实时显示："正在测试..." / "通讯成功" / "无法建立TCP连接"

#### 2.2 设备信息
- **设备名称**: 如 PLC_生产线1
- **设备类型**: 如 PLC、变频器、温控器
- **安装位置**: 如 车间A、B区、二楼
- **设备描述**: QTextEdit，多行描述（最大高度 60px）
- **制造商**: 如 西门子、施耐德
- **设备型号**: 如 S7-1200、ATV320
- **所属分组**: 如 生产线1组、动力设备组

#### 2.3 采样间隔
- NoWheelSpinBox，范围 0.1 秒 ~ 3600 秒（步进 0.5 秒）
- 默认 1.0 秒
- 提示标签：每个设备可配置独立的采样间隔

### 3. 信号机制
- `connectionInfoChanged(ip, port)`: IP 或端口变化时发射
- `deviceInfoChanged()`: 任意设备信息变化时发射

### 4. 数据加载与获取
- `load_device_data(device_data)`: 加载设备数据到控件
- `get_device_data()`: 获取控件中的设备数据字典

## 主要类
- `NoWheelSpinBox`: 禁用滚轮的数值输入框
- `DeviceInfoWidget`: 设备信息编辑控件

## 依赖
- PyQt6 (QWidget, QFormLayout, QLineEdit, QTextEdit, QSpinBox, QGroupBox, QVBoxLayout, QHBoxLayout, QPushButton, QMessageBox, QApplication, QLabel)
- PyQt6.QtCore (pyqtSignal, Qt)
- time, threading, queue
- pymodbus.client.ModbusTcpClient（测试通讯时动态导入）
