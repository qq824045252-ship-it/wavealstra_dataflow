"""业务日志增量采集：分类 → 入库 → 更新日汇总。"""

from __future__ import annotations

import ast
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import resolve_stats_db_path, search_roots
from .log_probe import parse_line_ts, resolve_log_paths
from .models import PetConfig, TargetConfig
from .stats_store import EventRow, StatsStore

logger = logging.getLogger("ops_pet.ingest")

_LEVEL_RE = re.compile(r"\b(ERROR|WARNING|WARN|INFO|DEBUG|CRITICAL)\b", re.I)
_HB_PAYLOAD_RE = re.compile(r"\[心跳\][^\-{]*-\s*(.+)$")
_AIOPS_RE = re.compile(r"\[AIOPS\]\s*(\w+)\s*-\s*(.+)$")
# AI 运维结构化事件类型 → stats 事件名
_AIOPS_TYPES = frozenset(
    {
        "device_offline",
        "device_online",
        "write_fail",
        "freshness",
        "config_changed",
        "alert_fired",
        "slow_request",
        "http_error",
    }
)
_START_RES = [
    re.compile(p)
    for p in (
        r"数据采集已启动",
        r"数据采集启动",
        r"程序启动",
        r"【启动检测】={3,}",
        r"服务已启动",
        r"Uvicorn running",
        r"Application startup complete",
    )
]
_STOP_RES = [
    re.compile(p)
    for p in (
        r"数据采集已停止",
        r"用户主动退出应用程序",
        r"应用程序退出",
        r"优雅关闭超时",
        r"数据采集任务已取消",
    )
]


def business_day(ts: float, tz_name: str = "Asia/Shanghai") -> str:
    try:
        from zoneinfo import ZoneInfo

        return datetime.fromtimestamp(ts, ZoneInfo(tz_name)).strftime("%Y-%m-%d")
    except Exception:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def _compile(pat: str) -> re.Pattern[str]:
    try:
        return re.compile(pat)
    except re.error:
        return re.compile(re.escape(pat))


def _parse_payload_dict(raw: str) -> dict[str, Any]:
    raw = (raw or "").strip()
    if not raw:
        return {}
    try:
        if raw.startswith("{") and "'" in raw and '"' not in raw[:20]:
            val = ast.literal_eval(raw)
            return dict(val) if isinstance(val, dict) else {}
        if raw.startswith("{"):
            return dict(json.loads(raw))
    except Exception:
        pass
    return {}


def parse_heartbeat_extras(line: str) -> dict[str, Any]:
    """从心跳行解析 dict / JSON 字段。"""
    m = _HB_PAYLOAD_RE.search(line)
    raw = (m.group(1) if m else "").strip()
    if not raw:
        brace = line.find("{")
        if brace >= 0:
            raw = line[brace:].strip()
    extras = _parse_payload_dict(raw)
    if extras:
        return extras
    # 宽松：memory_mb / pid / lag_sec
    extras = {}
    mm = re.search(r"memory_mb['\"]?\s*[:=]\s*([0-9.]+)", line)
    if mm:
        try:
            extras["memory_mb"] = float(mm.group(1))
        except ValueError:
            pass
    pm = re.search(r"(?:fastapi_)?pid['\"]?\s*[:=]\s*(\d+)", line, re.I)
    if pm:
        extras["pid"] = int(pm.group(1))
    sm = re.search(r"status['\"]?\s*[:=]\s*['\"]?([^,'\"}\s]+)", line, re.I)
    if sm:
        extras["status"] = sm.group(1)
    lg = re.search(r"lag_sec['\"]?\s*[:=]\s*([0-9.]+)", line)
    if lg:
        try:
            extras["lag_sec"] = float(lg.group(1))
        except ValueError:
            pass
    return extras


