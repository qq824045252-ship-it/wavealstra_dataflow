/**
 * 生产数据字段解析（P2）
 *
 * 后端 /api/production/data 返回的 key 多为 custom_name（中文显示名）；
 * 同时兼容技术列名。本模块集中候选列表，避免各页面/总览复制硬编码。
 */

export type FieldRole =
  | 'timestamp'
  | 'batch_id'
  | 'serial'
  | 'lot'
  | 'output_total'
  | 'spec'
  | 'silo';

/** 各语义角色的候选字段名（优先匹配靠前项） */
export const FIELD_ROLE_CANDIDATES: Record<FieldRole, string[]> = {
  timestamp: ['日期时间', 'ts', 'timestamp', 'created_at'],
  batch_id: ['批号', 'batch_id', 'batch', 'batch_number'],
  serial: ['序号', 'mbxh', 'xh', 'wcxh_cumulative'],
  lot: ['LOT NO.', 'LOT NO', 'lot', '品级'],
  // 产量/合计：各产线可能不同（太空包 / 纸袋 / 灌装候选合并，优先靠前）
  output_total: [
    '合计重量(kg)',
    '合计质量(kg)',
    '累计重量',
    'ab_cumulative',
    'bzzl_cumulative',
    'hj_cumulative',
    'bztzl_cn',
    'bztzl',
    'bzzl_cn',
    'bzzl',
    '包装重量(kg)',
    '包装重量(KG)',
    '包装重量',
    '包装桶重量(kg)',
    'zdsjzl1',
    'A称实际重量(kg)',
    'bclz',
    '磅秤量值(kg)',
    'weight',
  ],
  spec: ['规格号', 'spec_number', 'ggh_cn', 'ggh'],
  silo: ['SILO', 'silo'],
};

/** 品级等扩展角色（统计页用，非总览核心 KPI） */
export const EXTENDED_FIELD_CANDIDATES: Record<string, string[]> = {
  grade: ['品级', 'grade', '等级', 'pj'],
  weight_a: ['zdsjzl1', 'A称实际重量(kg)'],
  weight_b: ['zdsjzl2', 'B称实际重量(kg)'],
  static_value: ['gcjdz', '灌冲静电值'],
};

/** 已知技术数字段（用于列 isNumeric 判断） */
export const KNOWN_NUMERIC_TECH_FIELDS = [
  'mbxh',
  'bzb',
  'bzzl',
  'lzs',
  'bzzl_cumulative',
  'hj_cumulative',
  'zbyl',
  'fcz',
  'pczsd',
  'lzscf',
  'cal_zl',
  'cal',
  'bztzl',
  'bztzl_cn',
  'zdsjzl1',
  'zdsjzl2',
  'gcjdz',
];

/** 非测量类字段 */
export const NON_MEASUREMENT_KEYS = new Set([
  'batch_id',
  'created_at',
  'group_name',
  'id',
  'lot',
  'pj',
  'silo',
  'timestamp',
  'ts',
  '日期时间',
  '批号',
  '序号',
  'LOT NO.',
  'LOT NO',
  'SILO',
  '品级',
  '规格号',
]);

export interface ColumnMeta {
  name: string;
  custom_name?: string;
  visible?: boolean;
  displayName?: string;
  role?: string;
}

/**
 * 从记录中按候选列表取第一个有值的字段
 */
export function pickFieldValue(
  record: Record<string, any> | null | undefined,
  candidates: string[],
): { key: string; value: any } | null {
  if (!record) return null;
  for (const key of candidates) {
    if (
      Object.prototype.hasOwnProperty.call(record, key) &&
      record[key] !== null &&
      record[key] !== undefined &&
      record[key] !== ''
    ) {
      return { key, value: record[key] };
    }
  }
  return null;
}

export function pickByRole(
  record: Record<string, any> | null | undefined,
  role: FieldRole,
): { key: string; value: any } | null {
  return pickFieldValue(record, FIELD_ROLE_CANDIDATES[role] || []);
}

/**
 * 在样本对象的 key 中找第一个属于该 role 的列名（不论值是否为空）
 */
export function findRoleKeyInSample(
  sample: Record<string, any> | null | undefined,
  role: FieldRole | string,
): string | null {
  if (!sample) return null;
  const keys = new Set(Object.keys(sample));
  const cands =
    FIELD_ROLE_CANDIDATES[role as FieldRole] ||
    EXTENDED_FIELD_CANDIDATES[role] ||
    [];
  for (const c of cands) {
    if (keys.has(c)) return c;
  }
  return null;
}

/**
 * 在多行数据中找 role 列（优先首行有该 key 的记录）
 */
export function findRoleKeyInItems(
  items: Array<Record<string, any>> | null | undefined,
  role: FieldRole | string,
): string | null {
  if (!items?.length) return null;
  for (const item of items) {
    const hit = findRoleKeyInSample(item, role);
    if (hit) return hit;
  }
  return null;
}

export function getRecordTimestamp(
  record: Record<string, any> | null | undefined,
): string {
  const hit = pickByRole(record, 'timestamp');
  return hit ? String(hit.value) : '';
}

export function getRecordBatchNumber(
  record: Record<string, any> | null | undefined,
): string {
  const hit = pickByRole(record, 'batch_id');
  return hit != null ? String(hit.value) : '';
}

export function getRecordSerial(
  record: Record<string, any> | null | undefined,
): string {
  const hit = pickByRole(record, 'serial');
  return hit != null ? String(hit.value) : '';
}

export function getRecordLot(
  record: Record<string, any> | null | undefined,
): string {
  // LOT 与品级可能混淆：优先 LOT 专用候选（不含品级时）
  const lotOnly = pickFieldValue(record, ['LOT NO.', 'LOT NO', 'lot']);
  if (lotOnly) return String(lotOnly.value);
  return '';
}

