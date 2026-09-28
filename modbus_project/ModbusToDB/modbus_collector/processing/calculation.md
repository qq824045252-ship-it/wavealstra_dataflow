# calculation.py 功能说明

## 文件定位
四则运算处理模块，支持对寄存器值进行多步加减乘除运算，生成新的计算字段。

## 核心功能

### 1. 运算应用（apply_calculation）
- 从寄存器配置中读取 `calculation` 配置
- 以当前寄存器的值作为初始值
- 逐步应用每个运算步骤

### 2. 支持的运算符
- `+` 加法
- `-` 减法
- `*` 乘法
- `/` 除法（自动处理除数为 0 的情况，跳过）

### 3. 操作数类型
- **寄存器**: 从数据点中获取另一个寄存器的当前值
- **常量**: 使用固定数值

### 4. 结果配置
- `result_field`: 运算结果存储的字段名（必填）
- `decimals`: 结果保留小数位数（默认 2）
- `unit`: 可选的单位信息

### 5. 列名提取（get_calculation_columns）
- 遍历所有寄存器配置
- 提取配置了四则运算的结果字段名列表
- 用于数据库表结构创建时预留列

## 使用示例
```python
# 配置示例（寄存器配置中的 calculation 字段）
{
    "result_field": "total_power",
    "decimals": 2,
    "operations": [
        {"operator": "*", "operand_type": "寄存器", "operand": "voltage"},
        {"operator": "*", "operand_type": "常量", "operand": "0.95"}
    ]
}
```

## 返回值
- 成功：包含运算结果的字典 `{result_field: value, ...}`
- 失败或配置缺失：`None`

## 依赖
- logging, typing
