"""告警监控服务"""

import json
import logging
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Optional

try:
    import taos
    try:
        from taos.connection import TaosConnection
    except ImportError:
        TaosConnection = None
except ImportError:
    taos = None
    TaosConnection = None

def get_connection(host, port, user, password, database):
    """Get TDengine connection compatible with taospy"""
    if TaosConnection:
        return TaosConnection(host=host, port=port, user=user, password=password, database=database)
    return taos.connect(host=host, port=port, user=user, password=password, database=database)

from models.alert import AlertCreate
from services.config import load_config, THRESHOLD_CONFIG_DIR
from services.threshold_utils import get_threshold_alarm_level, get_zero_guard_abs, should_skip_dynamic_threshold

logger = logging.getLogger(__name__)

# 告警插入失败缓存（用于重试）
failed_alerts_cache = []
_cache_lock = threading.Lock()  # 保护 failed_alerts_cache 和 alert_dedup_cache 的线程锁
MAX_FAILED_CACHE_SIZE = 100

# 后台监控任务
alert_monitor_task = None
alert_monitor_stop_event = threading.Event()  # 替代 bool 标志，天然线程安全

# 告警去重缓存
# 格式: {(production_line, field_name, alert_type): {'record_marker': str|None, 'value': Any, 'last_alert_time': float}}
alert_dedup_cache = {}
ALERT_COOLDOWN_SECONDS = 60  # 同一告警的冷却时间（秒）

# 表存在性缓存（避免每秒重复检查不存在的表）
# 格式: {sub_table_name: {'exists': bool, 'checked_at': float}}
table_existence_cache = {}
TABLE_CACHE_TTL_SECONDS = 300  # 缓存有效期5分钟
_table_cache_lock = threading.Lock()  # 保护 table_existence_cache 的锁

# 后台监控间隔
MONITOR_INTERVAL_SECONDS = 10  # 监控间隔从1秒改为10秒


def _check_table_exists_cached(sub_table: str, cfg) -> bool:
    """带缓存的表存在性检查"""
    global table_existence_cache
    
    now = time.time()
    
    with _table_cache_lock:
        cache_entry = table_existence_cache.get(sub_table)
        if cache_entry:
            # 检查缓存是否过期
            if now - cache_entry['checked_at'] < TABLE_CACHE_TTL_SECONDS:
                return cache_entry['exists']
    
    # 缓存未命中或已过期，实际检查
    exists = _check_table_exists(sub_table, cfg)
    
    with _table_cache_lock:
        table_existence_cache[sub_table] = {'exists': exists, 'checked_at': now}
    
    if not exists:
        logger.debug(f"[后台监控] 表 {sub_table} 不存在，跳过告警检查")
    
    return exists


def _check_table_exists(sub_table: str, cfg) -> bool:
    """实际检查表是否存在"""
    if not taos:
        return False
    
    try:
        from services.database import get_tdengine_connection
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        
        # 检查表是否存在
        try:
            cursor.execute(f"SELECT 1 FROM {cfg.database.database_name}.{sub_table} LIMIT 1")
            cursor.fetchone()
            conn.close()
            return True
        except Exception:
            conn.close()
            return False
    except Exception as e:
        logger.debug(f"[后台监控] 检查表存在性失败: {e}")
        return False


def invalidate_table_cache(sub_table: str = None):
    """使表存在性缓存失效
    
    Args:
        sub_table: 指定表名则清除该表缓存，None则清除所有缓存
    """
    global table_existence_cache
    with _table_cache_lock:
        if sub_table:
            table_existence_cache.pop(sub_table, None)
            logger.debug(f"[后台监控] 清除表 {sub_table} 的缓存")
        else:
            table_existence_cache.clear()
            logger.debug("[后台监控] 清除所有表存在性缓存")


def _get_record_value(record: dict, col_mapping: dict[str, str], *field_names: str):
    """Read a record value by raw field name or display name."""
    for field_name in field_names:
        if not field_name:
            continue

        display_name = col_mapping.get(field_name, field_name)
        if display_name in record:
            return record.get(display_name)
        if field_name in record:
            return record.get(field_name)

    return None


