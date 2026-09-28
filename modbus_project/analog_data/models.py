# models.py — 共享数据模型
# 由 modbus_simulator_core.py 和 Modbus_Simulator.py 共同导入
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum


class DataType(Enum):
    INT16 = "16位整数"
    UINT16 = "16位无符号整数"
    INT32 = "32位整数"
    UINT32 = "32位无符号整数"
    FLOAT32 = "32位浮点数"
    BOOL = "布尔量"
    STRING = "字符串"


class UpdateMode(Enum):
    RANDOM = "随机"
    SEQUENTIAL = "顺序"
    SCENARIO = "场景"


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
    scenario_steps: Optional[List[str]] = None
    update_mode: UpdateMode = UpdateMode.RANDOM
    refresh_rate: Optional[float] = None  # None 表示使用产线全局刷新率

    def __post_init__(self):
        if self.string_options is None:
            self.string_options = []
        # Bug 1+2+10+11: 验证关键字段
        if not self.name or not str(self.name).strip():
            raise ValueError(f"RegisterConfig.name 不能为空")
        # address 范围校验：Modbus Holding Register 有效范围 0-49999
        # address=40000 映射到 -1 无效；address>49999 越界
        if not isinstance(self.address, int):
            raise TypeError(f"RegisterConfig.address 必须是整数，当前类型: {type(self.address).__name__}")
        if self.address < 0 or self.address > 65535:
            raise ValueError(f"RegisterConfig.address 超出 Modbus 有效范围 (0-65535): {self.address}")
        if self.address == 40000:
            raise ValueError(f"RegisterConfig.address=40000 会映射到 -1（无效地址），请使用 40001 或更大值")
        # Bug 2: 所有类型的 length 必须为正数
        if not isinstance(self.length, int) or self.length <= 0:
            raise ValueError(f"RegisterConfig.length 必须为正整数: {self.length}")
        # Bug 3: 根据数据类型校验 min/max 范围
        _TYPE_RANGES = {
            DataType.INT16: (-32768, 32767),
            DataType.UINT16: (0, 65535),
            DataType.INT32: (-2147483648, 2147483647),
            DataType.UINT32: (0, 4294967295),
        }
        if self.data_type in _TYPE_RANGES:
            lo, hi = _TYPE_RANGES[self.data_type]
            if self.min_value < lo or self.max_value > hi:
                raise ValueError(
                    f"{self.data_type.value} 的数值范围必须在 [{lo}, {hi}] 之间，"
                    f"当前 min_value={self.min_value}, max_value={self.max_value}"
                )
        if self.min_value > self.max_value:
            raise ValueError(f"min_value ({self.min_value}) > max_value ({self.max_value})")
        if self.refresh_rate is not None and self.refresh_rate <= 0:
            raise ValueError(f"refresh_rate 必须为正数: {self.refresh_rate}")
        # Bug 21: STRING + SEQUENTIAL 时 string_options 不能为空
        if self.data_type == DataType.STRING and self.update_mode == UpdateMode.SEQUENTIAL and not self.string_options:
            raise ValueError(f"STRING 类型且 update_mode=SEQUENTIAL 时，string_options 不能为空列表")
        # SCENARIO 模式校验
        if self.update_mode == UpdateMode.SCENARIO and not self.scenario_steps:
            raise ValueError(f"update_mode=SCENARIO 时，scenario_steps 不能为空列表")

    def get_pymodbus_address(self) -> int:
        if self.address >= 40000:
            return self.address - 40001
        return self.address

    def get_register_span(self) -> tuple[int, int]:
        """返回该寄存器占用的 Modbus 地址范围 (start, end)，包含两端。

        INT32/UINT32/FLOAT32 占 2 个寄存器，STRING 占 length 个寄存器，
        其余类型占 1 个寄存器。地址按配置中的绝对地址计算。
        """
        if self.data_type in (DataType.INT32, DataType.UINT32, DataType.FLOAT32):
            count = 2
        elif self.data_type == DataType.STRING:
            count = self.length
        else:
            count = 1
        return (self.address, self.address + count - 1)

    def get_pymodbus_span(self) -> tuple[int, int]:
        """返回该寄存器占用的 pymodbus 内部地址范围 (start, end)，包含两端。

        与 get_register_span() 类似，但转换为 pymodbus 内部地址（0-based）。
        """
        start, end = self.get_register_span()
        if start >= 40000:
            return (start - 40001, end - 40001)
        return (start, end)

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
            "scenario_steps": self.scenario_steps,
            "update_mode": self.update_mode.value,
            "refresh_rate": self.refresh_rate,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegisterConfig":
        # Bug 6-8: 防御性取值，缺失必填字段时给出清晰错误；数值字段做类型转换
        if not isinstance(data, dict):
            raise TypeError(f"RegisterConfig.from_dict: data 必须是字典，当前类型: {type(data).__name__}")
        if "name" not in data:
            raise KeyError("RegisterConfig.from_dict: 缺少必填字段 'name'")
        if "address" not in data:
            raise KeyError("RegisterConfig.from_dict: 缺少必填字段 'address'")

        # Bug 6: address 严格转 int
        try:
            address = int(data["address"])
        except (TypeError, ValueError) as e:
            raise ValueError(f"RegisterConfig.address 必须是整数: {data['address']!r}") from e

        # Bug 4: 未知数据类型不静默回退，抛出明确错误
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
            data_type = en_map.get(dt_str)
            if data_type is None:
                known = [dt.value for dt in DataType] + list(en_map.keys())
                raise ValueError(f"未知的数据类型: {dt_str!r}，支持的值: {known}")

        # Bug 5: 未知更新模式不静默回退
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
            update_mode = en_um_map.get(um_str)
            if update_mode is None:
                known = [um.value for um in UpdateMode] + list(en_um_map.keys())
                raise ValueError(f"未知的更新模式: {um_str!r}，支持的值: {known}")

        # Bug 7-8: 数值字段显式转换
        def _to_int(val, name, default):
            if val is None:
                return default
            try:
                return int(val)
            except (TypeError, ValueError) as e:
                raise ValueError(f"RegisterConfig.{name} 必须是整数: {val!r}") from e

        def _to_float(val, name, default):
            if val is None:
                return default
            if isinstance(val, str) and val.lower() in ("null", "none", ""):
                return default
            try:
                return float(val)
            except (TypeError, ValueError) as e:
                raise ValueError(f"RegisterConfig.{name} 必须是数字: {val!r}") from e

        length = _to_int(data.get("length"), "length", 1)
        min_value = _to_float(data.get("min_value"), "min_value", 0)
        max_value = _to_float(data.get("max_value"), "max_value", 100)
        refresh_rate_raw = data.get("refresh_rate")
        refresh_rate = None
        if refresh_rate_raw is not None:
            refresh_rate = _to_float(refresh_rate_raw, "refresh_rate", None)
            if refresh_rate is not None and refresh_rate <= 0:
                raise ValueError(f"RegisterConfig.refresh_rate 必须为正数: {refresh_rate_raw!r}")

        string_options = data.get("string_options", [])
        if string_options is None:
            string_options = []
        elif not isinstance(string_options, list):
            raise TypeError(f"RegisterConfig.string_options 必须是列表，当前类型: {type(string_options).__name__}")

        scenario_steps = data.get("scenario_steps", [])
        if scenario_steps is None:
            scenario_steps = []
        elif not isinstance(scenario_steps, list):
            raise TypeError(f"RegisterConfig.scenario_steps 必须是列表，当前类型: {type(scenario_steps).__name__}")

        return cls(
            name=data["name"],
            address=address,
            data_type=data_type,
            length=length,
            min_value=min_value,
            max_value=max_value,
            initial_value=data.get("initial_value", "0"),
            description=data.get("description", ""),
            string_options=string_options,
            scenario_steps=scenario_steps,
            update_mode=update_mode,
            refresh_rate=refresh_rate,
        )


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

    def __post_init__(self):
        if self.registers is None:
            self.registers = []
        # Bug 9: 验证关键字段
        if not self.name or not str(self.name).strip():
            raise ValueError(f"ProductionLine.name 不能为空")
        # Bug 9: ip 非空校验
        if not self.ip or not str(self.ip).strip():
            raise ValueError(f"ProductionLine.ip 不能为空")
        # Bug 12: port 必须是整数
        if not isinstance(self.port, int):
            raise TypeError(f"ProductionLine.port 必须是整数，当前类型: {type(self.port).__name__}")
        if not (1 <= self.port <= 65535):
            raise ValueError(f"端口号超出范围 (1-65535): {self.port}")
        if not (1 <= self.slave_id <= 247):
            raise ValueError(f"Modbus slave_id 超出范围 (1-247): {self.slave_id}")
        # Bug 15: refresh_rate 必须为正数且为数值
        if not isinstance(self.refresh_rate, (int, float)):
            raise TypeError(f"ProductionLine.refresh_rate 必须是数值，当前类型: {type(self.refresh_rate).__name__}")
        if self.refresh_rate <= 0:
            raise ValueError(f"refresh_rate 必须为正数: {self.refresh_rate}")
        # Bug 10+11: 同一产线寄存器重名/重叠检测 —— 不在构造时抛出异常
        #（生产配置文件存在重名/重叠，在 load_config 中以警告形式报告）
        self._duplicate_names: set = set()
        self._overlapping_pairs: list = []
        names = [reg.name for reg in self.registers]
        seen = set()
        for n in names:
            if n in seen:
                self._duplicate_names.add(n)
            seen.add(n)
        for i, reg1 in enumerate(self.registers):
            for reg2 in self.registers[i + 1:]:
                s1, e1 = reg1.get_pymodbus_span()
                s2, e2 = reg2.get_pymodbus_span()
                if not (e1 < s2 or e2 < s1):
                    self._overlapping_pairs.append((reg1.name, reg2.name, s1, e1, s2, e2))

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

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProductionLine":
        # Bug 12-14: 防御性取值 + 类型转换
        if not isinstance(data, dict):
            raise TypeError(f"ProductionLine.from_dict: data 必须是字典，当前类型: {type(data).__name__}")
        if "name" not in data:
            raise KeyError("ProductionLine.from_dict: 缺少必填字段 'name'")
        if "ip" not in data:
            raise KeyError("ProductionLine.from_dict: 缺少必填字段 'ip'")
        if "port" not in data:
            raise KeyError("ProductionLine.from_dict: 缺少必填字段 'port'")

        # Bug 12: port 严格转 int
        try:
            port = int(data["port"])
        except (TypeError, ValueError) as e:
            raise ValueError(f"ProductionLine.port 必须是整数: {data['port']!r}") from e

        # Bug 13: enabled 字段兼容字符串布尔值
        enabled = data.get("enabled", True)
        if isinstance(enabled, str):
            enabled = enabled.lower() in ("true", "1", "yes", "on")

        # Bug 15: refresh_rate 严格转 float
        refresh_rate_raw = data.get("refresh_rate", 1.0)
        try:
            refresh_rate = float(refresh_rate_raw)
        except (TypeError, ValueError) as e:
            raise ValueError(f"ProductionLine.refresh_rate 必须是数值: {refresh_rate_raw!r}") from e

        # Bug 14: registers 必须是列表
        registers_data = data.get("registers", [])
        if registers_data is None:
            registers_data = []
        elif not isinstance(registers_data, list):
            raise TypeError(f"ProductionLine.registers 必须是列表，当前类型: {type(registers_data).__name__}")
        registers = [
            RegisterConfig.from_dict(reg_data)
            for reg_data in registers_data
        ]
        return cls(
            name=data["name"],
            ip=data["ip"],
            port=port,
            slave_id=data.get("slave_id", 1),
            enabled=enabled,
            refresh_rate=refresh_rate,
            registers=registers,
        )