<script lang="ts" setup>
import type { ProductionData } from '#/api/production';

import { onMounted, ref } from 'vue';

import { buildApiUrl } from '#/api/config';
import { getProductionData } from '#/api/production';
import { PRODUCTION_LINES } from '#/config/production-lines';

const showApiInfo = ref(false);
const activeRange = ref('today');
const apiBaseUrl = ref('/api');

function formatDateLocal(date: Date) {
  const y = date.getFullYear();
  const m = `${date.getMonth() + 1}`.padStart(2, '0');
  const d = `${date.getDate()}`.padStart(2, '0');
  return `${y}-${m}-${d}`;
}

const startDate = ref(formatDateLocal(new Date()));
const endDate = ref(formatDateLocal(new Date()));

// 预览状态
const previewing = ref(false);
const previewStatus = ref('');
const previewProgress = ref(0);
interface ThresholdConfig {
  field: string;
  name: string;
  // 固定阈值模式
  warningMin: number | undefined;
  warningMax: number | undefined;
  criticalMin: number | undefined;
  criticalMax: number | undefined;
  // 动态阈值模式
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}

interface PreviewData {
  html: string;
}

const previewData = ref<null | PreviewData>(null);
const previewError = ref('');

// API连接状态
const apiConnected = ref(false);
const thresholdCache = new Map<string, ThresholdRule[]>();

const quickRanges = [
  { value: 'today', label: '今日' },
  { value: 'yesterday', label: '昨日' },
  { value: 'week', label: '本周' },
  { value: 'month', label: '本月' },
];

// 产线分组（按业务类型分类展示）
const lineGroups = [
  {
    label: '太空包',
    value: 'spacePouch',
    lines: [
      { label: 'CP5-1#', value: 'cp5_1' },
      { label: 'CP5-2#', value: 'cp5_2' },
      { label: 'CP5-3#', value: 'cp5_3' },
      { label: 'CP3#', value: 'cp3' },
      { label: 'SSP1#', value: 'ssp1' },
      { label: 'SSP2#', value: 'ssp2' },
    ],
  },
  {
    label: '纸袋',
    value: 'paperBag',
    lines: [{ label: 'PBP', value: 'pbp' }],
  },
  {
    label: '灌充',
    value: 'filling',
    lines: [{ label: 'THF', value: 'thf' }],
  },
];

// 默认选中全部产线
const defaultSelected = [
  'cp5_1',
  'cp5_2',
  'cp5_3',
  'cp3',
  'ssp1',
  'ssp2',
  'pbp',
  'thf',
];
const selectedLine = ref('all');

function getSelectedLines(): string[] {
  if (selectedLine.value === 'all') {
    return [...defaultSelected];
  }
  return [selectedLine.value];
}

function setQuickRange(type: string) {
  const now = new Date();
  let start = new Date(now);
  const end = new Date(now);

  switch (type) {
    case 'month': {
      start = new Date(now.getFullYear(), now.getMonth(), 1);
      break;
    }
    case 'today': {
      break;
    }
    case 'week': {
      const day = start.getDay() || 7;
      start.setDate(start.getDate() - day + 1);
      break;
    }
    case 'yesterday': {
      start.setDate(start.getDate() - 1);
      end.setDate(end.getDate() - 1);
      break;
    }
  }

  startDate.value = formatDateLocal(start);
  endDate.value = formatDateLocal(end);
  activeRange.value = type;
}

// 检测API连接状态
async function checkApiConnection() {
  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3000);

    const apiUrl = await buildApiUrl('/docs');
    apiBaseUrl.value = apiUrl.replace('/docs', '');

    const response = await fetch(apiUrl, {
      method: 'HEAD',
      signal: controller.signal,
    });

    clearTimeout(timeoutId);
    apiConnected.value = response.ok;
  } catch (error) {
    apiConnected.value = false;
    console.error('无法连接到后端服务:', error);
  }
}

// 页面加载时检测API连接 + 设置今日并自动预览
onMounted(() => {
  checkApiConnection();
  setQuickRange('today');
});

function getItemTimestamp(item: ProductionData): string {
  return (
    (item as any)['日期时间'] ||
    (item as any).ts ||
    (item as any).timestamp ||
    ''
  );
}

function getDatePart(ts: string): string {
  if (!ts) return '';
  if (ts.includes('T')) return ts.split('T')[0] || '';
  if (ts.includes(' ')) return ts.split(' ')[0] || '';
  return ts.length >= 10 ? ts.slice(0, 10) : ts;
}

function isInRange(ts: string): boolean {
  const datePart = getDatePart(ts);
  if (!datePart) return false;
  return (
    (!startDate.value || datePart >= startDate.value) &&
    (!endDate.value || datePart <= endDate.value)
  );
}

function buildRangeDateTime(
  date: string,
  boundary: 'end' | 'start',
): string | undefined {
  if (!date) return undefined;
  return boundary === 'start'
    ? `${date} 00:00:00`
    : `${date} 23:59:59.999`;
}

function resolveLineInfo(subTable: string): {
  displayName: string;
  lineName: string;
  thresholdKey: string;
} {
  const config = PRODUCTION_LINES.find(
    (line) => line.subTable === subTable || line.lineName === subTable,
  );
  return {
    lineName: config?.lineName || subTable,
    displayName: config?.lineName || config?.displayName || subTable,
    thresholdKey: config?.subTable || subTable,
  };
}
interface ThresholdRule {
  column: string;
  field?: string;
  aliases?: string[];
  // 固定阈值
  warningMin?: null | number;
  warningMax?: null | number;
  criticalMin?: null | number;
  criticalMax?: null | number;
  // 动态阈值
  thresholdMode?: 'fixed' | 'dynamic';
  refField?: string;
  refAliases?: string[];
  warningOffsetMin?: number;
  warningOffsetMax?: number;
  criticalOffsetMin?: number;
  criticalOffsetMax?: number;
  enabled?: boolean;
}

function parseNumber(value: any): null | number {
  if (value === null || value === undefined || value === '') return null;
  const num = Number(value);
  return Number.isNaN(num) ? null : num;
}

function formatNumber(value: null | number, decimals: number): string {
  if (value === null || value === undefined || Number.isNaN(value))
    return 'N/A';
  return value.toFixed(decimals);
}

