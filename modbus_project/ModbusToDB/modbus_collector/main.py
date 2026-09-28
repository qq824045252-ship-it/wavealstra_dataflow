import os
import json
import time
import asyncio
import threading
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger("ModbusTool.collector")

try:
    import taos
    from pymodbus.client import AsyncModbusTcpClient
except ImportError:
    pass

from .utils import clean_field_name
from . import database as db_mod
from .database import (
    TDengineClient,
    generate_template_id,
    get_field_mapping,
    write_to_tdengine_sync,
    query_latest_batch_info,
    _emit_database_event,
)
from .modbus_client import read_modbus_device, test_device_connectivity
from .processing.deduplication import DeduplicationManager
from .processing.global_dedup import GlobalDeduplicationManager
from .processing.batch import BatchNumberGenerator
from .processing.accumulation import AccumulationManager
from .processing.table_merger import ContinuousTableMerger
from .monitoring.prometheus import (
    PrometheusMonitor,
    PROMETHEUS_AVAILABLE,
    PSUTIL_AVAILABLE
)
from .config_watcher import ConfigWatcher, reload_status, WATCHDOG_AVAILABLE
from .aiops_log import aiops

CONFIG_LOAD_EXCEPTIONS = (
    OSError,
    json.JSONDecodeError,
    ValueError,
    KeyError,
    TypeError,
)

# ========== 热加载状态回调机制 ==========
# 用于从main函数内部向GUI发射信号
_hot_reload_callback = None

def set_hot_reload_callback(callback):
    """设置热加载状态回调函数（线程安全）
    
    由GUI调用，设置一个回调函数，当配置热加载成功或失败时，
    该回调会被调用并传入状态消息字符串。
    
    Args:
        callback: 接收一个字符串参数的回调函数
    """
    global _hot_reload_callback
    _hot_reload_callback = callback

def _emit_hot_reload_status(message: str):
    """内部函数：发射热加载状态到GUI"""
    global _hot_reload_callback
    if _hot_reload_callback:
        try:
            _hot_reload_callback(message)
        except Exception as e:
            logger.warning(f"【采集器】热加载状态回调失败: {e}")

# ========== 配置加载 ==========
def load_config(config_file):
    if not os.path.exists(config_file):
        raise FileNotFoundError(f"配置文件 {config_file} 不存在")
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)

    # 调试：打印加载的设备信息
    logger.info(f"【采集器】加载配置文件: {config_file}")
    devices = config.get('devices', [])
    for device in devices[:2]:  # 只打印前2个设备
        logger.debug(f"【采集器】设备: IP={device.get('ip', '?')}, Port={device.get('port', '?')}, Name={device.get('device_name', '?')}")

    if 'devices' in config and config['devices'] and len(config['devices']) > 0:
        first_device = config['devices'][0]
        if 'device_name' in first_device or any('name' in reg for reg in first_device.get('registers', [])):
            logger.info("【采集器】检测到新格式配置文件")
            return config
    logger.info("【采集器】检测到旧格式配置文件，正在转换...")
    return convert_old_config(config)

def convert_old_config(old_config):
    new_config = {"database": old_config.get("database", {}), "devices": []}
    for old_device in old_config.get("devices", []):
        new_device = {
            "ip": old_device["ip"], "port": old_device["port"],
            "device_name": f"设备_{old_device['ip'].replace('.', '_')}_{old_device['port']}",
            "device_type": "unknown", "location": "unknown", "description": "Modbus设备",
            "manufacturer": "unknown", "model": "unknown", "protocol": "ModbusTCP", "group_name": "default",
            "registers": []
        }
        for old_reg in old_device.get("registers", []):
            new_reg = {"address": old_reg["address"], "name": f"reg_{old_reg['address']}", "type": old_reg["type"]}
            if old_reg["type"] == "STRING":
                new_reg["length"] = old_reg.get("length", 10)
            new_device["registers"].append(new_reg)
        new_config["devices"].append(new_device)
    logger.info("【采集器】旧格式配置已转换")
    return new_config

# ========== 主程序（支持自定义列顺序和热加载） ==========

