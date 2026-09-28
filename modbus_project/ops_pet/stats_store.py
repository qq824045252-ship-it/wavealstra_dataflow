"""SQLite 统计库：事件明细 + 日汇总 + 重启记录（方案乙 365 天）。"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger("ops_pet.stats")

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_name TEXT NOT NULL DEFAULT '',
    event_type TEXT NOT NULL,
    ts REAL NOT NULL,
    level TEXT NOT NULL DEFAULT 'INFO',
    message TEXT NOT NULL DEFAULT '',
    extras_json TEXT NOT NULL DEFAULT '{}',
    source_log TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_events_day_target ON events(day, target_id);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);

CREATE TABLE IF NOT EXISTS daily_stats (
    day TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_name TEXT NOT NULL DEFAULT '',
    heartbeat_count INTEGER NOT NULL DEFAULT 0,
    heartbeat_expected INTEGER NOT NULL DEFAULT 0,
    heartbeat_gaps INTEGER NOT NULL DEFAULT 0,
    max_gap_sec REAL NOT NULL DEFAULT 0,
    online_sec_est REAL NOT NULL DEFAULT 0,
    mem_avg REAL,
    mem_max REAL,
    start_count INTEGER NOT NULL DEFAULT 0,
    stop_count INTEGER NOT NULL DEFAULT 0,
    restart_count INTEGER NOT NULL DEFAULT 0,
    downtime_sec REAL NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    warn_count INTEGER NOT NULL DEFAULT 0,
    last_heartbeat_ts REAL,
    updated_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (day, target_id)
);

CREATE TABLE IF NOT EXISTS restarts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_name TEXT NOT NULL DEFAULT '',
    exit_ts REAL,
    start_ts REAL,
    exit_line TEXT NOT NULL DEFAULT '',
    start_line TEXT NOT NULL DEFAULT '',
    downtime_sec REAL,
    archive_path TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_restarts_day ON restarts(day, target_id);

CREATE TABLE IF NOT EXISTS ingest_cursor (
    key TEXT PRIMARY KEY,
    path TEXT NOT NULL DEFAULT '',
    offset INTEGER NOT NULL DEFAULT 0,
    inode_size INTEGER NOT NULL DEFAULT 0,
    last_ts REAL NOT NULL DEFAULT 0
);
"""


@dataclass
class EventRow:
    day: str
    target_id: str
    target_name: str
    event_type: str
    ts: float
    level: str = "INFO"
    message: str = ""
    extras: dict[str, Any] | None = None
    source_log: str = ""


class StatsStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── cursor ──
    def get_cursor(self, key: str) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT path, offset, inode_size, last_ts FROM ingest_cursor WHERE key=?",
                (key,),
            ).fetchone()
        if not row:
            return {"path": "", "offset": 0, "inode_size": 0, "last_ts": 0.0}
        return {
            "path": row["path"] or "",
            "offset": int(row["offset"] or 0),
            "inode_size": int(row["inode_size"] or 0),
            "last_ts": float(row["last_ts"] or 0),
        }

    def set_cursor(
        self,
        key: str,
        *,
        path: str,
        offset: int,
        inode_size: int,
        last_ts: float = 0.0,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO ingest_cursor(key, path, offset, inode_size, last_ts)
                VALUES(?,?,?,?,?)
                ON CONFLICT(key) DO UPDATE SET
                    path=excluded.path,
                    offset=excluded.offset,
                    inode_size=excluded.inode_size,
                    last_ts=excluded.last_ts
                """,
                (key, path, int(offset), int(inode_size), float(last_ts)),
            )

    # ── events ──
    def insert_events(self, events: list[EventRow]) -> int:
        if not events:
            return 0
        rows = [
            (
                e.day,
                e.target_id,
                e.target_name,
                e.event_type,
                e.ts,
                e.level,
                e.message[:500],
                json.dumps(e.extras or {}, ensure_ascii=False),
                e.source_log,
            )
            for e in events
        ]
        with self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO events(
                    day, target_id, target_name, event_type, ts, level,
                    message, extras_json, source_log
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                rows,
            )
        return len(rows)

    def query_events(
        self,
        *,
        day: str | None = None,
        target_id: str | None = None,
        event_type: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if day:
            clauses.append("day=?")
            args.append(day)
        if target_id:
            clauses.append("target_id=?")
            args.append(target_id)
        if event_type:
            clauses.append("event_type=?")
            args.append(event_type)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"""
            SELECT day, target_id, target_name, event_type, ts, level, message,
                   extras_json, source_log
            FROM events {where}
            ORDER BY ts DESC
            LIMIT ?
        """
        args.append(int(limit))
        with self._conn() as conn:
            rows = conn.execute(sql, args).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            extras: dict[str, Any] = {}
            try:
                extras = json.loads(r["extras_json"] or "{}")
            except Exception:
                pass
            out.append(
                {
                    "day": r["day"],
                    "target_id": r["target_id"],
                    "target_name": r["target_name"],
                    "event_type": r["event_type"],
                    "ts": r["ts"],
                    "level": r["level"],
                    "message": r["message"],
                    "extras": extras,
                    "source_log": r["source_log"],
                }
            )
        return out

    # ── daily_stats ──
    def upsert_daily_delta(
        self,
        *,
        day: str,
        target_id: str,
        target_name: str,
        heartbeat_delta: int = 0,
        gap_delta: int = 0,
        max_gap_sec: float = 0.0,
        mem_samples: list[float] | None = None,
        start_delta: int = 0,
        stop_delta: int = 0,
        restart_delta: int = 0,
        downtime_delta: float = 0.0,
        error_delta: int = 0,
        warn_delta: int = 0,
        last_heartbeat_ts: float | None = None,
        online_sec_add: float = 0.0,
        heartbeat_expected: int | None = None,
    ) -> None:
        now = time.time()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM daily_stats WHERE day=? AND target_id=?",
                (day, target_id),
            ).fetchone()
            if row is None:
                mem_avg = None
                mem_max = None
                if mem_samples:
                    mem_avg = sum(mem_samples) / len(mem_samples)
                    mem_max = max(mem_samples)
                conn.execute(
                    """
                    INSERT INTO daily_stats(
                        day, target_id, target_name, heartbeat_count, heartbeat_expected,
                        heartbeat_gaps, max_gap_sec, online_sec_est, mem_avg, mem_max,
                        start_count, stop_count, restart_count, downtime_sec,
                        error_count, warn_count, last_heartbeat_ts, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        day,
                        target_id,
                        target_name,
                        heartbeat_delta,
                        heartbeat_expected or 0,
                        gap_delta,
                        max_gap_sec,
                        online_sec_add,
                        mem_avg,
                        mem_max,
                        start_delta,
                        stop_delta,
                        restart_delta,
                        downtime_delta,
                        error_delta,
                        warn_delta,
                        last_heartbeat_ts,
                        now,
                    ),
                )
                return

            # merge
            old_hb = int(row["heartbeat_count"] or 0)
            new_hb = old_hb + heartbeat_delta
            mem_avg = row["mem_avg"]
            mem_max = row["mem_max"]
            if mem_samples:
                # 近似：对新样本与旧均值做加权
                if mem_avg is not None and old_hb > 0:
                    total = old_hb + len(mem_samples)
                    mem_avg = (float(mem_avg) * old_hb + sum(mem_samples)) / total
                else:
                    mem_avg = sum(mem_samples) / len(mem_samples)
                sample_max = max(mem_samples)
                mem_max = sample_max if mem_max is None else max(float(mem_max), sample_max)

            new_max_gap = max(float(row["max_gap_sec"] or 0), max_gap_sec)
            new_last = last_heartbeat_ts
            if new_last is None:
                new_last = row["last_heartbeat_ts"]
            elif row["last_heartbeat_ts"] is not None:
                new_last = max(float(row["last_heartbeat_ts"]), new_last)

            expected = (
                heartbeat_expected
                if heartbeat_expected is not None
                else int(row["heartbeat_expected"] or 0)
            )

            conn.execute(
                """
                UPDATE daily_stats SET
                    target_name=?,
                    heartbeat_count=?,
                    heartbeat_expected=?,
                    heartbeat_gaps=heartbeat_gaps+?,
                    max_gap_sec=?,
                    online_sec_est=online_sec_est+?,
                    mem_avg=?,
                    mem_max=?,
                    start_count=start_count+?,
                    stop_count=stop_count+?,
                    restart_count=restart_count+?,
                    downtime_sec=downtime_sec+?,
                    error_count=error_count+?,
                    warn_count=warn_count+?,
                    last_heartbeat_ts=?,
                    updated_at=?
                WHERE day=? AND target_id=?
                """,
                (
                    target_name,
                    new_hb,
                    expected,
                    gap_delta,
                    new_max_gap,
                    online_sec_add,
                    mem_avg,
                    mem_max,
                    start_delta,
                    stop_delta,
                    restart_delta,
                    downtime_delta,
                    error_delta,
                    warn_delta,
                    new_last,
                    now,
                    day,
                    target_id,
                ),
            )

    def set_heartbeat_expected(self, day: str, target_id: str, expected: int) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE daily_stats SET heartbeat_expected=?, updated_at=? WHERE day=? AND target_id=?",
                (int(expected), time.time(), day, target_id),
            )

    def query_daily(
        self,
        *,
        day: str | None = None,
        day_from: str | None = None,
        day_to: str | None = None,
        target_id: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if day:
            clauses.append("day=?")
            args.append(day)
        if day_from:
            clauses.append("day>=?")
            args.append(day_from)
        if day_to:
            clauses.append("day<=?")
            args.append(day_to)
        if target_id:
            clauses.append("target_id=?")
            args.append(target_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM daily_stats {where} ORDER BY day DESC, target_id ASC"
        with self._conn() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def insert_restart(
        self,
        *,
        day: str,
        target_id: str,
        target_name: str,
        exit_ts: float | None,
        start_ts: float | None,
        exit_line: str = "",
        start_line: str = "",
        downtime_sec: float | None = None,
        archive_path: str = "",
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO restarts(
                    day, target_id, target_name, exit_ts, start_ts,
                    exit_line, start_line, downtime_sec, archive_path
                ) VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (
                    day,
                    target_id,
                    target_name,
                    exit_ts,
                    start_ts,
                    (exit_line or "")[:300],
                    (start_line or "")[:300],
                    downtime_sec,
                    archive_path or "",
                ),
            )

    def query_restarts(
        self,
        *,
        day: str | None = None,
        day_from: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if day:
            clauses.append("day=?")
            args.append(day)
        if day_from:
            clauses.append("day>=?")
            args.append(day_from)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM restarts {where} ORDER BY COALESCE(start_ts, exit_ts) DESC LIMIT ?"
        args.append(int(limit))
        with self._conn() as conn:
            rows = conn.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def purge_old(self, retain_event_days: int, retain_daily_days: int, tz_name: str = "Asia/Shanghai") -> None:
        """按保留天数清理（方案乙默认均为 365）。"""
        try:
            from zoneinfo import ZoneInfo

            tz = ZoneInfo(tz_name)
        except Exception:
            tz = None
        now = datetime.now(tz) if tz else datetime.now()
        event_cut = (now - timedelta(days=max(1, retain_event_days))).strftime("%Y-%m-%d")
        daily_cut = (now - timedelta(days=max(1, retain_daily_days))).strftime("%Y-%m-%d")
        with self._conn() as conn:
            conn.execute("DELETE FROM events WHERE day < ?", (event_cut,))
            conn.execute("DELETE FROM daily_stats WHERE day < ?", (daily_cut,))
            conn.execute("DELETE FROM restarts WHERE day < ?", (daily_cut,))
        logger.info("stats purge: events<%s daily<%s", event_cut, daily_cut)