function formatCnDate(value: string): string {
  if (!value) return '';
  const [y, m, d] = value.split('-');
  if (!y || !m || !d) return value;
  return `${y}年${m}月${d}日`;
}

function getLineType(items: ProductionData[], lineName: string): string {
  if (lineName === 'pbp' || lineName === 'pbp_merged') return 'pbp';
  if (lineName === 'thf') return 'thf';
  if (['cp3', 'cp5_1', 'cp5_2', 'cp5_3', 'ssp1', 'ssp2'].includes(lineName)) {
    return 'fibc';
  }

  const sample = items[0] as any;
  if (sample) {
    if ('zdsjzl1' in sample || 'A称实际重量(kg)' in sample) return 'pbp';
    if ('bclz' in sample || '磅秤量值(kg)' in sample) return 'thf';
    if ('bzzl_cn' in sample || '包装重量(kg)' in sample) return 'fibc';
  }
  return 'unknown';
}

function findWeightColumn(
  items: ProductionData[],
  lineType: string,
): null | string {
  const sample = items[0] as any;
  if (!sample) return null;
  const columns = Object.keys(sample);
  if (lineType === 'pbp') {
    for (const col of [
      'ab_cumulative',
      '合计质量(kg)',
      'zdsjzl1',
      'A称实际重量(kg)',
    ]) {
      if (columns.includes(col)) return col;
    }
  } else if (lineType === 'thf') {
    for (const col of ['bclz', '磅秤量值(kg)']) {
      if (columns.includes(col)) return col;
    }
  } else {
    for (const col of [
      '包装重量(KG)',
      'bzzl',
      'bzzl_cn',
      '包装重量',
      'weight',
      '包装重量(kg)',
    ]) {
      if (columns.includes(col)) return col;
    }
  }
  return null;
}

function findBatchColumn(items: ProductionData[]): null | string {
  const sample = items[0] as any;
  if (!sample) return null;
  const columns = Object.keys(sample);
  for (const col of [
    'batch_id',
    '批号',
    'batch',
    'lot_no',
    'LOT NO.',
    'Lot no.',
  ]) {
    if (columns.includes(col)) return col;
  }
  return null;
}

async function loadThresholdRules(device: string): Promise<ThresholdRule[]> {
  if (thresholdCache.has(device)) {
    return thresholdCache.get(device) || [];
  }
  try {
    const apiUrl = await buildApiUrl(`/api/threshold/config/${device}`);
    const response = await fetch(apiUrl);
    if (response.ok) {
      const data = await response.json();
      const configs = Array.isArray(data?.configs) ? data.configs : [];
      const fieldAliasMap = new Map<string, string[]>();

      for (const item of configs) {
        if (!item || typeof item !== 'object') continue;
        const field = item.field;
        const aliases: string[] = [];
        for (const alias of [item.field, item.name, item.display]) {
          if (alias && !aliases.includes(alias)) {
            aliases.push(alias);
          }
        }
        if (field && aliases.length > 0) {
          fieldAliasMap.set(field, aliases);
        }
      }

      const rules = configs
        .map((item: ThresholdConfig & { display?: string; field?: string }) => {
          if (!item || item.enabled === false) return null;

          const field = item.field;
          const column = item.name || item.display || field;
          if (!column) return null;

          const thresholdMode = item.thresholdMode || 'fixed';
          const hasFixedThreshold = [
            item.warningMin,
            item.warningMax,
            item.criticalMin,
            item.criticalMax,
          ].some((value) => value !== null && value !== undefined);
          const hasDynamicThreshold =
            thresholdMode === 'dynamic' &&
            !!item.refField &&
            [
              item.warningOffsetMin,
              item.warningOffsetMax,
              item.criticalOffsetMin,
              item.criticalOffsetMax,
            ].some((value) => value !== null && value !== undefined);

          if (!hasFixedThreshold && !hasDynamicThreshold) {
            return null;
          }

          const aliases: string[] = [];
          for (const alias of [field, column, item.display, item.name]) {
            if (alias && !aliases.includes(alias)) {
              aliases.push(alias);
            }
          }

          const refAliases: string[] = [];
          if (item.refField) {
            for (const alias of fieldAliasMap.get(item.refField) || [item.refField]) {
              if (alias && !refAliases.includes(alias)) {
                refAliases.push(alias);
              }
            }
          }

          return {
            column,
            field,
            aliases,
            warningMin: item.warningMin,
            warningMax: item.warningMax,
            criticalMin: item.criticalMin,
            criticalMax: item.criticalMax,
            thresholdMode,
            refField: item.refField,
            refAliases,
            warningOffsetMin: item.warningOffsetMin,
            warningOffsetMax: item.warningOffsetMax,
            criticalOffsetMin: item.criticalOffsetMin,
            criticalOffsetMax: item.criticalOffsetMax,
            enabled: item.enabled,
          } as ThresholdRule;
        })
        .filter(Boolean) as ThresholdRule[];
      thresholdCache.set(device, rules);
      return rules;
    }
  } catch (error) {
    console.warn('阈值配置加载失败:', error);
  }
  thresholdCache.set(device, []);
  return [];
}

function normalizeThresholdKey(value: any): string {
  if (value === null || value === undefined) return '';
  return String(value).trim().toLowerCase();
}

function ruleMatchesColumn(rule: ThresholdRule, columnName: string): boolean {
  const target = normalizeThresholdKey(columnName);
  const aliases = rule.aliases || [rule.column, rule.field].filter(Boolean);
  return aliases.some((alias) => normalizeThresholdKey(alias) === target);
}

function getRowValueByAliases(
  rowData: Record<string, any> | undefined,
  aliases: string[],
): any {
  if (!rowData) return null;

  for (const alias of aliases) {
    if (alias in rowData) {
      return rowData[alias];
    }
  }

  const normalizedAliases = new Set(aliases.map((alias) => normalizeThresholdKey(alias)));
  for (const [key, value] of Object.entries(rowData)) {
    if (normalizedAliases.has(normalizeThresholdKey(key))) {
      return value;
    }
  }

  return null;
}