class CollectorState:
    """采集器状态管理器（支持热加载）"""
    def __init__(self):
        self.config = None
        self.devices = []
        self.db_config = {}
        self.device_templates = {}
        self.device_timers = {}
        self.device_intervals = {}
        self.config_file = None
        self._lock = threading.Lock()

    def update_config(self, config):
        """更新配置（线程安全）"""
        with self._lock:
            self.config = config
            self.db_config = config.get('database', {})
            new_devices = config.get('devices', [])
            
            # 保留已有设备的计时器状态
            old_timers = self.device_timers.copy()
            old_intervals = self.device_intervals.copy()
            
            self.devices = new_devices
            self.device_timers = {}
            self.device_intervals = {}
            self.device_templates = {}
            
            for dev in new_devices:
                key = f"{dev['ip']}:{dev['port']}"
                # 保留已有设备的计时器
                self.device_timers[key] = old_timers.get(key, 0.0)
                self.device_intervals[key] = dev.get('sample_interval', 1.0)
                
                # 重新生成模板
                registers = dev['registers']
                batch_config = dev.get('batch_number_generator', {})
                template_id = generate_template_id(registers)
                field_mapping = get_field_mapping(registers, batch_config)
                self.device_templates[(dev['ip'], dev['port'])] = (template_id, field_mapping)

    def get_devices(self):
        """获取当前设备列表（线程安全）"""
        with self._lock:
            return self.devices.copy()

    def get_device_config(self, ip, port):
        """获取设备配置（线程安全）"""
        with self._lock:
            return self.device_templates.get((ip, port))

    def update_timer(self, key):
        """更新设备采样时间"""
        with self._lock:
            self.device_timers[key] = time.time()

    def get_timer(self, key):
        """获取设备采样时间"""
        with self._lock:
            return self.device_timers.get(key, 0.0)

    def get_interval(self, key):
        """获取设备采样间隔"""
        with self._lock:
            return self.device_intervals.get(key, 1.0)


