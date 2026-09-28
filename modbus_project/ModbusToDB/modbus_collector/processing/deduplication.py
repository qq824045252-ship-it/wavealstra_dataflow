import time
import threading
from collections import deque, OrderedDict

# 默认最大设备缓存数量
DEFAULT_MAX_DEVICES = 1000
# 默认每个设备最大寄存器缓存数量
DEFAULT_MAX_REGISTERS_PER_DEVICE = 500

class DeduplicationManager:
    """数据去重管理器，负责管理和应用去重逻辑（支持内存限制）
    
    解决的问题：
    1. 设备缓存无限增长导致内存溢出
    2. 使用 LRU 策略自动淘汰不活跃的缓存
    3. 线程安全的缓存访问
    """
    
    def __init__(self, monitor=None, global_dedup_manager=None,
                 max_devices=DEFAULT_MAX_DEVICES,
                 max_registers_per_device=DEFAULT_MAX_REGISTERS_PER_DEVICE):
        self.monitor = monitor
        self.global_dedup_manager = global_dedup_manager
        self.device_caches = OrderedDict()  # 使用 OrderedDict 实现 LRU
        self._lock = threading.RLock()  # 线程安全锁
        
        # 内存限制配置
        self.max_devices = max_devices
        self.max_registers_per_device = max_registers_per_device
        
        self.metrics = {
            'total_skipped': 0,
            'total_stored': 0,
            'skip_rate': 0.0,
            'cache_size': 0,
            'cache_evictions': 0  # 缓存淘汰计数
        }
        
    def get_register_cache(self, device_key, address):
        """获取指定设备的寄存器缓存（线程安全，支持 LRU）"""
        with self._lock:
            # 检查是否需要淘汰设备缓存
            if device_key not in self.device_caches and len(self.device_caches) >= self.max_devices:
                # ✅ 修复：淘汰前记录警告日志，帮助排查问题
                oldest_device = next(iter(self.device_caches))
                evicted_cache = self.device_caches[oldest_device]
                evicted_count = len(evicted_cache)
                
                # 删除前记录设备状态摘要（用于调试）
                reg_addrs = list(evicted_cache.keys())[:5]  # 只记录前5个寄存器地址
                
                del self.device_caches[oldest_device]
                self.metrics['cache_evictions'] += 1
                
                # ⚠️ 警告：设备缓存被淘汰，去重历史将丢失
                print(f"[⚠️ 警告] 去重缓存 LRU 淘汰设备: {oldest_device} ({evicted_count}个寄存器)")
                print(f"[⚠️ 警告]   该设备去重历史已丢失，重启后可能产生重复数据!")
                print(f"[⚠️ 警告]   建议: 增加 max_devices 限制或检查设备数量配置")
                print(f"[⚠️ 警告]   被移除的寄存器示例: {reg_addrs}")
            
            if device_key not in self.device_caches:
                self.device_caches[device_key] = OrderedDict()
            else:
                # 移动到末尾（最近使用）
                self.device_caches.move_to_end(device_key)
            
            device_cache = self.device_caches[device_key]
            
            # 检查是否需要淘汰寄存器缓存
            if address not in device_cache and len(device_cache) >= self.max_registers_per_device:
                # 淘汰最久未使用的寄存器
                oldest_register = next(iter(device_cache))
                del device_cache[oldest_register]
                self.metrics['cache_evictions'] += 1
                print(f"[去重缓存] LRU 淘汰寄存器: {device_key}/{oldest_register}")
            
            if address not in device_cache:
                device_cache[address] = RegisterCache()
            else:
                # 移动到末尾（最近使用）
                device_cache.move_to_end(address)
            
            return device_cache[address]

    def restore_register_state(self, device_key, address, value):
        """从预热读取结果恢复寄存器去重缓存，防止重启后首次采集写入重复数据（线程安全）

        Args:
            device_key: (ip, port) 设备标识
            address: 寄存器地址
            value: 寄存器原始值
        """
        with self._lock:
            cache = self.get_register_cache(device_key, address)
            cache.first_value_stored = True
            cache.last_value = value
            cache.last_stored_value = value
            cache.last_stored_time = time.time()
    
    def should_store_value(self, device_key, address, current_value, deduplication_config, reg_config,
                          global_dedup_config=None, register_values=None):
        """
        判断是否应该存储当前值（线程安全）
        
        返回: (should_store, reason)
        """
        # 如果有全局去重配置，首先检查全局去重
        if global_dedup_config and global_dedup_config.get('enabled', False):
            if self.global_dedup_manager:
                # 检查是否需要存储第一组数据
                first_store, reason = self.global_dedup_manager.check_first_store(device_key, global_dedup_config)
                if first_store:
                    return True, reason
            
            # 检查全局条件
            if register_values and self.global_dedup_manager:
                global_should_store, reason = self.global_dedup_manager.evaluate_conditions(
                    device_key, register_values, global_dedup_config)
                if not global_should_store:
                    return False, f"全局条件不满足: {reason}"
        
        # 如果全局去重未启用，或者全局条件满足，检查单个寄存器的去重
        if not deduplication_config.get('enabled', False):
            return True, "去重未启用"
        
        with self._lock:
            cache = self.get_register_cache(device_key, address)
            should_store, reason = cache.check_and_update(current_value, deduplication_config, reg_config)
            
            # 更新统计信息
            if should_store:
                self.metrics['total_stored'] += 1
            else:
                self.metrics['total_skipped'] += 1
            
            # 计算缓存大小
            self.metrics['cache_size'] = sum(
                len(cache) for device_cache in self.device_caches.values() for cache in device_cache.values()
            )
            
            total = self.metrics['total_skipped'] + self.metrics['total_stored']
            if total > 0:
                self.metrics['skip_rate'] = self.metrics['total_skipped'] / total
            
            return should_store, reason
    
    def get_metrics(self):
        """获取去重统计信息（线程安全）"""
        with self._lock:
            # 重新计算缓存大小
            self.metrics['cache_size'] = sum(
                len(cache)
                for device_cache in self.device_caches.values()
                for cache in device_cache.values()
            )
            
            total = self.metrics['total_skipped'] + self.metrics['total_stored']
            if total > 0:
                self.metrics['skip_rate'] = self.metrics['total_skipped'] / total
            
            return {
                'skip_rate': self.metrics['skip_rate'],
                'total_skipped': self.metrics['total_skipped'],
                'total_stored': self.metrics['total_stored'],
                'cache_size': self.metrics['cache_size'],
                'cache_evictions': self.metrics['cache_evictions']
            }
    
    def clear_cache(self, device_key=None, address=None):
        """清除缓存"""
        if device_key is None:
            self.device_caches.clear()
            print("已清除所有设备缓存")
        elif address is None:
            if device_key in self.device_caches:
                self.device_caches[device_key].clear()
                print(f"已清除设备 {device_key} 的缓存")
        else:
            if device_key in self.device_caches and address in self.device_caches[device_key]:
                del self.device_caches[device_key][address]
                print(f"已清除设备 {device_key} 寄存器 {address} 的缓存")


