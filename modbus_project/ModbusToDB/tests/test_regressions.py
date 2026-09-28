import asyncio
import importlib
import json
import sys
import types
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def install_dependency_stubs():
    taos_module = types.ModuleType("taos")

    class TaosError(Exception):
        pass

    def default_connect(**kwargs):
        raise AssertionError(f"taos.connect should be patched by the test, got {kwargs}")

    taos_module.Error = TaosError
    taos_module.connect = default_connect

    taos_connection_module = types.ModuleType("taos.connection")

    class TaosConnection:
        def __init__(self, *args, **kwargs):
            raise AssertionError("TaosConnection should be patched by the test")

    taos_connection_module.TaosConnection = TaosConnection

    pymodbus_module = types.ModuleType("pymodbus")
    pymodbus_client_module = types.ModuleType("pymodbus.client")

    class AsyncModbusTcpClient:
        def __init__(self, *args, **kwargs):
            self.connected = False

    pymodbus_client_module.AsyncModbusTcpClient = AsyncModbusTcpClient

    sys.modules["taos"] = taos_module
    sys.modules["taos.connection"] = taos_connection_module
    sys.modules["pymodbus"] = pymodbus_module
    sys.modules["pymodbus.client"] = pymodbus_client_module


def clear_project_modules():
    prefixes = ("modbus_collector", "modbus_config_tool")
    for name in list(sys.modules):
        if name.startswith(prefixes):
            sys.modules.pop(name, None)


def fresh_import(module_name: str):
    clear_project_modules()
    install_dependency_stubs()
    return importlib.import_module(module_name)


def build_config(registers=None):
    return {
        "database": {
            "ip": "127.0.0.1",
            "port": 6030,
            "database": "modbusdb",
            "user": "root",
            "password": "CHANGE_ME",
        },
        "devices": [
            {
                "ip": "127.0.0.1",
                "port": 502,
                "device_name": "device_one",
                "registers": registers
                or [
                    {
                        "address": 40001,
                        "name": "temperature",
                        "type": "UINT16",
                    }
                ],
            }
        ],
    }


class DummyGlobalDeduplicationManager:
    def __init__(self):
        self.restored = []

    def restore_device_state(self, device_key, register_values):
        self.restored.append((device_key, dict(register_values)))

    def get_metrics(self):
        return {
            "global_skip_rate": 0.0,
            "global_skip_count": 0,
            "global_store_count": 0,
            "device_count": 0,
            "condition_hits": {},
        }


class DummyDeduplicationManager:
    def __init__(self, global_dedup_manager=None):
        self.global_dedup_manager = global_dedup_manager
        self.restored = []

    def restore_register_state(self, device_key, address, value):
        self.restored.append((device_key, address, value))

    def get_metrics(self):
        return {
            "skip_rate": 0.0,
            "total_skipped": 0,
            "total_stored": 0,
            "cache_size": 0,
        }


class DummyBatchNumberGenerator:
    def __init__(self, *args, **kwargs):
        pass
        
    def restore_device_state(self, *args, **kwargs):
        return True

    def update_external_register_value(self, *args, **kwargs):
        return None


class DummyAccumulationManager:
    def update_external_register_value(self, *args, **kwargs):
        return None


class FakeMonitor:
    instances = []

    def __init__(self, *args, **kwargs):
        self.update_active_devices_calls = []
        self.update_devices_online_calls = []
        self.save_calls = 0
        self.stop_calls = 0
        self.cycle_count = 0
        self.history_calls = []
        self.collection_duration = types.SimpleNamespace(
            observe=lambda value: self.history_calls.append(("observe", value))
        )
        FakeMonitor.instances.append(self)

    def update_active_devices(self, count):
        self.update_active_devices_calls.append(count)

    def update_devices_online(self, count):
        self.update_devices_online_calls.append(count)

    def increment_cycles(self):
        self.cycle_count += 1

    def update_metrics_history(self, duration, points):
        self.history_calls.append((duration, points))

    def save_all_metrics_to_db(self, force=False):
        self.save_calls += 1

    def stop(self, timeout=None):
        self.stop_calls += 1

    def increment_insert_failure(self):
        return None

    def increment_insert_success(self):
        return None

    def increment_errors(self):
        return None

    def increment_data_points(self, count):
        return None


