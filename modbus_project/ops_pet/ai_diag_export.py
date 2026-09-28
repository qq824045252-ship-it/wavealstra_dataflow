"""组装「给 AI 的诊断包」：结构化摘要，避免整本 raw log。

用途：
  - 复制到剪贴板 / 导出 JSON 文件
  - 人工粘贴给大模型做根因分析
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import logs_dir, resolve_stats_db_path
from .lifecycle import events_path as lifecycle_events_path
from .lifecycle import open_lifecycle_dir
from .log_ingest import business_day
from .models import PetConfig, Snapshot
from .stats_store import StatsStore

AIOPS_EVENT_TYPES = (
    "write_fail",
    "device_offline",
    "device_online",
    "freshness",
    "config_changed",
    "alert_fired",
    "slow_request",
    "http_error",
    "gap",
    "error",
    "warn",
    "stop",
    "start",
    "restart",
)

DIAG_PURPOSE = (
    "本包由运维宠物(ops_pet)自动收集，供 AI 诊断生产链路故障。"
    "优先根据 targets 实时探测、daily_stats、aiops_events、restarts 推理；"
    "不要要求完整 raw 业务日志。输出请给出：最可能根因、证据、建议排查步骤。"
)


def _fmt_ts(ts: float | None) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _http_get_json(url: str, timeout: float = 3.0) -> dict[str, Any]:
    """直连、忽略系统代理（与 probes 一致）。"""
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(url, headers={"User-Agent": "ops-pet-diag/1.0"})
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(4096).decode("utf-8", errors="replace")
            code = getattr(resp, "status", None) or resp.getcode()
            try:
                body = json.loads(raw) if raw.strip().startswith("{") else {"raw": raw[:500]}
            except Exception:
                body = {"raw": raw[:500]}
            return {"ok": 200 <= int(code) < 300, "status": int(code), "body": body}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": int(exc.code), "error": str(exc.reason)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "status": None, "error": f"{type(exc).__name__}: {exc}"}


def _snapshot_targets(snap: Snapshot | None) -> list[dict[str, Any]]:
    if not snap:
        return []
    out: list[dict[str, Any]] = []
    for rt in snap.targets:
        details = [
            {
                "kind": d.kind,
                "ok": d.ok,
                "message": d.message,
            }
            for d in (rt.last_details or [])
        ]
        out.append(
            {
                "id": rt.config.id,
                "name": rt.config.name,
                "enabled": rt.config.enabled,
                "critical": rt.config.critical,
                "confirmed_level": rt.confirmed_level.value,
                "raw_level": rt.last_raw_level.value,
                "message": rt.last_message,
                "checked_at": _fmt_ts(rt.last_checked_at),
                "details": details,
            }
        )
    return out


def _recent_lifecycle_jsonl(limit: int = 20) -> list[dict[str, Any]]:
    path = lifecycle_events_path()
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    rows: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            rows.append({"raw": line[:300]})
    return list(reversed(rows))


def _list_recent_archives(limit: int = 10) -> list[dict[str, Any]]:
    d = open_lifecycle_dir()
    if not d.is_dir():
        return []
    files = sorted(d.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    out: list[dict[str, Any]] = []
    for p in files[:limit]:
        try:
            st = p.stat()
            # 只带文件头几行，避免整文件进上下文
            head = p.read_text(encoding="utf-8", errors="replace").splitlines()[:25]
            out.append(
                {
                    "file": p.name,
                    "path": str(p),
                    "mtime": _fmt_ts(st.st_mtime),
                    "size": st.st_size,
                    "header_lines": head,
                }
            )
        except OSError:
            continue
    return out


def _collect_aiops_events(store: StatsStore, day: str, limit_per_type: int = 30) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for et in AIOPS_EVENT_TYPES:
        try:
            part = store.query_events(day=day, event_type=et, limit=limit_per_type)
        except Exception:
            part = []
        for e in part:
            rows.append(
                {
                    "ts": _fmt_ts(e.get("ts")),
                    "ts_unix": e.get("ts"),
                    "target_id": e.get("target_id"),
                    "target_name": e.get("target_name"),
                    "event_type": e.get("event_type"),
                    "level": e.get("level"),
                    "message": (e.get("message") or "")[:300],
                    "extras": e.get("extras") or {},
                }
            )
    rows.sort(key=lambda r: float(r.get("ts_unix") or 0), reverse=True)
    return rows[:120]


def _hypotheses_hints(pack: dict[str, Any]) -> list[str]:
    """给 AI 的粗线索（规则提示，非最终结论）。"""
    hints: list[str] = []
    for t in pack.get("live_probe", {}).get("targets", []):
        if t.get("confirmed_level") in ("fail", "warn"):
            hints.append(
                f"实时探测异常: {t.get('name')} level={t.get('confirmed_level')} | {t.get('message')}"
            )
    for e in pack.get("aiops_events", [])[:15]:
        et = e.get("event_type")
        if et in ("write_fail", "device_offline", "alert_fired", "config_changed", "gap"):
            hints.append(
                f"AIOPS {et}: {e.get('target_name')} @ {e.get('ts')} | {(e.get('message') or '')[:120]}"
            )
    for r in pack.get("restarts", [])[:5]:
        hints.append(
            f"重启记录: {r.get('target_name')} downtime={r.get('downtime_sec')}s "
            f"exit→start {r.get('exit_ts')}→{r.get('start_ts')}"
        )
    health = pack.get("http_health") or {}
    if health.get("body", {}).get("db_ok") is False:
        hints.append(f"FastAPI /health db_ok=false: {health.get('body', {}).get('db_error')}")
    if not hints:
        hints.append("未发现明显 FAIL/AIOPS 告警线索；可结合日汇总与心跳缺口继续分析。")
    return hints[:25]


def build_ai_diag_pack(
    *,
    config: PetConfig,
    snapshot: Snapshot | None,
    store: StatsStore | None = None,
    day: str | None = None,
    include_http_health: bool = True,
) -> dict[str, Any]:
    """生成诊断包 dict（可 JSON 序列化）。"""
    tz = config.stats.timezone if config.stats else "Asia/Shanghai"
    now = time.time()
    day = day or business_day(now, tz)

    if store is None and config.stats and config.stats.enabled:
        try:
            store = StatsStore(resolve_stats_db_path(config.stats))
        except Exception:
            store = None

    daily = store.query_daily(day=day) if store else []
    restarts = store.query_restarts(day=day, limit=30) if store else []
    # 规范化 restart 时间
    restarts_out = []
    for r in restarts:
        restarts_out.append(
            {
                "day": r.get("day"),
                "target_id": r.get("target_id"),
                "target_name": r.get("target_name"),
                "exit_ts": _fmt_ts(r.get("exit_ts")),
                "start_ts": _fmt_ts(r.get("start_ts")),
                "downtime_sec": r.get("downtime_sec"),
                "exit_line": (r.get("exit_line") or "")[:200],
                "start_line": (r.get("start_line") or "")[:200],
                "archive_path": r.get("archive_path") or "",
            }
        )

    heartbeats = []
    if store:
        for e in store.query_events(day=day, event_type="heartbeat", limit=20):
            heartbeats.append(
                {
                    "ts": _fmt_ts(e.get("ts")),
                    "target": e.get("target_name") or e.get("target_id"),
                    "extras": e.get("extras") or {},
                    "message": (e.get("message") or "")[:160],
                }
            )

    aiops_events = _collect_aiops_events(store, day) if store else []

    http_health: dict[str, Any] = {}
    if include_http_health:
        # 从配置里找 fastapi health URL
        urls = ["http://127.0.0.1:8000/health"]
        for t in config.targets:
            if t.http and t.http.urls:
                urls = list(t.http.urls) + urls
                break
        http_health = _http_get_json(urls[0])

    pack: dict[str, Any] = {
        "schema": "ops_pet.ai_diag_pack.v1",
        "purpose": DIAG_PURPOSE,
        "generated_at": _fmt_ts(now),
        "generated_at_unix": now,
        "day": day,
        "timezone": tz,
        "live_probe": {
            "mood": snapshot.mood.value if snapshot else None,
            "global_level": snapshot.global_level.value if snapshot else None,
            "summary": snapshot.summary if snapshot else None,
            "poll_count": snapshot.poll_count if snapshot else None,
            "polled_at": _fmt_ts(snapshot.polled_at) if snapshot else None,
            "targets": _snapshot_targets(snapshot),
        },
        "daily_stats": daily,
        "recent_heartbeats": heartbeats,
        "aiops_events": aiops_events,
        "restarts": restarts_out,
        "lifecycle_jsonl_tail": _recent_lifecycle_jsonl(15),
        "lifecycle_archives_recent": _list_recent_archives(8),
        "http_health": http_health,
        "config_summary": {
            "window_title": config.window_title,
            "poll_interval_sec": config.poll_interval_sec,
            "stats_enabled": bool(config.stats and config.stats.enabled),
            "stats_db": str(resolve_stats_db_path(config.stats)) if config.stats else None,
            "targets": [
                {
                    "id": t.id,
                    "name": t.name,
                    "enabled": t.enabled,
                    "critical": t.critical,
                    "has_log": t.log is not None,
                    "has_http": t.http is not None,
                    "has_process": t.process is not None,
                    "log_paths": list(t.log.paths) if t.log else [],
                    "http_urls": list(t.http.urls) if t.http else [],
                }
                for t in config.targets
            ],
        },
        "paths": {
            "logs_dir": str(logs_dir()),
            "lifecycle_dir": str(open_lifecycle_dir()),
            "lifecycle_events": str(lifecycle_events_path()),
        },
    }
    pack["rule_hints"] = _hypotheses_hints(pack)
    pack["ai_prompt_suffix"] = (
        "请用中文回答：1) 最可能根因（按可能性排序）2) 每条对应本包中的证据字段 "
        "3) 建议的下一步排查/修复动作 4) 若信息不足，明确还缺哪些观测。"
    )
    return pack


def pack_to_json(pack: dict[str, Any], *, indent: int = 2) -> str:
    return json.dumps(pack, ensure_ascii=False, indent=indent, default=str)


def pack_to_markdown(pack: dict[str, Any]) -> str:
    """紧凑 Markdown，适合直接贴进对话。"""
    lines = [
        "# 运维宠物 · AI 诊断包",
        "",
        f"- 生成时间: {pack.get('generated_at')}",
        f"- 业务日: {pack.get('day')}",
        f"- schema: {pack.get('schema')}",
        "",
        "## 任务",
        pack.get("purpose") or "",
        "",
        pack.get("ai_prompt_suffix") or "",
        "",
        "## 实时探测",
        f"- mood: {pack.get('live_probe', {}).get('mood')} / "
        f"{pack.get('live_probe', {}).get('global_level')}",
        f"- summary: {pack.get('live_probe', {}).get('summary')}",
        "",
    ]
    for t in pack.get("live_probe", {}).get("targets", []):
        lines.append(
            f"- **{t.get('name')}** `{t.get('confirmed_level')}` critical={t.get('critical')}: "
            f"{t.get('message')}"
        )
    lines += ["", "## 规则线索 (rule_hints)", ""]
    for h in pack.get("rule_hints") or []:
        lines.append(f"- {h}")
    lines += ["", "## 日汇总 daily_stats", ""]
    for s in pack.get("daily_stats") or []:
        lines.append(
            f"- {s.get('target_name')}: hb={s.get('heartbeat_count')}/{s.get('heartbeat_expected')} "
            f"gap={s.get('heartbeat_gaps')} err={s.get('error_count')} warn={s.get('warn_count')} "
            f"restart={s.get('restart_count')} last_hb={_fmt_ts(s.get('last_heartbeat_ts'))}"
        )
    lines += ["", "## 最近 AIOPS / 异常事件 (截断)", ""]
    for e in (pack.get("aiops_events") or [])[:40]:
        lines.append(
            f"- [{e.get('ts')}] {e.get('event_type')} / {e.get('target_name')}: "
            f"{(e.get('message') or '')[:160]}"
        )
    lines += ["", "## 重启记录", ""]
    for r in pack.get("restarts") or []:
        lines.append(
            f"- {r.get('target_name')}: {r.get('exit_ts')} → {r.get('start_ts')} "
            f"({r.get('downtime_sec')}s) archive={Path(r.get('archive_path') or '').name}"
        )
    lines += ["", "## HTTP /health", ""]
    lines.append("```json")
    lines.append(json.dumps(pack.get("http_health") or {}, ensure_ascii=False, indent=2)[:1500])
    lines.append("```")
    lines += ["", "---", "", "完整 JSON 字段见导出的 .json 文件（含 archives 头、配置摘要等）。", ""]
    return "\n".join(lines)


def export_diag_files(
    pack: dict[str, Any],
    *,
    out_dir: Path | None = None,
) -> tuple[Path, Path]:
    """写入 json + md，返回路径。"""
    out_dir = out_dir or (logs_dir() / "diag_exports")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    day = pack.get("day") or "day"
    json_path = out_dir / f"ai_diag_{day}_{stamp}.json"
    md_path = out_dir / f"ai_diag_{day}_{stamp}.md"
    json_path.write_text(pack_to_json(pack), encoding="utf-8")
    md_path.write_text(pack_to_markdown(pack), encoding="utf-8")
    return json_path, md_path