def _build_alert_record_marker(latest_record: dict, col_mapping: dict[str, str]) -> str | None:
    """Build a stable marker for the source record behind an alert.

    Prefer the sampling timestamp so repeated polling of the same row is suppressed,
    while new rows with the same abnormal value still produce alerts.
    """
    marker_parts = []

    timestamp_value = _get_record_value(
        latest_record,
        col_mapping,
        'ts',
        'timestamp',
        '日期时间',
    )
    if timestamp_value not in (None, ''):
        marker_parts.append(f"ts={timestamp_value}")

    for field_name in ['mbxh', '每包序号', '序号', 'batch_id', '批号', 'Lot no.', 'LOT NO.', 'lot_no']:
        field_value = _get_record_value(latest_record, col_mapping, field_name)
        if field_value not in (None, ''):
            marker_parts.append(f"{field_name}={field_value}")

    if marker_parts:
        return '|'.join(marker_parts)

    return None

def get_production_lines():
    """从配置文件动态获取产线配置"""
    cfg = load_config()
    line_to_sub_table_mapping = getattr(cfg, 'line_to_sub_table_mapping', {})

    production_lines = []
    for line_name, sub_table in line_to_sub_table_mapping.items():
        if sub_table:  # 只添加有配置的产线
            production_lines.append({
                'name': line_name,
                'sub_table': sub_table,
                'config_key': sub_table
            })

    return production_lines


