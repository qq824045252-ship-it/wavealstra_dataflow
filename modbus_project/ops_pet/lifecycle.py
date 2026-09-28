"""业务日志生命周期检测：退出 → 重启 特别归档。

只读业务日志，不改其它软件。发现「先退出/停止，后再次启动」时：
1. 写入 ops_pet/logs/lifecycle_events.jsonl（结构化事件）
2. 把前后文日志片段存到 ops_pet/logs/lifecycle_archives/
3. 返回事件供 UI 通知
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import logs_dir, search_roots
from .log_probe import parse_line_ts, read_tail_text, resolve_log_paths
from .models import LogCheck, TargetConfig

logger = logging.getLogger("ops_pet.lifecycle")

# 退出 / 停止（仅终态关键字，避免「正在停止」刷屏）
DEFAULT_EXIT_PATTERNS = [
    r"数据采集已停止",
    r"用户主动退出应用程序",
    r"应用程序退出",
    r"优雅关闭超时",
    r"数据采集任务已取消",
]

# 启动 / 恢复（终态或明确启动行）
DEFAULT_START_PATTERNS = [
    r"数据采集已启动",
    r"数据采集启动",
    r"程序启动",
    r"【启动检测】={3,}",
    r"服务已启动",
    r"Uvicorn running",
    r"Application startup complete",
]

# 同一退出后多久内的启动算「重启」
RESTART_WINDOW_SEC = 900.0
# 首次扫描只关心最近多久内的事件（避免历史全量归档）
FIRST_SCAN_LOOKBACK_SEC = 3600.0
# 连续退出日志合并窗口（同一停机过程只记一次）
EXIT_COALESCE_SEC = 15.0
# 归档时截取退出前/启动后的日志行数
ARCHIVE_CONTEXT_BEFORE = 15
ARCHIVE_CONTEXT_AFTER = 40


@dataclass
class LifecycleEvent:
    kind: str  # exit | restart | start
    target_id: str
    target_name: str
    source_log: str
    exit_ts: float | None = None
    exit_line: str = ""
    start_ts: float | None = None
    start_line: str = ""
    detected_at: float = 0.0
    archive_path: str = ""
    summary: str = ""
    downtime_sec: float | None = None


@dataclass
class _Cursor:
    path: str = ""
    size: int = 0
    mtime: float = 0.0
    # 已处理过的事件指纹，避免重复归档
    seen_keys: list[str] = field(default_factory=list)
    pending_exit_ts: float | None = None
    pending_exit_line: str = ""
    pending_exit_key: str = ""


def lifecycle_dir() -> Path:
    d = logs_dir() / "lifecycle_archives"
    d.mkdir(parents=True, exist_ok=True)
    return d


def events_path() -> Path:
    return logs_dir() / "lifecycle_events.jsonl"


def cursor_path() -> Path:
    return logs_dir() / "lifecycle_cursor.json"


def _compile(patterns: list[str]) -> list[re.Pattern[str]]:
    out: list[re.Pattern[str]] = []
    for pat in patterns:
        if not pat or not str(pat).strip():
            continue
        try:
            out.append(re.compile(str(pat)))
        except re.error:
            out.append(re.compile(re.escape(str(pat))))
    return out


def _event_key(target_id: str, kind: str, ts: float, line: str) -> str:
    snippet = (line or "")[:80]
    return f"{target_id}|{kind}|{int(ts)}|{hash(snippet) & 0xFFFFFFFF:x}"


def _fmt_ts(ts: float | None) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def _load_cursors() -> dict[str, _Cursor]:
    path = cursor_path()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: dict[str, _Cursor] = {}
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        if not isinstance(v, dict):
            continue
        out[str(k)] = _Cursor(
            path=str(v.get("path") or ""),
            size=int(v.get("size") or 0),
            mtime=float(v.get("mtime") or 0),
            seen_keys=list(v.get("seen_keys") or [])[-200:],
            pending_exit_ts=(
                float(v["pending_exit_ts"])
                if v.get("pending_exit_ts") is not None
                else None
            ),
            pending_exit_line=str(v.get("pending_exit_line") or ""),
            pending_exit_key=str(v.get("pending_exit_key") or ""),
        )
    return out


def _save_cursors(cursors: dict[str, _Cursor]) -> None:
    data = {k: asdict(v) for k, v in cursors.items()}
    path = cursor_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _append_event_jsonl(ev: LifecycleEvent) -> None:
    path = events_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(ev)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _archive_snippet(
    *,
    target_id: str,
    source: Path,
    lines: list[str],
    exit_idx: int | None,
    start_idx: int | None,
    event: LifecycleEvent,
) -> Path:
    """把退出→重启前后文写入独立归档文件。"""
    n = len(lines)
    lo = 0
    hi = n
    if exit_idx is not None:
        lo = max(0, exit_idx - ARCHIVE_CONTEXT_BEFORE)
    if start_idx is not None:
        hi = min(n, start_idx + ARCHIVE_CONTEXT_AFTER + 1)
    elif exit_idx is not None:
        hi = min(n, exit_idx + ARCHIVE_CONTEXT_AFTER + 1)
    snippet = lines[lo:hi]

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    kind = event.kind
    # 同一秒内可能多条：用退出时间戳区分
    uniq = int(event.exit_ts or event.start_ts or event.detected_at or time.time())
    fname = f"{target_id}_{kind}_{stamp}_{uniq}.log"
    out = lifecycle_dir() / fname
    n = 1
    while out.exists():
        out = lifecycle_dir() / f"{target_id}_{kind}_{stamp}_{uniq}_{n}.log"
        n += 1

    header = [
        f"# 运维宠物 · 生命周期归档",
        f"# kind: {event.kind}",
        f"# target: {event.target_name} ({event.target_id})",
        f"# source: {source}",
        f"# detected_at: {_fmt_ts(event.detected_at)}",
        f"# exit: {_fmt_ts(event.exit_ts)} | {event.exit_line}",
        f"# start: {_fmt_ts(event.start_ts)} | {event.start_line}",
        f"# downtime_sec: {event.downtime_sec}",
        f"# summary: {event.summary}",
        "# " + "=" * 60,
        "",
    ]
    out.write_text("\n".join(header + snippet) + "\n", encoding="utf-8")
    return out


class LifecycleMonitor:
    """跨巡检记住游标，检测退出/重启并特别存储。"""

    def __init__(self) -> None:
        self._cursors = _load_cursors()
        self._exit_re = _compile(DEFAULT_EXIT_PATTERNS)
        self._start_re = _compile(DEFAULT_START_PATTERNS)

    def scan_targets(self, targets: list[TargetConfig]) -> list[LifecycleEvent]:
        events: list[LifecycleEvent] = []
        roots = search_roots()
        for t in targets:
            if not t.enabled or t.log is None:
                continue
            try:
                evs = self._scan_one(t, t.log, roots)
                events.extend(evs)
            except Exception:
                logger.exception("生命周期扫描失败: %s", t.id)
        try:
            _save_cursors(self._cursors)
        except Exception:
            logger.warning("保存 lifecycle 游标失败", exc_info=True)
        return events

    def _match_kind(self, line: str) -> str | None:
        for rx in self._exit_re:
            if rx.search(line):
                return "exit"
        for rx in self._start_re:
            if rx.search(line):
                return "start"
        return None

    def _scan_one(
        self,
        target: TargetConfig,
        check: LogCheck,
        roots: list[Path],
    ) -> list[LifecycleEvent]:
        path = resolve_log_paths(check.paths, roots)
        if path is None or not path.is_file():
            return []

        try:
            st = path.stat()
            size = st.st_size
            mtime = st.st_mtime
        except OSError:
            return []

        key = target.id
        cur = self._cursors.get(key) or _Cursor()
        first_seen = not cur.path or cur.path != str(path.resolve())
        rotated = size < cur.size  # 日志轮转

        # 读尾部（足够覆盖重启窗口）
        read_bytes = max(int(check.read_bytes or 131072), 262144)
        try:
            text = read_tail_text(path, read_bytes)
        except OSError as exc:
            logger.debug("读日志失败 %s: %s", path, exc)
            return []

        lines = text.splitlines()
        now = time.time()
        classified: list[tuple[int, float, str, str]] = []  # idx, ts, kind, line
        for i, line in enumerate(lines):
            line = line.rstrip("\n")
            if not line.strip():
                continue
            ts = parse_line_ts(line)
            if ts is None:
                continue
            kind = self._match_kind(line)
            if kind:
                classified.append((i, ts, kind, line[:240]))

        events: list[LifecycleEvent] = []
        seen = set(cur.seen_keys)

        # 首次只看最近 lookback，避免把很久以前的重启全归档
        min_ts = now - FIRST_SCAN_LOOKBACK_SEC if first_seen or rotated else 0.0

        pending_ts = cur.pending_exit_ts
        pending_line = cur.pending_exit_line
        pending_key = cur.pending_exit_key
        pending_idx: int | None = None

        for idx, ts, kind, line in classified:
            if ts < min_ts:
                continue
            if kind == "exit":
                # 同一停机序列内多条「已停止」只保留一条（更新到最新）
                if (
                    pending_ts is not None
                    and ts >= pending_ts
                    and (ts - pending_ts) <= EXIT_COALESCE_SEC
                ):
                    pending_ts = ts
                    pending_line = line
                    pending_idx = idx
                    pending_key = _event_key(target.id, "exit", ts, line)
                    continue

                ek = _event_key(target.id, "exit", ts, line)
                pending_ts = ts
                pending_line = line
                pending_key = ek
                pending_idx = idx
                if ek not in seen:
                    # 单独记录退出（尚未确认重启）；重启配对成功时 UI 会抑制纯 exit 通知
                    ev = LifecycleEvent(
                        kind="exit",
                        target_id=target.id,
                        target_name=target.name,
                        source_log=str(path),
                        exit_ts=ts,
                        exit_line=line,
                        detected_at=now,
                        summary=f"{target.name} 日志出现退出/停止信号",
                    )
                    try:
                        arch = _archive_snippet(
                            target_id=target.id,
                            source=path,
                            lines=lines,
                            exit_idx=idx,
                            start_idx=None,
                            event=ev,
                        )
                        ev.archive_path = str(arch)
                    except Exception:
                        logger.warning("归档退出片段失败", exc_info=True)
                    _append_event_jsonl(ev)
                    seen.add(ek)
                    events.append(ev)
            elif kind == "start":
                sk = _event_key(target.id, "start", ts, line)
                # 若前面有未配对的退出，且在时间窗内 → 重启
                if (
                    pending_ts is not None
                    and ts >= pending_ts
                    and (ts - pending_ts) <= RESTART_WINDOW_SEC
                ):
                    # 用「退出时刻」做指纹，避免同一轮重启因启动行不同而重复
                    rk = _event_key(
                        target.id,
                        "restart",
                        pending_ts,
                        pending_line,
                    )
                    if rk not in seen:
                        downtime = ts - pending_ts
                        ev = LifecycleEvent(
                            kind="restart",
                            target_id=target.id,
                            target_name=target.name,
                            source_log=str(path),
                            exit_ts=pending_ts,
                            exit_line=pending_line,
                            start_ts=ts,
                            start_line=line,
                            detected_at=now,
                            downtime_sec=round(downtime, 1),
                            summary=(
                                f"{target.name} 发生退出并重启"
                                f"（中断约 {downtime:.0f}s）"
                            ),
                        )
                        try:
                            exit_idx = pending_idx
                            if exit_idx is None:
                                for j, t2, k2, _ln2 in classified:
                                    if k2 == "exit" and abs(t2 - pending_ts) < 1:
                                        exit_idx = j
                                        break
                            arch = _archive_snippet(
                                target_id=target.id,
                                source=path,
                                lines=lines,
                                exit_idx=exit_idx,
                                start_idx=idx,
                                event=ev,
                            )
                            ev.archive_path = str(arch)
                        except Exception:
                            logger.warning("归档重启片段失败", exc_info=True)
                        _append_event_jsonl(ev)
                        seen.add(rk)
                        seen.add(sk)
                        events.append(ev)
                    pending_ts = None
                    pending_line = ""
                    pending_key = ""
                    pending_idx = None
                else:
                    # 纯启动不单独告警（正常开机也会有启动日志）
                    pass

        # 更新游标
        cur.path = str(path.resolve())
        cur.size = size
        cur.mtime = mtime
        cur.seen_keys = list(seen)[-200:]
        cur.pending_exit_ts = pending_ts
        cur.pending_exit_line = pending_line
        cur.pending_exit_key = pending_key
        self._cursors[key] = cur
        return events


def open_lifecycle_dir() -> Path:
    return lifecycle_dir()
