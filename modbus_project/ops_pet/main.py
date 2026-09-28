"""运维宠物入口。

用法（仓库根目录）:
  uv run python -m ops_pet
  uv run python -m ops_pet --config ops_pet/pet_config.json
  uv run python -m ops_pet --once   # 无 GUI，单次巡检打印结果（便于脚本/验收）
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path


def _setup_logging(verbose: bool) -> None:
    from .config import logs_dir

    logs_dir().mkdir(parents=True, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(logs_dir() / "pet.log", encoding="utf-8"),
    ]
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


def run_once(config_path: Path | None) -> int:
    from .config import load_config
    from .state_machine import HealthMonitor

    cfg, path = load_config(config_path)
    mon = HealthMonitor(cfg)
    # 连跑到 fail_threshold，模拟真实去抖
    snap = None
    rounds = max(cfg.fail_threshold, 1)
    for _ in range(rounds):
        snap = mon.poll_once()
    assert snap is not None
    print(f"config: {path}")
    print(f"mood: {snap.mood.value}")
    print(f"level: {snap.global_level.value}")
    print(f"summary: {snap.summary}")
    print("-" * 60)
    for rt in snap.targets:
        flag = "CRIT" if rt.config.critical else "soft"
        en = "on" if rt.config.enabled else "off"
        print(
            f"[{rt.config.id}] ({en}/{flag}) confirmed={rt.confirmed_level.value} "
            f"raw={rt.last_raw_level.value}"
        )
        print(f"  {rt.last_message}")
        for d in rt.last_details:
            print(f"  - {d.kind}: {'OK' if d.ok else 'FAIL'} | {d.message}")
    return 0 if snap.global_level.value in ("ok", "unknown") else 1


def run_gui(config_path: Path | None) -> int:
    from .config import load_config
    from .pet_ui import PetAppController
    from .state_machine import HealthMonitor

    cfg, path = load_config(config_path)
    mon = HealthMonitor(cfg)
    controller = PetAppController(mon, path)
    return controller.start()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="运维虚拟宠物（业务零改动外部巡检）")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="pet_config.json 路径（默认：ops_pet/pet_config.json 或 exe 旁）",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="无界面，只巡检并打印结果后退出",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    _setup_logging(args.verbose)

    try:
        if args.once:
            return run_once(args.config)
        return run_gui(args.config)
    except FileNotFoundError as exc:
        logging.error("%s", exc)
        print(exc, file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        logging.exception("启动失败")
        print(f"启动失败: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
