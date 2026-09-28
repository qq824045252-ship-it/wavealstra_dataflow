"""设备数据合并模块

将多个设备的数据在内存中合并为一个虚拟设备的数据,
然后统一写入数据库,实现多设备共享同一个子表。
"""

from collections import defaultdict
import time


class DeviceDataMerger:
    """设备数据合并器"""

    def __init__(self):
        # 缓存每个设备的最新数据
        # {device_key: {ts: {reg_address: value}}}
        self.device_data_cache = defaultdict(dict)

        # 记录每个设备最后更新时间
        # {device_key: last_update_ts}
        self.device_last_update = {}

        # 设备配置映射
        # {device_key: device_config}
        self.device_configs = {}

    def register_device(self, device_key, device_config):
        """注册设备"""
        self.device_configs[device_key] = device_config
        print(f"DeviceDataMerger: 注册设备 {device_key}")

    def update_device_data(self, device_key, points):
        """更新设备数据缓存

        Args:
            device_key: 设备标识 (ip:port)
            points: 数据点列表,每个点包含完整的字段信息

        Returns:
            updated_count: 更新的数据点数量
        """
        if not points:
            return 0

        updated_count = 0
        current_time = time.time() * 1000  # 毫秒时间戳

        # 按时间戳分组存储完整的点数据
        for point in points:
            ts = point['ts']
            reg_addr = point['reg_address']

            # 缓存完整的数据点
            if ts not in self.device_data_cache[device_key]:
                self.device_data_cache[device_key][ts] = {}

            # 检查是否需要更新
            if reg_addr not in self.device_data_cache[device_key][ts]:
                self.device_data_cache[device_key][ts][reg_addr] = point
                updated_count += 1
            else:
                # 数据已存在,检查值是否变化
                old_point = self.device_data_cache[device_key][ts][reg_addr]
                if old_point.get('value') != point.get('value'):
                    self.device_data_cache[device_key][ts][reg_addr] = point
                    updated_count += 1

        self.device_last_update[device_key] = current_time
        return updated_count

    def get_merged_data(self, table_key, max_age_ms=5000):
        """
        获取合并后的设备数据

        Args:
            table_key: 表名键(如 'production' 或 (ip, port))
            max_age_ms: 最大数据年龄(毫秒),超过此时间的数据将被忽略

        Returns:
            merged_points: 合并后的数据点列表,每个点包含完整的数据结构
                          格式: [{'ts': timestamp, 'device_data': {device_key: {reg_addr: point, ...}}}, ...]
        """
        # 找出所有使用此table_key的设备
        related_devices = []
        for device_key, device_config in self.device_configs.items():
            custom_table_name = device_config.get('table_name', '').strip()

            if isinstance(table_key, str):
                # 自定义表名模式
                if custom_table_name == table_key:
                    related_devices.append(device_key)
            else:
                # IP:PORT模式
                ip, port = table_key
                if device_config.get('ip') == ip and device_config.get('port') == port:
                    related_devices.append(device_key)

        if not related_devices:
            return []

        print(f"DeviceDataMerger: 合并 {len(related_devices)} 个设备的数据 (table_key={table_key})")

        # 收集所有设备的时间戳
        all_timestamps = set()
        current_time = time.time() * 1000

        for device_key in related_devices:
            for ts in self.device_data_cache[device_key].keys():
                # 检查数据年龄
                if current_time - ts <= max_age_ms:
                    all_timestamps.add(ts)

        if not all_timestamps:
            print(f"DeviceDataMerger: 没有有效数据")
            return []

        # 按时间戳合并数据
        merged_points = []

        for ts in sorted(all_timestamps):
            # 收集所有设备在该时间戳的数据
            device_data_at_ts = {}
            for device_key in related_devices:
                if ts in self.device_data_cache[device_key]:
                    device_data_at_ts[device_key] = self.device_data_cache[device_key][ts]

            if device_data_at_ts:
                merged_point = {
                    'ts': ts,
                    'device_data': device_data_at_ts
                }
                merged_points.append(merged_point)

        print(f"DeviceDataMerger: 合并后生成 {len(merged_points)} 个数据点")
        return merged_points

    def clear_old_data(self, max_age_ms=30000):
        """清理过期数据"""
        current_time = time.time() * 1000
        total_expired = 0

        for device_key in list(self.device_data_cache.keys()):
            # 清理过期的数据点
            expired_timestamps = []
            for ts in self.device_data_cache[device_key].keys():
                if current_time - ts > max_age_ms:
                    expired_timestamps.append(ts)

            for ts in expired_timestamps:
                del self.device_data_cache[device_key][ts]

            total_expired += len(expired_timestamps)

            # 如果设备没有数据了,删除设备缓存
            if not self.device_data_cache[device_key]:
                del self.device_data_cache[device_key]
                if device_key in self.device_last_update:
                    del self.device_last_update[device_key]

        if total_expired > 0:
            print(f"DeviceDataMerger: 清理了 {total_expired} 个过期数据点")

    def get_metrics(self):
        """获取合并器统计信息"""
        total_cached_points = sum(
            len(data)
            for data in self.device_data_cache.values()
        )

        return {
            'cached_devices': len(self.device_data_cache),
            'total_cached_points': total_cached_points,
            'registered_devices': len(self.device_configs)
        }
