"""外部探测：进程 / HTTP / TCP。不依赖业务代码。"""

from __future__ import annotations

import logging
import socket
import time
import urllib.error
import urllib.request
from typing import Iterable

from pathlib import Path

from .config import search_roots
from .log_probe import probe_log
from .models import (
    CheckDetail,
    HealthLevel,
    HttpCheck,
    ProcessCheck,
    TargetConfig,
    TargetProbeResult,
    TcpCheck,
)

logger = logging.getLogger("ops_pet.probes")

try:
    import psutil

    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False
    psutil = None  # type: ignore


def _norm_name(name: str) -> str:
    return name.strip().lower()


_PYTHON_NAMES = frozenset({"python.exe", "pythonw.exe", "python", "python3"})


def probe_process(check: ProcessCheck) -> CheckDetail:
    """判断软件进程是否在跑。

    规则：
    - 打包 exe（如 ModbusTool.exe）：进程名命中即算运行中
    - python / pythonw：必须 path_contains 命中命令行/路径，避免误报其它 Python
    """
    if not PSUTIL_AVAILABLE:
        return CheckDetail(
            kind="process",
            ok=False,
            message="未运行（psutil 未安装，无法探测）",
        )

    want_names = {_norm_name(n) for n in check.names if n}
    path_keys = [p.lower() for p in check.path_contains if p]
    packed_names = {n for n in want_names if n not in _PYTHON_NAMES}

    if not want_names and not path_keys:
        return CheckDetail(kind="process", ok=True, message="未配置进程条件（跳过）")

    matches: list[str] = []
    try:
        for proc in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
            try:
                info = proc.info
                pname = _norm_name(info.get("name") or "")
                exe = (info.get("exe") or "") or ""
                cmdline = " ".join(info.get("cmdline") or [])
                hay = f"{exe} {cmdline}".lower()

                hit = False
                # 打包产物：进程名直接匹配即可
                if pname in packed_names:
                    hit = True
                # 开发态 python：必须路径/命令行关键字
                elif pname in _PYTHON_NAMES and pname in want_names:
                    if path_keys and any(k in hay for k in path_keys):
                        hit = True
                # 仅配置了 path 关键字
                elif not packed_names and not (want_names - _PYTHON_NAMES):
                    if path_keys and any(k in hay for k in path_keys):
                        hit = True

                if hit:
                    matches.append(f"{info.get('name')}(pid={info.get('pid')})")
                    if len(matches) >= 3:
                        break
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
    except Exception as exc:  # noqa: BLE001
        return CheckDetail(kind="process", ok=False, message=f"未运行（进程枚举失败: {exc}）")

    if matches:
        return CheckDetail(
            kind="process",
            ok=True,
            message="运行中: " + ", ".join(matches),
        )
    expect = " / ".join(sorted(packed_names)) if packed_names else "配置的进程"
    return CheckDetail(
        kind="process",
        ok=False,
        message=f"未运行（未找到 {expect}）",
    )


def _http_opener() -> urllib.request.OpenerDirector:
    """本机运维探测：强制直连，忽略 HTTP_PROXY/HTTPS_PROXY。

    现场常开 Clash/系统代理时，urllib 默认把 127.0.0.1 也走代理，
    代理对未配置的本地端口返回 502，造成「服务明明在跑却判死」。
    """
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def probe_http(check: HttpCheck) -> CheckDetail:
    """HTTP 存活：用于 FastAPI 等「服务是否在跑」。"""
    if not check.urls:
        return CheckDetail(kind="http", ok=True, message="未配置 URL（跳过）")

    opener = _http_opener()
    errors: list[str] = []
    for url in check.urls:
        try:
            req = urllib.request.Request(
                url,
                method="GET",
                headers={"User-Agent": "ops-pet/0.1"},
            )
            with opener.open(req, timeout=check.timeout_sec) as resp:
                code = getattr(resp, "status", None) or resp.getcode()
                try:
                    resp.read(64)
                except Exception:
                    pass
                if check.expect_status:
                    ok = int(code) in check.expect_status
                else:
                    ok = 200 <= int(code) < 300
                if ok:
                    return CheckDetail(
                        kind="http",
                        ok=True,
                        message=f"运行中（{url} → {code}）",
                    )
                errors.append(f"{url} → HTTP {code}")
        except urllib.error.HTTPError as exc:
            if check.expect_status and exc.code in check.expect_status:
                return CheckDetail(
                    kind="http",
                    ok=True,
                    message=f"运行中（{url} → {exc.code}）",
                )
            errors.append(f"{url} → HTTP {exc.code}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{type(exc).__name__}")

    return CheckDetail(
        kind="http",
        ok=False,
        message="未运行（" + ("; ".join(errors) if errors else "HTTP 无响应") + "）",
    )


def probe_tcp(check: TcpCheck) -> CheckDetail:
    if check.port <= 0:
        return CheckDetail(kind="tcp", ok=True, message="未配置端口（跳过）")
    try:
        with socket.create_connection((check.host, check.port), timeout=check.timeout_sec):
            return CheckDetail(
                kind="tcp",
                ok=True,
                message=f"{check.host}:{check.port} 可连接",
            )
    except Exception as exc:  # noqa: BLE001
        return CheckDetail(
            kind="tcp",
            ok=False,
            message=f"{check.host}:{check.port} 失败: {exc}",
        )