async def main(config_file: str = None, quiet_mode: bool = False, stop_event: Optional[asyncio.Event] = None):
    """
    主程序入口
    
    Args:
        config_file: 配置文件路径，默认为 None（使用默认配置文件）
        quiet_mode: 安静模式，减少print输出频率（GUI模式下使用，避免GIL竞争导致界面卡顿）
        stop_event: 协作式停止事件，外部设置后采集主循环将优雅退出
    """
    if stop_event is None:
        stop_event = asyncio.Event()
    CONFIG_FILE = config_file or "modbus_config.json"
    logger.info("=== 动态 Modbus 采集系统 v4.6.1（支持热加载功能）===")
    logger.info(f"【采集器】配置文件: {CONFIG_FILE}")
    # 启动指纹：确认 GUI 加载的是含 db_mod 修复的代码
    logger.info("【采集器】build=aiops-db_mod-fix")

    if not PSUTIL_AVAILABLE:
        logger.warning("【采集器】psutil 未安装，系统监控功能将不可用")
    if not PROMETHEUS_AVAILABLE:
        logger.warning("【采集器】prometheus_client 未安装，监控功能将不可用")

    # 检查 watchdog 状态
    import os
    watchdog_env = os.environ.get("MODBUS_COLLECTOR_WATCHDOG", "1")
    if not WATCHDOG_AVAILABLE:
        if watchdog_env == "0":
            logger.info("【采集器】配置文件热加载功能已被禁用 (MODBUS_COLLECTOR_WATCHDOG=0)")
        else:
            logger.warning("【采集器】watchdog 未安装，配置文件热加载功能将不可用")
    else:
        logger.info(f"【采集器】配置文件热加载功能已就绪 (watchdog_enabled={watchdog_env})")
    
    try:
        config = load_config(CONFIG_FILE)
    except CONFIG_LOAD_EXCEPTIONS as e:
        print(f"加载配置文件失败: {e}")
        return

    # 初始化状态管理器
    state = CollectorState()
    state.config_file = CONFIG_FILE
    state.update_config(config)
    
    db_config = state.db_config
    if not db_config:
        print("配置文件中缺少数据库配置")
        return
    
    devices = state.get_devices()
    if not devices:
        print("配置文件中没有找到设备配置")
        return

    def print_device_info(devices_list):
        """打印设备信息"""
        print(f"检测到 {len(devices_list)} 个设备:")
        total_registers = 0
        
        for i, dev in enumerate(devices_list):
            dev_name = dev.get('device_name', f"设备_{i+1}")
            registers = dev.get('registers', [])
            reg_count = len(registers)
            total_registers += reg_count

            batch_config = dev.get('batch_number_generator', {})
            batch_mark = "[BATCH]" if batch_config.get('enabled', False) else ""

            bool_count = sum(1 for r in registers if r.get('type', '').upper() == 'BOOL')
            string_count = sum(1 for r in registers if r.get('type', '').upper() == 'STRING')
            print(f"  {i+1}. {batch_mark}{dev_name} ({dev['ip']}:{dev['port']}) - {reg_count}个寄存器 ({bool_count}个BOOL, {string_count}个STRING)")

        print(f"\n总计: {total_registers}个寄存器")
    
    print_device_info(devices)
    
    # 初始化TDengine客户端（启用自动重连）
    # user/password 从配置读取，未配置时兼容回退 root/CHANGE_ME
    client = TDengineClient(
        host=db_config['ip'],
        port=db_config.get('port', 6030),
        user=db_config.get('user', 'root'),
        password=db_config.get('password', 'CHANGE_ME'),
        database=db_config['database'],
        max_retries=5,
        reconnect_delay=2.0,
        health_check_interval=60
    )
    # 启动流程：先不带数据库名连接 -> CREATE DATABASE -> USE database
    if not client.connect():
        raise RuntimeError(
            f"TDengine 数据库连接失败 ({db_config['ip']}:{db_config.get('port', 6030)})，"
            f"请检查数据库服务是否运行"
        )
    
    print("创建数据库...")
    if not client.create_database():
        client.close()
        raise RuntimeError(
            f"TDengine 创建数据库失败 ({db_config['database']})，"
            f"请检查用户权限"
        )
    
    print("使用数据库...")
    if not client.use_database():
        client.close()
        raise RuntimeError(
            f"TDengine 使用数据库失败 ({db_config['database']})"
        )

    # ========== 启动时设备连通性检测 ==========
    print("\n========== 设备连通性检测 ==========")
    logger.info("【启动检测】========== 设备连通性检测 ==========")
    logger.info("【启动检测】开始检测所有 Modbus 设备连通性...")

    async def _test_all_devices():
        semaphore = asyncio.Semaphore(10)
        results = []

        async def _test_one(dev):
            ip = dev.get('ip')
            port = dev.get('port', 502)
            name = dev.get('name', f"{ip}:{port}")
            async with semaphore:
                try:
                    success, msg = await test_device_connectivity(ip, port, timeout=2.0)
                except Exception as e:
                    success, msg = False, f"检测异常: {e}"
            return name, ip, port, success, msg

        test_tasks = [asyncio.create_task(_test_one(dev)) for dev in devices]

        for completed in asyncio.as_completed(test_tasks):
            name, ip, port, success, msg = await completed
            status = "在线" if success else "离线"
            log_msg = f"  {status} | {name} ({ip}:{port}) - {msg}"
            print(log_msg)
            if success:
                logger.info(f"【启动检测】{log_msg}")
            else:
                logger.warning(f"【启动检测】{log_msg}")
            results.append((name, ip, port, success))

        return results

    connectivity_results = await _test_all_devices()
    online_count = sum(1 for _, _, _, s in connectivity_results if s)
    total_count = len(connectivity_results)

    summary = f"设备连通性检测结果: {online_count}/{total_count} 在线"
    print(f"\n{summary}")
    logger.info(f"【启动检测】{summary}")

    offline_devices = [(n, ip, p) for n, ip, p, s in connectivity_results if not s]
    offline_list = []
    if offline_devices:
        print("离线设备:")
        for name, ip, port in offline_devices:
            print(f"  - {name} ({ip}:{port})")
            offline_list.append(f"{name} ({ip}:{port})")
            logger.warning(f"【启动检测】离线设备: {name} ({ip}:{port})")

    print("====================================\n")
    logger.info("【启动检测】====================================")

    # 发送事件到 UI 日志面板
    _emit_database_event({
        'type': 'connectivity_summary',
        'online': online_count,
        'total': total_count,
        'offline_devices': offline_list,
        'message': f'设备连通性检测完成: {online_count}/{total_count} 在线',
    })
    # ========== 检测结束 ==========

    # 初始化全局去重管理器
    global_deduplication_manager = GlobalDeduplicationManager()
    
    # 初始化单个寄存器去重管理器，传入全局去重管理器
    deduplication_manager = DeduplicationManager(global_dedup_manager=global_deduplication_manager)
    
    # ✅ 初始化批号生成管理器（启用文件持久化作为额外保障）
    # 状态文件存储在模块目录下，用于程序异常退出时恢复批号状态
    batch_state_file = os.path.join(os.path.dirname(__file__), 'batch_state.json')
    batch_number_generator = BatchNumberGenerator(
        state_file=batch_state_file,
        auto_persist=True,
        persist_interval=60
    )
    print(f"[批号状态] 文件持久化已启用: {batch_state_file}")

    # 从数据库恢复批号状态（防止重启后批号重置为1）
    for dev in devices:
        batch_config = dev.get('batch_number_generator', {})
        if not batch_config.get('enabled', False):
            continue

        device_key = (dev['ip'], dev['port'])

        # 计算子表名称（与 write_to_tdengine_sync 逻辑一致）
        # 使用 db_mod. 限定调用，避免函数内 import 导致 UnboundLocalError
        sub_table_name = db_mod.get_device_table_name(dev)

        # 获取批号字段名
        batch_field = clean_field_name(batch_config.get('batch_field_name', 'batch_number'))

        # 获取触发寄存器对应的数据库字段名
        trigger_register = batch_config.get('trigger_register')
        trigger_field = None
        if trigger_register:
            for reg in dev.get('registers', []):
                if reg.get('address') == trigger_register:
                    trigger_field = clean_field_name(reg.get('name', f"reg_{trigger_register}"))
                    break

        # 查询数据库最新记录（返回三元组：批号、触发值、恢复模式）
        last_batch_id, last_trigger_value, restore_mode = query_latest_batch_info(
            client, sub_table_name, batch_field, trigger_field
        )

        if last_batch_id:
            success = batch_number_generator.restore_device_state(
                device_key, last_batch_id, last_trigger_value, batch_config, restore_mode
            )
            if success:
                print(f"[启动恢复] 设备 {device_key} 批号恢复成功: {last_batch_id}, 模式={restore_mode}")
            else:
                print(f"[启动恢复] 设备 {device_key} 批号恢复失败")
        else:
            print(f"[启动恢复] 设备 {device_key} 未找到历史批号记录，将从起始值开始")
    
    # 初始化累加管理器
    accumulation_manager = AccumulationManager()

    # 初始化监控写库客户端（独立于采集客户端，避免跨线程共享连接）
    monitor_db_client = TDengineClient(
        host=db_config['ip'],
        port=db_config.get('port', 6030),
        user=db_config.get('user', 'root'),
        password=db_config.get('password', 'CHANGE_ME'),
        database=db_config['database'],
        max_retries=3,
        reconnect_delay=1.0,
        health_check_interval=60
    )
    if monitor_db_client.connect():
        monitor_db_client.create_database()
        monitor_db_client.use_database()
    else:
        print("⚠️ 监控数据库连接失败，监控落盘功能将不可用")
        monitor_db_client = None

    # 初始化监控器，传入独立的DB客户端和两个去重管理器
    monitor = PrometheusMonitor(
        port=9100,
        db_client=monitor_db_client,
        collect_system_metrics=PSUTIL_AVAILABLE,
        deduplication_manager=deduplication_manager,
        global_deduplication_manager=global_deduplication_manager
    )

    if PROMETHEUS_AVAILABLE:
        monitor.update_active_devices(len(devices))

    # 初始化表合并器（从主配置中读取）
    table_merger = ContinuousTableMerger.from_main_config(config)
    table_merger_task = None

    # ===== 配置文件热加载 =====
    def reload_config():
        """热加载配置文件"""
        try:
            print(f"\n[RELOAD] 正在重新加载配置: {CONFIG_FILE}")
            new_config = load_config(CONFIG_FILE)

            # 调试：打印conversion配置
            new_devices = new_config.get('devices', [])
            if new_devices:
                dev = new_devices[0]
                print(f"DEBUG: 设备 {dev['ip']}:{dev['port']} 的寄存器配置:")
                for reg in dev.get('registers', [])[:2]:  # 只打印前2个寄存器
                    if 'conversion' in reg:
                        print(f"  地址 {reg['address']} ({reg['name']}): conversion={reg['conversion']}")

            # 验证配置
            if not new_devices:
                raise ValueError("配置文件中没有找到设备配置")

            # 更新状态
            state.update_config(new_config)

            # 更新监控器设备数量
            if PROMETHEUS_AVAILABLE:
                monitor.update_active_devices(len(new_devices))

            # 更新表合并器
            nonlocal table_merger
            table_merger.update_config(new_config)

            print(f"[OK] 配置热加载成功！当前 {len(new_devices)} 个设备")
            print_device_info(new_devices)
            reload_status.set_success(f"已加载 {len(new_devices)} 个设备")
            aiops(
                logger,
                "config_changed",
                ok=True,
                config_file=str(CONFIG_FILE),
                devices=len(new_devices),
            )

            # 发射信号通知GUI（使用模块级别的函数）
            _emit_hot_reload_status(f"✅ 配置已更新: {len(new_devices)}个设备")

        except CONFIG_LOAD_EXCEPTIONS as e:
            error_msg = str(e)
            print(f"[ERROR] 配置热加载失败: {error_msg}")
            reload_status.set_error(error_msg)
            aiops(
                logger,
                "config_changed",
                level=logging.ERROR,
                ok=False,
                config_file=str(CONFIG_FILE),
                error=error_msg[:200],
            )
            # 发射信号通知GUI（使用模块级别的函数）
            _emit_hot_reload_status(f"❌ 配置更新失败: {error_msg}")
            raise

    # 启动配置监测
    config_watcher = None
    if WATCHDOG_AVAILABLE:
        config_watcher = ConfigWatcher(CONFIG_FILE, reload_config)
        config_watcher.start()

    # 预热读取：读取一次所有设备，初始化去重状态（不写入数据库）
    # 防止重启后首次采集写入与上次相同的重复数据
    print("\n正在预热读取设备，初始化去重状态...")
    warmup_tasks = [
        read_modbus_device(dev, deduplication_manager, global_deduplication_manager,
                           batch_number_generator, quiet_mode=True, warmup_mode=True)
        for dev in devices
    ]
    warmup_results = await asyncio.gather(*warmup_tasks, return_exceptions=True)

    warmup_ok = 0
    warmup_failed_devices = []
    for dev, result in zip(devices, warmup_results):
        device_key = (dev['ip'], dev['port'])
        if isinstance(result, Exception):
            warmup_failed_devices.append((device_key, str(result)))
            continue
        points, error = result
        if error or not points:
            warmup_failed_devices.append((device_key, error or "无数据点"))
            continue

        register_values = {p['reg_address']: p['value'] for p in points}

        # 恢复全局去重状态
        global_dedup_config = dev.get('global_deduplication', {})
        if global_dedup_config.get('enabled', False):
            global_deduplication_manager.restore_device_state(device_key, register_values)

        # 恢复单寄存器去重状态
        for addr, value in register_values.items():
            deduplication_manager.restore_register_state(device_key, addr, value)

        warmup_ok += 1

    print(f"去重状态初始化完成: {warmup_ok}/{len(devices)} 个设备")
    
    # ✅ 修复：预热失败时输出警告
    if warmup_ok == 0 and len(devices) > 0:
        print("\n" + "="*60)
        print("[⚠️ 警告] 所有设备预热读取失败!")
        print("[⚠️ 警告] 重启后首次采集可能产生大量重复数据!")
        print("[⚠️ 警告] 失败设备列表:")
        for device_key, error in warmup_failed_devices:
            print(f"[⚠️ 警告]   - {device_key}: {error}")
        print("="*60 + "\n")
    elif len(warmup_failed_devices) > 0:
        print(f"\n[⚠️ 警告] {len(warmup_failed_devices)} 个设备预热读取失败，这些设备重启后可能产生重复数据")
        for device_key, error in warmup_failed_devices[:5]:  # 只显示前5个
            print(f"[⚠️ 警告]   - {device_key}: {error}")
        if len(warmup_failed_devices) > 5:
            print(f"[⚠️ 警告]   ... 还有 {len(warmup_failed_devices) - 5} 个设备")

    print("\n开始采集（支持自定义数据库列顺序、多设备独立采样间隔和热加载）...")
    # 安静模式下，每 QUIET_PRINT_INTERVAL 个周期才输出一次详细日志
    QUIET_PRINT_INTERVAL = 100  # ~10秒（0.1s间隔时）
    quiet_cycle_counter = 0
    # 设备状态跟踪: {device_key: 'online'|'offline'}
    device_status = {}

    print("\n设备采样间隔配置:")
    for dev in devices:
        key = f"{dev['ip']}:{dev['port']}"
        interval = state.get_interval(key)
        if interval != 1.0:
            print(f"  - {dev['ip']}:{dev['port']}: {interval}秒 ⏱️")
        else:
            print(f"  - {dev['ip']}:{dev['port']}: 1.0秒 (默认)")

    try:
        # 启动表合并后台任务（默认启用）
        if table_merger.config.get('enabled', True):
            table_merger_task = asyncio.create_task(table_merger.run_continuous_merge())

        while not stop_event.is_set():
            cycle_start = time.time()
            current_time = time.time()

            # 获取当前设备列表（支持热加载后动态变化）
            current_devices = state.get_devices()

            # 检查每个设备是否需要采样
            devices_to_sample = []
            for dev in current_devices:
                key = f"{dev['ip']}:{dev['port']}"
                last_sample_time = state.get_timer(key)
                sample_interval = state.get_interval(key)

                # 检查是否到达该设备的采样时间
                if current_time - last_sample_time >= sample_interval:
                    devices_to_sample.append(dev)

            if not devices_to_sample:
                # 没有设备需要采样，等待一小段时间后继续检查
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.1)
                    break  # stop_event set
                except asyncio.TimeoutError:
                    pass
                continue

            # 检查停止状态：如果已请求停止，不再创建新的采样任务
            if stop_event.is_set():
                break

            # 创建采集任务（只采集需要采样的设备）
            tasks = [read_modbus_device(dev, deduplication_manager, global_deduplication_manager, batch_number_generator, quiet_mode=quiet_mode) for dev in devices_to_sample]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            online_devices = 0
            total_read_points = 0  # 实际读取的总点数
            total_insert_points = 0  # 需要存储的总点数（去重后）
            total_errors = 0

            # 安静模式周期计数
            quiet_cycle_counter += 1
            should_print_detail = not quiet_mode or (quiet_cycle_counter % QUIET_PRINT_INTERVAL == 0)

            # 收集所有设备的数据点，用于跨设备重置检查
            all_device_data = {}  # {device_id: {address: value}}

            for dev, result in zip(devices_to_sample, results):
                # 更新该设备的采样时间
                key = f"{dev['ip']}:{dev['port']}"
                state.update_timer(key)

                device_key_status = f"{dev['ip']}:{dev['port']}"
                if isinstance(result, Exception):
                    total_errors += 1
                    if PROMETHEUS_AVAILABLE: monitor.increment_errors()
                    # 首次离线时通知 UI + AIOPS 结构化事件
                    if device_status.get(device_key_status) != 'offline':
                        msg = f"❌ 设备 {dev['ip']}:{dev['port']} ({dev.get('name', '')}) 已掉线"
                        print(msg)
                        logger.warning(f"【设备掉线】{msg}")
                        offline_since = getattr(state, "_device_offline_since", None)
                        if offline_since is None:
                            offline_since = {}
                            state._device_offline_since = offline_since
                        offline_since[device_key_status] = time.time()
                        aiops(
                            logger,
                            "device_offline",
                            level=logging.WARNING,
                            entity=dev.get("name") or device_key_status,
                            ip=dev["ip"],
                            port=dev["port"],
                            name=dev.get("name", ""),
                            reason="exception",
                            error=str(result)[:200],
                        )
                        _emit_database_event({
                            'type': 'device_offline',
                            'message': msg,
                            'ip': dev['ip'],
                            'port': dev['port'],
                            'name': dev.get('name', ''),
                        })
                    device_status[device_key_status] = 'offline'
                    # 控制台去重：同一设备 60 秒内只打印一次
                    err_key = f"_print_err_{dev['ip']}:{dev['port']}"
                    last_err_time = getattr(state, err_key, 0)
                    if time.time() - last_err_time > 60:
                        print(f"设备 {dev['ip']}:{dev['port']} 采集异常: {result}")
                        setattr(state, err_key, time.time())
                    continue

                points, error = result
                if error:
                    total_errors += 1
                    if PROMETHEUS_AVAILABLE: monitor.increment_errors()
                    # 首次离线时通知 UI + AIOPS
                    if device_status.get(device_key_status) != 'offline':
                        msg = f"❌ 设备 {dev['ip']}:{dev['port']} ({dev.get('name', '')}) 已掉线"
                        print(msg)
                        logger.warning(f"【设备掉线】{msg}")
                        offline_since = getattr(state, "_device_offline_since", None)
                        if offline_since is None:
                            offline_since = {}
                            state._device_offline_since = offline_since
                        offline_since[device_key_status] = time.time()
                        aiops(
                            logger,
                            "device_offline",
                            level=logging.WARNING,
                            entity=dev.get("name") or device_key_status,
                            ip=dev["ip"],
                            port=dev["port"],
                            name=dev.get("name", ""),
                            reason="read_error",
                            error=str(error)[:200],
                        )
                        _emit_database_event({
                            'type': 'device_offline',
                            'message': msg,
                            'ip': dev['ip'],
                            'port': dev['port'],
                            'name': dev.get('name', ''),
                        })
                    device_status[device_key_status] = 'offline'
                    # 控制台去重：同一设备 60 秒内只打印一次
                    err_key = f"_print_err_{dev['ip']}:{dev['port']}"
                    last_err_time = getattr(state, err_key, 0)
                    if time.time() - last_err_time > 60:
                        print(f"设备 {dev['ip']}:{dev['port']} 读取失败: {error}")
                        setattr(state, err_key, time.time())
                    continue

                if points:
                    # 检测设备是否从离线恢复为在线
                    prev_status = device_status.get(device_key_status)
                    if prev_status == 'offline':
                        msg = f"✅ 设备 {dev['ip']}:{dev['port']} ({dev.get('name', '')}) 已恢复上线"
                        print(msg)
                        logger.info(f"【设备恢复】{msg}")
                        offline_since = getattr(state, "_device_offline_since", {}) or {}
                        since = offline_since.pop(device_key_status, None)
                        offline_sec = round(time.time() - since, 1) if since else None
                        aiops(
                            logger,
                            "device_online",
                            entity=dev.get("name") or device_key_status,
                            ip=dev["ip"],
                            port=dev["port"],
                            name=dev.get("name", ""),
                            offline_sec=offline_sec,
                        )
                        _emit_database_event({
                            'type': 'device_recovered',
                            'message': msg,
                            'ip': dev['ip'],
                            'port': dev['port'],
                            'name': dev.get('name', ''),
                        })
                    device_status[device_key_status] = 'online'
                    online_devices += 1
                    total_insert_points += len(points)
                    total_read_points += len(dev.get('registers', []))

                    if should_print_detail:
                        print(f"设备 {dev['ip']}:{dev['port']} 读取到 {len(points)}/{len(dev.get('registers', []))} 个数据点")

                    # 收集设备数据用于跨设备重置
                    device_id = f"{dev['ip']}_{dev['port']}"
                    device_values = {}
                    for point in points:
                        device_values[point['reg_address']] = point['value']
                    all_device_data[device_id] = device_values

            # 第二遍：先更新批号生成器的外部寄存器值，然后写入所有设备的数据
            # 更新批号生成器的外部寄存器值
            if batch_number_generator and all_device_data:
                for device_id, device_values in all_device_data.items():
                    for reg_addr, reg_val in device_values.items():
                        batch_number_generator.update_external_register_value(device_id, reg_addr, reg_val)

            # 写入所有设备的数据
            for dev, result in zip(devices_to_sample, results):
                if isinstance(result, Exception):
                    continue

                points, error = result
                if error or not points:
                    continue

                # 检查停止状态：如果已请求停止，不再提交新的执行器任务
                if stop_event.is_set():
                    break

                key = (dev['ip'], dev['port'])
                template_id, field_mapping = state.get_device_config(dev['ip'], dev['port'])

                if template_id is None:
                    print(f"警告: 设备 {dev['ip']}:{dev['port']} 的配置未找到，可能正在热加载中")
                    continue

                if should_print_detail:
                    print(f"写入设备 {dev['ip']}:{dev['port']} 数据...")

                # 在线程池中执行同步DB写入，释放GIL让GUI线程得以响应
                loop = asyncio.get_event_loop()
                try:
                    success = await loop.run_in_executor(
                        None, lambda: write_to_tdengine_sync(
                            client, dev, points, template_id, field_mapping,
                            monitor, accumulation_manager, all_device_data, quiet_mode=quiet_mode
                        )
                    )
                except Exception as e:
                    success = False
                    total_errors += 1
                    logger.error(f"【采集器】设备 {dev['ip']}:{dev['port']} 写库异常: {e}", exc_info=True)
                    print(f"设备 {dev['ip']}:{dev['port']} 数据写入异常: {e}")
                    try:
                        _tbl = db_mod.get_device_table_name(dev)
                        aiops(
                            logger,
                            "write_fail",
                            level=logging.ERROR,
                            entity=_tbl,
                            table=_tbl,
                            ip=dev.get("ip"),
                            port=dev.get("port"),
                            stage="exception",
                            retryable=True,
                            code="write_exception",
                            error=str(e)[:200],
                        )
                    except Exception:
                        pass

                if success:
                    if should_print_detail:
                        print(f"设备 {dev['ip']}:{dev['port']} 数据写入成功")
                    # 数据新鲜度：记录最近一次成功写库
                    try:
                        state._last_write_ok_ts = time.time()
                        state._last_write_table = db_mod.get_device_table_name(dev)
                        state._last_write_points = len(points)
                    except Exception:
                        state._last_write_ok_ts = time.time()
                else:
                    if PROMETHEUS_AVAILABLE: monitor.increment_insert_failure()
                    print(f"设备 {dev['ip']}:{dev['port']} 数据写入失败")
            
            # 更新监控指标
            if PROMETHEUS_AVAILABLE:
                monitor.update_devices_online(online_devices)
                monitor.increment_cycles()
                monitor.collection_duration.observe(time.time() - cycle_start)
                monitor.update_metrics_history(time.time() - cycle_start, total_insert_points)

            cycle_time = time.time() - cycle_start
            if should_print_detail:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] 采集周期完成，耗时: {cycle_time:.3f}s, "
                      f"采样设备: {online_devices}/{len(devices_to_sample)}, "
                      f"读取点数: {total_read_points}, 存储点数: {total_insert_points}, 错误数: {total_errors}")

            # 运维宠物用真心跳：仅采集主循环在跑时周期性写入（默认 60s），失败不影响采集
            try:
                _hb_last = getattr(state, "_ops_pet_hb_last", 0.0)
                _hb_interval = float(getattr(state, "_ops_pet_hb_interval", 60.0) or 60.0)
                if time.time() - _hb_last >= max(10.0, _hb_interval):
                    mem_mb = None
                    try:
                        import psutil

                        mem_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 2)
                    except Exception:
                        pass
                    last_ok = float(getattr(state, "_last_write_ok_ts", 0) or 0)
                    lag_sec = round(time.time() - last_ok, 1) if last_ok > 0 else None
                    hb_info = {
                        "status": "running",
                        "devices": len(devices_to_sample),
                        "online": online_devices,
                        "cycle_ms": round(cycle_time * 1000, 1),
                        "read_points": total_read_points,
                        "insert_points": total_insert_points,
                        "errors": total_errors,
                        "last_write_ok_ts": last_ok or None,
                        "lag_sec": lag_sec,
                        "last_write_table": getattr(state, "_last_write_table", None),
                        "last_write_points": getattr(state, "_last_write_points", None),
                    }
                    if mem_mb is not None:
                        hb_info["memory_mb"] = mem_mb
                    logger.info("[心跳] 采集运行中 - %s", hb_info)
                    # 新鲜度独立事件（AI 易抽取；与心跳同频节流）
                    aiops(
                        logger,
                        "freshness",
                        last_write_ok=bool(last_ok),
                        lag_sec=lag_sec,
                        last_write_table=getattr(state, "_last_write_table", None),
                        last_write_points=getattr(state, "_last_write_points", None),
                        online=online_devices,
                        devices=len(devices_to_sample),
                    )
                    state._ops_pet_hb_last = time.time()
            except Exception as _hb_exc:  # noqa: BLE001
                logger.warning("[心跳] 记录状态失败: %s", _hb_exc)

            # 定期保存监控数据（内部按墙钟 >=60s 节流，避免 0.1s 采样时过频写监控表）
            if PROMETHEUS_AVAILABLE:
                monitor.save_all_metrics_to_db()

            # 等待一小段时间后继续检查（最小0.1秒）
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.1)
                # stop_event was set — exit loop
                break
            except asyncio.TimeoutError:
                pass

            # ✅ 定期连接池自愈：每50个周期清理空闲连接
            if quiet_cycle_counter % 50 == 0:
                try:
                    from .modbus_client import get_connection_pool
                    pool = get_connection_pool()
                    pool.cleanup_idle_connections()
                except Exception:
                    pass
            
    except KeyboardInterrupt:
        print("\n[关闭] 采集被用户中断（KeyboardInterrupt）")
    except asyncio.CancelledError:
        print("\n[关闭] 采集任务被取消（正常停止）")

    finally:
        # ---- 安全关闭顺序（协调式有序关闭） ----
        # 1. 标记停止，确保不再发起新采集
        stop_event.set()
        print("[关闭] 正在安全关闭...")

        # 2. 停止配置监测（不再触发热加载）
        if config_watcher:
            try:
                config_watcher.stop()
            except (OSError, RuntimeError) as e:
                print(f"[关闭] 停止配置监测出错: {e}")

        # 3. 停止表合并服务，等待在途合并完成（合并器使用独立DB连接，须先停）
        if table_merger:
            table_merger.stop()
        if table_merger_task:
            table_merger_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(table_merger_task), timeout=2.0)
                print("[关闭] 表合并任务已正常停止")
            except asyncio.TimeoutError:
                print("[关闭] 表合并任务停止超时(2s)，强制继续")
            except asyncio.CancelledError:
                print("[关闭] 表合并任务已取消")
            except (RuntimeError, OSError) as e:
                print(f"[关闭] 表合并任务停止出错: {e}")

        # 4. 关闭Modbus连接池（采集已停止，合并器已停止，现在安全关闭）
        try:
            from .modbus_client import get_connection_pool
            pool = get_connection_pool()
            if asyncio.get_event_loop().is_running():
                try:
                    await asyncio.wait_for(pool.close_all(), timeout=3.0)
                    print("[关闭] 连接池已异步关闭")
                except asyncio.TimeoutError:
                    print("[关闭] 连接池异步关闭超时(3s)，使用同步清理")
                    pool.close_all_sync()
                except asyncio.CancelledError:
                    print("[关闭] 连接池关闭被取消，使用同步清理")
                    pool.close_all_sync()
                except (OSError, RuntimeError) as e:
                    print(f"[关闭] 连接池异步关闭失败({type(e).__name__}): {e}")
                    pool.close_all_sync()
            else:
                print("[关闭] 事件循环已停止，同步清理连接池")
                pool.close_all_sync()
        except Exception as e:
            print(f"[关闭] 关闭Modbus连接池意外出错: {e}")

        # 5. 保存监控数据（最后一次落盘）— 带超时保护
        if batch_number_generator:
            if hasattr(batch_number_generator, "check_and_persist"):
                try:
                    batch_number_generator.check_and_persist(force=True)
                except Exception as e:
                    print(f"[关闭] 保存批号状态出错: {e}")
            if hasattr(batch_number_generator, "stop_persist_thread"):
                try:
                    batch_number_generator.stop_persist_thread()
                except Exception as e:
                    print(f"[关闭] 停止批号持久化线程出错: {e}")

        if PROMETHEUS_AVAILABLE:
            try:
                _safe_save_metrics(monitor, timeout=2.0)
            except Exception as e:
                print(f"[关闭] 保存监控数据出错: {e}")

        # 6. 关闭数据库连接（先停监控后台线程，再关DB连接）
        if PROMETHEUS_AVAILABLE:
            try:
                monitor.stop(timeout=2.0)
            except (OSError, RuntimeError, TimeoutError) as e:
                print(f"[关闭] 停止监控后台线程出错({type(e).__name__}): {e}")
            except Exception as e:
                print(f"[关闭] 停止监控后台线程意外出错: {e}")
        try:
            client.close()
        except (OSError, RuntimeError) as e:
            print(f"[关闭] 关闭采集数据库连接出错({type(e).__name__}): {e}")
        except Exception as e:
            print(f"[关闭] 关闭采集数据库连接意外出错: {e}")
        if monitor_db_client:
            try:
                monitor_db_client.close()
            except (OSError, RuntimeError) as e:
                print(f"[关闭] 关闭监控数据库连接出错({type(e).__name__}): {e}")
            except Exception as e:
                print(f"[关闭] 关闭监控数据库连接意外出错: {e}")
        print("[关闭] 系统已关闭")


