import {
  ensureProductionLinesLoaded,
  getAllLineNames,
  getLineNameBySubTable,
} from '#/config/production-lines';
import {
  getRecordBatchNumber,
  getRecordLot,
  getRecordOutput,
  getRecordSerial,
  getRecordSpec,
  getRecordTimestamp,
  normalizeColumnMetaList,
  type ColumnMeta,
} from '#/utils/production-fields';

import { buildApiUrl } from './config';
import { requestClient } from './request';

/** 列元数据缓存 sub_table|lineName -> columns */
const columnsCache = new Map<string, ColumnMeta[]>();

// 生产线数据接口类型定义
export interface ProductionData {
  ts: string; // 时间戳
  batch_id?: string; // 批次ID（可选）
  mbxh?: string; // 模板序号（可选）
  bzb?: number; // 包装重量
  bzzl?: number; // 包装总量
  bzzl_cumulative?: number; // 包装总量累计
  累计重量?: number; // 累计重量（中文字段名）
  '合计重量(kg)'?: number; // 合计重量（新字段名）
  lzs?: number; // 粒子数
  hj_cumulative?: number; // 合计累计（PBP纸袋产线专用）
  bztzl?: number; // 包装重量总量（THF灌冲产线专用）
  zbylxz?: string; // 自备压力小泽
  bclyl?: string; // 包材料类
  lot?: string; // 料号
  silo?: string; // 筒仓
  pj?: string; // 批号
  bsws?: string; // 包数温湿
  bznrsm?: string; // 包装内容说明
  tkbgys?: string; // 调控包装原始
  tdg?: string; // 调度工
  zkg?: string; // 质控工
  xcg?: string; // 现场工
  jdr?: string; // 检定人
  zbzg?: string; // 质保主管
  ycwyc?: string; // 原创物语称
  tkbgg?: string; // 调控包装工
  zbyl?: string; // 质保员
  fcz?: number; // 分厂长
  pczsd?: string; // 批次制式单
  lzscf?: boolean; // 粒子生产方
  group_name?: string; // 分组名称
  // 其他可能的字段（动态扩展）
  [key: string]: any; // 允许任意其他字段
}

export interface ProductionDataQueryOptions {
  endTime?: string;
  startTime?: string;
}

// 生产线表格信息
export interface ProductionTable {
  sub_table: string;
  super_table: string;
  limit: number;
  visible_columns: string[];
}

// 生产线表格列表响应
export interface ProductionTablesResponse {
  super_table: string;
  sub_tables: ProductionTable[];
  total_count: number;
}

// 数据库状态响应
export interface DatabaseStatusResponse {
  database_connected: boolean;
  database: string;
  host: string;
  tables: Array<{
    count: number;
    has_data: boolean;
    last_timestamp: string;
    table: string;
  }>;
}

/**
 * 获取生产线数据
 * @param sub_table 子表名称，如 d_127_0_0_1_5020
 * @param limit 返回数据条数限制，默认使用配置的limit
 */
export async function getProductionData(
  sub_table?: string,
  limit?: number,
  options?: ProductionDataQueryOptions,
): Promise<ProductionData[]> {
  const params: any = {};
  if (sub_table) params.sub_table = sub_table;
  if (limit) params.limit = limit;
  if (options?.startTime) params.start_time = options.startTime;
  if (options?.endTime) params.end_time = options.endTime;

  // 使用动态配置的 API 地址
  const apiUrl = await buildApiUrl('/api/production/data');
  params.format = 'json'; // 确保返回 JSON 而不是 HTML
  const url = `${apiUrl}?${new URLSearchParams(params)}`;

  const response = await fetch(url);

  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }

  const data = await response.json();
  return Array.isArray(data) ? data : [];
}

/**
 * 获取所有可用的生产线子表
 */
export async function getProductionTables(): Promise<ProductionTablesResponse> {
  try {
    const apiUrl = await buildApiUrl('/api/production/tables');
    const url = `${apiUrl}?format=json`; // 确保返回 JSON 而不是 HTML
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    return await response.json();
  } catch (error) {
    console.error('getProductionTables error:', error);
    throw error;
  }
}

/**
 * 获取数据库状态
 */
export async function getDatabaseStatus(): Promise<DatabaseStatusResponse> {
  const apiUrl = await buildApiUrl('/api/db/status');
  return requestClient.get('/api/db/status', {
    baseURL: apiUrl.replace('/api/db/status', ''),
  });
}

