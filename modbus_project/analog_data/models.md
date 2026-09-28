# models.py 详细文档

## 1. 文件概述

`models.py` 是 **Modbus TCP 模拟器** 的**共享数据模型层**，被 `modbus_simulator_core.py`（无头核心引擎）和 `Modbus_Simulator.py`（PyQt6 GUI）共同导入。该文件定义了模拟器运行所需的全部领域模型，包括：

- 数据类型枚举 (`DataType`)
- 更新模式枚举 (`UpdateMode`)
- 寄存器配置数据类 (`RegisterConfig`)
- 产线配置数据类 (`ProductionLine`)

这些模型负责承载配置数据、执行校验规则、处理地址映射、以及支持 JSON/字典的双向序列化。所有模型均使用 Python 标准库的 `dataclass` 和 `enum` 实现，不依赖任何第三方库，因此可以被测试代码、核心引擎、GUI 乃至外部工具安全导入。

设计目标：
- **单一事实来源**：所有 Modbus 模拟相关配置对象的结构和验证规则集中在此。
- **防御性校验**：对象构造阶段即拒绝非法输入，避免无效配置流入运行期。
- **兼容多语言**：`data_type` 和 `update_mode` 同时支持中文显示名和英文标识符。
- **可序列化**：每个模型都提供 `to_dict()` 和 `from_dict()` 方法，方便持久化到 JSON。

---

## 2. 导入依赖

```python
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum
```

| 模块 | 来源 | 用途 |
|------|------|------|
| `typing` | 标准库 | 类型注解：`Dict`, `List`, `Optional`, `Any` |
| `dataclasses` | 标准库 | `@dataclass` 装饰器，自动生成 `__init__`、`__repr__` 等 |
| `enum` | 标准库 | `Enum` 基类，定义数据类型和更新模式枚举 |

---

## 3. 枚举定义

### 3.1 `DataType` — 寄存器数据类型

```python
class DataType(Enum):
    INT16 = "16位整数"
    UINT16 = "16位无符号整数"
    INT32 = "32位整数"
    UINT32 = "32位无符号整数"
    FLOAT32 = "32位浮点数"
    BOOL = "布尔量"
    STRING = "字符串"
```

**说明：**

- 枚举值采用**中文字符串**，直接用于 GUI 下拉框显示和 JSON 配置存储。
- 在 `RegisterConfig.from_dict()` 中同时兼容英文标识符（如 `"float32"`, `"INT16"` 等），见后文。
- 枚举成员无额外方法，但通过 `Enum` 机制保证类型安全。

**取值与中英文对照表：**

| 枚举成员 | 中文值 | 兼容英文名 |
|----------|--------|-----------|
| `DataType.INT16` | `16位整数` | `int16`, `INT16` |
| `DataType.UINT16` | `16位无符号整数` | `uint16`, `UINT16` |
| `DataType.INT32` | `32位整数` | `int32`, `INT32` |
| `DataType.UINT32` | `32位无符号整数` | `uint32`, `UINT32` |
| `DataType.FLOAT32` | `32位浮点数` | `float32`, `FLOAT32`, `float` |
| `DataType.BOOL` | `布尔量` | `bool`, `BOOL` |
| `DataType.STRING` | `字符串` | `string`, `STRING` |

---

### 3.2 `UpdateMode` — 寄存器更新模式

```python
class UpdateMode(Enum):
    RANDOM = "随机"
    SEQUENTIAL = "顺序"
```

**说明：**

- `RANDOM`（随机）：每次刷新时在 `[min_value, max_value]` 范围内随机取值。
- `SEQUENTIAL`（顺序）：每次刷新时按步进递增，超出最大值后回绕到最小值。
- 同样兼容英文：`"random"`, `"RANDOM"`, `"sequential"`, `"SEQUENTIAL"`。

---

## 4. `RegisterConfig` — 寄存器配置

### 4.1 类签名与字段

```python
@dataclass
class RegisterConfig:
    name: str
    address: int
    data_type: DataType
    length: int = 1
    min_value: float = 0
    max_value: float = 100
    initial_value: str = "0"
    description: str = ""
    string_options: Optional[List[str]] = None
    update_mode: UpdateMode = UpdateMode.RANDOM
    refresh_rate: Optional[float] = None  # None 表示使用产线全局刷新率
```

