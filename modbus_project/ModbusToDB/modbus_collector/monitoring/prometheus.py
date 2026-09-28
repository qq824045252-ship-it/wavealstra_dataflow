import logging
import threading
import time

try:
    from prometheus_client import start_http_server, Gauge, Counter, Histogram, REGISTRY
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    REGISTRY = None

logger = logging.getLogger("ModbusTool.monitor")

# 系统指标后台采集间隔（秒）。原 10s 偏密；30s 仍足以做趋势，CPU 开销约降为 1/3。
SYSTEM_METRICS_INTERVAL_SEC = 30
# 监控表落库最小间隔（秒）。原「每 60 个采样周期」在 0.1s 采样下约 6s 写一次，过频。
DB_SAVE_MIN_INTERVAL_SEC = 60


def get_or_create_metric(metric_class, name, description, *args, **kwargs):
    """获取已存在的指标或创建新指标，避免重复注册"""
    if not PROMETHEUS_AVAILABLE:
        return None
    try:
        if name in REGISTRY._names_to_collectors:
            return REGISTRY._names_to_collectors[name]
    except Exception as e:
        print(f"Prometheus registry lookup failed for {name}: {e}")
    try:
        return metric_class(name, description, *args, **kwargs)
    except Exception as e:
        print(f"Prometheus metric creation failed for {name}: {e}")
        try:
            return REGISTRY._names_to_collectors[name]
        except Exception as lookup_error:
            print(f"Prometheus fallback registry lookup failed for {name}: {lookup_error}")
            return None

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False

from .system_metrics import SystemMetricsCollector