/**
 * 获取产线/子表列元数据（含 custom_name）
 * @param subTableOrLine 子表名或产线名（如 cp5_1 / CP5-1#）
 */
export async function getProductionColumns(
  subTableOrLine: string,
  forceRefresh = false,
): Promise<{
  sub_table: string;
  table_type?: string;
  columns: ColumnMeta[];
}> {
  const cacheKey = subTableOrLine;
  if (!forceRefresh && columnsCache.has(cacheKey)) {
    return {
      sub_table: subTableOrLine,
      columns: columnsCache.get(cacheKey) || [],
    };
  }

  const apiUrl = await buildApiUrl('/api/production/columns');
  const params = new URLSearchParams({
    sub_table: subTableOrLine,
    format: 'json',
  });
  const response = await fetch(`${apiUrl}?${params}`);
  if (!response.ok) {
    throw new Error(`HTTP error! status: ${response.status}`);
  }
  const raw = await response.json();
  const columns = normalizeColumnMetaList(raw);
  columnsCache.set(cacheKey, columns);
  // 同时用返回的 sub_table 做缓存键
  if (raw?.sub_table) {
    columnsCache.set(String(raw.sub_table), columns);
  }
  return {
    sub_table: raw?.sub_table || subTableOrLine,
    table_type: raw?.table_type,
    columns,
  };
}

export function clearProductionColumnsCache() {
  columnsCache.clear();
}

/**
 * 获取系统监控指标
 */
export async function getSystemMetrics() {
  try {
    const apiUrl = await buildApiUrl('/api/metrics/system');
    const url = `${apiUrl}?format=json`; // 确保返回 JSON 而不是 HTML
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }
    return await response.json();
  } catch (error) {
    console.error('getSystemMetrics error:', error);
    throw error;
  }
}

/**
 * 获取Modbus监控指标
 */
export async function getModbusMetrics() {
  const apiUrl = await buildApiUrl('/api/metrics/modbus');
  return requestClient.get('/api/metrics/modbus', {
    baseURL: apiUrl.replace('/api/metrics/modbus', ''),
  });
}

// 生产线状态接口类型定义
export interface LineStatus {
  name: string;
  status: 'down' | 'running' | 'warning';
  statusLabel: string;
  uptime: number;
  output: number;
  batchNumber?: string; // 批号
  serialNumber?: string; // 序号
  lotNo?: string; // LOT NO.
  specNumber?: string; // 规格号（PBP纸袋产线专用）
  testValue1?: number; // 包装机测试值1#（THF灌冲产线专用）
  testValue2?: number; // 包装机测试值2#（THF灌冲产线专用）
  testValue3?: number; // 包装机测试值3#（THF灌冲产线专用）
  testValue4?: number; // 包装机测试值4#（THF灌冲产线专用）
  hasAlert?: boolean; // 是否有当日告警（用于显示红色边框）
}

/**
 * 获取生产线实时状态（太空包状态）
 * 基于生产数据计算各产线的实时状态
 */