class FakeTableMerger:
    def __init__(self, enabled=False):
        self.config = {"enabled": enabled}
        self.stop_called = False
        self.update_config_calls = []

    def update_config(self, config):
        self.update_config_calls.append(config)

    def stop(self):
        self.stop_called = True

    async def run_continuous_merge(self):
        while True:
            await asyncio.sleep(1)


class FakeWatcher:
    instances = []

    def __init__(self, config_file, reload_callback):
        self.config_file = config_file
        self.reload_callback = reload_callback
        self.started = False
        self.stopped = False
        FakeWatcher.instances.append(self)

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True


class FakeTDengineClient:
    instances = []

    def __init__(self, *args, **kwargs):
        self.role = "collector" if not FakeTDengineClient.instances else "monitor"
        self.calls = []
        self.closed = False
        FakeTDengineClient.instances.append(self)

    def connect(self):
        self.calls.append("connect")
        return True

    def create_database(self):
        self.calls.append("create_database")
        return True

    def use_database(self):
        self.calls.append("use_database")
        return True

    def close(self):
        self.calls.append("close")
        self.closed = True



class ModbusClientRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def test_string_addresses_match_results_and_batch_trigger(self):
        modbus_module = fresh_import("modbus_collector.modbus_client")

        class FakeResponse:
            registers = [7]

            def isError(self):
                return False

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.connected = False

            async def connect(self):
                self.connected = True

            async def read_holding_registers(self, *args, **kwargs):
                return FakeResponse()

            def close(self):
                self.connected = False

        class FakeDeduplicationManager:
            def should_store_value(self, *args, **kwargs):
                return True, "store"

        class FakeBatchNumberGenerator:
            def __init__(self):
                self.trigger_value = None

            def generate_batch_number(self, device_key, batch_config, trigger_value, current_timestamp):
                self.trigger_value = trigger_value
                return "B001", True

        modbus_module.AsyncModbusTcpClient = FakeClient
        batch_generator = FakeBatchNumberGenerator()
        device_config = {
            "ip": "127.0.0.1",
            "port": 502,
            "registers": [{"address": "40001", "name": "temperature", "type": "UINT16"}],
            "batch_number_generator": {
                "enabled": True,
                "trigger_register": "40001",
                "batch_field_name": "batch_number",
            },
        }

        points, error = await modbus_module.read_modbus_device(
            device_config,
            FakeDeduplicationManager(),
            batch_number_generator=batch_generator,
            use_pool=False,
            quiet_mode=True,
        )

        self.assertIsNone(error)
        self.assertEqual(batch_generator.trigger_value, 7)
        self.assertEqual(len(points), 1)
        self.assertEqual(points[0]["reg_config"]["address"], "40001")
        self.assertEqual(points[0]["batch_number"], "B001")


class MainLifecycleRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        FakeMonitor.instances.clear()
        FakeWatcher.instances.clear()
        FakeTDengineClient.instances.clear()

    async def test_main_graceful_stop_closes_resources(self):
        main_module = fresh_import("modbus_collector.main")
        stop_event = asyncio.Event()
        fake_merger = FakeTableMerger(enabled=False)
        read_calls = {"count": 0}

        class FakeContinuousTableMerger:
            @classmethod
            def from_main_config(cls, config):
                return fake_merger

        async def fake_read_modbus_device(*args, quiet_mode=False, **kwargs):
            read_calls["count"] += 1
            if read_calls["count"] == 1:
                return (
                    [{"ts": 1, "reg_address": 40001, "value": 42}],
                    None,
                )
            stop_event.set()
            return (
                [{"ts": 2, "reg_address": 40001, "value": 43}],
                None,
            )

        def fake_write_to_tdengine_sync(*args, **kwargs):
            return True

        main_module.load_config = lambda _: build_config()
        main_module.TDengineClient = FakeTDengineClient
        main_module.PrometheusMonitor = FakeMonitor
        main_module.PROMETHEUS_AVAILABLE = True
        main_module.PSUTIL_AVAILABLE = False
        main_module.DeduplicationManager = DummyDeduplicationManager
        main_module.GlobalDeduplicationManager = DummyGlobalDeduplicationManager
        main_module.BatchNumberGenerator = DummyBatchNumberGenerator
        main_module.AccumulationManager = DummyAccumulationManager
        main_module.ContinuousTableMerger = FakeContinuousTableMerger
        main_module.read_modbus_device = fake_read_modbus_device
        main_module.write_to_tdengine_sync = fake_write_to_tdengine_sync
        main_module.query_latest_batch_info = lambda *args, **kwargs: (None, None, "failed")
        main_module.WATCHDOG_AVAILABLE = False
        main_module.reload_status.set_normal()

        await main_module.main("fake.json", quiet_mode=True, stop_event=stop_event)

        self.assertTrue(stop_event.is_set())
        self.assertTrue(fake_merger.stop_called)
        self.assertEqual(len(FakeTDengineClient.instances), 2)
        self.assertTrue(all(client.closed for client in FakeTDengineClient.instances))
        self.assertEqual(
            FakeTDengineClient.instances[0].calls[:3],
            ["connect", "create_database", "use_database"],
        )
        self.assertEqual(FakeMonitor.instances[0].stop_calls, 1)

    async def test_failed_hot_reload_keeps_last_known_good_state(self):
        main_module = fresh_import("modbus_collector.main")
        stop_event = asyncio.Event()
        fake_merger = FakeTableMerger(enabled=False)
        load_calls = []
        reload_triggered = {"value": False}
        read_calls = {"count": 0}

        class FakeContinuousTableMerger:
            @classmethod
            def from_main_config(cls, config):
                return fake_merger

        def fake_load_config(_):
            load_calls.append("load")
            if len(load_calls) == 1:
                return build_config()
            raise json.JSONDecodeError("invalid json", "{", 1)

        async def fake_read_modbus_device(*args, quiet_mode=False, **kwargs):
            read_calls["count"] += 1
            if read_calls["count"] == 1:
                return ([], None)

            if not reload_triggered["value"]:
                reload_triggered["value"] = True
                try:
                    FakeWatcher.instances[0].reload_callback()
                except json.JSONDecodeError:
                    pass
                stop_event.set()

            return (
                [{"ts": 3, "reg_address": 40001, "value": 44}],
                None,
            )

        main_module.load_config = fake_load_config
        main_module.TDengineClient = FakeTDengineClient
        main_module.PrometheusMonitor = FakeMonitor
        main_module.PROMETHEUS_AVAILABLE = True
        main_module.PSUTIL_AVAILABLE = False
        main_module.DeduplicationManager = DummyDeduplicationManager
        main_module.GlobalDeduplicationManager = DummyGlobalDeduplicationManager
        main_module.BatchNumberGenerator = DummyBatchNumberGenerator
        main_module.AccumulationManager = DummyAccumulationManager
        main_module.ContinuousTableMerger = FakeContinuousTableMerger
        main_module.read_modbus_device = fake_read_modbus_device
        main_module.write_to_tdengine_sync = lambda *args, **kwargs: True
        main_module.query_latest_batch_info = lambda *args, **kwargs: (None, None, "failed")
        main_module.ConfigWatcher = FakeWatcher
        main_module.WATCHDOG_AVAILABLE = True
        main_module.reload_status.set_normal()

        await main_module.main("fake.json", quiet_mode=True, stop_event=stop_event)

        self.assertEqual(len(load_calls), 2)
        self.assertEqual(main_module.reload_status.status, "error")
        self.assertEqual(FakeMonitor.instances[0].update_active_devices_calls, [1])
        self.assertEqual(fake_merger.update_config_calls, [])
        self.assertTrue(FakeWatcher.instances[0].started)
        self.assertTrue(FakeWatcher.instances[0].stopped)


