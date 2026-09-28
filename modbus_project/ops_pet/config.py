"""加载 / 校验 pet_config.json。"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from .models import (
    HttpCheck,
    LogCheck,
    PetConfig,
    ProcessCheck,
    StatsConfig,
    TargetConfig,
    TcpCheck,
)

logger = logging.getLogger("ops_pet.config")


def app_dir() -> Path:
    """源码运行用包目录；PyInstaller 打包后用 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_config_path() -> Path:
    """优先 exe 旁可编辑配置；其次打包资源目录内置默认。"""
    base = app_dir()
    candidates = [
        base / "pet_config.json",
        base / "_internal" / "pet_config.json",
    ]
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "pet_config.json")
    for p in candidates:
        if p.is_file():
            return p
    return base / "pet_config.json"


def logs_dir() -> Path:
    d = app_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _as_list_str(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(x) for x in value if str(x).strip()]
    return [str(value)]


def _parse_process(data: Any) -> ProcessCheck | None:
    if not data or not isinstance(data, dict):
        return None
    names = _as_list_str(data.get("names") or data.get("process_names"))
    path_contains = _as_list_str(data.get("path_contains"))
    if not names and not path_contains:
        return None
    return ProcessCheck(names=names, path_contains=path_contains)


def _parse_http(data: Any) -> HttpCheck | None:
    if not data or not isinstance(data, dict):
        return None
    urls = _as_list_str(data.get("urls") or data.get("http_get"))
    if not urls:
        return None
    timeout = float(data.get("timeout_sec", 3.0))
    expect = data.get("expect_status") or []
    if isinstance(expect, int):
        expect = [expect]
    expect_status = [int(x) for x in expect]
    return HttpCheck(urls=urls, timeout_sec=timeout, expect_status=expect_status)


def _parse_tcp(data: Any) -> TcpCheck | None:
    if not data or not isinstance(data, dict):
        return None
    port = int(data.get("port") or 0)
    if port <= 0:
        return None
    host = str(data.get("host") or "127.0.0.1")
    timeout = float(data.get("timeout_sec", 2.0))
    return TcpCheck(host=host, port=port, timeout_sec=timeout)


def _parse_log(data: Any) -> LogCheck | None:
    if not data or not isinstance(data, dict):
        return None
    paths = _as_list_str(data.get("paths") or data.get("path") or data.get("files"))
    if not paths:
        return None
    mode = str(data.get("mode") or "pattern").strip().lower()
    if mode not in ("pattern", "activity"):
        mode = "pattern"
    hb_re = str(data.get("heartbeat_regex") or r"\[心跳\]").strip() or r"\[心跳\]"
    hb_iv = float(data.get("heartbeat_interval_sec", 60))
    hb_iv = max(10.0, min(hb_iv, 600.0))
    return LogCheck(
        paths=paths,
        alive_regex=_as_list_str(data.get("alive_regex") or data.get("alive_patterns")),
        dead_regex=_as_list_str(data.get("dead_regex") or data.get("dead_patterns")),
        max_age_sec=float(data.get("max_age_sec", 180)),
        read_bytes=int(data.get("read_bytes", 131072)),
        mode=mode,
        heartbeat_regex=hb_re,
        heartbeat_interval_sec=hb_iv,
    )


def _parse_stats(data: Any) -> StatsConfig:
    if not data or not isinstance(data, dict):
        return StatsConfig()
    return StatsConfig(
        enabled=bool(data.get("enabled", True)),
        db_path=str(data.get("db_path") or "logs/stats.db"),
        ingest_interval_sec=max(10.0, float(data.get("ingest_interval_sec", 30))),
        timezone=str(data.get("timezone") or "Asia/Shanghai"),
        retain_event_days=max(1, int(data.get("retain_event_days", 365))),
        retain_daily_days=max(1, int(data.get("retain_daily_days", 365))),
        default_history_days=max(1, int(data.get("default_history_days", 30))),
    )


def resolve_stats_db_path(stats: StatsConfig) -> Path:
    """stats.db 路径：相对路径基于 ops_pet 目录。"""
    p = Path(stats.db_path)
    if p.is_absolute():
        return p
    return app_dir() / p


def search_roots() -> list[Path]:
    """解析业务日志时的搜索根：ops_pet 目录、仓库根、当前工作目录。"""
    roots: list[Path] = []
    base = app_dir()
    roots.append(base)
    roots.append(base.parent)  # 仓库根（源码布局）
    roots.append(Path.cwd())
    # 常见打包并列目录
    for sibling in ("Fastapi", "ModbusToDB", "dist", "FastAPIGUI", "ModbusTool"):
        roots.append(base.parent / sibling)
        roots.append(Path.cwd() / sibling)
    # 去重保序
    seen: set[str] = set()
    out: list[Path] = []
    for r in roots:
        try:
            key = str(r.resolve())
        except OSError:
            key = str(r)
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def _parse_target(item: dict[str, Any]) -> TargetConfig | None:
    tid = str(item.get("id") or "").strip()
    name = str(item.get("name") or tid).strip()
    if not tid:
        return None
    return TargetConfig(
        id=tid,
        name=name or tid,
        enabled=bool(item.get("enabled", True)),
        critical=bool(item.get("critical", True)),
        process=_parse_process(item.get("process")),
        http=_parse_http(item.get("http")),
        tcp=_parse_tcp(item.get("tcp")),
        log=_parse_log(item.get("log")),
        fail_threshold=(
            int(item["fail_threshold"])
            if item.get("fail_threshold") is not None
            else None
        ),
    )