**字段详解：**

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| `name` | `str` | — | 是 | 寄存器名称，构造时校验不能为空或空白 |
| `address` | `int` | — | 是 | Modbus 地址。支持两类地址：`< 40000` 视为 pymodbus 原生地址；`>= 40000` 视为 PLC 地址，会自动减去 40001。`address == 40000` 会被拒绝，因为映射后得到 `-1` |
| `data_type` | `DataType` | — | 是 | 数据类型，决定编码方式和更新行为 |
| `length` | `int` | `1` | 否 | 对于 `STRING` 类型表示字符长度；对于其他类型通常表示寄存器数量（保留字段） |
| `min_value` | `float` | `0` | 否 | 随机/顺序模式下的最小值 |
| `max_value` | `float` | `100` | 否 | 随机/顺序模式下的最大值 |
| `initial_value` | `str` | `"0"` | 否 | 初始值，统一以字符串存储，初始化时按 `data_type` 解析 |
| `description` | `str` | `""` | 否 | 描述信息 |
| `string_options` | `Optional[List[str]]` | `None` | 否 | `STRING` 类型的可选枚举列表。构造时若为 `None` 自动转为空列表 `[]` |
| `update_mode` | `UpdateMode` | `UpdateMode.RANDOM` | 否 | 更新模式：随机或顺序 |
| `refresh_rate` | `Optional[float]` | `None` | 否 | 该寄存器的独立刷新周期（秒）。`None` 表示继承产线全局刷新率；显式设置时必须大于 0 |

### 4.2 `__post_init__` 构造期校验

```python
def __post_init__(self):
    if self.string_options is None:
        self.string_options = []
    if not self.name or not self.name.strip():
        raise ValueError(f"RegisterConfig.name 不能为空")
    if self.address < 0:
        raise ValueError(f"RegisterConfig.address 不能为负数: {self.address}")
    if self.address == 40000:
        raise ValueError(f"RegisterConfig.address=40000 会映射到 -1（无效地址），请使用 40001 或更大值")
    if self.min_value > self.max_value:
        raise ValueError(f"min_value ({self.min_value}) > max_value ({self.max_value})")
    if self.refresh_rate is not None and self.refresh_rate <= 0:
        raise ValueError(f"refresh_rate 必须为正数: {self.refresh_rate}")
    if self.data_type == DataType.STRING and self.length <= 0:
        raise ValueError(f"STRING 类型 length 必须为正数: {self.length}")
```

**校验规则逐项说明：**

1. **`string_options` 空值保护**：若配置文件中未提供或显式为 `null`，自动归一化为空列表，避免后续代码出现 `None` 错误。
2. **`name` 非空校验**：名称不能为空字符串或仅包含空白字符，确保寄存器在产线内部有唯一标识。
3. **`address` 非负校验**：Modbus 地址不能为负数。
4. **`address == 40000` 特殊拒绝**：这是 Fix 8 中引入的关键规则。因为 `get_pymodbus_address()` 对 `>= 40000` 的地址执行 `address - 40001`，所以 `40000` 会映射为 `-1`，属于无效 pymodbus 地址，必须在验证层拒绝。
5. **`min_value <= max_value` 范围校验**：最小值不能超过最大值。
6. **`refresh_rate > 0`**：如果显式设置，刷新周期必须是正数。
7. **`STRING` 类型长度必须为正**：字符串类型必须指定 `length > 0`，否则无法编码到寄存器。

### 4.3 `get_pymodbus_address()` — 地址映射

```python
def get_pymodbus_address(self) -> int:
    if self.address >= 40000:
        return self.address - 40001
    return self.address
```

**映射规则：**

- 当配置地址 `>= 40000` 时，按 Modbus PLC 地址规范映射到 pymodbus 内部地址：
  - `40001 -> 0`
  - `43001 -> 3000`
  - `49999 -> 9998`
- 当配置地址 `< 40000` 时，视为已经是 pymodbus 原生地址，直接返回原值。

**重要不变量：** `address == 40000` 已经被 `__post_init__` 拒绝，因此不会出现 `-1` 的映射结果。

### 4.4 `to_dict()` — 序列化到字典

```python
def to_dict(self) -> Dict[str, Any]:
    return {
        "name": self.name,
        "address": self.address,
        "data_type": self.data_type.value,
        "length": self.length,
        "min_value": self.min_value,
        "max_value": self.max_value,
        "initial_value": self.initial_value,
        "description": self.description,
        "string_options": self.string_options,
        "update_mode": self.update_mode.value,
        "refresh_rate": self.refresh_rate,
    }
```