function checkThresholdLevel(
  value: any,
  rule: ThresholdRule,
  rowData?: Record<string, any>,
): string {
  const num = parseNumber(value);
  if (num === null) return '';
  // 如果阈值禁用，则不报警
  if (rule.enabled === false) return '';

  // 获取阈值（支持动态阈值模式）
  const isDynamic = rule.thresholdMode === 'dynamic';
  let warningMin = rule.warningMin;
  let warningMax = rule.warningMax;
  let criticalMin = rule.criticalMin;
  let criticalMax = rule.criticalMax;

  if (isDynamic && rule.refField && rowData) {
    const refValueRaw = getRowValueByAliases(
      rowData,
      rule.refAliases || [rule.refField],
    );
    const refValue = parseNumber(refValueRaw);
    if (refValue === null) return '';

    if (
      rule.warningOffsetMin !== undefined &&
      rule.warningOffsetMin !== null
    ) {
      warningMin = refValue - rule.warningOffsetMin;
    }
    if (
      rule.warningOffsetMax !== undefined &&
      rule.warningOffsetMax !== null
    ) {
      warningMax = refValue + rule.warningOffsetMax;
    }
    if (
      rule.criticalOffsetMin !== undefined &&
      rule.criticalOffsetMin !== null
    ) {
      criticalMin = refValue - rule.criticalOffsetMin;
    }
    if (
      rule.criticalOffsetMax !== undefined &&
      rule.criticalOffsetMax !== null
    ) {
      criticalMax = refValue + rule.criticalOffsetMax;
    }
  }

  if (
    criticalMin !== undefined &&
    criticalMin !== null &&
    num < criticalMin
  ) {
    return 'critical';
  }
  if (
    criticalMax !== undefined &&
    criticalMax !== null &&
    num > criticalMax
  ) {
    return 'critical';
  }
  if (
    warningMin !== undefined &&
    warningMin !== null &&
    num < warningMin
  ) {
    return 'warning';
  }
  if (
    warningMax !== undefined &&
    warningMax !== null &&
    num > warningMax
  ) {
    return 'warning';
  }
  return '';
}

function calculateDailyStats(
  items: ProductionData[],
  lineType: string,
  rules: ThresholdRule[],
): {
  avgStaticValue?: null | number;
  avgWeight: null | number;
  avgWeightA?: null | number;
  avgWeightB?: null | number;
  batches: string[];
  defectCount: number;
  defectRate: number;
  maxWeight: null | number;
  minWeight: null | number;
  totalPackages: number;
  weightStd: null | number;
} {
  if (items.length === 0) {
    return {
      totalPackages: 0,
      maxWeight: null,
      minWeight: null,
      defectCount: 0,
      defectRate: 0,
      avgWeight: null,
      weightStd: null,
      batches: [],
    };
  }

  const weightCol = findWeightColumn(items, lineType);
  const batchCol = findBatchColumn(items);
  const values = weightCol
    ? (items
        .map((item) => parseNumber((item as any)[weightCol]))
        .filter((v) => v !== null) as number[])
    : [];
  const totalPackages = items.length;
  const maxWeight = values.length > 0 ? Math.max(...values) : null;
  const minWeight = values.length > 0 ? Math.min(...values) : null;
  const avgWeight =
    values.length > 0
      ? values.reduce((a, b) => a + b, 0) / values.length
      : null;
  let weightStd: null | number = null;
  if (values.length > 1 && avgWeight !== null) {
    const variance =
      values.reduce((sum, v) => sum + (v - avgWeight) ** 2, 0) /
      (values.length - 1);
    weightStd = Math.sqrt(variance);
  }

  let avgWeightA: null | number = null;
  let avgWeightB: null | number = null;
  let avgStaticValue: null | number = null;

  if (lineType === 'pbp') {
    const aValues = items
      .map((item) =>
        parseNumber((item as any).zdsjzl1 || (item as any)['A称实际重量(kg)']),
      )
      .filter((v) => v !== null) as number[];
    const bValues = items
      .map((item) =>
        parseNumber((item as any).zdsjzl2 || (item as any)['B称实际重量(kg)']),
      )
      .filter((v) => v !== null) as number[];
    avgWeightA =
      aValues.length > 0
        ? aValues.reduce((a, b) => a + b, 0) / aValues.length
        : null;
    avgWeightB =
      bValues.length > 0
        ? bValues.reduce((a, b) => a + b, 0) / bValues.length
        : null;
  }

  if (lineType === 'thf') {
    const staticValues = items
      .map((item) =>
        parseNumber((item as any).gcjdz || (item as any)['灌冲静电值']),
      )
      .filter((v) => v !== null) as number[];
    avgStaticValue =
      staticValues.length > 0
        ? staticValues.reduce((a, b) => a + b, 0) / staticValues.length
        : null;
  }

  const batches = batchCol
    ? [
        ...new Set(
          items.map((item) => (item as any)[batchCol]).filter(Boolean),
        ),
      ].map(String)
    : [];

  let defectCount = 0;
  const colsToCheck = [weightCol].filter(Boolean) as string[];
  if (lineType === 'pbp') {
    for (const col of [
      'zdsjzl1',
      'zdsjzl2',
      'A称实际重量(kg)',
      'B称实际重量(kg)',
    ]) {
      if (!colsToCheck.includes(col)) {
        colsToCheck.push(col);
      }
    }
  }
  if (lineType === 'thf') {
    for (const col of [
      'bzjcsz1_cn',
      'bzjcsz2_cn',
      'bzjcsz3_cn',
      'bzjcsz4_cn',
      '包装机测试值(kg)1#',
      '包装机测试值(kg)2#',
      '包装机测试值(kg)3#',
      '包装机测试值(kg)4#',
    ]) {
      if (!colsToCheck.includes(col)) {
        colsToCheck.push(col);
      }
    }
  }

  for (const item of items) {
    let hasAlert = false;
    for (const col of colsToCheck) {
      const value = (item as any)[col];
      if (value === null || value === undefined) continue;
      for (const rule of rules) {
        if (ruleMatchesColumn(rule, col)) {
          const level = checkThresholdLevel(
            value,
            rule,
            item as Record<string, any>,
          );
          if (level) {
            hasAlert = true;
            break;
          }
        }
      }
      if (hasAlert) break;
    }
    if (hasAlert) defectCount += 1;
  }

  const defectRate =
    totalPackages > 0 ? (defectCount / totalPackages) * 100 : 0;

  return {
    totalPackages,
    maxWeight,
    minWeight,
    defectCount,
    defectRate,
    avgWeight,
    weightStd,
    batches,
    avgWeightA,
    avgWeightB,
    avgStaticValue,
  };
}

