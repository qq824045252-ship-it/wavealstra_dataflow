import time
from collections import defaultdict

class GlobalDeduplicationManager:
    """全局去重管理器，支持多条件和组合逻辑"""
    
    def __init__(self, monitor=None):
        self.monitor = monitor
        self.device_states = {}  # {(ip, port): DeviceDeduplicationState}
        self.metrics = {
            'global_skip_count': 0,
            'global_store_count': 0,
            'device_count': 0,
            'global_skip_rate': 0.0,
            'condition_hits': defaultdict(int)
        }
        
    def get_device_state(self, device_key):
        """获取设备状态"""
        if device_key not in self.device_states:
            self.device_states[device_key] = DeviceDeduplicationState()
            self.metrics['device_count'] = len(self.device_states)
        return self.device_states[device_key]

    def restore_device_state(self, device_key, register_values):
        """从预热读取结果恢复去重状态，防止重启后首次采集写入重复数据

        Args:
            device_key: (ip, port) 设备标识
            register_values: {address: value} 寄存器原始值字典
        """
        state = self.get_device_state(device_key)
        state.first_stored = True
        state.last_stored_time = time.time()
        for addr, value in register_values.items():
            state.update_last_read_value(addr, value)
            state.update_stored_value(addr, value)
    
    def check_first_store(self, device_key, global_dedup_config):
        """检查是否需要存储第一组数据"""
        if not global_dedup_config:
            return False, ""
            
        storage_config = global_dedup_config.get('storage', {})
        if storage_config.get('store_first', True):
            device_state = self.get_device_state(device_key)
            if not device_state.first_stored:
                device_state.first_stored = True
                return True, "存储第一组数据"
        return False, ""
    
    def check_error_store(self, device_key, global_dedup_config):
        """检查错误时是否需要存储"""
        if not global_dedup_config:
            return False, ""
            
        storage_config = global_dedup_config.get('storage', {})
        if storage_config.get('store_on_error', True):
            return True, "错误时存储"
        return False, ""
    
    def evaluate_conditions(self, device_key, register_values, global_dedup_config):
        """
        评估全局去重条件
        
        参数:
            device_key: (ip, port)
            register_values: {address: value} 当前采集的所有寄存器值
            global_dedup_config: 全局去重配置
        
        返回: (should_store, reason)
        """
        if not global_dedup_config or not global_dedup_config.get('enabled', False):
            return True, "全局去重未启用"
        
        device_state = self.get_device_state(device_key)
        conditions = global_dedup_config.get('conditions', [])
        logic = global_dedup_config.get('logic', 'and')
        
        if not conditions:
            return True, "无条件配置"

        # 评估每个条件（在更新之前）
        condition_results = []
        for i, condition in enumerate(conditions):
            addr = condition.get('register')
            if addr in register_values:
                # 获取当前值和上次值
                current_value = register_values[addr]
                last_read_value = device_state.get_last_read_value(addr)

                # 评估条件
                condition_result = self.evaluate_single_condition(condition, current_value, last_read_value)
                condition_results.append(condition_result)

                # 更新统计
                if condition_result:
                    self.metrics['condition_hits'][addr] += 1

                # 更新读取值（在评估后）
                device_state.update_last_read_value(addr, current_value)

        # 应用组合逻辑
        should_store = False
        if logic == 'and':
            should_store = all(condition_results)
            reason = "AND逻辑" + ("满足" if should_store else "不满足")
        else:  # or
            should_store = any(condition_results)
            reason = "OR逻辑" + ("满足" if should_store else "不满足")

        # 检查强制存储间隔
        if not should_store:
            storage_config = global_dedup_config.get('storage', {})
            max_interval = storage_config.get('max_interval', 0)
            if max_interval > 0:
                current_time = time.time()
                time_since_last = current_time - device_state.last_stored_time
                if time_since_last >= max_interval:
                    should_store = True
                    reason = f"强制存储间隔: {time_since_last:.1f}s >= {max_interval}s"

        # 如果满足条件，更新存储时间
        if should_store:
            self.metrics['global_store_count'] += 1
            device_state.last_stored_time = time.time()
            # 更新存储时的值（只有存储时才更新）
            for condition in conditions:
                addr = condition.get('register')
                if addr in register_values:
                    device_state.update_stored_value(addr, register_values[addr])
        else:
            self.metrics['global_skip_count'] += 1

        # 更新跳过率
        total = self.metrics['global_skip_count'] + self.metrics['global_store_count']
        if total > 0:
            self.metrics['global_skip_rate'] = self.metrics['global_skip_count'] / total

        return should_store, reason
    
    def evaluate_single_condition(self, condition, current_value, last_read_value):
        """评估单个条件"""
        condition_type = condition.get('type', 'change')
        condition_value = condition.get('value')

        # 评估条件
        if condition_type == 'change':
            # 变化时触发 - 对比这次读取的值和上次读取的值
            result = self._check_value_changed(current_value, last_read_value)
        elif condition_type == 'equal':
            result = self._check_equal(current_value, condition_value)
        elif condition_type == 'not_equal':
            result = self._check_not_equal(current_value, condition_value)
        elif condition_type == 'greater':
            result = self._check_greater(current_value, condition_value)
        elif condition_type == 'less':
            result = self._check_less(current_value, condition_value)
        elif condition_type == 'greater_equal':
            result = self._check_greater_equal(current_value, condition_value)
        elif condition_type == 'less_equal':
            result = self._check_less_equal(current_value, condition_value)
        else:
            # 未知条件类型，默认为True
            result = True
        
        return result
    
    def _check_value_changed(self, current_value, last_read_value):
        """检查值是否发生变化"""
        if last_read_value is None:
            return True  # 第一次读取，视为变化
        return current_value != last_read_value
    
    def _check_equal(self, current_value, target_value):
        """检查是否等于目标值"""
        if target_value is None:
            return False
        try:
            return float(current_value) == float(target_value)
        except (ValueError, TypeError):
            return str(current_value) == str(target_value)
    
    def _check_not_equal(self, current_value, target_value):
        """检查是否不等于目标值"""
        if target_value is None:
            return True
        try:
            return float(current_value) != float(target_value)
        except (ValueError, TypeError):
            return str(current_value) != str(target_value)
    
    def _check_greater(self, current_value, target_value):
        """检查是否大于目标值"""
        if target_value is None:
            return False
        try:
            return float(current_value) > float(target_value)
        except (ValueError, TypeError):
            return False
    
    def _check_less(self, current_value, target_value):
        """检查是否小于目标值"""
        if target_value is None:
            return False
        try:
            return float(current_value) < float(target_value)
        except (ValueError, TypeError):
            return False
    
    def _check_greater_equal(self, current_value, target_value):
        """检查是否大于等于目标值"""
        if target_value is None:
            return False
        try:
            return float(current_value) >= float(target_value)
        except (ValueError, TypeError):
            return False
    
    def _check_less_equal(self, current_value, target_value):
        """检查是否小于等于目标值"""
        if target_value is None:
            return False
        try:
            return float(current_value) <= float(target_value)
        except (ValueError, TypeError):
            return False
    
    def get_metrics(self):
        """获取全局去重统计信息"""
        total = self.metrics['global_skip_count'] + self.metrics['global_store_count']
        if total > 0:
            self.metrics['global_skip_rate'] = self.metrics['global_skip_count'] / total
        
        return {
            'global_skip_rate': self.metrics['global_skip_rate'],
            'global_skip_count': self.metrics['global_skip_count'],
            'global_store_count': self.metrics['global_store_count'],
            'device_count': self.metrics['device_count'],
            'condition_hits': dict(self.metrics['condition_hits'])
        }


class DeviceDeduplicationState:
    """设备级别的全局去重状态"""
    
    def __init__(self):
        self.last_read_values = {}   # {address: 上次读取的值}
        self.last_stored_values = {} # {address: 上次存储的值}
        self.last_stored_time = 0
        self.first_stored = False
    
    def get_last_read_value(self, address):
        """获取上次读取的值"""
        return self.last_read_values.get(address)
    
    def get_last_stored_value(self, address):
        """获取上次存储的值"""
        return self.last_stored_values.get(address)
    
    def update_last_read_value(self, address, value):
        """更新上次读取的值（每次读取都更新）"""
        self.last_read_values[address] = value
    
    def update_stored_value(self, address, value):
        """更新存储时的值（只有存储时才更新）"""
        self.last_stored_values[address] = value