def parse_config(data: dict[str, Any]) -> PetConfig:
    targets: list[TargetConfig] = []
    for raw in data.get("targets") or []:
        if not isinstance(raw, dict):
            continue
        t = _parse_target(raw)
        if t:
            targets.append(t)

    poll = float(data.get("poll_interval_sec", 15))
    poll = max(5.0, min(poll, 300.0))

    return PetConfig(
        poll_interval_sec=poll,
        fail_threshold=max(1, int(data.get("fail_threshold", 2))),
        recover_threshold=max(1, int(data.get("recover_threshold", 1))),
        always_on_top=bool(data.get("always_on_top", True)),
        sound=bool(data.get("sound", True)),
        show_on_start=bool(data.get("show_on_start", True)),
        window_title=str(data.get("window_title") or "运维宠物"),
        stats=_parse_stats(data.get("stats")),
        targets=targets,
        raw=data,
    )


def load_raw_config(path: Path | None = None) -> tuple[dict[str, Any], Path]:
    cfg_path = path or default_config_path()
    if not cfg_path.is_file():
        raise FileNotFoundError(f"找不到配置文件: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("配置根节点必须是 JSON 对象")
    return data, cfg_path


def load_config(path: Path | None = None) -> tuple[PetConfig, Path]:
    data, cfg_path = load_raw_config(path)
    cfg = parse_config(data)
    if not cfg.targets:
        logger.warning("配置中没有任何 targets，宠物只会显示空闲状态")
    return cfg, cfg_path


def save_config(path: Path, data: dict[str, Any]) -> None:
    """写回 pet_config.json（UTF-8，缩进 2）。先校验可解析。"""
    # 写前校验，避免写坏导致下次启动失败
    parse_config(data)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    logger.info("配置已保存: %s", path)


# 各目标默认日志文件名（选目录时优先匹配）
DEFAULT_LOG_FILENAMES: dict[str, list[str]] = {
    "modbus_tool": ["modbus_tool.log", "modbus_collector.log", "collector.log"],
    "fastapi_gui": ["fastapi_gui.log", "fastapi.log"],
    "fastapi_service": ["fastapi_gui.log", "fastapi.log", "uvicorn.log"],
    "simulator": ["modbus_simulator.log", "simulator.log"],
}


def pick_log_in_directory(directory: Path, target_id: str = "") -> Path | None:
    """在目录中挑选最合适的日志文件；找不到返回 None。"""
    directory = Path(directory)
    if not directory.is_dir():
        return None
    preferred = DEFAULT_LOG_FILENAMES.get(target_id, [])
    for name in preferred:
        p = directory / name
        if p.is_file():
            return p.resolve()
    # 子目录 logs/
    logs_sub = directory / "logs"
    if logs_sub.is_dir():
        for name in preferred:
            p = logs_sub / name
            if p.is_file():
                return p.resolve()
        try:
            candidates = sorted(
                logs_sub.glob("*.log"),
                key=lambda x: x.stat().st_mtime,
                reverse=True,
            )
            if candidates:
                return candidates[0].resolve()
        except OSError:
            pass
    try:
        candidates = sorted(
            directory.glob("*.log"),
            key=lambda x: x.stat().st_mtime,
            reverse=True,
        )
        if candidates:
            return candidates[0].resolve()
    except OSError:
        pass
    # 目录本身也可作为候选（探测时再扫）
    return directory.resolve()


def default_config_dict() -> dict[str, Any]:
    """内置默认配置（与 pet_config.json 保持一致时便于测试）。"""
    return {
        "poll_interval_sec": 15,
        "fail_threshold": 2,
        "recover_threshold": 1,
        "always_on_top": True,
        "sound": True,
        "show_on_start": True,
        "window_title": "运维宠物",
        "targets": [
            {
                "id": "collector",
                "name": "采集器 ModbusTool",
                "enabled": True,
                "critical": True,
                "process": {
                    "names": ["ModbusTool.exe", "python.exe", "pythonw.exe"],
                    "path_contains": ["ModbusTool", "Modbus_Tool", "ModbusToDB"],
                },
                "http": {
                    "urls": ["http://127.0.0.1:9100/metrics"],
                    "timeout_sec": 2.5,
                },
            },
            {
                "id": "api",
                "name": "FastAPI 服务",
                "enabled": True,
                "critical": True,
                "http": {
                    "urls": ["http://127.0.0.1:8000/health"],
                    "timeout_sec": 3.0,
                },
            },
            {
                "id": "fastapi_gui",
                "name": "FastAPI GUI",
                "enabled": True,
                "critical": False,
                "process": {
                    "names": ["FastAPIGUI.exe", "python.exe", "pythonw.exe"],
                    "path_contains": ["FastAPIGUI", "fastapi_gui", "Fastapi"],
                },
            },
            {
                "id": "simulator",
                "name": "模拟器（可选）",
                "enabled": False,
                "critical": False,
                "process": {
                    "names": ["ModbusSimulator.exe", "python.exe", "pythonw.exe"],
                    "path_contains": ["ModbusSimulator", "Modbus_Simulator", "analog_data"],
                },
            },
        ],
    }