def _is_hard_log_fail(detail: CheckDetail) -> bool:
    """日志硬失败：明确退出/停止关键字；过期/找不到日志属于软失败。"""
    if detail.kind != "log" or detail.ok:
        return False
    msg = detail.message or ""
    hard_markers = (
        "退出信号",
        "退出关键字",
        "退出类",
        "用户主动退出",
        "应用程序退出",
        "数据采集已停止",
        "数据采集任务已取消",
    )
    return any(m in msg for m in hard_markers)


def _combine_level(details: Iterable[CheckDetail], has_any_check: bool) -> tuple[HealthLevel, str]:
    """运行态合成（是否在跑）。

    规则：
    - 进程 / HTTP / TCP 为结构证据；日志「退出信号」为硬失败
    - 结构证据全过、仅日志过期/找不到 → 仍算运行中（采集稳态可能长时间不写日志）
    - 结构证据部分过 → WARN
    - 结构证据全挂且无存活日志 → FAIL
    - 仅配置了日志时：按日志结果
    """
    details = list(details)
    if not has_any_check:
        return HealthLevel.WARN, "未配置任何探测项"
    if not details:
        return HealthLevel.UNKNOWN, "无探测结果"

    fails = [d for d in details if not d.ok]
    oks = [d for d in details if d.ok]

    if not fails:
        return HealthLevel.OK, "；".join(d.message for d in oks) or "运行中"

    structural_kinds = {"process", "http", "tcp"}
    structural = [d for d in details if d.kind in structural_kinds]
    logs = [d for d in details if d.kind == "log"]
    struct_ok = [d for d in structural if d.ok]
    struct_fail = [d for d in structural if not d.ok]
    log_ok = [d for d in logs if d.ok]
    log_fail = [d for d in logs if not d.ok]
    hard_log = [d for d in log_fail if _is_hard_log_fail(d)]
    soft_log = [d for d in log_fail if not _is_hard_log_fail(d)]

    # 明确退出日志 → 硬失败（即使进程尚未立刻消失）
    if hard_log:
        extra = ""
        if struct_ok:
            extra = "（其它探测: " + "；".join(d.message for d in struct_ok) + "）"
        return HealthLevel.FAIL, "；".join(d.message for d in hard_log) + extra

    # 仅有日志探测
    if not structural:
        if log_ok and not log_fail:
            return HealthLevel.OK, "；".join(d.message for d in log_ok)
        if log_ok and log_fail:
            return (
                HealthLevel.WARN,
                "；".join(d.message for d in log_fail)
                + "（其它探测: "
                + "；".join(d.message for d in log_ok)
                + "）",
            )
        return HealthLevel.FAIL, "；".join(d.message for d in fails)

    # 结构证据全过：日志软失败不判死
    if struct_ok and not struct_fail:
        msg = "；".join(d.message for d in struct_ok)
        if soft_log:
            msg += "；日志辅证: " + "；".join(d.message for d in soft_log)
        if log_ok:
            msg += "；" + "；".join(d.message for d in log_ok)
        return HealthLevel.OK, msg

    # 结构证据部分过
    if struct_ok and struct_fail:
        msg = (
            "；".join(d.message for d in struct_fail)
            + "（其它探测: "
            + "；".join(d.message for d in struct_ok)
            + "）"
        )
        if soft_log:
            msg += "；" + "；".join(d.message for d in soft_log)
        return HealthLevel.WARN, msg

    # 结构证据全挂：若日志仍显示活跃 → WARN（路径关键字/打包名可能漏匹配）
    if log_ok:
        return (
            HealthLevel.WARN,
            "；".join(d.message for d in struct_fail)
            + "（日志显示仍在运行: "
            + "；".join(d.message for d in log_ok)
            + "）",
        )

    return HealthLevel.FAIL, "；".join(d.message for d in fails)


def probe_target(target: TargetConfig) -> TargetProbeResult:
    now = time.time()
    if not target.enabled:
        return TargetProbeResult(
            target_id=target.id,
            name=target.name,
            critical=target.critical,
            level=HealthLevel.OK,
            message="已禁用（跳过）",
            details=[],
            checked_at=now,
        )

    details: list[CheckDetail] = []
    has_any = False
    roots = search_roots()

    # 有日志配置时：日志为主证据（零改业务）；进程/HTTP 作辅证
    if target.log is not None:
        has_any = True
        details.append(probe_log(target.log, search_roots=roots))
    if target.process is not None:
        has_any = True
        details.append(probe_process(target.process))
    if target.http is not None:
        has_any = True
        details.append(probe_http(target.http))
    if target.tcp is not None:
        has_any = True
        details.append(probe_tcp(target.tcp))

    level, message = _combine_level(details, has_any)
    return TargetProbeResult(
        target_id=target.id,
        name=target.name,
        critical=target.critical,
        level=level,
        message=message,
        details=details,
        checked_at=now,
    )
