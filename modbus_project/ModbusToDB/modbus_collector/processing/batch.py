import os
import json
import time
import threading
import atexit
from datetime import datetime

# 批号状态持久化文件路径（默认）
DEFAULT_STATE_FILE = "batch_state.json"


class BatchNumberGenerator:
    """批号生成管理器（支持状态持久化）

    解决的问题：
    1. 程序重启后批号重置为1 的问题
    2. 状态持久化到文件，防止数据丢失
    3. 线程安全的状态访问
    """

    def __init__(self, state_file=None, auto_persist=True, persist_interval=60):
        """
        初始化批号生成器

        Args:
            state_file: 状态持久化文件路径，None 表示不持久化
            auto_persist: 是否自动定期持久化
            persist_interval: 自动持久化间隔（秒）
        """
        self.device_states = {}  # {(ip, port): DeviceBatchState}
        self.metrics = {"total_batches": 0, "current_batch_count": 0}
        # 存储外部设备寄存器的值，用于跨设备重置检查
        # 结构: {(device_id, register_address): last_value}
        self.external_register_values = {}

        # 状态持久化相关
        self._lock = threading.RLock()  # 线程安全锁
        self._state_file = state_file
        self._auto_persist = auto_persist
        self._persist_interval = persist_interval
        self._last_persist_time = 0
        self._dirty = False  # 标记是否有未持久化的更改

        # 如果指定了状态文件，尝试从文件恢复状态
        if self._state_file:
            self._load_state_from_file()
            # 注意：不再使用 atexit.register — 后台 persist 线程已负责定期保存
            # atexit 在 __del__ 中会导致死锁（_lock 被 persist 线程持有）

        # ✅ 修复：启动后台线程定期持久化状态，防止atexit不可靠（kill -9、崩溃、断电时atexit不执行）
        self._persist_thread = None
        self._persist_stop_event = threading.Event()
        if self._state_file and self._auto_persist:
            self._start_persist_thread()

    def _start_persist_thread(self):
        """启动后台持久化线程"""

        def persist_worker():
            while not self._persist_stop_event.is_set():
                # 每隔 persist_interval 秒检查并持久化
                self._persist_stop_event.wait(self._persist_interval)
                if not self._persist_stop_event.is_set():
                    self.check_and_persist()
            # 线程退出前执行最后一次保存
            try:
                if self._dirty:
                    self._save_state_to_file()
                    print("[批号状态] 后台线程退出前已执行最后一次保存")
            except Exception as e:
                print(f"[批号状态] 退出前保存失败: {e}")

        self._persist_thread = threading.Thread(target=persist_worker, daemon=True)
        self._persist_thread.start()
        print(f"[批号状态] 后台持久化线程已启动，间隔: {self._persist_interval}秒")

    def stop_persist_thread(self):
        """停止后台持久化线程"""
        if self._persist_thread and self._persist_thread.is_alive():
            self._persist_stop_event.set()
            self._persist_thread.join(timeout=5)
            print("[批号状态] 后台持久化线程已停止")

    def __del__(self):
        """析构函数：停止后台线程（非阻塞，避免死锁）"""
        # 只停止后台持久化线程（非阻塞 join timeout=0.5s）
        # 后台线程退出前会执行最后一次保存
        try:
            if self._persist_thread and self._persist_thread.is_alive():
                self._persist_stop_event.set()
                self._persist_thread.join(timeout=0.5)
        except Exception:
            pass  # 析构时不能抛异常

    def get_device_state(self, device_key):
        """获取设备批号状态（线程安全）"""
        with self._lock:
            if device_key not in self.device_states:
                self.device_states[device_key] = DeviceBatchState()
            return self.device_states[device_key]

    def _load_state_from_file(self):
        """从文件加载批号状态"""
        if not self._state_file or not os.path.exists(self._state_file):
            return False

        try:
            with open(self._state_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            # 恢复设备状态
            for device_key_str, state_data in data.get("device_states", {}).items():
                # 将字符串key转换回元组
                if ":" in device_key_str:
                    ip, port = device_key_str.rsplit(":", 1)
                    device_key = (ip, int(port))
                    self.device_states[device_key] = DeviceBatchState.from_dict(
                        state_data
                    )

            # 恢复指标
            self.metrics = data.get(
                "metrics", {"total_batches": 0, "current_batch_count": 0}
            )

            print(f"[批号状态] 从文件恢复成功: {len(self.device_states)} 个设备")
            return True

        except (json.JSONDecodeError, OSError, ValueError) as e:
            print(f"[批号状态] 加载失败: {e}")
            return False

    def _save_state_to_file(self):
        """保存批号状态到文件"""
        if not self._state_file:
            return False

        with self._lock:
            try:
                # 准备序列化数据
                data = {
                    "device_states": {},
                    "metrics": self.metrics,
                    "last_saved": datetime.now().isoformat(),
                }

                # 将设备状态转换为可序列化格式
                for device_key, state in self.device_states.items():
                    # 将元组key转换为字符串
                    device_key_str = f"{device_key[0]}:{device_key[1]}"
                    data["device_states"][device_key_str] = state.to_dict()

                # 原子写入：先写入临时文件，然后重命名
                temp_file = f"{self._state_file}.tmp"
                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)

                # 重命名临时文件为目标文件（原子操作）
                os.replace(temp_file, self._state_file)

                self._dirty = False
                self._last_persist_time = time.time()
                return True

            except (OSError, ValueError) as e:
                print(f"[批号状态] 保存失败: {e}")
                return False

    def check_and_persist(self, force=False):
        """检查并执行持久化（如果需要）

        Args:
            force: 强制持久化，忽略时间间隔检查

        Returns:
            bool: 是否执行了持久化
        """
        if not self._state_file or not self._auto_persist:
            return False

        current_time = time.time()

        # 检查是否需要持久化
        if force or (
            self._dirty
            and current_time - self._last_persist_time >= self._persist_interval
        ):
            return self._save_state_to_file()

        return False

    def mark_dirty(self):
        """标记状态已更改，需要持久化"""
        self._dirty = True

    def restore_device_state(
        self,
        device_key,
        last_batch_id,
        last_trigger_value,
        batch_config,
        restore_mode="full",
    ):
        """从数据库恢复设备的批号状态，防止重启后批号重置

        Args:
            device_key: (ip, port) 设备标识
            last_batch_id: 数据库中最新的批号值
            last_trigger_value: 数据库中最新的触发寄存器值
            batch_config: 批号配置
            restore_mode: 恢复模式 'full' | 'batch_only' | 'failed'

        Returns:
            bool: 是否恢复成功
        """
        if not last_batch_id:
            return False

        device_state = self.get_device_state(device_key)

        # ✅ 修复：严格清洗和验证批号格式（YYYYMMDD_XXXXX）
        import re

        raw_batch_id = str(last_batch_id) if last_batch_id else ""
        # 去除 null 字符和尾部垃圾
        cleaned_id = raw_batch_id.rstrip("\x00").strip()
        # 严格匹配标准格式
        match = re.match(r"^(\d{8}_\d{5})$", cleaned_id)
        if match:
            batch_id_str = match.group(1)
        else:
            # 尝试提取符合格式的部分
            partial_match = re.match(r"^(\d{8}_\d{5})", cleaned_id)
            if partial_match:
                batch_id_str = partial_match.group(1)
                print(f"[批号清洗] 从 '{cleaned_id[:30]}...' 提取到 '{batch_id_str}'")
            else:
                # 完全不匹配，记录错误并使用原始值前14字符
                print(
                    f"[批号清洗错误] 无法解析批号: '{cleaned_id[:50]}...'，使用截取值"
                )
                batch_id_str = cleaned_id[:14] if len(cleaned_id) >= 14 else cleaned_id

        device_state.current_batch_number = batch_id_str
        device_state.batch_trigger_value = last_trigger_value
        device_state.is_restored = True

        # 标记是否缺少触发基线（用于首次采样时的特殊处理）
        if restore_mode == "batch_only" or last_trigger_value is None:
            device_state.restored_without_trigger_baseline = True
        else:
            device_state.restored_without_trigger_baseline = False

        # 解析格式类型
        format_raw = batch_config.get("format", "auto_increment")
        format_mapping = {
            "自动递增（1, 2, 3...）": "auto_increment",
            "时间戳+序号（TS20250606_001）": "timestamp_sequence",
            "日期+序号（20250606_001）": "date_sequence",
            "自定义前缀+序号": "custom_prefix",
        }
        format_type = format_mapping.get(format_raw, format_raw)

        # ✅ 增强异常处理：解析批号，失败时尝试提取有效信息或使用默认值
        parse_error = None
        try:
            if format_type == "auto_increment":
                device_state.sequence_number = int(batch_id_str)

            elif format_type == "date_sequence":
                # 格式: 20260322_00001
                parts = batch_id_str.split("_")
                if len(parts) >= 2:
                    device_state.last_batch_date = parts[0]
                    device_state.sequence_number = int(parts[-1])
                else:
                    raise ValueError(f"日期序号格式不正确，期望格式为: YYYYMMDD_00001")

            elif format_type == "timestamp_sequence":
                # 格式: 12345678_001（时间戳前缀不含日期，用当前日期补充）
                parts = batch_id_str.split("_")
                if len(parts) >= 2:
                    device_state.sequence_number = int(parts[-1])
                    device_state.last_batch_date = datetime.now().strftime("%Y%m%d")
                else:
                    raise ValueError(f"时间戳序号格式不正确，期望格式为: TS_001")

            elif format_type == "custom_prefix":
                # 格式: PREFIX_20260322_000001
                parts = batch_id_str.split("_")
                if len(parts) >= 3:
                    device_state.custom_prefix = parts[0]
                    device_state.last_batch_date = parts[-2]
                    device_state.sequence_number = int(parts[-1])
                else:
                    raise ValueError(
                        f"自定义前缀序号格式不正确，期望格式为: PREFIX_YYYYMMDD_000001"
                    )

        except (ValueError, IndexError) as e:
            parse_error = e
            print(f"[WARNING] 解析批号 '{batch_id_str}' 失败: {e}")

            # ✅ 尝试从批号中提取有效信息
            print(f"[INFO] 尝试从批号 '{batch_id_str}' 中提取有效信息...")
            extracted = False

            try:
                # 尝试1：直接转换为整数
                device_state.sequence_number = int(batch_id_str)
                print(f"[INFO] 成功将批号转换为整数: {device_state.sequence_number}")
                extracted = True
            except (ValueError, TypeError):
                # 尝试2：尝试提取最后一个数字部分
                import re

                numbers = re.findall(r"\d+", batch_id_str)
                if numbers:
                    device_state.sequence_number = int(numbers[-1])
                    print(
                        f"[INFO] 成功从批号中提取最后一个数字: {device_state.sequence_number}"
                    )
                    extracted = True

            # ✅ 如果完全失败，使用默认起始值
            if not extracted:
                start_value = batch_config.get("start_value", 0)
                device_state.sequence_number = start_value
                print(
                    f"[WARNING] 无法从批号 '{batch_id_str}' 中提取有效信息，使用默认起始值: {start_value}"
                )

        # ✅ 序列号验证机制：检查序列号的合理性
        validation_passed = True
        start_value = batch_config.get("start_value", 0)

        # 检查1：序列号是否为负数
        if (
            device_state.sequence_number is not None
            and device_state.sequence_number < 0
        ):
            print(
                f"[WARNING] 序列号为负数: {device_state.sequence_number}，将使用默认起始值: {start_value}"
            )
            device_state.sequence_number = start_value
            validation_passed = False

        # 检查2：序列号是否过大（例如超过 10^9）
        if (
            device_state.sequence_number is not None
            and device_state.sequence_number > 1_000_000_000
        ):
            print(
                f"[WARNING] 序列号过大: {device_state.sequence_number}，可能存在数据异常，将使用默认起始值: {start_value}"
            )
            device_state.sequence_number = start_value
            validation_passed = False

        # 检查3：日期是否合理（不能是未来的日期）
        if device_state.last_batch_date:
            try:
                from datetime import datetime

                batch_date = datetime.strptime(
                    device_state.last_batch_date, "%Y%m%d"
                ).date()
                today = datetime.now().date()
                if batch_date > today:
                    print(
                        f"[WARNING] 批号日期是未来日期: {device_state.last_batch_date}，将使用今天日期"
                    )
                    device_state.last_batch_date = today.strftime("%Y%m%d")
                    validation_passed = False
            except (ValueError, TypeError) as e:
                print(
                    f"[WARNING] 日期格式不正确: {device_state.last_batch_date}，将使用今天日期: {e}"
                )
                device_state.last_batch_date = datetime.now().strftime("%Y%m%d")
                validation_passed = False

        if not validation_passed:
            print(f"[WARNING] 设备 {device_key} 序列号验证失败，已使用默认值进行修正")

        mode_desc = (
            "完整恢复"
            if restore_mode == "full"
            else "仅批号恢复（首次采样将补记触发基线）"
        )
        print(
            f"[恢复] 设备 {device_key} 批号状态已恢复: "
            f"batch_id={batch_id_str}, seq={device_state.sequence_number}, trigger={last_trigger_value}, 模式={mode_desc}"
        )
        return True

    def generate_batch_number(
        self, device_key, batch_config, trigger_value, current_timestamp
    ):
        """
        生成批号

        参数:
            device_key: (ip, port)
            batch_config: 批号配置
            trigger_value: 触发寄存器当前值
            current_timestamp: 当前时间戳

        返回: (batch_number, should_update)
        """
        if not batch_config or not batch_config.get("enabled", False):
            return None, False

        device_state = self.get_device_state(device_key)

        # 获取配置参数
        trigger_register = batch_config.get("trigger_register")
        start_value = batch_config.get("start_value", 0)
        start_value_mode = batch_config.get("trigger_start_value_mode", "exact")
        direction = batch_config.get("growth_direction", "up")
        reset_condition_raw = batch_config.get("reset_condition", "reset_to_zero")
        format_raw = batch_config.get(
            "format", "auto_increment"
        )  # 使用 'format' 而不是 'batch_format'
        field_name = batch_config.get("batch_field_name", "batch_number")

        # 获取触发模式（新增）
        trigger_mode = batch_config.get(
            "trigger_mode", "monotonic"
        )  # 默认为单调递增模式

        # 中文格式名到英文格式名的映射
        format_mapping = {
            "自动递增（1, 2, 3...）": "auto_increment",
            "时间戳+序号（TS20250606_001）": "timestamp_sequence",
            "日期+序号（20250606_001）": "date_sequence",
            "自定义前缀+序号": "custom_prefix",
        }
        format_type = format_mapping.get(format_raw, format_raw)

        # 根据触发模式判断是否生成新批号
        should_generate_new = False

        if trigger_mode == "value_change":
            # 值改变模式：寄存器值发生任意变化就触发新批号
            should_generate_new = self._check_value_change_condition(
                device_state, trigger_value
            )
            if should_generate_new:
                print(
                    f"[值改变模式] 检测到值变化: {device_state.batch_trigger_value} -> {trigger_value}"
                )
        else:
            # 单调递增模式：使用原有的重置条件检查
            # 检查是否为外部设备重置条件
            if (
                "外部设备" in reset_condition_raw
                and "external_device_reset" in batch_config
            ):
                # 使用外部设备重置检查
                should_generate_new = self._check_external_device_reset_condition(
                    device_key, batch_config, device_state
                )
            else:
                # 中文重置条件到英文的映射
                reset_mapping = {
                    "值回到起始值（自动重置）": "reset_to_zero",
                    "值小于上次值（视为新批号）": "value_decrease",
                    "值改变时生成新批号（每次变化+1）": "value_change",
                    "手动重置": "manual",
                }
                reset_condition = reset_mapping.get(
                    reset_condition_raw, reset_condition_raw
                )

                # 使用原有的重置条件检查
                should_generate_new = self._check_reset_condition(
                    device_state,
                    trigger_value,
                    start_value,
                    direction,
                    reset_condition,
                    start_value_mode,
                )

        # 特殊处理：恢复后首次采样且缺少触发基线
        # 此时应继续使用恢复的批号，并补记触发基线，而不是生成新批号
        if device_state.restored_without_trigger_baseline:
            device_state.batch_trigger_value = trigger_value
            device_state.restored_without_trigger_baseline = False  # 清除标记
            self.mark_dirty()
            print(
                f"[恢复后首次采样] 设备 {device_key} 补记触发基线: {trigger_value}，继续使用批号: {device_state.current_batch_number}"
            )
            return device_state.current_batch_number, False

        if should_generate_new or device_state.current_batch_number is None:
            # 生成新的批号
            batch_number = self._generate_new_batch_number(
                device_state, format_type, start_value, current_timestamp, batch_config
            )
            device_state.current_batch_number = batch_number
            device_state.batch_start_time = current_timestamp
            device_state.batch_trigger_value = trigger_value
            self.metrics["total_batches"] += 1

            # 标记状态已更改，需要持久化
            self.mark_dirty()

            print(f"生成新批号: {batch_number} (设备: {device_key})")
            return batch_number, True

        # 更新最新的触发值（用于下次重置条件判断）
        if device_state.batch_trigger_value != trigger_value:
            device_state.batch_trigger_value = trigger_value
            self.mark_dirty()

        # 返回当前批号
        return device_state.current_batch_number, False

    def _check_value_change_condition(self, device_state, current_value):
        """
        检查值改变条件 - 支持所有数据类型（INT/FLOAT/STRING/BOOL）

        参数:
            device_state: 设备批号状态
            current_value: 当前寄存器值

        返回: 是否应该生成新批号
        """
        if device_state.batch_trigger_value is None:
            # 首次读取，不生成新批号，但记录值
            return False

        last_value = device_state.batch_trigger_value

        # 处理不同数据类型的比较
        try:
            # 尝试数值比较
            if isinstance(current_value, bool) and isinstance(last_value, bool):
                # BOOL 类型比较
                return current_value != last_value
            elif isinstance(current_value, (int, float)) and isinstance(
                last_value, (int, float)
            ):
                # 数值类型比较（考虑浮点数精度）
                if isinstance(current_value, float) or isinstance(last_value, float):
                    # 浮点数比较，使用相对误差
                    if abs(last_value) < 1e-10:
                        return abs(current_value - last_value) > 1e-10
                    else:
                        return abs((current_value - last_value) / last_value) > 1e-6
                else:
                    # 整数比较
                    return current_value != last_value
            elif isinstance(current_value, str) and isinstance(last_value, str):
                # 字符串类型比较
                return current_value.strip() != last_value.strip()
            else:
                # 混合类型或其他类型，转换为字符串比较
                return str(current_value) != str(last_value)
        except Exception as e:
            print(f"值比较异常: {e}, 当前值={current_value}, 上次值={last_value}")
            return str(current_value) != str(last_value)

    def _check_reset_condition(
        self,
        device_state,
        current_value,
        start_value,
        direction,
        reset_condition,
        start_value_mode="exact",
    ):
        """
        检查是否满足重置条件（单调递增模式使用）

        参数:
            device_state: 设备批号状态
            current_value: 当前寄存器值
            start_value: 起始值
            direction: 增长方向
            reset_condition: 重置条件
            start_value_mode: 起始值匹配模式

        返回: 是否应该生成新批号
        """
        if device_state.batch_trigger_value is None:
            return False

        last_value = device_state.batch_trigger_value

        try:
            last_val_num = float(last_value)
            curr_val_num = float(current_value)
            start_val_num = float(start_value)
        except (ValueError, TypeError):
            # 非数值，进行字符串比较
            last_val_num = None
            curr_val_num = None
            start_val_num = None

        start_candidates = self._get_start_candidates(start_value, start_value_mode)
        start_threshold = max(start_candidates) if start_candidates else start_value

        if reset_condition == "reset_to_zero":
            # 单调递增后值回到起始值时生成新批号
            # 典型场景：计数器从0递增到n，然后回到0，表示新的一批
            if last_val_num is not None and curr_val_num is not None:
                # 情况1：值从高位回到起始值，生成新批号
                if (
                    last_val_num > start_threshold
                    and curr_val_num in start_candidates
                ):
                    print(
                        f"[单调递增] 值从 {last_val_num} 回到起始值 {curr_val_num}，生成新批号"
                    )
                    return True
                # 情况2：值从高位直接跳到比起始值更大的值（计数器快速增加后重置再增加）
                # 检测到值突然变小但又大于起始值，也可能是新的一批
                if last_val_num > curr_val_num and curr_val_num > start_threshold:
                    # 值下降了但没到起始值，可能是中间跳过了起始值
                    print(
                        f"[单调递增] 值从 {last_val_num} 下降到 {curr_val_num}（未到起始值），生成新批号"
                    )
                    return True
            else:
                # 字符串比较
                if (
                    not self._value_matches_start(last_value, start_candidates)
                    and self._value_matches_start(current_value, start_candidates)
                ):
                    return True

        elif reset_condition == "reset_and_grow":
            # 单调递增(0/1→n)后回到起始值再增长时生成新批号
            # 典型场景：等待值完全回到起始值，然后再次开始增长时才生成新批号
            if last_val_num is not None and curr_val_num is not None:
                # 当值从高位回到起始值时，标记为已重置
                if (
                    last_val_num > start_threshold
                    and curr_val_num in start_candidates
                ):
                    device_state.was_reset = True
                    print(
                        f"[单调递增-等待增长] 值回到起始值 {curr_val_num}，等待再次增长"
                    )
                    return False
                # 当已标记为重置状态，且值开始增长时，生成新批号
                elif device_state.was_reset and curr_val_num > start_threshold:
                    device_state.was_reset = False
                    print(
                        f"[单调递增-等待增长] 值从起始值开始增长到 {curr_val_num}，生成新批号"
                    )
                    return True

        elif reset_condition == "value_decrease":
            # 值减少（含掉到0/1）才生成新批号，值增加/持平保持当前批号
            if last_val_num is not None and curr_val_num is not None:
                # 只有值下降时才触发（包括下降到0/1）
                if curr_val_num < last_val_num:
                    print(
                        f"[值减少模式] 值从 {last_val_num} 减少到 {curr_val_num}，生成新批号"
                    )
                    return True
            else:
                # 非数值比较：仅在变为'0'或'1'且上次值存在且不同且可认为是下降时触发
                current_str = str(current_value)
                last_str = str(last_value) if last_value is not None else None
                if (
                    current_str in ("0", "1")
                    and last_str is not None
                    and current_str != last_str
                ):
                    return True

        elif reset_condition == "value_change":
            # 值改变时生成新批号（每次变化都+1）
            if last_val_num is not None and curr_val_num is not None:
                # 数值比较：只要值改变就生成新批号
                if curr_val_num != last_val_num:
                    return True
            else:
                # 非数值比较：只要值改变就生成新批号
                if current_value != last_value:
                    return True

        elif reset_condition == "every_cycle":
            # 每个采集周期生成新批号
            return True

        return False

    @staticmethod
    def _get_start_candidates(start_value, start_value_mode):
        """返回可接受的起始值列表。"""
        try:
            base_value = float(start_value)
        except (TypeError, ValueError):
            base_value = start_value

        if start_value_mode == "zero_or_one":
            return [0.0, 1.0]
        if isinstance(base_value, (int, float)):
            return [float(base_value)]
        return [start_value]

    @staticmethod
    def _value_matches_start(value, start_candidates):
        """判断值是否命中任一起始值。"""
        for candidate in start_candidates:
            try:
                if float(value) == float(candidate):
                    return True
            except (TypeError, ValueError):
                if str(value) == str(candidate):
                    return True
        return False

    def _generate_new_batch_number(
        self,
        device_state,
        format_type,
        start_value,
        current_timestamp,
        batch_config=None,
    ):
        """生成新批号 - 每日自动清零序号

        ✅ 说明：当前使用采集时刻的日期作为批号日期
        - 正常情况下，采集时间与数据时间一致，批号正确
        - 极端情况下（数据延迟、时间不同步），批号日期可能与数据实际日期不一致
        - 如果需要严格按数据日期分组，建议：
          1. 确保采集设备与 Modbus 设备时间同步
          2. 或者在配置中添加时间寄存器，使用设备时间
        """
        current_dt = datetime.fromtimestamp(current_timestamp / 1000)
        current_date = current_dt.strftime("%Y%m%d")

        if format_type == "auto_increment":
            # 序列号自增
            device_state.sequence_number = (
                device_state.sequence_number or start_value - 1
            ) + 1
            return str(device_state.sequence_number)

        elif format_type == "date_sequence":
            # 日期+序列号（每日清零）
            # 检查是否跨日期，如果跨日期则重置序列号为1
            if device_state.last_batch_date != current_date:
                device_state.sequence_number = 1
                device_state.last_batch_date = current_date
                # ✅ 记录日期变更日志，便于调试
                print(f"[日期变更] 检测到日期变更: {current_date}，序号重置为1")
            else:
                # 同一天内继续递增
                device_state.sequence_number = (device_state.sequence_number or 0) + 1
            return f"{current_date}_{str(device_state.sequence_number).zfill(5)}"

        elif format_type == "timestamp_sequence":
            # 时间戳+序列号（每日清零）
            if device_state.last_batch_date != current_date:
                device_state.sequence_number = start_value
                device_state.last_batch_date = current_date
            else:
                device_state.sequence_number = (
                    device_state.sequence_number or start_value - 1
                ) + 1
            ts_str = str(int(current_timestamp))[-8:]  # 使用后8位
            return f"{ts_str}_{str(device_state.sequence_number).zfill(3)}"

        elif format_type == "custom_prefix":
            # 自定义前缀+日期+序列号（每日清零）
            if device_state.last_batch_date != current_date:
                device_state.sequence_number = start_value
                device_state.last_batch_date = current_date
            else:
                device_state.sequence_number = (
                    device_state.sequence_number or start_value - 1
                ) + 1
            prefix = device_state.custom_prefix or "BATCH"
            return (
                f"{prefix}_{current_date}_{str(device_state.sequence_number).zfill(6)}"
            )

        elif format_type == "timestamp":
            # 纯时间戳
            return str(int(current_timestamp))

        else:
            # 默认
            return str(
                datetime.fromtimestamp(current_timestamp / 1000).strftime(
                    "%Y%m%d%H%M%S"
                )
            )

    def get_metrics(self):
        """获取统计信息"""
        return {
            "total_batches": self.metrics["total_batches"],
            "current_batch_count": self.metrics["current_batch_count"],
        }

    def update_external_register_value(self, device_id, register_address, value):
        """更新外部设备寄存器的值，用于跨设备重置检查

        Args:
            device_id: 外部设备ID (格式: "ip_port")
            register_address: 寄存器地址
            value: 寄存器当前值
        """
        key = (device_id, register_address)
        self.external_register_values[key] = value

    def _check_external_device_reset_condition(
        self, device_key, batch_config, device_state
    ):
        """检查基于外部设备寄存器的重置条件

        Args:
            device_key: 目标设备key ((ip, port))
            batch_config: 批号配置
            device_state: 设备批号状态

        Returns:
            bool: 是否应该生成新批号
        """
        ext_cfg = batch_config.get("external_device_reset", {})
        ext_ip = ext_cfg.get("ip")
        ext_port = ext_cfg.get("port")
        ext_addr = ext_cfg.get("address")
        condition = ext_cfg.get("condition", "equal_1")

        # 构建外部设备ID
        external_device_id = f"{ext_ip}_{ext_port}"
        key = (external_device_id, ext_addr)

        # 获取外部寄存器的当前值
        current_value = self.external_register_values.get(key)

        if current_value is None:
            # 外部寄存器还没有值，不重置
            return False

        # 获取目标设备的状态（使用设备key作为标识）
        last_reset_key = f"last_external_reset_{external_device_id}_{ext_addr}"
        last_reset_value = device_state.__dict__.get(last_reset_key)

        should_reset = False

        if condition == "equal_1":
            should_reset = current_value == 1
        elif condition == "greater_0":
            should_reset = current_value > 0
        elif condition == "change_true":
            # 检测从False/0变为True/1
            if last_reset_value is not None:
                should_reset = last_reset_value == 0 and current_value == 1
            else:
                should_reset = current_value == 1

        # 更新上次外部寄存器的值
        device_state.__dict__[last_reset_key] = current_value

        return should_reset