**说明：**

- 枚举类型序列化为其**中文字符串值**（`.value`），便于人类阅读和 JSON 持久化。
- `string_options` 保持为列表，即使为空也保存 `[]`。
- `refresh_rate` 为 `None` 时保持 `None`。

### 4.5 `from_dict()` — 从字典反序列化

```python
@classmethod
def from_dict(cls, data: Dict[str, Any]) -> "RegisterConfig":
    if "name" not in data:
        raise KeyError("RegisterConfig.from_dict: 缺少必填字段 'name'")
    if "address" not in data:
        raise KeyError("RegisterConfig.from_dict: 缺少必填字段 'address'")

    data_type = None
    dt_str = data.get("data_type", "16位整数")
    for dt in DataType:
        if dt.value == dt_str:
            data_type = dt
            break
    if data_type is None:
        en_map = {
            "int16": DataType.INT16, "INT16": DataType.INT16,
            "uint16": DataType.UINT16, "UINT16": DataType.UINT16,
            "int32": DataType.INT32, "INT32": DataType.INT32,
            "uint32": DataType.UINT32, "UINT32": DataType.UINT32,
            "float32": DataType.FLOAT32, "FLOAT32": DataType.FLOAT32,
            "float": DataType.FLOAT32,
            "bool": DataType.BOOL, "BOOL": DataType.BOOL,
            "string": DataType.STRING, "STRING": DataType.STRING,
        }
        data_type = en_map.get(dt_str, DataType.INT16)
    if data_type is None:
        data_type = DataType.INT16

    update_mode = None
    um_str = data.get("update_mode", "随机")
    for um in UpdateMode:
        if um.value == um_str:
            update_mode = um
            break
    if update_mode is None:
        en_um_map = {
            "random": UpdateMode.RANDOM, "RANDOM": UpdateMode.RANDOM,
            "sequential": UpdateMode.SEQUENTIAL, "SEQUENTIAL": UpdateMode.SEQUENTIAL,
        }
        update_mode = en_um_map.get(um_str, UpdateMode.RANDOM)
    if update_mode is None:
        update_mode = UpdateMode.RANDOM

    return cls(
        name=data["name"],
        address=data["address"],
        data_type=data_type,
        length=data.get("length", 1),
        min_value=data.get("min_value", 0),
        max_value=data.get("max_value", 100),
        initial_value=data.get("initial_value", "0"),
        description=data.get("description", ""),
        string_options=data.get("string_options", []),
        update_mode=update_mode,
        refresh_rate=data.get("refresh_rate", None),
    )
```

**详细解析：**

1. **必填字段防御性检查**
   - 若 `data` 中缺少 `name` 或 `address`，立即抛出 `KeyError` 并给出清晰错误信息。
   - 这是 Fix 8 引入的改进，避免在更深层代码中出现难以定位的异常。

2. **数据类型兼容解析**
   - 首先尝试按**中文显示名**匹配（如 `"32位浮点数"`）。
   - 若未匹配，再按**英文标识符**匹配（大小写不敏感，并支持 `"float"` 回退到 `FLOAT32`）。
   - 若仍未匹配，最终默认回退到 `DataType.INT16`，保证系统不会因为一个拼写错误的数据类型而完全崩溃。

3. **更新模式兼容解析**
   - 与数据类型类似，先按中文匹配（`"随机"`、`"顺序"`），再按英文匹配（`"random"`, `"sequential"`）。
   - 未知值回退到 `UpdateMode.RANDOM`。

4. **默认值处理**
   - `length` 默认 `1`
   - `min_value` 默认 `0`
   - `max_value` 默认 `100`
   - `initial_value` 默认 `"0"`
   - `description` 默认 `""`
   - `string_options` 默认 `[]`
   - `refresh_rate` 默认 `None`

5. **构造对象**
   - 最终调用 `cls(...)`，即 `RegisterConfig(...)`，因此会进入 `__post_init__` 执行完整校验。
   - 这意味着即使 `from_dict()` 对类型做了宽松处理，非法的 `address`、`name`、`refresh_rate` 仍会被拒绝。

---

## 5. `ProductionLine` — 产线配置

