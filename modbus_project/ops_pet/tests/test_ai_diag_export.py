"""AI 诊断包导出单测。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ops_pet.ai_diag_export import (
    build_ai_diag_pack,
    export_diag_files,
    pack_to_json,
    pack_to_markdown,
)
from ops_pet.models import (
    HealthLevel,
    PetConfig,
    PetMood,
    Snapshot,
    StatsConfig,
    TargetConfig,
    TargetRuntime,
)
from ops_pet.stats_store import EventRow, StatsStore


class AiDiagExportTests(unittest.TestCase):
    def test_build_and_export(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db = root / "stats.db"
            store = StatsStore(db)
            day = "2026-08-03"
            store.insert_events(
                [
                    EventRow(
                        day=day,
                        target_id="modbus_tool",
                        target_name="采集",
                        event_type="write_fail",
                        ts=1_700_000_000.0,
                        level="ERROR",
                        message="insert failed",
                        extras={"table": "cp5_1", "code": "insert_failed"},
                    ),
                    EventRow(
                        day=day,
                        target_id="modbus_tool",
                        target_name="采集",
                        event_type="heartbeat",
                        ts=1_700_000_060.0,
                        level="INFO",
                        message="hb",
                        extras={"lag_sec": 1.2},
                    ),
                ]
            )
            store.upsert_daily_delta(
                day=day,
                target_id="modbus_tool",
                target_name="采集",
                heartbeat_delta=1,
                error_delta=1,
            )
            store.insert_restart(
                day=day,
                target_id="modbus_tool",
                target_name="采集",
                exit_ts=1_700_000_000.0,
                start_ts=1_700_000_010.0,
                downtime_sec=10.0,
                archive_path=str(root / "arch.log"),
            )

            cfg = PetConfig(
                stats=StatsConfig(enabled=True, db_path=str(db)),
                targets=[
                    TargetConfig(id="modbus_tool", name="采集", critical=True),
                ],
            )
            snap = Snapshot(
                mood=PetMood.HAPPY,
                global_level=HealthLevel.OK,
                summary="软件均在运行",
                targets=[
                    TargetRuntime(
                        config=cfg.targets[0],
                        confirmed_level=HealthLevel.OK,
                        last_raw_level=HealthLevel.OK,
                        last_message="运行中",
                    )
                ],
                polled_at=1_700_000_100.0,
                poll_count=3,
            )
            pack = build_ai_diag_pack(
                config=cfg,
                snapshot=snap,
                store=store,
                day=day,
                include_http_health=False,
            )
            self.assertEqual(pack["schema"], "ops_pet.ai_diag_pack.v1")
            self.assertIn("purpose", pack)
            self.assertTrue(pack["daily_stats"])
            self.assertTrue(any(e["event_type"] == "write_fail" for e in pack["aiops_events"]))
            self.assertTrue(pack["restarts"])
            self.assertTrue(pack["rule_hints"])

            js = pack_to_json(pack)
            self.assertIn("ops_pet.ai_diag_pack.v1", js)
            md = pack_to_markdown(pack)
            self.assertIn("AI 诊断包", md)
            self.assertIn("write_fail", md)

            jpath, mpath = export_diag_files(pack, out_dir=root / "out")
            self.assertTrue(jpath.is_file())
            self.assertTrue(mpath.is_file())
            loaded = json.loads(jpath.read_text(encoding="utf-8"))
            self.assertEqual(loaded["day"], day)


if __name__ == "__main__":
    unittest.main()