class RegisterCache:
    """单个寄存器的缓存管理器"""
    
    def __init__(self):
        self.last_value = None
        self.last_stored_value = None
        self.last_stored_time = 0
        self.value_history = deque(maxlen=100)  # 历史值缓存，用于相对阈值计算
        self.first_value_stored = False
        
    def __len__(self):
        return len(self.value_history)
    
    def check_and_update(self, current_value, deduplication_config, reg_config):
        """
        检查并更新缓存，返回是否应该存储
        
        返回: (should_store, reason)
        """
        current_time = time.time()
        data_type = reg_config.get('type', 'UINT16').upper()
        
        # 特殊处理：总是存储第一个值
        if not self.first_value_stored and deduplication_config.get('special', {}).get('store_first', True):
            self._update_cache(current_value, current_time)
            self.first_value_stored = True
            return True, "存储第一个值"
        
        # 检查最小时间间隔
        min_interval = deduplication_config.get('time_interval', {}).get('min_interval', 0)
        time_enabled = deduplication_config.get('time_interval', {}).get('enabled', False)
        
        if time_enabled and min_interval > 0:
            time_since_last = current_time - self.last_stored_time
            if time_since_last < min_interval:
                return False, f"时间间隔不足: {time_since_last:.1f}s < {min_interval}s"
        
        # 检查最大时间间隔（强制存储）
        max_interval = deduplication_config.get('time_interval', {}).get('max_interval', 0)
        if time_enabled and max_interval > 0:
            time_since_last = current_time - self.last_stored_time
            if time_since_last >= max_interval:
                self._update_cache(current_value, current_time)
                return True, f"强制存储: {time_since_last:.1f}s >= {max_interval}s"
        
        # 检查是否忽略零值变化
        special_config = deduplication_config.get('special', {})
        if (special_config.get('ignore_zero', False) and 
            self._is_zero(current_value) and self._is_zero(self.last_stored_value)):
            return False, "忽略零值变化"
        
        # 根据模式判断是否应该存储
        mode = deduplication_config.get('mode', 'always')
        
        if mode == 'always':
            self._update_cache(current_value, current_time)
            return True, "总是存储模式"
        
        elif mode == 'change_only':
            # 检查值是否变化
            should_store = self._has_value_changed(current_value, data_type)
            if should_store:
                self._update_cache(current_value, current_time)
                return True, "值发生变化"
            else:
                return False, "值未发生变化"
        
        elif mode == 'threshold':
            # 阈值模式，仅对数值类型有效
            if data_type in ['INT16', 'INT32', 'UINT16', 'UINT32', 'FLOAT32', 'FLOAT64']:
                should_store = self._exceeds_threshold(current_value, deduplication_config.get('threshold', {}))
                if should_store:
                    self._update_cache(current_value, current_time)
                    return True, "超过阈值"
                else:
                    return False, "未超过阈值"
            else:
                # 非数值类型回退到变化存储
                should_store = self._has_value_changed(current_value, data_type)
                if should_store:
                    self._update_cache(current_value, current_time)
                    return True, "值发生变化（阈值模式回退）"
                else:
                    return False, "值未发生变化（阈值模式回退）"
        
        # 默认存储
        self._update_cache(current_value, current_time)
        return True, "默认存储"
    
    def _update_cache(self, value, timestamp):
        """更新缓存"""
        self.last_value = value
        self.last_stored_value = value
        self.last_stored_time = timestamp
        self.value_history.append((value, timestamp))
    
    def _is_zero(self, value):
        """判断值是否为零"""
        if value is None:
            return False
        if isinstance(value, (int, float)):
            return value == 0
        if isinstance(value, str):
            return value == '0' or value.lower() in ['false', 'off', '停止', '关闭']
        if isinstance(value, bool):
            return not value
        return False
    
    def _has_value_changed(self, current_value, data_type):
        """检查值是否发生变化"""
        if self.last_stored_value is None:
            return True
        
        try:
            if data_type == 'BOOL':
                return bool(current_value) != bool(self.last_stored_value)
            elif data_type in ['STRING', 'RAW_BYTES']:
                return str(current_value) != str(self.last_stored_value)
            else:  # 数值类型
                # 对于数值类型，使用浮点数比较以处理精度问题
                try:
                    return float(current_value) != float(self.last_stored_value)
                except (ValueError, TypeError):
                    return str(current_value) != str(self.last_stored_value)
        except (ValueError, TypeError):
            # 如果转换失败，使用字符串比较
            return str(current_value) != str(self.last_stored_value)
    
    def _exceeds_threshold(self, current_value, threshold_config):
        """检查是否超过阈值"""
        if self.last_stored_value is None:
            return True
        
        try:
            current_val = float(current_value)
            last_val = float(self.last_stored_value)
            
            # 如果上次存储的值是0且当前值也是0，则不存储
            if last_val == 0 and current_val == 0:
                return False
            
            diff = abs(current_val - last_val)
            
            threshold_type = threshold_config.get('type', 'absolute')
            threshold_value = threshold_config.get('value', 0.1)
            
            if threshold_type == 'absolute':
                return diff >= threshold_value
            else:  # relative
                if last_val != 0:
                    rel_change = diff / abs(last_val)
                    threshold_percent = threshold_value / 100.0
                    return rel_change >= threshold_percent
                else:
                    # 上次值为0，只要当前值非0就存储
                    return current_val != 0
        except Exception as e:
            print(f"阈值计算错误: {e}")
            # 如果无法计算阈值，则存储
            return True