export async function getLineStatus(): Promise<LineStatus[]> {
  try {
    console.log('Starting getLineStatus...');
    // 产线显示名/映射优先来自后端 /api/production/lines
    await ensureProductionLinesLoaded();
    // 获取所有生产线表
    const tablesResp = await getProductionTables();
    console.log('Tables response:', tablesResp);

    const lines: LineStatus[] = [];

    // 处理后端返回的数组格式
    const subTables = Array.isArray(tablesResp)
      ? tablesResp
      : tablesResp.sub_tables || [];

    // 为每个生产线获取最新数据
    for (const table of subTables) {
      try {
        console.log(`Fetching data for table: ${table.sub_table}`);
        // 获取最新的一条数据
        const data = await getProductionData(table.sub_table, 1);
        console.log(`Data for ${table.sub_table}:`, data);
        console.log(`First record:`, data.length > 0 ? data[0] : 'No data');

        if (data.length > 0) {
          const latest = data[0];
          const name = extractLineName(table.sub_table);

          // 时间戳 / 产量 / 批号等：集中候选字段（P2），兼容中文显示名与技术列名
          const timestamp = getRecordTimestamp(latest);
          const status = timestamp ? calculateLineStatus(timestamp) : 'down';
          const output = getRecordOutput(latest);
          const batchNumber = getRecordBatchNumber(latest);
          const serialNumber = getRecordSerial(latest);
          const lotNo = getRecordLot(latest);

          let specNumber: string | undefined;
          let testValue1: number | undefined;
          let testValue2: number | undefined;
          let testValue3: number | undefined;
          let testValue4: number | undefined;

          if (name === 'PBP' || name === 'PBP#') {
            specNumber = getRecordSpec(latest) || undefined;
          }

          if (name === 'THF' || name === 'THF#') {
            const pickNum = (...keys: string[]) => {
              for (const k of keys) {
                if (
                  latest[k] !== undefined &&
                  latest[k] !== null &&
                  latest[k] !== ''
                ) {
                  const n = Number(latest[k]);
                  if (Number.isFinite(n)) return n;
                }
              }
              return undefined;
            };
            testValue1 = pickNum(
              '包装机测试值(kg)1#',
              '包装机测试值1#',
              'bzjcsz1_cn',
              'bzjcsz1',
              'test_value_1',
            );
            testValue2 = pickNum(
              '包装机测试值(kg)2#',
              '包装机测试值2#',
              'bzjcsz2_cn',
              'bzjcsz2',
              'test_value_2',
            );
            testValue3 = pickNum(
              '包装机测试值(kg)3#',
              '包装机测试值3#',
              'bzjcsz3_cn',
              'bzjcsz3',
              'test_value_3',
            );
            testValue4 = pickNum(
              '包装机测试值(kg)4#',
              '包装机测试值4#',
              'bzjcsz4_cn',
              'bzjcsz4',
              'test_value_4',
            );
          }

          lines.push({
            name,
            status,
            statusLabel: getStatusLabel(status),
            uptime: 0, // 可以后续根据实际需求计算
            output: Math.round(output * 100) / 100, // 保留两位小数
            batchNumber,
            serialNumber,
            lotNo,
            specNumber,
            testValue1,
            testValue2,
            testValue3,
            testValue4,
          });
        } else {
          console.warn(`No data available for ${table.sub_table}`);
        }
      } catch (error) {
        console.error(`Failed to fetch data for ${table.sub_table}:`, error);
      }
    }

    console.log('Final lines:', lines);
    return lines;
  } catch (error) {
    console.error('Failed to fetch line status:', error);
    throw error;
  }
}

/**
 * 从子表名提取产线名称。
 * 优先使用 /api/production/lines 缓存（ensureProductionLinesLoaded 之后）；
 * 仅保留极少数历史地址 fallback，不再维护完整硬编码表。
 */
function extractLineName(subTable: string): string {
  if (!subTable) return subTable;

  const fromCache = getLineNameBySubTable(subTable);
  if (fromCache) {
    // 总览历史展示曾用无 # 的 PBP/THF；若缓存是 PBP# 则统一用缓存标准名
    return fromCache;
  }

  // 遗留设备地址（本地模拟）— 映射到 fallback 表常见项
  const legacy: Record<string, string> = {
    d_127_0_0_1_5020: 'CP5-1#',
    d_127_0_0_1_5021: 'CP5-2#',
    d_127_0_0_1_5022: 'CP5-3#',
    d_127_0_0_1_5023: 'CP3#',
    d_127_0_0_1_5024: 'SSP1#',
    d_127_0_0_1_5025: 'SSP2#',
    d_127_0_0_1_5026: 'PBP#',
    d_127_0_0_1_5027: 'THF#',
  };
  if (legacy[subTable]) {
    return legacy[subTable];
  }

  return subTable;
}

/**
 * 获取所有产线状态（包括配置中的和补充的虚拟产线）
 */
