#!/usr/bin/env python3
"""
P4: 从 cp5-1 产线页生成共享 ProductionLinePage.vue，并写出各产线薄包装。

模板优先使用：
  views/production/_shared/_template_cp5_1.vue  （由 git 导出的完整页）
若不存在则回退到 git show HEAD:.../cp5-1/index.vue

用法（仓库根目录）:
  uv run python tools/p4_build_line_page.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = (
    ROOT
    / "vue-vben-admin-5.5.9"
    / "apps"
    / "web-ele"
    / "src"
    / "views"
    / "production"
)
TEMPLATE = WEB / "_shared" / "_template_cp5_1.vue"
SHARED = WEB / "_shared" / "ProductionLinePage.vue"
GIT_PATH = (
    "vue-vben-admin-5.5.9/apps/web-ele/src/views/production/space-pouch/cp5-1/index.vue"
)

# (rel under production/, lineName, thresholdKey, title, groupLabel, chartId)
LINES: list[tuple[str, str, str, str, str, str]] = [
    ("space-pouch/cp5-1", "CP5-1#", "cp5_1", "CP5-1#", "太空包", "cp5_1-cumulative-chart"),
    ("space-pouch/cp5-2", "CP5-2#", "cp5_2", "CP5-2#", "太空包", "cp5_2-cumulative-chart"),
    ("space-pouch/cp5-3", "CP5-3#", "cp5_3", "CP5-3#", "太空包", "cp5_3-cumulative-chart"),
    ("space-pouch/cp3", "CP3#", "cp3", "CP3#", "太空包", "cp3-cumulative-chart"),
    ("space-pouch/ssp1", "SSP1#", "ssp1", "SSP1#", "太空包", "ssp1-cumulative-chart"),
    ("space-pouch/ssp2", "SSP2#", "ssp2", "SSP2#", "太空包", "ssp2-cumulative-chart"),
    ("space-pouch/pbp", "PBP#", "pbp", "PBP#", "纸袋", "pbp-cumulative-chart"),
    ("space-pouch/thf", "THF#", "thf", "THF#", "灌装", "thf-cumulative-chart"),
]

HEADER = """\
<!--
  P4 共享产线页：通过 props 切换产线，勿在此写死某条产线名。
  薄包装示例见 space-pouch/*/index.vue
  脚手架: uv run python tools/scaffold_line_page.py --help
-->
"""

PROPS_BLOCK = r"""
const props = withDefaults(
  defineProps<{
    /** API 产线名（与 line_to_sub_table_mapping 一致，如 CP5-1#） */
    lineName: string;
    /** 阈值配置 key（threshold/config/{key}，通常等于子表名 cp5_1） */
    thresholdKey: string;
    /** 页面标题，默认 lineName */
    title?: string;
    /** 分组标签（报表头等，如 太空包 / 纸袋 / 灌装） */
    groupLabel?: string;
    /** 累计图 DOM id，默认 {thresholdKey}-cumulative-chart */
    chartId?: string;
  }>(),
  {
    title: '',
    groupLabel: '产线',
    chartId: '',
  },
);

