"""巡检状态机：连续失败/恢复去抖，汇总宠物心情。"""

from __future__ import annotations

import logging
import time
from typing import Callable

from .models import (
    HealthLevel,
    PetConfig,
    PetMood,
    Snapshot,
    TargetProbeResult,
    TargetRuntime,
)
from .probes import probe_target

logger = logging.getLogger("ops_pet.state")


class HealthMonitor:
    def __init__(self, config: PetConfig, prober: Callable | None = None):
        self.config = config
        self._prober = prober or probe_target
        self.runtimes: dict[str, TargetRuntime] = {
            t.id: TargetRuntime(config=t) for t in config.targets
        }
        self.poll_count = 0
        self.last_snapshot: Snapshot | None = None

    def reload_config(self, config: PetConfig) -> None:
        """热替换配置时尽量保留计数器。"""
        old = self.runtimes
        self.config = config
        new: dict[str, TargetRuntime] = {}
        for t in config.targets:
            if t.id in old:
                rt = old[t.id]
                rt.config = t
                new[t.id] = rt
            else:
                new[t.id] = TargetRuntime(config=t)
        self.runtimes = new

    def poll_once(self) -> Snapshot:
        self.poll_count += 1
        now = time.time()
        results: list[TargetProbeResult] = []

        for tid, rt in list(self.runtimes.items()):
            if not rt.config.enabled:
                rt.last_raw_level = HealthLevel.OK
                rt.confirmed_level = HealthLevel.OK
                rt.last_message = "已禁用"
                rt.last_details = []
                rt.last_checked_at = now
                rt.just_worsened = False
                continue
            try:
                result = self._prober(rt.config)
            except Exception as exc:  # noqa: BLE001
                logger.exception("探测 %s 异常", tid)
                result = TargetProbeResult(
                    target_id=tid,
                    name=rt.config.name,
                    critical=rt.config.critical,
                    level=HealthLevel.FAIL,
                    message=f"探测异常: {exc}",
                    details=[],
                    checked_at=now,
                )
            results.append(result)
            self._update_runtime(rt, result)

        mood, global_level, summary = self._aggregate()
        snap = Snapshot(
            mood=mood,
            global_level=global_level,
            summary=summary,
            targets=list(self.runtimes.values()),
            polled_at=now,
            poll_count=self.poll_count,
        )
        self.last_snapshot = snap
        return snap

    def _threshold_for(self, rt: TargetRuntime) -> int:
        if rt.config.fail_threshold is not None:
            return max(1, rt.config.fail_threshold)
        return max(1, self.config.fail_threshold)

    def _update_runtime(self, rt: TargetRuntime, result: TargetProbeResult) -> None:
        prev_confirmed = rt.confirmed_level
        rt.last_raw_level = result.level
        rt.last_message = result.message
        rt.last_details = list(result.details)
        rt.last_checked_at = result.checked_at
        rt.just_worsened = False

        # OK 计成功；WARN 对 critical 目标也算「不健康」用于去抖
        is_bad = result.level in (HealthLevel.FAIL, HealthLevel.WARN)
        # 对 non-critical 的 WARN/FAIL 仍累计，但聚合时降级
        if result.level == HealthLevel.OK:
            rt.consecutive_ok += 1
            rt.consecutive_fail = 0
            if rt.consecutive_ok >= self.config.recover_threshold:
                rt.confirmed_level = HealthLevel.OK
                rt.last_ok_at = result.checked_at
        elif is_bad:
            rt.consecutive_fail += 1
            rt.consecutive_ok = 0
            thr = self._threshold_for(rt)
            if rt.consecutive_fail >= thr:
                # WARN 原始保持 WARN；FAIL 保持 FAIL
                rt.confirmed_level = result.level
        else:
            # UNKNOWN
            rt.consecutive_fail = 0
            rt.consecutive_ok = 0

        if rt.confirmed_level.rank > prev_confirmed.rank and prev_confirmed != HealthLevel.UNKNOWN:
            rt.just_worsened = True
        elif (
            prev_confirmed == HealthLevel.UNKNOWN
            and rt.confirmed_level in (HealthLevel.FAIL, HealthLevel.WARN)
            and rt.consecutive_fail >= self._threshold_for(rt)
        ):
            # 首次从 unknown 进入失败也告警
            rt.just_worsened = True

    def _aggregate(self) -> tuple[PetMood, HealthLevel, str]:
        if self.poll_count < 1:
            return PetMood.SLEEPY, HealthLevel.UNKNOWN, "等待首次巡检…"

        enabled = [rt for rt in self.runtimes.values() if rt.config.enabled]
        if not enabled:
            return PetMood.HAPPY, HealthLevel.OK, "没有启用的监控目标"

        # 首轮去抖未满时显示 sleepy，避免启动瞬间误报
        warming = any(
            rt.confirmed_level == HealthLevel.UNKNOWN
            and rt.consecutive_fail < self._threshold_for(rt)
            and rt.consecutive_ok < self.config.recover_threshold
            and rt.last_raw_level != HealthLevel.OK
            for rt in enabled
        )
        # 若全部已确认 OK，不必 sleepy
        all_known_ok = all(rt.confirmed_level == HealthLevel.OK for rt in enabled)
        if warming and not all_known_ok and self.poll_count < max(2, self.config.fail_threshold):
            # 仅在还没有任何 confirmed 失败时保持 sleepy
            if not any(rt.confirmed_level in (HealthLevel.FAIL, HealthLevel.WARN) for rt in enabled):
                pending = [rt.config.name for rt in enabled if rt.confirmed_level == HealthLevel.UNKNOWN]
                return (
                    PetMood.SLEEPY,
                    HealthLevel.UNKNOWN,
                    "暖机中，确认失败次数中… " + ("、".join(pending) if pending else ""),
                )

        crit_fail = [
            rt
            for rt in enabled
            if rt.config.critical and rt.confirmed_level == HealthLevel.FAIL
        ]
        crit_warn = [
            rt
            for rt in enabled
            if rt.config.critical and rt.confirmed_level == HealthLevel.WARN
        ]
        soft_bad = [
            rt
            for rt in enabled
            if (not rt.config.critical)
            and rt.confirmed_level in (HealthLevel.FAIL, HealthLevel.WARN)
        ]

        if crit_fail:
            names = "、".join(rt.config.name for rt in crit_fail)
            return PetMood.DEAD, HealthLevel.FAIL, f"未运行: {names}"
        if crit_warn:
            names = "、".join(rt.config.name for rt in crit_warn)
            return PetMood.SICK, HealthLevel.WARN, f"运行异常: {names}"
        if soft_bad:
            names = "、".join(rt.config.name for rt in soft_bad)
            return PetMood.WORRIED, HealthLevel.WARN, f"可选软件未运行: {names}"

        unknown = [rt for rt in enabled if rt.confirmed_level == HealthLevel.UNKNOWN]
        if unknown and self.poll_count <= 1:
            return PetMood.SLEEPY, HealthLevel.UNKNOWN, "首次巡检完成，继续观察…"

        return PetMood.HAPPY, HealthLevel.OK, "软件均在运行"
