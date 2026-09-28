"""状态机与合成规则的轻量单元测试（无 GUI）。"""

from __future__ import annotations

import unittest

from ops_pet.models import (
    CheckDetail,
    HealthLevel,
    PetConfig,
    PetMood,
    ProcessCheck,
    TargetConfig,
    TargetProbeResult,
)
from ops_pet.probes import _combine_level
from ops_pet.state_machine import HealthMonitor


def _fake_prober_factory(levels: dict[str, HealthLevel]):
    def prober(target: TargetConfig) -> TargetProbeResult:
        level = levels.get(target.id, HealthLevel.OK)
        return TargetProbeResult(
            target_id=target.id,
            name=target.name,
            critical=target.critical,
            level=level,
            message=f"mock {level.value}",
            details=[CheckDetail(kind="mock", ok=level == HealthLevel.OK, message="mock")],
            checked_at=1.0,
        )

    return prober


class CombineLevelTests(unittest.TestCase):
    def test_all_ok(self):
        level, _ = _combine_level(
            [CheckDetail("process", True, "a"), CheckDetail("http", True, "b")],
            True,
        )
        self.assertEqual(level, HealthLevel.OK)

    def test_partial_structural_is_warn(self):
        # 进程在、HTTP 挂 → WARN（非立刻判死）
        level, msg = _combine_level(
            [CheckDetail("process", True, "a"), CheckDetail("http", False, "b")],
            True,
        )
        self.assertEqual(level, HealthLevel.WARN)
        self.assertIn("b", msg)

    def test_process_ok_log_stale_is_ok(self):
        # 采集稳态可能长时间不写日志：进程在则仍算运行中
        level, msg = _combine_level(
            [
                CheckDetail("process", True, "运行中: ModbusTool.exe"),
                CheckDetail("log", False, "未运行（最近日志 300s 前, 阈值 120s @ modbus_tool.log）"),
            ],
            True,
        )
        self.assertEqual(level, HealthLevel.OK)
        self.assertIn("运行中", msg)

    def test_log_exit_is_hard_fail(self):
        level, msg = _combine_level(
            [
                CheckDetail("process", True, "运行中: python.exe"),
                CheckDetail(
                    "log",
                    False,
                    "未运行（日志退出信号 5s 前 @ fastapi_gui.log: 用户主动退出应用程序）",
                ),
            ],
            True,
        )
        self.assertEqual(level, HealthLevel.FAIL)
        self.assertIn("退出", msg)

    def test_all_fail(self):
        level, _ = _combine_level(
            [CheckDetail("process", False, "a"), CheckDetail("http", False, "b")],
            True,
        )
        self.assertEqual(level, HealthLevel.FAIL)


class StateMachineTests(unittest.TestCase):
    def _cfg(self) -> PetConfig:
        return PetConfig(
            poll_interval_sec=15,
            fail_threshold=2,
            recover_threshold=1,
            targets=[
                TargetConfig(
                    id="api",
                    name="API",
                    critical=True,
                    process=ProcessCheck(names=["x"]),
                ),
                TargetConfig(
                    id="gui",
                    name="GUI",
                    critical=False,
                    process=ProcessCheck(names=["y"]),
                ),
            ],
        )

    def test_debounce_before_dead(self):
        levels = {"api": HealthLevel.FAIL, "gui": HealthLevel.OK}
        mon = HealthMonitor(self._cfg(), prober=_fake_prober_factory(levels))
        s1 = mon.poll_once()
        # 首次失败未达 threshold，不应立刻 DEAD
        self.assertNotEqual(s1.mood, PetMood.DEAD)
        s2 = mon.poll_once()
        self.assertEqual(s2.mood, PetMood.DEAD)
        self.assertEqual(s2.global_level, HealthLevel.FAIL)

    def test_soft_fail_is_worried(self):
        levels = {"api": HealthLevel.OK, "gui": HealthLevel.FAIL}
        mon = HealthMonitor(self._cfg(), prober=_fake_prober_factory(levels))
        mon.poll_once()
        s2 = mon.poll_once()
        self.assertEqual(s2.mood, PetMood.WORRIED)

    def test_recover(self):
        levels = {"api": HealthLevel.FAIL, "gui": HealthLevel.OK}
        mon = HealthMonitor(self._cfg(), prober=_fake_prober_factory(levels))
        mon.poll_once()
        mon.poll_once()
        self.assertEqual(mon.last_snapshot.mood, PetMood.DEAD)
        levels["api"] = HealthLevel.OK
        s = mon.poll_once()
        self.assertEqual(s.mood, PetMood.HAPPY)


if __name__ == "__main__":
    unittest.main()
