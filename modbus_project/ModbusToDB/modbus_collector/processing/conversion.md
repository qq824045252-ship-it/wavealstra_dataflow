# conversion.py 功能说明

## 文件定位
数据转换处理模块，对采集到的原始寄存器值进行格式转换、缩放、映射等处理。

## 核心功能

### 1. 数值转换（process_numeric_conversion）
- **缩放（scaling）**: 支持 `multiplier`/`factor` 和 `offset`
  - 公式：`result = value * factor + offset`
- **范围限制（range_limit）**: 设置最小值和最大值边界
  - 超出边界时截断到边界值
- 有转换配置时保留 3 位小数，无配置时保持原始类型

### 2. 字符串转换（process_string_conversion）
- **编码转换（encoding_conversion）**: 源编码 → 目标编码转换
- **高级处理（advanced）**: 
  - 去除首尾空格（trim_spaces）
  - 移除 null 字符（remove_null_chars）
  - 最大长度截断（max_length + truncate）
- **值映射（value_mapping）**: 将特定字符串映射为其他值

### 3. 布尔值转换（process_bool_conversion）
- 支持 int/float/str → bool 转换
- **值映射**: 0/1 映射为自定义文本（如"停止"/"运行"）
- 支持 `_default` 默认值

### 4. 统一入口（ConversionProcessor.process_value）
- 根据寄存器数据类型自动分发：
  - `BOOL` → `process_bool_conversion`
  - `STRING`/`RAW_BYTES` → `process_string_conversion`
  - 其他数值类型 → `process_numeric_conversion`
- 转换失败时返回 `None`（数据库写入 NULL），不伪装为有效值

## 配置结构示例
```python
{
    "scaling": {"multiplier": 0.1, "offset": 0},
    "range_limit": {"min": -50, "max": 150},
    "encoding_conversion": {"source_encoding": "gbk", "target_encoding": "utf-8"},
    "value_mapping": {"0": "停止", "1": "运行", "_default": "未知"}
}
```

## 依赖
- 无外部依赖
