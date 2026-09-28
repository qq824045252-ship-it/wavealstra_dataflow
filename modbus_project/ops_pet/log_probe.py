"""只读分析业务日志：心跳行 / 最近活跃时间。不修改其它软件。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .models import CheckDetail, LogCheck

# FastAPI: 2026-07-30 12:38:16,429 - INFO - ...
# ModbusTool: 2026-08-03 10:57:00 [INFO] ...
_TS_RE = re.compile(
    r"(?P<ts>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})(?:[,\.]\d+)?"
)


@dataclass
class _Hit:
    ts: float
    line: str
    kind: str  # alive | dead | any


def read_tail_text(path: Path, max_bytes: int) -> str:
    max_bytes = max(4096, int(max_bytes))
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - max_bytes))
        raw = f.read()
    return raw.decode("utf-8", errors="replace")


def parse_line_ts(line: str) -> float | None:
    m = _TS_RE.search(line)
    if not m:
        return None
    raw = m.group("ts").replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).timestamp()
        except ValueError:
            continue
    return None


def _newest_log_in_dir(directory: Path) -> Path | None:
    """目录内按修改时间取最新 .log（含 logs 子目录）。"""
    try:
        if not directory.is_dir():
            return None
        files: list[Path] = list(directory.glob("*.log"))
        sub = directory / "logs"
        if sub.is_dir():
            files.extend(sub.glob("*.log"))
        files = [f for f in files if f.is_file()]
        if not files:
            return None
        files.sort(key=lambda x: x.stat().st_mtime, reverse=True)
        return files[0].resolve()
    except OSError:
        return None


def resolve_log_paths(candidates: list[str], search_roots: list[Path]) -> Path | None:
    """按候选路径 + 搜索根目录解析第一个存在的日志文件。

    候选可为文件路径或目录路径（目录时取其中最新 .log）。
    """
    for raw in candidates:
        p = Path(raw)
        tried: list[Path] = []
        if p.is_absolute():
            tried.append(p)
        else:
            tried.append(Path.cwd() / p)
            for root in search_roots:
                tried.append(root / p)
                tried.append(root / Path(raw).name)
        for t in tried:
            try:
                if t.is_file():
                    return t.resolve()
                if t.is_dir():
                    found = _newest_log_in_dir(t)
                    if found is not None:
                        return found
            except OSError:
                continue
    return None


def _compile_list(patterns: list[str]) -> list[re.Pattern[str]]:
    out: list[re.Pattern[str]] = []
    for pat in patterns:
        if not pat or not str(pat).strip():
            continue
        try:
            out.append(re.compile(str(pat)))
        except re.error:
            out.append(re.compile(re.escape(str(pat))))
    return out


def _scan_hits(
    text: str,
    alive_res: list[re.Pattern[str]],
    dead_res: list[re.Pattern[str]],
) -> tuple[list[_Hit], list[_Hit], list[_Hit]]:
    alive_hits: list[_Hit] = []
    dead_hits: list[_Hit] = []
    any_hits: list[_Hit] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        ts = parse_line_ts(line)
        if ts is None:
            continue
        any_hits.append(_Hit(ts=ts, line=line[:200], kind="any"))
        for rx in alive_res:
            if rx.search(line):
                alive_hits.append(_Hit(ts=ts, line=line[:200], kind="alive"))
                break
        for rx in dead_res:
            if rx.search(line):
                dead_hits.append(_Hit(ts=ts, line=line[:200], kind="dead"))
                break
    return alive_hits, dead_hits, any_hits


def probe_log(check: LogCheck, search_roots: list[Path] | None = None) -> CheckDetail:
    """根据日志判断软件是否仍在运行。"""
    if not check.paths:
        return CheckDetail(kind="log", ok=True, message="未配置日志路径（跳过）")

    roots = search_roots or [Path.cwd()]
    path = resolve_log_paths(check.paths, roots)
    if path is None:
        return CheckDetail(
            kind="log",
            ok=False,
            message="未运行（找不到日志: " + " | ".join(check.paths[:3]) + "）",
        )

    try:
        text = read_tail_text(path, check.read_bytes)
    except OSError as exc:
        return CheckDetail(kind="log", ok=False, message=f"未运行（读日志失败: {exc}）")

    if not text.strip():
        return CheckDetail(kind="log", ok=False, message=f"未运行（日志为空: {path.name}）")

    alive_res = _compile_list(check.alive_regex)
    dead_res = _compile_list(check.dead_regex)
    alive_hits, dead_hits, any_hits = _scan_hits(text, alive_res, dead_res)

    now = time.time()
    max_age = max(30.0, float(check.max_age_sec))
    mode = (check.mode or "pattern").lower().strip()

    last_alive = max(alive_hits, key=lambda h: h.ts) if alive_hits else None
    last_dead = max(dead_hits, key=lambda h: h.ts) if dead_hits else None
    last_any = max(any_hits, key=lambda h: h.ts) if any_hits else None

    # 若明确看到退出类日志且比存活证据更新 → 判死
    if last_dead and (not last_alive or last_dead.ts >= last_alive.ts):
        if not last_any or last_dead.ts >= (last_any.ts - 1):
            age = now - last_dead.ts
            # 退出日志很久以前且之后还有新日志，不算当前已退出
            if last_any and last_any.ts > last_dead.ts + 1:
                pass
            else:
                return CheckDetail(
                    kind="log",
                    ok=False,
                    message=(
                        f"未运行（日志退出信号 {age:.0f}s 前 @ {path.name}: "
                        f"{last_dead.line[:80]}）"
                    ),
                )

    if mode == "activity":
        # 任意最近日志行 = 进程仍在写日志
        ref = last_alive or last_any
        if ref is None:
            # 无时间戳时退回文件 mtime
            try:
                mtime = path.stat().st_mtime
            except OSError as exc:
                return CheckDetail(kind="log", ok=False, message=f"未运行（{exc}）")
            age = now - mtime
            if age <= max_age:
                return CheckDetail(
                    kind="log",
                    ok=True,
                    message=f"运行中（日志文件 {age:.0f}s 前有更新: {path.name}）",
                )
            return CheckDetail(
                kind="log",
                ok=False,
                message=f"未运行（日志 {age:.0f}s 未更新, 阈值 {max_age:.0f}s: {path.name}）",
            )
        age = now - ref.ts
        if age <= max_age:
            hint = "心跳/活跃" if last_alive and ref is last_alive else "最近日志"
            return CheckDetail(
                kind="log",
                ok=True,
                message=f"运行中（{hint} {age:.0f}s 前 @ {path.name}）",
            )
        return CheckDetail(
            kind="log",
            ok=False,
            message=f"未运行（最近日志 {age:.0f}s 前, 阈值 {max_age:.0f}s @ {path.name}）",
        )

    # pattern 模式：必须有 alive 匹配
    if last_alive is None:
        # 回退：若配置了 alive 但没有命中，activity 式 mtime 仍可给一点信息
        if last_any:
            age = now - last_any.ts
            return CheckDetail(
                kind="log",
                ok=False,
                message=(
                    f"未运行（未见心跳/存活关键字；最近日志 {age:.0f}s 前 @ {path.name}）"
                ),
            )
        return CheckDetail(
            kind="log",
            ok=False,
            message=f"未运行（日志中无存活关键字 @ {path.name}）",
        )

    if last_dead and last_dead.ts > last_alive.ts:
        age = now - last_dead.ts
        return CheckDetail(
            kind="log",
            ok=False,
            message=f"未运行（退出信号新于心跳, {age:.0f}s 前 @ {path.name}）",
        )

    age = now - last_alive.ts
    if age <= max_age:
        return CheckDetail(
            kind="log",
            ok=True,
            message=f"运行中（心跳 {age:.0f}s 前 @ {path.name}: {last_alive.line[:60]}）",
        )
    return CheckDetail(
        kind="log",
        ok=False,
        message=(
            f"未运行（心跳已过期 {age:.0f}s, 阈值 {max_age:.0f}s @ {path.name}）"
        ),
    )
