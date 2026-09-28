/**
 * 生产线统一配置
 *
 * 约定:
 * 1. 权威映射以后端 `/api/production/lines` 与 `line_to_sub_table_mapping` 为准
 * 2. 本文件保留 FALLBACK 静态表，仅在 API 不可用时降级
 * 3. 调用业务前优先 `await ensureProductionLinesLoaded()`
 */

/**
 * 产线配置接口
 */
export interface ProductionLineConfig {
  /** 产线名称(显示名称) */
  displayName: string;
  /** API 调用使用的产线标识(带#号) */
  lineName: string;
  /** 数据库子表名(物理表名) */
  subTable: string;
  /** 稳定 ID，通常等于 subTable */
  lineId?: string;
  /** 设备地址(备用,仅用于兼容旧代码) */
  deviceAddress?: string;
  /** 端口号(备用) */
  devicePort?: string;
  /** 分组: space-pouch | paper-bag | filling | other */
  group?: string;
  /** 排序顺序 */
  order: number;
  enabled?: boolean;
}

/** API 不可用时的静态降级表（与历史 production-lines 一致） */
export const FALLBACK_PRODUCTION_LINES: ProductionLineConfig[] = [
  {
    displayName: 'CP5-1',
    lineName: 'CP5-1#',
    subTable: 'cp5_1',
    lineId: 'cp5_1',
    deviceAddress: 'd_127_0_0_1_5020',
    devicePort: '5020',
    group: 'space-pouch',
    order: 1,
  },
  {
    displayName: 'CP5-2',
    lineName: 'CP5-2#',
    subTable: 'cp5_2',
    lineId: 'cp5_2',
    deviceAddress: 'd_127_0_0_1_5021',
    devicePort: '5021',
    group: 'space-pouch',
    order: 2,
  },
  {
    displayName: 'CP5-3',
    lineName: 'CP5-3#',
    subTable: 'cp5_3',
    lineId: 'cp5_3',
    deviceAddress: 'd_127_0_0_1_5022',
    devicePort: '5022',
    group: 'space-pouch',
    order: 3,
  },
  {
    displayName: 'CP3',
    lineName: 'CP3#',
    subTable: 'cp3',
    lineId: 'cp3',
    deviceAddress: 'd_127_0_0_1_5023',
    devicePort: '5023',
    group: 'space-pouch',
    order: 4,
  },
  {
    displayName: 'SSP1',
    lineName: 'SSP1#',
    subTable: 'ssp1',
    lineId: 'ssp1',
    deviceAddress: 'd_127_0_0_1_5024',
    devicePort: '5024',
    group: 'space-pouch',
    order: 5,
  },
  {
    displayName: 'SSP2',
    lineName: 'SSP2#',
    subTable: 'ssp2',
    lineId: 'ssp2',
    deviceAddress: 'd_127_0_0_1_5025',
    devicePort: '5025',
    group: 'space-pouch',
    order: 6,
  },
  {
    displayName: 'PBP',
    lineName: 'PBP#',
    subTable: 'pbp',
    lineId: 'pbp',
    deviceAddress: 'd_127_0_0_1_5026',
    devicePort: '5026',
    group: 'paper-bag',
    order: 7,
  },
  {
    displayName: 'THF',
    lineName: 'THF#',
    subTable: 'thf',
    lineId: 'thf',
    deviceAddress: 'd_127_0_0_1_5027',
    devicePort: '5027',
    group: 'filling',
    order: 8,
  },
];

/** 当前生效的产线表（ESM live binding，API 加载后会替换） */
export let PRODUCTION_LINES: ProductionLineConfig[] = [
  ...FALLBACK_PRODUCTION_LINES,
];

export let LINE_NAME_TO_SUB_TABLE: Record<string, string> = Object.fromEntries(
  PRODUCTION_LINES.map((line) => [line.lineName, line.subTable]),
);

export let DEVICE_ADDRESS_TO_LINE_NAME: Record<string, string> =
  Object.fromEntries(
    PRODUCTION_LINES.filter((line) => line.deviceAddress).map((line) => [
      line.deviceAddress!,
      line.lineName,
    ]),
  );

