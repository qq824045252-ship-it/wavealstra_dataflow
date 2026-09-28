"""日志探测单元测试（不依赖真实业务进程）。"""

from __future__ import annotations

import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from ops_pet.log_probe import parse_line_ts, probe_log, read_tail_text
from ops_pet.models import LogCheck


class LogProbeTests(unittest.TestCase):
    def test_parse_ts_fastapi_and_modbus(self):
        ts1 = parse_line_ts("2026-07-30 12:38:16,429 - INFO - __main__ - [心跳]")
        ts2 = parse_line_ts("2026-08-03 10:57:00 [INFO] [ModbusTool] hello")
        self.assertIsNotNone(ts1)
        self.assertIsNotNone(ts2)

    def test_heartbeat_fresh_ok(self):
        now = datetime.now()
        line_ok = (
            f"{now.strftime('%Y-%m-%d %H:%M:%S')},123 - INFO - __main__ - "
            f"[心跳] 程序运行正常 - {{'fastapi_status': '运行中'}}"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fastapi_gui.log"
            p.write_text(line_ok + "\n", encoding="utf-8")
            detail = probe_log(
                LogCheck(
                    paths=[str(p)],
                    mode="pattern",
                    max_age_sec=180,
                    alive_regex=[r"\[心跳\].*程序运行正常"],
                    dead_regex=["用户主动退出"],
                ),
                search_roots=[Path(td)],
            )
            self.assertTrue(detail.ok, detail.message)

    def test_heartbeat_stale_fail(self):
        old = datetime.now() - timedelta(seconds=600)
        line = (
            f"{old.strftime('%Y-%m-%d %H:%M:%S')},000 - INFO - __main__ - "
            f"[心跳] 程序运行正常 - {{}}"
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.log"
            p.write_text(line + "\n", encoding="utf-8")
            detail = probe_log(
                LogCheck(
                    paths=[str(p)],
                    mode="pattern",
                    max_age_sec=120,
                    alive_regex=[r"\[心跳\]"],
                ),
                search_roots=[Path(td)],
            )
            self.assertFalse(detail.ok, detail.message)
            self.assertIn("过期", detail.message)

    def test_exit_after_heartbeat_fail(self):
        t0 = datetime.now() - timedelta(seconds=30)
        t1 = datetime.now() - timedelta(seconds=5)
        lines = [
            f"{t0.strftime('%Y-%m-%d %H:%M:%S')},0 - INFO - [心跳] 程序运行正常 - x",
            f"{t1.strftime('%Y-%m-%d %H:%M:%S')},0 - INFO - 用户主动退出应用程序",
        ]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "f.log"
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            detail = probe_log(
                LogCheck(
                    paths=[str(p)],
                    mode="pattern",
                    max_age_sec=180,
                    alive_regex=[r"\[心跳\]"],
                    dead_regex=["用户主动退出"],
                ),
                search_roots=[Path(td)],
            )
            self.assertFalse(detail.ok, detail.message)

    def test_activity_mode_recent_line(self):
        now = datetime.now()
        line = f"{now.strftime('%Y-%m-%d %H:%M:%S')} [INFO] [ModbusTool] 采样 ok"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "modbus_tool.log"
            p.write_text(line + "\n", encoding="utf-8")
            detail = probe_log(
                LogCheck(
                    paths=[str(p)],
                    mode="activity",
                    max_age_sec=120,
                    alive_regex=["采样"],
                    dead_regex=["数据采集已停止"],
                ),
                search_roots=[Path(td)],
            )
            self.assertTrue(detail.ok, detail.message)

    def test_read_tail(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "big.log"
            p.write_text("head\n" + ("x" * 100) + "\ntail-line\n", encoding="utf-8")
            text = read_tail_text(p, 50)
            self.assertIn("tail-line", text)


if __name__ == "__main__":
    unittest.main()
