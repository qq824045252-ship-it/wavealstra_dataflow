#!/usr/bin/env python3
"""
P4 脚手架：新增产线前端页（薄包装 + 可选路由片段提示）。

注意：本工具只生成前端页面文件，不会改：
  - ModbusToDB/modbus_config.json
  - Fastapi/db_query_config.json / threshold
  - 路由 iot-monitor.ts（需人工加一条）
  - 产线元数据 API 仍以 db_query_config 为准

用法（仓库根目录）:
  uv run python tools/scaffold_line_page.py \\
    --line-name "CP5-4#" \\
    --threshold-key cp5_4 \\
    --slug cp5-4 \\
    --group-label 太空包 \\
    --group-dir space-pouch

  # 仅打印将要写入的内容
  uv run python tools/scaffold_line_page.py ... --dry-run
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_PROD = (
    ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "views"
    / "production"
)
ROUTER_HINT = (
    ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "router"
    / "routes"
    / "modules"
    / "iot-monitor.ts"
)

WRAPPER = """\
<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 * 由 tools/scaffold_line_page.py 生成
 */
import ProductionLinePage from '../../_shared/ProductionLinePage.vue';
</script>

<template>
  <ProductionLinePage
    line-name="{line_name}"
    threshold-key="{threshold_key}"
    title="{title}"
    group-label="{group_label}"
    chart-id="{chart_id}"
  />
</template>
"""

ROUTE_SNIPPET = """
// 将下列片段插入 iot-monitor.ts 对应分组 children 中：
{{
  path: '{slug}',
  name: 'Production{name_pascal}',
  component: () =>
    import('#/views/production/{group_dir}/{slug}/index.vue'),
  meta: {{
    title: '{title}',
  }},
}},
"""


def to_pascal(slug: str) -> str:
    parts = slug.replace("_", "-").split("-")
    return "".join(p[:1].upper() + p[1:] for p in parts if p)


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a production line page wrapper")
    ap.add_argument(
        "--line-name",
        required=True,
        help='API 产线名，如 CP5-4#（与 line_to_sub_table_mapping 一致）',
    )
    ap.add_argument(
        "--threshold-key",
        required=True,
        help="阈值配置 key / 子表名，如 cp5_4",
    )
    ap.add_argument(
        "--slug",
        required=True,
        help="目录与路由 path，如 cp5-4",
    )
    ap.add_argument(
        "--title",
        default="",
        help="页面标题，默认 = line-name",
    )
    ap.add_argument(
        "--group-label",
        default="产线",
        help="报表分组标签：太空包 / 纸袋 / 灌装 等",
    )
    ap.add_argument(
        "--group-dir",
        default="space-pouch",
        help="views/production 下分组目录，默认 space-pouch",
    )
    ap.add_argument(
        "--chart-id",
        default="",
        help="图表 DOM id，默认 {threshold-key}-cumulative-chart",
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="覆盖已存在的 index.vue",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="只打印，不写文件",
    )
    args = ap.parse_args()

    title = args.title or args.line_name
    chart_id = args.chart_id or f"{args.threshold_key}-cumulative-chart"
    out_dir = WEB_PROD / args.group_dir / args.slug
    out_file = out_dir / "index.vue"

    # depth under production/ is always group_dir/slug → 2
    body = WRAPPER.format(
        line_name=args.line_name,
        threshold_key=args.threshold_key,
        title=title,
        group_label=args.group_label,
        chart_id=chart_id,
    )
    # if group_dir is nested deeper, adjust import
    depth = 2  # group_dir / slug
    import_path = "/".join([".."] * depth) + "/_shared/ProductionLinePage.vue"
    body = body.replace("../../_shared/ProductionLinePage.vue", import_path)

    shared = WEB_PROD / "_shared" / "ProductionLinePage.vue"
    if not shared.exists():
        print(f"ERROR: shared page missing: {shared}", file=sys.stderr)
        print("  Run: uv run python tools/p4_build_line_page.py", file=sys.stderr)
        return 1

    print(f"lineName     : {args.line_name}")
    print(f"thresholdKey : {args.threshold_key}")
    print(f"title        : {title}")
    print(f"groupLabel   : {args.group_label}")
    print(f"chartId      : {chart_id}")
    print(f"output       : {out_file.relative_to(ROOT)}")

    if out_file.exists() and not args.force:
        print(f"ERROR: already exists (use --force): {out_file}", file=sys.stderr)
        return 2

    if args.dry_run:
        print("--- dry-run content ---")
        print(body)
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file.write_text(body, encoding="utf-8", newline="\n")
        print(f"wrote {out_file.relative_to(ROOT)}")

    snippet = ROUTE_SNIPPET.format(
        slug=args.slug,
        name_pascal=to_pascal(args.slug),
        group_dir=args.group_dir,
        title=title,
    )
    print(snippet)
    print(f"路由文件: {ROUTER_HINT.relative_to(ROOT)}")
    print("另请同步: db_query_config / modbus_config / threshold / FALLBACK 产线表")
    print("改完后: uv run python tools/check_system_contract.py -v")
    return 0


if __name__ == "__main__":
    sys.exit(main())
