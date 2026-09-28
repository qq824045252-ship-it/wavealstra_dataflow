"""
统计分析与报表导出 API
专门处理大数据量的统计导出任务
"""

import asyncio
import csv
import io
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from services.config import get_app_dir
from typing import Any, Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

from services.config import load_config, THRESHOLD_CONFIG_DIR
from services.database import get_tdengine_connection
from services.threshold_utils import get_threshold_alarm_level

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


# ==================== 阈值检查相关函数 ====================

def load_threshold_config(device_id: str) -> dict:
    """加载阈值配置"""
    if not device_id:
        return {}
    path = THRESHOLD_CONFIG_DIR / f"{device_id}_threshold.json"
    if not path.exists():
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.warning(f"加载阈值配置失败 {path}: {e}")
        return {}


def normalize_device_id(sub_table: str) -> str:
    """根据子表名称获取设备ID"""
    if not isinstance(sub_table, str):
        return ""
    s = sub_table.lower().strip()
    
    # 根据子表名称映射到设备ID
    # 子表名称格式: d_IP地址_端口 (IP地址中的.替换为_)
    # 例如: d_127_0_0_1_5020 -> cp5_1
    table_to_device = {
        'd_127_0_0_1_5020': 'cp5_1',  # CP5-1#
        'd_127_0_0_1_5021': 'cp5_2',  # CP5-2#
        'd_127_0_0_1_5022': 'cp5_3',  # CP5-3#
        'd_127_0_0_1_5023': 'cp3',    # CP3
        'd_127_0_0_1_5024': 'ssp1',   # SSP1#
        'd_127_0_0_1_5025': 'ssp2',   # SSP2#
        # 以下产线暂无阈值配置
        # 'd_127_0_0_1_5026': 'pbp',  # PBP
        # 'd_127_0_0_1_5027': 'thf',  # THF
    }
    
    return table_to_device.get(s, "")


def get_threshold_rules(sub_table: str, column_mapping: dict) -> dict:
    """获取该产线的阈值规则
    
    Args:
        sub_table: 子表名称
        column_mapping: 列名映射 {原始列名: 显示列名}
    
    Returns:
        {列名: rule}
    """
    device_id = normalize_device_id(sub_table)
    cfg = load_threshold_config(device_id)
    if not cfg or not isinstance(cfg.get('configs'), list):
        return {}
    
    rules = {}
    for item in cfg['configs']:
        if not isinstance(item, dict):
            continue
        if item.get('enabled', True) is False:
            continue
        field = item.get('field')
        name = item.get('name')
        aliases = []
        for alias in (field, name):
            if alias and alias not in aliases:
                aliases.append(alias)
        if field and field in column_mapping:
            display_alias = column_mapping[field]
            if display_alias not in aliases:
                aliases.append(display_alias)
        if not aliases:
            continue

        threshold_mode = str(item.get('thresholdMode') or 'fixed').lower()
        warning_min = item.get('warningMin')
        warning_max = item.get('warningMax')
        critical_min = item.get('criticalMin')
        critical_max = item.get('criticalMax')
        warning_offset_min = item.get('warningOffsetMin')
        warning_offset_max = item.get('warningOffsetMax')
        critical_offset_min = item.get('criticalOffsetMin')
        critical_offset_max = item.get('criticalOffsetMax')
        ref_field = item.get('refField')

        has_fixed_rule = any(v is not None for v in [warning_min, warning_max, critical_min, critical_max])
        has_dynamic_rule = bool(ref_field) and any(
            v is not None for v in [warning_offset_min, warning_offset_max, critical_offset_min, critical_offset_max]
        )
        if not has_fixed_rule and not has_dynamic_rule:
            continue

        rule = {
            "field": field,
            "name": name,
            "thresholdMode": threshold_mode,
            "refField": ref_field,
            "zeroGuardAbs": item.get('zeroGuardAbs'),
            "warningOffsetMin": warning_offset_min,
            "warningOffsetMax": warning_offset_max,
            "criticalOffsetMin": critical_offset_min,
            "criticalOffsetMax": critical_offset_max,
            "enabled": item.get('enabled', True),
            "warningMin": warning_min,
            "warningMax": warning_max,
            "criticalMin": critical_min,
            "criticalMax": critical_max,
        }
        for alias in aliases:
            rules[alias] = rule
    return rules