def classify_line(
    line: str,
    *,
    heartbeat_re: re.Pattern[str],
) -> tuple[str, str, dict[str, Any]]:
    """返回 (event_type, level, extras)。"""
    level_m = _LEVEL_RE.search(line)
    level = (level_m.group(1).upper() if level_m else "INFO")
    if level == "WARN":
        level = "WARNING"

    # 优先 AIOPS 结构化行
    am = _AIOPS_RE.search(line)
    if am:
        et = am.group(1).strip()
        extras = _parse_payload_dict(am.group(2).strip())
        if et in _AIOPS_TYPES:
            if et in ("write_fail", "device_offline", "http_error") and level == "INFO":
                level = "ERROR" if et == "write_fail" else "WARNING"
            if et == "alert_fired" and level == "INFO":
                level = "WARNING"
            return et, level, extras
        return "aiops", level, {"aiops_type": et, **extras}

    if heartbeat_re.search(line):
        return "heartbeat", level, parse_heartbeat_extras(line)

    for rx in _STOP_RES:
        if rx.search(line):
            return "stop", level, {}
    for rx in _START_RES:
        if rx.search(line):
            return "start", level, {}

    if level == "ERROR" or level == "CRITICAL" or "【错误】" in line:
        return "error", "ERROR" if level == "INFO" else level, {}
    if level == "WARNING" or "【警告】" in line:
        return "warn", "WARNING", {}

    # 采集活动关键字
    if any(k in line for k in ("写入", "采样", "连接池", "批号", "采集周期")):
        return "activity", level, {}

    return "other", level, {}


@dataclass
class _TargetIngestState:
    last_hb_ts: float = 0.0


