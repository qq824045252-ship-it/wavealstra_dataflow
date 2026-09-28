#!/usr/bin/env python3
"""只读校验：Modbus JSON 字段名 ↔ TDengine 列 ↔ FastAPI db_query_config。

不修改任何配置或数据库，仅输出差异报告。
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
MODBUS_ROOT = TOOLS_DIR.parent
REPO_ROOT = MODBUS_ROOT.parent

if str(MODBUS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODBUS_ROOT))

from modbus_collector.database import (  # noqa: E402
    build_tdengine_fields,
    generate_template_id,
    get_device_table_name,
)

DEFAULT_MODBUS_CONFIG = MODBUS_ROOT / "modbus_config.json"
DEFAULT_FASTAPI_CONFIG = REPO_ROOT / "Fastapi" / "db_query_config.json"

# Modbus 派生子表 → FastAPI 查询子表（只读对照，不改名）
# PBP：PBP1 + PBP2 合并为 pbp；网页/API 只查 pbp，不应要求 tables 里再有 pbp1/pbp2
DEFAULT_SUB_TABLE_ALIASES: Dict[str, str] = {
    "pbp1": "pbp",
    "pbp2": "pbp",
}

# 合并源表：采集侧独立子表，查询侧只暴露 target；字段对比时 FastAPI「多列」属正常
MERGE_SOURCE_SUB_TABLES = frozenset({"pbp1", "pbp2"})

SYSTEM_SUB_TABLES = frozenset({"alerts", "system_monitor", "modbus_monitor"})

# TDengine STABLE TAGS（出现在 FastAPI columns 中，但不在 Modbus 数据列 / INSERT 里）
TDENGINE_TAG_COLUMNS = frozenset(
    {
        "device_id",
        "ip_addr",
        "port_num",
        "device_name",
        "device_type",
        "location",
        "description",
        "manufacturer",
        "model",
        "protocol",
        "group_name",
    }
)


@dataclass
class ModbusDeviceSchema:
    device_name: str
    ip: str
    port: int
    sub_table: str
    fastapi_sub_table: str
    template_id: str
    columns_ordered: List[str]
    data_columns_ordered: List[str]

    @property
    def device_key(self) -> str:
        return f"{self.ip}:{self.port}"


@dataclass
class FastAPITableSchema:
    sub_table: str
    database_name: str
    super_table: str
    columns_ordered: List[str]
    data_columns_ordered: List[str]
    visible_columns: List[str]
    all_names: Set[str]
    visible_names: Set[str]
    tag_columns: List[str]
    # name -> custom_name（显示名，可与采集 description 不同）
    custom_names: Dict[str, str] = field(default_factory=dict)


@dataclass
class CompareIssue:
    level: str  # ERROR | WARN | INFO
    category: str
    sub_table: str
    message: str


@dataclass
class CompareReport:
    issues: List[CompareIssue] = field(default_factory=list)

    def add(self, level: str, category: str, sub_table: str, message: str) -> None:
        self.issues.append(CompareIssue(level, category, sub_table, message))

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "ERROR")

    @property
    def warn_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "WARN")


def parse_data_columns(registers: Sequence[dict], batch_config: Optional[dict]) -> List[str]:
    fields_sql = build_tdengine_fields(registers, batch_config)
    if not fields_sql.strip():
        return []
    return [part.strip().split()[0] for part in fields_sql.split(",") if part.strip()]


def extract_modbus_schemas(
    config: dict,
    sub_table_aliases: Dict[str, str],
) -> Dict[str, ModbusDeviceSchema]:
    """key = modbus 派生子表名（get_device_table_name）"""
    schemas: Dict[str, ModbusDeviceSchema] = {}
    for dev in config.get("devices", []):
        registers = dev.get("registers", [])
        batch_config = dev.get("batch_number_generator", {})
        sub_table = get_device_table_name(dev)
        data_cols = parse_data_columns(registers, batch_config)
        schemas[sub_table] = ModbusDeviceSchema(
            device_name=str(dev.get("device_name") or sub_table),
            ip=str(dev.get("ip", "")),
            port=int(dev.get("port", 502)),
            sub_table=sub_table,
            fastapi_sub_table=sub_table_aliases.get(sub_table, sub_table),
            template_id=generate_template_id(registers),
            columns_ordered=["ts", *data_cols],
            data_columns_ordered=data_cols,
        )
    return schemas


def extract_fastapi_schemas(config: dict) -> Dict[str, FastAPITableSchema]:
    schemas: Dict[str, FastAPITableSchema] = {}
    for table in config.get("tables", []):
        sub_table = table.get("sub_table")
        if not sub_table:
            continue
        columns = table.get("columns", [])
        names = [c.get("name") for c in columns if c.get("name")]
        visible = [c.get("name") for c in columns if c.get("name") and c.get("visible", True)]
        tags = [n for n in names if n in TDENGINE_TAG_COLUMNS]
        data_names = [n for n in names if n not in TDENGINE_TAG_COLUMNS]
        custom_names: Dict[str, str] = {}
        for c in columns:
            n = c.get("name")
            if not n:
                continue
            cn = c.get("custom_name") or ""
            if cn:
                custom_names[str(n)] = str(cn)
        schemas[sub_table] = FastAPITableSchema(
            sub_table=sub_table,
            database_name=str(table.get("database_name", "modbusdb")),
            super_table=str(table.get("super_table", "")),
            columns_ordered=names,
            data_columns_ordered=data_names,
            visible_columns=visible,
            all_names=set(names),
            visible_names=set(visible),
            tag_columns=tags,
            custom_names=custom_names,
        )
    return schemas


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def merge_aliases(user_aliases: Optional[dict]) -> Dict[str, str]:
    merged = dict(DEFAULT_SUB_TABLE_ALIASES)
    if user_aliases:
        merged.update(user_aliases)
    return merged


def compare_list_order(
    expected: Sequence[str],
    actual: Sequence[str],
    *,
    label: str,
) -> Tuple[List[str], List[str], bool]:
    """返回 (missing_in_actual, extra_in_actual, order_match)"""
    exp_set = set(expected)
    act_set = set(actual)
    missing = sorted(exp_set - act_set)
    extra = sorted(act_set - exp_set)
    common_exp = [c for c in expected if c in act_set]
    common_act = [c for c in actual if c in exp_set]
    order_match = common_exp == common_act
    return missing, extra, order_match


def compare_modbus_vs_fastapi(
    modbus: ModbusDeviceSchema,
    fastapi: Optional[FastAPITableSchema],
    report: CompareReport,
) -> None:
    st = modbus.sub_table
    api_key = modbus.fastapi_sub_table

    if fastapi is None:
        if api_key in SYSTEM_SUB_TABLES:
            return
        # 合并源若别名仍指不到 target，才 WARN
        report.add(
            "WARN",
            "mapping",
            st,
            f"Modbus 设备 {modbus.device_name} 派生子表 `{st}` "
            f"(FastAPI 对照键 `{api_key}`) 在 db_query_config.json 中无对应 tables 条目"
            + (
                "（若为合并源，应别名到目标表如 pbp1/pbp2→pbp）"
                if st in MERGE_SOURCE_SUB_TABLES
                else ""
            ),
        )
        return

    if modbus.fastapi_sub_table != modbus.sub_table:
        is_merge_src = st in MERGE_SOURCE_SUB_TABLES
        report.add(
            "INFO",
            "mapping",
            st,
            (
                f"合并源表: 采集 `{modbus.sub_table}` → 查询侧只暴露 `{fastapi.sub_table}`"
                if is_merge_src
                else f"使用别名映射: modbus `{modbus.sub_table}` → FastAPI `{fastapi.sub_table}`"
            ),
        )

    missing, extra, order_ok = compare_list_order(
        modbus.columns_ordered,
        fastapi.data_columns_ordered,
        label="modbus_vs_fastapi",
    )
    if missing:
        report.add(
            "ERROR",
            "modbus_vs_fastapi.key",
            st,
            f"[技术键] FastAPI 缺少 Modbus 期望列 ({len(missing)}): {', '.join(missing[:20])}"
            + (" ..." if len(missing) > 20 else "")
            + " — 属 name/入库列不一致，不是 custom_name 问题",
        )
    if extra:
        # 合并源设备字段是目标表的子集，FastAPI 多出列来自另一路源或计算列 → INFO
        level = "INFO" if st in MERGE_SOURCE_SUB_TABLES else "WARN"
        report.add(
            level,
            "modbus_vs_fastapi.key",
            st,
            (
                f"[合并源] 查询表 `{api_key}` 含本设备未提供的列 ({len(extra)})，"
                f"属 PBP1+PBP2→pbp 等合并场景正常: {', '.join(extra[:15])}"
                + (" ..." if len(extra) > 15 else "")
                if st in MERGE_SOURCE_SUB_TABLES
                else f"[技术键] FastAPI 多出列（Modbus 未生成，可能是历史/隐藏列）({len(extra)}): "
                f"{', '.join(extra[:20])}" + (" ..." if len(extra) > 20 else "")
            ),
        )
    if not order_ok and not missing and not extra:
        report.add(
            "WARN",
            "modbus_vs_fastapi.key",
            st,
            "[技术键] 列名集合一致，但 columns 顺序与 Modbus 建表顺序不同",
        )

    if fastapi.super_table and fastapi.super_table != modbus.template_id:
        if not fastapi.super_table.startswith("template_") and fastapi.super_table == api_key:
            pass
        else:
            report.add(
                "WARN",
                "template",
                st,
                f"超级表名不一致: Modbus template_id=`{modbus.template_id}`, "
                f"FastAPI super_table=`{fastapi.super_table}`",
            )


def _looks_unstable_tech_name(raw_name: str) -> bool:
    """name 含中文/空格/括号等，清洗后会大变，不利于稳定技术键。"""
    import re

    if not raw_name:
        return True
    if re.search(r"[\u4e00-\u9fff]", raw_name):
        return True
    if re.search(r"[\s()（）%·/\\]", raw_name):
        return True
    return False


def check_register_naming_and_display(
    config: dict,
    fastapi_schemas: Dict[str, FastAPITableSchema],
    sub_table_aliases: Dict[str, str],
    report: CompareReport,
    *,
    verbose_display: bool = False,
) -> None:
    """P3：区分技术键稳定性 与 显示名差异（INFO）。"""
    from modbus_collector.utils import clean_field_name

    for dev in config.get("devices", []):
        try:
            sub = get_device_table_name(dev)
        except Exception:
            continue
        api_key = sub_table_aliases.get(sub, sub)
        api_schema = fastapi_schemas.get(api_key)
        device_label = str(dev.get("device_name") or sub)

        for reg in dev.get("registers") or []:
            raw_name = str(reg.get("name") or "")
            addr = reg.get("address", "?")
            desc = str(reg.get("description") or "").strip()
            note = str(reg.get("note") or "").strip()
            if not raw_name:
                report.add(
                    "WARN",
                    "naming.key",
                    device_label,
                    f"地址 {addr} 寄存器缺少 name（技术键）",
                )
                continue

            if _looks_unstable_tech_name(raw_name):
                cleaned = clean_field_name(raw_name)
                report.add(
                    "WARN",
                    "naming.key",
                    device_label,
                    f"地址 {addr} 的 name=`{raw_name}` 含中文/特殊字符，"
                    f"清洗后为 `{cleaned}`；建议 name 用英文/拼音稳定键，中文放 description",
                )

            if not api_schema:
                continue

            # 推导该寄存器可能对应的入库列，再对照 custom_name
            try:
                from modbus_collector.database import build_tdengine_fields

                fields_sql = build_tdengine_fields([reg], None)
                field_names = [
                    part.strip().split()[0]
                    for part in fields_sql.split(",")
                    if part.strip()
                ]
            except Exception:
                field_names = [clean_field_name(raw_name)]

            for fn in field_names:
                if fn not in api_schema.all_names and fn not in api_schema.data_columns_ordered:
                    # 缺失技术键已在 compare_modbus_vs_fastapi 报 ERROR，这里不重复刷
                    continue
                custom = api_schema.custom_names.get(fn, "")
                if not custom:
                    continue
                # 显示名与采集 description 不同 → INFO（允许）
                if desc and custom != desc and custom != f"{desc}(kg)" and desc != custom.rstrip("(kg)"):
                    # 宽松：包含关系也算「仅文案差异」
                    if desc not in custom and custom not in desc:
                        msg = (
                            f"[显示名] 地址 {addr} name=`{raw_name}` 列 `{fn}`: "
                            f"采集 description=`{desc}` vs FastAPI custom_name=`{custom}` "
                            f"（允许不同；改显示只改 custom_name）"
                        )
                        if verbose_display:
                            report.add("INFO", "naming.display", device_label, msg)
                        else:
                            # 默认每个设备最多汇总，避免刷屏：仅记一条聚合在 verbose 外也给少量
                            pass

        # 非 verbose 时给每个设备一条 display 汇总
        if api_schema and not verbose_display:
            diff_count = 0
            for reg in dev.get("registers") or []:
                raw_name = str(reg.get("name") or "")
                desc = str(reg.get("description") or "").strip()
                if not raw_name or not desc:
                    continue
                try:
                    from modbus_collector.database import build_tdengine_fields

                    fields_sql = build_tdengine_fields([reg], None)
                    field_names = [
                        part.strip().split()[0]
                        for part in fields_sql.split(",")
                        if part.strip()
                    ]
                except Exception:
                    field_names = [clean_field_name(raw_name)]
                for fn in field_names:
                    custom = api_schema.custom_names.get(fn, "")
                    if custom and desc not in custom and custom not in desc and custom != desc:
                        diff_count += 1
            if diff_count:
                report.add(
                    "INFO",
                    "naming.display",
                    device_label,
                    f"[显示名] 约 {diff_count} 处 description 与 FastAPI custom_name 不完全相同"
                    f"（属文案差异，非技术键错误；详见 --verbose 或 GUI）",
                )


def compare_modbus_vs_tdengine(
    modbus: ModbusDeviceSchema,
    td_columns: Optional[List[str]],
    report: CompareReport,
) -> None:
    st = modbus.sub_table
    if td_columns is None:
        report.add(
            "WARN",
            "tdengine",
            st,
            f"TDengine 中未找到子表 `{st}`（或无法连接）",
        )
        return

    missing, extra, order_ok = compare_list_order(modbus.columns_ordered, td_columns, label="modbus_vs_td")
    if missing:
        report.add(
            "ERROR",
            "modbus_vs_tdengine",
            st,
            f"TDengine 缺少 Modbus 期望列 ({len(missing)}): {', '.join(missing[:20])}"
            + (" ..." if len(missing) > 20 else ""),
        )
    if extra:
        report.add(
            "WARN",
            "modbus_vs_tdengine",
            st,
            f"TDengine 多出列 ({len(extra)}): {', '.join(extra[:20])}"
            + (" ..." if len(extra) > 20 else ""),
        )
    if not order_ok and not missing and not extra:
        report.add(
            "WARN",
            "modbus_vs_tdengine",
            st,
            "列名集合一致，但 TDengine DESCRIBE 顺序与 Modbus 建表顺序不同",
        )


def compare_fastapi_vs_tdengine(
    fastapi: FastAPITableSchema,
    td_columns: Optional[List[str]],
    report: CompareReport,
) -> None:
    st = fastapi.sub_table
    if td_columns is None:
        return

    missing, extra, _ = compare_list_order(
        fastapi.data_columns_ordered, td_columns, label="fastapi_vs_td"
    )
    if missing:
        report.add(
            "ERROR",
            "fastapi_vs_tdengine",
            st,
            f"TDengine 缺少 FastAPI 配置列 ({len(missing)}): {', '.join(missing[:20])}"
            + (" ..." if len(missing) > 20 else ""),
        )
    if extra:
        report.add(
            "INFO",
            "fastapi_vs_tdengine",
            st,
            f"TDengine 存在 FastAPI 未配置的列 ({len(extra)}): {', '.join(extra[:20])}"
            + (" ..." if len(extra) > 20 else ""),
        )


def fetch_tdengine_columns(
    db_config: dict,
    database: str,
    table_names: Iterable[str],
) -> Dict[str, List[str]]:
    try:
        import taos
    except ImportError:
        print("[跳过] 未安装 taos，无法查询 TDengine", file=sys.stderr)
        return {}

    host = db_config.get("ip", "127.0.0.1")
    port = int(db_config.get("port", 6030))
    user = db_config.get("user", "root")
    password = db_config.get("password", "CHANGE_ME")

    result: Dict[str, List[str]] = {}
    conn = None
    cursor = None
    try:
        conn = taos.connect(host=host, port=port, user=user, password=password, timeout=10)
        cursor = conn.cursor()
        cursor.execute(f"USE {database}")
        for table in table_names:
            try:
                cursor.execute(f"DESCRIBE `{table}`")
                rows = cursor.fetchall()
                result[table] = [row[0] for row in rows if row and row[0]]
            except Exception as exc:
                print(f"[TDengine] DESCRIBE `{table}` 失败: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"[TDengine] 连接失败 ({host}:{port}/{database}): {exc}", file=sys.stderr)
        return {}
    finally:
        try:
            if cursor:
                cursor.close()
        except Exception:
            pass
        try:
            if conn:
                conn.close()
        except Exception:
            pass
    return result


def print_report(
    report: CompareReport,
    modbus_schemas: Dict[str, ModbusDeviceSchema],
    fastapi_schemas: Dict[str, FastAPITableSchema],
    td_columns: Dict[str, List[str]],
    *,
    verbose: bool,
) -> None:
    print("=" * 72)
    print("三方字段一致性校验报告（只读）")
    print("=" * 72)
    print(f"Modbus 设备数: {len(modbus_schemas)}")
    print(f"FastAPI 生产表: {len([t for t in fastapi_schemas if t not in SYSTEM_SUB_TABLES])}")
    print(f"TDengine 已探测表: {len(td_columns)}")
    print()

    if verbose:
        print("--- Modbus 派生 schema ---")
        for st, schema in sorted(modbus_schemas.items()):
            print(
                f"  {schema.device_name:12} {schema.device_key:22} "
                f"sub_table={st:10} api={schema.fastapi_sub_table:10} "
                f"cols={len(schema.columns_ordered)} template={schema.template_id}"
            )
        print()

    errors = [i for i in report.issues if i.level == "ERROR"]
    warns = [i for i in report.issues if i.level == "WARN"]
    infos = [i for i in report.issues if i.level == "INFO"]

    if not report.issues:
        print("✅ 未发现不一致项")
        return

    def _print_group(title: str, items: List[CompareIssue]) -> None:
        if not items:
            return
        print(f"--- {title} ({len(items)}) ---")
        for item in items:
            print(f"[{item.level}] [{item.category}] {item.sub_table}: {item.message}")
        print()

    _print_group("错误", errors)
    _print_group("警告", warns)
    if verbose:
        _print_group("信息", infos)

    print(
        f"汇总: ERROR={report.error_count}, WARN={report.warn_count}, "
        f"INFO={len(infos)}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="只读校验 Modbus JSON ↔ TDengine ↔ FastAPI 字段/列名一致性",
    )
    parser.add_argument(
        "--modbus-config",
        type=Path,
        default=DEFAULT_MODBUS_CONFIG,
        help=f"Modbus 采集配置 (默认: {DEFAULT_MODBUS_CONFIG})",
    )
    parser.add_argument(
        "--fastapi-config",
        type=Path,
        default=DEFAULT_FASTAPI_CONFIG,
        help=f"FastAPI db_query_config (默认: {DEFAULT_FASTAPI_CONFIG})",
    )
    parser.add_argument(
        "--alias-json",
        type=Path,
        default=None,
        help='子表别名 JSON，如 {"pbp1":"pbp","pbp2":"pbp"}；默认内置 pbp1/pbp2→pbp',
    )
    parser.add_argument(
        "--check-tdengine",
        action="store_true",
        help="连接 TDengine 并对 DESCRIBE 子表（只读）",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="TDengine 库名，默认取 modbus_config.database.database",
    )
    parser.add_argument(
        "--tdengine-host",
        default=None,
        help="覆盖 TDengine host（默认 modbus_config.database.ip）",
    )
    parser.add_argument(
        "--tdengine-port",
        type=int,
        default=None,
        help="覆盖 TDengine port",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="输出设备清单与 INFO 级详情",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    modbus_path: Path = args.modbus_config
    fastapi_path: Path = args.fastapi_config

    if not modbus_path.is_file():
        print(f"错误: Modbus 配置不存在: {modbus_path}", file=sys.stderr)
        return 2
    if not fastapi_path.is_file():
        print(f"错误: FastAPI 配置不存在: {fastapi_path}", file=sys.stderr)
        return 2

    modbus_config = load_json(modbus_path)
    fastapi_config = load_json(fastapi_path)

    user_aliases = load_json(args.alias_json) if args.alias_json else None
    aliases = merge_aliases(user_aliases)

    modbus_schemas = extract_modbus_schemas(modbus_config, aliases)
    fastapi_schemas = extract_fastapi_schemas(fastapi_config)

    report = CompareReport()

    td_columns: Dict[str, List[str]] = {}
    if args.check_tdengine:
        db_section = modbus_config.get("database", {})
        db_name = args.database or db_section.get("database", "modbusdb")
        td_config = dict(db_section)
        if args.tdengine_host:
            td_config["ip"] = args.tdengine_host
        if args.tdengine_port:
            td_config["port"] = args.tdengine_port

        probe_tables: Set[str] = set()
        for schema in modbus_schemas.values():
            probe_tables.add(schema.sub_table)
            if schema.fastapi_sub_table != schema.sub_table:
                probe_tables.add(schema.fastapi_sub_table)
        for st in fastapi_schemas:
            if st not in SYSTEM_SUB_TABLES:
                probe_tables.add(st)

        td_columns = fetch_tdengine_columns(td_config, db_name, sorted(probe_tables))

    for sub_table, modbus in sorted(modbus_schemas.items()):
        api_table = fastapi_schemas.get(modbus.fastapi_sub_table)
        compare_modbus_vs_fastapi(modbus, api_table, report)

        if args.check_tdengine:
            td_for_modbus = td_columns.get(sub_table)
            compare_modbus_vs_tdengine(modbus, td_for_modbus, report)
            if api_table and modbus.fastapi_sub_table != sub_table:
                compare_fastapi_vs_tdengine(
                    api_table,
                    td_columns.get(modbus.fastapi_sub_table),
                    report,
                )
            elif api_table:
                compare_fastapi_vs_tdengine(api_table, td_for_modbus, report)

    for api_st, api_schema in sorted(fastapi_schemas.items()):
        if api_st in SYSTEM_SUB_TABLES:
            continue
        linked = [m for m in modbus_schemas.values() if m.fastapi_sub_table == api_st]
        if not linked:
            report.add(
                "WARN",
                "mapping",
                api_st,
                f"FastAPI 表 `{api_st}` 在 modbus_config.json 中无对应设备 "
                f"(请检查 device_name / 别名映射)",
            )

    # P3：技术键稳定性 + 显示名差异（INFO，不升 ERROR）
    check_register_naming_and_display(
        modbus_config,
        fastapi_schemas,
        aliases,
        report,
        verbose_display=bool(args.verbose),
    )

    print_report(report, modbus_schemas, fastapi_schemas, td_columns, verbose=args.verbose)
    return 1 if report.error_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
