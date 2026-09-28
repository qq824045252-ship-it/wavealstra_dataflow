import socket
import platform
import time
import os
import threading

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

try:
    from prometheus_client import Gauge, Counter, REGISTRY
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    REGISTRY = None


def get_or_create_metric(metric_class, name, description, *args, **kwargs):
    """获取已存在的指标或创建新指标，避免重复注册"""
    if not PROMETHEUS_AVAILABLE:
        return None
    try:
        if name in REGISTRY._names_to_collectors:
            return REGISTRY._names_to_collectors[name]
    except Exception as e:
        print(f"System metrics registry lookup failed for {name}: {e}")
    try:
        return metric_class(name, description, *args, **kwargs)
    except Exception as e:
        print(f"System metrics metric creation failed for {name}: {e}")
        try:
            return REGISTRY._names_to_collectors[name]
        except Exception as lookup_error:
            print(f"System metrics fallback registry lookup failed for {name}: {lookup_error}")
            return None


class SystemMetricsCollector:
    """系统性能指标采集。

    设计要点（资源友好）：
    - CPU 使用非阻塞 cpu_percent(interval=None)，禁止 interval=0.1 阻塞采样
    - 线程数只统计本进程，不做全机 process_iter
    - 网速由两次采集差分估算，禁止 sleep 测速
    - 后台 collect_all_metrics 维护一份落库快照，save 时直接复用
    """

    def __init__(self):
        self.hostname = socket.gethostname()
        self.os_name = platform.system()
        self.last_net_stats = {}
        self.last_io_stats = {}
        self._last_net_total = None  # (sent, recv, ts)
        self._cpu_primed = False
        self._snapshot_lock = threading.Lock()
        self._db_snapshot = {}
        self._db_snapshot_ts = 0.0
        if PROMETHEUS_AVAILABLE and PSUTIL_AVAILABLE:
            self.initialize_metrics()

    def initialize_metrics(self):
        self.cpu_usage = get_or_create_metric(Gauge, 'system_cpu_usage_percent', 'CPU使用率百分比', ['core'])
        self.cpu_freq = get_or_create_metric(Gauge, 'system_cpu_frequency_mhz', 'CPU频率(MHz)', ['core'])
        self.memory_usage = get_or_create_metric(Gauge, 'system_memory_usage_percent', '内存使用率百分比')
        self.memory_used = get_or_create_metric(Gauge, 'system_memory_used_bytes', '已用内存字节数')
        self.memory_available = get_or_create_metric(Gauge, 'system_memory_available_bytes', '可用内存字节数')
        self.swap_usage = get_or_create_metric(Gauge, 'system_swap_usage_percent', '交换内存使用率百分比')
        self.swap_used = get_or_create_metric(Gauge, 'system_swap_used_bytes', '交换内存已用字节数')
        self.disk_usage = get_or_create_metric(Gauge, 'system_disk_usage_percent', '磁盘使用率百分比', ['mountpoint'])
        self.disk_used = get_or_create_metric(Gauge, 'system_disk_used_bytes', '磁盘已用字节数', ['mountpoint'])
        self.disk_free = get_or_create_metric(Gauge, 'system_disk_free_bytes', '磁盘空闲字节数', ['mountpoint'])
        self.disk_read_bytes = get_or_create_metric(Counter, 'system_disk_read_bytes_total', '磁盘读取总字节数')
        self.disk_write_bytes = get_or_create_metric(Counter, 'system_disk_write_bytes_total', '磁盘写入总字节数')
        self.disk_read_count = get_or_create_metric(Counter, 'system_disk_read_count_total', '磁盘读取次数')
        self.disk_write_count = get_or_create_metric(Counter, 'system_disk_write_count_total', '磁盘写入次数')
        self.network_sent = get_or_create_metric(Counter, 'system_network_sent_bytes_total', '网络发送总字节数', ['interface'])
        self.network_recv = get_or_create_metric(Counter, 'system_network_received_bytes_total', '网络接收总字节数', ['interface'])
        self.network_packets_sent = get_or_create_metric(Counter, 'system_network_packets_sent_total', '网络发送包数', ['interface'])
        self.network_packets_recv = get_or_create_metric(Counter, 'system_network_packets_received_total', '网络接收包数', ['interface'])
        self.system_uptime = get_or_create_metric(Gauge, 'system_uptime_seconds', '系统运行时间(秒)')
        self.boot_time = get_or_create_metric(Gauge, 'system_boot_timestamp', '系统启动时间戳')
        self.process_count = get_or_create_metric(Gauge, 'system_process_count', '进程数量')
        self.thread_count = get_or_create_metric(Gauge, 'system_thread_count', '线程数量')
        self.load_1min = get_or_create_metric(Gauge, 'system_load_1min', '1分钟系统负载')
        self.load_5min = get_or_create_metric(Gauge, 'system_load_5min', '5分钟系统负载')
        self.load_15min = get_or_create_metric(Gauge, 'system_load_15min', '15分钟系统负载')
        self.in_container = get_or_create_metric(Gauge, 'system_in_container', '是否运行在容器中')

    def _nonblocking_cpu_percent(self, percpu=False):
        """非阻塞 CPU 采样。首次调用用于 priming（常返回 0.0），不 sleep。"""
        if not self._cpu_primed:
            # 预热：建立基线，立即返回，不阻塞
            psutil.cpu_percent(interval=None, percpu=percpu)
            self._cpu_primed = True
            # 再取一次仍可能是 0，由下一周期得到有效值
            return psutil.cpu_percent(interval=None, percpu=percpu)
        return psutil.cpu_percent(interval=None, percpu=percpu)

    def collect_cpu_metrics(self):
        if not PSUTIL_AVAILABLE:
            return
        try:
            cpu_percent = self._nonblocking_cpu_percent(percpu=True)
            if isinstance(cpu_percent, (list, tuple)):
                for i, percent in enumerate(cpu_percent):
                    self.cpu_usage.labels(core=f'cpu{i}').set(percent)
                avg = sum(cpu_percent) / len(cpu_percent) if cpu_percent else 0.0
                self.cpu_usage.labels(core='average').set(avg)
            else:
                self.cpu_usage.labels(core='average').set(float(cpu_percent or 0.0))
            if hasattr(psutil, 'cpu_freq'):
                # percpu=False 更轻量；失败再尝试
                try:
                    freq = psutil.cpu_freq(percpu=False)
                    if freq:
                        self.cpu_freq.labels(core='cpu0').set(freq.current)
                except Exception:
                    pass
        except Exception as e:
            print(f"采集CPU指标失败: {e}")

    def collect_memory_metrics(self):
        if not PSUTIL_AVAILABLE:
            return
        try:
            mem = psutil.virtual_memory()
            self.memory_usage.set(mem.percent)
            self.memory_used.set(mem.used)
            self.memory_available.set(mem.available)
            swap = psutil.swap_memory()
            self.swap_usage.set(swap.percent)
            self.swap_used.set(swap.used)
        except Exception as e:
            print(f"采集内存指标失败: {e}")

    def _iter_local_partitions(self):
        """只遍历本地磁盘分区，跳过光驱/网络盘等，降低 Windows 上扫描成本。"""
        try:
            partitions = psutil.disk_partitions(all=False)
        except Exception:
            return
        for partition in partitions:
            opts = (partition.opts or "").lower()
            # 跳过明显昂贵或无关的挂载
            if any(x in opts for x in ("cdrom", "removable")):
                continue
            if partition.fstype in ("", "iso9660", "udf"):
                continue
            yield partition

    def collect_disk_metrics(self):
        if not PSUTIL_AVAILABLE:
            return
        try:
            # 最多采集前 8 个本地分区，避免挂载点极多时拖慢
            count = 0
            for partition in self._iter_local_partitions():
                if count >= 8:
                    break
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    mountpoint = partition.mountpoint.replace('\\', '/').replace('/', '_').strip('_') or 'root'
                    self.disk_usage.labels(mountpoint=mountpoint).set(usage.percent)
                    self.disk_used.labels(mountpoint=mountpoint).set(usage.used)
                    self.disk_free.labels(mountpoint=mountpoint).set(usage.free)
                    count += 1
                except OSError:
                    continue
            if hasattr(psutil, 'disk_io_counters'):
                io = psutil.disk_io_counters(perdisk=False)
                if io:
                    if self.last_io_stats:
                        read_diff = io.read_bytes - self.last_io_stats.get('read_bytes', 0)
                        write_diff = io.write_bytes - self.last_io_stats.get('write_bytes', 0)
                        read_count_diff = io.read_count - self.last_io_stats.get('read_count', 0)
                        write_count_diff = io.write_count - self.last_io_stats.get('write_count', 0)
                        if read_diff > 0:
                            self.disk_read_bytes.inc(read_diff)
                        if write_diff > 0:
                            self.disk_write_bytes.inc(write_diff)
                        if read_count_diff > 0:
                            self.disk_read_count.inc(read_count_diff)
                        if write_count_diff > 0:
                            self.disk_write_count.inc(write_count_diff)
                    self.last_io_stats = {
                        'read_bytes': io.read_bytes,
                        'write_bytes': io.write_bytes,
                        'read_count': io.read_count,
                        'write_count': io.write_count,
                    }
        except Exception as e:
            print(f"采集磁盘指标失败: {e}")

    def collect_network_metrics(self):
        if not PSUTIL_AVAILABLE:
            return
        try:
            net_stats = psutil.net_io_counters(pernic=True)
            total_sent = 0
            total_recv = 0
            now = time.time()
            for interface, stats in net_stats.items():
                total_sent += stats.bytes_sent
                total_recv += stats.bytes_recv
                if interface in self.last_net_stats:
                    last_stats = self.last_net_stats[interface]
                    sent_diff = stats.bytes_sent - last_stats.bytes_sent
                    recv_diff = stats.bytes_recv - last_stats.bytes_recv
                    packets_sent_diff = stats.packets_sent - last_stats.packets_sent
                    packets_recv_diff = stats.packets_recv - last_stats.packets_recv
                    if sent_diff > 0:
                        self.network_sent.labels(interface=interface).inc(sent_diff)
                    if recv_diff > 0:
                        self.network_recv.labels(interface=interface).inc(recv_diff)
                    if packets_sent_diff > 0:
                        self.network_packets_sent.labels(interface=interface).inc(packets_sent_diff)
                    if packets_recv_diff > 0:
                        self.network_packets_recv.labels(interface=interface).inc(packets_recv_diff)
                self.last_net_stats[interface] = stats
            self._last_net_total = (total_sent, total_recv, now)
        except Exception as e:
            print(f"采集网络指标失败: {e}")

    def collect_system_metrics(self):
        if not PSUTIL_AVAILABLE:
            return
        try:
            self.system_uptime.set(time.time() - psutil.boot_time())
            self.boot_time.set(psutil.boot_time())
            # 进程数：pids() 比 process_iter 轻；不扫全机线程
            try:
                self.process_count.set(len(psutil.pids()))
            except Exception:
                self.process_count.set(0)
            # 仅统计本采集进程线程数（监控本程序资源，成本 O(1)）
            try:
                self.thread_count.set(psutil.Process().num_threads())
            except Exception:
                self.thread_count.set(0)
            if hasattr(os, 'getloadavg'):
                try:
                    load1, load5, load15 = os.getloadavg()
                    self.load_1min.set(load1)
                    self.load_5min.set(load5)
                    self.load_15min.set(load15)
                except OSError:
                    pass
        except Exception as e:
            print(f"采集系统指标失败: {e}")

    def collect_container_metrics(self):
        try:
            in_container = os.path.exists('/.dockerenv') or os.path.exists('/run/.containerenv')
            self.in_container.set(1 if in_container else 0)
        except OSError:
            self.in_container.set(0)

    def _primary_disk_usage_percent(self):
        """落库用的单一磁盘占用：优先系统盘，失败则 0。"""
        candidates = []
        if os.name == 'nt':
            candidates = ['C:\\', os.environ.get('SystemDrive', 'C:') + '\\']
        else:
            candidates = ['/']
        for path in candidates:
            try:
                return psutil.disk_usage(path).percent
            except OSError:
                continue
        try:
            for partition in self._iter_local_partitions():
                try:
                    return psutil.disk_usage(partition.mountpoint).percent
                except OSError:
                    continue
        except Exception:
            pass
        return 0.0

    def _network_rate_mbps(self):
        """用相邻两次 total 差分估算 Mbps，不 sleep。"""
        # 依赖 collect_network_metrics 更新的 _last_net_total 与 last 快照
        # 这里用实例上缓存的上一拍 total
        current = self._last_net_total
        prev = getattr(self, '_prev_net_total_for_rate', None)
        sent_mbps = recv_mbps = 0.0
        if current and prev:
            sent0, recv0, t0 = prev
            sent1, recv1, t1 = current
            dt = max(t1 - t0, 1e-3)
            # 与历史字段 network_*_mbps 保持一致：按 MB/s 估算（原实现用 0.1s 差分换算）
            sent_mbps = max(0.0, (sent1 - sent0) / dt / (1024 * 1024))
            recv_mbps = max(0.0, (recv1 - recv0) / dt / (1024 * 1024))
        if current:
            self._prev_net_total_for_rate = current
        return sent_mbps, recv_mbps

    def _build_db_snapshot(self):
        """构建 system_monitor 落库快照（非阻塞）。"""
        if not PSUTIL_AVAILABLE:
            return {}
        try:
            # CPU：非阻塞；若尚未有有效值则用 0
            cpu = self._nonblocking_cpu_percent(percpu=False)
            if isinstance(cpu, (list, tuple)):
                cpu = sum(cpu) / len(cpu) if cpu else 0.0
            mem = psutil.virtual_memory()
            swap = psutil.swap_memory()
            memory_used_gb = mem.used / (1024 ** 3)
            disk_usage = self._primary_disk_usage_percent()
            uptime_hours = (time.time() - psutil.boot_time()) / 3600
            try:
                process_count = len(psutil.pids())
            except Exception:
                process_count = 0
            net_sent_mbps, net_recv_mbps = self._network_rate_mbps()
            load_1min = 0.0
            if hasattr(os, 'getloadavg'):
                try:
                    load_1min = os.getloadavg()[0]
                except OSError:
                    pass
            return {
                'cpu_usage': float(cpu or 0.0),
                'memory_usage': mem.percent,
                'memory_used_gb': round(memory_used_gb, 2),
                'swap_usage': swap.percent,
                'disk_usage': disk_usage,
                'uptime_hours': round(uptime_hours, 2),
                'process_count': process_count,
                'load_1min': round(load_1min, 2),
                'network_sent_mbps': round(net_sent_mbps, 2),
                'network_recv_mbps': round(net_recv_mbps, 2),
            }
        except Exception as e:
            print(f"构建系统指标快照失败: {e}")
            return {}

    def collect_all_metrics(self):
        if not PSUTIL_AVAILABLE or not PROMETHEUS_AVAILABLE:
            return False
        try:
            self.collect_cpu_metrics()
            self.collect_memory_metrics()
            self.collect_disk_metrics()
            self.collect_network_metrics()
            self.collect_system_metrics()
            self.collect_container_metrics()
            # 同步刷新落库快照，避免 save 时再阻塞采样
            snapshot = self._build_db_snapshot()
            with self._snapshot_lock:
                self._db_snapshot = snapshot
                self._db_snapshot_ts = time.time()
            return True
        except Exception as e:
            print(f"采集系统指标失败: {e}")
            return False

    def get_current_metrics_dict(self):
        """供落库使用：优先返回后台采集缓存；过期则非阻塞快速补采。"""
        if not PSUTIL_AVAILABLE:
            return {}
        with self._snapshot_lock:
            snap = dict(self._db_snapshot) if self._db_snapshot else {}
            ts = self._db_snapshot_ts
        # 2 分钟内缓存视为有效（后台默认 30s 采一次）
        if snap and (time.time() - ts) < 120:
            return snap
        # 回退：非阻塞快速构建（无 sleep）
        snap = self._build_db_snapshot()
        with self._snapshot_lock:
            self._db_snapshot = snap
            self._db_snapshot_ts = time.time()
        return snap