class PrometheusMonitor:
    def __init__(self, port=8000, db_client=None, collect_system_metrics=True,
                 deduplication_manager=None, global_deduplication_manager=None):
        if not PROMETHEUS_AVAILABLE:
            return
        self.port = port
        self.db_client = db_client
        self.collect_system_metrics = collect_system_metrics
        self.deduplication_manager = deduplication_manager
        self.global_deduplication_manager = global_deduplication_manager
        self._db_lock = threading.Lock()
        self._system_metrics_stop = threading.Event()
        self._system_metrics_thread = None
        self._last_db_save_ts = 0.0
        self._db_save_lock = threading.Lock()

        # Modbus 采集指标 - 使用 get_or_create_metric 避免重复注册
        self.data_buffer_size = get_or_create_metric(Gauge, 'modbus_data_buffer_size', 'Modbus数据缓冲区大小')
        self.collection_cycles = get_or_create_metric(Counter, 'modbus_collection_cycles_total', '总采集轮次')
        self.data_points_total = get_or_create_metric(Counter, 'modbus_data_points_total', '总数据点数')
        self.device_read_errors = get_or_create_metric(Counter, 'modbus_device_read_errors_total', '设备读取错误数')
        self.db_insert_success = get_or_create_metric(Counter, 'modbus_db_insert_success_total', '数据库插入成功次数')
        self.db_insert_failures = get_or_create_metric(Counter, 'modbus_db_insert_failures_total', '数据库插入失败次数')
        self.collection_duration = get_or_create_metric(Histogram, 'modbus_collection_duration_seconds', '采集周期耗时')
        self.db_insert_duration = get_or_create_metric(Histogram, 'modbus_db_insert_duration_seconds', '数据库插入耗时')
        self.active_devices = get_or_create_metric(Gauge, 'modbus_active_devices', '活跃设备数量')
        self.buffer_full_alerts = get_or_create_metric(Counter, 'modbus_buffer_full_alerts_total', '缓冲区满告警次数')
        self.devices_online = get_or_create_metric(Gauge, 'modbus_devices_online', '在线设备数量')
        self.avg_collection_time = get_or_create_metric(Gauge, 'modbus_avg_collection_time', '平均采集时间(秒)')
        self.data_insert_rate = get_or_create_metric(Gauge, 'modbus_data_insert_rate', '数据插入速率(点/秒)')

        # 数据去重指标
        self.deduplication_skip_rate = get_or_create_metric(Gauge, 'modbus_deduplication_skip_rate', '数据去重跳过率')
        self.deduplication_skipped_total = get_or_create_metric(Counter, 'modbus_deduplication_skipped_total', '去重跳过的总点数')
        self.deduplication_stored_total = get_or_create_metric(Counter, 'modbus_deduplication_stored_total', '去重存储的总点数')
        self.deduplication_cache_size = get_or_create_metric(Gauge, 'modbus_deduplication_cache_size', '去重缓存大小')

        # 全局去重指标
        self.global_deduplication_skip_rate = get_or_create_metric(Gauge, 'modbus_global_deduplication_skip_rate', '全局去重跳过率')
        self.global_deduplication_skipped_total = get_or_create_metric(Counter, 'modbus_global_deduplication_skipped_total', '全局去重跳过的总点数')
        self.global_deduplication_stored_total = get_or_create_metric(Counter, 'modbus_global_deduplication_stored_total', '全局去重存储的总点数')
        self.global_deduplication_device_count = get_or_create_metric(Gauge, 'modbus_global_deduplication_device_count', '启用全局去重的设备数量')
        self.global_deduplication_condition_hits = get_or_create_metric(Gauge, 'modbus_global_deduplication_condition_hits', '全局去重条件命中次数', ['register'])

        self.collection_times = []
        self.insert_counts = []
        self.max_history = 10

        self.metrics_dict = {
            'data_buffer_size': self.data_buffer_size,
            'collection_cycles': self.collection_cycles,
            'data_points_total': self.data_points_total,
            'device_read_errors': self.device_read_errors,
            'db_insert_success': self.db_insert_success,
            'db_insert_failures': self.db_insert_failures,
            'active_devices': self.active_devices,
            'buffer_full_alerts': self.buffer_full_alerts,
            'devices_online': self.devices_online,
            'avg_collection_time': self.avg_collection_time,
            'data_insert_rate': self.data_insert_rate,
            'deduplication_skip_rate': self.deduplication_skip_rate,
            'deduplication_skipped_total': self.deduplication_skipped_total,
            'deduplication_stored_total': self.deduplication_stored_total,
            'deduplication_cache_size': self.deduplication_cache_size,
            'global_deduplication_skip_rate': self.global_deduplication_skip_rate,
            'global_deduplication_skipped_total': self.global_deduplication_skipped_total,
            'global_deduplication_stored_total': self.global_deduplication_stored_total,
            'global_deduplication_device_count': self.global_deduplication_device_count
        }

        if collect_system_metrics and PSUTIL_AVAILABLE:
            try:
                self.system_collector = SystemMetricsCollector()
                print("[OK] 系统指标采集器已初始化")
            except Exception as e:
                print(f"[ERROR] 系统指标采集器初始化失败: {e}")
                import traceback
                traceback.print_exc()
                self.system_collector = None
        else:
            self.system_collector = None
            if not collect_system_metrics:
                print("[WARN] 系统指标采集未启用 (collect_system_metrics=False)")
            elif not PSUTIL_AVAILABLE:
                print("[WARN] 系统指标采集未启用 (psutil 未安装)")

        self.start_metrics_server()
        if self.db_client:
            self.initialize_monitor_tables()
        if self.collect_system_metrics and self.system_collector:
            self.start_system_metrics_collection()

    def start_metrics_server(self):
        if not PROMETHEUS_AVAILABLE:
            return

        def start_server():
            start_http_server(self.port)
            print(f"Prometheus metrics server started on port {self.port}")

        thread = threading.Thread(target=start_server, daemon=True)
        thread.start()

    def initialize_monitor_tables(self):
        if not self.db_client:
            return
        try:
            # 表结构保持不变，兼容已投产库
            modbus_monitor_sql = """CREATE TABLE IF NOT EXISTS modbus_monitor (
                ts TIMESTAMP,
                data_buffer_size INT,
                collection_cycles BIGINT,
                data_points_total BIGINT,
                device_read_errors BIGINT,
                db_insert_success BIGINT,
                db_insert_failures BIGINT,
                active_devices INT,
                buffer_full_alerts BIGINT,
                devices_online INT,
                avg_collection_time DOUBLE,
                data_insert_rate DOUBLE,
                deduplication_skip_rate DOUBLE,
                deduplication_skipped BIGINT,
                deduplication_stored BIGINT,
                deduplication_cache_size INT,
                global_deduplication_skip_rate DOUBLE,
                global_deduplication_skipped BIGINT,
                global_deduplication_stored BIGINT,
                global_deduplication_device_count INT
            )"""
            self._execute_db_sql(modbus_monitor_sql)

            system_monitor_sql = """CREATE TABLE IF NOT EXISTS system_monitor (
                ts TIMESTAMP,
                cpu_usage DOUBLE,
                memory_usage DOUBLE,
                memory_used_gb DOUBLE,
                swap_usage DOUBLE,
                disk_usage DOUBLE,
                uptime_hours DOUBLE,
                process_count INT,
                load_1min DOUBLE,
                network_sent_mbps DOUBLE,
                network_recv_mbps DOUBLE
            )"""
            self._execute_db_sql(system_monitor_sql)
            print("监控数据库表已初始化")
        except Exception as e:
            print(f"初始化监控表失败: {e}")

    def start_system_metrics_collection(self):
        if not self.system_collector:
            print("[WARN] 系统指标采集未启动: system_collector 未初始化")
            return
        if self._system_metrics_thread and self._system_metrics_thread.is_alive():
            return

        def collect_periodically():
            interval = SYSTEM_METRICS_INTERVAL_SEC
            # 启动后稍等再采，避免与采集预热抢 CPU；首次仍会尽快建立基线
            while not self._system_metrics_stop.is_set():
                try:
                    self.system_collector.collect_all_metrics()
                except Exception as e:
                    logger.warning("采集系统指标失败: %s", e)
                self._system_metrics_stop.wait(interval)

        self._system_metrics_stop.clear()
        thread = threading.Thread(target=collect_periodically, daemon=True, name="SystemMetricsCollector")
        thread.start()
        self._system_metrics_thread = thread
        print(f"[OK] 系统指标采集线程已创建 (间隔 {SYSTEM_METRICS_INTERVAL_SEC}s)")

    def _execute_db_sql(self, sql: str):
        """序列化 DB 执行，避免同一 client 被多线程同时使用"""
        if not self.db_client:
            return False
        with self._db_lock:
            return self.db_client.execute(sql)

    def update_deduplication_metrics(self):
        """更新去重指标"""
        if self.deduplication_manager and PROMETHEUS_AVAILABLE:
            try:
                metrics = self.deduplication_manager.get_metrics()
                self.deduplication_skip_rate.set(metrics['skip_rate'])
                self.deduplication_skipped_total._value.set(metrics['total_skipped'])
                self.deduplication_stored_total._value.set(metrics['total_stored'])
                self.deduplication_cache_size.set(metrics['cache_size'])
            except Exception as e:
                logger.debug("更新去重指标失败: %s", e)

        if self.global_deduplication_manager and PROMETHEUS_AVAILABLE:
            try:
                metrics = self.global_deduplication_manager.get_metrics()
                self.global_deduplication_skip_rate.set(metrics['global_skip_rate'])
                self.global_deduplication_skipped_total._value.set(metrics['global_skip_count'])
                self.global_deduplication_stored_total._value.set(metrics['global_store_count'])
                self.global_deduplication_device_count.set(metrics['device_count'])

                condition_hits = metrics.get('condition_hits', {})
                for addr, count in condition_hits.items():
                    self.global_deduplication_condition_hits.labels(register=str(addr)).set(count)
            except Exception:
                pass

    def update_buffer_size(self, size):
        if PROMETHEUS_AVAILABLE:
            self.data_buffer_size.set(size)

    def increment_cycles(self):
        if PROMETHEUS_AVAILABLE:
            self.collection_cycles.inc()

    def increment_data_points(self, count):
        if PROMETHEUS_AVAILABLE:
            self.data_points_total.inc(count)

    def increment_errors(self):
        if PROMETHEUS_AVAILABLE:
            self.device_read_errors.inc()

    def increment_insert_success(self):
        if PROMETHEUS_AVAILABLE:
            self.db_insert_success.inc()

    def increment_insert_failure(self):
        if PROMETHEUS_AVAILABLE:
            self.db_insert_failures.inc()

    def update_active_devices(self, count):
        if PROMETHEUS_AVAILABLE:
            self.active_devices.set(count)

    def increment_buffer_alerts(self):
        if PROMETHEUS_AVAILABLE:
            self.buffer_full_alerts.inc()

    def update_devices_online(self, count):
        if PROMETHEUS_AVAILABLE:
            self.devices_online.set(count)

    def update_metrics_history(self, collection_time, insert_count):
        if not PROMETHEUS_AVAILABLE:
            return
        self.collection_times.append(collection_time)
        self.insert_counts.append(insert_count)
        if len(self.collection_times) > self.max_history:
            self.collection_times.pop(0)
        if len(self.insert_counts) > self.max_history:
            self.insert_counts.pop(0)
        if self.collection_times:
            avg_time = sum(self.collection_times) / len(self.collection_times)
            self.avg_collection_time.set(avg_time)
        if self.insert_counts and sum(self.collection_times) > 0:
            total_inserts = sum(self.insert_counts)
            total_time = sum(self.collection_times)
            insert_rate = total_inserts / total_time
            self.data_insert_rate.set(insert_rate)

    def get_current_metrics_values(self):
        if not PROMETHEUS_AVAILABLE:
            return {}
        try:
            metrics = {}
            for name, metric in self.metrics_dict.items():
                try:
                    if hasattr(metric, '_value'):
                        value = metric._value.get()
                    elif hasattr(metric, '_count'):
                        value = metric._count.get()
                    else:
                        value = 0
                    metrics[name] = float(value)
                except Exception:
                    metrics[name] = 0.0
            return metrics
        except Exception as e:
            logger.debug("获取监控指标值失败: %s", e)
            return {}

    def save_modbus_metrics_to_db(self):
        if not self.db_client or not PROMETHEUS_AVAILABLE:
            return False
        try:
            self.update_deduplication_metrics()

            metrics = self.get_current_metrics_values()
            ts = int(time.time() * 1000)

            values = [
                str(ts),
                str(int(metrics.get('data_buffer_size', 0))),
                str(int(metrics.get('collection_cycles', 0))),
                str(int(metrics.get('data_points_total', 0))),
                str(int(metrics.get('device_read_errors', 0))),
                str(int(metrics.get('db_insert_success', 0))),
                str(int(metrics.get('db_insert_failures', 0))),
                str(int(metrics.get('active_devices', 0))),
                str(int(metrics.get('buffer_full_alerts', 0))),
                str(int(metrics.get('devices_online', 0))),
                str(metrics.get('avg_collection_time', 0.0)),
                str(metrics.get('data_insert_rate', 0.0)),
                str(metrics.get('deduplication_skip_rate', 0.0)),
                str(int(metrics.get('deduplication_skipped_total', 0))),
                str(int(metrics.get('deduplication_stored_total', 0))),
                str(int(metrics.get('deduplication_cache_size', 0))),
                str(metrics.get('global_deduplication_skip_rate', 0.0)),
                str(int(metrics.get('global_deduplication_skipped_total', 0))),
                str(int(metrics.get('global_deduplication_stored_total', 0))),
                str(int(metrics.get('global_deduplication_device_count', 0)))
            ]

            sql = "INSERT INTO modbus_monitor VALUES (" + ", ".join(values) + ")"
            success = self._execute_db_sql(sql)
            if success:
                logger.debug("Modbus监控数据已保存到数据库")
            return success
        except Exception as e:
            logger.warning("保存Modbus监控指标失败: %s", e)
            return False

    def save_system_metrics_to_db(self):
        if not self.db_client or not self.system_collector:
            return False
        try:
            # 使用后台采集缓存，不再二次阻塞采样
            metrics = self.system_collector.get_current_metrics_dict()
            if not metrics:
                return False
            ts = int(time.time() * 1000)
            sql_values = [
                str(ts),
                str(metrics.get('cpu_usage', 0)),
                str(metrics.get('memory_usage', 0)),
                str(metrics.get('memory_used_gb', 0)),
                str(metrics.get('swap_usage', 0)),
                str(metrics.get('disk_usage', 0)),
                str(metrics.get('uptime_hours', 0)),
                str(metrics.get('process_count', 0)),
                str(metrics.get('load_1min', 0)),
                str(metrics.get('network_sent_mbps', 0)),
                str(metrics.get('network_recv_mbps', 0))
            ]
            sql = "INSERT INTO system_monitor VALUES (" + ", ".join(sql_values) + ")"
            success = self._execute_db_sql(sql)
            if success:
                logger.debug("系统监控数据已保存到数据库")
            return success
        except Exception as e:
            logger.warning("保存系统监控指标失败: %s", e)
            return False

    def save_all_metrics_to_db(self, force: bool = False):
        """将监控快照写入 TDengine。

        默认按墙钟节流（DB_SAVE_MIN_INTERVAL_SEC），避免高频采样周期下过频写监控表。
        force=True 用于进程关闭时最后一次落盘。
        """
        if not PROMETHEUS_AVAILABLE:
            return False
        now = time.time()
        with self._db_save_lock:
            if not force and (now - self._last_db_save_ts) < DB_SAVE_MIN_INTERVAL_SEC:
                return False
            # 先占位，避免并发重复写
            self._last_db_save_ts = now

        success1 = self.save_modbus_metrics_to_db()
        success2 = self.save_system_metrics_to_db() if self.system_collector else False
        return success1 or success2

    def stop(self, timeout: float = 5.0):
        """停止后台系统指标采集线程，避免关闭时仍写库或访问已关闭资源。"""
        if not PROMETHEUS_AVAILABLE:
            return
        self._system_metrics_stop.set()
        if self._system_metrics_thread and self._system_metrics_thread.is_alive():
            self._system_metrics_thread.join(timeout=timeout)
            if self._system_metrics_thread.is_alive():
                print("[WARN] 系统指标采集线程未能在超时内停止")