def build_alarm_column_name(display_col: str) -> str:
    return f"{display_col}报警"


def check_threshold(value, rule: dict, row_context: Optional[dict] = None) -> str:
    """检查值是否超过阈值，返回告警级别：'critical'、'warning' 或 ''。"""
    return get_threshold_alarm_level(value, rule, row_context=row_context) or ''


def get_alarm_symbol(value, col_name: str, threshold_rules: dict, row_context: Optional[dict] = None) -> str:
    rule = threshold_rules.get(col_name)
    if not rule:
        return ''
    level = check_threshold(value, rule, row_context=row_context)
    if level == 'critical':
        return '⚠⚠'
    if level == 'warning':
        return '⚠'
    return ''


# ==================== 阈值检查相关函数结束 ====================

# 后台导出任务存储
_export_tasks: Dict[str, Dict[str, Any]] = {}
_executor = ThreadPoolExecutor(max_workers=4)


class ExportRequest(BaseModel):
    """导出请求模型"""
    sub_tables: List[str]
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    columns: Optional[List[str]] = None
    filter_field: Optional[str] = None
    filter_value: Optional[str] = None
    max_rows: Optional[int] = None
    format: str = "csv"


class BackgroundExportRequest(BaseModel):
    """后台导出请求模型"""
    sub_tables: List[str]
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    columns: Optional[List[str]] = None
    filter_field: Optional[str] = None
    filter_value: Optional[str] = None
    max_rows: Optional[int] = None
    format: str = "excel"  # excel 或 csv


