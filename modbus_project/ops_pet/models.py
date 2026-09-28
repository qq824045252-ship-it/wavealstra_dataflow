"""配置与探测结果数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class HealthLevel(str, Enum):
    """目标或全局健康等级（数值越大越差）。"""

    UNKNOWN = "unknown"
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"

    @property
    def rank(self) -> int:
        return {
            HealthLevel.OK: 0,
            HealthLevel.UNKNOWN: 1,
            HealthLevel.WARN: 2,
            HealthLevel.FAIL: 3,
        }[self]


class PetMood(str, Enum):
    SLEEPY = "sleepy"
    HAPPY = "happy"
    WORRIED = "worried"
    SICK = "sick"
    DEAD = "dead"


@dataclass
class ProcessCheck:
    names: list[str] = field(default_factory=list)
    # 若配置了 path_contains，进程可执行路径需包含其中任一段（可选）
    path_contains: list[str] = field(default_factory=list)


@dataclass
class HttpCheck:
    urls: list[str] = field(default_factory=list)
    timeout_sec: float = 3.0
    # 期望 HTTP 状态码；空则接受 2xx
    expect_status: list[int] = field(default_factory=list)


@dataclass
class TcpCheck:
    host: str = "127.0.0.1"
    port: int = 0
    timeout_sec: float = 2.0


@dataclass
class LogCheck:
    """只读分析业务日志（不改其它软件）。

    mode:
      - pattern: 必须匹配 alive_regex，且时间在 max_age_sec 内
      - activity: 日志最近有写入/有可解析时间戳即可（可选 alive/dead 正则）
    """

    paths: list[str] = field(default_factory=list)
    alive_regex: list[str] = field(default_factory=list)
    dead_regex: list[str] = field(default_factory=list)
    max_age_sec: float = 180.0
    read_bytes: int = 131072
    mode: str = "pattern"  # pattern | activity
    heartbeat_regex: str = r"\[心跳\]"
    heartbeat_interval_sec: float = 60.0


@dataclass
class StatsConfig:
    """日统计 / 心跳入库配置（方案乙：明细与日汇总均 365 天）。"""

    enabled: bool = True
    db_path: str = "logs/stats.db"
    ingest_interval_sec: float = 30.0
    timezone: str = "Asia/Shanghai"
    retain_event_days: int = 365
    retain_daily_days: int = 365
    default_history_days: int = 30


@dataclass
class TargetConfig:
    id: str
    name: str
    enabled: bool = True
    # critical=True 失败会拉高到 sick/dead；False 最多 worried
    critical: bool = True
    process: ProcessCheck | None = None
    http: HttpCheck | None = None
    tcp: TcpCheck | None = None
    log: LogCheck | None = None
    # 该目标自身探测失败多少次后才记 FAIL（覆盖全局 fail_threshold）
    fail_threshold: int | None = None


@dataclass
class PetConfig:
    poll_interval_sec: float = 15.0
    fail_threshold: int = 2
    recover_threshold: int = 1
    always_on_top: bool = True
    sound: bool = True
    show_on_start: bool = True
    # 详情窗口标题
    window_title: str = "运维宠物"
    stats: StatsConfig = field(default_factory=StatsConfig)
    targets: list[TargetConfig] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class CheckDetail:
    kind: str  # process | http | tcp
    ok: bool
    message: str


@dataclass
class TargetProbeResult:
    target_id: str
    name: str
    critical: bool
    level: HealthLevel
    message: str
    details: list[CheckDetail] = field(default_factory=list)
    checked_at: float = 0.0


@dataclass
class TargetRuntime:
    config: TargetConfig
    consecutive_fail: int = 0
    consecutive_ok: int = 0
    confirmed_level: HealthLevel = HealthLevel.UNKNOWN
    last_raw_level: HealthLevel = HealthLevel.UNKNOWN
    last_message: str = "尚未巡检"
    last_details: list[CheckDetail] = field(default_factory=list)
    last_checked_at: float = 0.0
    last_ok_at: float = 0.0
    # 用于 UI 高亮：本轮 confirmed 是否相对上一轮变差
    just_worsened: bool = False


@dataclass
class Snapshot:
    mood: PetMood
    global_level: HealthLevel
    summary: str
    targets: list[TargetRuntime]
    polled_at: float
    poll_count: int
