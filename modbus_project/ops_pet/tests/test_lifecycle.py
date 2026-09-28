"""生命周期：退出并重启检测与归档。"""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from ops_pet.lifecycle import LifecycleMonitor, RESTART_WINDOW_SEC
from ops_pet.models import LogCheck, TargetConfig


class LifecycleTests(unittest.TestCase):
    def test_exit_then_restart_archived(self):
        now = datetime.now()
        t_exit = now - timedelta(seconds=30)
        t_start = now - timedelta(seconds=28)
        lines = [
            f"{(t_exit - timedelta(seconds=5)).strftime('%Y-%m-%d %H:%M:%S')} [INFO] normal work",
            f"{t_exit.strftime('%Y-%m-%d %H:%M:%S')} [INFO] 【主窗口】数据采集已停止",
            f"{t_start.strftime('%Y-%m-%d %H:%M:%S')} [INFO] ✅ 数据采集已启动",
            f"{now.strftime('%Y-%m-%d %H:%M:%S')} [INFO] 【启动检测】开始",
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log = root / "modbus_tool.log"
            log.write_text("\n".join(lines) + "\n", encoding="utf-8")
            arch_dir = root / "lifecycle_archives"
            events_file = root / "lifecycle_events.jsonl"
            cursor_file = root / "lifecycle_cursor.json"
            arch_dir.mkdir()

            with (
                patch("ops_pet.lifecycle.lifecycle_dir", return_value=arch_dir),
                patch("ops_pet.lifecycle.events_path", return_value=events_file),
                patch("ops_pet.lifecycle.cursor_path", return_value=cursor_file),
            ):
                mon = LifecycleMonitor()
                mon._cursors = {}

                target = TargetConfig(
                    id="modbus_tool",
                    name="ModbusTool 采集",
                    log=LogCheck(paths=[str(log)], mode="activity", max_age_sec=600),
                )
                events = mon._scan_one(target, target.log, [root])
                kinds = [e.kind for e in events]
                self.assertIn("restart", kinds)
                restart = next(e for e in events if e.kind == "restart")
                self.assertIsNotNone(restart.downtime_sec)
                self.assertLessEqual(restart.downtime_sec or 99, RESTART_WINDOW_SEC)
                self.assertTrue(restart.archive_path)
                self.assertTrue(Path(restart.archive_path).is_file())
                body = Path(restart.archive_path).read_text(encoding="utf-8")
                self.assertIn("数据采集已停止", body)
                self.assertIn("数据采集已启动", body)
                self.assertTrue(events_file.is_file())

                # 再扫一遍不应重复
                mon2_events = mon._scan_one(target, target.log, [root])
                self.assertEqual(mon2_events, [])


if __name__ == "__main__":
    unittest.main()