### 5.1 类签名与字段

```python
@dataclass
class ProductionLine:
    name: str
    ip: str
    port: int
    slave_id: int = 1
    enabled: bool = True
    refresh_rate: float = 1.0
    registers: Optional[List[RegisterConfig]] = None
    auto_disabled: bool = False  # 运行时状态，不持久化到配置文件
```

**字段详解：**

| 字段 | 类型 | 默认值 | 必填 | 说明 |
|------|------|--------|------|------|
| `name` | `str` | — | 是 | 产线名称，构造时校验不能为空 |
| `ip` | `str` | — | 是 | 绑定的 IP 地址 |
| `port` | `int` | — | 是 | TCP 端口号，必须在 `[1, 65535]` 范围内 |
| `slave_id` | `int` | `1` | 否 | Modbus 从站 ID，必须在 `[1, 247]` 范围内 |
| `enabled` | `bool` | `True` | 否 | 是否启用该产线 |
| `refresh_rate` | `float` | `1.0` | 否 | 产线全局刷新周期（秒），必须大于 0 |
| `registers` | `Optional[List[RegisterConfig]]` | `None` | 否 | 该产线下的寄存器配置列表 |
| `auto_disabled` | `bool` | `False` | 否 | **运行时状态**。当服务器绑定失败等错误导致产线被自动禁用时设为 `True`。该字段**不持久化**到 JSON |

### 5.2 `__post_init__` 构造期校验

```python
def __post_init__(self):
    if self.registers is None:
        self.registers = []
    if not self.name or not self.name.strip():
        raise ValueError(f"ProductionLine.name 不能为空")
    if not (1 <= self.port <= 65535):
        raise ValueError(f"端口号超出范围 (1-65535): {self.port}")
    if not (1 <= self.slave_id <= 247):
        raise ValueError(f"Modbus slave_id 超出范围 (1-247): {self.slave_id}")
    if self.refresh_rate <= 0:
        raise ValueError(f"refresh_rate 必须为正数: {self.refresh_rate}")
```

**校验规则逐项说明：**

1. **`registers` 空值保护**：未提供寄存器列表时自动设为空列表。
2. **`name` 非空校验**：与 `RegisterConfig` 相同，产线名称不能为空。
3. **`port` 范围校验**：TCP 端口号合法范围为 `1` 到 `65535`。
4. **`slave_id` 范围校验**：Modbus 标准规定从站 ID 范围为 `1` 到 `247`（`0` 为广播地址，`248-255` 保留）。
5. **`refresh_rate > 0`**：全局刷新率必须是正数。

### 5.3 `to_dict()` — 序列化到字典

```python
def to_dict(self) -> Dict[str, Any]:
    return {
        "name": self.name,
        "ip": self.ip,
        "port": self.port,
        "slave_id": self.slave_id,
        "enabled": self.enabled,
        "refresh_rate": self.refresh_rate,
        "registers": [reg.to_dict() for reg in self.registers],
    }
```

**关键设计：** `auto_disabled` 字段**不包含**在 `to_dict()` 输出中。这保证了：

- 运行时因错误临时禁用产线的状态不会被保存到配置文件。
- 用户手动保存配置时，只保留用户显式设置的 `enabled` 值。
- 避免将短暂错误持久化，导致下次启动时产线仍处于意外禁用状态。

### 5.4 `from_dict()` — 从字典反序列化

```python
@classmethod
def from_dict(cls, data: Dict[str, Any]) -> "ProductionLine":
    if "name" not in data:
        raise KeyError("ProductionLine.from_dict: 缺少必填字段 'name'")
    if "ip" not in data:
        raise KeyError("ProductionLine.from_dict: 缺少必填字段 'ip'")
    if "port" not in data:
        raise KeyError("ProductionLine.from_dict: 缺少必填字段 'port'")

    registers = [
        RegisterConfig.from_dict(reg_data)
        for reg_data in data.get("registers", [])
    ]
    return cls(
        name=data["name"],
        ip=data["ip"],
        port=data["port"],
        slave_id=data.get("slave_id", 1),
        enabled=data.get("enabled", True),
        refresh_rate=data.get("refresh_rate", 1.0),
        registers=registers,
    )
```

**详细解析：**