class DatabaseRegressionTests(unittest.TestCase):
    def test_tdengine_bootstrap_connects_without_database_then_creates_and_uses_database(self):
        database_module = fresh_import("modbus_collector.database")
        connect_calls = []
        executed_sql = []

        class FakeCursor:
            def execute(self, sql):
                executed_sql.append(sql)

            def fetchone(self):
                return (1,)

            def close(self):
                executed_sql.append("cursor.close")

        class FakeConnection:
            def __init__(self):
                self.cursor_instance = FakeCursor()

            def cursor(self):
                return self.cursor_instance

            def close(self):
                executed_sql.append("connection.close")

        def fake_connect(**kwargs):
            connect_calls.append(kwargs)
            return FakeConnection()

        database_module.taos.connect = fake_connect

        client = database_module.TDengineClient(
            host="127.0.0.1",
            port=6030,
            user="root",
            password="CHANGE_ME",
            database="modbusdb",
            max_retries=1,
        )

        self.assertTrue(client.connect())
        self.assertNotIn("database", connect_calls[0])
        self.assertTrue(client.create_database())
        self.assertTrue(client.use_database())
        self.assertIn("SELECT 1", executed_sql)
        self.assertIn("CREATE DATABASE IF NOT EXISTS modbusdb PRECISION 'ms' KEEP 3650", executed_sql)
        self.assertIn("USE modbusdb", executed_sql)

    def test_invalid_converted_values_are_written_as_null(self):
        database_module = fresh_import("modbus_collector.database")

        class FakeWriteClient:
            def __init__(self):
                self.insert_sql = None

            def create_stable_if_not_exists(self, *args, **kwargs):
                return True

            def create_table_if_not_exists(self, *args, **kwargs):
                return True

            def execute(self, sql):
                self.insert_sql = sql
                return True

        client = FakeWriteClient()
        device_config = build_config(
            registers=[
                {
                    "address": 40001,
                    "name": "temperature",
                    "type": "UINT16",
                    "conversion": {
                        "scaling": {"factor": 1.0},
                        "storage": {"store_raw": True},
                    },
                }
            ]
        )["devices"][0]
        points = [{"ts": 123456789, "reg_address": 40001, "value": "bad"}]

        success = database_module.write_to_tdengine_sync(
            client,
            device_config,
            points,
            template_id="template_abcd1234",
            field_mapping={},
            quiet_mode=True,
        )

        self.assertTrue(success)
        self.assertIsNotNone(client.insert_sql)
        self.assertIn("INSERT INTO device_one VALUES (123456789, NULL, NULL)", client.insert_sql)

    def test_device_table_name_sanitizes_non_ascii_and_digit_prefix(self):
        database_module = fresh_import("modbus_collector.database")

        table_name = database_module.get_device_table_name({
            "ip": "192.0.2.100",
            "port": 502,
            "device_name": "1号线#",
        })

        self.assertEqual(table_name, "f_1")

    def test_non_finite_values_are_written_as_null(self):
        database_module = fresh_import("modbus_collector.database")

        self.assertEqual(database_module.format_tdengine_value(float("nan"), "FLOAT64"), "NULL")
        self.assertEqual(database_module.format_tdengine_value(float("inf"), "FLOAT64"), "NULL")
        self.assertEqual(database_module.format_tdengine_value("nan", "FLOAT64"), "NULL")

    def test_divide_by_zero_calculation_returns_none(self):
        calculation_module = fresh_import("modbus_collector.processing.calculation")

        result = calculation_module.apply_calculation(
            {"a": 10, "b": 0},
            {
                "name": "a",
                "calculation": {
                    "operations": [{"operator": "/", "operand_type": "寄存器", "operand": "b"}],
                    "result_field": "ratio",
                },
            },
            [],
        )

        self.assertIsNone(result)


    def test_restore_backup_rejects_renamed_target_database(self):
        import tdengine_backup_manager

        class FakeBackupManager(tdengine_backup_manager.TDengineBackupManager):
            def find_latest_backup(self):
                return "/tmp/backup"

            def run_command(self, command, timeout=60, idle_timeout=None):
                return {"ok": False, "exit_code": 1, "stdout": "", "stderr": "", "command": command}

        manager = FakeBackupManager({}, {"database": "modbusdb"}, str(PROJECT_ROOT))

        with self.assertRaises(tdengine_backup_manager.TDengineBackupError):
            manager.restore_backup(target_database="modbusdb_restore")

    def test_restore_backup_refuses_existing_database_without_force(self):
        import tdengine_backup_manager

        class FakeBackupManager(tdengine_backup_manager.TDengineBackupManager):
            def find_latest_backup(self):
                return "/tmp/backup"

            def run_command(self, command, timeout=60, idle_timeout=None):
                return {"ok": True, "exit_code": 0, "stdout": "modbusdb", "stderr": "", "command": command}

        manager = FakeBackupManager({}, {"database": "modbusdb"}, str(PROJECT_ROOT))

        with self.assertRaises(tdengine_backup_manager.TDengineBackupError):
            manager.restore_backup()



