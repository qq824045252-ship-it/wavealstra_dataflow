#!/usr/bin/env python3
"""系统契约对齐检查（只读）。

覆盖：
  - Modbus 采集配置 vs FastAPI db_query_config（复用字段一致性逻辑）
  - line_to_sub_table_mapping 完整性
  - 前端 production-lines.ts / extractLineName 硬编码
  - threshold_configs / report_config 产线覆盖

不修改任何配置或数据库。有 ERROR 时退出码为 1。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
MODBUS_ROOT = REPO_ROOT / "ModbusToDB"
FASTAPI_ROOT = REPO_ROOT / "Fastapi"
WEB_ELE = REPO_ROOT / "vue-vben-admin-5.5.9" / "apps" / "web-ele"

if str(MODBUS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODBUS_ROOT))
if str(MODBUS_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(MODBUS_ROOT / "tools"))

DEFAULT_MODBUS = MODBUS_ROOT / "modbus_config.json"
DEFAULT_FASTAPI = FASTAPI_ROOT / "db_query_config.json"
DEFAULT_REPORT = FASTAPI_ROOT / "report_config.json"
DEFAULT_THRESHOLD_DIR = FASTAPI_ROOT / "threshold_configs"
DEFAULT_PRODUCTION_LINES_TS = WEB_ELE / "src" / "config" / "production-lines.ts"
DEFAULT_PRODUCTION_API_TS = WEB_ELE / "src" / "api" / "production.ts"


@dataclass
class Issue:
    level: str  # ERROR | WARN | INFO
    category: str
    subject: str
    message: str


@dataclass
class Report:
    issues: List[Issue] = field(default_factory=list)

    def add(self, level: str, category: str, subject: str, message: str) -> None:
        self.issues.append(Issue(level, category, subject, message))

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "ERROR")

    @property
    def warn_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "WARN")


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def parse_production_lines_ts(path: Path) -> List[dict]:
    """从 production-lines.ts 粗解析产线对象列表。

    兼容：
    - export const PRODUCTION_LINES = [...]
    - export const FALLBACK_PRODUCTION_LINES = [...]
    - export let PRODUCTION_LINES = [...FALLBACK...]（解析 FALLBACK）
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    # 优先 FALLBACK（静态完整表），否则 PRODUCTION_LINES 数组字面量
    m = re.search(
        r"export\s+const\s+FALLBACK_PRODUCTION_LINES[^=]*=\s*\[(.*?)\];",
        text,
        re.DOTALL,
    )
    if not m:
        m = re.search(
            r"export\s+const\s+PRODUCTION_LINES[^=]*=\s*\[(.*?)\];",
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
        for key in ("displayName", "lineName", "subTable", "deviceAddress", "devicePort", "order"):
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


def parse_extract_line_name_map(path: Path) -> Dict[str, str]:
    """从 production.ts 的 extractLineName 解析 sub_table → lineName 硬编码。"""
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    start = text.find("function extractLineName")
    if start < 0:
        return {}
    # 取函数起至下一个顶层 function/export async function
    rest = text[start:]
    end_m = re.search(r"\n(?:export\s+)?(?:async\s+)?function\s+\w+", rest[10:])
    body = rest[: end_m.start() + 10] if end_m else rest[:2500]
    mapping: Dict[str, str] = {}
    # if (subTable === 'x') return 'Y'
    # if (subTable === 'x' || subTable === 'y') return 'Y'
    for m in re.finditer(
        r"if\s*\(([^)]+)\)\s*return\s*['\"]([^'\"]+)['\"]",
        body,
    ):
        cond, ret = m.group(1), m.group(2)
        for sm in re.finditer(r"subTable\s*===\s*['\"]([^'\"]+)['\"]", cond):
            mapping[sm.group(1)] = ret
    return mapping


def check_mapping_and_tables(fastapi_cfg: dict, report: Report) -> Tuple[Dict[str, str], Set[str]]:
    mapping: Dict[str, str] = dict(fastapi_cfg.get("line_to_sub_table_mapping") or {})
    tables = {
        t.get("sub_table")
        for t in fastapi_cfg.get("tables", [])
        if t.get("sub_table")
    }
    for line_name, sub in mapping.items():
        if sub not in tables:
            report.add(
                "ERROR",
                "mapping",
                line_name,
                f"line_to_sub_table_mapping 指向的子表 `{sub}` 不在 tables[] 中",
            )
    for sub in tables:
        if sub in ("alerts", "system_monitor", "modbus_monitor"):
            continue
        # 合并表等可能不在 mapping 的 value 里
        if sub not in mapping.values() and not str(sub).endswith("_merged"):
            report.add(
                "WARN",
                "mapping",
                sub,
                f"tables 中的子表 `{sub}` 未被 line_to_sub_table_mapping 引用",
            )
    if not mapping:
        report.add("ERROR", "mapping", "-", "line_to_sub_table_mapping 为空或不存在")
    return mapping, tables


def check_modbus_vs_fastapi_fields(
    modbus_path: Path,
    fastapi_path: Path,
    report: Report,
) -> None:
    try:
        import check_field_consistency as cfc
    except ImportError as exc:
        report.add("WARN", "modbus_fields", "-", f"无法导入 check_field_consistency: {exc}")
        return

    try:
        modbus_cfg = load_json(modbus_path)
        fastapi_cfg = load_json(fastapi_path)
    except Exception as exc:
        report.add("ERROR", "modbus_fields", "-", f"读取配置失败: {exc}")
        return

    aliases = cfc.merge_aliases(None)
    modbus_schemas = cfc.extract_modbus_schemas(modbus_cfg, aliases)
    fastapi_schemas = cfc.extract_fastapi_schemas(fastapi_cfg)
    inner = cfc.CompareReport()
    for _st, schema in modbus_schemas.items():
        api_key = schema.fastapi_sub_table
        cfc.compare_modbus_vs_fastapi(schema, fastapi_schemas.get(api_key), inner)

    # P3：技术键稳定性 / 显示名差异
    cfc.check_register_naming_and_display(
        modbus_cfg,
        fastapi_schemas,
        aliases,
        inner,
        verbose_display=False,
    )

    for issue in inner.issues:
        # 映射到统一 Report
        level = issue.level if issue.level in ("ERROR", "WARN", "INFO") else "WARN"
        report.add(level, f"fields.{issue.category}", issue.sub_table, issue.message)

    # 采集派生表是否被 FastAPI 覆盖（合并源 pbp1/pbp2 别名到 pbp 后应命中）
    for st, schema in modbus_schemas.items():
        api_key = schema.fastapi_sub_table
        if api_key not in fastapi_schemas and api_key not in cfc.SYSTEM_SUB_TABLES:
            report.add(
                "WARN",
                "modbus_coverage",
                schema.device_name,
                f"采集设备派生子表 `{st}`→`{api_key}` 在 FastAPI tables 中无条目"
                + (
                    "（合并源应配置别名到目标表，如 pbp1/pbp2→pbp）"
                    if st in getattr(cfc, "MERGE_SOURCE_SUB_TABLES", ())
                    else ""
                ),
            )
        elif (
            st != api_key
            and st in getattr(cfc, "MERGE_SOURCE_SUB_TABLES", ())
            and api_key in fastapi_schemas
        ):
            report.add(
                "INFO",
                "modbus_coverage",
                schema.device_name,
                f"合并源设备：采集表 `{st}`，查询只暴露 `{api_key}`（正确）",
            )

    # PBP 合并规则：有 PBP1+PBP2 设备时，table_merger 宜配置 pbp1+pbp2→pbp
    try:
        modbus_cfg = load_json(modbus_path)
        devices = modbus_cfg.get("devices") or []
        derived = set()
        for dev in devices:
            try:
                derived.add(cfc.get_device_table_name(dev))
            except Exception:
                pass
        merger = modbus_cfg.get("table_merger") or {}
        merges = merger.get("merges") or []
        if "pbp1" in derived and "pbp2" in derived:
            has_pbp_merge = False
            for m in merges:
                if not m.get("enabled", True):
                    continue
                s1 = str(m.get("source_table1") or "").lower()
                s2 = str(m.get("source_table2") or "").lower()
                tgt = str(m.get("target_table") or "").lower()
                if {s1, s2} == {"pbp1", "pbp2"} and tgt == "pbp":
                    has_pbp_merge = True
                    break
            if not has_pbp_merge:
                report.add(
                    "WARN",
                    "table_merger",
                    "pbp",
                    "存在 PBP1/PBP2 设备，但 table_merger.merges 中无 enabled 的 "
                    "pbp1+pbp2→pbp；查询侧仅有 pbp 时合并任务需配置，否则 pbp 可能无合并数据",
                )
            else:
                report.add(
                    "INFO",
                    "table_merger",
                    "pbp",
                    "已配置 PBP1+PBP2→pbp 表合并（查询侧只暴露 pbp，正确）",
                )
    except Exception as exc:
        report.add("INFO", "table_merger", "-", f"未能检查 table_merger: {exc}")


def check_frontend_lines(
    mapping: Dict[str, str],
    production_lines_ts: Path,
    production_api_ts: Path,
    report: Report,
) -> None:
    fe_lines = parse_production_lines_ts(production_lines_ts)
    if not production_lines_ts.exists():
        report.add("WARN", "frontend", str(production_lines_ts), "production-lines.ts 不存在，跳过")
    elif not fe_lines:
        report.add(
            "WARN",
            "frontend",
            str(production_lines_ts),
            "未能解析 PRODUCTION_LINES（格式变化时需更新解析器）",
        )
    else:
        fe_by_sub = {str(x.get("subTable")): x for x in fe_lines if x.get("subTable")}
        fe_by_line = {str(x.get("lineName")): x for x in fe_lines if x.get("lineName")}
        for line_name, sub in mapping.items():
            if line_name not in fe_by_line and sub not in fe_by_sub:
                report.add(
                    "ERROR",
                    "frontend.production_lines",
                    line_name,
                    f"后端 mapping `{line_name}`→`{sub}` 在 production-lines.ts 中未找到",
                )
            else:
                entry = fe_by_line.get(line_name) or fe_by_sub.get(sub) or {}
                if entry.get("subTable") and entry.get("subTable") != sub:
                    report.add(
                        "ERROR",
                        "frontend.production_lines",
                        line_name,
                        f"subTable 不一致: 后端 `{sub}` vs 前端 `{entry.get('subTable')}`",
                    )
                if entry.get("lineName") and entry.get("lineName") != line_name:
                    report.add(
                        "WARN",
                        "frontend.production_lines",
                        line_name,
                        f"lineName 不一致: 后端 `{line_name}` vs 前端 `{entry.get('lineName')}`",
                    )
        for entry in fe_lines:
            ln = entry.get("lineName")
            st = entry.get("subTable")
            if ln and ln not in mapping:
                report.add(
                    "WARN",
                    "frontend.production_lines",
                    str(ln),
                    "前端有该 lineName，后端 line_to_sub_table_mapping 无此键",
                )
            if st and st not in mapping.values():
                report.add(
                    "WARN",
                    "frontend.production_lines",
                    str(st),
                    "前端 subTable 不在后端 mapping 的 value 中",
                )

    # extractLineName 硬编码
    hard = parse_extract_line_name_map(production_api_ts)
    if not hard:
        report.add(
            "INFO",
            "frontend.extractLineName",
            "-",
            "未解析到 extractLineName 硬编码（可能已改为 API 驱动）",
        )
    else:
        for sub, line_name in hard.items():
            # 旧设备地址映射可 INFO
            if sub.startswith("d_"):
                report.add(
                    "INFO",
                    "frontend.extractLineName",
                    sub,
                    f"遗留设备地址映射 → {line_name}",
                )
                continue
            expected = None
            for ln, st in mapping.items():
                if st == sub:
                    expected = ln
                    break
            if expected is None:
                report.add(
                    "WARN",
                    "frontend.extractLineName",
                    sub,
                    f"硬编码 `{sub}`→`{line_name}` 在后端 mapping 中无对应子表",
                )
            elif expected != line_name:
                # 允许仅差末尾 #（如 PBP vs PBP#）记 WARN，其余 ERROR
                if expected.rstrip("#") == line_name.rstrip("#"):
                    report.add(
                        "WARN",
                        "frontend.extractLineName",
                        sub,
                        f"硬编码 `{line_name}` 与后端 `{expected}` 仅 # 后缀不同",
                    )
                else:
                    report.add(
                        "ERROR",
                        "frontend.extractLineName",
                        sub,
                        f"硬编码返回 `{line_name}`，后端 mapping 为 `{expected}`",
                    )


def check_thresholds(mapping: Dict[str, str], threshold_dir: Path, report: Report) -> None:
    if not threshold_dir.exists():
        report.add("WARN", "threshold", str(threshold_dir), "threshold_configs 目录不存在")
        return
    files = list(threshold_dir.glob("*_threshold.json")) + list(threshold_dir.glob("*.json"))
    files = sorted(set(files))
    # 期望：每个 mapping value 有 {sub}_threshold.json
    present_stems = {p.stem.replace("_threshold", "") for p in files if p.stem.endswith("_threshold") or True}
    # normalize: cp5_1_threshold -> cp5_1
    file_subs: Set[str] = set()
    for p in files:
        name = p.stem
        if name.endswith("_threshold"):
            file_subs.add(name[: -len("_threshold")])
        else:
            file_subs.add(name)

    for _line, sub in mapping.items():
        if sub not in file_subs:
            report.add(
                "WARN",
                "threshold",
                sub,
                f"未找到阈值文件（期望如 `{sub}_threshold.json`）",
            )


def check_report_config(mapping: Dict[str, str], report_path: Path, report: Report) -> None:
    if not report_path.exists():
        report.add("WARN", "report", str(report_path), "report_config.json 不存在")
        return
    try:
        cfg = load_json(report_path)
    except Exception as exc:
        report.add("ERROR", "report", str(report_path), f"无法解析: {exc}")
        return

    # production_lines 可能是 dict 或 list
    pl = cfg.get("production_lines")
    report_keys: Set[str] = set()
    if isinstance(pl, dict):
        report_keys = set(pl.keys())
    elif isinstance(pl, list):
        for item in pl:
            if isinstance(item, dict):
                for k in ("id", "line", "name", "sub_table", "key"):
                    if item.get(k):
                        report_keys.add(str(item[k]))
            elif isinstance(item, str):
                report_keys.add(item)

    if not report_keys:
        report.add("INFO", "report", "-", "report_config 中未识别到 production_lines 键集合")
        return

    # 允许用 line_name 或 sub_table 作为键
    mapping_line = set(mapping.keys())
    mapping_sub = set(mapping.values())
    for line, sub in mapping.items():
        if line not in report_keys and sub not in report_keys:
            # 宽松：部分键可能是 cp5_1 风格去 # 
            line_alt = line.replace("#", "").replace("-", "_").lower()
            if not any(
                k.replace("#", "").replace("-", "_").lower() in (line_alt, sub.lower())
                for k in report_keys
            ):
                report.add(
                    "WARN",
                    "report",
                    line,
                    f"报表配置可能未覆盖产线 `{line}` / 子表 `{sub}`",
                )


def print_report(report: Report, *, verbose: bool) -> None:
    print("=" * 72)
    print("系统契约对齐检查报告（只读）")
    print(f"时间: {datetime.now().isoformat(timespec='seconds')}")
    print("=" * 72)
    errors = [i for i in report.issues if i.level == "ERROR"]
    warns = [i for i in report.issues if i.level == "WARN"]
    infos = [i for i in report.issues if i.level == "INFO"]

    def group(title: str, items: List[Issue]) -> None:
        if not items:
            return
        print(f"\n--- {title} ({len(items)}) ---")
        for it in items:
            print(f"[{it.level}] [{it.category}] {it.subject}: {it.message}")

    if not report.issues:
        print("\n✅ 未发现不一致项\n")
        return

    group("错误 ERROR", errors)
    group("警告 WARN", warns)
    if verbose:
        group("信息 INFO", infos)
    print(
        f"\n汇总: ERROR={report.error_count}, WARN={report.warn_count}, INFO={len(infos)}"
    )
    if report.error_count:
        print("结果: 失败（存在 ERROR）")
    else:
        print("结果: 通过（无 ERROR，请关注 WARN）")


def write_markdown(report: Report, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# 系统契约对齐报告",
        f"",
        f"- 时间: {datetime.now().isoformat(timespec='seconds')}",
        f"- ERROR: {report.error_count}",
        f"- WARN: {report.warn_count}",
        f"",
    ]
    for level in ("ERROR", "WARN", "INFO"):
        items = [i for i in report.issues if i.level == level]
        if not items:
            continue
        lines.append(f"## {level} ({len(items)})")
        lines.append("")
        for it in items:
            lines.append(f"- **[{it.category}]** `{it.subject}`: {it.message}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告已写入: {path}")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="系统契约对齐检查（只读）")
    parser.add_argument("--modbus-config", type=Path, default=DEFAULT_MODBUS)
    parser.add_argument("--fastapi-config", type=Path, default=DEFAULT_FASTAPI)
    parser.add_argument("--report-config", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--threshold-dir", type=Path, default=DEFAULT_THRESHOLD_DIR)
    parser.add_argument("--production-lines-ts", type=Path, default=DEFAULT_PRODUCTION_LINES_TS)
    parser.add_argument("--production-api-ts", type=Path, default=DEFAULT_PRODUCTION_API_TS)
    parser.add_argument(
        "--md-out",
        type=Path,
        default=None,
        help="写出 Markdown 报告路径（默认 tools/reports/contract_check_<ts>.md）",
    )
    parser.add_argument("--no-md", action="store_true", help="不写 Markdown 报告")
    parser.add_argument("--verbose", "-v", action="store_true")
    parser.add_argument(
        "--skip-field-depth",
        action="store_true",
        help="跳过 Modbus↔FastAPI 列级深度对比（仅 mapping/前端/阈值/报表）",
    )
    args = parser.parse_args(argv)

    report = Report()

    if not args.fastapi_config.exists():
        print(f"ERROR: FastAPI 配置不存在: {args.fastapi_config}", file=sys.stderr)
        return 2

    fastapi_cfg = load_json(args.fastapi_config)
    mapping, _tables = check_mapping_and_tables(fastapi_cfg, report)

    if not args.skip_field_depth:
        if args.modbus_config.exists():
            check_modbus_vs_fastapi_fields(args.modbus_config, args.fastapi_config, report)
        else:
            report.add("WARN", "modbus_fields", str(args.modbus_config), "采集配置不存在，跳过字段深度对比")

    check_frontend_lines(
        mapping, args.production_lines_ts, args.production_api_ts, report
    )
    check_thresholds(mapping, args.threshold_dir, report)
    check_report_config(mapping, args.report_config, report)

    print_report(report, verbose=args.verbose)

    if not args.no_md:
        out = args.md_out
        if out is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            out = REPO_ROOT / "tools" / "reports" / f"contract_check_{ts}.md"
        write_markdown(report, out)

    return 1 if report.error_count else 0


if __name__ == "__main__":
    sys.exit(main())