def init_alert_table():
    """初始化告警表和已读归档表"""
    if not taos:
        logger.warning("taos module not available, cannot initialize alert table")
        return False
    
    try:
        cfg = load_config()
        from services.database import get_tdengine_connection

        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS alerts (
            ts TIMESTAMP,
            alert_id NCHAR(64),
            production_line NCHAR(50),
            alert_type NCHAR(20),
            title NCHAR(200),
            message NCHAR(500),
            field_name NCHAR(100),
            field_value NCHAR(100),
            threshold_config NCHAR(500),
            is_read BOOL,
            created_at NCHAR(30)
        )
        """
        cursor.execute(create_table_sql)

        create_read_archive_sql = """
        CREATE TABLE IF NOT EXISTS alert_read_archive (
            ts TIMESTAMP,
            alert_id NCHAR(64),
            read_at NCHAR(30)
        )
        """
        cursor.execute(create_read_archive_sql)
        
        cursor.close()
        conn.close()
        
        logger.info("Alert tables initialized successfully")
        return True
    except Exception as e:
        logger.error(f"Error initializing alert table: {e}")
        return False


def load_threshold_config_sync(config_key: str):
    """同步加载阈值配置"""
    config_file = THRESHOLD_CONFIG_DIR / f"{config_key}_threshold.json"
    if not config_file.exists():
        return []
    
    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data.get('configs', [])
    except Exception as e:
        logger.error(f"加载 {config_key} 阈值配置失败: {e}")
        return []


def load_threshold_config_bundle_sync(config_key: str) -> dict:
    """同步加载完整阈值配置，保留更新时间等元数据。"""
    config_file = THRESHOLD_CONFIG_DIR / f"{config_key}_threshold.json"
    if not config_file.exists():
        return {"configs": [], "updated_at": None}

    try:
        with open(config_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, dict):
                return {
                    "configs": data.get('configs', []),
                    "updated_at": data.get('updated_at'),
                }
    except Exception as e:
        logger.error(f"加载 {config_key} 阈值配置元数据失败: {e}")

    return {"configs": [], "updated_at": None}


def _parse_datetime_value(value: Any) -> Optional[datetime]:
    """Parse timestamps from TDengine rows or config metadata."""
    if value in (None, ''):
        return None

    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if not text:
            return None
        if text.endswith('Z'):
            text = text[:-1] + '+00:00'

        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            for fmt in (
                "%Y-%m-%d %H:%M:%S.%f",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%dT%H:%M:%S.%f",
                "%Y-%m-%dT%H:%M:%S",
            ):
                try:
                    parsed = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    parsed = None
            if parsed is None:
                return None

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)

    return parsed


def get_alarm_level(config: dict, value: Any, all_fields: dict = None) -> str:
    """获取告警等级

    :param config: 阈值配置
    :param value: 当前字段值
    :param all_fields: 所有字段的最新值（动态阈值计算需要）
    :return: 'normal' | 'warning' | 'critical'
    """
    if value is None or value == '--':
        return 'normal'

    level = get_threshold_alarm_level(value, config, row_context=all_fields)
    return level or 'normal'


def _build_raw_name_mapping(cfg, sub_table_name: str) -> dict:
    """构建 raw_column_name -> display_name 的映射，用于字段查找"""
    mapping = {}
    # 查找普通表
    for table in cfg.tables:
        if table.sub_table == sub_table_name:
            for col in table.columns:
                if isinstance(col, dict):
                    col_name = col.get('name')
                    display_name = col.get('custom_name') or col_name
                else:
                    col_name = col.name
                    display_name = col.custom_name if col.custom_name else col_name
                if col_name and display_name:
                    mapping[col_name] = display_name
            return mapping
    # 查找合并表
    merged_tables = getattr(cfg, 'merged_tables', []) or []
    for mt in merged_tables:
        mt_name = mt.get('name') if isinstance(mt, dict) else getattr(mt, 'name', None)
        if mt_name == sub_table_name:
            columns = mt.get('columns', []) if isinstance(mt, dict) else getattr(mt, 'columns', [])
            for col in columns:
                if isinstance(col, dict):
                    col_name = col.get('name')
                    display_name = col.get('custom_name') or col_name
                else:
                    col_name = col.name
                    display_name = col.custom_name if col.custom_name else col_name
                if col_name and display_name:
                    mapping[col_name] = display_name
            return mapping
    return mapping


def check_line_alerts_sync(line: dict, cfg):
    """检查单条产线的告警（同步版本）"""
    from api.production import query_production_data

    try:
        # 先检查表是否存在（使用缓存）
        if not _check_table_exists_cached(line['sub_table'], cfg):
            # 表不存在，直接返回（不频繁记录日志）
            return
        
        # 获取最新数据
        data = query_production_data(cfg, line['sub_table'], limit=1)
        if not data:
            logger.debug(f"[后台监控] {line['name']}({line['sub_table']}) 无数据")
            return

        latest_record = data[0]

        # 加载阈值配置
        threshold_bundle = load_threshold_config_bundle_sync(line['config_key'])
        thresholds = threshold_bundle.get('configs', [])
        if not thresholds:
            return

        # 过滤出启用的阈值
        enabled_thresholds = [t for t in thresholds if t.get('enabled', True)]
        if not enabled_thresholds:
            return

        # 构建 raw_column_name -> display_name 映射
        # query_production_data 返回的 key 是 display_name (custom_name)
        # 阈值配置中的 field 是 raw_column_name
        col_mapping = _build_raw_name_mapping(cfg, line['sub_table'])

        if not col_mapping:
            logger.warning(f"[后台监控] {line['name']}({line['sub_table']}) 无法构建列名映射, "
                         f"cfg.tables 子表列表: {[t.sub_table for t in cfg.tables]}")
            return

        # 构建 raw_column_name -> value 的字典，供 get_alarm_level 动态模式使用
        raw_name_values = {}
        for raw_name, display_name in col_mapping.items():
            if display_name in latest_record:
                raw_name_values[raw_name] = latest_record[display_name]

        # 阈值变更后，只对变更时间之后的新采样数据进行报警。
        config_updated_at = _parse_datetime_value(threshold_bundle.get('updated_at'))
        record_timestamp = _parse_datetime_value(
            _get_record_value(latest_record, col_mapping, 'ts', 'timestamp', '日期时间')
        )
        if config_updated_at and record_timestamp and record_timestamp <= config_updated_at:
            logger.debug(
                f"[后台监控] 跳过历史数据告警: {line['name']} latest_ts={record_timestamp.isoformat()} "
                f"<= threshold_updated_at={config_updated_at.isoformat()}"
            )
            return

        # 首次启动时输出一次详细调试日志
        if not hasattr(check_line_alerts_sync, '_debug_logged'):
            check_line_alerts_sync._debug_logged = set()
        if line['name'] not in check_line_alerts_sync._debug_logged:
            check_line_alerts_sync._debug_logged.add(line['name'])
            logger.info(f"[后台监控] {line['name']} 数据key: {list(latest_record.keys())[:8]}...")
            logger.info(f"[后台监控] {line['name']} 列映射: {dict(list(col_mapping.items())[:8])}...")
            logger.info(f"[后台监控] {line['name']} raw值: {dict(list(raw_name_values.items())[:8])}...")
            logger.info(f"[后台监控] {line['name']} 启用阈值: {[(t.get('field'), t.get('name')) for t in enabled_thresholds]}")

        # 检查每个字段
        for config in thresholds:
            # 跳过未启用的阈值规则
            if not config.get('enabled', True):
                continue

            field_name = config.get('field')
            if not field_name:
                continue

            # 获取字段值：先用 raw_name 从映射中查找，再尝试 display_name
            field_value = raw_name_values.get(field_name)
            if field_value is None:
                display_name = col_mapping.get(field_name) or config.get('name', '')
                if display_name:
                    field_value = latest_record.get(display_name)

            alarm_level = get_alarm_level(config, field_value, raw_name_values)

            if str(config.get('thresholdMode') or 'fixed').lower() == 'dynamic' and alarm_level == 'normal':
                try:
                    ref_field = config.get('refField')
                    ref_raw_value = raw_name_values.get(ref_field)
                    if ref_raw_value is not None and should_skip_dynamic_threshold(config, float(field_value), float(ref_raw_value)):
                        logger.debug(
                            "[后台监控] %s.%s 动态阈值近零保护生效: value=%s, ref=%s, guard=%s",
                            line['name'],
                            field_name,
                            field_value,
                            ref_raw_value,
                            get_zero_guard_abs(config),
                        )
                except (TypeError, ValueError):
                    pass

            # 对启用的阈值记录调试信息
            logger.debug(f"[后台监控] {line['name']}.{field_name}: "
                        f"value={field_value}, level={alarm_level}, "
                        f"mode={config.get('thresholdMode')}, "
                        f"criticalMin={config.get('criticalMin')}, criticalMax={config.get('criticalMax')}, "
                        f"warningMin={config.get('warningMin')}, warningMax={config.get('warningMax')}")

            if alarm_level != 'normal':
                # 创建告警数据
                alert_data = AlertCreate(
                    production_line=line['name'],
                    alert_type=alarm_level,
                    title='严重告警' if alarm_level == 'critical' else '警告告警',
                    message=f"{line['name']} {config.get('name', field_name)} 超出{'严重' if alarm_level == 'critical' else '警告'}范围，当前值: {field_value}",
                    field_name=field_name,
                    field_value=field_value,
                    threshold_config={
                        'name': config.get('name', field_name),
                        'field': field_name,
                        'thresholdMode': config.get('thresholdMode', 'fixed'),
                        'refField': config.get('refField'),
                        'warningMin': config.get('warningMin'),
                        'warningMax': config.get('warningMax'),
                        'criticalMin': config.get('criticalMin'),
                        'criticalMax': config.get('criticalMax'),
                        'warningOffsetMin': config.get('warningOffsetMin'),
                        'warningOffsetMax': config.get('warningOffsetMax'),
                        'criticalOffsetMin': config.get('criticalOffsetMin'),
                        'criticalOffsetMax': config.get('criticalOffsetMax'),
                        'zeroGuardAbs': config.get('zeroGuardAbs'),
                    }
                )

                # 告警去重检查
                alert_key = (line['name'], field_name, alarm_level)
                current_time = time.time()
                record_marker = _build_alert_record_marker(latest_record, col_mapping)

                # 检查是否需要跳过该告警
                # 加锁访问共享缓存
                with _cache_lock:
                    cached_entry = alert_dedup_cache.get(alert_key)
                if cached_entry:
                    last_state = cached_entry
                    last_value = last_state.get('value')
                    last_alert_time = last_state.get('last_alert_time', 0)
                    last_record_marker = last_state.get('record_marker')
                    time_since_last = current_time - last_alert_time

                    # 同一条采样记录被重复轮询时直接跳过，不受冷却时间限制。
                    if record_marker and last_record_marker == record_marker:
                        logger.debug(
                            f"[后台监控] 跳过同一记录重复告警: {line['name']} - {config.get('name', field_name)} "
                            f"(record_marker={record_marker})"
                        )
                        continue

                    # 无法识别记录身份时，退回到旧的值+冷却时间兜底策略。
                    try:
                        if (str(last_value) == str(field_value) and
                            not record_marker and
                            time_since_last < ALERT_COOLDOWN_SECONDS):
                            logger.debug(f"[后台监控] 跳过重复告警: {line['name']} - {config.get('name', field_name)} "
                                       f"(距离上次告警 {time_since_last:.1f}s)")
                            continue
                    except:
                        pass  # 比较失败，继续创建告警

                # 直接插入数据库
                conn = None
                try:
                    conn = get_connection(
                        host=cfg.database.ip,
                        port=cfg.database.port,
                        user='root',
                        password='CHANGE_ME',
                        database=cfg.database.database_name
                    )
                    cursor = conn.cursor()

                    # 确保告警表存在（如果启动时创建失败，这里会自动创建）
                    try:
                        cursor.execute("""
                        CREATE TABLE IF NOT EXISTS alerts (
                            ts TIMESTAMP,
                            alert_id NCHAR(64),
                            production_line NCHAR(50),
                            alert_type NCHAR(20),
                            title NCHAR(200),
                            message NCHAR(500),
                            field_name NCHAR(100),
                            field_value NCHAR(100),
                            threshold_config NCHAR(500),
                            is_read BOOL,
                            created_at NCHAR(30)
                        )
                        """)
                        cursor.execute("""
                        CREATE TABLE IF NOT EXISTS alert_read_archive (
                            ts TIMESTAMP,
                            alert_id NCHAR(64),
                            read_at NCHAR(30)
                        )
                        """)
                    except Exception as table_e:
                        logger.debug(f"[后台监控] 创建告警表提示（可能已存在）: {table_e}")

                    alert_id = str(uuid.uuid4())
                    now = datetime.now()
                    ts = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                    created_at = now.isoformat()
                    threshold_str = json.dumps(alert_data.threshold_config) if alert_data.threshold_config else "{}"

                    # 对字符串值进行转义防止SQL注入
                    def _esc(val):
                        return str(val).replace("'", "\\'")

                    insert_sql = f"""
                    INSERT INTO alerts VALUES (
                        '{ts}',
                        '{alert_id}',
                        '{_esc(alert_data.production_line)}',
                        '{_esc(alert_data.alert_type)}',
                        '{_esc(alert_data.title)}',
                        '{_esc(alert_data.message)}',
                        '{_esc(alert_data.field_name)}',
                        '{_esc(str(alert_data.field_value))}',
                        '{_esc(threshold_str)}',
                        false,
                        '{created_at}'
                    )
                    """
                    cursor.execute(insert_sql)
                    cursor.close()
                    conn.close()
                    conn = None

                    # AI 运维结构化事件（只记日志，不改告警业务）
                    try:
                        logger.info(
                            "[AIOPS] alert_fired - %s",
                            {
                                "alert_id": alert_id,
                                "production_line": alert_data.production_line,
                                "alert_type": alert_data.alert_type,
                                "field_name": alert_data.field_name,
                                "field_value": str(alert_data.field_value)[:80],
                                "title": alert_data.title,
                                "entity": alert_data.production_line,
                            },
                        )
                    except Exception:
                        pass

                    # 更新去重缓存
                    with _cache_lock:
                        alert_dedup_cache[alert_key] = {
                            'record_marker': record_marker,
                            'value': field_value,
                            'last_alert_time': current_time,
                        }

                    logger.info(f"[后台监控] 创建告警: {line['name']} - {config.get('name', field_name)}")
                except Exception as e:
                    import traceback
                    logger.error(f"[后台监控] 存储告警失败: {e}")
                    logger.error(f"[后台监控] 错误详情: {traceback.format_exc()}")
                    # 缓存失败的告警用于后续重试
                    try:
                        with _cache_lock:
                            failed_alerts_cache.append({
                                'alert_data': alert_data,
                                'alert_key': alert_key,
                                'record_marker': record_marker,
                                'field_value': field_value,
                                'current_time': current_time,
                                'error': str(e),
                                'timestamp': datetime.now().isoformat()
                            })
                            # 限制缓存大小
                            if len(failed_alerts_cache) > MAX_FAILED_CACHE_SIZE:
                                failed_alerts_cache.pop(0)
                            logger.warning(f"[后台监控] 已缓存失败告警，当前缓存数: {len(failed_alerts_cache)}")
                    except Exception as cache_e:
                        logger.error(f"[后台监控] 缓存失败告警时出错: {cache_e}")
                finally:
                    if conn:
                        try:
                            conn.close()
                        except Exception:
                            pass

    except Exception as e:
        logger.error(f"[后台监控] 检查 {line['name']} 失败: {e}")


def _retry_failed_alerts(cfg):
    """重试之前失败的告警插入"""
    global failed_alerts_cache

    with _cache_lock:
        if not failed_alerts_cache:
            return
        # 取出当前缓存副本，清空全局缓存
        alerts_to_retry = failed_alerts_cache[:]
        failed_alerts_cache = []

    conn = None
    retry_success = []
    retry_failed = []

    try:
        conn = get_connection(
            host=cfg.database.ip,
            port=cfg.database.port,
            user='root',
            password='CHANGE_ME',
            database=cfg.database.database_name
        )
        cursor = conn.cursor()

        # 确保告警表存在
        try:
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                ts TIMESTAMP,
                alert_id NCHAR(64),
                production_line NCHAR(50),
                alert_type NCHAR(20),
                title NCHAR(200),
                message NCHAR(500),
                field_name NCHAR(100),
                field_value NCHAR(100),
                threshold_config NCHAR(500),
                is_read BOOL,
                created_at NCHAR(30)
            )
            """)
        except Exception:
            pass

        for failed_alert in failed_alerts_cache:
            try:
                alert_data = failed_alert['alert_data']
                alert_id = str(uuid.uuid4())
                now = datetime.now()
                ts = now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                created_at = now.isoformat()
                threshold_str = json.dumps(alert_data.threshold_config) if alert_data.threshold_config else "{}"

                def _esc(val):
                    return str(val).replace("'", "\\'")

                insert_sql = f"""
                INSERT INTO alerts VALUES (
                    '{ts}',
                    '{alert_id}',
                    '{_esc(alert_data.production_line)}',
                    '{_esc(alert_data.alert_type)}',
                    '{_esc(alert_data.title)}',
                    '{_esc(alert_data.message)}',
                    '{_esc(alert_data.field_name)}',
                    '{_esc(str(alert_data.field_value))}',
                    '{_esc(threshold_str)}',
                    false,
                    '{created_at}'
                )
                """
                cursor.execute(insert_sql)

                # 更新去重缓存
                alert_key = failed_alert['alert_key']
                alert_dedup_cache[alert_key] = {
                    'record_marker': failed_alert['record_marker'],
                    'value': failed_alert['field_value'],
                    'last_alert_time': failed_alert['current_time'],
                }

                retry_success.append(failed_alert)
                logger.info(f"[后台监控] 重试告警成功: {alert_data.production_line} - {alert_data.field_name}")
            except Exception as e:
                retry_failed.append(failed_alert)
                logger.warning(f"[后台监控] 重试告警失败: {e}")

        cursor.close()
        conn.close()
        conn = None

    except Exception as e:
        logger.error(f"[后台监控] 重试连接失败: {e}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

    # 更新失败缓存（加锁保护）
    with _cache_lock:
        failed_alerts_cache = retry_failed
    if retry_success:
        logger.info(f"[后台监控] 成功重试 {len(retry_success)} 条告警，剩余失败 {len(retry_failed)} 条")


def background_alert_monitor():
    """后台告警监控线程"""
    global alert_monitor_running
    logger.info(f"[后台监控] 启动后台告警监控服务 (每{MONITOR_INTERVAL_SECONDS}秒)")

    retry_counter = 0
    cycle_counter = 0
    while not alert_monitor_stop_event.is_set():
        cycle_counter += 1
        try:
            cfg = load_config()
            production_lines = get_production_lines()

            # 检查所有产线
            for line in production_lines:
                try:
                    check_line_alerts_sync(line, cfg)
                except Exception as e:
                    logger.error(f"[后台监控] 检查 {line['name']} 失败: {e}")

            # 每3个周期（30秒）尝试重试失败的告警
            retry_counter += 1
            with _cache_lock:
                _has_failed = len(failed_alerts_cache) > 0
            if retry_counter >= 3 and _has_failed:
                retry_counter = 0
                _retry_failed_alerts(cfg)
            elif not _has_failed:
                retry_counter = 0

        except Exception as e:
            logger.error(f"[后台监控] 监控循环出错: {e}")

        # 每10分钟清除一次表存在性缓存（避免长时间运行后缓存过期问题）
        if cycle_counter >= 60:  # 60 * 10秒 = 10分钟
            cycle_counter = 0
            invalidate_table_cache()

        # 等待指定间隔（默认10秒）
        time.sleep(MONITOR_INTERVAL_SECONDS)

    logger.info("[后台监控] 后台告警监控服务已停止")


def start_alert_monitor():
    """启动后台告警监控"""
    global alert_monitor_task

    if alert_monitor_task and alert_monitor_task.is_alive():
        logger.warning("[后台监控] 监控服务已在运行")
        return

    alert_monitor_stop_event.clear()
    alert_monitor_task = threading.Thread(target=background_alert_monitor, daemon=True)
    alert_monitor_task.start()
    logger.info("[后台监控] 后台告警监控已启动")


def stop_alert_monitor():
    """停止后台告警监控"""
    alert_monitor_stop_event.set()
    logger.info("[后台监控] 正在停止后台告警监控...")
