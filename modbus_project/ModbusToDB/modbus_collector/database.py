import taos
import hashlib
import time
import threading
import logging
import math
from collections import defaultdict

try:
    import prometheus_client

    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False

from .utils import clean_field_name, validate_sql_identifier
from .processing.conversion import ConversionProcessor
from .processing.calculation import apply_calculation, get_calculation_columns

# 移除重复导入
# from .processing.calculation import apply_calculation, get_calculation_columns

# 获取模块级 logger
logger = logging.getLogger("ModbusTool.database")

# 数据库事件回调（用于GUI状态通知）
_database_event_callback = None

def set_database_event_callback(callback):
    """设置数据库事件回调函数，用于向GUI通知数据库状态变化"""
    global _database_event_callback
    _database_event_callback = callback

def _emit_database_event(event):
    """触发数据库事件通知（同时写入日志）"""
    # 所有事件均写入日志，不依赖 UI 回调
    msg = event.get('message', str(event))
    event_type = event.get('type', 'unknown')
    if event_type == 'connection_failed':
        logger.error(f"【数据库事件】{msg}")
    elif event_type == 'connection_retry':
        logger.warning(f"【数据库事件】{msg}")
    else:
        logger.info(f"【数据库事件】{msg}")

    # 通知 UI（如果回调已设置）
    if _database_event_callback:
        try:
            _database_event_callback(event)
        except Exception:
            pass

TDENGINE_EXCEPTIONS = (
    OSError,
    RuntimeError,
    AttributeError,
    ConnectionError,
    TimeoutError,
    getattr(taos, "Error", RuntimeError),
)