export async function getAllLineStatus(): Promise<LineStatus[]> {
  const lines: LineStatus[] = [];

  await ensureProductionLinesLoaded();

  try {
    // 首先获取真实配置的产线数据
    const realLines = await getLineStatus();
    lines.push(...realLines);
  } catch (error) {
    console.error('Failed to get real line status:', error);
  }

  // 名单来自后端元数据（或 FALLBACK），不再写死 8 条
  const allLineNames = getAllLineNames();

  // 检查哪些产线还没有数据，添加占位符
  for (const lineName of allLineNames) {
    // 兼容历史无 # 的 name
    const exists = lines.some(
      (line) =>
        line.name === lineName ||
        line.name === lineName.replace(/#$/, '') ||
        lineName === `${line.name}#`,
    );
    if (!exists) {
      lines.push({
        name: lineName,
        status: 'down',
        statusLabel: '待机',
        uptime: 0,
        output: 0,
      });
    }
  }

  // 按 getAllLineNames 顺序排序
  return lines.sort((a, b) => {
    const order = getAllLineNames();
    const ia = order.indexOf(a.name);
    const ib = order.indexOf(b.name);
    const sa = ia === -1 ? 999 : ia;
    const sb = ib === -1 ? 999 : ib;
    return sa - sb;
  });
}

/**
 * 拉取产线元数据（供页面直接使用）
 */
export async function getProductionLinesMeta(forceRefresh = false) {
  await ensureProductionLinesLoaded(forceRefresh);
  return getAllLineNames();
}

/**
 * 根据最新数据时间戳计算产线状态
 */
function calculateLineStatus(
  timestamp: string,
): 'down' | 'running' | 'warning' {
  const dataTime = new Date(timestamp).getTime();
  const now = Date.now();
  const diffMinutes = (now - dataTime) / 1000 / 60;

  // 如果数据在5分钟内，认为运行中
  if (diffMinutes < 5) {
    return 'running';
  }
  // 5-15分钟，警告状态
  if (diffMinutes < 15) {
    return 'warning';
  }
  // 超过15分钟，脱机状态
  return 'down';
}

/**
 * 获取状态标签
 */
function getStatusLabel(status: 'down' | 'running' | 'warning'): string {
  const labels = {
    running: '生产中',
    warning: '告警',
    down: '待机',
  };
  return labels[status] || '未知';
}

// ============= 告警中心 API =============

/**
 * 告警查询参数
 */
export interface AlertQueryParams {
  start_date?: string;
  end_date?: string;
  production_line?: string;
  alert_type?: string;
  is_read?: boolean;
  limit?: number;
  offset?: number;
}

/**
 * 告警数据
 */
export interface Alert {
  timestamp: string;
  id: string;
  productionLine: string;
  type: string;
  title: string;
  message: string;
  fieldName: string;
  fieldValue: any;
  thresholdConfig?: any;
  isRead: boolean;
  date: string;
}

/**
 * 告警查询响应
 */
export interface AlertQueryResponse {
  success: boolean;
  total: number;
  data: Alert[];
  page: number;
  pageSize: number;
}

/**
 * 查询告警列表
 */
export async function queryAlerts(
  params: AlertQueryParams,
): Promise<AlertQueryResponse> {
  try {
    const apiUrl = await buildApiUrl('/api/alerts/query');
    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(params),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('queryAlerts error:', error);
    throw error;
  }
}

/**
 * 创建告警
 */
export async function createAlert(alertData: {
  alert_type: string;
  field_name: string;
  field_value: any;
  message: string;
  production_line: string;
  threshold_config?: any;
  title: string;
}): Promise<{ alert_id: string; message: string; success: boolean }> {
  try {
    const apiUrl = await buildApiUrl('/api/alerts');
    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(alertData),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('createAlert error:', error);
    throw error;
  }
}

/**
 * 删除告警
 */
export async function deleteAlert(
  alertId: string,
): Promise<{ message: string; success: boolean }> {
  try {
    const apiUrl = await buildApiUrl(`/api/alerts/${alertId}`);
    const response = await fetch(apiUrl, {
      method: 'DELETE',
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('deleteAlert error:', error);
    throw error;
  }
}

/**
 * 标记告警为已读
 */
export async function markAlertAsRead(
  alertId: string,
): Promise<{ message: string; success: boolean }> {
  try {
    const apiUrl = await buildApiUrl(`/api/alerts/${alertId}/read`);
    const response = await fetch(apiUrl, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({}),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('markAlertAsRead error:', error);
    throw error;
  }
}

/**
 * 批量标记告警为已读
 */
export async function markAlertsAsReadBatch(
  alertIds: string[],
): Promise<{ count?: number; message: string; success: boolean }> {
  try {
    const apiUrl = await buildApiUrl('/api/alerts/read/batch');
    const response = await fetch(apiUrl, {
      method: 'PUT',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ alert_ids: alertIds }),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('markAlertsAsReadBatch error:', error);
    throw error;
  }
}

/**
 * 批量删除告警
 */
export async function deleteAlertsInBatch(
  alertIds: string[],
): Promise<{ message: string; success: boolean }> {
  try {
    const apiUrl = await buildApiUrl('/api/alerts/batch');
    const response = await fetch(apiUrl, {
      method: 'DELETE',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ alert_ids: alertIds }),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return await response.json();
  } catch (error) {
    console.error('deleteAlertsInBatch error:', error);
    throw error;
  }
}