export let DISPLAY_NAME_TO_LINE_NAME: Record<string, string> =
  Object.fromEntries(
    PRODUCTION_LINES.map((line) => [line.displayName, line.lineName]),
  );

export let SUB_TABLE_TO_LINE_NAME: Record<string, string> = Object.fromEntries(
  PRODUCTION_LINES.map((line) => [line.subTable, line.lineName]),
);

let loadPromise: null | Promise<ProductionLineConfig[]> = null;
let loadedFromApi = false;
let lastLoadError: null | string = null;

function rebuildMaps(lines: ProductionLineConfig[]) {
  PRODUCTION_LINES = lines;
  LINE_NAME_TO_SUB_TABLE = Object.fromEntries(
    lines.map((line) => [line.lineName, line.subTable]),
  );
  DEVICE_ADDRESS_TO_LINE_NAME = Object.fromEntries(
    lines
      .filter((line) => line.deviceAddress)
      .map((line) => [line.deviceAddress!, line.lineName]),
  );
  DISPLAY_NAME_TO_LINE_NAME = Object.fromEntries(
    lines.map((line) => [line.displayName, line.lineName]),
  );
  SUB_TABLE_TO_LINE_NAME = Object.fromEntries(
    lines.map((line) => [line.subTable, line.lineName]),
  );
  // 合并表别名
  if (SUB_TABLE_TO_LINE_NAME.pbp && !SUB_TABLE_TO_LINE_NAME.pbp_merged) {
    SUB_TABLE_TO_LINE_NAME.pbp_merged = SUB_TABLE_TO_LINE_NAME.pbp;
  }
}

