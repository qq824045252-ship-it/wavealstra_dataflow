#!/usr/bin/env python3
"""
P5 产线 Catalog 工具 — 可选单一源：导出 / 校验 / 同步（默认 dry-run）。

用法（仓库根目录）:
  uv run python tools/catalog_tool.py export              # 从现网配置生成 catalog
  uv run python tools/catalog_tool.py validate            # 校验 catalog + 与三端差异
  uv run python tools/catalog_tool.py sync                # dry-run：列出将写入项
  uv run python tools/catalog_tool.py sync --apply        # 显式写回（先备份）
  uv run python tools/catalog_tool.py sync --apply --with-columns

默认路径: config/line_catalog.json
默认 **不** 覆盖任何现场文件；--apply 才会写，并在旁路生成 .bak.<timestamp>
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = REPO_ROOT / "config" / "line_catalog.json"
DEFAULT_MODBUS = REPO_ROOT / "ModbusToDB" / "modbus_config.json"
DEFAULT_FASTAPI = REPO_ROOT / "Fastapi" / "db_query_config.json"
DEFAULT_THRESHOLD_DIR = REPO_ROOT / "Fastapi" / "threshold_configs"
DEFAULT_PRODUCTION_LINES_TS = (
    REPO_ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "config"
    / "production-lines.ts"
)
DEFAULT_FALLBACK_JSON = (
    REPO_ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "config"
    / "line-catalog.fallback.json"
)

SCHEMA = "line_catalog/v1"

GROUP_LABELS = {
    "space-pouch": "太空包",
    "paper-bag": "纸袋",
    "filling": "灌装",
    "other": "其他",
}

# 已知采集派生子表 → FastAPI 查询子表（PBP1+PBP2 合并为 pbp，API 只暴露 pbp）
SUB_TABLE_ALIASES = {
    "pbp1": "pbp",
    "pbp2": "pbp",
    "pbp_1": "pbp",
}
MERGE_SOURCE_SUB_TABLES = frozenset({"pbp1", "pbp2"})

# 常见 role 候选（与 production-fields.ts 对齐，用于 export 标注）
ROLE_CANDIDATES: Dict[str, List[str]] = {
    "timestamp": ["ts", "日期时间", "timestamp"],
    "batch_id": ["batch_id", "批号"],
    "serial": ["mbxh", "序号"],
    "lot": ["lot", "LOT NO.", "LOT NO"],
    "output_total": [
        "bzzl_cumulative",
        "hj_cumulative",
        "bztzl_cn",
        "合计重量(kg)",
        "合计质量(kg)",
    ],
    "spec": ["ggh", "ggh_cn", "规格号"],
    "silo": ["silo", "SILO"],
}


# ---------------------------------------------------------------------------
# IO helpers
# ---------------------------------------------------------------------------


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def dump_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def backup_file(path: Path) -> Optional[Path]:
    if not path.exists():
        return None
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = path.with_suffix(path.suffix + f".bak.{ts}")
    shutil.copy2(path, bak)
    return bak


def parse_fallback_lines(ts_path: Path) -> List[dict]:
    """粗解析 production-lines.ts 中 FALLBACK_PRODUCTION_LINES。"""
    if not ts_path.exists():
        return []
    text = ts_path.read_text(encoding="utf-8")
    m = re.search(
        r"export\s+const\s+FALLBACK_PRODUCTION_LINES[^=]*=\s*\[(.*?)\];",
        text,
        re.DOTALL,
    )
    if not m:
        return []
    body = m.group(1)
    items: List[dict] = []
    for block in re.finditer(r"\{([^{}]+)\}", body):
        chunk = block.group(1)
        entry: dict = {}
        for key in (
            "displayName",
            "lineName",
            "subTable",
            "lineId",
            "deviceAddress",
            "devicePort",
            "group",
            "order",
        ):
            km = re.search(rf"{key}\s*:\s*['\"]([^'\"]*)['\"]", chunk)
            if km:
                entry[key] = km.group(1)
            else:
                nm = re.search(rf"{key}\s*:\s*(\d+)", chunk)
                if nm:
                    entry[key] = int(nm.group(1))
        if entry.get("subTable") or entry.get("lineName"):
            items.append(entry)
    return items


def get_device_table_name_safe(device: dict) -> str:
    try:
        modbus_root = REPO_ROOT / "ModbusToDB"
        if str(modbus_root) not in sys.path:
            sys.path.insert(0, str(modbus_root))
        from modbus_collector.database import get_device_table_name

        return str(get_device_table_name(device))
    except Exception:
        ip = str(device.get("ip") or "0.0.0.0").replace(".", "_")
        port = device.get("port", 502)
        raw = str(device.get("device_name") or f"d_{ip}_{port}")
        name = re.sub(r"[^0-9a-zA-Z_]+", "_", raw).strip("_").lower()
        return name


def infer_role(name: str, custom_name: str = "") -> Optional[str]:
    keys = {name, custom_name}
    for role, cands in ROLE_CANDIDATES.items():
        for c in cands:
            if c in keys:
                return role
    return None


def slug_from_line_id(line_id: str) -> str:
    return line_id.replace("_", "-")


def group_label(group: str) -> str:
    return GROUP_LABELS.get(group or "", group or "产线")


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def build_catalog_from_live(
    modbus_path: Path,
    fastapi_path: Path,
    production_lines_ts: Path,
    include_columns: bool = True,
) -> dict:
    fastapi = load_json(fastapi_path)
    modbus = load_json(modbus_path) if modbus_path.exists() else {"devices": []}
    fallback = parse_fallback_lines(production_lines_ts)

    mapping: Dict[str, str] = dict(fastapi.get("line_to_sub_table_mapping") or {})
    tables_by_sub = {
        t["sub_table"]: t
        for t in (fastapi.get("tables") or [])
        if t.get("sub_table")
    }

    # device index by derived sub_table (and alias target)
    devices = modbus.get("devices") or []
    device_by_sub: Dict[str, dict] = {}
    for d in devices:
        st = get_device_table_name_safe(d)
        device_by_sub[st] = d
        alias = SUB_TABLE_ALIASES.get(st)
        if alias:
            device_by_sub.setdefault(alias, d)

    fb_by_sub = {str(x.get("subTable")): x for x in fallback if x.get("subTable")}

    # lines union: mapping values + fallback + tables (exclude system)
    system = {"alerts", "system_monitor", "modbus_monitor"}
    sub_tables: Set[str] = set(mapping.values())
    sub_tables |= set(fb_by_sub.keys())
    for st in tables_by_sub:
        if st in system or str(st).endswith("_merged"):
            continue
        sub_tables.add(st)

    # reverse mapping: sub -> preferred line_name
    sub_to_line: Dict[str, str] = {}
    for ln, st in mapping.items():
        sub_to_line.setdefault(st, ln)

    lines: List[dict] = []
    for order_i, st in enumerate(sorted(sub_tables), start=1):
        fb = fb_by_sub.get(st) or {}
        table = tables_by_sub.get(st) or {}
        dev = device_by_sub.get(st)

        line_name = (
            fb.get("lineName")
            or sub_to_line.get(st)
            or (f"{st.upper()}#" if not st.endswith("#") else st)
        )
        display = fb.get("displayName") or str(line_name).rstrip("#")
        group = fb.get("group") or "other"
        order = int(fb.get("order") or order_i)
        line_id = fb.get("lineId") or st

        entry: Dict[str, Any] = {
            "line_id": line_id,
            "sub_table": st,
            "line_name": line_name,
            "display_name": display,
            "group": group,
            "group_label": group_label(str(group)),
            "order": order,
            "enabled": True,
            "threshold_key": st,
            "route": {
                "group_dir": "space-pouch" if group in ("space-pouch", "paper-bag", "filling") else "space-pouch",
                "slug": slug_from_line_id(str(line_id)),
            },
        }

        if fb.get("deviceAddress") or fb.get("devicePort"):
            entry["frontend"] = {
                "deviceAddress": fb.get("deviceAddress"),
                "devicePort": str(fb.get("devicePort") or ""),
            }

        if dev:
            entry["device"] = {
                "device_name": dev.get("device_name"),
                "ip": dev.get("ip"),
                "port": dev.get("port"),
                "derived_sub_table": get_device_table_name_safe(dev),
                "group_name": dev.get("group_name") or dev.get("description"),
            }

        if include_columns and table.get("columns"):
            cols = []
            for c in table["columns"]:
                name = c.get("name")
                if not name:
                    continue
                custom = c.get("custom_name") or name
                col: Dict[str, Any] = {
                    "name": name,
                    "custom_name": custom,
                    "visible": c.get("visible", True),
                }
                role = infer_role(str(name), str(custom))
                if role:
                    col["role"] = role
                cols.append(col)
            entry["columns"] = cols

        lines.append(entry)

    lines.sort(key=lambda x: (int(x.get("order") or 999), str(x.get("line_id"))))

    return {
        "version": 1,
        "schema": SCHEMA,
        "description": (
            "产线/点位元数据目录（P5）。可作为可选单一源："
            "export 从现网配置生成；validate 校验；sync 默认 dry-run，"
            "显式 --apply 才写回 mapping/阈值桩/fallback JSON 等。"
        ),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": {
            "modbus": str(modbus_path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "fastapi": str(fastapi_path.relative_to(REPO_ROOT)).replace("\\", "/"),
            "frontend_fallback": str(production_lines_ts.relative_to(REPO_ROOT)).replace(
                "\\", "/"
            ),
        },
        "lines": lines,
    }


# ---------------------------------------------------------------------------
# Validate
# ---------------------------------------------------------------------------


class Issues:
    def __init__(self) -> None:
        self.items: List[Tuple[str, str, str]] = []  # level, subject, msg

    def add(self, level: str, subject: str, msg: str) -> None:
        self.items.append((level, subject, msg))

    @property
    def errors(self) -> int:
        return sum(1 for l, _, _ in self.items if l == "ERROR")

    @property
    def warns(self) -> int:
        return sum(1 for l, _, _ in self.items if l == "WARN")


def validate_schema(catalog: dict, issues: Issues) -> None:
    if catalog.get("schema") != SCHEMA and catalog.get("schema") not in (None, ""):
        if not str(catalog.get("schema", "")).startswith("line_catalog/"):
            issues.add("WARN", "schema", f"未知 schema: {catalog.get('schema')}")
    lines = catalog.get("lines")
    if not isinstance(lines, list) or not lines:
        issues.add("ERROR", "lines", "lines 必须为非空数组")
        return

    seen_id: Set[str] = set()
    seen_sub: Set[str] = set()
    seen_name: Set[str] = set()
    for i, line in enumerate(lines):
        if not isinstance(line, dict):
            issues.add("ERROR", f"lines[{i}]", "必须是对象")
            continue
        for req in ("line_id", "sub_table", "line_name"):
            if not line.get(req):
                issues.add("ERROR", f"lines[{i}]", f"缺少必填字段 {req}")
        lid = str(line.get("line_id") or "")
        sub = str(line.get("sub_table") or "")
        lname = str(line.get("line_name") or "")
        if lid:
            if lid in seen_id:
                issues.add("ERROR", lid, "重复 line_id")
            seen_id.add(lid)
        if sub:
            if sub in seen_sub:
                issues.add("ERROR", sub, "重复 sub_table")
            seen_sub.add(sub)
            if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", sub):
                issues.add("ERROR", sub, "sub_table 非法（仅字母数字下划线）")
        if lname:
            if lname in seen_name:
                issues.add("ERROR", lname, "重复 line_name")
            seen_name.add(lname)
        thr = line.get("threshold_key") or sub
        if thr and not re.match(r"^[a-zA-Z0-9_]+$", str(thr)):
            issues.add("WARN", lid or sub, f"threshold_key 可疑: {thr}")
        cols = line.get("columns")
        if cols is not None:
            if not isinstance(cols, list):
                issues.add("ERROR", lid, "columns 必须是数组")
            else:
                names = set()
                for c in cols:
                    n = (c or {}).get("name")
                    if not n:
                        issues.add("ERROR", lid, "column 缺少 name")
                    elif n in names:
                        issues.add("ERROR", lid, f"重复列 name: {n}")
                    else:
                        names.add(n)


def validate_against_live(
    catalog: dict,
    modbus_path: Path,
    fastapi_path: Path,
    production_lines_ts: Path,
    threshold_dir: Path,
    issues: Issues,
) -> None:
    fastapi = load_json(fastapi_path) if fastapi_path.exists() else {}
    modbus = load_json(modbus_path) if modbus_path.exists() else {"devices": []}
    fallback = parse_fallback_lines(production_lines_ts)
    mapping = dict(fastapi.get("line_to_sub_table_mapping") or {})
    tables = {
        t.get("sub_table")
        for t in (fastapi.get("tables") or [])
        if t.get("sub_table")
    }
    fb_by_sub = {str(x.get("subTable")): x for x in fallback}

    cat_lines = catalog.get("lines") or []
    cat_by_sub = {str(l.get("sub_table")): l for l in cat_lines if l.get("sub_table")}
    cat_mapping = {
        str(l["line_name"]): str(l["sub_table"])
        for l in cat_lines
        if l.get("line_name") and l.get("sub_table") and l.get("enabled", True)
    }

    # catalog vs fastapi mapping
    for ln, st in cat_mapping.items():
        if mapping.get(ln) != st:
            if ln not in mapping:
                issues.add(
                    "WARN",
                    ln,
                    f"catalog 有 line_name→{st}，FastAPI mapping 缺失（sync 可补）",
                )
            else:
                issues.add(
                    "ERROR",
                    ln,
                    f"catalog 映射 {ln}→{st} 与 FastAPI {ln}→{mapping.get(ln)} 冲突",
                )
        if st not in tables:
            issues.add(
                "WARN",
                st,
                "catalog 子表不在 FastAPI tables[]（需在配置工具加表或 sync 建桩）",
            )

    for ln, st in mapping.items():
        if ln not in cat_mapping:
            issues.add("WARN", ln, f"FastAPI mapping 有 {ln}→{st}，catalog 无此 line_name")

    # frontend fallback
    for st, line in cat_by_sub.items():
        if not line.get("enabled", True):
            continue
        fb = fb_by_sub.get(st)
        if not fb:
            issues.add(
                "INFO",
                st,
                "前端 FALLBACK 无此 subTable（API 正常时无影响；可 sync 写 fallback JSON）",
            )
        else:
            if fb.get("lineName") and fb.get("lineName") != line.get("line_name"):
                issues.add(
                    "WARN",
                    st,
                    f"FALLBACK lineName={fb.get('lineName')} ≠ catalog {line.get('line_name')}",
                )

    # modbus devices
    for d in modbus.get("devices") or []:
        st = get_device_table_name_safe(d)
        api_st = SUB_TABLE_ALIASES.get(st, st)
        if st in MERGE_SOURCE_SUB_TABLES and (
            api_st in cat_by_sub or "pbp" in cat_by_sub
        ):
            issues.add(
                "INFO",
                str(d.get("device_name")),
                f"合并源设备：采集表 `{st}` → 查询/catalog 用 `{api_st}`（PBP 只暴露合并表，正确）",
            )
            continue
        if api_st not in cat_by_sub and st not in cat_by_sub:
            issues.add(
                "INFO",
                str(d.get("device_name")),
                f"采集设备派生 `{st}` 未出现在 catalog（旁路设备或未入库查询配置）",
            )

    # threshold files
    if threshold_dir.exists():
        for line in cat_lines:
            if not line.get("enabled", True):
                continue
            key = line.get("threshold_key") or line.get("sub_table")
            path = threshold_dir / f"{key}_threshold.json"
            # also accept key.json
            alt = threshold_dir / f"{key}.json"
            if not path.exists() and not alt.exists():
                issues.add(
                    "WARN",
                    str(key),
                    f"缺少阈值文件 {path.name}（sync --apply 可建空桩）",
                )

    # columns: if catalog has columns, compare custom_name lightly
    for line in cat_lines:
        cols = line.get("columns")
        st = line.get("sub_table")
        if not cols or not st:
            continue
        table = next(
            (t for t in (fastapi.get("tables") or []) if t.get("sub_table") == st),
            None,
        )
        if not table:
            continue
        live = {c.get("name"): c for c in (table.get("columns") or []) if c.get("name")}
        for c in cols:
            n = c.get("name")
            if not n:
                continue
            if n not in live:
                issues.add(
                    "INFO",
                    f"{st}.{n}",
                    "catalog 列在 FastAPI table 中不存在",
                )
            else:
                lc = live[n].get("custom_name")
                cc = c.get("custom_name")
                if lc and cc and lc != cc:
                    issues.add(
                        "INFO",
                        f"{st}.{n}",
                        f"显示名不同: catalog=`{cc}` live=`{lc}`（--with-columns 可同步）",
                    )


def run_contract_check(issues: Issues) -> int:
    """可选跑 P0 契约脚本，把 ERROR/WARN 摘要记入 issues。"""
    try:
        sys.path.insert(0, str(REPO_ROOT / "tools"))
        import check_system_contract as csc  # type: ignore
    except Exception as exc:
        issues.add("WARN", "contract", f"无法导入 check_system_contract: {exc}")
        return 0
    # 直接调用其主逻辑太重；用 subprocess 更安全
    import subprocess

    r = subprocess.run(
        [sys.executable, str(REPO_ROOT / "tools" / "check_system_contract.py")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if r.returncode != 0:
        issues.add(
            "WARN",
            "contract",
            f"check_system_contract 退出码 {r.returncode}（详见 tools/reports/）",
        )
    else:
        issues.add("INFO", "contract", "check_system_contract 通过（ERROR=0）")
    return r.returncode


# ---------------------------------------------------------------------------
# Sync
# ---------------------------------------------------------------------------


def compute_sync_plan(
    catalog: dict,
    fastapi_path: Path,
    threshold_dir: Path,
    with_columns: bool,
) -> dict:
    """返回将执行的变更描述（不写盘）。"""
    fastapi = load_json(fastapi_path) if fastapi_path.exists() else {
        "line_to_sub_table_mapping": {},
        "tables": [],
    }
    plan: Dict[str, Any] = {
        "mapping_add": [],
        "mapping_change": [],
        "mapping_remove_candidates": [],
        "threshold_create": [],
        "column_custom_name_updates": [],
        "fallback_json": None,
        "scaffold_hints": [],
    }

    mapping = dict(fastapi.get("line_to_sub_table_mapping") or {})
    cat_mapping = {
        str(l["line_name"]): str(l["sub_table"])
        for l in catalog.get("lines") or []
        if l.get("enabled", True) and l.get("line_name") and l.get("sub_table")
    }

    for ln, st in cat_mapping.items():
        if ln not in mapping:
            plan["mapping_add"].append({"line_name": ln, "sub_table": st})
        elif mapping[ln] != st:
            plan["mapping_change"].append(
                {"line_name": ln, "from": mapping[ln], "to": st}
            )

    for ln, st in mapping.items():
        if ln not in cat_mapping:
            plan["mapping_remove_candidates"].append({"line_name": ln, "sub_table": st})

    for line in catalog.get("lines") or []:
        if not line.get("enabled", True):
            continue
        key = line.get("threshold_key") or line.get("sub_table")
        path = threshold_dir / f"{key}_threshold.json"
        if not path.exists() and not (threshold_dir / f"{key}.json").exists():
            plan["threshold_create"].append(str(path.relative_to(REPO_ROOT)).replace("\\", "/"))

        route = line.get("route") or {}
        slug = route.get("slug") or slug_from_line_id(str(line.get("line_id")))
        group_dir = route.get("group_dir") or "space-pouch"
        page = (
            REPO_ROOT
            / "vue-vben-admin-5.5.9"
            / "apps"
            / "web-ele"
            / "src"
            / "views"
            / "production"
            / group_dir
            / slug
            / "index.vue"
        )
        if not page.exists():
            plan["scaffold_hints"].append(
                {
                    "cmd": (
                        f'uv run python tools/scaffold_line_page.py '
                        f'--line-name "{line.get("line_name")}" '
                        f'--threshold-key {key} --slug {slug} '
                        f'--group-label {line.get("group_label") or "产线"} '
                        f'--group-dir {group_dir}'
                    ),
                    "page": str(page.relative_to(REPO_ROOT)).replace("\\", "/"),
                }
            )

        if with_columns and line.get("columns"):
            st = line["sub_table"]
            table = next(
                (t for t in (fastapi.get("tables") or []) if t.get("sub_table") == st),
                None,
            )
            if not table:
                continue
            live = {
                c.get("name"): c for c in (table.get("columns") or []) if c.get("name")
            }
            for c in line["columns"]:
                n = c.get("name")
                if not n or n not in live:
                    continue
                if c.get("custom_name") and live[n].get("custom_name") != c.get(
                    "custom_name"
                ):
                    plan["column_custom_name_updates"].append(
                        {
                            "sub_table": st,
                            "name": n,
                            "from": live[n].get("custom_name"),
                            "to": c.get("custom_name"),
                        }
                    )
                if "visible" in c and live[n].get("visible") != c.get("visible"):
                    plan["column_custom_name_updates"].append(
                        {
                            "sub_table": st,
                            "name": n,
                            "field": "visible",
                            "from": live[n].get("visible"),
                            "to": c.get("visible"),
                        }
                    )

    # fallback json content preview
    plan["fallback_json"] = build_fallback_json(catalog)
    return plan


def build_fallback_json(catalog: dict) -> List[dict]:
    rows = []
    for line in sorted(
        catalog.get("lines") or [],
        key=lambda x: int(x.get("order") or 999),
    ):
        if not line.get("enabled", True):
            continue
        fe = line.get("frontend") or {}
        rows.append(
            {
                "displayName": line.get("display_name") or str(line.get("line_name", "")).rstrip("#"),
                "lineName": line.get("line_name"),
                "subTable": line.get("sub_table"),
                "lineId": line.get("line_id") or line.get("sub_table"),
                "deviceAddress": fe.get("deviceAddress"),
                "devicePort": fe.get("devicePort"),
                "group": line.get("group") or "other",
                "order": line.get("order") or 0,
                "enabled": True,
            }
        )
    return rows


def apply_sync(
    catalog: dict,
    fastapi_path: Path,
    threshold_dir: Path,
    fallback_json_path: Path,
    with_columns: bool,
    plan: dict,
) -> List[str]:
    """执行写盘，返回已改路径列表。"""
    written: List[str] = []
    fastapi = load_json(fastapi_path)
    mapping = dict(fastapi.get("line_to_sub_table_mapping") or {})

    changed_mapping = False
    for item in plan["mapping_add"]:
        mapping[item["line_name"]] = item["sub_table"]
        changed_mapping = True
    for item in plan["mapping_change"]:
        mapping[item["line_name"]] = item["to"]
        changed_mapping = True
    # 不自动删除 mapping_remove_candidates（安全）

    if changed_mapping:
        bak = backup_file(fastapi_path)
        fastapi["line_to_sub_table_mapping"] = mapping
        fastapi["last_modified"] = datetime.now().isoformat(timespec="seconds")
        dump_json(fastapi_path, fastapi)
        written.append(str(fastapi_path.relative_to(REPO_ROOT)))
        if bak:
            written.append(f"  backup: {bak.name}")

    if with_columns and plan["column_custom_name_updates"]:
        fastapi = load_json(fastapi_path)
        tables = fastapi.get("tables") or []
        by_sub = {t.get("sub_table"): t for t in tables}
        touched = False
        for u in plan["column_custom_name_updates"]:
            t = by_sub.get(u["sub_table"])
            if not t:
                continue
            for c in t.get("columns") or []:
                if c.get("name") != u["name"]:
                    continue
                field = u.get("field") or "custom_name"
                if field == "visible":
                    c["visible"] = u["to"]
                else:
                    c["custom_name"] = u["to"]
                touched = True
        if touched:
            if "backup:" not in " ".join(written):
                bak = backup_file(fastapi_path)
                if bak:
                    written.append(f"  backup: {bak.name}")
            fastapi["last_modified"] = datetime.now().isoformat(timespec="seconds")
            dump_json(fastapi_path, fastapi)
            if str(fastapi_path.relative_to(REPO_ROOT)) not in written:
                written.append(str(fastapi_path.relative_to(REPO_ROOT)))

    threshold_dir.mkdir(parents=True, exist_ok=True)
    for rel in plan["threshold_create"]:
        path = REPO_ROOT / rel
        if path.exists():
            continue
        empty = {
            "line": path.stem.replace("_threshold", ""),
            "configs": [],
            "note": "由 catalog_tool sync --apply 创建的空阈值桩，请在 GUI 中配置",
        }
        dump_json(path, empty)
        written.append(rel)

    # always write fallback snapshot JSON (safe, non-runtime unless FE chooses to import)
    bak = backup_file(fallback_json_path) if fallback_json_path.exists() else None
    dump_json(fallback_json_path, {
        "version": 1,
        "schema": "line_catalog_fallback/v1",
        "description": "由 catalog sync 生成的前端 FALLBACK 快照；production-lines.ts 可对照，不自动改 TS",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "lines": plan["fallback_json"],
    })
    written.append(str(fallback_json_path.relative_to(REPO_ROOT)).replace("\\", "/"))
    if bak:
        written.append(f"  backup: {bak.name}")

    return written


def print_plan(plan: dict, apply: bool) -> None:
    mode = "APPLY" if apply else "DRY-RUN"
    print(f"=== catalog sync [{mode}] ===")
    print(f"mapping add   : {len(plan['mapping_add'])}")
    for x in plan["mapping_add"]:
        print(f"  + {x['line_name']} → {x['sub_table']}")
    print(f"mapping change: {len(plan['mapping_change'])}")
    for x in plan["mapping_change"]:
        print(f"  ~ {x['line_name']}: {x['from']} → {x['to']}")
    print(f"mapping extra in live (不会自动删除): {len(plan['mapping_remove_candidates'])}")
    for x in plan["mapping_remove_candidates"]:
        print(f"  ? {x['line_name']} → {x['sub_table']}")
    print(f"threshold stubs: {len(plan['threshold_create'])}")
    for x in plan["threshold_create"]:
        print(f"  + {x}")
    print(f"column updates: {len(plan['column_custom_name_updates'])}")
    for x in plan["column_custom_name_updates"][:20]:
        print(f"  ~ {x.get('sub_table')}.{x.get('name')}: {x.get('from')} → {x.get('to')}")
    if len(plan["column_custom_name_updates"]) > 20:
        print(f"  ... +{len(plan['column_custom_name_updates']) - 20} more")
    print(f"scaffold missing pages: {len(plan['scaffold_hints'])}")
    for x in plan["scaffold_hints"]:
        print(f"  ! {x['page']}")
        print(f"    {x['cmd']}")
    print(f"fallback JSON lines: {len(plan['fallback_json'] or [])}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def cmd_export(args: argparse.Namespace) -> int:
    catalog = build_catalog_from_live(
        Path(args.modbus),
        Path(args.fastapi),
        Path(args.production_lines),
        include_columns=not args.no_columns,
    )
    out = Path(args.catalog)
    dump_json(out, catalog)
    print(f"wrote {out.relative_to(REPO_ROOT)} ({len(catalog.get('lines') or [])} lines)")
    if not args.no_columns:
        ncols = sum(len(l.get("columns") or []) for l in catalog["lines"])
        print(f"  columns total: {ncols}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    path = Path(args.catalog)
    if not path.exists():
        print(f"ERROR: catalog 不存在: {path}", file=sys.stderr)
        print("  先运行: uv run python tools/catalog_tool.py export", file=sys.stderr)
        return 2
    catalog = load_json(path)
    issues = Issues()
    validate_schema(catalog, issues)
    validate_against_live(
        catalog,
        Path(args.modbus),
        Path(args.fastapi),
        Path(args.production_lines),
        Path(args.threshold_dir),
        issues,
    )
    if not args.skip_contract:
        run_contract_check(issues)

    for level, subject, msg in issues.items:
        print(f"[{level:5}] {subject}: {msg}")
    print(
        f"\nsummary: ERROR={issues.errors} WARN={issues.warns} "
        f"INFO={sum(1 for l,_,__ in issues.items if l=='INFO')} total={len(issues.items)}"
    )
    return 1 if issues.errors else 0


def cmd_sync(args: argparse.Namespace) -> int:
    path = Path(args.catalog)
    if not path.exists():
        print(f"ERROR: catalog 不存在: {path}", file=sys.stderr)
        return 2
    catalog = load_json(path)
    issues = Issues()
    validate_schema(catalog, issues)
    if issues.errors:
        for level, subject, msg in issues.items:
            if level == "ERROR":
                print(f"[ERROR] {subject}: {msg}", file=sys.stderr)
        print("schema 有 ERROR，拒绝 sync", file=sys.stderr)
        return 1

    plan = compute_sync_plan(
        catalog,
        Path(args.fastapi),
        Path(args.threshold_dir),
        with_columns=args.with_columns,
    )
    print_plan(plan, apply=args.apply)

    if not args.apply:
        print("\n未写入任何文件。确认后加 --apply；列显示名同步再加 --with-columns")
        return 0

    written = apply_sync(
        catalog,
        Path(args.fastapi),
        Path(args.threshold_dir),
        Path(args.fallback_json),
        with_columns=args.with_columns,
        plan=plan,
    )
    print("\nwritten:")
    for w in written:
        print(f"  {w}")
    print("\n建议: uv run python tools/check_system_contract.py -v")
    print("      uv run python tools/catalog_tool.py validate")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="P5 line catalog tool")
    p.add_argument(
        "--catalog",
        default=str(DEFAULT_CATALOG),
        help="catalog JSON 路径（默认 config/line_catalog.json）",
    )
    p.add_argument("--modbus", default=str(DEFAULT_MODBUS))
    p.add_argument("--fastapi", default=str(DEFAULT_FASTAPI))
    p.add_argument("--production-lines", default=str(DEFAULT_PRODUCTION_LINES_TS))
    p.add_argument("--threshold-dir", default=str(DEFAULT_THRESHOLD_DIR))
    p.add_argument("--fallback-json", default=str(DEFAULT_FALLBACK_JSON))

    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("export", help="从现网配置导出 catalog")
    e.add_argument(
        "--no-columns",
        action="store_true",
        help="不导出 columns（仅产线元数据）",
    )
    e.set_defaults(func=cmd_export)

    v = sub.add_parser("validate", help="校验 catalog schema 与三端差异")
    v.add_argument(
        "--skip-contract",
        action="store_true",
        help="不调用 check_system_contract",
    )
    v.set_defaults(func=cmd_validate)

    s = sub.add_parser("sync", help="按 catalog 同步（默认 dry-run）")
    s.add_argument(
        "--apply",
        action="store_true",
        help="真正写文件（先备份）",
    )
    s.add_argument(
        "--with-columns",
        action="store_true",
        help="同步 columns 的 custom_name/visible 到 db_query_config",
    )
    s.set_defaults(func=cmd_sync)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