export function getRecordOutput(
  record: Record<string, any> | null | undefined,
): number {
  const hit = pickByRole(record, 'output_total');
  if (!hit) return 0;
  const n = Number(hit.value);
  return Number.isFinite(n) ? n : 0;
}

export function getRecordSpec(
  record: Record<string, any> | null | undefined,
): string {
  const hit = pickByRole(record, 'spec');
  return hit != null ? String(hit.value) : '';
}

/**
 * 显示名：优先列元数据 custom_name
 */
export function resolveFieldLabel(
  key: string,
  columnMeta?: ColumnMeta[] | null,
): string {
  if (!key) return '';
  if (columnMeta?.length) {
    const byDisplay = columnMeta.find(
      (c) => (c.custom_name || c.displayName) === key || c.name === key,
    );
    if (byDisplay) {
      return (
        byDisplay.custom_name ||
        byDisplay.displayName ||
        byDisplay.name ||
        key
      );
    }
  }
  return key;
}

export function isLikelyNumericKey(
  key: string,
  sampleValue: any,
  _columnMeta?: ColumnMeta[] | null,
): boolean {
  if (NON_MEASUREMENT_KEYS.has(key)) return false;
  if (key === 'ts' || key === '日期时间' || key === 'timestamp') return false;
  if (KNOWN_NUMERIC_TECH_FIELDS.includes(key)) return true;
  // 带 (kg) 的中文列多半数值
  if (/\(kg\)|重量|累计|合计|质量|静电|设定|测试值/i.test(key)) return true;
  if (typeof sampleValue === 'number') return true;
  if (sampleValue === null || sampleValue === undefined || sampleValue === '')
    return false;
  return !Number.isNaN(Number(sampleValue));
}

export interface TableColumnDef {
  prop: string;
  label: string;
  isNumeric: boolean;
  width: number;
  techName?: string;
}

/**
 * 根据首行数据 + 可选列元数据生成表格列
 * - 有 columnMeta 时：按后端配置顺序（visible）出列，label=custom_name
 * - 否则：按数据 key 顺序
 */
export function buildTableColumns(
  firstItem: Record<string, any>,
  columnMeta?: ColumnMeta[] | null,
): TableColumnDef[] {
  if (!firstItem) return [];

  const dataKeys = new Set(Object.keys(firstItem));
  let columns: TableColumnDef[] = [];

  if (columnMeta && columnMeta.length > 0) {
    const visibleMeta = columnMeta.filter((c) => c.visible !== false);
    for (const col of visibleMeta) {
      const displayKey = col.custom_name || col.displayName || col.name;
      const tech = col.name;
      // 数据行 key 可能是 display 或 tech
      let prop = displayKey;
      if (!dataKeys.has(prop) && dataKeys.has(tech)) {
        prop = tech;
      }
      if (!dataKeys.has(prop) && prop !== 'timestamp') {
        // 时间戳特殊
        if (
          tech === 'ts' &&
          (dataKeys.has('日期时间') || dataKeys.has('ts'))
        ) {
          prop = dataKeys.has('日期时间') ? '日期时间' : 'ts';
        } else {
          continue;
        }
      }
      const sample =
        firstItem[prop] ?? firstItem[displayKey] ?? firstItem[tech];
      const isNumeric = isLikelyNumericKey(prop, sample, columnMeta);
      const isTs = prop === 'ts' || prop === '日期时间' || tech === 'ts';
      columns.push({
        prop: isTs ? 'timestamp' : prop,
        label: displayKey || tech,
        techName: tech,
        isNumeric: isTs ? false : isNumeric,
        width: isTs ? 180 : isNumeric ? 120 : 150,
      });
    }
    // 数据里多出的 key 追加
    const used = new Set(
      columns.map((c) =>
        c.prop === 'timestamp' ? '日期时间' : c.prop,
      ),
    );
    used.add('ts');
    used.add('日期时间');
    used.add('timestamp');
    for (const key of Object.keys(firstItem)) {
      if (used.has(key)) continue;
      const isNumeric = isLikelyNumericKey(key, firstItem[key], columnMeta);
      columns.push({
        prop: key,
        label: resolveFieldLabel(key, columnMeta),
        isNumeric,
        width: isNumeric ? 120 : 150,
      });
    }
  } else {
    columns = Object.keys(firstItem).map((key) => {
      const isTs = key === 'ts' || key === '日期时间';
      const isNumeric = isLikelyNumericKey(key, firstItem[key]);
      return {
        prop: isTs ? 'timestamp' : key,
        label: key,
        isNumeric: isTs ? false : isNumeric,
        width: isTs ? 180 : isNumeric ? 120 : 150,
      };
    });
  }

  columns.sort((a, b) => {
    if (a.prop === 'timestamp') return -1;
    if (b.prop === 'timestamp') return 1;
    return 0;
  });

  // 去重 prop
  const seen = new Set<string>();
  return columns.filter((c) => {
    if (seen.has(c.prop)) return false;
    seen.add(c.prop);
    return true;
  });
}

/** 规范化 columns API 返回 */
export function normalizeColumnMetaList(raw: any): ColumnMeta[] {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.columns)
      ? raw.columns
      : [];
  return list
    .map((c: any) => {
      if (!c) return null;
      if (typeof c === 'string') {
        return { name: c, custom_name: c, visible: true, displayName: c };
      }
      const name = c.name || c.field || '';
      const custom = c.custom_name || c.customName || c.display_name || '';
      return {
        name,
        custom_name: custom,
        displayName: custom || name,
        visible: c.visible !== false,
        role: c.role,
      } as ColumnMeta;
    })
    .filter(Boolean) as ColumnMeta[];
}
