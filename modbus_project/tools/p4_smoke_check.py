#!/usr/bin/env python3
"""P4 smoke: shared page parameterized + thin wrappers only."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROD = (
    ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "views"
    / "production"
)
SHARED = PROD / "_shared" / "ProductionLinePage.vue"
SLUGS = ["cp5-1", "cp5-2", "cp5-3", "cp3", "ssp1", "ssp2", "pbp", "thf"]


def main() -> int:
    t = SHARED.read_text(encoding="utf-8")
    assert "defineProps" in t, "missing defineProps"
    assert "props.lineName" in t
    assert "props.thresholdKey" in t
    assert "buildTableColumns" in t
    assert "getProductionColumns" in t
    assert "displayTitle" in t
    # no live hardcode for old template line
    for bad in (
        "getProductionData('CP5-1#'",
        "threshold/config/cp5_1')",
        "sub_table=CP5-1#",
        "实时数据监测 - CP5-1#",
    ):
        if bad in t:
            print(f"FAIL leftover: {bad}", file=sys.stderr)
            return 1

    for slug in SLUGS:
        w = PROD / "space-pouch" / slug / "index.vue"
        wt = w.read_text(encoding="utf-8")
        assert "ProductionLinePage" in wt, slug
        assert "line-name=" in wt, slug
        assert "threshold-key=" in wt, slug
        n = len(wt.splitlines())
        assert n < 30, f"{slug} not thin ({n} lines)"
        print(f"  wrapper {slug}: {n} lines ok")

    print(f"shared: {len(t.splitlines())} lines ok")
    print("P4 smoke ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