@router.post("/statistics-export")
async def statistics_export(request: ExportRequest):
    """
    统计数据流式导出（优化版）
    
    特点：
    - 流式传输，不占用大量内存
    - 分批查询，避免数据库压力
    - 支持大数据量导出
    
    参数：
    - sub_tables: 子表列表
    - start_time: 开始时间 (ISO格式)
    - end_time: 结束时间 (ISO格式)
    - columns: 导出列（可选）
    - filter_field: 过滤字段（可选）
    - filter_value: 过滤值（可选）
    - max_rows: 最大导出行数（可选）
    - format: 导出格式 (csv)
    """
    
    if request.format.lower() != "csv":
        raise HTTPException(status_code=400, detail="当前仅支持 CSV 导出")

    cfg = load_config()

    # 构建产线名称映射（从 db_query_config.json 的 line_to_sub_table_mapping）
    line_name_map = {}
    if hasattr(cfg, 'line_to_sub_table_mapping') and cfg.line_to_sub_table_mapping:
        for friendly_name, sub_table in cfg.line_to_sub_table_mapping.items():
            line_name_map[sub_table] = friendly_name
        logger.info(f"从 db_query_config.json 的 line_to_sub_table_mapping 加载了 {len(line_name_map)} 个产线映射")

    # 如果没有映射，使用表名本身
    for sub_table in request.sub_tables:
        if sub_table not in line_name_map:
            line_name_map[sub_table] = sub_table

    # 解析时间
    def parse_dt(s: Optional[str]) -> Optional[datetime]:
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace("Z", ""))
        except Exception:
            raise HTTPException(status_code=400, detail=f"无效的时间格式: {s}")

    dt_start = parse_dt(request.start_time)
    dt_end = parse_dt(request.end_time)

    # 流式生成器函数
    def generate_csv():
        """流式生成CSV数据"""
        conn = None
        try:
            conn = get_tdengine_connection(cfg.database)
            cursor = conn.cursor()
            
            # CSV表头
            output = io.StringIO()
            writer = csv.writer(output)
            
            # 构建表头列表（使用中文显示名）
            header_row = ["序号", "产线", "时间戳"]
            header_column_mapping = {}  # 用于表头的列名映射
            if request.sub_tables:
                # 获取第一个表的列信息作为表头参考
                first_table = request.sub_tables[0]
                table_cfg = next((t for t in cfg.tables if t.sub_table == first_table), None)
                if table_cfg:
                    # 构建列名映射
                    for col in table_cfg.columns:
                        col_name = col["name"]
                        custom_name = col.get("custom_name", "").strip()
                        header_column_mapping[col_name] = custom_name if custom_name else col_name
                    
                    visible_columns = [c["name"] for c in table_cfg.columns if c.get("visible", True)]
                    export_columns = request.columns if request.columns else visible_columns
                    # 过滤掉时间戳列，并转换为显示名
                    for col in export_columns:
                        if col != table_cfg.timestamp_column:
                            display_col = header_column_mapping.get(col, col)
                            header_row.append(display_col)
                            header_row.append(build_alarm_column_name(display_col))
            
            writer.writerow(header_row)
            yield output.getvalue()
            
            total_exported = 0
            row_number = 1
            BATCH_SIZE = 5000  # 每批次查询行数，减小以避免内存峰值
            
            for sub_table in request.sub_tables:
                # 获取产线友好名称
                line_name = line_name_map.get(sub_table, sub_table)

                # 查找表配置
                table_cfg = next((t for t in cfg.tables if t.sub_table == sub_table), None)
                if not table_cfg:
                    logger.warning(f"Sub-table not in config: {sub_table}")
                    continue

                # 确定列
                visible_columns = [c["name"] for c in table_cfg.columns if c.get("visible", True)]
                export_columns = request.columns if request.columns else visible_columns

                # 构建列名映射（原始列名 -> 显示列名）
                column_mapping = {}
                for col in table_cfg.columns:
                    col_name = col["name"]
                    custom_name = col.get("custom_name", "").strip()
                    column_mapping[col_name] = custom_name if custom_name else col_name

                # 获取该产线的阈值规则（使用显示列名匹配）
                threshold_rules = get_threshold_rules(sub_table, column_mapping)
                logger.info(f"阈值规则 for {sub_table} ({line_name}): {list(threshold_rules.keys())}")

                # 先确保列存在
                cursor.execute(f"DESCRIBE {table_cfg.database_name}.{sub_table}")
                actual_cols = {row[0] for row in cursor.fetchall()}
                query_cols = [c for c in export_columns if c in actual_cols]
                if table_cfg.timestamp_column not in query_cols:
                    query_cols = [table_cfg.timestamp_column] + query_cols

                # 构建 where 条件
                where_clauses = []
                if dt_start:
                    where_clauses.append(
                        f"{table_cfg.timestamp_column} >= '{dt_start.strftime('%Y-%m-%d %H:%M:%S')}'"
                    )
                if dt_end:
                    where_clauses.append(
                        f"{table_cfg.timestamp_column} <= '{dt_end.strftime('%Y-%m-%d %H:%M:%S')}'"
                    )
                if request.filter_field and request.filter_value and request.filter_field in actual_cols:
                    safe_val = str(request.filter_value).replace("'", "''")
                    where_clauses.append(f"{request.filter_field} = '{safe_val}'")
                where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

                # 分批查询
                offset = 0
                while True:
                    # 检查是否达到最大行数限制
                    if request.max_rows and total_exported >= request.max_rows:
                        logger.info(f"Reached max_rows limit: {request.max_rows}")
                        break
                    
                    # 计算本批次应该查询的行数
                    current_batch_size = BATCH_SIZE
                    if request.max_rows:
                        remaining = request.max_rows - total_exported
                        current_batch_size = min(BATCH_SIZE, remaining)
                    
                    query = f"""
                    SELECT {', '.join(query_cols)}
                    FROM {table_cfg.database_name}.{sub_table}
                    {where_sql}
                    ORDER BY {table_cfg.timestamp_column} DESC
                    LIMIT {current_batch_size} OFFSET {offset}
                    """

                    logger.info(f"Export batch: {sub_table} offset={offset}, size={current_batch_size}")
                    cursor.execute(query)
                    rows = cursor.fetchall()
                    
                    if not rows:
                        break
                    
                    # 流式写入当前批次数据
                    output = io.StringIO()
                    writer = csv.writer(output)
                    
                    col_index = {name: idx for idx, name in enumerate(query_cols)}
                    ts_col_idx = col_index.get(table_cfg.timestamp_column, 0)
                    
                    for row in rows:
                        ts_val = row[ts_col_idx]
                        ts_str = ts_val.isoformat() if hasattr(ts_val, "isoformat") else str(ts_val)
                        raw_row_context = {
                            name: row[idx] for name, idx in col_index.items() if idx < len(row)
                        }

                        # 构建数据行（使用友好名称）
                        data_row = [row_number, line_name, ts_str]
                        
                        for name in query_cols:
                            if name == table_cfg.timestamp_column:
                                continue
                            idx = col_index.get(name)
                            raw_value = row[idx] if (idx is not None and idx < len(row)) else None
                            value = raw_value
                            # 格式化数值
                            if isinstance(value, float):
                                value = round(value, 2)
                            
                            display_col = column_mapping.get(name, name)
                            data_row.append(value)
                            data_row.append(get_alarm_symbol(raw_value, name, threshold_rules, row_context=raw_row_context))
                        
                        writer.writerow(data_row)
                        row_number += 1
                    
                    total_exported += len(rows)
                    yield output.getvalue()
                    
                    # 如果返回的行数少于batch size，说明已经是最后一批
                    if len(rows) < current_batch_size:
                        break
                    
                    offset += current_batch_size
                    
                    # 达到最大行数
                    if request.max_rows and total_exported >= request.max_rows:
                        break
                
                logger.info(f"Completed: {sub_table}, total={total_exported}")

            cursor.close()
            logger.info(f"Export finished: {total_exported} rows")
            
        except Exception as e:
            logger.error(f"CSV generation error: {e}", exc_info=True)
            raise
        finally:
            if conn:
                conn.close()

    try:
        filename = f"statistics_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        return StreamingResponse(
            generate_csv(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f"attachment; filename={filename}",
                "X-Total-Rows": "streaming"
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Export error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"导出失败: {str(e)}")


