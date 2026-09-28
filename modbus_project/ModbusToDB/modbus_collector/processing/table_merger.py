"""
表合并处理模块
用于持续监控并合并TDengine中的两个表
"""

import taos
import time
import math
import threading
import asyncio
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import json
import os
from ..utils import validate_sql_identifier

MERGER_DB_EXCEPTIONS = (
    OSError,
    RuntimeError,
    AttributeError,
    ValueError,
    TypeError,
    getattr(taos, "Error", RuntimeError),
)


class ContinuousTableMerger:
    """持续表合并器"""

    def __init__(self, config: dict = None, db_config: dict = None):
        """
        初始化表合并器

        Args:
            config: 表合并配置字典（包含 enabled, merge_interval_seconds, time_window_ms, merges）
            db_config: 数据库配置字典（包含 ip, port, database, user, password）
        """
        self.config = config or self.get_default_config()
        self.db_config = db_config
        self.conn = None
        self.cursor = None
        self.last_processed_timestamps = {}  # 记录每个合并任务的最后处理时间戳
        self._last_warn_time = {}  # 警告去重：{表名: 上次警告时间戳}
        self.running = False
        self._config_lock = threading.Lock()  # 配置更新线程锁
        self._db_lock = threading.RLock()

    @classmethod
    def from_main_config(cls, main_config: dict):
        """
        从 modbus_config.json 的主配置创建表合并器

        Args:
            main_config: 从 modbus_config.json 加载的完整配置
        """
        # 提取表合并配置
        table_merger_config = main_config.get("table_merger", {})

        # 提取数据库配置
        db_config = main_config.get("database", {})

        # 如果表合并配置为空，使用默认配置
        if not table_merger_config:
            table_merger_config = cls.get_default_config()

        # 确保数据库配置完整（user/password 从配置读取，未配置时兼容回退）
        db_config = {
            "ip": db_config.get("ip", "localhost"),
            "port": db_config.get("port", 6030),
            "database": db_config.get("database", "modbusdb"),
            "user": db_config.get("user", "root"),
            "password": db_config.get("password", "CHANGE_ME"),
        }

        return cls(config=table_merger_config, db_config=db_config)

    @staticmethod
    def get_default_config() -> dict:
        """获取默认配置"""
        return {
            "enabled": True,
            "merge_interval_seconds": 1,
            "time_window_ms": 100,
            "merges": [],
        }

    def connect(self, db_config: dict = None) -> bool:
        """连接到TDengine数据库"""
        try:
            # 优先使用传入的数据库配置，其次使用初始化时的配置
            if db_config:
                config = db_config
            elif self.db_config:
                config = self.db_config
            else:
                config = {
                    "ip": "localhost",
                    "port": 6030,
                    "database": "modbusdb",
                    "user": "root",
                    "password": "CHANGE_ME",
                }

            try:
                from taos.connection import TaosConnection

                self.conn = TaosConnection(
                    host=config.get("ip", "localhost"),
                    port=config.get("port", 6030),
                    user=config.get("user", "root"),
                    password=config.get("password", "CHANGE_ME"),
                )
            except ImportError:
                import taos

                self.conn = taos.connect(
                    host=config.get("ip", "localhost"),
                    port=config.get("port", 6030),
                    user=config.get("user", "root"),
                    password=config.get("password", "CHANGE_ME"),
                )
            self.cursor = self.conn.cursor()

            # 切换到指定数据库
            database = config.get("database", "modbusdb")
            validate_sql_identifier(database)
            self.cursor.execute(f"USE {database}")

            print(
                f"已连接到TDengine数据库: {config.get('ip')}:{config.get('port')}/{database}"
            )
            return True
        except MERGER_DB_EXCEPTIONS as e:
            print(f"连接数据库失败: {e}")
            return False

    def update_config(self, main_config: dict):
        """
        更新表合并器配置（支持热加载）

        Args:
            main_config: 从 modbus_config.json 加载的完整配置
        """
        # 提取新的表合并配置
        new_config = main_config.get("table_merger", {})
        if not new_config:
            new_config = self.get_default_config()

        # 线程安全地更新配置
        with self._config_lock:
            self.config = new_config
            print(f"表合并器配置已更新: enabled={self.config.get('enabled', True)}")

    def check_table_exists(self, table_name: str) -> bool:
        """检查表是否存在"""
        try:
            validate_sql_identifier(table_name)
            sql = f"SELECT 1 FROM {table_name} LIMIT 1"
            self.cursor.execute(sql)
            self.cursor.fetchall()
            return True
        except MERGER_DB_EXCEPTIONS:
            return False

    def get_table_columns(self, table_name: str) -> List[str]:
        """获取表的所有列名（排除时间戳）"""
        try:
            validate_sql_identifier(table_name)
            sql = f"DESCRIBE {table_name}"
            self.cursor.execute(sql)
            columns = []
            for row in self.cursor.fetchall():
                if row[0] != "ts":
                    validate_sql_identifier(row[0])
                    columns.append(row[0])
            return columns
        except Exception as e:
            print(f"获取表列失败: {e}")
            return []

    def get_table_structure(self, table_name: str) -> List[Tuple[str, str]]:
        """获取表的结构信息（列名和类型）"""
        try:
            validate_sql_identifier(table_name)
            sql = f"DESCRIBE {table_name}"
            self.cursor.execute(sql)
            rows = self.cursor.fetchall()

            structured_result = []
            for row in rows:
                col_name = row[0]
                col_type = row[1]
                col_length = row[2]

                validate_sql_identifier(col_name)
                if col_type in ["NCHAR", "BINARY"] and col_length and col_length != 0:
                    full_type_def = f"{col_type}({col_length})"
                else:
                    full_type_def = col_type

                structured_result.append((col_name, full_type_def))

            return structured_result
        except Exception as e:
            print(f"获取表结构失败: {e}")
            return []

    def create_merged_table(
        self, table1_name: str, table2_name: str, merged_table_name: str
    ) -> bool:
        """创建合并表"""
        try:
            # 检查源表是否存在
            if not self.check_table_exists(table1_name):
                now = time.time()
                if now - self._last_warn_time.get(table1_name, 0) > 60:
                    print(f"警告: 源表 {table1_name} 不存在")
                    self._last_warn_time[table1_name] = now
                return False
            if not self.check_table_exists(table2_name):
                now = time.time()
                if now - self._last_warn_time.get(table2_name, 0) > 60:
                    print(f"警告: 源表 {table2_name} 不存在")
                    self._last_warn_time[table2_name] = now
                return False

            # 如果合并表已存在，不需要重新创建
            if self.check_table_exists(merged_table_name):
                return True

            # 获取两个表的列及类型
            cols1_details = self.get_table_structure(table1_name)
            cols2_details = self.get_table_structure(table2_name)

            # 合并列定义
            all_cols_def = {}
            for col_name, col_type in cols1_details:
                if col_name != "ts":
                    validate_sql_identifier(col_name)
                    all_cols_def[col_name] = f"{col_name} {col_type}"

            for col_name, col_type in cols2_details:
                if col_name != "ts" and col_name not in all_cols_def:
                    validate_sql_identifier(col_name)
                    all_cols_def[col_name] = f"{col_name} {col_type}"

            # 构建SQL
            cols_def_parts = ["ts TIMESTAMP"]
            for col_def in all_cols_def.values():
                cols_def_parts.append(col_def)

            cols_def = ", ".join(cols_def_parts)
            validate_sql_identifier(merged_table_name)
            sql = f"CREATE TABLE IF NOT EXISTS {merged_table_name} ({cols_def})"

            self.cursor.execute(sql)
            print(f"合并表 {merged_table_name} 创建成功")
            return True
        except Exception as e:
            print(f"创建合并表失败: {e}")
            return False

    def get_last_timestamp(self, table_name: str) -> Optional[int]:
        """获取表中最新的时间戳"""
        try:
            validate_sql_identifier(table_name)
            # 使用 ORDER BY ts DESC LIMIT 1 获取最新时间戳
            sql = f"SELECT ts FROM {table_name} ORDER BY ts DESC LIMIT 1"
            self.cursor.execute(sql)
            rows = self.cursor.fetchall()
            if rows and rows[0] and rows[0][0]:
                ts = rows[0][0]
                if hasattr(ts, "timestamp"):
                    return int(ts.timestamp() * 1000)
                else:
                    return int(ts)
            return None
        except Exception as e:
            print(f"获取最新时间戳失败: {e}")
            return None

    def find_closest_row(
        self, ts1: int, table2_data: List[Tuple], time_window_ms: int
    ) -> Optional[Tuple]:
        """在表2数据中找到时间戳最接近ts1且在时间窗口内的行"""
        closest_row = None
        min_diff = float("inf")

        if hasattr(ts1, "timestamp"):
            ts1_int = int(ts1.timestamp() * 1000)
        elif isinstance(ts1, (int, float)):
            ts1_int = int(ts1)
        else:
            ts1_int = int(ts1)

        for row in table2_data:
            ts2 = row[0]

            if hasattr(ts2, "timestamp"):
                ts2_int = int(ts2.timestamp() * 1000)
            elif isinstance(ts2, (int, float)):
                ts2_int = int(ts2)
            else:
                ts2_int = int(ts2)

            diff = abs(ts1_int - ts2_int)

            if diff <= time_window_ms and diff < min_diff:
                min_diff = diff
                closest_row = row

        return closest_row

    @staticmethod
    def _format_sql_value(val):
        if val is None:
            return "NULL"
        if isinstance(val, str):
            escaped = val.replace("'", "''")
            cleaned = "".join(c for c in escaped if ord(c) >= 32 or c in "\t\n\r")
            return f"'{cleaned}'" if cleaned != "" else "NULL"
        if isinstance(val, bool):
            return "true" if val else "false"
        if isinstance(val, (int, float)):
            try:
                if not math.isfinite(float(val)):
                    return "NULL"
            except (TypeError, ValueError):
                return "NULL"
        return str(val)

    def incremental_merge(
        self,
        table1_name: str,
        table2_name: str,
        merged_table_name: str,
        time_window_ms: int,
    ) -> Tuple[int, int]:
        """
        增量合并两个表的数据

        Returns:
            (处理的行数, 匹配的行数)
        """
        with self._db_lock:
            try:
                validate_sql_identifier(table1_name)
                validate_sql_identifier(table2_name)
                validate_sql_identifier(merged_table_name)
                # 确保合并表存在
                if not self.create_merged_table(
                    table1_name, table2_name, merged_table_name
                ):
                    return 0, 0

                # 获取最后处理的时间戳
                last_ts = self.last_processed_timestamps.get(merged_table_name, 0)

                # 获取表1的最新时间戳
                max_ts1 = self.get_last_timestamp(table1_name)
                if max_ts1 is None:
                    print(f"  表 {table1_name} 没有数据")
                    return 0, 0

                # 如果没有新数据，直接返回
                if max_ts1 <= last_ts:
                    return 0, 0

                # 查询新增数据（从上次处理时间+1开始）
                # 首次运行时，从0开始查询所有数据
                start_time = last_ts + 1 if last_ts > 0 else 0

                sql1 = f"SELECT * FROM {table1_name} WHERE ts >= {start_time} AND ts <= {max_ts1} ORDER BY ts"
                self.cursor.execute(sql1)
                new_data_t1 = self.cursor.fetchall()

                if not new_data_t1:
                    print(
                        f"  表 {table1_name} 在时间范围 {start_time} - {max_ts1} 内没有新数据"
                    )
                    return 0, 0

                print(f"  从 {table1_name} 查询到 {len(new_data_t1)} 条新数据")

                # 只查询表2在相关时间范围内的数据（start_time - time_window_ms ~ max_ts1 + time_window_ms）
                # 避免每次查询表2的全部数据导致性能问题
                t2_start = max(0, start_time - time_window_ms)
                t2_end = max_ts1 + time_window_ms
                sql2 = f"SELECT * FROM {table2_name} WHERE ts >= {t2_start} AND ts <= {t2_end} ORDER BY ts"
                self.cursor.execute(sql2)
                table2_all_data = self.cursor.fetchall()
                print(f"  从 {table2_name} 查询到 {len(table2_all_data)} 条匹配范围数据")

                # 获取列信息
                cols1 = self.get_table_columns(table1_name)
                cols2 = self.get_table_columns(table2_name)
                all_merged_cols = self.get_table_columns(merged_table_name)
                for col_name in all_merged_cols:
                    validate_sql_identifier(col_name)

                # 准备插入的数据
                insert_data = []
                matched_count = 0
                processed_count = 0

                for t1_row in new_data_t1:
                    t1_ts = t1_row[0]

                    # 将时间戳转换为毫秒时间戳（整数）
                    if hasattr(t1_ts, "timestamp"):
                        t1_ts_int = int(t1_ts.timestamp() * 1000)
                    elif isinstance(t1_ts, str):
                        dt = datetime.strptime(t1_ts, "%Y-%m-%d %H:%M:%S.%f")
                        t1_ts_int = int(dt.timestamp() * 1000)
                    else:
                        t1_ts_int = int(t1_ts)

                    # 寻找表2中时间最接近的行
                    closest_t2_row = self.find_closest_row(
                        t1_ts, table2_all_data, time_window_ms
                    )

                    # 构建合并行
                    merged_row = [str(t1_ts_int)]

                    for col_name in all_merged_cols:
                        if col_name in cols1:
                            col_idx = cols1.index(col_name) + 1
                            if col_idx < len(t1_row):
                                val = t1_row[col_idx]
                                merged_row.append(self._format_sql_value(val))
                            else:
                                merged_row.append("NULL")
                        elif closest_t2_row and col_name in cols2:
                            col_idx = cols2.index(col_name) + 1
                            if col_idx < len(closest_t2_row):
                                val = closest_t2_row[col_idx]
                                merged_row.append(self._format_sql_value(val))
                                matched_count += 1
                            else:
                                merged_row.append("NULL")
                        else:
                            merged_row.append("NULL")

                    insert_data.append(f"({','.join(merged_row)})")
                    processed_count += 1

                # 分批插入（每批最多100条，避免SQL语句过长）
                if insert_data:
                    all_cols = ["ts"] + all_merged_cols
                    for col_name in all_cols:
                        validate_sql_identifier(col_name)
                    cols_str = ",".join(all_cols)

                    batch_size = 100
                    total_inserted = 0

                    for i in range(0, len(insert_data), batch_size):
                        batch = insert_data[i : i + batch_size]
                        sql = f"INSERT INTO {merged_table_name} ({cols_str}) VALUES {','.join(batch)}"
                        self.cursor.execute(sql)
                        total_inserted += len(batch)

                    print(f"  成功插入 {total_inserted} 条数据到 {merged_table_name}")

                    # 更新最后处理时间戳
                    self.last_processed_timestamps[merged_table_name] = max_ts1
                else:
                    print(f"  没有数据需要插入")

                return processed_count, matched_count

            except Exception as e:
                print(f"增量合并失败: {e}")
                import traceback

                traceback.print_exc()
                return 0, 0

    async def run_continuous_merge(self):
        """持续运行合并任务"""
        if not self.config.get("enabled", True):
            # 表合并功能未启用，静默返回
            return

        if not self.connect():
            print("无法连接到数据库，表合并功能无法启动")
            return

        self.running = True
        with self._config_lock:
            merge_interval = self.config.get("merge_interval_seconds", 1)
            time_window_ms = self.config.get("time_window_ms", 100)
            merges = list(self.config.get("merges", []))

        print(f"表合并服务已启动，合并间隔: {merge_interval}秒")
        print(f"配置了 {len(merges)} 个合并任务")

        # 首次启动时，将每个合并任务的起始时间设置为源表的当前最新时间戳
        # 这样只处理启动后采集到的新数据，不回溯旧数据
        for merge_config in merges:
            if not merge_config.get("enabled", True):
                continue
            table1 = merge_config.get("source_table1")
            target = merge_config.get("target_table")
            if not table1 or not target:
                continue
            if target not in self.last_processed_timestamps:
                current_max_ts = self.get_last_timestamp(table1)
                if current_max_ts is not None:
                    self.last_processed_timestamps[target] = current_max_ts
                    print(
                        f"  跳过 {table1} 的历史数据，从当前最新时间戳开始: {current_max_ts}"
                    )
                else:
                    print(f"  表 {table1} 暂无数据，等待新数据...")

        cycle_count = 0
        while self.running:
            try:
                with self._config_lock:
                    enabled = self.config.get("enabled", True)
                    merge_interval = self.config.get("merge_interval_seconds", 1)
                    time_window_ms = self.config.get("time_window_ms", 100)
                    merges = list(self.config.get("merges", []))
                if not enabled:
                    await asyncio.sleep(max(0.5, merge_interval))
                    continue
                cycle_count += 1

                # 每60个周期（约60秒）输出一次状态日志
                if cycle_count % 60 == 1:
                    print(
                        f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
                        f"表合并服务运行中... (周期: {cycle_count})"
                    )

                for merge_config in merges:
                    if not merge_config.get("enabled", True):
                        continue

                    table1 = merge_config.get("source_table1")
                    table2 = merge_config.get("source_table2")
                    target = merge_config.get("target_table")

                    if not table1 or not table2 or not target:
                        continue

                    # 将同步 DB 操作放入 executor，避免阻塞事件循环
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(
                        None, self.incremental_merge, table1, table2, target, time_window_ms
                    )

                await asyncio.sleep(merge_interval)

            except Exception as e:
                print(
                    f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] "
                    f"合并过程中发生错误: {e}"
                )

                # 安全清理旧连接
                try:
                    if self.cursor:
                        self.cursor.close()
                except MERGER_DB_EXCEPTIONS:
                    pass
                finally:
                    self.cursor = None

                try:
                    if self.conn:
                        self.conn.close()
                except MERGER_DB_EXCEPTIONS:
                    pass
                finally:
                    self.conn = None

                # 等待后尝试重新连接
                await asyncio.sleep(1)

                try:
                    if not self.connect():
                        print("重新连接数据库失败，将在下次尝试...")
                    else:
                        print("重新连接数据库成功")
                except Exception as reconnect_error:
                    print(f"重新连接失败: {reconnect_error}")

                import traceback

                traceback.print_exc()
                await asyncio.sleep(merge_interval)

    def stop(self):
        """停止合并服务（安全关闭连接）"""
        self.running = False

        with self._db_lock:
            # 安全关闭 cursor
            if self.cursor:
                try:
                    self.cursor.close()
                except MERGER_DB_EXCEPTIONS as e:
                    print(f"关闭 cursor 时出错: {e}")
                finally:
                    self.cursor = None

            # 安全关闭连接
            if self.conn:
                try:
                    self.conn.close()
                except MERGER_DB_EXCEPTIONS as e:
                    print(f"关闭连接时出错: {e}")
                finally:
                    self.conn = None

        print("表合并服务已停止")

    def __del__(self):
        """析构函数，确保资源释放"""
        self.stop()

    def __enter__(self):
        """支持上下文管理器"""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """支持上下文管理器"""
        self.stop()
        return False