class LogIngestor:
    """对各 target 的 log 做增量读取并写入 StatsStore。"""

    def __init__(self, store: StatsStore, tz_name: str = "Asia/Shanghai"):
        self.store = store
        self.tz_name = tz_name
        self._hb_state: dict[str, _TargetIngestState] = {}
        self._last_purge = 0.0

    def ingest_all(self, config: PetConfig) -> dict[str, int]:
        """返回各 target 新事件数。"""
        counts: dict[str, int] = {}
        roots = search_roots()
        for t in config.targets:
            if not t.enabled or t.log is None:
                continue
            try:
                n = self._ingest_target(t, roots)
                counts[t.id] = n
            except Exception:
                logger.exception("ingest 失败: %s", t.id)
                counts[t.id] = 0
        # 期望心跳刷新 + 定期清理
        self._refresh_expected(config)
        if time.time() - self._last_purge > 3600:
            try:
                self.store.purge_old(
                    config.stats.retain_event_days,
                    config.stats.retain_daily_days,
                    self.tz_name,
                )
            except Exception:
                logger.warning("purge 失败", exc_info=True)
            self._last_purge = time.time()
        return counts

    def _ingest_target(self, target: TargetConfig, roots: list[Path]) -> int:
        assert target.log is not None
        path = resolve_log_paths(target.log.paths, roots)
        if path is None or not path.is_file():
            return 0

        key = f"log:{target.id}"
        cur = self.store.get_cursor(key)
        try:
            size = path.stat().st_size
        except OSError:
            return 0

        offset = int(cur["offset"] or 0)
        # 轮转或换文件
        if cur["path"] and cur["path"] != str(path.resolve()):
            offset = 0
        if size < offset:
            offset = 0

        # 首次：从尾部最多读 512KB，避免全量历史灌库
        first = offset == 0 and not cur["path"]
        if first:
            offset = max(0, size - 512 * 1024)

        try:
            with path.open("rb") as f:
                f.seek(offset)
                chunk = f.read()
                new_offset = f.tell()
        except OSError as exc:
            logger.debug("读日志失败 %s: %s", path, exc)
            return 0

        if not chunk:
            self.store.set_cursor(
                key, path=str(path.resolve()), offset=new_offset, inode_size=size
            )
            return 0

        text = chunk.decode("utf-8", errors="replace")
        # 若从文件中间开始，丢弃第一行半截
        if offset > 0 and not text.startswith("\n") and "\n" in text:
            text = text.split("\n", 1)[1]

        hb_re = _compile(target.log.heartbeat_regex or r"\[心跳\]")
        interval = max(10.0, float(target.log.heartbeat_interval_sec or 60))
        st = self._hb_state.setdefault(target.id, _TargetIngestState())
        if st.last_hb_ts <= 0 and cur.get("last_ts"):
            st.last_hb_ts = float(cur["last_ts"])

        events: list[EventRow] = []
        mem_by_day: dict[str, list[float]] = {}
        delta: dict[str, dict[str, Any]] = {}

        def dget(day: str) -> dict[str, Any]:
            if day not in delta:
                delta[day] = {
                    "hb": 0,
                    "gap": 0,
                    "max_gap": 0.0,
                    "start": 0,
                    "stop": 0,
                    "error": 0,
                    "warn": 0,
                    "online": 0.0,
                    "last_hb": None,
                }
            return delta[day]

        last_ts_seen = float(cur.get("last_ts") or 0)
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            ts = parse_line_ts(line)
            if ts is None:
                continue
            # 首次灌入时跳过过旧（>2 天）
            if first and ts < time.time() - 2 * 86400:
                continue
            etype, level, extras = classify_line(line, heartbeat_re=hb_re)
            if etype == "other":
                continue

            day = business_day(ts, self.tz_name)
            msg = line[:240]
            events.append(
                EventRow(
                    day=day,
                    target_id=target.id,
                    target_name=target.name,
                    event_type=etype,
                    ts=ts,
                    level=level,
                    message=msg,
                    extras=extras,
                    source_log=str(path),
                )
            )
            d = dget(day)
            if etype == "heartbeat":
                d["hb"] += 1
                d["last_hb"] = ts if d["last_hb"] is None else max(d["last_hb"], ts)
                d["online"] += interval  # 粗估：每次心跳覆盖一个间隔
                if st.last_hb_ts > 0 and ts > st.last_hb_ts:
                    gap = ts - st.last_hb_ts
                    if gap > interval * 1.5:
                        d["gap"] += 1
                        d["max_gap"] = max(d["max_gap"], gap)
                        events.append(
                            EventRow(
                                day=day,
                                target_id=target.id,
                                target_name=target.name,
                                event_type="gap",
                                ts=ts,
                                level="WARNING",
                                message=f"心跳缺口 {gap:.0f}s（期望 {interval:.0f}s）",
                                extras={"gap_sec": gap, "expected_sec": interval},
                                source_log=str(path),
                            )
                        )
                st.last_hb_ts = ts
                last_ts_seen = max(last_ts_seen, ts)
                mem = extras.get("memory_mb")
                if isinstance(mem, (int, float)):
                    mem_by_day.setdefault(day, []).append(float(mem))
            elif etype == "start":
                d["start"] += 1
            elif etype == "stop":
                d["stop"] += 1
            elif etype == "error" or etype == "write_fail":
                d["error"] += 1
            elif etype in ("warn", "device_offline", "alert_fired", "slow_request", "http_error"):
                d["warn"] += 1
            elif etype == "device_online":
                pass
            elif etype == "freshness":
                # 新鲜度进明细；lag 过大也计 warn 侧
                lag = extras.get("lag_sec")
                try:
                    if lag is not None and float(lag) > 120:
                        d["warn"] += 1
                except (TypeError, ValueError):
                    pass
            elif etype == "config_changed":
                if extras.get("ok") is False:
                    d["error"] += 1

        if events:
            self.store.insert_events(events)
        for day, d in delta.items():
            self.store.upsert_daily_delta(
                day=day,
                target_id=target.id,
                target_name=target.name,
                heartbeat_delta=d["hb"],
                gap_delta=d["gap"],
                max_gap_sec=d["max_gap"],
                mem_samples=mem_by_day.get(day),
                start_delta=d["start"],
                stop_delta=d["stop"],
                error_delta=d["error"],
                warn_delta=d["warn"],
                last_heartbeat_ts=d["last_hb"],
                online_sec_add=d["online"],
            )

        self.store.set_cursor(
            key,
            path=str(path.resolve()),
            offset=new_offset,
            inode_size=size,
            last_ts=st.last_hb_ts or last_ts_seen,
        )
        return len(events)

    def _refresh_expected(self, config: PetConfig) -> None:
        """按当日已过秒数 / 间隔估算期望心跳数。"""
        now = time.time()
        day = business_day(now, self.tz_name)
        # 当日 0 点
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(self.tz_name)
            start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
            elapsed = max(0.0, now - start.timestamp())
        except Exception:
            elapsed = now % 86400

        for t in config.targets:
            if not t.enabled or t.log is None:
                continue
            interval = max(10.0, float(t.log.heartbeat_interval_sec or 60))
            expected = int(elapsed // interval)
            try:
                self.store.set_heartbeat_expected(day, t.id, expected)
            except Exception:
                pass


def create_ingestor(config: PetConfig) -> LogIngestor | None:
    if not config.stats.enabled:
        return None
    db = resolve_stats_db_path(config.stats)
    store = StatsStore(db)
    return LogIngestor(store, tz_name=config.stats.timezone)