def _do_background_export(task_id: str, request_data: dict, cfg):
    """后台执行导出任务"""
    export_dir = get_app_dir() / "reports" / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        _export_tasks[task_id]["status"] = "processing"
        _export_tasks[task_id]["progress"] = 0
        
        conn = get_tdengine_connection(cfg.database)
        cursor = conn.cursor()
        
        # 解析时间
        def parse_dt(s: Optional[str]) -> Optional[datetime]:
            if not s:
                return None
            try:
                return datetime.fromisoformat(s.replace("Z", ""))
            except:
                return None
        
        dt_start = parse_dt(request_data.get("start_time"))
        dt_end = parse_dt(request_data.get("end_time"))
        
        # 准备导出文件
        format_type = request_data.get("format", "csv").lower()
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if format_type == "excel":
            try:
                import openpyxl
                filepath = export_dir / f"export_{task_id}_{timestamp}.xlsx"
                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = "Export Data"
            except ImportError:
                logger.warning("openpyxl not installed, falling back to CSV")
                format_type = "csv"
        
        if format_type == "csv":
            filepath = export_dir / f"export_{task_id}_{timestamp}.csv"
            csv_file = open(filepath, 'w', newline='', encoding='utf-8-sig')
            writer = csv.writer(csv_file)
        
        # 写入表头（使用中文显示名）
        header_row = ["序号", "产线", "时间戳"]
        sub_tables = request_data.get("sub_tables", [])
        header_column_mapping = {}  # 用于表头的列名映射
        
        if sub_tables:
            first_table = sub_tables[0]
            table_cfg = next((t for t in cfg.tables if t.sub_table == first_table), None)
            if table_cfg:
                # 构建列名映射
                for col in table_cfg.columns:
                    col_name = col["name"]
                    custom_name = col.get("custom_name", "").strip()
                    header_column_mapping[col_name] = custom_name if custom_name else col_name
                
                visible_columns = [c["name"] for c in table_cfg.columns if c.get("visible", True)]
                export_columns = request_data.get("columns") or visible_columns
                # 过滤掉时间戳列，并转换为显示名
                for col in export_columns:
                    if col != table_cfg.timestamp_column:
                        display_col = header_column_mapping.get(col, col)
                        header_row.append(display_col)
                        header_row.append(build_alarm_column_name(display_col))
        
        if format_type == "excel":
            ws.append(header_row)
        else:
            writer.writerow(header_row)
        
        total_exported = 0
        row_number = 1
        BATCH_SIZE = 5000
        total_tables = len(sub_tables)
        
        for table_idx, sub_table in enumerate(sub_tables):
            table_cfg = next((t for t in cfg.tables if t.sub_table == sub_table), None)
            if not table_cfg:
                continue
            
            visible_columns = [c["name"] for c in table_cfg.columns if c.get("visible", True)]
            export_columns = request_data.get("columns") or visible_columns
            
            # 构建列名映射（原始列名 -> 显示列名）
            column_mapping = {}
            for col in table_cfg.columns:
                col_name = col["name"]
                custom_name = col.get("custom_name", "").strip()
                column_mapping[col_name] = custom_name if custom_name else col_name
            
            # 获取该产线的阈值规则（使用显示列名匹配）
            threshold_rules = get_threshold_rules(sub_table, column_mapping)
            
            cursor.execute(f"DESCRIBE {table_cfg.database_name}.{sub_table}")
            actual_cols = {row[0] for row in cursor.fetchall()}
            query_cols = [c for c in export_columns if c in actual_cols]
            if table_cfg.timestamp_column not in query_cols:
                query_cols = [table_cfg.timestamp_column] + query_cols
            
            where_clauses = []
            if dt_start:
                where_clauses.append(f"{table_cfg.timestamp_column} >= '{dt_start.strftime('%Y-%m-%d %H:%M:%S')}'")
            if dt_end:
                where_clauses.append(f"{table_cfg.timestamp_column} <= '{dt_end.strftime('%Y-%m-%d %H:%M:%S')}'")
            
            filter_field = request_data.get("filter_field")
            filter_value = request_data.get("filter_value")
            if filter_field and filter_value and filter_field in actual_cols:
                safe_val = str(filter_value).replace("'", "''")
                where_clauses.append(f"{filter_field} = '{safe_val}'")
            
            where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
            
            offset = 0
            while True:
                max_rows = request_data.get("max_rows")
                if max_rows and total_exported >= max_rows:
                    break
                
                current_batch_size = BATCH_SIZE
                if max_rows:
                    remaining = max_rows - total_exported
                    current_batch_size = min(BATCH_SIZE, remaining)
                
                query = f"""
                SELECT {', '.join(query_cols)}
                FROM {table_cfg.database_name}.{sub_table}
                {where_sql}
                ORDER BY {table_cfg.timestamp_column} DESC
                LIMIT {current_batch_size} OFFSET {offset}
                """
                
                cursor.execute(query)
                rows = cursor.fetchall()
                
                if not rows:
                    break
                
                col_index = {name: idx for idx, name in enumerate(query_cols)}
                ts_col_idx = col_index.get(table_cfg.timestamp_column, 0)
                
                for row in rows:
                    ts_val = row[ts_col_idx]
                    ts_str = ts_val.isoformat() if hasattr(ts_val, "isoformat") else str(ts_val)
                    raw_row_context = {
                        name: row[idx] for name, idx in col_index.items() if idx < len(row)
                    }
                    
                    data_row = [row_number, sub_table, ts_str]
                    
                    for name in query_cols:
                        if name == table_cfg.timestamp_column:
                            continue
                        idx = col_index.get(name)
                        raw_value = row[idx] if (idx is not None and idx < len(row)) else None
                        value = raw_value
                        if isinstance(value, float):
                            value = round(value, 2)
                        
                        data_row.append(value)
                        data_row.append(get_alarm_symbol(raw_value, name, threshold_rules, row_context=raw_row_context))
                    
                    if format_type == "excel":
                        ws.append(data_row)
                    else:
                        writer.writerow(data_row)
                    
                    row_number += 1
                
                total_exported += len(rows)
                
                # 更新进度
                progress = int((table_idx + offset / 10000) / total_tables * 100)
                _export_tasks[task_id]["progress"] = min(progress, 99)
                
                if len(rows) < current_batch_size:
                    break
                
                offset += current_batch_size
                
                if max_rows and total_exported >= max_rows:
                    break
        
        cursor.close()
        conn.close()
        
        # 保存文件
        if format_type == "excel":
            wb.save(filepath)
        else:
            csv_file.close()
        
        # 更新任务状态
        _export_tasks[task_id]["status"] = "completed"
        _export_tasks[task_id]["progress"] = 100
        _export_tasks[task_id]["file_path"] = str(filepath)
        _export_tasks[task_id]["total_rows"] = total_exported
        _export_tasks[task_id]["completed_at"] = datetime.now().isoformat()
        
        logger.info(f"Background export completed: {task_id}, rows={total_exported}")
        
    except Exception as e:
        logger.error(f"Background export failed: {task_id}, error={e}", exc_info=True)
        _export_tasks[task_id]["status"] = "failed"
        _export_tasks[task_id]["error"] = str(e)


