# utils.py 功能说明

## 文件定位
采集器通用工具函数模块，提供数据验证、转换和文件操作等功能。

## 核心功能

### 1. SQL 标识符验证
- `validate_sql_identifier(name, max_length)`: 
  - 防止 SQL 注入，仅允许字母、数字、下划线
  - 必须以字母或下划线开头
  - 最大长度限制（默认 192）

### 2. 时间戳处理
- `validate_timestamps(timestamps)`: 验证 TDengine 时间戳格式
  - 支持格式：`YYYY-MM-DD HH:MM:SS[.mmm]`
  - 验证日期有效性（如排除 2023-13-45）
  - 返回 (有效列表, 无效列表)
- `build_delete_time_window(timestamps)`: 构建删除时间窗口（起止时间戳）
- `build_bulk_delete_sql(database, table, timestamps)`: 构建批量 DELETE SQL

### 3. 字段名处理
- `clean_field_name(name)`: 清理字段名，使其符合数据库命名规范
  - 非法字符替换为下划线
  - 数字开头时添加 `f_` 前缀
  - 转为小写

### 4. Modbus 寄存器处理
- `get_register_span(data_type, length)`: 计算寄存器占用数量
  - BOOL/UINT16/INT16: 1 个寄存器
  - UINT32/INT32/FLOAT32: 2 个寄存器
  - FLOAT64: 4 个寄存器
  - STRING/RAW_BYTES: `(length + 1) // 2`
- `decode_modbus_string(registers, length, encoding)`: 解码 Modbus 字符串
  - 支持 `auto` 自动检测（按优先级：GBK → GB2312 → UTF-8 → Latin-1）
  - 移除尾随空字节和中间 null 字符
  - 检查异常控制字符，避免乱码

### 5. 原子文件操作
- `atomic_save_json(file_path, data)`: 原子保存 JSON 文件
  - 流程：临时文件写入 → flush/fsync → 重新解析校验 → 保留备份 → `os.replace()` 原子替换
  - 任何步骤失败均抛出异常，原文件保持不变

## 依赖
- re, os, json, shutil, time, datetime
