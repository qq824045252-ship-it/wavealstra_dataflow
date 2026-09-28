# constants.py 功能说明

## 文件定位
Modbus 配置工具的常量定义模块，集中管理配置相关的常量和映射关系。

## 核心常量

### 1. 配置文件名
- `CONFIG_FILE = "modbus_config.json"`: 默认配置文件名

### 2. 样式常量（CSS Style Sheet）
- `STYLE_HINT`: 提示文本样式（灰色，12px）
- `STYLE_SUCCESS`: 成功样式（绿色背景，白色文字）
- `STYLE_INFO`: 信息样式（蓝色背景，白色文字）
- `STYLE_WARNING`: 警告样式（橙色文字，加粗，浅黄背景）
- `STYLE_EXPLANATION`: 说明文本样式（深灰，12px，浅蓝背景）

### 3. 条件类型映射
- `CONDITION_TYPE_CN_TO_EN`: 中文条件 → 英文条件
  - 变化时 → change
  - 等于 → equal
  - 不等于 → not_equal
  - 大于 → greater
  - 小于 → less
  - 大于等于 → greater_equal
  - 小于等于 → less_equal
- `CONDITION_TYPE_EN_TO_CN`: 反向映射字典

### 4. 数据类型分类
- `NUMERIC_TYPES`: 数值类型元组（INT16/32, UINT16/32, FLOAT32/64）
- `STRING_TYPES`: 字符串类型元组（STRING, RAW_BYTES）

### 5. 设备信息字段
- `DEVICE_INFO_FIELDS`: 设备信息字段名列表
  - device_name, device_type, location, description, manufacturer, model, group_name

### 6. 采样间隔配置
- `SAMPLE_INTERVAL_FIELD`: 采样间隔字段名
- `DEFAULT_SAMPLE_INTERVAL`: 默认 1.0 秒
- `MIN_SAMPLE_INTERVAL`: 最小 0.1 秒
- `MAX_SAMPLE_INTERVAL`: 最大 3600 秒（1小时）

## 依赖
- 无外部依赖