class DeviceBatchState:
    """设备批号状态（支持序列化）"""

    def __init__(self):
        self.current_batch_number = None  # 当前批号
        self.batch_start_time = None  # 批号开始时间
        self.batch_trigger_value = None  # 批号触发值
        self.sequence_number = None  # 序列号计数器
        self.was_reset = False  # 是否被重置过
        self.custom_prefix = "BATCH"  # 自定义前缀
        self.last_batch_date = None  # 上次批号日期（用于每日重置序号）
        self.restored_without_trigger_baseline = False  # 恢复时缺少触发基线标记
        self.is_restored = False  # 是否从数据库恢复

    def to_dict(self):
        """将状态序列化为字典"""
        return {
            "current_batch_number": self.current_batch_number,
            "batch_start_time": self.batch_start_time,
            "batch_trigger_value": self.batch_trigger_value,
            "sequence_number": self.sequence_number,
            "was_reset": self.was_reset,
            "custom_prefix": self.custom_prefix,
            "last_batch_date": self.last_batch_date,
            "restored_without_trigger_baseline": self.restored_without_trigger_baseline,
            "is_restored": self.is_restored,
        }

    @classmethod
    def from_dict(cls, data):
        """从字典反序列化状态"""
        state = cls()
        state.current_batch_number = data.get("current_batch_number")
        state.batch_start_time = data.get("batch_start_time")
        state.batch_trigger_value = data.get("batch_trigger_value")
        state.sequence_number = data.get("sequence_number")
        state.was_reset = data.get("was_reset", False)
        state.custom_prefix = data.get("custom_prefix", "BATCH")
        state.last_batch_date = data.get("last_batch_date")
        state.restored_without_trigger_baseline = data.get(
            "restored_without_trigger_baseline", False
        )
        state.is_restored = data.get("is_restored", False)
        return state