def _safe_save_metrics(monitor, timeout: float = 2.0):
    """安全保存监控数据，带超时保护防止关闭时DB写入阻塞"""
    import threading
    result = [False]

    def _do_save():
        try:
            # force=True：关闭时忽略墙钟节流，确保最后一次落盘
            monitor.save_all_metrics_to_db(force=True)
            result[0] = True
        except TypeError:
            # 兼容旧 FakeMonitor / 无 force 参数实现
            try:
                monitor.save_all_metrics_to_db()
                result[0] = True
            except Exception as e:
                print(f"保存监控数据出错: {e}")
        except Exception as e:
            print(f"保存监控数据出错: {e}")

    try:
        t = threading.Thread(target=_do_save, daemon=True)
    except RuntimeError:
        # threading 模块可能已在解释器关闭过程中不可用
        print("[监控] 无法创建保存线程（解释器关闭中），跳过保存")
        return False
    t.start()
    t.join(timeout=timeout)
    if t.is_alive():
        print("⚠️ 监控数据保存超时，跳过")
    return result[0]


if __name__ == "__main__":
    try:
        import taos
        from pymodbus.client import AsyncModbusTcpClient
        asyncio.run(main())
    except ImportError as e:
        print(f"缺少依赖: {e}")
        print("请运行: pip install taos pymodbus prometheus-client psutil")
