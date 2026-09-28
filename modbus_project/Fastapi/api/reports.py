"""
报表API
所有报表接口统一由ReportScheduler负责
"""

# 添加Python路径处理，确保能够找到services模块
import sys
import os

# 获取当前文件所在目录
current_dir = os.path.dirname(os.path.abspath(__file__))
# 获取Fastapi目录路径（当前目录的父目录）
fastapi_dir = os.path.dirname(current_dir)
# 将Fastapi目录添加到Python路径
if fastapi_dir not in sys.path:
    sys.path.append(fastapi_dir)

import csv
import io
import json
import logging
import re
import uuid
import zipfile
import tempfile
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse, Response
from pydantic import BaseModel
import pandas as pd

from services.report_scheduler import get_scheduler
from services.database import get_tdengine_connection
from services.config import load_config, get_app_dir
from services.threshold_utils import get_threshold_alarm_level

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])

# 后台任务管理
_export_tasks: Dict[str, Dict[str, Any]] = {}
_executor = ThreadPoolExecutor(max_workers=4)


class ReportExportRequest(BaseModel):
    """报表导出请求"""
    sub_tables: List[str]  # 产线列表
    start_time: str  # 开始时间 ISO格式
    end_time: str  # 结束时间 ISO格式
    format: str = "excel"  # 导出格式: excel, pdf, both 或 csv
    async_mode: bool = False  # 是否使用异步模式（Excel/PDF推荐使用）