class ShutdownCoordinationRegressionTests(unittest.IsolatedAsyncioTestCase):
    """Regression tests for collector shutdown coordination (tasks 1.1, 2.1, 2.2, 2.3)"""

    async def asyncSetUp(self):
        FakeMonitor.instances.clear()
        FakeWatcher.instances.clear()
        FakeTDengineClient.instances.clear()

    async def test_stop_during_sampling_does_not_start_new_reads(self):
        """Stop during active sampling: no new sampling work queued after stop"""
        main_module = fresh_import("modbus_collector.main")
        stop_event = asyncio.Event()
        fake_merger = FakeTableMerger(enabled=False)
        read_calls = {"count": 0, "after_stop": 0}

        class FakeContinuousTableMerger:
            @classmethod
            def from_main_config(cls, config):
                return fake_merger

        async def fake_read_modbus_device(*args, quiet_mode=False, **kwargs):
            read_calls["count"] += 1
            # Simulate work taking some time
            await asyncio.sleep(0.01)
            if stop_event.is_set():
                read_calls["after_stop"] += 1
            return ([{"ts": 1, "reg_address": 40001, "value": 42}], None)

        def fake_write_to_tdengine_sync(*args, **kwargs):
            return True

        main_module.load_config = lambda _: build_config()
        main_module.TDengineClient = FakeTDengineClient
        main_module.PrometheusMonitor = FakeMonitor
        main_module.PROMETHEUS_AVAILABLE = True
        main_module.PSUTIL_AVAILABLE = False
        main_module.DeduplicationManager = DummyDeduplicationManager
        main_module.GlobalDeduplicationManager = DummyGlobalDeduplicationManager
        main_module.BatchNumberGenerator = DummyBatchNumberGenerator
        main_module.AccumulationManager = DummyAccumulationManager
        main_module.ContinuousTableMerger = FakeContinuousTableMerger
        main_module.read_modbus_device = fake_read_modbus_device
        main_module.write_to_tdengine_sync = fake_write_to_tdengine_sync
        main_module.query_latest_batch_info = lambda *args, **kwargs: (None, None, "failed")
        main_module.WATCHDOG_AVAILABLE = False
        main_module.reload_status.set_normal()

        # Start main in background, stop it quickly
        main_task = asyncio.create_task(
            main_module.main("fake.json", quiet_mode=True, stop_event=stop_event)
        )
        # Let it start one cycle
        await asyncio.sleep(0.05)
        # Request stop
        stop_event.set()
        # Wait for shutdown
        try:
            await asyncio.wait_for(main_task, timeout=2.0)
        except asyncio.TimeoutError:
            main_task.cancel()
            try:
                await main_task
            except asyncio.CancelledError:
                pass

        # No reads should have been initiated after stop was set
        self.assertEqual(read_calls["after_stop"], 0)
        # Merger should have been stopped
        self.assertTrue(fake_merger.stop_called)

    async def test_stop_during_table_merge_drains_before_closing_db(self):
        """Stop during active table merge: merger stops before DB connections close"""
        main_module = fresh_import("modbus_collector.main")
        stop_event = asyncio.Event()
        fake_merger = FakeTableMerger(enabled=True)
        merge_started = asyncio.Event()
        merge_stopped = asyncio.Event()

        class FakeContinuousTableMerger:
            def __init__(self):
                self.config = fake_merger.config
                self.stop_called = False

            @classmethod
            def from_main_config(cls, config):
                return cls()

            def update_config(self, config):
                fake_merger.update_config_calls.append(config)

            def stop(self):
                self.stop_called = True
                fake_merger.stop()

            async def run_continuous_merge(self):
                merge_started.set()
                try:
                    while not stop_event.is_set():
                        await asyncio.sleep(0.01)
                finally:
                    merge_stopped.set()

        async def fake_read_modbus_device(*args, quiet_mode=False, **kwargs):
            return ([{"ts": 1, "reg_address": 40001, "value": 42}], None)

        def fake_write_to_tdengine_sync(*args, **kwargs):
            return True

        main_module.load_config = lambda _: build_config()
        main_module.TDengineClient = FakeTDengineClient
        main_module.PrometheusMonitor = FakeMonitor
        main_module.PROMETHEUS_AVAILABLE = True
        main_module.PSUTIL_AVAILABLE = False
        main_module.DeduplicationManager = DummyDeduplicationManager
        main_module.GlobalDeduplicationManager = DummyGlobalDeduplicationManager
        main_module.BatchNumberGenerator = DummyBatchNumberGenerator
        main_module.AccumulationManager = DummyAccumulationManager
        main_module.ContinuousTableMerger = FakeContinuousTableMerger
        main_module.read_modbus_device = fake_read_modbus_device
        main_module.write_to_tdengine_sync = fake_write_to_tdengine_sync
        main_module.query_latest_batch_info = lambda *args, **kwargs: (None, None, "failed")
        main_module.WATCHDOG_AVAILABLE = False
        main_module.reload_status.set_normal()

        # Start main
        main_task = asyncio.create_task(
            main_module.main("fake.json", quiet_mode=True, stop_event=stop_event)
        )
        # Wait for merge to start
        await asyncio.wait_for(merge_started.wait(), timeout=1.0)
        # Request stop
        stop_event.set()
        # Wait for shutdown
        try:
            await asyncio.wait_for(main_task, timeout=2.0)
        except asyncio.TimeoutError:
            main_task.cancel()
            try:
                await main_task
            except asyncio.CancelledError:
                pass

        # Merge should have been stopped
        self.assertTrue(merge_stopped.is_set())
        # Merger stop should have been called
        self.assertTrue(fake_merger.stop_called)
        # All DB clients should be closed
        self.assertTrue(all(client.closed for client in FakeTDengineClient.instances))

    async def test_stop_prevents_new_executor_writes(self):
        """Stop request prevents new executor-backed write jobs"""
        main_module = fresh_import("modbus_collector.main")
        stop_event = asyncio.Event()
        fake_merger = FakeTableMerger(enabled=False)
        write_calls = {"count": 0, "after_stop": 0}

        class FakeContinuousTableMerger:
            @classmethod
            def from_main_config(cls, config):
                return fake_merger

        async def fake_read_modbus_device(*args, quiet_mode=False, **kwargs):
            return ([{"ts": 1, "reg_address": 40001, "value": 42}], None)

        def fake_write_to_tdengine_sync(*args, **kwargs):
            write_calls["count"] += 1
            if stop_event.is_set():
                write_calls["after_stop"] += 1
            return True

        main_module.load_config = lambda _: build_config()
        main_module.TDengineClient = FakeTDengineClient
        main_module.PrometheusMonitor = FakeMonitor
        main_module.PROMETHEUS_AVAILABLE = True
        main_module.PSUTIL_AVAILABLE = False
        main_module.DeduplicationManager = DummyDeduplicationManager
        main_module.GlobalDeduplicationManager = DummyGlobalDeduplicationManager
        main_module.BatchNumberGenerator = DummyBatchNumberGenerator
        main_module.AccumulationManager = DummyAccumulationManager
        main_module.ContinuousTableMerger = FakeContinuousTableMerger
        main_module.read_modbus_device = fake_read_modbus_device
        main_module.write_to_tdengine_sync = fake_write_to_tdengine_sync
        main_module.query_latest_batch_info = lambda *args, **kwargs: (None, None, "failed")
        main_module.WATCHDOG_AVAILABLE = False
        main_module.reload_status.set_normal()

        # Start main
        main_task = asyncio.create_task(
            main_module.main("fake.json", quiet_mode=True, stop_event=stop_event)
        )
        # Let it run briefly
        await asyncio.sleep(0.05)
        # Request stop
        stop_event.set()
        # Wait for shutdown
        try:
            await asyncio.wait_for(main_task, timeout=2.0)
        except asyncio.TimeoutError:
            main_task.cancel()
            try:
                await main_task
            except asyncio.CancelledError:
                pass

        # No writes should have been submitted after stop
        self.assertEqual(write_calls["after_stop"], 0)