function mapApiItem(raw: any, index: number): ProductionLineConfig {
  const subTable = String(raw.sub_table || raw.subTable || raw.line_id || '');
  const lineName = String(raw.line_name || raw.lineName || '');
  const displayName = String(
    raw.display_name || raw.displayName || lineName.replace(/#$/, ''),
  );
  return {
    lineId: String(raw.line_id || subTable),
    subTable,
    lineName,
    displayName,
    order: Number(raw.order ?? index + 1),
    group: raw.group,
    enabled: raw.enabled !== false,
    deviceAddress: raw.device_address || raw.deviceAddress,
    devicePort: raw.device_port || raw.devicePort,
  };
}

/**
 * 从后端拉取产线元数据并更新模块内缓存。
 * 失败时保留 FALLBACK，不抛错（除非 throwOnError）。
 */
export async function ensureProductionLinesLoaded(
  forceRefresh = false,
  options?: { throwOnError?: boolean },
): Promise<ProductionLineConfig[]> {
  if (loadedFromApi && !forceRefresh) {
    return PRODUCTION_LINES;
  }
  if (loadPromise && !forceRefresh) {
    return loadPromise;
  }

  loadPromise = (async () => {
    try {
      const response = await fetch('/api/production/lines?format=json', {
        cache: forceRefresh ? 'no-store' : 'default',
      });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const data = await response.json();
      const list = Array.isArray(data)
        ? data
        : Array.isArray(data?.data)
          ? data.data
          : [];
      if (!list.length) {
        throw new Error('empty lines from API');
      }
      const mapped = list
        .map((item: any, i: number) => mapApiItem(item, i))
        .filter((l: ProductionLineConfig) => l.subTable && l.lineName)
        .sort(
          (a: ProductionLineConfig, b: ProductionLineConfig) =>
            a.order - b.order,
        );
      // 保留 fallback 中的 deviceAddress（API 暂不提供时）
      const fbBySub = Object.fromEntries(
        FALLBACK_PRODUCTION_LINES.map((l) => [l.subTable, l]),
      );
      for (const line of mapped) {
        const fb = fbBySub[line.subTable];
        if (fb) {
          if (!line.deviceAddress) line.deviceAddress = fb.deviceAddress;
          if (!line.devicePort) line.devicePort = fb.devicePort;
        }
      }
      rebuildMaps(mapped);
      loadedFromApi = true;
      lastLoadError = null;
      console.info(
        `[production-lines] 已从 API 加载 ${mapped.length} 条产线元数据`,
      );
      return PRODUCTION_LINES;
    } catch (error: any) {
      lastLoadError = error?.message || String(error);
      console.warn(
        '[production-lines] API 加载失败，使用本地 FALLBACK:',
        lastLoadError,
      );
      if (!loadedFromApi) {
        rebuildMaps([...FALLBACK_PRODUCTION_LINES]);
      }
      if (options?.throwOnError) {
        throw error;
      }
      return PRODUCTION_LINES;
    } finally {
      loadPromise = null;
    }
  })();

  return loadPromise;
}

export function isProductionLinesFromApi(): boolean {
  return loadedFromApi;
}

export function getProductionLinesLoadError(): null | string {
  return lastLoadError;
}

/**
 * 根据产线名称获取配置
 */
export function getLineConfig(
  lineName: string,
): ProductionLineConfig | undefined {
  return PRODUCTION_LINES.find((line) => line.lineName === lineName);
}

/**
 * 根据显示名称获取产线名称
 */
export function getLineNameByDisplayName(
  displayName: string,
): string | undefined {
  return DISPLAY_NAME_TO_LINE_NAME[displayName];
}

/**
 * 根据设备地址获取产线名称(兼容旧代码)
 */
export function getLineNameByDeviceAddress(
  deviceAddress: string,
): string | undefined {
  return DEVICE_ADDRESS_TO_LINE_NAME[deviceAddress];
}

/**
 * 根据子表名解析产线名称（优先缓存映射）
 */
export function getLineNameBySubTable(subTable: string): string | undefined {
  if (!subTable) return undefined;
  if (SUB_TABLE_TO_LINE_NAME[subTable]) {
    return SUB_TABLE_TO_LINE_NAME[subTable];
  }
  // 宽松：pbp_merged
  if (subTable === 'pbp_merged' && SUB_TABLE_TO_LINE_NAME.pbp) {
    return SUB_TABLE_TO_LINE_NAME.pbp;
  }
  return undefined;
}

/**
 * 统一的产线名称解析函数
 */
export function normalizeLineName(input: string): string {
  if (!input) return input;

  if (input.endsWith('#')) {
    return input;
  }

  const lineName = getLineNameByDisplayName(input);
  if (lineName) return lineName;

  const lineNameByDevice = getLineNameByDeviceAddress(input);
  if (lineNameByDevice) return lineNameByDevice;

  const bySub = getLineNameBySubTable(input);
  if (bySub) return bySub;

  return input;
}

/**
 * 获取所有产线名称(按顺序排列)
 */
export function getAllLineNames(): string[] {
  return [...PRODUCTION_LINES]
    .sort((a, b) => a.order - b.order)
    .map((line) => line.lineName);
}

/**
 * 获取所有产线显示名称(按顺序排列)
 */
export function getAllDisplayNames(): string[] {
  return [...PRODUCTION_LINES]
    .sort((a, b) => a.order - b.order)
    .map((line) => line.displayName);
}

// ---------------------------------------------------------------------------
// 路由 / 页面 props（P4/P5 收口：由元数据推导 path，少写死）
// ---------------------------------------------------------------------------

export const GROUP_ROUTE_META: Record<
  string,
  { path: string; label: string; icon: string }
> = {
  'space-pouch': {
    path: 'space-pouch',
    label: '太空包',
    icon: 'lucide:box',
  },
  'paper-bag': {
    path: 'paper-bag',
    label: '纸袋',
    icon: 'lucide:shopping-bag',
  },
  filling: {
    path: 'filling',
    label: '灌装',
    icon: 'lucide:flask-conical',
  },
  other: {
    path: 'other',
    label: '其它',
    icon: 'lucide:factory',
  },
};

/** 路由 path 段：cp5_1 → cp5-1 */
export function getLineRouteSlug(line: ProductionLineConfig): string {
  const id = line.lineId || line.subTable || line.lineName;
  return String(id)
    .replace(/#$/, '')
    .replace(/_/g, '-')
    .toLowerCase();
}

const DEFAULT_GROUP_META = {
  path: 'other',
  label: '其它',
  icon: 'lucide:factory',
} as const;

function resolveGroupMeta(group?: string) {
  const g = group || 'other';
  return GROUP_ROUTE_META[g] ?? GROUP_ROUTE_META.other ?? DEFAULT_GROUP_META;
}

/** 路由分组 path */
export function getLineGroupPath(group?: string): string {
  return resolveGroupMeta(group).path;
}

/** 分组中文标签 */
export function getLineGroupLabel(group?: string): string {
  return resolveGroupMeta(group).label;
}

/** 详情页完整 path，如 /production/space-pouch/cp5-1 */
export function getLineDetailPath(line: ProductionLineConfig): string {
  return `/production/${getLineGroupPath(line.group)}/${getLineRouteSlug(line)}`;
}

/** 按 lineName 解析详情 path（总览跳转等） */
export function getLineDetailPathByName(lineName: string): string | undefined {
  if (!lineName) return undefined;
  const line =
    PRODUCTION_LINES.find(
      (l) =>
        l.lineName === lineName ||
        l.displayName === lineName ||
        l.subTable === lineName ||
        l.lineId === lineName,
    ) ||
    FALLBACK_PRODUCTION_LINES.find(
      (l) =>
        l.lineName === lineName ||
        l.displayName === lineName ||
        l.subTable === lineName,
    );
  return line ? getLineDetailPath(line) : undefined;
}

/** ProductionLinePage 所需 props */
export function getLinePageProps(line: ProductionLineConfig): {
  lineName: string;
  thresholdKey: string;
  title: string;
  groupLabel: string;
  chartId: string;
} {
  const thresholdKey = line.subTable || line.lineId || '';
  return {
    lineName: line.lineName,
    thresholdKey,
    title: line.lineName,
    groupLabel: getLineGroupLabel(line.group),
    chartId: `${thresholdKey}-cumulative-chart`,
  };
}

/**
 * 构建产线路由 children（按 group 分组）。
 * 组件统一 LinePageHost，meta 带 line 信息；path 与历史 slug 兼容。
 */
export function buildLineRouteChildren(
  lines: ProductionLineConfig[] = FALLBACK_PRODUCTION_LINES,
): {
  group: string;
  path: string;
  label: string;
  icon: string;
  redirect: string;
  children: Array<{
    name: string;
    path: string;
    line: ProductionLineConfig;
    fullPath: string;
    pageProps: ReturnType<typeof getLinePageProps>;
  }>;
}[] {
  const enabled = [...lines]
    .filter((l) => l.enabled !== false)
    .sort((a, b) => a.order - b.order);

  const byGroup = new Map<string, ProductionLineConfig[]>();
  for (const line of enabled) {
    const g = line.group || 'other';
    if (!byGroup.has(g)) byGroup.set(g, []);
    byGroup.get(g)!.push(line);
  }

  const order = ['space-pouch', 'paper-bag', 'filling', 'other'];
  const groups = [...byGroup.keys()].sort((a, b) => {
    const ia = order.indexOf(a);
    const ib = order.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });

  return groups.map((g) => {
    const meta = resolveGroupMeta(g);
    const glines = byGroup.get(g) || [];
    const children = glines.map((line) => {
      const slug = getLineRouteSlug(line);
      const pageProps = getLinePageProps(line);
      return {
        name: `ProdLine_${line.subTable || slug}`.replace(/[^a-zA-Z0-9_]/g, '_'),
        path: slug,
        line,
        fullPath: getLineDetailPath(line),
        pageProps,
      };
    });
    const first = children[0];
    return {
      group: g,
      path: meta.path,
      label: meta.label,
      icon: meta.icon,
      redirect: first?.fullPath || `/production/${meta.path}`,
      children,
    };
  });
}