@router.post("/export")
async def export_report(request: ReportExportRequest):
    """
    按需导出报表
    
    参数:
    - sub_tables: 产线列表，如 ["太空包", "CP5-1#"]
    - start_time: 开始时间，ISO格式，如 "2024-01-01T00:00:00"
    - end_time: 结束时间，ISO格式，如 "2024-01-31T23:59:59"
    - format: 导出格式，"pdf" 或 "csv"
    - async_mode: 是否异步模式（推荐PDF使用，避免卡死）
    
    说明:
    - CSV格式使用流式导出，立即开始下载，不会卡死
    - PDF格式：
      * async_mode=false（默认）：同步生成，数据量大时可能卡死
      * async_mode=true：后台生成，返回任务ID，通过轮询获取进度和下载
    
    返回:
    - CSV格式：直接返回文件流
    - PDF同步模式：返回文件
    - PDF异步模式：返回任务ID
    """
    try:
        logger.info(f"收到报表导出请求: {request.dict()}")
        
        # 验证格式
        if request.format not in ["pdf", "csv"]:
            raise HTTPException(status_code=400, detail="不支持的导出格式，仅支持 pdf 或 csv")
        
        # CSV格式使用流式导出
        if request.format == "csv":
            return await export_csv_streaming(request)
        
        # PDF格式
        if request.async_mode:
            # 异步模式：创建后台任务
            return await create_export_task(request)
        else:
            # 同步模式：直接生成（可能卡死）
            scheduler = get_scheduler()
            
            filepath = scheduler.generate_custom_report(
                sub_tables=request.sub_tables,
                start_time=request.start_time,
                end_time=request.end_time,
                format=request.format,
                filename_prefix="生产报表"
            )
            
            if not filepath or not filepath.exists():
                raise HTTPException(status_code=500, detail="报表生成失败")
            
            # 根据文件扩展名确定MIME类型
            media_type = "application/octet-stream"
            if filepath.suffix == ".pdf":
                media_type = "application/pdf"
            
            return FileResponse(
                path=str(filepath),
                filename=filepath.name,
                media_type=media_type
            )
    
    except ValueError as e:
        logger.warning(f"报表导出请求无效: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导出报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"导出报表失败: {str(e)}")


async def create_export_task(request: ReportExportRequest):
    """
    创建后台导出任务（用于PDF格式）
    """
    task_id = str(uuid.uuid4())
    
    # 初始化任务信息
    _export_tasks[task_id] = {
        "task_id": task_id,
        "status": "pending",  # pending, processing, completed, failed
        "progress": 0,
        "message": "任务已创建，等待处理",
        "created_at": datetime.now().isoformat(),
        "request": request.dict(),
        "filepath": None,
        "error": None
    }
    
    # 在后台线程中执行导出任务
    def execute_export():
        try:
            _export_tasks[task_id]["status"] = "processing"
            _export_tasks[task_id]["message"] = "正在生成报表..."
            _export_tasks[task_id]["progress"] = 10
            
            logger.info(f"开始后台导出任务: {task_id}")
            
            # 使用ReportScheduler生成报表
            scheduler = get_scheduler()
            
            _export_tasks[task_id]["progress"] = 30
            _export_tasks[task_id]["message"] = "正在查询数据..."
            
            filepath = scheduler.generate_custom_report(
                sub_tables=request.sub_tables,
                start_time=request.start_time,
                end_time=request.end_time,
                format=request.format,
                filename_prefix="生产报表"
            )
            
            _export_tasks[task_id]["progress"] = 90
            _export_tasks[task_id]["message"] = "报表生成完成"
            
            if not filepath or not filepath.exists():
                raise Exception("报表生成失败：文件不存在")
            
            _export_tasks[task_id]["status"] = "completed"
            _export_tasks[task_id]["progress"] = 100
            _export_tasks[task_id]["message"] = "报表已生成，可以下载"
            _export_tasks[task_id]["filepath"] = str(filepath)
            
            logger.info(f"后台导出任务完成: {task_id}, 文件: {filepath}")
            
        except Exception as e:
            _export_tasks[task_id]["status"] = "failed"
            _export_tasks[task_id]["progress"] = 0
            _export_tasks[task_id]["message"] = f"导出失败: {str(e)}"
            _export_tasks[task_id]["error"] = str(e)
            logger.error(f"后台导出任务失败: {task_id}, 错误: {e}", exc_info=True)
    
    # 提交到线程池
    _executor.submit(execute_export)
    
    return {
        "task_id": task_id,
        "status": "pending",
        "message": "导出任务已创建，请通过task_id查询进度"
    }


@router.get("/export/status/{task_id}")
async def get_export_status(task_id: str):
    """
    查询导出任务状态
    
    返回:
    - status: pending(等待), processing(处理中), completed(完成), failed(失败)
    - progress: 进度百分比 (0-100)
    - message: 状态消息
    - download_url: 下载链接（仅在completed状态时）
    """
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    task = _export_tasks[task_id]
    
    logger.info(f"查询任务状态: {task_id}, status={task['status']}, progress={task['progress']}")
    
    response = {
        "task_id": task["task_id"],
        "status": task["status"],
        "progress": task["progress"],
        "message": task["message"],
        "created_at": task["created_at"]
    }
    
    # 如果任务完成，添加下载链接
    if task["status"] == "completed":
        response["download_url"] = f"/api/reports/export/download/{task_id}"
        logger.info(f"任务已完成，返回下载链接: {response['download_url']}")
    
    # 如果任务失败，添加错误信息
    if task["status"] == "failed" and task.get("error"):
        response["error"] = task["error"]
    
    logger.debug(f"返回响应: {response}")
    
    return response


@router.get("/export/download/{task_id}")
async def download_export_file(task_id: str):
    """
    下载导出任务生成的文件
    """
    if task_id not in _export_tasks:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    task = _export_tasks[task_id]
    
    if task["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"任务未完成，当前状态: {task['status']}, {task['message']}"
        )
    
    filepath = Path(task["filepath"])
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    
    # 根据文件扩展名确定MIME类型
    media_type = "application/octet-stream"
    if filepath.suffix == ".xlsx":
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif filepath.suffix == ".pdf":
        media_type = "application/pdf"
    
    return FileResponse(
        path=str(filepath),
        filename=filepath.name,
        media_type=media_type
    )


async def export_csv_streaming(request: ReportExportRequest):
    """
    导出CSV格式的报表（每个产线一个CSV，打包成ZIP）
    """
    # 阈值检查辅助函数
    def load_threshold_config(device_id: str) -> dict:
        """加载阈值配置"""
        if not device_id:
            return {}
        # 使用脚本所在目录作为基础路径
        script_dir = get_app_dir()
        path = script_dir / "threshold_configs" / f"{device_id}_threshold.json"
        if not path.exists():
            return {}
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"加载阈值配置失败 {path}: {e}")
            return {}
    
    def normalize_device_id(line_value: str) -> str:
        """将产线名称标准化为device_id（使用 db_query_config.json 的映射）"""
        if not isinstance(line_value, str):
            return ""
        s = line_value.strip()

        # 直接从 db_query_config.json 的 line_to_sub_table_mapping 中查找
        # line_value 是友好名称（如 "CP5-1#"），映射到子表名（如 "cp5_1"）
        if hasattr(cfg, 'line_to_sub_table_mapping') and cfg.line_to_sub_table_mapping:
            # 先尝试作为友好名称查找
            if s in cfg.line_to_sub_table_mapping:
                return cfg.line_to_sub_table_mapping[s]
            # 再尝试作为子表名直接返回
            for friendly_name, sub_table in cfg.line_to_sub_table_mapping.items():
                if sub_table == s:
                    return s

        # 如果映射中没有找到，返回原值
        return s
    
    def get_threshold_rules(line_name: str) -> dict:
        """获取该产线的阈值规则，返回 {列名: rule}。"""
        device_id = normalize_device_id(line_name)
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
            display = item.get('display')
            aliases = []
            for alias in (field, name, display):
                if alias and alias not in aliases:
                    aliases.append(alias)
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
                "display": display,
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

    def build_export_headers(columns: list, column_mapping: dict, timestamp_column: str = 'ts') -> list:
        headers = []
        for col in columns:
            display_col = column_mapping.get(col, col)
            headers.append(display_col)
            if col != timestamp_column:
                headers.append(build_alarm_column_name(display_col))
        return headers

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

    def get_field_decimals(line_name: str, report_config: dict) -> dict:
        """获取指定产线的字段小数位配置
        返回: {字段名: 小数位数, 显示名: 小数位数}
        """
        decimals_map = {}
        if not report_config or "report_contents" not in report_config:
            return decimals_map

        line_config = report_config["report_contents"].get(line_name, {})
        csv_config = line_config.get("csv", {})
        column_names = csv_config.get("column_names", [])

        for col_config in column_names:
            if isinstance(col_config, dict):
                field = col_config.get("field")
                display = col_config.get("display", field)
                decimals = col_config.get("decimals", 2)
                if field:
                    decimals_map[field] = decimals
                    if display:
                        decimals_map[display] = decimals

        return decimals_map
    
    # 生成文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    zip_filename = f"生产报表_{timestamp}.zip"
    
    try:
        # 加载配置
        cfg = load_config()
        conn = get_tdengine_connection(cfg.database)
        
        # 加载report_config.json（每次导出时重新加载，确保使用最新配置）
        scheduler = get_scheduler()
        if scheduler:
            scheduler.reload_config()
        report_config = scheduler.config if scheduler else None

        # 构建产线名称映射（统一使用 db_query_config.json 的 line_to_sub_table_mapping）
        line_name_map = {}

        # 从 db_query_config.json 的 line_to_sub_table_mapping 构建反向映射
        if hasattr(cfg, 'line_to_sub_table_mapping') and cfg.line_to_sub_table_mapping:
            for friendly_name, sub_table in cfg.line_to_sub_table_mapping.items():
                line_name_map[sub_table] = friendly_name
            logger.info(f"从 db_query_config.json 的 line_to_sub_table_mapping 加载了 {len(line_name_map)} 个产线映射")

        # 如果都没有，使用sub_table本身
        for sub_table in request.sub_tables:
            if sub_table not in line_name_map:
                line_name_map[sub_table] = sub_table

        # 创建临时目录
        temp_dir = tempfile.mkdtemp()

        try:
            # 为每个产线生成独立CSV文件
            for db_table in request.sub_tables:
                try:
                    # 获取产线名称
                    line_name = line_name_map.get(db_table, db_table)
                    csv_filename = f"{line_name}_{timestamp}.csv"
                    csv_filepath = Path(temp_dir) / csv_filename

                    logger.info(f"开始导出产线: {line_name} ({db_table})")

                    # 查找表配置（先在普通表中查找，再在合并表中查找）
                    target_table = None
                    is_merged = False

                    # 先查找普通表
                    for table in cfg.tables:
                        if table.sub_table == db_table:
                            target_table = table
                            break

                    # 如果没找到，查找合并表
                    if not target_table and hasattr(cfg, 'merged_tables') and cfg.merged_tables:
                        for merged_table in cfg.merged_tables:
                            if merged_table.name == db_table:
                                target_table = merged_table
                                is_merged = True
                                break

                    if not target_table:
                        error_msg = f"未找到产线配置: {db_table} (产线名: {line_name})"
                        logger.error(error_msg)
                        raise ValueError(error_msg)

                    # CSV导出默认使用原始数据，不使用CSV编辑器配置
                    # 如需启用CSV编辑器配置，请将下面这行改为 True
                    use_csv_editor_config = False
                    
                    # 获取report_config.json中的配置（CSV格式）
                    report_table_config = None
                    if use_csv_editor_config and report_config and "report_contents" in report_config:
                        raw_config = report_config["report_contents"].get(db_table)
                        if raw_config:
                            # 检查是否是新格式（有csv/pdf分离）
                            if "csv" in raw_config or "pdf" in raw_config:
                                report_table_config = raw_config.get("csv")
                            else:
                                # 旧格式，直接使用
                                report_table_config = raw_config
                    
                    # 检查是否有pages配置
                    pages_config = None
                    if report_table_config and "pages" in report_table_config:
                        pages_config = report_table_config["pages"]
                        logger.info(f"产线 {line_name} 配置了 {len(pages_config)} 个页面")
                    
                    # 如果有pages配置，为每个page生成独立CSV
                    if pages_config:
                        for page_idx, page_config in enumerate(pages_config, 1):
                            page_name = page_config.get("name", f"第{page_idx}页")
                            page_csv_filename = f"{line_name}_{page_name}_{timestamp}.csv"
                            page_csv_filepath = Path(temp_dir) / page_csv_filename
                            
                            # 获取该页的列配置
                            page_columns = page_config.get("columns", [])
                            if not page_columns:
                                logger.warning(f"产线 {line_name} {page_name} 没有配置列，跳过")
                                continue
                            
                            query_columns = page_columns if "ts" in page_columns else ["ts"] + page_columns
                            
                            # 获取计算列配置
                            page_calculations = page_config.get("calculations", [])
                            
                            # 构建列名映射（优先使用page的column_names，否则使用target_table）
                            column_mapping = {}
                            page_column_names = page_config.get("column_names", [])
                            
                            if page_column_names:
                                for col_cfg in page_column_names:
                                    if isinstance(col_cfg, dict):
                                        field = col_cfg.get("field")
                                        display = col_cfg.get("display")
                                        if field and display:
                                            column_mapping[field] = display
                                    elif isinstance(col_cfg, str):
                                        column_mapping[col_cfg] = col_cfg
                            
                            # 填充缺失的映射
                            for col in target_table.columns:
                                col_name = col["name"]
                                if col_name not in column_mapping:
                                    custom_name = col.get("custom_name", "").strip()
                                    column_mapping[col_name] = custom_name if custom_name else col_name
                            
                            # 为计算列添加映射（如果column_names中有配置）
                            for calc in page_calculations:
                                calc_col = calc.get("new_column")
                                if calc_col and calc_col not in column_mapping:
                                    # 在column_names中查找计算列的显示名
                                    for col_cfg in page_column_names:
                                        if isinstance(col_cfg, dict) and col_cfg.get("field") == calc_col:
                                            column_mapping[calc_col] = col_cfg.get("display", calc_col)
                                            break
                                    # 如果没找到，使用计算列名本身
                                    if calc_col not in column_mapping:
                                        column_mapping[calc_col] = calc_col
                            
                            # 获取显示列名（包括计算列）
                            all_columns = query_columns + [calc.get("new_column") for calc in page_calculations if calc.get("new_column")]
                            display_columns = build_export_headers(all_columns, column_mapping)

                            # 查询数据（如果是合并表，需要从多个子表查询）
                            time_condition = f"ts >= '{request.start_time}' AND ts <= '{request.end_time}'"

                            cursor = conn.cursor()
                            rows = []

                            try:
                                if is_merged:
                                    # 合并表：从所有子表中查询
                                    sub_tables = target_table.sub_tables
                                    logger.info(f"合并表 {db_table} 包含子表: {sub_tables}")

                                    for sub_table in sub_tables:
                                        query = f"""
                                            SELECT {', '.join(query_columns)}
                                            FROM {target_table.database_name}.{sub_table}
                                            WHERE {time_condition}
                                            ORDER BY ts ASC
                                        """
                                        try:
                                            cursor.execute(query)
                                            sub_rows = cursor.fetchall()
                                            rows.extend(sub_rows)
                                            logger.info(f"子表 {sub_table} 查询到 {len(sub_rows)} 条记录")
                                        except Exception as sub_error:
                                            logger.warning(f"查询子表 {sub_table} 失败: {sub_error}")

                                    # 合并pbp1和pbp2的数据：将时间戳误差在±3秒内的数据合并到同一行
                                    if db_table == 'pbp' and len(rows) > 0:
                                        logger.info(f"【报表导出】PBP合并前数据条数: {len(rows)}")

                                        # 将tuple转换为字典以便合并
                                        row_dicts = []
                                        for row in rows:
                                            row_dict = {}
                                            for i, col_name in enumerate(query_columns):
                                                if i < len(row):
                                                    row_dict[col_name] = row[i]
                                            row_dicts.append(row_dict)

                                        # 按时间戳排序
                                        row_dicts.sort(key=lambda x: str(x.get('ts', '')), reverse=False)

                                        # 合并数据：3秒时间窗口
                                        merged_rows = []
                                        TIME_WINDOW = 3  # 3秒

                                        for row_dict in row_dicts:
                                            row_ts = row_dict.get('ts')
                                            if not row_ts:
                                                merged_rows.append(row_dict)
                                                continue

                                            # 查找是否可以在已有行中合并
                                            merged = False
                                            for existing_row in merged_rows:
                                                existing_ts = existing_row.get('ts')
                                                if not existing_ts:
                                                    continue

                                                try:
                                                    # 计算时间差（秒）
                                                    if hasattr(row_ts, 'total_seconds'):
                                                        row_ts_seconds = row_ts.timestamp()
                                                    elif hasattr(row_ts, 'timestamp'):
                                                        row_ts_seconds = row_ts.timestamp()
                                                    else:
                                                        row_ts_seconds = 0

                                                    if hasattr(existing_ts, 'total_seconds'):
                                                        existing_ts_seconds = existing_ts.timestamp()
                                                    elif hasattr(existing_ts, 'timestamp'):
                                                        existing_ts_seconds = existing_ts.timestamp()
                                                    else:
                                                        existing_ts_seconds = 0

                                                    time_diff = abs(row_ts_seconds - existing_ts_seconds)

                                                    if time_diff <= TIME_WINDOW:
                                                        # 在时间窗口内，合并到这一行
                                                        for col_name, value in row_dict.items():
                                                            if value is not None and value != '':
                                                                existing_row[col_name] = value
                                                        merged = True
                                                        break
                                                except Exception as merge_err:
                                                    logger.warning(f"时间戳比较失败: {merge_err}")

                                            # 如果没有找到可合并的行，创建新行
                                            if not merged:
                                                merged_rows.append(row_dict)

                                        logger.info(f"【报表导出】PBP合并后数据条数: {len(merged_rows)}")

                                        # 将字典转换回tuple
                                        rows = []
                                        for merged_row in merged_rows:
                                            row_tuple = tuple(merged_row.get(col, None) for col in query_columns)
                                            rows.append(row_tuple)
                                else:
                                    # 普通表：直接查询
                                    query = f"""
                                        SELECT {', '.join(query_columns)}
                                        FROM {target_table.database_name}.{db_table}
                                        WHERE {time_condition}
                                        ORDER BY ts ASC
                                    """
                                    cursor.execute(query)
                                    rows = cursor.fetchall()

                                logger.info(f"产线 {line_name} {page_name} 总共查询到 {len(rows)} 条记录")
                            except Exception as query_error:
                                error_msg = f"查询表失败: {db_table} (产线名: {line_name}), {page_name}, 数据库: {target_table.database_name}, 错误: {str(query_error)}"
                                logger.error(error_msg)
                                raise ValueError(error_msg)
                            finally:
                                cursor.close()
                            
                            # 获取该产线的阈值规则
                            threshold_rules = get_threshold_rules(line_name)
                            # 获取该产线的字段小数位配置
                            field_decimals = get_field_decimals(line_name, report_config)

                            # 写入CSV文件
                            with open(page_csv_filepath, 'w', newline='', encoding='utf-8-sig') as csvfile:
                                writer = csv.DictWriter(csvfile, fieldnames=display_columns)
                                writer.writeheader()

                                for row in rows:
                                    raw_row_context = {
                                        col_name: row[i] for i, col_name in enumerate(query_columns) if i < len(row)
                                    }
                                    row_dict = {}
                                    # 先填充查询的列
                                    for i, col_name in enumerate(query_columns):
                                        if i < len(row):
                                            raw_value = row[i]
                                            value = raw_value
                                            display_col = column_mapping.get(col_name, col_name)

                                            # 格式化特殊值
                                            if col_name == 'ts' and value:
                                                if hasattr(value, "strftime"):
                                                    value = value.strftime("%Y-%m-%d %H:%M:%S")
                                                elif hasattr(value, "isoformat"):
                                                    value = value.isoformat()
                                            elif isinstance(value, float):
                                                # 使用配置的小数位，默认2位
                                                decimals = field_decimals.get(col_name, field_decimals.get(display_col, 2))
                                                value = round(value, decimals)

                                            row_dict[display_col] = value
                                            if col_name != 'ts':
                                                row_dict[build_alarm_column_name(display_col)] = get_alarm_symbol(
                                                    raw_value,
                                                    col_name,
                                                    threshold_rules,
                                                    row_context=raw_row_context,
                                                )
                                    
                                    # 计算并添加计算列
                                    for calc in page_calculations:
                                        try:
                                            new_col = calc.get("new_column")
                                            formula = calc.get("formula")
                                            as_percentage = calc.get("as_percentage", False)
                                            decimals = calc.get("decimals", 2)
                                            
                                            if not new_col or not formula:
                                                continue
                                            
                                            # 解析公式中的列名 {column_name}
                                            column_refs = re.findall(r'\{(\w+)\}', formula)
                                            
                                            # 构建计算表达式，从row_dict获取值
                                            calc_formula = formula
                                            can_calculate = True
                                            for col_ref in column_refs:
                                                # 找到该列在查询结果中的位置
                                                if col_ref in query_columns:
                                                    idx = query_columns.index(col_ref)
                                                    if idx < len(row):
                                                        val = row[idx]
                                                        if val is None or (isinstance(val, float) and pd.isna(val)):
                                                            can_calculate = False
                                                            break
                                                        calc_formula = calc_formula.replace(f'{{{col_ref}}}', str(val))
                                                    else:
                                                        can_calculate = False
                                                        break
                                                else:
                                                    can_calculate = False
                                                    break
                                            
                                            if can_calculate:
                                                # 计算结果
                                                result = eval(calc_formula)
                                                
                                                # 应用格式
                                                if as_percentage:
                                                    alarm_value = round(result * 100, decimals)
                                                    result = f"{alarm_value}%"
                                                else:
                                                    alarm_value = round(result, decimals)
                                                    result = alarm_value

                                                display_col = column_mapping.get(new_col, new_col)
                                                raw_row_context[new_col] = alarm_value
                                                row_dict[display_col] = result
                                                row_dict[build_alarm_column_name(display_col)] = get_alarm_symbol(
                                                    alarm_value,
                                                    new_col,
                                                    threshold_rules,
                                                    row_context=raw_row_context,
                                                )
                                            else:
                                                display_col = column_mapping.get(new_col, new_col)
                                                row_dict[display_col] = None
                                                row_dict[build_alarm_column_name(display_col)] = ''
                                        
                                        except Exception as calc_error:
                                            logger.warning(f"计算列 {new_col} 失败: {calc_error}")
                                            display_col = column_mapping.get(new_col, new_col)
                                            row_dict[display_col] = None
                                            row_dict[build_alarm_column_name(display_col)] = ''
                                    
                                    writer.writerow(row_dict)
                            
                            # 验证CSV文件是否写入成功
                            if not page_csv_filepath.exists():
                                raise ValueError(f"CSV文件创建失败: {page_csv_filename}")
                            
                            file_size = page_csv_filepath.stat().st_size
                            if file_size == 0:
                                logger.warning(f"CSV文件为空: {page_csv_filename}")
                            else:
                                logger.info(f"CSV文件创建成功: {page_csv_filename} (大小: {file_size} 字节)")
                    else:
                        # 没有pages配置，使用原始数据（所有可见列）
                        # CSV导出默认不使用CSV编辑器配置，直接使用原始数据
                        query_columns = [col["name"] for col in target_table.columns if col.get("visible", True)]
                        
                        # 不使用CSV编辑器的计算列配置
                        top_calculations = []
                        
                        # 构建列名映射（仅使用原始数据列配置，不使用CSV编辑器配置）
                        column_mapping = {}
                        for col in target_table.columns:
                            col_name = col["name"]
                            custom_name = col.get("custom_name", "").strip()
                            column_mapping[col_name] = custom_name if custom_name else col_name
                        
                        # 获取显示列名（包括计算列）
                        all_columns = query_columns + [calc.get("new_column") for calc in top_calculations if calc.get("new_column")]
                        display_columns = build_export_headers(all_columns, column_mapping)

                        # 查询数据并写入CSV（支持合并表）
                        time_condition = f"ts >= '{request.start_time}' AND ts <= '{request.end_time}'"

                        cursor = conn.cursor()
                        rows = []

                        try:
                            if is_merged:
                                # 合并表：从所有子表中查询
                                sub_tables = target_table.sub_tables
                                logger.info(f"合并表 {db_table} 包含子表: {sub_tables}")

                                for sub_table in sub_tables:
                                    query = f"""
                                        SELECT {', '.join(query_columns)}
                                        FROM {target_table.database_name}.{sub_table}
                                        WHERE {time_condition}
                                        ORDER BY ts ASC
                                    """
                                    try:
                                        cursor.execute(query)
                                        sub_rows = cursor.fetchall()
                                        rows.extend(sub_rows)
                                        logger.info(f"子表 {sub_table} 查询到 {len(sub_rows)} 条记录")
                                    except Exception as sub_error:
                                        logger.warning(f"查询子表 {sub_table} 失败: {sub_error}")

                                # 合并pbp1和pbp2的数据：将时间戳误差在±3秒内的数据合并到同一行
                                if db_table == 'pbp' and len(rows) > 0:
                                    logger.info(f"【报表导出】PBP合并前数据条数: {len(rows)}")

                                    # 将tuple转换为字典以便合并
                                    row_dicts = []
                                    for row in rows:
                                        row_dict = {}
                                        for i, col_name in enumerate(query_columns):
                                            if i < len(row):
                                                row_dict[col_name] = row[i]
                                        row_dicts.append(row_dict)

                                    # 按时间戳排序
                                    row_dicts.sort(key=lambda x: str(x.get('ts', '')), reverse=False)

                                    # 合并数据：3秒时间窗口
                                    merged_rows = []
                                    TIME_WINDOW = 3  # 3秒

                                    for row_dict in row_dicts:
                                        row_ts = row_dict.get('ts')
                                        if not row_ts:
                                            merged_rows.append(row_dict)
                                            continue

                                        # 查找是否可以在已有行中合并
                                        merged = False
                                        for existing_row in merged_rows:
                                            existing_ts = existing_row.get('ts')
                                            if not existing_ts:
                                                continue

                                            try:
                                                # 计算时间差（秒）
                                                if hasattr(row_ts, 'total_seconds'):
                                                    row_ts_seconds = row_ts.timestamp()
                                                elif hasattr(row_ts, 'timestamp'):
                                                    row_ts_seconds = row_ts.timestamp()
                                                else:
                                                    row_ts_seconds = 0

                                                if hasattr(existing_ts, 'total_seconds'):
                                                    existing_ts_seconds = existing_ts.timestamp()
                                                elif hasattr(existing_ts, 'timestamp'):
                                                    existing_ts_seconds = existing_ts.timestamp()
                                                else:
                                                    existing_ts_seconds = 0

                                                time_diff = abs(row_ts_seconds - existing_ts_seconds)

                                                if time_diff <= TIME_WINDOW:
                                                    # 在时间窗口内，合并到这一行
                                                    for col_name, value in row_dict.items():
                                                        if value is not None and value != '':
                                                            existing_row[col_name] = value
                                                    merged = True
                                                    break
                                            except Exception as merge_err:
                                                logger.warning(f"时间戳比较失败: {merge_err}")

                                        # 如果没有找到可合并的行，创建新行
                                        if not merged:
                                            merged_rows.append(row_dict)

                                    logger.info(f"【报表导出】PBP合并后数据条数: {len(merged_rows)}")

                                    # 将字典转换回tuple
                                    rows = []
                                    for merged_row in merged_rows:
                                        row_tuple = tuple(merged_row.get(col, None) for col in query_columns)
                                        rows.append(row_tuple)
                            else:
                                # 普通表：直接查询
                                query = f"""
                                    SELECT {', '.join(query_columns)}
                                    FROM {target_table.database_name}.{db_table}
                                    WHERE {time_condition}
                                    ORDER BY ts ASC
                                """
                                cursor.execute(query)
                                rows = cursor.fetchall()

                            logger.info(f"产线 {line_name} 总共查询到 {len(rows)} 条记录")
                        except Exception as query_error:
                            error_msg = f"查询表失败: {db_table} (产线名: {line_name}), 数据库: {target_table.database_name}, 错误: {str(query_error)}"
                            logger.error(error_msg)
                            raise ValueError(error_msg)
                        finally:
                            cursor.close()

                        # 获取该产线的阈值规则
                        threshold_rules = get_threshold_rules(line_name)
                        # 获取该产线的字段小数位配置
                        field_decimals = get_field_decimals(line_name, report_config)

                        # 写入CSV文件
                        with open(csv_filepath, 'w', newline='', encoding='utf-8-sig') as csvfile:
                            writer = csv.DictWriter(csvfile, fieldnames=display_columns)
                            writer.writeheader()

                            for row in rows:
                                raw_row_context = {
                                    col_name: row[i] for i, col_name in enumerate(query_columns) if i < len(row)
                                }
                                row_dict = {}
                                # 先填充查询的列
                                for i, col_name in enumerate(query_columns):
                                    if i < len(row):
                                        raw_value = row[i]
                                        value = raw_value
                                        display_col = column_mapping.get(col_name, col_name)

                                        # 格式化特殊值
                                        if col_name == 'ts' and value:
                                            if hasattr(value, "strftime"):
                                                value = value.strftime("%Y-%m-%d %H:%M:%S")
                                            elif hasattr(value, "isoformat"):
                                                value = value.isoformat()
                                        elif isinstance(value, float):
                                            # 使用配置的小数位，默认2位
                                            decimals = field_decimals.get(col_name, field_decimals.get(display_col, 2))
                                            value = round(value, decimals)

                                        row_dict[display_col] = value
                                        if col_name != 'ts':
                                            row_dict[build_alarm_column_name(display_col)] = get_alarm_symbol(
                                                raw_value,
                                                col_name,
                                                threshold_rules,
                                                row_context=raw_row_context,
                                            )

                                # 计算并添加计算列
                                for calc in top_calculations:
                                    try:
                                        new_col = calc.get("new_column")
                                        formula = calc.get("formula")
                                        as_percentage = calc.get("as_percentage", False)
                                        decimals = calc.get("decimals", 2)
                                        
                                        if not new_col or not formula:
                                            continue
                                        
                                        # 解析公式中的列名 {column_name}
                                        column_refs = re.findall(r'\{(\w+)\}', formula)
                                        
                                        # 构建计算表达式
                                        calc_formula = formula
                                        can_calculate = True
                                        for col_ref in column_refs:
                                            if col_ref in query_columns:
                                                idx = query_columns.index(col_ref)
                                                if idx < len(row):
                                                    val = row[idx]
                                                    if val is None or (isinstance(val, float) and pd.isna(val)):
                                                        can_calculate = False
                                                        break
                                                    calc_formula = calc_formula.replace(f'{{{col_ref}}}', str(val))
                                                else:
                                                    can_calculate = False
                                                    break
                                            else:
                                                can_calculate = False
                                                break
                                        
                                        if can_calculate:
                                            result = eval(calc_formula)
                                            if as_percentage:
                                                alarm_value = round(result * 100, decimals)
                                                result = f"{alarm_value}%"
                                            else:
                                                alarm_value = round(result, decimals)
                                                result = alarm_value

                                            display_col = column_mapping.get(new_col, new_col)
                                            raw_row_context[new_col] = alarm_value
                                            row_dict[display_col] = result
                                            row_dict[build_alarm_column_name(display_col)] = get_alarm_symbol(
                                                alarm_value,
                                                new_col,
                                                threshold_rules,
                                                row_context=raw_row_context,
                                            )
                                        else:
                                            display_col = column_mapping.get(new_col, new_col)
                                            row_dict[display_col] = None
                                            row_dict[build_alarm_column_name(display_col)] = ''
                                    
                                    except Exception as calc_error:
                                        logger.warning(f"计算列 {new_col} 失败: {calc_error}")
                                        display_col = column_mapping.get(new_col, new_col)
                                        row_dict[display_col] = None
                                        row_dict[build_alarm_column_name(display_col)] = ''
                                
                                writer.writerow(row_dict)
                        
                        # 验证CSV文件是否写入成功
                        if not csv_filepath.exists():
                            raise ValueError(f"CSV文件创建失败: {csv_filename}")
                        
                        file_size = csv_filepath.stat().st_size
                        if file_size == 0:
                            logger.warning(f"CSV文件为空: {csv_filename}")
                        else:
                            logger.info(f"CSV文件创建成功: {csv_filename} (大小: {file_size} 字节)")
                
                except Exception as table_error:
                    # 捕获单个表的错误，记录日志但不中断整个导出过程
                    line_name = line_name_map.get(db_table, db_table)
                    error_msg = f"导出产线 {db_table} (产线名: {line_name}) 失败: {str(table_error)}"
                    logger.error(error_msg, exc_info=True)

                    # 创建一个错误信息CSV文件，而不是直接抛出异常
                    error_csv_filename = f"{line_name}_错误_{timestamp}.csv"
                    error_csv_filepath = Path(temp_dir) / error_csv_filename

                    try:
                        with open(error_csv_filepath, 'w', newline='', encoding='utf-8-sig') as csvfile:
                            writer = csv.writer(csvfile)
                            writer.writerow(["错误信息"])
                            writer.writerow([f"产线: {line_name}"])
                            writer.writerow([f"数据库表: {db_table}"])
                            writer.writerow([f"错误: {str(table_error)}"])
                            writer.writerow([f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"])

                        logger.info(f"为失败的产线创建了错误报告文件: {error_csv_filename}")
                    except Exception as error_file_error:
                        logger.error(f"创建错误报告文件失败: {error_file_error}")

                    # 继续处理下一个产线，不中断整个导出过程
            
            conn.close()
            
            # 确保所有CSV文件都已完全写入和关闭
            logger.info(f"开始创建ZIP文件，临时目录: {temp_dir}")
            
            # 检查CSV文件是否存在
            csv_files = list(Path(temp_dir).glob('*.csv'))
            if not csv_files:
                raise ValueError("没有生成任何CSV文件，可能所有产线都出现了错误")
            
            logger.info(f"找到 {len(csv_files)} 个CSV文件: {[f.name for f in csv_files]}")
            
            # 创建ZIP文件
            zip_path = Path(temp_dir) / zip_filename
            
            try:
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zipf:
                    for csv_file in csv_files:
                        if csv_file.exists() and csv_file.stat().st_size > 0:
                            zipf.write(csv_file, csv_file.name)
                            logger.info(f"添加文件到ZIP: {csv_file.name} (大小: {csv_file.stat().st_size} 字节)")
                        else:
                            logger.warning(f"跳过空文件或不存在的文件: {csv_file.name}")
                
                logger.info(f"ZIP打包完成: {zip_filename} (大小: {zip_path.stat().st_size} 字节)")
                
                # 验证ZIP文件完整性
                with zipfile.ZipFile(zip_path, 'r') as zipf:
                    bad_files = zipf.testzip()
                    if bad_files:
                        raise ValueError(f"ZIP文件损坏，损坏的文件: {bad_files}")
                
                # 读取ZIP文件内容
                with open(zip_path, 'rb') as f:
                    zip_content = f.read()
                
                if len(zip_content) == 0:
                    raise ValueError("生成的ZIP文件为空")
                
                logger.info(f"ZIP文件读取完成，内容大小: {len(zip_content)} 字节")
                
            except Exception as zip_error:
                logger.error(f"创建ZIP文件失败: {zip_error}")
                raise ValueError(f"ZIP文件创建失败: {str(zip_error)}")
            
            # 对中文文件名进行URL编码
            encoded_filename = quote(zip_filename)
            
            return Response(
                content=zip_content,
                media_type="application/zip",
                headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
                    "Content-Length": str(len(zip_content))
                }
            )
            
        finally:
            # 确保清理临时文件
            try:
                if Path(temp_dir).exists():
                    shutil.rmtree(temp_dir)
            except Exception as e:
                logger.warning(f"清理临时文件失败: {e}")
    
    except Exception as e:
        logger.error(f"CSV导出失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"CSV导出失败: {str(e)}")


@router.get("/list")
async def list_reports(report_type: Optional[str] = None):
    """
    获取已生成的报表列表
    
    参数:
    - report_type: 可选，筛选报表类型 (daily, weekly, monthly, yearly, temp)
    
    返回:
    - 报表文件列表
    """
    try:
        scheduler = get_scheduler()
        reports = scheduler.list_reports(report_type=report_type)
        
        return {
            "total": len(reports),
            "reports": reports
        }
    
    except Exception as e:
        logger.error(f"获取报表列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取报表列表失败: {str(e)}")


@router.get("/download/{report_type}/{filename}")
async def download_report(report_type: str, filename: str):
    """
    下载指定的报表文件
    
    参数:
    - report_type: 报表类型 (daily, weekly, monthly, yearly, temp)
    - filename: 文件名
    
    返回:
    - 文件下载响应
    """
    try:
        # 验证报表类型
        valid_types = ['daily', 'weekly', 'monthly', 'yearly', 'temp']
        if report_type not in valid_types:
            raise HTTPException(
                status_code=400, 
                detail=f"无效的报表类型，支持: {', '.join(valid_types)}"
            )
        
        scheduler = get_scheduler()
        filepath = scheduler.get_report_file(report_type, filename)
        
        if not filepath:
            raise HTTPException(status_code=404, detail="报表文件不存在")
        
        # 根据文件扩展名确定MIME类型
        media_type = "application/octet-stream"
        if filepath.suffix == ".xlsx":
            media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif filepath.suffix == ".pdf":
            media_type = "application/pdf"
        
        return FileResponse(
            path=str(filepath),
            filename=filename,
            media_type=media_type
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"下载报表失败: {str(e)}")


@router.delete("/delete/{report_type}/{filename}")
async def delete_report(report_type: str, filename: str):
    """
    删除指定的报表文件

    参数:
    - report_type: 报表类型 (daily, weekly, monthly, yearly, temp)
    - filename: 文件名

    返回:
    - 删除结果
    """
    try:
        # 验证报表类型
        valid_types = ['daily', 'weekly', 'monthly', 'yearly', 'temp']
        if report_type not in valid_types:
            raise HTTPException(
                status_code=400,
                detail=f"无效的报表类型，支持: {', '.join(valid_types)}"
            )

        scheduler = get_scheduler()
        filepath = scheduler.get_report_file(report_type, filename)

        if not filepath:
            raise HTTPException(status_code=404, detail="报表文件不存在")

        # 删除文件
        filepath.unlink()
        logger.info(f"已删除报表文件: {filepath}")

        return {
            "success": True,
            "message": f"报表文件已删除: {filename}"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"删除报表失败: {str(e)}")


@router.post("/generate/daily")
async def generate_daily_report(request: dict = None):
    """
    立即生成指定日期和产线的日报表

    请求体:
    - sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
    - report_date: 报表日期，格式YYYY-MM-DD（可选，不指定则使用今日）
    - output_dirs: 输出目录列表（可选，优先使用该列表执行冗余输出）

    返回:
    - success: 是否成功
    - message: 结果消息
    - filename: 生成的文件名
    - filepath: 文件完整路径
    """
    try:
        logger.info("收到生成日报表请求")

        # 解析请求参数
        if request is None:
            request = {}

        sub_tables = request.get("sub_tables", None)
        report_date_str = request.get("report_date", None)
        output_dirs = request.get("output_dirs", None)

        if output_dirs is not None:
            if not isinstance(output_dirs, list):
                raise HTTPException(status_code=400, detail="output_dirs 必须是字符串数组")
            output_dirs = [str(item).strip() for item in output_dirs if str(item).strip()]
            if not output_dirs:
                output_dirs = None

        scheduler = get_scheduler()

        # 如果指定了日期，解析日期
        if report_date_str:
            from datetime import datetime
            try:
                report_date = datetime.strptime(report_date_str, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(status_code=400, detail=f"无效的日期格式: {report_date_str}，请使用 YYYY-MM-DD 格式")
        else:
            from datetime import date
            report_date = date.today()

        # 生成日报表（支持指定产线和日期）
        scheduler.generate_daily_report(
            sub_tables=sub_tables,
            report_date=report_date,
            output_dirs_override=output_dirs,
        )

        # 获取文件名
        filename = f"日报表_{report_date.strftime('%Y%m%d')}.pdf"

        # 获取文件路径
        filepath = scheduler.report_dir / 'daily' / filename

        if not filepath.exists():
            raise HTTPException(status_code=500, detail="日报表生成失败，文件不存在")

        logger.info(f"日报表生成成功: {filepath}")

        return {
            "success": True,
            "message": "日报表生成成功",
            "filename": filename,
            "filepath": str(filepath)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成日报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"生成日报表失败: {str(e)}")


@router.post("/generate/monthly")
async def generate_monthly_report(request: dict = None):
    """
    立即生成指定月份和产线的月报表

    请求体:
    - sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
    - report_month: 报表月份，格式YYYY-MM（可选，不指定则使用本月）
    - output_dirs: 输出目录列表（可选，优先使用该列表执行冗余输出）

    返回:
    - success: 是否成功
    - message: 结果消息
    - filename: 生成的文件名
    - filepath: 文件完整路径
    """
    try:
        logger.info("收到生成月报表请求")

        # 解析请求参数
        if request is None:
            request = {}

        sub_tables = request.get("sub_tables", None)
        report_month_str = request.get("report_month", None)
        output_dirs = request.get("output_dirs", None)

        if output_dirs is not None:
            if not isinstance(output_dirs, list):
                raise HTTPException(status_code=400, detail="output_dirs 必须是字符串数组")
            output_dirs = [str(item).strip() for item in output_dirs if str(item).strip()]
            if not output_dirs:
                output_dirs = None

        scheduler = get_scheduler()

        # 如果指定了月份，解析月份
        if report_month_str:
            from datetime import datetime
            try:
                report_month = datetime.strptime(report_month_str, "%Y-%m").date()
            except ValueError:
                raise HTTPException(status_code=400, detail=f"无效的月份格式: {report_month_str}，请使用 YYYY-MM 格式")
        else:
            from datetime import date
            report_month = date.today().replace(day=1)

        # 生成月报表（支持指定产线和月份）
        scheduler.generate_monthly_report(
            sub_tables=sub_tables,
            report_month=report_month,
            output_dirs_override=output_dirs,
        )

        # 获取文件名
        filename = f"月报表_{report_month.strftime('%Y%m')}.pdf"

        # 获取文件路径
        filepath = scheduler.report_dir / 'monthly' / filename

        if not filepath.exists():
            raise HTTPException(status_code=500, detail="月报表生成失败，文件不存在")

        logger.info(f"月报表生成成功: {filepath}")

        return {
            "success": True,
            "message": "月报表生成成功",
            "filename": filename,
            "filepath": str(filepath)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成月报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"生成月报表失败: {str(e)}")


@router.post("/generate/yearly")
async def generate_yearly_report(request: dict = None):
    """
    立即生成指定年份和产线的年报表

    请求体:
    - sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
    - report_year: 报表年份，格式YYYY或整数（可选，不指定则使用本年）
    - output_dirs: 输出目录列表（可选，优先使用该列表执行冗余输出）

    返回:
    - success: 是否成功
    - message: 结果消息
    - filename: 生成的文件名
    - filepath: 文件完整路径
    """
    try:
        logger.info("收到生成年报表请求")

        # 解析请求参数
        if request is None:
            request = {}

        sub_tables = request.get("sub_tables", None)
        report_year_input = request.get("report_year", None)
        output_dirs = request.get("output_dirs", None)

        if output_dirs is not None:
            if not isinstance(output_dirs, list):
                raise HTTPException(status_code=400, detail="output_dirs 必须是字符串数组")
            output_dirs = [str(item).strip() for item in output_dirs if str(item).strip()]
            if not output_dirs:
                output_dirs = None

        scheduler = get_scheduler()

        # 如果指定了年份，解析年份
        if report_year_input:
            from datetime import date
            try:
                # 支持字符串或整数
                if isinstance(report_year_input, int):
                    report_year = report_year_input
                else:
                    report_year = int(report_year_input)

                report_year_date = date(report_year, 1, 1)
            except (ValueError, TypeError):
                raise HTTPException(status_code=400, detail=f"无效的年份格式: {report_year_input}，请使用 YYYY 格式或整数")
        else:
            from datetime import date
            report_year_date = date.today().replace(month=1, day=1)

        # 生成年报表（支持指定产线和年份）
        scheduler.generate_yearly_report(
            sub_tables=sub_tables,
            report_year=report_year_date,
            output_dirs_override=output_dirs,
        )

        # 获取文件名
        filename = f"年报表_{report_year_date.year}.pdf"

        # 获取文件路径
        filepath = scheduler.report_dir / 'yearly' / filename

        if not filepath.exists():
            raise HTTPException(status_code=500, detail="年报表生成失败，文件不存在")

        logger.info(f"年报表生成成功: {filepath}")

        return {
            "success": True,
            "message": "年报表生成成功",
            "filename": filename,
            "filepath": str(filepath)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成年报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"生成年报表失败: {str(e)}")


@router.post("/generate/weekly")
async def generate_weekly_report(request: dict = None):
    """
    立即生成指定周范围和产线的周报表

    请求体:
    - sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
    - start_date: 开始日期，格式YYYY-MM-DD（可选，不指定则使用本周周一）
    - end_date: 结束日期，格式YYYY-MM-DD（可选，不指定则使用本周周日）
    - output_dirs: 输出目录列表（可选，优先使用该列表执行冗余输出）

    返回:
    - success: 是否成功
    - message: 结果消息
    - filename: 生成的文件名
    - filepath: 文件完整路径
    """
    try:
        logger.info("收到生成周报表请求")

        # 解析请求参数
        if request is None:
            request = {}

        sub_tables = request.get("sub_tables", None)
        start_date_str = request.get("start_date", None)
        end_date_str = request.get("end_date", None)
        output_dirs = request.get("output_dirs", None)

        if output_dirs is not None:
            if not isinstance(output_dirs, list):
                raise HTTPException(status_code=400, detail="output_dirs 必须是字符串数组")
            output_dirs = [str(item).strip() for item in output_dirs if str(item).strip()]
            if not output_dirs:
                output_dirs = None

        scheduler = get_scheduler()

        # 如果指定了日期，解析日期
        if start_date_str and end_date_str:
            from datetime import datetime
            try:
                start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(status_code=400, detail="无效的日期格式，请使用 YYYY-MM-DD 格式")
        else:
            # 默认使用本周
            from datetime import date, timedelta
            today = date.today()
            # 计算本周一
            days_to_monday = today.weekday()
            start_date = today - timedelta(days=days_to_monday)
            end_date = start_date + timedelta(days=6)

        # 生成周报表（支持指定产线和日期范围）
        scheduler.generate_weekly_report(
            sub_tables=sub_tables,
            start_date=start_date,
            end_date=end_date,
            output_dirs_override=output_dirs,
        )

        # 获取文件名（基于周的开始日期）
        filename = f"周报表_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}.pdf"

        # 获取文件路径
        filepath = scheduler.report_dir / 'weekly' / filename

        if not filepath.exists():
            raise HTTPException(status_code=500, detail="周报表生成失败，文件不存在")

        logger.info(f"周报表生成成功: {filepath}")

        return {
            "success": True,
            "message": "周报表生成成功",
            "filename": filename,
            "filepath": str(filepath)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"生成周报表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"生成周报表失败: {str(e)}")
