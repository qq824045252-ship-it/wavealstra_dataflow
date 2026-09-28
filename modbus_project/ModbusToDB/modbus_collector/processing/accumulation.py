"""累加处理模块"""

import time
from collections import defaultdict


class AccumulationManager:
    """累加管理器

    管理所有寄存器的累加状态和计算
    """

    def __init__(self):
        # 存储每个设备的累加状态
        # 结构: {device_id: {reg_address: {"value": current_accumulated_value, "last_value": last_raw_value, "last_reset_time": timestamp, "last_batch_number": batch_no}}}
        self.accumulation_states = defaultdict(lambda: defaultdict(dict))
        # 存储外部设备寄存器的值，用于跨设备重置检查
        # 结构: {(device_id, register_address): last_value}
        self.external_register_values = {}
        # 存储外部设备批号的值，用于跨设备批号比较
        # 结构: {device_id: last_batch_number}
        self.external_batch_values = {}
    
    def process_accumulation(self, device_id, register_address, current_value, accumulation_config, timestamp=None, batch_number=None):
        """处理累加计算

        Args:
            device_id: 设备ID
            register_address: 寄存器地址
            current_value: 当前值
            accumulation_config: 累加配置
            timestamp: 当前时间戳（毫秒）
            batch_number: 当前批号

        Returns:
            累加后的值
        """
        if not accumulation_config or not accumulation_config.get("enabled", False):
            return None

        if timestamp is None:
            timestamp = int(time.time() * 1000)

        # 获取累加状态
        state = self.accumulation_states[device_id][register_address]

        # 初始化状态
        if not state:
            initial_value = accumulation_config.get("initial_value", 0)
            state["value"] = float(initial_value)
            state["last_value"] = None
            state["last_reset_time"] = timestamp
            state["last_batch_number"] = batch_number

        # 检查批号是否变化，如果变化则重置累加器（内部批号字段重置）
        reset_config = accumulation_config.get("reset", {})
        if reset_config and reset_config.get("enabled", False):
            reset_type = reset_config.get("type", "")

            # 内部批号字段重置：基于当前设备的批号变化
            if reset_type == "internal_batch_field":
                if batch_number is not None and state.get("last_batch_number") != batch_number:
                    initial_value = accumulation_config.get("initial_value", 0)
                    state["value"] = float(initial_value)
                    state["last_value"] = None
                    state["last_reset_time"] = timestamp
                    old_batch = state.get("last_batch_number")
                    state["last_batch_number"] = batch_number
            # 兼容旧的批号重置逻辑（如果没有配置重置类型，或者配置了其他类型，仍然检查批号变化）
            elif batch_number is not None and state.get("last_batch_number") != batch_number:
                initial_value = accumulation_config.get("initial_value", 0)
                state["value"] = float(initial_value)
                state["last_value"] = None
                state["last_reset_time"] = timestamp
                state["last_batch_number"] = batch_number

        # 获取配置
        mode = accumulation_config.get("mode", "continuous")
        factor = float(accumulation_config.get("factor", 1.0))
        source_address = accumulation_config.get("source_address", register_address)

        # 检查是否需要重置（其他类型的重置）
        if self._should_reset(state, accumulation_config, current_value, timestamp):
            initial_value = accumulation_config.get("initial_value", 0)
            state["value"] = float(initial_value)
            state["last_value"] = None
            state["last_reset_time"] = timestamp

        # 计算累加值
        try:
            current_float = float(current_value) if current_value is not None else 0.0
        except (ValueError, TypeError):
            current_float = 0.0

        # 根据模式计算
        if mode == "continuous":
            # 连续累加：每次都累加当前值
            increment = current_float * factor
            state["value"] += increment

        elif mode == "on_change":
            # 变化时累加：只有值变化时才累加
            if state["last_value"] is None or state["last_value"] != current_float:
                increment = current_float * factor
                state["value"] += increment

        elif mode == "incremental":
            # 增量累加：只累加增量部分（当前值 - 上次值）
            if state["last_value"] is not None:
                delta = current_float - state["last_value"]
                if delta > 0:  # 只累加正增量
                    increment = delta * factor
                    state["value"] += increment
                elif delta < 0:
                    # 如果出现负增量，可能是设备重置或溢出，不累加
                    print(f"检测到负增量，跳过累加: device={device_id}, address={register_address}, delta={delta}")
            else:
                # 第一次采集，直接使用当前值
                increment = current_float * factor
                state["value"] += increment

        # 更新上次值
        state["last_value"] = current_float

        # 保留3位小数
        return round(state["value"], 3)
    
    def _should_reset(self, state, config, current_value, timestamp):
        """判断是否需要重置累加器
        
        Args:
            state: 当前累加状态
            config: 累加配置
            current_value: 当前值
            timestamp: 当前时间戳
            
        Returns:
            bool: 是否需要重置
        """
        reset_config = config.get("reset", {})
        if not reset_config or not reset_config.get("enabled", False):
            return False
        
        reset_type = reset_config.get("type", "threshold")
        
        if reset_type == "threshold":
            # 阈值重置
            threshold = reset_config.get("threshold")
            if threshold is not None and state.get("value", 0) >= float(threshold):
                return True
        
        elif reset_type == "interval":
            # 时间间隔重置
            interval = reset_config.get("interval", 3600)  # 默认1小时
            last_reset = state.get("last_reset_time", 0)
            if timestamp - last_reset >= interval * 1000:  # 转换为毫秒
                return True
        
        elif reset_type == "register":
            # 基于另一个寄存器的条件重置
            # 这个需要在外部传入寄存器的值，暂时不在这里实现
            # 可以在主程序中检查并手动调用 reset_accumulator
            pass
        
        return False
    
    def reset_accumulator(self, device_id, register_address, initial_value=0):
        """手动重置累加器
        
        Args:
            device_id: 设备ID
            register_address: 寄存器地址
            initial_value: 重置后的初始值
        """
        state = self.accumulation_states[device_id][register_address]
        state["value"] = float(initial_value)
        state["last_value"] = None
        state["last_reset_time"] = int(time.time() * 1000)
        print(f"手动重置累加器: device={device_id}, address={register_address}, 初始值={initial_value}")
    
    def get_accumulation_value(self, device_id, register_address):
        """获取当前累加值
        
        Args:
            device_id: 设备ID
            register_address: 寄存器地址
            
        Returns:
            当前累加值，如果不存在返回None
        """
        state = self.accumulation_states.get(device_id, {}).get(register_address, {})
        return state.get("value")
    
    def check_register_reset_condition(self, device_id, register_address, reset_register_address,
                                       reset_register_value, condition):
        """检查基于寄存器的重置条件

        Args:
            device_id: 设备ID
            register_address: 要重置的累加器的寄存器地址
            reset_register_address: 触发重置的寄存器地址
            reset_register_value: 触发重置的寄存器当前值
            condition: 重置条件 ("equal_1", "greater_0", "change_true")

        Returns:
            bool: 是否应该重置
        """
        state = self.accumulation_states[device_id].get(register_address, {})
        last_reset_value = state.get("last_reset_register_value")

        should_reset = False

        if condition == "equal_1":
            should_reset = (reset_register_value == 1)
        elif condition == "greater_0":
            should_reset = (reset_register_value > 0)
        elif condition == "change_true":
            # 检测从False/0变为True/1
            if last_reset_value is not None:
                should_reset = (last_reset_value == 0 and reset_register_value == 1)
            else:
                should_reset = (reset_register_value == 1)

        # 更新上次重置寄存器的值
        state["last_reset_register_value"] = reset_register_value

        return should_reset

    def update_external_register_value(self, device_id, register_address, value):
        """更新外部设备寄存器的值，用于跨设备重置检查

        Args:
            device_id: 外部设备ID (格式: "ip_port")
            register_address: 寄存器地址
            value: 寄存器当前值
        """
        key = (device_id, register_address)
        self.external_register_values[key] = value

    def update_external_batch_value(self, device_id, batch_number):
        """更新外部设备的批号值，用于跨设备批号比较

        Args:
            device_id: 外部设备ID (格式: "ip_port")
            batch_number: 批号值
        """
        if batch_number is not None:
            self.external_batch_values[device_id] = batch_number

    def check_external_device_reset_condition(self, target_device_id, target_register_address,
                                             external_device_ip, external_device_port,
                                             external_register_address, condition):
        """检查基于外部设备寄存器的重置条件

        Args:
            target_device_id: 目标设备ID（需要重置累加器的设备）
            target_register_address: 目标寄存器地址（需要重置的累加器）
            external_device_ip: 外部设备IP
            external_device_port: 外部设备端口
            external_register_address: 外部设备寄存器地址
            condition: 重置条件 ("equal_1", "greater_0", "change_true")

        Returns:
            bool: 是否应该重置
        """
        # 构建外部设备ID
        external_device_id = f"{external_device_ip}_{external_device_port}"
        key = (external_device_id, external_register_address)

        # 获取外部寄存器的当前值
        current_value = self.external_register_values.get(key)

        if current_value is None:
            # 外部寄存器还没有值，不重置
            return False

        # 获取目标累加器的状态
        state = self.accumulation_states[target_device_id].get(target_register_address, {})
        last_reset_key = f"last_external_reset_{external_device_id}_{external_register_address}"
        last_reset_value = state.get(last_reset_key)

        should_reset = False

        if condition == "equal_1":
            should_reset = (current_value == 1)
        elif condition == "greater_0":
            should_reset = (current_value > 0)
        elif condition == "change_true":
            # 检测从False/0变为True/1
            if last_reset_value is not None:
                should_reset = (last_reset_value == 0 and current_value == 1)
            else:
                should_reset = (current_value == 1)

        # 更新上次外部寄存器的值
        state[last_reset_key] = current_value

        return should_reset

    def check_external_batch_field_reset_condition(self, target_device_id, target_register_address,
                                                   external_device_ip, external_device_port):
        """检查基于外部设备批号字段的重置条件

        Args:
            target_device_id: 目标设备ID（需要重置累加器的设备）
            target_register_address: 目标寄存器地址（需要重置的累加器）
            external_device_ip: 外部设备IP
            external_device_port: 外部设备端口

        Returns:
            bool: 是否应该重置
        """
        # 构建外部设备ID
        external_device_id = f"{external_device_ip}_{external_device_port}"

        # 获取外部设备的当前批号
        external_batch = self.external_batch_values.get(external_device_id)

        if external_batch is None:
            # 外部设备还没有批号数据，不重置
            return False

        # 获取目标累加器的状态
        state = self.accumulation_states[target_device_id].get(target_register_address, {})
        last_external_batch_key = "last_external_batch_field"
        last_external_batch = state.get(last_external_batch_key)

        # 检查批号是否变化（只有在有上次批号记录且不同时才重置）
        should_reset = (last_external_batch is not None and last_external_batch != external_batch)

        # 更新上次外部批号的值
        state[last_external_batch_key] = external_batch

        if should_reset:
            print(f"外部批号字段变化触发重置: 目标设备={target_device_id}, 目标地址={target_register_address}, "
                  f"外部设备={external_device_id}, 旧批号={last_external_batch}, 新批号={external_batch}")

        return should_reset

    def get_all_device_states(self):
        """获取所有设备的累加状态（用于监控和调试）"""
        return dict(self.accumulation_states)
