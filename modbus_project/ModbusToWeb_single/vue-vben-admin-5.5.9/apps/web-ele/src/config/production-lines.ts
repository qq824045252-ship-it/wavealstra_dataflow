/**
 * 生产线统一配置
 *
 * 统一管理产线名称到数据库子表的映射关系
 * 前端应优先使用产线名称(如 'THF#')调用 API,而不是设备地址(如 'd_127_0_0_1_5027')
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
  /** 设备地址(备用,仅用于兼容旧代码) */
  deviceAddress?: string;
  /** 端口号(备用) */
  devicePort?: string;
  /** 排序顺序 */
  order: number;
}

/**
 * 产线映射配置
 *
 * 约定:
 * 1. lineName 必须与 FastAPI 的 db_query_config.json 中的 line_to_sub_table_mapping 保持一致
 * 2. 前端调用 API 时应使用 lineName 而不是 deviceAddress
 * 3. FastAPI 会自动将 lineName 映射到 subTable
 */
export const PRODUCTION_LINES: ProductionLineConfig[] = [
  {
    displayName: 'BBPM-1',
    lineName: 'BBPM-1#',
    subTable: 'bbpm_1',
    deviceAddress: 'd_127_0_0_1_5020',
    devicePort: '5020',
    order: 1,
  },
  {
    displayName: 'CP5-2',
    lineName: 'CP5-2#',
    subTable: 'cp5_2',
    deviceAddress: 'd_127_0_0_1_5021',
    devicePort: '5021',
    order: 2,
  },
  {
    displayName: 'CP5-3',
    lineName: 'CP5-3#',
    subTable: 'cp5_3',
    deviceAddress: 'd_127_0_0_1_5022',
    devicePort: '5022',
    order: 3,
  },
  {
    displayName: 'CP3',
    lineName: 'CP3#',
    subTable: 'cp3',
    deviceAddress: 'd_127_0_0_1_5023',
    devicePort: '5023',
    order: 4,
  },
  {
    displayName: 'SSP1',
    lineName: 'SSP1#',
    subTable: 'ssp1',
    deviceAddress: 'd_127_0_0_1_5024',
    devicePort: '5024',
    order: 5,
  },
  {
    displayName: 'SSP2',
    lineName: 'SSP2#',
    subTable: 'ssp2',
    deviceAddress: 'd_127_0_0_1_5025',
    devicePort: '5025',
    order: 6,
  },
  {
    displayName: 'PBP',
    lineName: 'PBP#',
    subTable: 'pbp',
    deviceAddress: 'd_127_0_0_1_5026',
    devicePort: '5026',
    order: 7,
  },
  {
    displayName: 'THF',
    lineName: 'THF#',
    subTable: 'thf',
    deviceAddress: 'd_127_0_0_1_5027',
    devicePort: '5027',
    order: 8,
  },
];

/**
 * 产线名称映射表
 * 用于快速查找: lineName -> subTable
 */
export const LINE_NAME_TO_SUB_TABLE: Record<string, string> =
  Object.fromEntries(
    PRODUCTION_LINES.map((line) => [line.lineName, line.subTable]),
  );

/**
 * 设备地址到产线名称映射表
 * 用于兼容旧代码: deviceAddress -> lineName
 */
export const DEVICE_ADDRESS_TO_LINE_NAME: Record<string, string> =
  Object.fromEntries(
    PRODUCTION_LINES.filter((line) => line.deviceAddress).map((line) => [
      line.deviceAddress!,
      line.lineName,
    ]),
  );

/**
 * 显示名称到产线名称映射表
 * 用于 UI 显示转换: displayName -> lineName
 */
export const DISPLAY_NAME_TO_LINE_NAME: Record<string, string> =
  Object.fromEntries(
    PRODUCTION_LINES.map((line) => [line.displayName, line.lineName]),
  );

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
 * 统一的产线名称解析函数
 *
 * 支持多种输入格式:
 * 1. 产线名称(如 'THF#') - 直接返回
 * 2. 显示名称(如 'THF') - 转换为产线名称
 * 3. 设备地址(如 'd_127_0_0_1_5027') - 转换为产线名称
 * 4. 数据库子表名(如 'thf') - 查找对应的产线名称
 *
 * @param input 任意格式的产线标识
 * @returns 标准的产线名称(如 'THF#'),如果无法识别则返回原始输入
 */
export function normalizeLineName(input: string): string {
  if (!input) return input;

  // 1. 已经是标准产线名称(带#号)
  if (input.endsWith('#')) {
    return input;
  }

  // 2. 通过显示名称查找
  const lineName = getLineNameByDisplayName(input);
  if (lineName) return lineName;

  // 3. 通过设备地址查找
  const lineNameByDevice = getLineNameByDeviceAddress(input);
  if (lineNameByDevice) return lineNameByDevice;

  // 4. 通过子表名反向查找
  const config = PRODUCTION_LINES.find((line) => line.subTable === input);
  if (config) return config.lineName;

  // 5. 无法识别,返回原始输入
  return input;
}

/**
 * 获取所有产线名称(按顺序排列)
 */
export function getAllLineNames(): string[] {
  return PRODUCTION_LINES.sort((a, b) => a.order - b.order).map(
    (line) => line.lineName,
  );
}

/**
 * 获取所有产线显示名称(按顺序排列)
 */
export function getAllDisplayNames(): string[] {
  return PRODUCTION_LINES.sort((a, b) => a.order - b.order).map(
    (line) => line.displayName,
  );
}
