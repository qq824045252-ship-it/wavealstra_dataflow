#!/usr/bin/env python3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "vue-vben-admin-5.5.9" / "apps" / "web-ele" / "src"


def main() -> int:
    ts = (WEB / "config" / "production-lines.ts").read_text(encoding="utf-8")
    assert "buildLineRouteChildren" in ts
    assert "getLineDetailPathByName" in ts

    host = (WEB / "views" / "production" / "_shared" / "LinePageHost.vue").read_text(
        encoding="utf-8"
    )
    assert "ProductionLinePage" in host

    rt = (WEB / "router" / "routes" / "modules" / "iot-monitor.ts").read_text(
        encoding="utf-8"
    )
    assert "buildLineRouteChildren" in rt
    assert "LinePageHost" in rt
    assert "space-pouch/cp5-1/index.vue" not in rt

    fields = (WEB / "utils" / "production-fields.ts").read_text(encoding="utf-8")
    assert "findRoleKeyInItems" in fields
    assert "EXTENDED_FIELD_CANDIDATES" in fields

    stats = (
        WEB / "views" / "analytics" / "data-statistics" / "index.vue"
    ).read_text(encoding="utf-8")
    assert "findRoleKeyInItems" in stats

    ia = (
        WEB / "views" / "analytics" / "intelligent-analysis" / "index.vue"
    ).read_text(encoding="utf-8")
    assert "primaryLineName" in ia
    assert "ensureProductionLinesLoaded" in ia

    ov = (WEB / "views" / "dashboard" / "overview" / "index.vue").read_text(
        encoding="utf-8"
    )
    assert "getLineDetailPathByName" in ov
    assert "routeMap" not in ov
    assert "fallbackLines" not in ov

    print("name-decouple smoke ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
