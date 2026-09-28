"""统计库与日志增量入库单测。"""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from ops_pet.log_ingest import LogIngestor, classify_line, parse_heartbeat_extras
from ops_pet.models import LogCheck, PetConfig, StatsConfig, TargetConfig
from ops_pet.stats_store import StatsStore
import re


class ClassifyTests(unittest.TestCase):
    def test_heartbeat_gui(self):
        line = (
            "2026-08-03 15:28:50,719 - INFO - __main__ - "
            "[心跳] 程序运行正常 - {'fastapi_status': '运行中', 'memory_mb': 234.02}"
        )
        et, level, ex = classify_line(line, heartbeat_re=re.compile(r"\[心跳\]"))
        self.assertEqual(et, "heartbeat")
        self.assertAlmostEqual(float(ex.get("memory_mb", 0)), 234.02)

    def test_parse_extras(self):
        line = "[心跳] 采集运行中 - {'status': 'running', 'memory_mb': 12.5, 'devices': 3}"
        ex = parse_heartbeat_extras(line)
        self.assertEqual(ex.get("status"), "running")
        self.assertAlmostEqual(float(ex["memory_mb"]), 12.5)

    def test_aiops_device_and_write(self):
        hb = re.compile(r"\[心跳\]")
        line1 = (
            "2026-08-03 16:00:00 [WARNING] [ModbusTool] "
            "[AIOPS] device_offline - {'entity': 'CP5', 'ip': '127.0.0.1', 'port': 5020}"
        )
        et, level, ex = classify_line(line1, heartbeat_re=hb)
        self.assertEqual(et, "device_offline")
        self.assertEqual(ex.get("entity"), "CP5")
        line2 = (
            "2026-08-03 16:00:01 [ERROR] [ModbusTool.database] "
            "[AIOPS] write_fail - {'table': 'cp5_1', 'code': 'insert_failed', 'retryable': True}"
        )
        et2, _, ex2 = classify_line(line2, heartbeat_re=hb)
        self.assertEqual(et2, "write_fail")
        self.assertEqual(ex2.get("table"), "cp5_1")
        line3 = (
            "2026-08-03 16:00:02 [INFO] [ModbusTool] "
            "[AIOPS] freshness - {'lag_sec': 1.2, 'last_write_table': 'cp5_1'}"
        )
        et3, _, ex3 = classify_line(line3, heartbeat_re=hb)
        self.assertEqual(et3, "freshness")
        self.assertAlmostEqual(float(ex3.get("lag_sec", 0)), 1.2)


class IngestTests(unittest.TestCase):
    def test_ingest_heartbeat_and_daily(self):
        now = datetime.now()
        lines = []
        for i in range(3):
            t = now - timedelta(seconds=180 - i * 60)
            lines.append(
                f"{t.strftime('%Y-%m-%d %H:%M:%S')} [INFO] [心跳] 采集运行中 - "
                f"{{'status': 'running', 'memory_mb': {100 + i}}}"
            )
        lines.append(
            f"{now.strftime('%Y-%m-%d %H:%M:%S')} [ERROR] [ModbusTool] boom fail"
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            log = root / "modbus_tool.log"
            log.write_text("\n".join(lines) + "\n", encoding="utf-8")
            db = root / "stats.db"
            store = StatsStore(db)
            ing = LogIngestor(store)
            cfg = PetConfig(
                stats=StatsConfig(enabled=True, retain_event_days=365, retain_daily_days=365),
                targets=[
                    TargetConfig(
                        id="modbus_tool",
                        name="采集",
                        log=LogCheck(
                            paths=[str(log)],
                            mode="activity",
                            heartbeat_regex=r"\[心跳\]",
                            heartbeat_interval_sec=60,
                        ),
                    )
                ],
            )
            counts = ing.ingest_all(cfg)
            self.assertGreaterEqual(counts.get("modbus_tool", 0), 3)
            day = now.strftime("%Y-%m-%d")
            daily = store.query_daily(day=day)
            self.assertTrue(daily)
            self.assertGreaterEqual(int(daily[0]["heartbeat_count"]), 3)
            self.assertGreaterEqual(int(daily[0]["error_count"]), 1)
            hbs = store.query_events(day=day, event_type="heartbeat")
            self.assertGreaterEqual(len(hbs), 3)

            # 再 ingest 不应重复灌
            c2 = ing.ingest_all(cfg)
            self.assertEqual(c2.get("modbus_tool", 0), 0)


if __name__ == "__main__":
    unittest.main()