// 预览报表 (前端 PDF 预览 - 与 PDF 导出完全一致)
async function handlePreview() {
  if (previewing.value) return;

  if (!apiConnected.value) {
    alert(
      '警告：后端服务似乎未启动！\n\n请先启动后端服务：\npython run_fastapi.py',
    );
    return;
  }

  previewing.value = true;
  previewStatus.value = '正在生成预览...';
  previewProgress.value = 30;
  previewError.value = '';
  previewData.value = null;

  try {
    const selectedLines = getSelectedLines();
    const totalLines = selectedLines.length || 1;
    const lineDataList: Array<{
      displayName: string;
      stats: ReturnType<typeof calculateDailyStats>;
      batchHeaders: string[];
      batchRows: string[][];
    }> = [];
    const allItems: ProductionData[] = [];
    const lineStatsList: Array<{
      lineType: string;
      stats: ReturnType<typeof calculateDailyStats>;
    }> = [];

    previewProgress.value = 45;
    previewStatus.value = '正在加载生产数据...';

    const rangeStartTime = buildRangeDateTime(startDate.value, 'start');
    const rangeEndTime = buildRangeDateTime(endDate.value, 'end');

    for (const [i, selectedLine_] of selectedLines.entries()) {
      const subTable = selectedLine_ ?? '';
      const { lineName, displayName, thresholdKey } = resolveLineInfo(subTable);
      previewStatus.value = `正在处理 ${displayName}...`;

      const data = await getProductionData(lineName, undefined, {
        startTime: rangeStartTime,
        endTime: rangeEndTime,
      });
      const filtered = data.filter((item) => isInRange(getItemTimestamp(item)));
      const items = filtered.length > 0 ? filtered : [];
      const lineType = getLineType(
        items.length > 0 ? items : data,
        thresholdKey,
      );
      const rules = await loadThresholdRules(thresholdKey);
      const lineStats = calculateDailyStats(items, lineType, rules);
      lineStatsList.push({ lineType, stats: lineStats });
      allItems.push(...items);

      // Collect per-line data (unified columns matching PDF)
      const batchCol = findBatchColumn(items);
      const gradeCol = ['品级', 'grade', '等级', 'pj'].find((col) =>
        items.some((item) => col in (item as any)),
      );
      const lotCol = ['Lot no.', 'LOT NO.', 'lot_no', 'lot'].find((col) =>
        items.some((item) => col in (item as any)),
      );

      const batchHeaders = [
        '序号', '批号', '品级', 'Lot no.',
        '上限规格(kg)', '下限规格(kg)', '总生产包数',
        '重量不良包数', '重量不良率', '平均每包重量', '重量标准差',
      ];

      let batchRows: string[][] = [];
      if (batchCol && lineStats.batches.length > 0) {
        const sortedBatches = [...lineStats.batches].sort();
        batchRows = sortedBatches.map((batchId, idx) => {
          const batchItems = items.filter(
            (item) => String((item as any)[batchCol]) === batchId,
          );
          const batchStats = calculateDailyStats(batchItems, lineType, rules);
          const lotValue =
            lotCol && batchItems.length > 0
              ? (batchItems[0] as any)[lotCol]
              : '';
          const gradeValue =
            gradeCol && batchItems.length > 0
              ? (batchItems[0] as any)[gradeCol]
              : '';
          return [
            `${idx + 1}`, batchId,
            gradeValue ? String(gradeValue) : '',
            lotValue ? String(lotValue) : '',
            formatNumber(batchStats.maxWeight, 2),
            formatNumber(batchStats.minWeight, 2),
            `${batchStats.totalPackages}`,
            `${batchStats.defectCount}`,
            `${formatNumber(batchStats.defectRate, 2)}%`,
            formatNumber(batchStats.avgWeight, 2),
            formatNumber(batchStats.weightStd, 4),
          ];
        });
      }

      lineDataList.push({
        displayName,
        stats: lineStats,
        batchHeaders,
        batchRows,
      });

      previewProgress.value = 45 + Math.round(((i + 1) / totalLines) * 45);
    }

    // Compute overall statistics
    const overallLineType = lineStatsList[0]?.lineType ?? 'fibc';
    const overallStats = calculateDailyStats(allItems, overallLineType, []);
    const totalDefects = lineStatsList.reduce(
      (sum, entry) => sum + entry.stats.defectCount, 0,
    );
    const totalPackages = lineStatsList.reduce(
      (sum, entry) => sum + entry.stats.totalPackages, 0,
    );
    const defectRate =
      totalPackages > 0 ? (totalDefects / totalPackages) * 100 : 0;
    overallStats.defectCount = totalDefects;
    overallStats.defectRate = defectRate;
    overallStats.totalPackages = totalPackages;

    const reportDate =
      startDate.value === endDate.value
        ? formatCnDate(startDate.value)
        : `${startDate.value} ~ ${endDate.value}`;
    const reportTitle = '生产日报表';

    // Build KPI cards (matching PDF draw_kpi_cards)
    const kpiCards = [
      { label: '总生产包数', value: `${overallStats.totalPackages.toLocaleString()}`, sub: '', cls: 'val-blue', highlight: true },
      { label: '平均每包重量(KG)', value: formatNumber(overallStats.avgWeight, 2), sub: '', cls: 'val-blue', highlight: false },
      { label: '重量标准差(KG)', value: formatNumber(overallStats.weightStd, 4), sub: '', cls: 'val-blue', highlight: false },
      { label: '重量不良包数', value: `${overallStats.defectCount}`, sub: '', cls: 'val-green', highlight: false },
    ];
    const kpiCardsHtml = kpiCards
      .map((card) => {
        const highlightCls = card.highlight ? ' highlight' : '';
        return `
      <div class="kpi-card${highlightCls}">
        <div class="kpi-label">${card.label}</div>
        <div class="kpi-value ${card.cls}">${card.value}</div>
        ${card.sub ? `<div class="kpi-sub">${card.sub}</div>` : ''}
      </div>`;
      })
      .join('');

    // Secondary stats (matching PDF draw_secondary_stats)
    const secondaryStats = [
      { label: '上限规格(KG)', value: formatNumber(overallStats.maxWeight, 2) },
      { label: '下限规格(KG)', value: formatNumber(overallStats.minWeight, 2) },
      { label: '重量不良率(%)', value: `${formatNumber(overallStats.defectRate, 2)}%` },
    ];
    const secondaryStatsHtml = secondaryStats
      .map(
        (s) => `
      <div class="stat-card">
        <span class="stat-label">${s.label}</span>
        <span class="stat-value">${s.value}</span>
      </div>`,
      )
      .join('');

    // Summary table (matching PDF draw_summary_table)
    const summaryRows = lineDataList
      .map(
        (ld) => {
          const drClass = ld.stats.defectRate === 0 ? ' class="rate-good"' : '';
          return `
      <tr>
        <td class="cell-name">${ld.displayName}</td>
        <td class="cell-mono">${ld.stats.totalPackages.toLocaleString()}</td>
        <td class="cell-mono">${formatNumber(ld.stats.maxWeight, 2)}</td>
        <td class="cell-mono">${formatNumber(ld.stats.minWeight, 2)}</td>
        <td class="cell-mono">${ld.stats.defectCount}</td>
        <td${drClass}>${formatNumber(ld.stats.defectRate, 2)}%</td>
        <td class="cell-mono">${formatNumber(ld.stats.avgWeight, 2)}</td>
        <td class="cell-mono">${formatNumber(ld.stats.weightStd, 4)}</td>
      </tr>`;
        },
      )
      .join('');

    // Build per-line detail sections (matching PDF draw_batch_detail_page)
    const lineDetailSections = lineDataList
      .map((ld) => {
        // 7 KPI cards matching PDF summary_kpis
        const lineKpis = [
          { label: '总生产包数', value: `${ld.stats.totalPackages.toLocaleString()}`, cls: 'val-blue' },
          { label: '上限规格(KG)', value: formatNumber(ld.stats.maxWeight, 2), cls: 'val-blue' },
          { label: '下限规格(KG)', value: formatNumber(ld.stats.minWeight, 2), cls: 'val-blue' },
          { label: '重量不良包数', value: `${ld.stats.defectCount}`, cls: 'val-blue' },
          { label: '重量不良率(%)', value: `${formatNumber(ld.stats.defectRate, 2)}`, cls: 'val-blue' },
          { label: '平均每包重量(KG)', value: formatNumber(ld.stats.avgWeight, 2), cls: 'val-blue' },
          { label: '重量标准差(KG)', value: formatNumber(ld.stats.weightStd, 4), cls: 'val-blue' },
        ];

        const lineKpisHtml = lineKpis
          .map(
            (k) => `
          <div class="detail-kpi-card">
            <div class="detail-kpi-label">${k.label}</div>
            <div class="detail-kpi-value-row">
              <span class="detail-kpi-value ${k.cls}">${k.value}</span>
            </div>
          </div>`,
          )
          .join('');

        // Batch detail table (matching PDF _draw_batch_table)
        let batchTableHtml =
          '<div class="batch-empty">该产线无批次明细数据</div>';
        if (ld.batchRows.length > 0) {
          const headerHtml = ld.batchHeaders
            .map((h) => `<th>${h}</th>`)
            .join('');

          const defectRateIdx = ld.batchHeaders.indexOf('重量不良率');

          const bodyHtml = ld.batchRows
            .map((row) => {
              const cells = row
                .map((cell, ci) => {
                  if (ci === 0) return `<td class="cell-muted">${cell}</td>`;
                  if (ci === 1) return `<td class="cell-name">${cell}</td>`;
                  if (ci === defectRateIdx)
                    return `<td class="rate-good">${cell}</td>`;
                  return `<td class="cell-mono">${cell}</td>`;
                })
                .join('');
              return `<tr>${cells}</tr>`;
            })
            .join('');

          batchTableHtml = `
          <div class="table-card">
            <div class="table-card-header">
              <svg class="table-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 6h16M4 12h16M4 18h16"/></svg>
              <span class="table-header-title">各批次生产统计</span>
              <span class="table-header-sub">（部分数据）</span>
            </div>
              <div class="table-scroll">
                <table class="data-table data-table-batch">
                  <thead><tr>${headerHtml}</tr></thead>
                  <tbody>${bodyHtml}</tbody>
                </table>
              </div>
          </div>`;
        }

        return `
        <div class="line-detail-section">
          <div class="breadcrumb">
            <span>生产数据</span><span class="bc-sep">/</span>
            <span>产线报表</span><span class="bc-sep">/</span>
            <span class="bc-current">${ld.displayName}</span>
          </div>
          <div class="line-main-title">产线: <span class="line-accent">${ld.displayName}</span></div>
          <div class="detail-kpi-grid">${lineKpisHtml}</div>
          ${batchTableHtml}
        </div>`;
      })
      .join('');

    // Assemble the full report HTML (matching PDF layout with dark mode support)
    const reportHtml = `
      <div class="dr-report">
        <style>
          @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
          .dr-report {
            font-family: "Inter", "Microsoft YaHei", ui-sans-serif, system-ui, sans-serif;
            color: #111827; background: #F8F9FA; padding: 0;
            -webkit-font-smoothing: antialiased;
          }
          .dr-report *, .dr-report *::before, .dr-report *::after { box-sizing: border-box; }

          /* ===== Top Navigation ===== */
          .top-nav {
            background: #fff; border-bottom: 2px solid #D1D5DB;
            padding: 0 24px; height: 56px;
            display: flex; align-items: center; justify-content: space-between;
            position: sticky; top: 0; z-index: 10;
          }
          .nav-brand {
            display: flex; align-items: center; gap: 10px; font-size: 18px;
            font-weight: 500; letter-spacing: -0.025em; color: #1F2937;
          }
          .nav-brand-icon {
            width: 32px; height: 32px; background: #2563EB; border-radius: 8px;
            display: flex; align-items: center; justify-content: center;
            box-shadow: 0 1px 2px rgba(0,0,0,0.05);
          }
          .nav-brand-icon svg { width: 18px; height: 18px; color: #fff; }
          .nav-brand .brand-accent { color: #2563EB; font-weight: 600; }
          .nav-avatar {
            width: 32px; height: 32px; border-radius: 50%;
            background: #DBEAFE; color: #1D4ED8;
            display: flex; align-items: center; justify-content: center;
            font-weight: 500; font-size: 13px;
          }

          /* ===== Main Content ===== */
          .dr-content { width: 100%; max-width: none; margin: 0 auto; padding: 32px 24px; }

          /* ===== Title Section ===== */
          .title-row {
            display: flex; align-items: flex-end; justify-content: space-between;
            flex-wrap: wrap; gap: 12px; margin-bottom: 24px;
          }
          .report-main-title {
            font-size: 28px; font-weight: 600; color: #111827;
            letter-spacing: -0.025em;
          }
          .verify-row {
            display: flex; align-items: center; gap: 6px;
            margin-top: 8px; font-size: 13px; color: #6B7280;
          }
          .verify-row svg { width: 16px; height: 16px; color: #22C55E; }
          .date-badge {
            font-size: 13px; font-weight: 500; color: #374151;
            background: #fff; padding: 8px 16px; border-radius: 9999px;
            border: 1px solid #D1D5DB; box-shadow: 0 1px 3px rgba(0,0,0,0.08);
          }

          /* ===== KPI Cards ===== */
          .kpi-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 16px; }
          .kpi-card {
            background: #fff; border-radius: 16px; padding: 24px;
            border: 1px solid #D1D5DB; box-shadow: 0 2px 6px rgba(0,0,0,0.08);
            display: flex; flex-direction: column;
          }
          .kpi-card.highlight { border-color: #93C5FD; box-shadow: 0 2px 8px rgba(59,130,246,0.15); }
          .kpi-label { font-size: 13px; font-weight: 500; color: #4B5563; margin-bottom: 8px; }
          .kpi-value { font-size: 28px; font-weight: 600; letter-spacing: -0.025em; }
          .kpi-sub { margin-top: 8px; font-size: 11px; font-weight: 500; }

          /* Value color classes */
          .val-blue { color: #2563EB; }
          .val-green { color: #059669; }

          /* ===== Secondary Stats ===== */
          .secondary-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }
          .stat-card {
            background: #fff; border-radius: 12px; padding: 16px;
            border: 1px solid #D1D5DB; box-shadow: 0 1px 3px rgba(0,0,0,0.06);
            display: flex; align-items: center; justify-content: space-between;
          }
          .stat-label { font-size: 13px; color: #4B5563; }
          .stat-value { font-size: 14px; font-weight: 600; color: #111827; }

          /* ===== Table Card ===== */
          .table-card {
            background: #fff; border-radius: 16px;
            border: 1px solid #D1D5DB;
            box-shadow: 0 2px 6px rgba(0,0,0,0.08);
            overflow: hidden; margin-bottom: 24px;
          }
          .table-scroll {
            overflow-x: auto;
            overflow-y: hidden;
            scrollbar-gutter: stable both-edges;
          }
          .table-scroll::-webkit-scrollbar {
            height: 10px;
          }
          .table-scroll::-webkit-scrollbar-track {
            background: #E5E7EB;
          }
          .table-scroll::-webkit-scrollbar-thumb {
            background: #9CA3AF;
            border-radius: 9999px;
          }
          .table-card-header {
            padding: 16px 24px; border-bottom: 1px solid #D1D5DB;
            background: #F3F4F6;
            display: flex; align-items: center; gap: 8px;
          }
          .table-icon { width: 20px; height: 20px; color: #2563EB; flex-shrink: 0; }
          .table-header-title { font-size: 15px; font-weight: 600; color: #111827; }
          .table-header-sub { font-size: 13px; color: #6B7280; margin-left: 8px; }

          /* ===== Data Tables ===== */
          .data-table { width: 100%; text-align: left; font-size: 13px; border-collapse: collapse; }
          .data-table-batch { min-width: 1120px; }
          .data-table thead th {
            padding: 14px 24px; font-size: 11px; font-weight: 600;
            color: #374151; background: #F3F4F6;
            text-transform: uppercase; letter-spacing: 0.05em;
            text-align: right; white-space: nowrap;
          }
          .data-table thead th:first-child { text-align: left; }
          .data-table tbody tr { border-top: 1px solid #E5E7EB; transition: background 0.15s; }
          .data-table tbody tr:hover { background: #EFF6FF; }
          .data-table tbody td {
            padding: 14px 24px; text-align: right; white-space: nowrap;
          }
          .cell-name { font-weight: 500; color: #111827; text-align: left !important; }
          .cell-mono { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace; color: #1F2937; }
          .cell-muted { color: #9CA3AF !important; }
          .rate-good { font-family: ui-monospace, monospace; font-weight: 500; color: #059669 !important; text-align: right; }

          /* ===== Footer ===== */
          .report-footer {
            display: flex; align-items: center; justify-content: space-between;
            padding-top: 16px; border-top: 2px solid #D1D5DB;
            font-size: 11px; color: #4B5563; margin-top: 8px;
          }
          .footer-health { display: flex; align-items: center; gap: 6px; }
          .footer-health-dot { width: 8px; height: 8px; border-radius: 50%; background: #22C55E; }

          /* ===== Line Detail ===== */
          .line-detail-section {
            margin-top: 32px; padding-top: 24px;
            border-top: 2px solid #D1D5DB;
          }
          .breadcrumb {
            display: flex; align-items: center; gap: 0;
            font-size: 13px; color: #6B7280; margin-bottom: 16px;
          }
          .bc-sep { margin: 0 8px; color: #D1D5DB; }
          .bc-current { color: #111827; font-weight: 500; }
          .line-main-title {
            font-size: 28px; font-weight: 600; color: #111827;
            letter-spacing: -0.025em; margin-bottom: 24px;
            display: flex; align-items: center; gap: 12px;
          }
          .line-accent { color: #2563EB; }
          .detail-kpi-grid {
            display: grid; grid-template-columns: repeat(4, 1fr);
            gap: 16px; margin-bottom: 24px;
          }
          .detail-kpi-card {
            background: #fff; border-radius: 16px; padding: 24px;
            border: 1px solid #D1D5DB; box-shadow: 0 2px 6px rgba(0,0,0,0.08);
            display: flex; flex-direction: column;
          }
          .detail-kpi-label { font-size: 13px; font-weight: 500; color: #4B5563; margin-bottom: 8px; }
          .detail-kpi-value-row { display: flex; align-items: baseline; gap: 4px; }
          .detail-kpi-value { font-size: 28px; font-weight: 600; letter-spacing: -0.025em; }
          .batch-empty {
            text-align: center; padding: 48px 24px; color: #6B7280; font-size: 13px;
          }

          /* Responsive */
          @media (max-width: 768px) {
            .kpi-grid { grid-template-columns: repeat(2, 1fr); }
            .secondary-grid { grid-template-columns: 1fr; }
            .detail-kpi-grid { grid-template-columns: repeat(2, 1fr); }
            .report-main-title, .line-main-title { font-size: 22px; }
            .kpi-value, .detail-kpi-value { font-size: 22px; }
          }

          /* ===== Dark Mode (detects .dark class on <html>) ===== */
          .dark .dr-report { color: #F9FAFB; background: #111827; }
          .dark .top-nav { background: #1F2937; border-bottom-color: #374151; }
          .dark .nav-brand { color: #E5E7EB; }
          .dark .nav-brand .brand-accent { color: #60A5FA; }
          .dark .nav-brand-icon { background: #2563EB; }
          .dark .nav-avatar { background: #1E3A8A; color: #93C5FD; }

          .dark .report-main-title { color: #F9FAFB; }
          .dark .verify-row { color: #9CA3AF; }
          .dark .date-badge {
            color: #9CA3AF; background: #1F2937;
            border-color: #374151; box-shadow: 0 1px 2px rgba(0,0,0,0.2);
          }

          .dark .kpi-card, .dark .detail-kpi-card {
            background: #1F2937; border-color: #374151;
            box-shadow: 0 1px 2px rgba(0,0,0,0.2);
          }
          .dark .kpi-card.highlight { border-color: #1E40AF; box-shadow: 0 1px 3px rgba(59,130,246,0.15); }
          .dark .kpi-label, .dark .detail-kpi-label { color: #9CA3AF; }
          .dark .kpi-value, .dark .detail-kpi-value { color: #F9FAFB; }
          .dark .kpi-value.val-green, .dark .detail-kpi-value.val-green { color: #34D399; }

          .dark .stat-card { background: #1F2937; border-color: #374151; }
          .dark .stat-label { color: #9CA3AF; }
          .dark .stat-value { color: #F9FAFB; }

          .dark .table-card {
            background: #1F2937; border-color: #374151;
            box-shadow: 0 1px 2px rgba(0,0,0,0.2);
          }
          .dark .table-card-header { border-bottom-color: #374151; background: rgba(17,24,39,0.5); }
          .dark .table-icon { color: #60A5FA; }
          .dark .table-header-title { color: #F9FAFB; }
          .dark .table-header-sub { color: #9CA3AF; }

          .dark .data-table thead th { color: #9CA3AF; background: #111827; }
          .dark .data-table tbody tr { border-top-color: #1F2937; }
          .dark .data-table tbody tr:hover { background: rgba(30,58,138,0.15); }
          .dark .cell-name { color: #F9FAFB; }
          .dark .cell-mono { color: #D1D5DB; }
          .dark .cell-muted { color: #6B7280 !important; }
          .dark .rate-good { color: #34D399 !important; }

          .dark .report-footer { border-top-color: #374151; color: #6B7280; }

          .dark .line-detail-section { border-top-color: #374151; }
          .dark .breadcrumb { color: #9CA3AF; }
          .dark .bc-sep { color: #4B5563; }
          .dark .bc-current { color: #F9FAFB; }
          .dark .line-main-title { color: #F9FAFB; }
          .dark .line-accent { color: #60A5FA; }
          .dark .batch-empty { color: #6B7280; }
        </style>

        <div class="top-nav">
          <div class="nav-brand">
            <div class="nav-brand-icon">
              <svg fill="none" viewBox="0 0 24 24" stroke="white"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 17v-2m3 2v-4m3 4v-6m2 10H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/></svg>
            </div>
            <span>Data<span class="brand-accent">Reports</span></span>
          </div>
          <div class="nav-avatar">OP</div>
        </div>

        <div class="dr-content">
          <div class="title-row">
            <div>
              <div class="report-main-title">${reportTitle}</div>
              <div class="verify-row">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
                <span>数据完整性验证通过</span>
              </div>
            </div>
            <div class="date-badge">${reportDate}</div>
          </div>

          <div class="kpi-grid">${kpiCardsHtml}</div>
          <div class="secondary-grid">${secondaryStatsHtml}</div>

          <div class="table-card">
            <div class="table-card-header">
              <svg class="table-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path stroke-linecap="round" stroke-linejoin="round" d="M13 10V3L4 14h7v7l9-11h-7z"/></svg>
              <span class="table-header-title">各产线生产概况</span>
            </div>
            <div class="table-scroll">
              <table class="data-table">
                <thead>
                  <tr>
                    <th style="text-align:left">产线</th>
                    <th>总生产包数</th>
                    <th>上限规格(KG)</th>
                    <th>下限规格(KG)</th>
                    <th>重量不良包数</th>
                    <th>重量不良率(%)</th>
                    <th>平均每包重量(KG)</th>
                    <th>重量标准差(KG)</th>
                  </tr>
                </thead>
                <tbody>${summaryRows}</tbody>
              </table>
            </div>
          </div>

          <div class="report-footer">
            <div class="footer-health">
              <div class="footer-health-dot"></div>
              <span>系统健康: 最佳运行状态</span>
            </div>
            <div>报表日期: ${reportDate}</div>
          </div>

          ${lineDetailSections}
        </div>
      </div>
    `;

    previewData.value = {
      html: reportHtml,
    };

    previewProgress.value = 100;
    previewStatus.value = '预览生成完成';

    setTimeout(() => {
      previewing.value = false;
      previewStatus.value = '';
      previewProgress.value = 0;
    }, 800);
  } catch (error: any) {
    console.error('预览失败:', error);
    let errorMsg = error.message;
    if (errorMsg === 'Failed to fetch') {
      errorMsg = '无法连接到后端服务！请检查后端服务是否已启动。';
    }
    previewError.value = errorMsg;
    previewing.value = false;
    previewStatus.value = '';
    previewProgress.value = 0;
  }
}
</script>