1. **必填字段检查**：缺少 `name`、`ip`、`port` 时抛出 `KeyError`。
2. **寄存器递归解析**：`registers` 列表中的每个元素都通过 `RegisterConfig.from_dict()` 解析，因此每个寄存器都会经过独立的类型兼容处理和校验。
3. **默认值**：
   - `slave_id` 默认 `1`
   - `enabled` 默认 `True`
   - `refresh_rate` 默认 `1.0`
4. **`auto_disabled` 默认 `False`**：从配置文件加载时总是以非自动禁用状态开始。

---

## 6. 设计不变量与注意事项

### 6.1 核心不变量

1. **配置入口只认 `production_lines`**
   - `modbus_simulator_core.py` 中的 `load_config()` 明确读取 `data.get('production_lines', {})`。
   - JSON 配置文件的顶层必须包含 `production_lines` 键。

2. **只有 `enabled=true` 的产线会启动**
   - `load_config()` 和 `load_config_from_dict()` 都过滤了 `if line.enabled`。
   - 禁用产线不会被创建为 TCP server。

3. **寄存器运行状态 key 格式为 `{line.name}.{reg.name}`**
   - 同一产线内寄存器名称重复会互相覆盖状态，这是由设计决定的。
   - 因此产线内寄存器名称应保持唯一。

4. **`address=40000` 必须被拒绝**
   - 该地址映射到 pymodbus 地址 `-1`，在验证层直接抛出 `ValueError`。

5. **`auto_disabled` 不持久化**
   - `ProductionLine.to_dict()` 不输出该字段，确保运行时的自动禁用不会污染配置文件。

### 6.2 使用注意事项

- **不要在构造后绕过校验修改字段**：直接修改 `address` 等字段不会触发 `__post_init__` 重新校验。
- **字符串类型必须设置 `length`**：`STRING` 类型默认 `length=1`，如果未显式设置可能会不符合预期。
- **中文/英文兼容性**：`from_dict()` 对未知类型做回退处理，但这可能导致配置中的拼写错误被静默忽略，建议配置文件中始终使用中文显示名。
- **产线名称唯一**：`production_lines` 字典以产线名为 key，同名产线会互相覆盖。

---

## 7. 典型使用示例

### 7.1 创建寄存器配置

```python
from models import RegisterConfig, DataType, UpdateMode

reg = RegisterConfig(
    name="温度",
    address=43001,
    data_type=DataType.FLOAT32,
    min_value=0.0,
    max_value=100.0,
    initial_value="25.0",
    update_mode=UpdateMode.RANDOM,
    refresh_rate=1.0,
)
print(reg.get_pymodbus_address())  # 输出: 3000
```

### 7.2 从字典反序列化

```python
data = {
    "name": "压力",
    "address": 40001,
    "data_type": "32位浮点数",
    "min_value": 0,
    "max_value": 10,
    "initial_value": "1.5",
}
reg = RegisterConfig.from_dict(data)
```

### 7.3 创建产线配置

```python
from models import ProductionLine

line = ProductionLine(
    name="CP5_1#",
    ip="127.0.0.1",
    port=1502,
    slave_id=1,
    enabled=True,
    refresh_rate=1.0,
    registers=[reg],
)
```

### 7.4 序列化到 JSON

```python
import json

config = {
    "production_lines": {
        line.name: line.to_dict()
    }
}
print(json.dumps(config, ensure_ascii=False, indent=2))
```

---

## 8. 与其他模块的关系

```text
models.py
    ├─ modbus_simulator_core.py
    │     ├─ 导入 DataType, UpdateMode, RegisterConfig, ProductionLine
    │     └─ 用于配置加载、寄存器初始化、地址映射
    ├─ Modbus_Simulator.py
    │     ├─ 导入所有模型
    │     └─ 用于 GUI 配置编辑、表格显示、保存/加载
    └─ test_core.py / performance_test.py
          ├─ 导入所有模型
          └─ 用于验证模型行为和性能测试
```

---

## 9. 变更历史提示

代码注释中提到的 `Fix 8`、`Fix 12`、`Fix 13` 等通常对应历史上的 bug 修复和功能增强：

- **Fix 8**：加强模型校验（必填字段、地址非法值、范围校验等）。
- **Fix 12/13**：增加英文 `data_type` 和 `update_mode` 兼容性，以及完整的 roundtrip 测试。

这些修复共同确保了 `models.py` 在配置解析阶段的健壮性和可维护性。
