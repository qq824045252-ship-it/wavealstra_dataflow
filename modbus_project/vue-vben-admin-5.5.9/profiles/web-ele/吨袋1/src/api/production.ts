import { buildApiUrl } from './config';
import { requestClient } from './request';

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
 * 获取生产线实时状态（吨袋机状态）
 * 基于生产数据计算各产线的实时状态
 */
export async function getLineStatus(): Promise<LineStatus[]> {
  try {
    console.log('Starting getLineStatus...');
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

          // 计算状态：基于最新数据的时间戳（兼容 ts 和 日期时间 两种列名）
          const timestamp = latest.ts || latest['日期时间'];

          // 调试日志：输出时间戳信息
          console.log(
            `Line ${name}: ts=${latest.ts}, 日期时间=${latest['日期时间']}, timestamp=${timestamp}`,
          );

          // 如果时间戳无效，默认为脱机状态
          const status = timestamp ? calculateLineStatus(timestamp) : 'down';

          // 使用新字段名 "合计重量(kg)" 作为当前批次合计重量
          // 根据不同产线类型尝试不同的累计字段：
          // - 吨袋机(CP5/CP3/SSP): 合计重量(kg) 或 累计重量 或 bzzl_cumulative
          // - 纸袋(PBP): hj_cumulative
          // - 灌冲(THF): 没有累计字段，使用 bztzl (包装重量)
          let output = 0;

          // 检查并输出调试信息，帮助定位问题
          console.log('Processing data for line:', name);
          console.log('Full data object:', latest);

          if (
            latest['合计质量(kg)'] !== undefined &&
            latest['合计质量(kg)'] !== null
          ) {
            // PBP纸袋产线专用字段
            output = Number(latest['合计质量(kg)']);
            console.log(
              'Using 合计质量(kg) field:',
              latest['合计质量(kg)'],
              'output:',
              output,
            );
          } else if (
            latest['合计重量(kg)'] !== undefined &&
            latest['合计重量(kg)'] !== null
          ) {
            output = Number(latest['合计重量(kg)']);
            console.log(
              'Using 合计重量(kg) field:',
              latest['合计重量(kg)'],
              'output:',
              output,
            );
          } else if (
            latest['累计重量'] !== undefined &&
            latest['累计重量'] !== null
          ) {
            output = Number(latest['累计重量']);
            console.log(
              'Using 累计重量 field:',
              latest['累计重量'],
              'output:',
              output,
            );
          } else if (
            latest.bzzl_cumulative !== undefined &&
            latest.bzzl_cumulative !== null
          ) {
            output = Number(latest.bzzl_cumulative);
            console.log(
              'Using bzzl_cumulative field:',
              latest.bzzl_cumulative,
              'output:',
              output,
            );
          } else if (
            latest.hj_cumulative !== undefined &&
            latest.hj_cumulative !== null
          ) {
            output = Number(latest.hj_cumulative);
            console.log(
              'Using hj_cumulative field:',
              latest.hj_cumulative,
              'output:',
              output,
            );
          } else if (latest.bztzl !== undefined && latest.bztzl !== null) {
            // THF 灌冲产线，使用包装重量
            output = Number(latest.bztzl);
            console.log('Using bztzl field:', latest.bztzl, 'output:', output);
          } else if (latest.bzzl !== undefined && latest.bzzl !== null) {
            output = Number(latest.bzzl);
            console.log('Using bzzl field:', latest.bzzl, 'output:', output);
          } else if (latest.bzb !== undefined && latest.bzb !== null) {
            output = Number(latest.bzb);
            console.log('Using bzb field:', latest.bzb, 'output:', output);
          } else {
            console.log('No valid field found for output calculation');
          }

          console.log(`Line ${name}: status=${status}, output=${output}`);

          // 获取批号、序号、LOT NO.
          const batchNumber =
            latest['批号'] ||
            latest.batch_id ||
            latest.batch ||
            latest.pj ||
            '';
          const serialNumber = latest['序号'] || latest.mbxh || '';
          const lotNo = latest['LOT NO.'] || latest.lot || '';

          // 根据产线类型获取特定字段
          let specNumber: string | undefined; // PBP 规格号
          let testValue1: number | undefined; // THF 测试值1
          let testValue2: number | undefined; // THF 测试值2
          let testValue3: number | undefined; // THF 测试值3
          let testValue4: number | undefined; // THF 测试值4

          // PBP 纸袋产线 - 获取规格号
          if (name === 'PBP') {
            specNumber = latest['规格号'] || latest.spec_number || '';
          }

          // THF 灌冲产线 - 获取包装机测试值
          if (name === 'THF') {
            // 尝试多种可能的字段名
            testValue1 =
              latest['包装机测试值(kg)1#'] === undefined
                ? latest['包装机测试值1#'] === undefined
                  ? latest.bzjcsz1 === undefined
                    ? latest.test_value_1 === undefined
                      ? undefined
                      : Number(latest.test_value_1)
                    : Number(latest.bzjcsz1)
                  : Number(latest['包装机测试值1#'])
                : Number(latest['包装机测试值(kg)1#']);

            testValue2 =
              latest['包装机测试值(kg)2#'] === undefined
                ? latest['包装机测试值2#'] === undefined
                  ? latest.bzjcsz2 === undefined
                    ? latest.test_value_2 === undefined
                      ? undefined
                      : Number(latest.test_value_2)
                    : Number(latest.bzjcsz2)
                  : Number(latest['包装机测试值2#'])
                : Number(latest['包装机测试值(kg)2#']);

            testValue3 =
              latest['包装机测试值(kg)3#'] === undefined
                ? latest['包装机测试值3#'] === undefined
                  ? latest.bzjcsz3 === undefined
                    ? latest.test_value_3 === undefined
                      ? undefined
                      : Number(latest.test_value_3)
                    : Number(latest.bzjcsz3)
                  : Number(latest['包装机测试值3#'])
                : Number(latest['包装机测试值(kg)3#']);

            testValue4 =
              latest['包装机测试值(kg)4#'] === undefined
                ? latest['包装机测试值4#'] === undefined
                  ? latest.bzjcsz4 === undefined
                    ? latest.test_value_4 === undefined
                      ? undefined
                      : Number(latest.test_value_4)
                    : Number(latest.bzjcsz4)
                  : Number(latest['包装机测试值4#'])
                : Number(latest['包装机测试值(kg)4#']);

            // 调试日志：输出 THF 的所有字段，帮助排查
            console.log('THF 产线数据调试:');
            console.log('完整数据对象:', latest);
            console.log('testValue1:', testValue1);
            console.log('testValue2:', testValue2);
            console.log('testValue3:', testValue3);
            console.log('testValue4:', testValue4);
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
 * 从子表名提取产线名称
 * 例如：d_127_0_0_1_5020 -> CP1#
 */
function extractLineName(subTable: string): string {
  // 实际数据库子表名映射（当前配置使用）
  if (subTable === 'bbpm_1') return 'BBPM-1#';
  if (subTable === 'cp5_1') return 'CP5-1#';
  if (subTable === 'cp5_2') return 'CP5-2#';
  if (subTable === 'cp5_3') return 'CP5-3#';
  if (subTable === 'cp3') return 'CP3#';
  if (subTable === 'ssp1') return 'SSP1#';
  if (subTable === 'ssp2') return 'SSP2#';
  if (subTable === 'pbp' || subTable === 'pbp_merged') return 'PBP';
  if (subTable === 'thf') return 'THF';

  // 保留旧的 IP 格式匹配（备用，兼容旧配置）
  if (subTable === 'd_127_0_0_1_5020') return 'CP5-1#';
  if (subTable === 'd_127_0_0_1_5021') return 'CP5-2#';
  if (subTable === 'd_127_0_0_1_5022') return 'CP5-3#';
  if (subTable === 'd_127_0_0_1_5023') return 'CP3#';
  if (subTable === 'd_127_0_0_1_5024') return 'SSP1#';
  if (subTable === 'd_127_0_0_1_5025') return 'SSP2#';
  if (subTable === 'd_127_0_0_1_5026') return 'PBP';
  if (subTable === 'd_127_0_0_1_5027') return 'THF';

  // 模式匹配: 根据 IP 段的命名规则（备用规则）
  const match = subTable.match(/d_192_168_3_(\d+)_(\d+)/);
  if (match) {
    const [, device, port] = match;
    if (device === '51' || port === '5051') return 'CP1#';
    if (device === '52' || port === '5052') return 'CP2#';
    if (device === '53' || port === '5053') return 'CP3#';
    if (device === '3') return 'CP4#';
    return `CP${device}#`;
  }

  // 无法识别时，返回原始表名以便排查
  return subTable;
}

/**
 * 获取所有产线状态（包括配置中的和补充的虚拟产线）
 */
export async function getAllLineStatus(): Promise<LineStatus[]> {
  const lines: LineStatus[] = [];

  try {
    // 首先获取真实配置的产线数据
    const realLines = await getLineStatus();
    lines.push(...realLines);
  } catch (error) {
    console.error('Failed to get real line status:', error);
  }

  // 定义需要显示的所有产线（统一命名）
  const allLineNames = [
    'CP5-1#',
    'CP5-2#',
    'CP5-3#',
    'CP3#',
    'SSP1#',
    'SSP2#',
    'PBP',
    'THF',
  ];

  // 检查哪些产线还没有数据，添加占位符
  for (const lineName of allLineNames) {
    const exists = lines.some((line) => line.name === lineName);
    if (!exists) {
      // 为缺失的产线创建占位数据
      lines.push({
        name: lineName,
        status: 'down',
        statusLabel: '待机',
        uptime: 0,
        output: 0,
      });
    }
  }

  // 按产线名称排序
  return lines.sort((a, b) => {
    const order = [
      'CP5-1#',
      'CP5-2#',
      'CP5-3#',
      'CP3#',
      'SSP1#',
      'SSP2#',
      'PBP',
      'THF',
    ];
    return order.indexOf(a.name) - order.indexOf(b.name);
  });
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