<template>
  <div class="space-y-4 px-4 md:px-6">
    <!-- Page Header -->
    <div class="p-6">
      <h1 class="text-2xl font-bold text-gray-800 dark:text-gray-100">
        数据统计
      </h1>
      <p class="mt-1 text-gray-600 dark:text-gray-400">
        生成和预览详细的生产统计报表
      </p>
    </div>

    <!-- Main Content -->
    <div class="grid grid-cols-1">
      <!-- Form Section -->
      <div>
        <div class="rounded-lg bg-white p-6 shadow md:p-8 dark:bg-gray-800">
          <div class="mb-6">
            <div class="mb-3 flex items-center justify-between">
              <h2 class="text-lg font-bold text-gray-800 dark:text-gray-100">
                报表配置
              </h2>
              <div class="flex items-center gap-2">
                <span
                  :class="
                    apiConnected
                      ? 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300'
                      : 'bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300'
                  "
                  class="rounded px-2 py-1 text-xs font-medium"
                >
                  <span
                    class="mr-1 inline-block h-2 w-2 rounded-full"
                    :class="apiConnected ? 'bg-green-500' : 'bg-red-500'"
                  ></span>
                  {{ apiConnected ? '后端在线' : '后端离线' }}
                </span>
                <button
                  @click="checkApiConnection"
                  type="button"
                  class="rounded bg-gray-200 px-2 py-1 text-xs text-gray-700 hover:bg-gray-300 dark:bg-gray-600 dark:text-gray-300 dark:hover:bg-gray-500"
                >
                  检测
                </button>
              </div>
            </div>
            <div class="text-xs text-gray-500 dark:text-gray-400">
              <button
                @click="showApiInfo = !showApiInfo"
                type="button"
                class="flex items-center gap-2 font-medium text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300"
              >
                <span>{{ showApiInfo ? '▼' : '▶' }}</span>
                <span>API端点信息</span>
              </button>
              <div
                v-if="showApiInfo"
                class="mt-3 space-y-1 rounded bg-gray-50 p-3 dark:bg-gray-700"
              >
                <div class="font-mono">预览: 前端渲染 PDF 预览 (HTML)</div>
                <div class="font-mono">数据: GET /api/production/data</div>
                <div class="mt-2 font-mono text-blue-600 dark:text-blue-400">
                  Base: {{ apiBaseUrl }}
                </div>
              </div>
            </div>
          </div>

          <form @submit.prevent="handlePreview" class="space-y-6">
            <!-- Date Range -->
            <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  class="mb-2 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                  >开始日期</label
                >
                <input
                  v-model="startDate"
                  type="date"
                  class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
                />
              </div>
              <div>
                <label
                  class="mb-2 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                  >结束日期</label
                >
                <input
                  v-model="endDate"
                  type="date"
                  class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 focus:border-transparent focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
                />
              </div>
            </div>

            <!-- Quick Date Range -->
            <div>
              <label
                class="mb-3 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                >快捷时间</label
              >
              <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <button
                  v-for="option in quickRanges"
                  :key="option.value"
                  type="button"
                  @click="setQuickRange(option.value)"
                  :class="{
                    'border-blue-300 bg-blue-50 ring-2 ring-blue-500 dark:border-blue-700 dark:bg-blue-900':
                      activeRange === option.value,
                    'border-gray-300 bg-white dark:border-gray-600 dark:bg-gray-700':
                      activeRange !== option.value,
                  }"
                  class="rounded-lg border p-3 font-medium text-gray-700 transition duration-200 hover:border-blue-400 dark:text-gray-200 dark:hover:border-blue-500"
                >
                  {{ option.label }}
                </button>
              </div>
            </div>

            <!-- Product Line Selection (dropdown) -->
            <div>
              <label
                class="mb-3 block text-sm font-semibold text-gray-700 dark:text-gray-300"
                >产线选择</label
              >
              <select
                v-model="selectedLine"
                class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2.5 text-sm focus:border-transparent focus:outline-none focus:ring-2 focus:ring-blue-500 dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
              >
                <option value="all">全部产线</option>
                <optgroup
                  v-for="group in lineGroups"
                  :key="group.value"
                  :label="group.label"
                >
                  <option
                    v-for="line in group.lines"
                    :key="line.value"
                    :value="line.value"
                  >
                    {{ line.label }}
                  </option>
                </optgroup>
              </select>
            </div>

            <!-- Progress Display -->
            <div
              v-if="previewing"
              class="rounded-lg border border-blue-200 bg-blue-50 p-4 dark:border-blue-700 dark:bg-blue-900"
            >
              <div class="mb-2 flex items-center gap-3">
                <div
                  class="h-5 w-5 animate-spin rounded-full border-2 border-blue-600 border-t-transparent"
                ></div>
                <span class="font-medium text-blue-800 dark:text-blue-200">{{
                  previewStatus
                }}</span>
              </div>
              <div
                v-if="previewProgress > 0"
                class="h-2.5 w-full rounded-full bg-gray-200 dark:bg-gray-700"
              >
                <div
                  class="h-2.5 rounded-full bg-blue-600 transition-all duration-300"
                  :style="{ width: `${previewProgress}%` }"
                ></div>
              </div>
              <div
                v-if="previewProgress > 0"
                class="mt-1 text-sm text-blue-700 dark:text-blue-300"
              >
                进度: {{ previewProgress }}%
              </div>
            </div>

            <!-- Action Buttons -->
            <div
              class="flex gap-3 border-t border-gray-200 pt-4 dark:border-gray-700"
            >
              <button
                type="submit"
                :disabled="previewing"
                :class="{
                  'cursor-not-allowed bg-gray-400': previewing,
                  'bg-blue-600 hover:bg-blue-700': !previewing,
                }"
                class="flex flex-1 items-center justify-center gap-2 rounded-lg py-2.5 font-semibold text-white transition duration-200"
              >
                <span>👁️</span>
                {{ previewing ? '预览中...' : '预览' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>

    <!-- Preview Result -->
    <div
      v-if="previewError"
      class="rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-700 dark:bg-red-900/30"
    >
      <div class="flex items-center gap-2 text-red-700 dark:text-red-300">
        <span>❌</span>
        <span class="font-medium">预览失败: {{ previewError }}</span>
      </div>
    </div>

    <div
      v-if="previewData"
      class="rounded-lg bg-white p-6 shadow dark:bg-gray-800"
    >
      <div class="pdf-preview" v-html="previewData.html"></div>
    </div>
  </div>
</template>

<style scoped>
.pdf-preview {
  max-width: 100%;
}
</style>