class TDengineClient:
    """TDengine 数据库客户端（线程安全版本）

    解决的问题：
    1. 多线程环境下连接和游标的线程安全
    2. 自动重连和健康检查
    3. SQL执行重试机制
    """

    def __init__(
        self,
        host,
        port=6030,
        user="root",
        password="CHANGE_ME",
        database="modbusdb",
        max_retries=3,
        reconnect_delay=1.0,
        health_check_interval=30,
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.conn = None
        self.cursor = None
        self.created_templates = set()
        self.created_tables = set()  # 缓存已创建的子表，避免每次写入都执行CREATE TABLE
        self.max_retries = max_retries
        self.reconnect_delay = reconnect_delay
        self.health_check_interval = health_check_interval
        self.last_health_check = 0
        self.is_connected = False
        # 添加线程锁，保护所有数据库操作
        self._lock = threading.RLock()  # 使用可重入锁，允许同一线程多次获取锁

    def connect(self):
        """连接数据库，支持重试机制（线程安全）。

        不带 database 参数连接，以便在数据库尚不存在时也能成功连接。
        数据库的 CREATE / USE 由调用方显式执行。
        """
        with self._lock:  # 线程安全保护
            retry_count = 0
            last_error = None

            while retry_count < self.max_retries:
                try:
                    self.conn = taos.connect(
                        host=self.host,
                        port=self.port,
                        user=self.user,
                        password=self.password,
                        timeout=10,
                    )
                    self.cursor = self.conn.cursor()
                    self.is_connected = True
                    self.last_health_check = time.time()

                    # 测试连接是否有效
                    try:
                        self.cursor.execute("SELECT 1")
                        logger.info(f"【数据库】TDengine 连接成功: {self.host}:{self.port}")
                        return True
                    except TDENGINE_EXCEPTIONS as e:
                        logger.error(f"【数据库】TDengine 连接测试失败: {e}")
                        self._cleanup()
                        last_error = e

                except TDENGINE_EXCEPTIONS as e:
                    logger.error(
                        f"【数据库】TDengine 连接失败 (尝试 {retry_count + 1}/{self.max_retries}): {e}"
                    )
                    _emit_database_event({
                        'type': 'connection_retry',
                        'message': f'TDengine 连接失败 ({retry_count + 1}/{self.max_retries}): {e}，正在重试...',
                        'host': self.host,
                        'port': self.port,
                    })
                    last_error = e
                    self._cleanup()

                retry_count += 1
                if retry_count < self.max_retries:
                    delay = self.reconnect_delay * (2 ** (retry_count - 1))  # 指数退避
                    logger.warning(f"【数据库】等待 {delay:.1f} 秒后重试...")
                    time.sleep(delay)

            self.is_connected = False
            logger.critical(f"【数据库】TDengine 连接彻底失败，已达最大重试次数 {self.max_retries}")
            _emit_database_event({
                'type': 'connection_failed',
                'message': f'TDengine 连接彻底失败 ({self.host}:{self.port})，已重试 {self.max_retries} 次',
                'host': self.host,
                'port': self.port,
            })
            return False

    def _cleanup(self):
        """清理连接资源（内部方法，调用前需已持有锁）"""
        try:
            if self.cursor:
                self.cursor.close()
        except TDENGINE_EXCEPTIONS as e:
            logger.warning(f"【数据库】Database cursor cleanup failed: {e}")
        try:
            if self.conn:
                self.conn.close()
        except TDENGINE_EXCEPTIONS as e:
            logger.warning(f"【数据库】Database connection cleanup failed: {e}")
        self.cursor = None
        self.conn = None

    def clear_table_cache(self):
        """清理表和模板缓存（重连后调用）"""
        with self._lock:
            old_tables_count = len(self.created_tables)
            old_templates_count = len(self.created_templates)
            self.created_tables.clear()
            self.created_templates.clear()
            if old_tables_count > 0 or old_templates_count > 0:
                logger.info(
                    f"【数据库】清理缓存: {old_tables_count} 个子表, {old_templates_count} 个模板"
                )

    def is_alive(self):
        """检查连接是否存活（线程安全）"""
        with self._lock:  # 线程安全保护
            if not self.is_connected or not self.cursor:
                return False

            # 检查是否需要执行健康检查
            current_time = time.time()
            if current_time - self.last_health_check < self.health_check_interval:
                return True

            # 执行健康检查
            try:
                self.cursor.execute("SELECT 1")
                self.cursor.fetchone()
                self.last_health_check = current_time
                return True
            except TDENGINE_EXCEPTIONS as e:
                logger.warning(f"【数据库】TDengine 健康检查失败: {e}")
                self.is_connected = False
                return False

    def ensure_connected(self):
        """确保连接可用，如果不可用则尝试重连（线程安全）"""
        with self._lock:  # 线程安全保护
            if self.is_alive():
                return True

            logger.warning("【数据库】TDengine 连接已断开，尝试重新连接...")
            # ✅ 修复：重连前清理表缓存，防止表结构变更后使用旧缓存
            self.clear_table_cache()
            return self.connect()

    def execute(self, sql, max_retries=None):
        """执行SQL语句，支持自动重连和重试机制（线程安全）

        Args:
            sql: SQL语句
            max_retries: 最大重试次数，默认使用类的 max_retries 配置

        Returns:
            bool: 执行是否成功
        """
        if max_retries is None:
            max_retries = self.max_retries

        with self._lock:  # 线程安全保护
            retry_count = 0
            last_error = None

            while retry_count < max_retries:
                # 确保连接可用（注意：这里不能再调用 ensure_connected，因为已经持有锁）
                # 直接检查连接状态
                if not self.is_connected or not self.cursor:
                    if not self.connect():
                        logger.error(f"【数据库】SQL执行失败: 无法连接到数据库")
                        return False

                try:
                    self.cursor.execute(sql)
                    return True

                except TDENGINE_EXCEPTIONS as e:
                    last_error = e
                    error_msg = str(e).lower()

                    # 判断是否是连接相关的错误
                    is_connection_error = any(
                        keyword in error_msg
                        for keyword in [
                            "connection",
                            "connect",
                            "network",
                            "timeout",
                            "broken",
                            "socket",
                            "closed",
                            "disconnected",
                        ]
                    )

                    if is_connection_error:
                        logger.error(
                            f"【数据库】SQL执行失败 (连接错误，尝试 {retry_count + 1}/{max_retries}): {e}"
                        )
                        self.is_connected = False  # 标记连接失效
                        self._cleanup()  # 清理失效连接
                    else:
                        logger.error(f"【数据库】SQL执行失败 (非连接错误): {e}")
                        # 非连接错误直接返回
                        return False

                retry_count += 1
                if retry_count < max_retries:
                    delay = self.reconnect_delay * (2 ** (retry_count - 1))  # 指数退避
                    logger.warning(f"【数据库】等待 {delay:.1f} 秒后重试...")
                    time.sleep(delay)

            logger.critical(f"【数据库】SQL执行彻底失败，已达最大重试次数 {max_retries}")
            logger.critical(f"【数据库】最后错误: {last_error}")
            return False

    def create_database(self):
        validate_sql_identifier(self.database)
        sql = f"CREATE DATABASE IF NOT EXISTS {self.database} PRECISION 'ms' KEEP 3650"
        return self.execute(sql)

    def use_database(self):
        validate_sql_identifier(self.database)
        return self.execute(f"USE {self.database}")

    def create_stable_if_not_exists(self, template_id, fields_def, tags_def):
        if template_id in self.created_templates:
            return True
        validate_sql_identifier(template_id)
        sql = f"""CREATE STABLE IF NOT EXISTS {template_id} (
    ts TIMESTAMP,
    {fields_def}
) TAGS (
    {tags_def}
)"""
        logger.info(f"【数据库】创建超级表: {template_id}")
        if self.execute(sql):
            self.created_templates.add(template_id)
            logger.info(f"【数据库】超级表 {template_id} 创建成功")
            return True
        logger.error(f"【数据库】超级表 {template_id} 创建失败")
        return False

    def create_table_if_not_exists(self, table_name, template_id, tag_values):
        if table_name in self.created_tables:
            return True
        validate_sql_identifier(table_name)
        validate_sql_identifier(template_id)
        sql = f"CREATE TABLE IF NOT EXISTS {table_name} USING {template_id} TAGS ({', '.join(tag_values)})"
        logger.info(f"【数据库】创建子表: {table_name}")
        result = self.execute(sql)
        if result:
            self.created_tables.add(table_name)
        return result

    def close(self):
        """关闭数据库连接（线程安全）"""
        with self._lock:  # 线程安全保护
            self.is_connected = False
            try:
                if self.cursor:
                    self.cursor.close()
                    logger.info("【数据库】TDengine cursor 已关闭")
            except TDENGINE_EXCEPTIONS as e:
                logger.warning(f"【数据库】关闭 cursor 时出错: {e}")

            try:
                if self.conn:
                    self.conn.close()
                    logger.info("【数据库】TDengine 连接已关闭")
            except TDENGINE_EXCEPTIONS as e:
                logger.warning(f"【数据库】关闭连接时出错: {e}")

            self.cursor = None
            self.conn = None

    def __enter__(self):
        """支持上下文管理器"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """支持上下文管理器"""
        self.close()
        return False


def generate_template_id(registers):
    """
    生成模板ID，保留配置文件中的寄存器顺序。
    用户可在配置工具中通过拖拽调整列顺序，调整后会生成新的模板ID。
    """
    # 保持配置文件中的寄存器顺序，不进行排序
    parts = []
    for idx, r in enumerate(registers):
        name = r.get("name", f"reg_{r['address']}")
        # 包含顺序索引，确保不同顺序生成不同的模板ID
        part = f"{idx}:{r['address']}:{name}:{r['type']}"
        if r["type"] in ("STRING", "RAW_BYTES"):
            part += f":{r.get('length', 1)}"
        parts.append(part)
    template_str = "|".join(parts)
    hash_id = hashlib.sha1(template_str.encode()).hexdigest()[:8]
    return f"template_{hash_id}"


def _clean_sql_name(name, fallback):
    clean = clean_field_name(str(name if name not in (None, "") else fallback)).strip("_")
    if not clean:
        clean = clean_field_name(str(fallback)).strip("_")
    if clean and clean[0].isdigit():
        clean = f"f_{clean}"
    validate_sql_identifier(clean)
    return clean


def get_device_table_name(device_config):
    ip = device_config.get("ip", "0.0.0.0")
    port = device_config.get("port", 502)
    raw_name = device_config.get("device_name") or f"d_{str(ip).replace('.', '_')}_{port}"
    table_name = _clean_sql_name(raw_name, f"d_{str(ip).replace('.', '_')}_{port}")
    if table_name.startswith("d_"):
        table_name = _clean_sql_name(table_name[2:], table_name)
    return table_name.lower()


# ✅ 支持原始字段（批号字段放在第二列，TS之后）
def build_tdengine_fields(registers, batch_config=None):
    fields = []

    # 先添加批号字段（如果配置了批号生成）- 放在第一列
    if batch_config and batch_config.get("enabled", False):
        batch_field_name = batch_config.get("batch_field_name", "batch_number")
        clean_batch_name = _clean_sql_name(batch_field_name, "batch_number")
        # 批号字段为NCHAR类型，长度根据格式自动选择
        fields.append(f"{clean_batch_name} NCHAR(100)")

    # 然后添加寄存器字段
    for r in registers:
        field_name = r.get("name", f"reg_{r['address']}")
        clean_name = clean_field_name(field_name)
        rtype = r["type"].upper()

        # 检查是否有转换配置
        has_conversion = False
        if "conversion" in r:
            conv = r["conversion"]
            has_conversion = bool(
                conv.get("scaling")
                or conv.get("encoding_conversion")
                or conv.get("value_mapping")
            )

        storage_config = r.get("conversion", {}).get("storage", {})
        value_column = _clean_sql_name(storage_config.get("value_column"), f"{clean_name}_value") if storage_config.get("value_column") else None

        # 确定主字段名称和类型
        # 只有当 value_column 与原始字段名不同时，才使用专门的转换值列
        has_separate_value_column = (
            has_conversion and value_column and value_column != clean_name
        )

        if has_separate_value_column:
            # 有转换配置且有专门的转换值列名：主字段使用转换值列名
            primary_field_name = value_column
            # 转换后的值通常使用 DOUBLE 或 NCHAR 类型
            if r.get("conversion", {}).get("value_mapping"):
                # 值映射：转换后是字符串
                fields.append(f"{primary_field_name} NCHAR(255)")
            elif r.get("conversion", {}).get("scaling"):
                # 缩放转换：转换后是双精度浮点数（避免单精度精度丢失）
                fields.append(f"{primary_field_name} DOUBLE")
            elif r.get("conversion", {}).get("encoding_conversion"):
                # 编码转换：转换后是字符串
                length = r.get("length", 1)
                nchar_len = length * 2
                fields.append(f"{primary_field_name} NCHAR({nchar_len})")
            else:
                # 默认使用原始类型
                fields.append(f"{primary_field_name} DOUBLE")
        else:
            # 无转换配置或未指定转换值列：主字段使用原始字段名
            primary_field_name = clean_name
            # 检查是否有缩放/偏移转换
            has_scaling = False
            if "conversion" in r:
                conv = r["conversion"]
                if "scaling" in conv:
                    scaling = conv["scaling"]
                    # 支持 'multiplier' 和 'factor' 两种字段名
                    factor = scaling.get("multiplier", scaling.get("factor", 1.0))
                    offset = scaling.get("offset", 0.0)
                    if factor != 1.0 or offset != 0.0:
                        has_scaling = True

            if rtype == "BOOL":
                fields.append(f"{primary_field_name} BOOL")
            elif rtype in ("INT16", "UINT16"):
                # INT16/UINT16 如果有缩放转换，存为DOUBLE（避免单精度精度丢失）
                if has_scaling:
                    fields.append(f"{primary_field_name} DOUBLE")
                else:
                    fields.append(f"{primary_field_name} BIGINT")
            elif rtype in ("INT32", "UINT32"):
                # INT32/UINT32 如果有缩放转换，存为DOUBLE
                if has_scaling:
                    fields.append(f"{primary_field_name} DOUBLE")
                else:
                    fields.append(f"{primary_field_name} BIGINT")
            elif rtype == "FLOAT32":
                fields.append(f"{primary_field_name} DOUBLE")
            elif rtype == "FLOAT64":
                fields.append(f"{primary_field_name} DOUBLE")
            elif rtype in ("STRING", "RAW_BYTES"):
                length = r.get("length", 1)
                nchar_len = length * 2
                fields.append(f"{primary_field_name} NCHAR({nchar_len})")
            else:
                fields.append(f"{primary_field_name} DOUBLE")

        # 原始字段（如果需要）
        if storage_config.get("store_raw", False):
            raw_col = _clean_sql_name(storage_config.get("raw_column"), f"{clean_name}_raw")
            if rtype == "BOOL":
                fields.append(f"{raw_col} BOOL")
            elif rtype in ("INT16", "UINT16", "INT32", "UINT32"):
                fields.append(f"{raw_col} BIGINT")
            elif rtype == "FLOAT32":
                fields.append(f"{raw_col} DOUBLE")
            elif rtype == "FLOAT64":
                fields.append(f"{raw_col} DOUBLE")
            elif rtype in ("STRING", "RAW_BYTES"):
                length = r.get("length", 1)
                nchar_len = length * 2
                fields.append(f"{raw_col} NCHAR({nchar_len})")
            else:
                fields.append(f"{raw_col} DOUBLE")

        # 累加字段（如果配置了累加功能）
        accumulation_config = r.get("accumulation", {})
        if accumulation_config.get("enabled", False):
            acc_col = _clean_sql_name(accumulation_config.get("column_name"), f"{clean_name}_cumulative")
            # 累加字段使用DOUBLE类型以支持小数和大数值
            fields.append(f"{acc_col} DOUBLE")

        # 四则运算结果字段（如果配置了四则运算）
        calculation_config = r.get("calculation", {})
        if calculation_config.get("operations"):
            result_field = calculation_config.get("result_field")
            if result_field:
                clean_result_name = _clean_sql_name(result_field, f"{clean_name}_calc")
                # 运算结果使用DOUBLE类型
                fields.append(f"{clean_result_name} DOUBLE")

    return ", ".join(fields)


def build_tdengine_tags():
    tags = [
        "device_id NCHAR(64)",
        "ip_addr NCHAR(15)",
        "port_num INT",
        "device_name NCHAR(64)",
        "device_type NCHAR(32)",
        "location NCHAR(64)",
        "description NCHAR(255)",
        "manufacturer NCHAR(64)",
        "model NCHAR(64)",
        "protocol NCHAR(32)",
        "group_name NCHAR(64)",
    ]
    return ", ".join(tags)


def get_device_tags(device_config):
    ip = device_config.get("ip", "0.0.0.0")
    port = device_config.get("port", 502)
    device_id = f"{ip}_{port}"

    def escape_sql_str(value, default):
        if not value:
            value = default
        return value.replace("'", "''")

    # 转义 device_id 和 IP 地址以防止 SQL 注入
    device_id_escaped = escape_sql_str(device_id, device_id)
    ip_escaped = escape_sql_str(ip, "0.0.0.0")
    device_name = escape_sql_str(device_config.get("device_name", device_id), device_id)
    device_type = escape_sql_str(device_config.get("device_type", "unknown"), "unknown")
    location = escape_sql_str(device_config.get("location", "unknown"), "unknown")
    description = escape_sql_str(
        device_config.get("description", "Modbus设备"), "Modbus设备"
    )
    manufacturer = escape_sql_str(
        device_config.get("manufacturer", "unknown"), "unknown"
    )
    model = escape_sql_str(device_config.get("model", "unknown"), "unknown")
    protocol = escape_sql_str(device_config.get("protocol", "ModbusTCP"), "ModbusTCP")
    group_name = escape_sql_str(device_config.get("group_name", "default"), "default")
    return [
        f"'{device_id_escaped}'",
        f"'{ip_escaped}'",
        str(port),
        f"'{device_name}'",
        f"'{device_type}'",
        f"'{location}'",
        f"'{description}'",
        f"'{manufacturer}'",
        f"'{model}'",
        f"'{protocol}'",
        f"'{group_name}'",
    ]


def get_field_mapping(registers, batch_config=None):
    field_mapping = {}
    for r in registers:
        field_name = r.get("name", f"reg_{r['address']}")
        clean_name = clean_field_name(field_name)
        entry = [clean_name]

        # 检查是否有转换配置
        has_conversion = False
        if "conversion" in r:
            conv = r["conversion"]
            has_conversion = bool(
                conv.get("scaling")
                or conv.get("encoding_conversion")
                or conv.get("value_mapping")
            )

        # 如果有转换配置，调整列顺序：
        # 1. 转换后的值列（如果有 value_column 配置且与原始字段名不同）
        # 2. 原始值列（如果 store_raw=True）
        # 否则：
        # 1. 主字段（原始值/转换值）
        storage_config = r.get("conversion", {}).get("storage", {})
        value_column = _clean_sql_name(storage_config.get("value_column"), f"{clean_name}_value") if storage_config.get("value_column") else None

        # 只有当 value_column 与原始字段名不同时，才使用专门的转换值列
        if has_conversion and value_column and value_column != clean_name:
            # 有转换配置且有专门的转换值列名：主字段存储转换值，额外添加原始值列
            entry[0] = value_column  # 主字段改为转换值列

            if storage_config.get("store_raw", False):
                raw_col = _clean_sql_name(storage_config.get("raw_column"), f"{clean_name}_raw")
                entry.append(raw_col)
        else:
            # 无转换配置或未指定转换值列：主字段保持原逻辑
            if storage_config.get("store_raw", False):
                raw_col = _clean_sql_name(storage_config.get("raw_column"), f"{clean_name}_raw")
                entry.append(raw_col)

        # 添加累加列
        accumulation_config = r.get("accumulation", {})
        if accumulation_config.get("enabled", False):
            acc_col = _clean_sql_name(accumulation_config.get("column_name"), f"{clean_name}_cumulative")
            # 将累加列名存储在单独的键中
            if "accumulation_column" not in entry:
                entry.append(acc_col)

        field_mapping[r["address"]] = entry

    # 添加批号字段映射（如果配置了批号生成）
    if batch_config and batch_config.get("enabled", False):
        batch_field_name = batch_config.get("batch_field_name", "batch_number")
        clean_batch_name = _clean_sql_name(batch_field_name, "batch_number")
        field_mapping["batch_number"] = [clean_batch_name]

    return field_mapping


def get_external_device_latest_batch(
    client, external_ip, external_port, batch_field_name
):
    """查询外部设备的最新批号

    Args:
        client: TDengine客户端
        external_ip: 外部设备IP
        external_port: 外部设备端口
        batch_field_name: 批号字段名

    Returns:
        最新批号值，如果查询失败返回None
    """
    try:
        # 尝试多种表名格式
        # 1. 首先尝试使用设备IP格式（旧格式）
        device_id = f"{external_ip}_{external_port}".replace(".", "_").replace(":", "_")

        # 2. 尝试简化的表名映射
        # 常见设备IP到表名的映射
        ip_to_table = {
            "192.0.2.100": "cp5_1",
            "192.0.2.101": "cp5_2",
            "192.0.2.102": "cp5_3",
            "192.0.2.103": "cp3",
            "192.0.2.104": "ssp1",
            "192.0.2.105": "ssp2",
            "192.0.2.107": "pbp1",
            "192.0.2.106": "pbp2",
            "192.0.2.211": "thf",
        }

        # 3. 构建可能的表名列表
        possible_tables = [
            f"d_{device_id}",  # 旧格式: d_192_168_0_107_502
            ip_to_table.get(external_ip),  # 简化格式: pbp1
        ]

        # 过滤掉 None 值
        possible_tables = [t for t in possible_tables if t is not None]

        # 4. 尝试每个可能的表名
        for table_name in possible_tables:
            try:
                validate_sql_identifier(batch_field_name)
                validate_sql_identifier(table_name)
                sql = f"SELECT `{batch_field_name}` FROM `{table_name}` ORDER BY ts DESC LIMIT 1"
                client.cursor.execute(sql)
                result = client.cursor.fetchone()

                if result and len(result) > 0:
                    batch_value = result[0]
                    return batch_value

            except Exception as e:
                # 这个表名不存在或查询失败，尝试下一个
                continue

        return None

    except Exception as e:
        logger.error(f"【数据库】查询外部设备批号失败: {external_ip}:{external_port}, 错误: {e}")
        return None


def query_latest_batch_info(
    client, sub_table_name, batch_field_name, trigger_field_name=None
):
    """查询设备子表的最新一条有效批号记录，用于重启后恢复批号状态

    改进逻辑：
    1. 优先查询最近一条批号字段非空的记录（而非仅查最新一条）
    2. 如果触发字段不存在或为空，允许降级恢复（仅恢复批号）
    3. 对表不存在、列不存在、数据为空等情况分别做显式容错和日志

    Args:
        client: TDengine客户端
        sub_table_name: 子表名称
        batch_field_name: 批号字段名（已清洗）
        trigger_field_name: 触发寄存器字段名（已清洗），可选

    Returns:
        (last_batch_id, last_trigger_value, restore_mode) 元组
        - restore_mode: 'full' | 'batch_only' | 'failed'
        - 查询失败返回 (None, None, 'failed')
    """
    restore_mode = "failed"

    try:
        if not client.ensure_connected():
            logger.warning(f"【数据库】[批号恢复] 表 {sub_table_name}: 数据库连接失败")
            return None, None, "failed"

        # 第一步：检查表是否存在
        try:
            check_sql = f"SELECT COUNT(*) FROM `{sub_table_name}` LIMIT 1"
            client.cursor.execute(check_sql)
            count_result = client.cursor.fetchone()
            if not count_result or count_result[0] == 0:
                logger.info(f"【数据库】[批号恢复] 表 {sub_table_name}: 表为空，无历史数据")
                return None, None, "failed"
        except Exception as e:
            error_msg = str(e).lower()
            if "table" in error_msg and (
                "not exist" in error_msg
                or "does not exist" in error_msg
                or "undefined" in error_msg
            ):
                logger.info(f"【数据库】[批号恢复] 表 {sub_table_name}: 表不存在（首次运行或表名变更）")
            else:
                logger.error(f"【数据库】[批号恢复] 表 {sub_table_name}: 检查表存在性失败 - {e}")
            return None, None, "failed"

        # 第二步：检查批号列是否存在
        try:
            col_check_sql = (
                f"SELECT `{batch_field_name}` FROM `{sub_table_name}` LIMIT 1"
            )
            client.cursor.execute(col_check_sql)
            client.cursor.fetchone()
        except Exception as e:
            error_msg = str(e).lower()
            if (
                "column" in error_msg
                or "invalid" in error_msg
                or "undefined" in error_msg
            ):
                logger.warning(
                    f"【数据库】[批号恢复] 表 {sub_table_name}: 批号列 '{batch_field_name}' 不存在（模板变更？）"
                )
            else:
                logger.error(f"【数据库】[批号恢复] 表 {sub_table_name}: 检查批号列失败 - {e}")
            return None, None, "failed"

        # 第三步：查询最近一条批号非空的记录
        # 使用 WHERE 条件过滤空值，确保拿到有效批号
        last_batch_id = None
        last_trigger_value = None

        # 尝试查询带触发字段的完整记录
        if trigger_field_name:
            try:
                # 优先尝试同时获取批号和触发值
                sql_full = f"""SELECT `{batch_field_name}`, `{trigger_field_name}` 
                               FROM `{sub_table_name}` 
                               WHERE `{batch_field_name}` IS NOT NULL 
                                 AND `{batch_field_name}` != '' 
                               ORDER BY ts DESC LIMIT 1"""
                client.cursor.execute(sql_full)
                result = client.cursor.fetchone()

                if result and len(result) >= 1 and result[0]:
                    # ✅ 修复：严格清洗批号，去除 TDengine NCHAR 缓冲区残留
                    import re

                    raw_batch = str(result[0])
                    # 去除 null 字符和尾部空白
                    cleaned = raw_batch.rstrip("\x00").strip()
                    # 严格提取格式：YYYYMMDD_XXXXX（8位日期 + 下划线 + 5位序号）
                    match = re.match(r"^(\d{8}_\d{5})", cleaned)
                    if match:
                        last_batch_id = match.group(1)
                    else:
                        # 如果格式不匹配，尝试提取前14个字符
                        logger.warning(
                            f"【数据库】[批号清洗警告] 批号格式异常: '{raw_batch[:30]}...'，尝试提取有效部分"
                        )
                        last_batch_id = cleaned[:14] if len(cleaned) >= 14 else cleaned

                    last_trigger_value = result[1] if len(result) > 1 else None

                    if last_trigger_value is not None:
                        restore_mode = "full"
                        logger.info(
                            f"【数据库】[批号恢复] 表 {sub_table_name}: 完整恢复 batch_id={last_batch_id}, trigger={last_trigger_value}"
                        )
                    else:
                        restore_mode = "batch_only"
                        logger.info(
                            f"【数据库】[批号恢复] 表 {sub_table_name}: 部分恢复（触发值为空）batch_id={last_batch_id}"
                        )

                    return last_batch_id, last_trigger_value, restore_mode

            except Exception as e:
                error_msg = str(e).lower()
                if (
                    "column" in error_msg
                    or "invalid" in error_msg
                    or "undefined" in error_msg
                ):
                    # 触发字段不存在，降级到仅查询批号
                    logger.warning(
                        f"【数据库】[批号恢复] 表 {sub_table_name}: 触发列 '{trigger_field_name}' 不存在，降级恢复"
                    )
                else:
                    logger.warning(
                        f"【数据库】[批号恢复] 表 {sub_table_name}: 完整查询失败 - {e}，尝试降级恢复"
                    )

        # 降级查询：仅查询批号字段
        try:
            sql_batch_only = f"""SELECT `{batch_field_name}` 
                                 FROM `{sub_table_name}` 
                                 WHERE `{batch_field_name}` IS NOT NULL 
                                   AND `{batch_field_name}` != '' 
                                 ORDER BY ts DESC LIMIT 1"""
            client.cursor.execute(sql_batch_only)
            result = client.cursor.fetchone()

            if result and len(result) > 0 and result[0]:
                # ✅ 修复：严格清洗批号（降级查询路径）
                import re

                raw_batch = str(result[0])
                cleaned = raw_batch.rstrip("\x00").strip()
                match = re.match(r"^(\d{8}_\d{5})", cleaned)
                if match:
                    last_batch_id = match.group(1)
                else:
                    logger.warning(f"【数据库】[批号清洗警告] 降级查询批号格式异常: '{raw_batch[:30]}...'")
                    last_batch_id = cleaned[:14] if len(cleaned) >= 14 else cleaned

                restore_mode = "batch_only"
                logger.info(
                    f"【数据库】[批号恢复] 表 {sub_table_name}: 仅批号恢复 batch_id={last_batch_id}（无触发基线）"
                )
                return last_batch_id, None, restore_mode
            else:
                logger.info(f"【数据库】[批号恢复] 表 {sub_table_name}: 所有历史批号均为空")
                return None, None, "failed"

        except Exception as e:
            logger.error(f"【数据库】[批号恢复] 表 {sub_table_name}: 批号查询失败 - {e}")
            return None, None, "failed"

    except Exception as e:
        logger.critical(f"【数据库】[批号恢复] 表 {sub_table_name}: 未预期的错误 - {e}")
        return None, None, "failed"


def write_to_tdengine_sync(
    client,
    device_config,
    points,
    template_id,
    field_mapping,
    monitor=None,
    accumulation_manager=None,
    all_device_values=None,
    quiet_mode=False,
):
    """写入数据到TDengine

    Args:
        client: TDengine客户端
        device_config: 设备配置
        points: 数据点列表
        template_id: 模板ID
        field_mapping: 字段映射
        monitor: 监控器（可选）
        accumulation_manager: 累加管理器（可选）
        all_device_values: 所有设备的最新值，用于跨设备重置检查，格式: {device_id: {address: value}}
        quiet_mode: 安静模式，减少print输出
    """
    if not points:
        return True

    ip = device_config.get("ip")
    port = device_config.get("port")
    registers = device_config.get("registers", [])

    # 如果提供了所有设备的值，先更新累加管理器中的外部设备寄存器值
    if accumulation_manager and all_device_values:
        for ext_device_id, ext_regs in all_device_values.items():
            for ext_addr, ext_val in ext_regs.items():
                accumulation_manager.update_external_register_value(
                    ext_device_id, ext_addr, ext_val
                )

    if not ip or not port:
        logger.error("【数据库】设备配置缺少IP或端口")
        return False
    if not registers:
        logger.error("【数据库】设备配置缺少寄存器列表")
        return False

    # 使用 device_name 生成子表名，去除特殊字符和尾部下划线、前缀d_
    table_name = get_device_table_name(device_config)
    device_id = f"{ip}_{port}"

    batch_config = device_config.get("batch_number_generator", {})
    fields_def = build_tdengine_fields(registers, batch_config)
    tags_def = build_tdengine_tags()

    if not client.create_stable_if_not_exists(template_id, fields_def, tags_def):
        if monitor and PROMETHEUS_AVAILABLE:
            monitor.increment_insert_failure()
        try:
            from .aiops_log import aiops

            aiops(
                logger,
                "write_fail",
                level=logging.ERROR,
                entity=table_name,
                table=table_name,
                ip=ip,
                port=port,
                stage="create_stable",
                retryable=True,
                code="stable_create_failed",
            )
        except Exception:
            pass
        return False

    tag_values = get_device_tags(device_config)
    if not client.create_table_if_not_exists(table_name, template_id, tag_values):
        if monitor and PROMETHEUS_AVAILABLE:
            monitor.increment_insert_failure()
        try:
            from .aiops_log import aiops

            aiops(
                logger,
                "write_fail",
                level=logging.ERROR,
                entity=table_name,
                table=table_name,
                ip=ip,
                port=port,
                stage="create_table",
                retryable=True,
                code="table_create_failed",
            )
        except Exception:
            pass
        return False

    # 按时间戳分组
    ts_groups = defaultdict(dict)
    ts_batch_numbers = defaultdict(dict)  # 存储每个时间戳对应的批号
    for p in points:
        ts_groups[p["ts"]][p["reg_address"]] = p["value"]
        # 存储批号信息
        if "batch_number" in p:
            ts_batch_numbers[p["ts"]]["batch_number"] = p["batch_number"]

    # 构建完整字段列表（顺序必须与 build_tdengine_fields 一致）
    all_field_names = []

    # 先添加批号字段名（第一列）
    if batch_config and batch_config.get("enabled", False):
        batch_field_name = batch_config.get("batch_field_name", "batch_number")
        clean_batch_name = _clean_sql_name(batch_field_name, "batch_number")
        all_field_names.append(clean_batch_name)

    # 再添加寄存器字段名
    for r in registers:
        field_name = r.get("name", f"reg_{r['address']}")
        clean_name = clean_field_name(field_name)

        # 检查是否有转换配置
        has_conversion = False
        if "conversion" in r:
            conv = r["conversion"]
            has_conversion = bool(
                conv.get("scaling")
                or conv.get("encoding_conversion")
                or conv.get("value_mapping")
            )

        storage_config = r.get("conversion", {}).get("storage", {})
        value_column = _clean_sql_name(storage_config.get("value_column"), f"{clean_name}_value") if storage_config.get("value_column") else None

        # 确定主字段名称
        # 只有当 value_column 与原始字段名不同时，才使用专门的转换值列
        if has_conversion and value_column and value_column != clean_name:
            # 有转换配置且有专门的转换值列名：主字段使用转换值列名
            all_field_names.append(value_column)
        else:
            # 无转换配置或未指定转换值列：主字段使用原始字段名
            all_field_names.append(clean_name)

        # 添加原始值列
        if storage_config.get("store_raw", False):
            raw_col = _clean_sql_name(storage_config.get("raw_column"), f"{clean_name}_raw")
            all_field_names.append(raw_col)

        # 添加累加字段名
        accumulation_config = r.get("accumulation", {})
        if accumulation_config.get("enabled", False):
            acc_col = _clean_sql_name(accumulation_config.get("column_name"), f"{clean_name}_cumulative")
            all_field_names.append(acc_col)

        # 添加四则运算结果字段名
        calculation_config = r.get("calculation", {})
        if calculation_config.get("operations"):
            result_field = calculation_config.get("result_field")
            if result_field:
                clean_result_name = _clean_sql_name(result_field, f"{clean_name}_calc")
                all_field_names.append(clean_result_name)

    insert_values = []
    for ts, reg_vals in ts_groups.items():
        row = [str(ts)]

        # 先添加批号字段值（第二列，TS之后）
        # ✅ 修复：对批号进行SQL转义，防止SQL注入
        if batch_config and batch_config.get("enabled", False):
            batch_number = ts_batch_numbers[ts].get("batch_number", "NULL")
            if batch_number != "NULL" and batch_number is not None:
                # 转义单引号，防止SQL注入
                escaped_batch = str(batch_number).replace("'", "''")
                batch_val = f"'{escaped_batch}'"
            else:
                batch_val = "NULL"
            row.append(batch_val)

        # 构建完整的数据点字典（包含所有寄存器的转换后值，用于四则运算）
        data_point = {}
        for r in registers:
            addr = r["address"]
            field_name = r.get("name", f"reg_{addr}")
            val = reg_vals.get(addr)

            if val is not None:
                if "conversion" in r:
                    converted_val = ConversionProcessor.process_value(
                        val, r, r["conversion"]
                    )
                else:
                    converted_val = val
                data_point[field_name] = converted_val

        # 第一步：先执行所有的四则运算，将结果添加到 data_point 中
        # 这样累加功能就可以使用运算结果作为累加源
        calculation_results_cache = {}  # 缓存运算结果，避免重复计算
        for r in registers:
            addr = r["address"]
            calculation_config = r.get("calculation", {})
            if calculation_config.get("operations"):
                # 应用四则运算
                calc_result = apply_calculation(data_point, r, registers)
                if calc_result:
                    result_field = calculation_config.get("result_field")
                    result_value = calc_result.get(result_field)
                    if result_value is not None:
                        # 将运算结果添加到 data_point 中，供累加和其他运算使用
                        data_point[result_field] = result_value
                        # 同时缓存结果，供后续添加到行数据中
                        calculation_results_cache[addr] = result_value

        # 第二步：再添加寄存器字段值（包括累加和运算结果）
        for r in registers:
            addr = r["address"]
            field_name = r.get("name", f"reg_{addr}")
            clean_name = clean_field_name(field_name)
            rtype = r["type"].upper()
            val = reg_vals.get(addr)
            reg_info = r

            # 检查是否有转换配置
            has_conversion = False
            if "conversion" in reg_info:
                conv = reg_info["conversion"]
                has_conversion = bool(
                    conv.get("scaling")
                    or conv.get("encoding_conversion")
                    or conv.get("value_mapping")
                )

            storage_config = reg_info.get("conversion", {}).get("storage", {})
            value_column = storage_config.get("value_column")

            # 根据是否有专门的转换值列名决定如何存储（提前计算，供后续使用）
            has_separate_value_column = (
                has_conversion and value_column and value_column != clean_name
            )

            # 确定主字段应该存储的值和类型
            # 存储类型需要根据是否有转换配置来确定
            storage_type = rtype
            if has_separate_value_column and has_conversion:
                # 有专门的转换值列，转换值的类型由转换配置决定
                if reg_info.get("conversion", {}).get("value_mapping"):
                    storage_type = "NCHAR"  # 值映射转换为字符串
                elif reg_info.get("conversion", {}).get("scaling"):
                    storage_type = "DOUBLE"  # 缩放转换为双精度浮点数
                elif reg_info.get("conversion", {}).get("encoding_conversion"):
                    storage_type = "NCHAR"  # 编码转换为字符串
            else:
                # 没有专门的转换值列时，检查是否有缩放转换需要改变存储类型
                if "conversion" in reg_info:
                    conv = reg_info["conversion"]
                    if "scaling" in conv:
                        scaling = conv["scaling"]
                        factor = scaling.get("multiplier", scaling.get("factor", 1.0))
                        offset = scaling.get("offset", 0.0)
                        if factor != 1.0 or offset != 0.0:
                            # 有缩放转换，存储类型改为 DOUBLE（避免单精度精度丢失）
                            if rtype in ("INT16", "UINT16", "INT32", "UINT32"):
                                storage_type = "DOUBLE"

            if val is None:
                primary_value = "NULL"
            else:
                if "conversion" in reg_info:
                    converted_val = ConversionProcessor.process_value(
                        val, reg_info, reg_info["conversion"]
                    )
                    # 使用 storage_type 而不是原始的 rtype
                    primary_value = format_tdengine_value(converted_val, storage_type)
                else:
                    primary_value = format_tdengine_value(val, rtype)

            if has_separate_value_column:
                # 有转换配置且有专门的转换值列名：主字段存储转换值
                row.append(primary_value)
            else:
                # 无转换配置或未指定转换值列：主字段存储原值/转换值
                row.append(primary_value)

            # 原始字段
            if storage_config.get("store_raw", False):
                raw_val = "NULL" if val is None else format_tdengine_value(val, rtype)
                row.append(raw_val)

            # 累加字段（现在可以从 data_point 中获取运算结果）
            accumulation_config = reg_info.get("accumulation", {})
            if accumulation_config.get("enabled", False):
                if accumulation_manager and val is not None:
                    # 获取累加源的值
                    source_type = accumulation_config.get("source_type", "register")

                    if source_type == "calculation":
                        # 从运算结果中获取值（此时运算结果已经添加到 data_point 中）
                        source_calc = accumulation_config.get("source_calculation", {})
                        result_field = source_calc.get("result_field")
                        source_val = data_point.get(result_field, val)
                    else:
                        # 从寄存器地址获取值（默认行为）
                        source_addr = accumulation_config.get("source_address", addr)
                        source_val = reg_vals.get(source_addr, val)

                    # 检查基于寄存器的重置条件
                    reset_config = accumulation_config.get("reset", {})
                    if reset_config.get("enabled", False):
                        reset_type = reset_config.get("type")

                        # 本设备寄存器重置
                        if reset_type == "register":
                            reset_register_addr = reset_config.get("register")
                            reset_register_val = reg_vals.get(reset_register_addr)
                            reset_condition = reset_config.get("condition", "equal_1")

                            if reset_register_val is not None:
                                should_reset = (
                                    accumulation_manager.check_register_reset_condition(
                                        device_id,
                                        addr,
                                        reset_register_addr,
                                        reset_register_val,
                                        reset_condition,
                                    )
                                )
                                if should_reset:
                                    initial_value = accumulation_config.get(
                                        "initial_value", 0
                                    )
                                    accumulation_manager.reset_accumulator(
                                        device_id, addr, initial_value
                                    )

                        # 外部设备寄存器重置
                        elif reset_type == "external_device":
                            external_device_cfg = reset_config.get(
                                "external_device", {}
                            )
                            ext_ip = external_device_cfg.get("ip")
                            ext_port = external_device_cfg.get("port")
                            ext_addr = external_device_cfg.get("address")
                            ext_condition = external_device_cfg.get(
                                "condition", "equal_1"
                            )

                            if ext_ip and ext_port and ext_addr:
                                should_reset = accumulation_manager.check_external_device_reset_condition(
                                    device_id,
                                    addr,
                                    ext_ip,
                                    ext_port,
                                    ext_addr,
                                    ext_condition,
                                )
                                if should_reset:
                                    initial_value = accumulation_config.get(
                                        "initial_value", 0
                                    )
                                    accumulation_manager.reset_accumulator(
                                        device_id, addr, initial_value
                                    )

                        # 外部设备批号字段重置
                        elif reset_type == "external_batch_field":
                            external_batch_cfg = reset_config.get(
                                "external_batch_field", {}
                            )
                            ext_ip = external_batch_cfg.get("ip")
                            ext_port = external_batch_cfg.get("port")
                            batch_field_name = external_batch_cfg.get(
                                "batch_field_name"
                            )

                            if ext_ip and ext_port and batch_field_name:
                                # 查询外部设备的最新批号
                                external_batch = get_external_device_latest_batch(
                                    client, ext_ip, ext_port, batch_field_name
                                )

                                if external_batch is not None:
                                    # 更新累加管理器中的外部批号值
                                    ext_device_id = f"{ext_ip}_{ext_port}"
                                    accumulation_manager.update_external_batch_value(
                                        ext_device_id, external_batch
                                    )

                                    # 检查是否需要重置
                                    should_reset = accumulation_manager.check_external_batch_field_reset_condition(
                                        device_id, addr, ext_ip, ext_port
                                    )

                                    if should_reset:
                                        initial_value = accumulation_config.get(
                                            "initial_value", 0
                                        )
                                        accumulation_manager.reset_accumulator(
                                            device_id, addr, initial_value
                                        )

                    # 获取当前批号（如果有）
                    current_batch = ts_batch_numbers.get(ts, {}).get(
                        "batch_number", "NULL"
                    )
                    batch_no = current_batch if current_batch != "NULL" else None

                    # 计算累加值
                    accumulated_val = accumulation_manager.process_accumulation(
                        device_id, addr, source_val, accumulation_config, ts, batch_no
                    )
                    acc_formatted = format_tdengine_value(accumulated_val, "FLOAT64")
                else:
                    acc_formatted = "NULL"
                row.append(acc_formatted)

            # 四则运算结果字段（从缓存中获取）
            if addr in calculation_results_cache:
                result_value = calculation_results_cache[addr]
                calc_formatted = format_tdengine_value(result_value, "FLOAT64")
                row.append(calc_formatted)

        insert_values.append(f"({', '.join(row)})")

    if insert_values:
        validate_sql_identifier(table_name)
        sql = f"INSERT INTO {table_name} VALUES {', '.join(insert_values)}"
        success = client.execute(sql)
        if success:
            if monitor and PROMETHEUS_AVAILABLE:
                monitor.increment_insert_success()
                monitor.increment_data_points(len(points))
            if not quiet_mode:
                logger.info(f"【数据库】成功插入 {len(points)} 个数据点到 {table_name}")
        else:
            if monitor and PROMETHEUS_AVAILABLE:
                monitor.increment_insert_failure()
            logger.error(f"【数据库】插入 {table_name} 失败")
            try:
                from .aiops_log import aiops

                aiops(
                    logger,
                    "write_fail",
                    level=logging.ERROR,
                    entity=table_name,
                    table=table_name,
                    ip=ip,
                    port=port,
                    points=len(points),
                    stage="insert",
                    retryable=True,
                    code="insert_failed",
                )
            except Exception:
                pass
        return success

    return False


def format_tdengine_value(val, rtype):
    if val is None:
        return "NULL"

    rtype_upper = rtype.upper() if rtype else ""

    # 字符串类型的列
    if rtype_upper in ("STRING", "NCHAR", "RAW_BYTES"):
        if val == "":
            return "NULL"
        if not isinstance(val, str):
            val = str(val)
        escaped = val.replace("'", "''")
        cleaned = "".join(c for c in escaped if ord(c) >= 32 or c in "\t\n\r")
        return f"'{cleaned}'"

    elif rtype_upper == "BOOL":
        if isinstance(val, bool):
            return "true" if val else "false"
        else:
            try:
                bval = bool(int(str(val))) if val is not None else None
                if bval is None:
                    return "NULL"
                return "true" if bval else "false"
            except (ValueError, TypeError):
                logger.warning(f"【数据库】无法将值 {val!r} 转换为BOOL类型，使用 NULL")
                return "NULL"

    else:
        # 数值类型（FLOAT, FLOAT32, FLOAT64, DOUBLE, INT16, UINT16, INT32, UINT32, BIGINT 等）
        # 如果值是字符串类型，需要尝试转换为数值
        if isinstance(val, str):
            # 尝试将字符串转换为数值
            try:
                # 先尝试转换为浮点数
                numeric_val = float(val)
                if not math.isfinite(numeric_val):
                    logger.warning(f"【数据库】非有限数值字符串 '{val}' 写入为 NULL")
                    return "NULL"
                return str(numeric_val)
            except ValueError:
                # 无法转换为数值，返回 NULL 以避免 SQL 语法错误
                logger.warning(
                    f"【数据库】无法将字符串值 '{val}' 转换为数值类型 {rtype}，使用 NULL"
                )
                return "NULL"
        else:
            # 已经是数值类型
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                try:
                    if not math.isfinite(float(val)):
                        logger.warning(f"【数据库】非有限数值 {val!r} 写入为 NULL")
                        return "NULL"
                except (ValueError, TypeError):
                    return "NULL"
            return str(val)