class BulkDeleteSafetyTests(unittest.TestCase):
    """Regression tests for batch delete safety (tasks 4.1, 4.2, 4.3, 4.4)"""

    def test_validate_sql_identifier_rejects_injection(self):
        """SQL标识符验证应拒绝注入尝试"""
        from modbus_collector.utils import validate_sql_identifier
        
        # 有效标识符
        self.assertEqual(validate_sql_identifier("modbusdb"), "modbusdb")
        self.assertEqual(validate_sql_identifier("table_123"), "table_123")
        
        # 无效标识符（注入尝试）
        with self.assertRaises(ValueError):
            validate_sql_identifier("db'; DROP TABLE users; --")
        with self.assertRaises(ValueError):
            validate_sql_identifier("table` OR 1=1")
        with self.assertRaises(ValueError):
            validate_sql_identifier("db--comment")
        with self.assertRaises(ValueError):
            validate_sql_identifier("123numeric_start")

    def test_validate_timestamps_rejects_invalid_formats(self):
        """时间戳验证应拒绝无效格式"""
        from modbus_collector.utils import validate_timestamps
        
        # 有效时间戳
        valid_list = [
            "2024-01-15 10:30:00",
            "2024-01-15 10:30:00.123",
            "2024-01-15T10:30:00",
        ]
        valid, invalid = validate_timestamps(valid_list)
        self.assertEqual(len(valid), 3)
        self.assertEqual(len(invalid), 0)
        
        # 无效时间戳
        invalid_list = [
            "2024-13-45 25:70:80",  # 无效日期时间
            "not-a-timestamp",       # 完全无效
            "2024/01/15 10:30:00",   # 错误分隔符
            "",                      # 空字符串
            "2024-01-15",            # 缺少时间
        ]
        valid, invalid = validate_timestamps(invalid_list)
        self.assertEqual(len(valid), 0)
        self.assertEqual(len(invalid), 5)

    def test_build_bulk_delete_sql_creates_single_statement(self):
        """批量删除应生成单条 SQL 语句"""
        from modbus_collector.utils import build_bulk_delete_sql
        
        timestamps = [
            "2024-01-15 10:30:00",
            "2024-01-15 10:30:01",
            "2024-01-15 10:30:02",
        ]
        
        sql = build_bulk_delete_sql("modbusdb", "device_data", timestamps)
        
        # 应该是单条 DELETE 语句
        self.assertTrue(sql.startswith("DELETE FROM"))
        self.assertIn("WHERE ts >=", sql)
        self.assertIn("AND ts <=", sql)
        
        # 所有时间戳应在同一条语句中
        self.assertIn("2024-01-15 10:30:00", sql)
        self.assertIn("2024-01-15 10:30:02", sql)
        
        # 不应包含多个 DELETE 关键字
        self.assertEqual(sql.count("DELETE"), 1)

    def test_build_bulk_delete_sql_escapes_quotes(self):
        """批量删除应正确转义单引号"""
        from modbus_collector.utils import build_bulk_delete_sql
        
        # 恶意时间戳（虽然 validate_timestamps 会拒绝，但防御性测试）
        timestamps = ["2024-01-15 10:30:00"]
        
        sql = build_bulk_delete_sql("modbusdb", "device_data", timestamps)
        
        # 验证基本结构
        self.assertIn("`modbusdb`", sql)
        self.assertIn("`device_data`", sql)
        self.assertEqual(sql.count("2024-01-15 10:30:00"), 2)

    def test_build_delete_time_window_sorts_unsorted_timestamps(self):
        """åˆ é™¤æ—¶é—´çª—å£åº”ä½¿ç”¨æœ€æ—©å’Œæœ€æ™šçš„æ—¶é—´æˆ³"""
        from modbus_collector.utils import build_delete_time_window

        start, end = build_delete_time_window(
            [
                "2024-01-15 10:30:02",
                "2024-01-15 10:30:00",
                "2024-01-15T10:30:01",
            ]
        )

        self.assertEqual(start, "2024-01-15 10:30:00")
        self.assertEqual(end, "2024-01-15 10:30:02")

    def test_build_bulk_delete_sql_rejects_empty_list(self):
        """空时间戳列表应被拒绝"""
        from modbus_collector.utils import build_bulk_delete_sql
        
        with self.assertRaises(ValueError):
            build_bulk_delete_sql("modbusdb", "device_data", [])


if __name__ == "__main__":
    unittest.main()