const displayTitle = computed(() => props.title || props.lineName);
const logTag = computed(() => props.lineName.replace(/#$/, '') || props.lineName);
const chartDomId = computed(
  () => props.chartId || `${props.thresholdKey}-cumulative-chart`,
);
const downloadStem = computed(
  () => props.thresholdKey || props.lineName.replace(/[#\s]/g, '_'),
);

"""

OLD_IMPORT = """import { getProductionData } from '#/api/production';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';"""

NEW_IMPORT = """import {
  getProductionData,
  getProductionColumns,
} from '#/api/production';
import {
  buildTableColumns,
  resolveFieldLabel,
  type ColumnMeta,
} from '#/utils/production-fields';
import { getApiUrl, getFullApiUrl } from '#/config/api.config';"""

OLD_FIELD_LABEL = """// 获取字段显示标签 - 直接使用后端返回的列名（不进行任何翻译）
const getFieldLabel = (key: string) => {
  if (!key) return '';
  // 直接返回原始列名，后端已经处理了custom_name映射
  return key;
};"""

NEW_FIELD_LABEL = """// 列元数据（/api/production/columns → custom_name 表头）
const columnMetaRef = ref<ColumnMeta[] | null>(null);

// 获取字段显示标签：优先列配置 custom_name
const getFieldLabel = (key: string) => {
  if (!key) return '';
  return resolveFieldLabel(key, columnMetaRef.value);
};"""

# Dynamic column builders — two similar blocks (realtime + history)
# Match by unique surrounding comments when possible.
COLUMN_BUILD_START = "      const columns = Object.keys(firstItem).map((key) => {"
# We replace from COLUMN_BUILD_START through `tableColumns.value = columns;`


def replace_column_builder(src: str) -> str:
    """Replace Object.keys(...).map column builders with buildTableColumns + columns API."""
    needle_end = "      tableColumns.value = columns;"
    count = 0
    while True:
        start = src.find(COLUMN_BUILD_START)
        if start < 0:
            break
        end = src.find(needle_end, start)
        if end < 0:
            raise SystemExit("column builder end not found")
        end += len(needle_end)
        # First occurrence is realtime fetch; second is history query
        if count == 0:
            replacement = """      try {
        const meta = await getProductionColumns(props.lineName);
        columnMetaRef.value = meta.columns;
      } catch (e) {
        console.warn('加载列元数据失败，使用数据 key 作为表头', e);
        columnMetaRef.value = null;
      }
      tableColumns.value = buildTableColumns(
        firstItem as Record<string, any>,
        columnMetaRef.value,
      );"""
        else:
            replacement = """      tableColumns.value = buildTableColumns(
        firstItem as Record<string, any>,
        columnMetaRef.value,
      );
      if (!columnMetaRef.value) {
        try {
          const meta = await getProductionColumns(props.lineName);
          columnMetaRef.value = meta.columns;
          tableColumns.value = buildTableColumns(
            firstItem as Record<string, any>,
            columnMetaRef.value,
          );
        } catch {
          /* keep data-key columns */
        }
      }"""
        src = src[:start] + replacement + src[end:]
        count += 1
    print(f"  replaced column builders: {count}")
    return src


def load_template() -> str:
    if TEMPLATE.exists():
        text = TEMPLATE.read_text(encoding="utf-8")
        if "defineProps" in text and "thresholdKey" in text:
            raise SystemExit(
                f"template looks already parameterized: {TEMPLATE} — restore from git first"
            )
        if "CP5-1#" not in text:
            raise SystemExit(f"template missing CP5-1# hardcodes: {TEMPLATE}")
        return text
    data = subprocess.check_output(["git", "show", f"HEAD:{GIT_PATH}"], cwd=ROOT)
    return data.decode("utf-8")


def build_shared(src: str) -> str:
    # Normalize newlines
    src = src.replace("\r\n", "\n")

    if OLD_IMPORT not in src:
        raise SystemExit("import block not found — template unexpected")
    src = src.replace(OLD_IMPORT, NEW_IMPORT, 1)

    marker = "const apiDataEndpoint = ref('');"
    if marker not in src:
        raise SystemExit("apiDataEndpoint marker not found")
    src = src.replace(marker, PROPS_BLOCK + marker, 1)

    if OLD_FIELD_LABEL not in src:
        raise SystemExit("getFieldLabel block not found")
    src = src.replace(OLD_FIELD_LABEL, NEW_FIELD_LABEL, 1)

    # Exact hardcode replacements (order matters for longer tokens first)
    exact = [
        (
            "apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=CP5-1#` : '',",
            "apiDataEndpoint.value ? `${apiDataEndpoint.value}?sub_table=${props.lineName}` : '',",
        ),
        (
            "console.log('[CP5-1] 开始加载阈值配置...');",
            "console.log(`[${logTag.value}] 开始加载阈值配置...`);",
        ),
        (
            "const response = await fetch(getApiUrl('threshold/config/cp5_1'));",
            "const response = await fetch(getApiUrl(`threshold/config/${props.thresholdKey}`));",
        ),
        (
            "console.log('[CP5-1] 从API加载的阈值配置:', data);",
            "console.log(`[${logTag.value}] 从API加载的阈值配置:`, data);",
        ),
        (
            "console.warn(\n        '[CP5-1] 加载阈值配置失败:',\n",
            "console.warn(\n        `[${logTag.value}] 加载阈值配置失败:`,\n",
        ),
        (
            "console.log('[CP5-1] 最终阈值配置数量:', thresholdConfigs.value.length);",
            "console.log(`[${logTag.value}] 最终阈值配置数量:`, thresholdConfigs.value.length);",
        ),
        (
            "console.log(\n      '[CP5-1] 有效阈值配置:',\n",
            "console.log(\n      `[${logTag.value}] 有效阈值配置:`,\n",
        ),
        (
            "console.error('[CP5-1] 读取阈值配置失败', error);",
            "console.error(`[${logTag.value}] 读取阈值配置失败`, error);",
        ),
        (
            "const response = await fetch(getApiUrl('threshold/config/cp5_1'), {",
            "const response = await fetch(getApiUrl(`threshold/config/${props.thresholdKey}`), {",
        ),
        (
            "const chartElement = document.querySelector('#cp5-cumulative-chart');",
            "const chartElement = document.querySelector(`#${chartDomId.value}`);",
        ),
        (
            "text: 'CP5-1# 累计总量趋势图',",
            "text: `${props.lineName} 累计总量趋势图`,",
        ),
        (
            "getProductionData('CP5-1#'",
            "getProductionData(props.lineName",
        ),
        (
            "link.setAttribute('download', `CP5_1_历史数据_${Date.now()}.xls`);",
            "link.setAttribute('download', `${downloadStem.value}_历史数据_${Date.now()}.xls`);",
        ),
        (
            "<h1>太空包/CP5-1# 产线状态数据报表</h1>",
            "<h1>${props.groupLabel}/${props.lineName} 产线状态数据报表</h1>",
        ),
        (
            "数据来源: CP5-1# | API接口:",
            "数据来源: ${props.lineName} | API接口:",
        ),
        (
            '<h1 class="text-2xl font-bold">CP5-1#</h1>',
            '<h1 class="text-2xl font-bold">{{ displayTitle }}</h1>',
        ),
        (
            "实时数据监测 - CP5-1#",
            "实时数据监测 - {{ displayTitle }}",
        ),
    ]

    for old, new in exact:
        n = src.count(old)
        if n == 0:
            # try alternate console patterns that may differ slightly
            print(f"  WARN missing exact pattern (first 60): {old[:60]!r}")
        else:
            src = src.replace(old, new)
            print(f"  replace x{n}: {old[:50]!r}")

    src = replace_column_builder(src)

    # Also catch remaining console prefixes / threshold paths
    leftovers = []
    for token in (
        "CP5-1#",
        "cp5_1",
        "CP5_1",
        "[CP5-1]",
        "cp5-cumulative-chart",
        "getProductionData('",
        "threshold/config/cp5",
    ):
        # allow comments in defineProps JSDoc
        body = src
        # strip JSDoc example lines for leftover check
        check = "\n".join(
            ln
            for ln in body.splitlines()
            if "如 CP5-1#" not in ln and "子表名 cp5_1" not in ln and "thresholdKey" not in ln or "threshold/config/cp5_1" in ln and "thresholdKey" in ln
        )
        # simpler: scan non-comment code
        if token in src:
            # count occurrences outside comments
            for i, ln in enumerate(src.splitlines(), 1):
                stripped = ln.strip()
                if stripped.startswith("//") or stripped.startswith("*") or stripped.startswith("<!--"):
                    continue
                if "如 CP5-1#" in ln or "子表名 cp5_1" in ln:
                    continue
                if token in ln:
                    leftovers.append(f"L{i}:{token}:{stripped[:80]}")

    if leftovers:
        print("WARN leftovers:")
        for x in leftovers[:30]:
            print(" ", x)
    else:
        print("OK no leftover hardcodes in code")

    if not src.lstrip().startswith("<!--"):
        src = HEADER + src
    return src


WRAPPER = """\
<script lang="ts" setup>
/**
 * 产线页薄包装 — 逻辑见 views/production/_shared/ProductionLinePage.vue
 */
import ProductionLinePage from '{import_path}';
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


def main() -> int:
    text = load_template()
    print(f"template lines: {len(text.splitlines())}")
    shared = build_shared(text)
    SHARED.parent.mkdir(parents=True, exist_ok=True)
    SHARED.write_text(shared, encoding="utf-8", newline="\n")
    print(f"wrote {SHARED.relative_to(ROOT)} ({len(shared.splitlines())} lines)")

    for rel, line_name, thr, title, group, chart in LINES:
        path = WEB / rel / "index.vue"
        path.parent.mkdir(parents=True, exist_ok=True)
        depth = len(Path(rel).parts)
        import_path = "/".join([".."] * depth) + "/_shared/ProductionLinePage.vue"
        body = WRAPPER.format(
            import_path=import_path,
            line_name=line_name,
            threshold_key=thr,
            title=title,
            group_label=group,
            chart_id=chart,
        )
        path.write_text(body, encoding="utf-8", newline="\n")
        print(f"  wrapper {path.relative_to(ROOT)}")

    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