@router.post("/statistics-export/background")
async def statistics_export_background(request: BackgroundExportRequest):
    """
    后台异步导出（适合超大数据量）
    
    特点：
    - 异步执行，不阻塞请求
    - 支持Excel和CSV格式
    - 可查询导出进度
    - 完成后下载文件
    
    返回：任务ID，用于查询进度和下载
    """
    cfg = load_config()
    
    task_id = str(uuid.uuid4())
    _export_tasks[task_id] = {
        "task_id": task_id,
        "status": "pending",  # pending, processing, completed, failed
        "progress": 0,
        "created_at": datetime.now().isoformat(),
        "request": request.dict()
    }
    
    # 提交到线程池执行
    _executor.submit(_do_background_export, task_id, request.dict(), cfg)
    
    return {
        "success": True,
        "task_id": task_id,
        "message": "导出任务已创建，请使用task_id查询进度"
    }


@router.get("/statistics-export/status/{task_id}")
async def get_export_status(task_id: str):
    """查询导出任务状态"""
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    task = _export_tasks[task_id]
    
    return {
        "task_id": task_id,
        "status": task["status"],
        "progress": task["progress"],
        "created_at": task["created_at"],
        "completed_at": task.get("completed_at"),
        "total_rows": task.get("total_rows"),
        "error": task.get("error"),
        "download_url": f"/api/analytics/statistics-export/download/{task_id}" if task["status"] == "completed" else None
    }


