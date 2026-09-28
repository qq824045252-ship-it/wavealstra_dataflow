"""AI 运维结构化日志（只追加日志行，不改业务语义）。

统一格式（便于 ops_pet / 大模型抽取）：
  [AIOPS] <event_type> - {k: v, ...}

event_type 约定见仓库 ops_pet/docs/AIOPS事件清单.md
"""

from __future__ import annotations

import logging
from typing import Any


def aiops(logger: logging.Logger, event_type: str, level: int = logging.INFO, **fields: Any) -> None:
    """写一行结构化运维事件。失败吞掉，绝不影响采集主路径。"""
    try:
        payload = {k: v for k, v in fields.items() if v is not None}
        # 控制单行长度，避免日志爆炸
        msg = f"[AIOPS] {event_type} - {payload}"
        if len(msg) > 800:
            msg = msg[:797] + "..."
        logger.log(level, msg)
    except Exception:
        try:
            logger.warning("[AIOPS] log_failed - {'event_type': %r}", event_type)
        except Exception:
            pass