@router.get("/statistics-export/download/{task_id}")
async def download_export_file(task_id: str):
    """下载导出文件"""
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    task = _export_tasks[task_id]
    
    if task["status"] != "completed":
        raise HTTPException(status_code=400, detail="任务尚未完成")
    
    filepath = Path(task["file_path"])
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    
    media_type = "application/octet-stream"
    if filepath.suffix == ".xlsx":
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif filepath.suffix == ".csv":
        media_type = "text/csv; charset=utf-8"
    
    return FileResponse(
        path=str(filepath),
        filename=filepath.name,
        media_type=media_type
    )


@router.get("/statistics-export/tasks")
async def list_export_tasks():
    """列出所有导出任务"""
    tasks = []
    for task_id, task in _export_tasks.items():
        tasks.append({
            "task_id": task_id,
            "status": task["status"],
            "progress": task["progress"],
            "created_at": task["created_at"],
            "completed_at": task.get("completed_at"),
            "total_rows": task.get("total_rows")
        })
    
    # 按创建时间倒序
    tasks.sort(key=lambda x: x["created_at"], reverse=True)
    
    return {
        "total": len(tasks),
        "tasks": tasks
    }


@router.delete("/statistics-export/tasks/{task_id}")
async def delete_export_task(task_id: str):
    """删除导出任务和文件"""
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    task = _export_tasks[task_id]
    
    # 删除文件
    if "file_path" in task:
        filepath = Path(task["file_path"])
        if filepath.exists():
            filepath.unlink()
    
    # 删除任务记录
    del _export_tasks[task_id]
    
    return {
        "success": True,
        "message": "任务已删除"
    }
