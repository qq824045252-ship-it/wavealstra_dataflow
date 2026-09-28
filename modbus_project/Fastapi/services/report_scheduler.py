"""报表定时生成服务"""

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional
import pandas as pd
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from services.config import load_config, get_app_dir
from services.database import get_tdengine_connection
from services.threshold_utils import get_threshold_alarm_level
try:
    from services.production_pdf import export_production_pdf
    FPDF2_AVAILABLE = True
except Exception:
    export_production_pdf = None
    FPDF2_AVAILABLE = False

logger = logging.getLogger(__name__)

# PDF 生成支持
try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, PageBreak, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.platypus.doctemplate import PageTemplate, BaseDocTemplate
    from reportlab.platypus.frames import Frame
    from reportlab.platypus.flowables import HRFlowable
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import simpleSplit
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False
    logger.warning("reportlab 未安装，PDF 生成功能不可用。安装命令: pip install reportlab")

class ReportScheduler:
    """报表调度器"""

    CONFIG_SYNC_JOB_ID = 'report_config_sync'

    MANAGED_JOB_IDS = [
        'daily_pdf_report',
        'daily_csv_report',
        'weekly_pdf_report',
        'weekly_csv_report',
        'monthly_pdf_report',
        'monthly_csv_report',
        'yearly_pdf_report',
        'yearly_csv_report',
    ]

    def __init__(self, config_file='report_config.json'):
        # 获取脚本所在目录作为基础路径
        script_dir = get_app_dir()

        # 配置文件路径（使用绝对路径）
        config_path = Path(config_file)
        if not config_path.is_absolute():
            self.config_file = script_dir / config_path
        else:
            self.config_file = config_path

        # 报表输出目录（使用绝对路径）
        self.report_dir = script_dir / 'reports'
        self.report_dir.mkdir(exist_ok=True)

        self._config_mtime = None
        self._output_dirs_override = None
        self.config = self._load_config()
        self.scheduler = BackgroundScheduler(timezone='Asia/Shanghai')

    def _load_config(self):
        """加载配置文件"""
        if not self.config_file.exists():
            logger.warning(f"配置文件 {self.config_file.absolute()} 不存在，使用默认配置")
            self._config_mtime = None
            return None

        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            self._config_mtime = self.config_file.stat().st_mtime
            logger.info(f"已加载报表配置文件: {self.config_file.absolute()}")
            # 输出配置内容概要
            if config:
                report_contents = config.get('report_contents', {})
                logger.info(f"配置包含 {len(report_contents)} 个产线配置")
                for sub_table, rc in report_contents.items():
                    logger.info(f"  产线 {sub_table}: {self._describe_report_pages(rc)}")
            return config
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            return None

    @staticmethod
    def _dedupe_lines(lines) -> List[str]:
        result: List[str] = []
        seen = set()
        for line in lines or []:
            if not isinstance(line, str):
                continue
            normalized = line.strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            result.append(normalized)
        return result

    @staticmethod
    def _describe_report_pages(line_config: dict) -> str:
        if not isinstance(line_config, dict):
            return "无有效页面配置"

        details = []

        legacy_pages = line_config.get("pages")
        if isinstance(legacy_pages, list):
            details.append(f"legacy={len(legacy_pages)}页")

        for format_type in ("pdf", "csv"):
            format_config = line_config.get(format_type)
            if isinstance(format_config, dict):
                pages = format_config.get("pages")
                if isinstance(pages, list):
                    details.append(f"{format_type}={len(pages)}页")

        return ", ".join(details) if details else "无页面配置"

    def _get_line_aliases(self, line: str, cfg=None) -> List[str]:
        aliases = self._dedupe_lines([line])

        def add_mapping_aliases(mapping):
            if not isinstance(mapping, dict):
                return
            for friendly_name, sub_table in mapping.items():
                if line == friendly_name:
                    aliases[:] = self._dedupe_lines([*aliases, sub_table])
                elif line == sub_table:
                    aliases[:] = self._dedupe_lines([*aliases, friendly_name])

        if self.config:
            add_mapping_aliases(self.config.get("line_mapping", {}))

        if cfg is None:
            try:
                cfg = load_config()
            except Exception:
                cfg = None

        if cfg is not None:
            add_mapping_aliases(getattr(cfg, "line_to_sub_table_mapping", {}) or {})

        return aliases

    def _resolve_query_line(self, line: str, cfg=None) -> str:
        if cfg is None:
            try:
                cfg = load_config()
            except Exception:
                cfg = None

        aliases = self._get_line_aliases(line, cfg=cfg)
        if cfg is None:
            return aliases[0] if aliases else line

        available_lines = set()
        for table in getattr(cfg, "tables", []) or []:
            sub_table = getattr(table, "sub_table", None)
            if sub_table:
                available_lines.add(sub_table)

        for merged_table in getattr(cfg, "merged_tables", []) or []:
            merged_name = merged_table.get("name") if isinstance(merged_table, dict) else getattr(merged_table, "name", None)
            if merged_name:
                available_lines.add(merged_name)

        for alias in aliases:
            if alias in available_lines:
                return alias

        return aliases[0] if aliases else line

    def _remove_managed_jobs(self):
        """清理当前调度器中由报表模块管理的任务，避免旧任务残留。"""
        for job_id in self.MANAGED_JOB_IDS:
            try:
                if self.scheduler.get_job(job_id):
                    self.scheduler.remove_job(job_id)
                    logger.info(f"已移除旧调度任务: {job_id}")
            except Exception as e:
                logger.warning(f"移除调度任务 {job_id} 失败: {e}")

    def sync_config_if_changed(self):
        """检测配置文件变更并自动重建调度任务。"""
        try:
            if not self.config_file.exists():
                if self.config is not None:
                    logger.warning("报表配置文件已不存在，清空当前配置并移除调度任务")
                    self.config = None
                    self._config_mtime = None
                    self._remove_managed_jobs()
                return

            current_mtime = self.config_file.stat().st_mtime
            if self._config_mtime is None or current_mtime != self._config_mtime:
                logger.info("检测到报表配置文件变更，正在重载并重建调度任务")
                self.reload_config(rebuild_jobs=True)
        except Exception as e:
            logger.warning(f"自动同步报表配置失败: {e}")

    def _get_line_type(self, df: pd.DataFrame) -> str:
        """
        识别产线类型
        
        Returns:
            'fibc': 太空包 (cp5-1, cp5-2, cp5-3, cp3, ssp1, ssp2)
            'pbp': 纸袋
            'thf': 罐充
            'unknown': 未知
        """
        if '产线' in df.columns and len(df) > 0:
            line = df['产线'].iloc[0]
            if line in ['pbp', 'pbp_merged']:
                return 'pbp'
            elif line == 'thf':
                return 'thf'
            elif line in ['cp5_1', 'cp5_2', 'cp5_3', 'cp3', 'ssp1', 'ssp2']:
                return 'fibc'
        
        # 通过列名推断
        if 'zdsjzl1' in df.columns or 'A称实际重量(kg)' in df.columns:
            return 'pbp'
        elif 'bclz' in df.columns or '磅秤量值(kg)' in df.columns:
            return 'thf'
        elif 'bzzl_cn' in df.columns or '包装重量(kg)' in df.columns:
            return 'fibc'
        
        return 'unknown'

    def _find_weight_column(self, df: pd.DataFrame, line_type: str = None) -> str:
        """
        根据产线类型查找重量列
        
        Args:
            df: 数据DataFrame
            line_type: 产线类型（可选，不提供则自动识别）
            
        Returns:
            重量列名，未找到返回None
        """
        if line_type is None:
            line_type = self._get_line_type(df)
        
        if line_type == 'pbp':
            # 纸袋：优先使用合计质量，其次A/B称
            for col in ['ab_cumulative', '合计质量(kg)', 'zdsjzl1', 'A称实际重量(kg)']:
                if col in df.columns:
                    return col
        elif line_type == 'thf':
            # 罐充：使用磅秤量值
            for col in ['bclz', '磅秤量值(kg)']:
                if col in df.columns:
                    return col
        else:
            # 太空包/默认：使用包装重量
            for col in ['包装重量(KG)', 'bzzl', 'bzzl_cn', '包装重量', 'weight', '包装重量(kg)']:
                if col in df.columns:
                    return col

        return None

    def _get_field_decimals(self, line_name: str) -> dict:
        """获取指定产线的字段小数位配置

        Returns:
            dict: {字段名: 小数位数, 显示名: 小数位数}
        """
        decimals_map = {}
        if not self.config:
            return decimals_map

        line_config = self.config.get("report_contents", {}).get(line_name, {})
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

    def _format_df_floats(self, df: pd.DataFrame, decimals_map: dict) -> pd.DataFrame:
        """格式化DataFrame中的浮点数列

        Args:
            df: 输入DataFrame
            decimals_map: 字段小数位配置

        Returns:
            格式化后的DataFrame副本
        """
        if df.empty or not decimals_map:
            return df

        df_formatted = df.copy()

        for col in df_formatted.columns:
            if df_formatted[col].dtype in ['float64', 'float32']:
                decimals = decimals_map.get(col, 2)
                df_formatted[col] = df_formatted[col].apply(
                    lambda x: round(x, decimals) if pd.notna(x) else x
                )

        return df_formatted

    def _calculate_daily_statistics(self, df: pd.DataFrame) -> dict:
        """
        计算日报表统计数据（支持太空包、纸袋、罐充）

        Returns:
            dict: {
                'total_packages': 总生产包数/桶数,
                'max_weight': 上限规格（实际最大重量）,
                'min_weight': 下限规格（实际最小重量）,
                'defect_count': 重量不良包数（从阈值报警获取）,
                'defect_rate': 重量不良率（不良数/总数）,
                'avg_weight': 平均重量,
                'weight_std': 重量标准差,
                'batches': 当日所有批次列表,
                'line_type': 产线类型（fibc/pbp/thf）,
                # 纸袋专用字段
                'avg_weight_a': A称平均重量,
                'avg_weight_b': B称平均重量,
                # 罐充专用字段
                'avg_static_value': 平均灌冲静电值
            }
        """
        if df.empty:
            return {
                'total_packages': 0,
                'max_weight': None,
                'min_weight': None,
                'defect_count': 0,
                'defect_rate': 0.0,
                'avg_weight': None,
                'weight_std': None,
                'batches': [],
                'line_type': 'unknown'
            }

        # 识别产线类型
        line_type = self._get_line_type(df)
        
        # 查找包装重量列
        weight_col = self._find_weight_column(df, line_type)

        # 查找批号列
        batch_col = self._find_batch_column(df)

        stats = {
            'total_packages': len(df),
            'max_weight': None,  # 上限规格（实际最大值）
            'min_weight': None,  # 下限规格（实际最小值）
            'defect_count': 0,
            'defect_rate': 0.0,
            'avg_weight': None,
            'weight_std': None,
            'batches': [],
            'line_type': line_type
        }

        if weight_col:
            # 上限规格 = 当天实际最大重量
            stats['max_weight'] = df[weight_col].max()
            # 下限规格 = 当天实际最小重量
            stats['min_weight'] = df[weight_col].min()
            # 平均重量
            stats['avg_weight'] = df[weight_col].mean()
            # 重量标准差
            try:
                stats['weight_std'] = df[weight_col].std()
            except:
                stats['weight_std'] = None

        # 纸袋专用统计
        if line_type == 'pbp':
            # A称平均重量
            for col in ['zdsjzl1', 'A称实际重量(kg)']:
                if col in df.columns:
                    stats['avg_weight_a'] = df[col].mean()
                    break
            # B称平均重量
            for col in ['zdsjzl2', 'B称实际重量(kg)']:
                if col in df.columns:
                    stats['avg_weight_b'] = df[col].mean()
                    break
        
        # 罐充专用统计
        if line_type == 'thf':
            # 平均灌冲静电值
            for col in ['gcjdz', '灌冲静电值']:
                if col in df.columns:
                    stats['avg_static_value'] = df[col].mean()
                    break

        # 获取所有批次
        if batch_col:
            stats['batches'] = df[batch_col].dropna().unique().tolist()
        elif '批号' in df.columns:
            stats['batches'] = df['批号'].dropna().unique().tolist()

        # 计算不良包数（从后端阈值报警逻辑获取）
        if '产线' in df.columns and weight_col:
            for line in df['产线'].unique():
                line_df = df[df['产线'] == line]
                current_line_type = self._get_line_type(line_df)
                current_weight_col = self._find_weight_column(line_df, current_line_type) or weight_col
                threshold_rules = self._get_threshold_rules(line)
                
                # 根据产线类型确定需要检查的列
                cols_to_check = [current_weight_col] if current_weight_col else []
                if current_line_type == 'pbp':
                    # 纸袋：还需要检查A/B称重量
                    for col in ['zdsjzl1', 'zdsjzl2', 'A称实际重量(kg)', 'B称实际重量(kg)']:
                        if col in line_df.columns and col not in cols_to_check:
                            cols_to_check.append(col)
                elif current_line_type == 'thf':
                    # 罐充：还需要检查各包装机测试值
                    for col in ['bzjcsz1_cn', 'bzjcsz2_cn', 'bzjcsz3_cn', 'bzjcsz4_cn',
                                '包装机测试值(kg)1#', '包装机测试值(kg)2#', '包装机测试值(kg)3#', '包装机测试值(kg)4#']:
                        if col in line_df.columns and col not in cols_to_check:
                            cols_to_check.append(col)
                
                for _, row in line_df.iterrows():
                    has_alert = False
                    for col in cols_to_check:
                        value = row.get(col)
                        if pd.isna(value):
                            continue

                        # 检查是否触发报警（warning或critical级别）
                        for rule in threshold_rules:
                            if self._rule_matches_column(rule, col):
                                level = self._check_threshold_level(value, rule, row_context=row)
                                if level in ['warning', 'critical']:
                                    has_alert = True
                                    break

                        if has_alert:
                            break

                    if has_alert:
                        stats['defect_count'] += 1

        # 计算不良率
        if stats['total_packages'] > 0:
            stats['defect_rate'] = (stats['defect_count'] / stats['total_packages']) * 100

        return stats

    def _calculate_monthly_statistics(self, df: pd.DataFrame) -> list:
        """
        计算月报表统计数据（每日日报平均值）

        Returns:
            list: 每日统计数据列表
        """
        if df.empty or 'ts' not in df.columns:
            return []

        daily_stats = []

        # 确保ts列是datetime类型
        if not pd.api.types.is_datetime64_any_dtype(df['ts']):
            try:
                df['ts'] = pd.to_datetime(df['ts'])
            except:
                logger.warning("无法转换时间戳列")
                return []

        # 按日期分组
        df['date'] = df['ts'].dt.date
        grouped = df.groupby('date')

        for date, day_df in grouped:
            day_stats = self._calculate_daily_statistics(day_df)
            day_stats['date'] = date.strftime('%Y-%m-%d')
            daily_stats.append(day_stats)

        return daily_stats

    def _calculate_yearly_statistics(self, df: pd.DataFrame) -> list:
        """
        计算年报表统计数据（每月月报平均值）

        Returns:
            list: 每月统计数据列表
        """
        if df.empty or 'ts' not in df.columns:
            return []

        monthly_stats = []

        # 确保ts列是datetime类型
        if not pd.api.types.is_datetime64_any_dtype(df['ts']):
            try:
                df['ts'] = pd.to_datetime(df['ts'])
            except:
                logger.warning("无法转换时间戳列")
                return []

        # 按月份分组
        df['year_month'] = df['ts'].dt.to_period('M')
        grouped = df.groupby('year_month')

        for month, month_df in grouped:
            # 获取该月的每日统计数据
            daily_stats = self._calculate_monthly_statistics(month_df)

            if daily_stats:
                # 计算月平均值（基于每日统计）
                monthly_avg = {
                    'year_month': str(month),
                    'avg_total_packages': sum(d['total_packages'] for d in daily_stats) / len(daily_stats),
                    'avg_max_weight': sum(d['max_weight'] for d in daily_stats if d['max_weight']) / len([d for d in daily_stats if d['max_weight']]) if any(d['max_weight'] for d in daily_stats) else None,
                    'avg_min_weight': sum(d['min_weight'] for d in daily_stats if d['min_weight']) / len([d for d in daily_stats if d['min_weight']]) if any(d['min_weight'] for d in daily_stats) else None,
                    'avg_defect_count': sum(d['defect_count'] for d in daily_stats) / len(daily_stats),
                    'avg_defect_rate': sum(d['defect_rate'] for d in daily_stats) / len(daily_stats),
                    'avg_weight': sum(d['avg_weight'] for d in daily_stats if d['avg_weight']) / len([d for d in daily_stats if d['avg_weight']]) if any(d['avg_weight'] for d in daily_stats) else None,
                    'avg_weight_std': sum(d['weight_std'] for d in daily_stats if d['weight_std']) / len([d for d in daily_stats if d['weight_std']]) if any(d['weight_std'] for d in daily_stats) else None
                }
                monthly_stats.append(monthly_avg)

        return monthly_stats

    def _save_report_pdf(self, df: pd.DataFrame, filename: str, subdir: str, title: str = "生产统计报表", daily_stats: pd.DataFrame = None):
        """保存报表为PDF（基于配置生成，支持多页）。

        支持可配置的行数限制：
          - basic.pdf_row_limit       : 每个产线最多保留的行数（None 表示不限制）
          - basic.pdf_page_row_limit  : 每页明细表最多的行数（None 表示不限制）
        默认为不限制，以避免数据缺失。

        Args:
            df: 生产数据DataFrame
            filename: 文件名
            subdir: 子目录
            title: 报表标题
            daily_stats: 每日统计数据（可选，用于月报和年报）
        """
        if df.empty:
            logger.warning(f"报表数据为空，跳过生成: {filename}")
            return

        if not FPDF2_AVAILABLE or export_production_pdf is None:
            logger.warning(f"fpdf2 功能不可用，跳过生成: {filename}")
            return

        filepath = self.report_dir / subdir / filename

        try:
            title_text = title or "生产日报表"
            report_date = datetime.now()
            export_production_pdf(
                df=df,
                output_path=str(filepath),
                title=title_text,
                report_date=report_date,
                line_name_converter=self._convert_line_name,
                stats_calculator=self._calculate_daily_statistics,
                batch_column_finder=self._find_batch_column,
            )
            logger.info(f"PDF报表已生成(fpdf2): {filepath}")
            
            # 复制文件到所有配置的输出目录（用于冗余备份）
            self._copy_file_to_all_dirs(filepath, subdir)
            return
        except Exception as fpdf_error:
            logger.error(f"fpdf2 生成失败: {fpdf_error}", exc_info=True)
            raise

        # 可配置的行数限制（默认不限制，避免数据缺失）
        pdf_row_limit = None
        pdf_page_row_limit = None
        try:
            if self.config and 'basic' in self.config:
                base_cfg = self.config['basic']
                if base_cfg.get('pdf_row_limit') is not None:
                    pdf_row_limit = int(base_cfg.get('pdf_row_limit'))
                if base_cfg.get('pdf_page_row_limit') is not None:
                    pdf_page_row_limit = int(base_cfg.get('pdf_page_row_limit'))
            # 0 或负数视为不限制，防止误伤
            if pdf_row_limit is not None and pdf_row_limit <= 0:
                pdf_row_limit = None
            if pdf_page_row_limit is not None and pdf_page_row_limit <= 0:
                pdf_page_row_limit = None
        except Exception as e:
            logger.warning(f"解析PDF行数限制配置失败，使用不限制: {e}")
            pdf_row_limit = None
            pdf_page_row_limit = None

        if '产线' in df.columns and pdf_row_limit:
            limited_df = pd.DataFrame()
            for line in df['产线'].unique():
                line_data = df[df['产线'] == line]
                line_data = line_data.head(pdf_row_limit)
                limited_df = pd.concat([limited_df, line_data], ignore_index=True)
            df = limited_df
            logger.info(f"PDF数据按每产线 {pdf_row_limit} 行限制，处理 {len(df)} 行数据")
        elif pdf_row_limit:
            df = df.head(pdf_row_limit)
            logger.info(f"PDF数据按全局 {pdf_row_limit} 行限制，处理 {len(df)} 行数据")
        
        try:
            # 注册中文字体，优先使用本地字体，始终保证有中文能力的后备
            try:
                # 先注册内置 CID 字体作为兜底
                cid_name = "STSong-Light"
                pdfmetrics.registerFont(UnicodeCIDFont(cid_name))
                font_name = cid_name

                candidate_fonts = [
                    ("SimHei", "C:/Windows/Fonts/simhei.ttf"),
                    ("SimSun", "C:/Windows/Fonts/simsun.ttc"),
                    ("MSYH", "C:/Windows/Fonts/msyh.ttc"),
                ]
                for name, path in candidate_fonts:
                    if os.path.exists(path):
                        pdfmetrics.registerFont(TTFont(name, path))
                        font_name = name
                        break
                if font_name == cid_name:
                    logger.warning("未找到本地中文字体，使用内置CID字体 STSong-Light")
            except Exception as e:
                # 兜底保持中文可用
                font_name = "STSong-Light"
                try:
                    pdfmetrics.registerFont(UnicodeCIDFont(font_name))
                except Exception:
                    pass
                logger.warning(f"注册中文字体失败，使用内置CID字体，可能影响样式: {e}")
            
            # 创建PDF文档（横向，缩小边距便于放置更多列）
            doc = SimpleDocTemplate(
                str(filepath),
                pagesize=landscape(A4),
                leftMargin=0.4 * inch,
                rightMargin=0.4 * inch,
                topMargin=0.6 * inch,  # 增加上边距以容纳长标题
                bottomMargin=0.4 * inch,
            )
            elements = []
            available_width = doc.width

            def fit_col_widths(widths: list[float]) -> list[float]:
                """Scale column widths to fit the available page width."""
                try:
                    total = sum(widths)
                    if total <= 0:
                        return widths
                    if total > available_width:
                        scale = available_width / total
                        return [w * scale for w in widths]
                    return widths
                except Exception:
                    return widths
            
            # 样式
            styles = getSampleStyleSheet()
            # 主色调 — 现代工业风科技蓝色系（参考 HTML 看板设计）
            COLOR_PRIMARY = colors.HexColor('#0F172A')      # 深石板灰，标题主文字
            COLOR_ACCENT = colors.HexColor('#0EA5E9')       # 科技蓝，主色/强调
            COLOR_ACCENT_DARK = colors.HexColor('#0284C7')  # 深蓝，辅助色
            COLOR_HEADER_BG = colors.HexColor('#F8FAFC')    # 极浅灰，表头背景
            COLOR_HEADER_TEXT = colors.HexColor('#64748B')   # 灰色，表头文字
            COLOR_LABEL_BG = colors.HexColor('#F1F5F9')     # 浅蓝灰，KPI 卡片背景
            COLOR_ROW_ALT = colors.HexColor('#F8FAFC')      # 交替行背景
            COLOR_BORDER = colors.HexColor('#E2E8F0')       # 边框线
            COLOR_GRID = colors.HexColor('#E2E8F0')         # 网格线
            COLOR_SUCCESS = colors.HexColor('#10B981')      # 成功绿
            COLOR_SUCCESS_BG = colors.HexColor('#D1FAE5')   # 成功绿背景
            COLOR_DANGER = colors.HexColor('#EF4444')       # 警示红
            COLOR_DANGER_BG = colors.HexColor('#FEE2E2')    # 警示红背景
            COLOR_TEXT_MUTED = colors.HexColor('#64748B')   # 柔和文字
            COLOR_CARD_BORDER = colors.HexColor('#E2E8F0')  # 卡片边框
            COLOR_ACCENT_LIGHT = colors.HexColor('#E0F2FE') # 科技蓝浅色背景

            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontName=font_name,
                fontSize=20,
                alignment=TA_LEFT,
                spaceAfter=2,
                textColor=colors.HexColor('#1E293B'),
                wordWrap='CJK'
            )

            # 副标题样式（日期、规格范围）
            subtitle_style = ParagraphStyle(
                'SubtitleStyle',
                fontName=font_name,
                fontSize=10,
                alignment=TA_LEFT,
                textColor=COLOR_TEXT_MUTED,
                spaceAfter=4,
                wordWrap='CJK',
            )

            # 规格徽章样式
            spec_badge_style = ParagraphStyle(
                'SpecBadgeStyle',
                fontName=font_name,
                fontSize=9,
                alignment=TA_LEFT,
                textColor=COLOR_ACCENT_DARK,
                spaceAfter=12,
                wordWrap='CJK',
            )
            
            # 自定义 Heading2 样式（支持中文）
            heading2_style = ParagraphStyle(
                'CustomHeading2',
                parent=styles['Heading2'],
                fontName=font_name,
                fontSize=12,
                spaceAfter=8,
                textColor=COLOR_PRIMARY,
            )

            # 自定义 Heading3 样式（支持中文，用于产线标题）
            heading3_style = ParagraphStyle(
                'CustomHeading3',
                parent=styles['Heading3'],
                fontName=font_name,
                fontSize=10,
                spaceAfter=6,
                textColor=COLOR_ACCENT_DARK
            )

            # 自定义 Heading1 样式（支持中文，更大字号）
            heading1_style = ParagraphStyle(
                'CustomHeading1',
                parent=styles['Heading1'],
                fontName=font_name,
                fontSize=14,
                spaceBefore=8,
                spaceAfter=6,
                textColor=COLOR_PRIMARY
            )

            # 表格内文字样式
            cell_style = ParagraphStyle(
                'CellStyle',
                fontName=font_name,
                fontSize=8,
                alignment=TA_CENTER,
                wordWrap='CJK',
                leading=11,
            )
            cell_style_left = ParagraphStyle(
                'CellStyleLeft',
                fontName=font_name,
                fontSize=8,
                alignment=TA_LEFT,
                wordWrap='CJK',
                leading=11,
            )
            header_cell_style = ParagraphStyle(
                'HeaderCellStyle',
                fontName=font_name,
                fontSize=8,
                alignment=TA_CENTER,
                textColor=COLOR_HEADER_TEXT,
                wordWrap='CJK',
                leading=12,
            )
            def build_kv_summary(labels, values, cols_per_row=4):
                """构建现代 KPI 卡片式摘要布局（参考 HTML 看板设计）"""
                kpi_title_style = ParagraphStyle(
                    'KPITitle', fontName=font_name, fontSize=8,
                    alignment=TA_CENTER, textColor=COLOR_TEXT_MUTED,
                    wordWrap='CJK', leading=11,
                )
                kpi_value_style = ParagraphStyle(
                    'KPIValue', fontName=font_name, fontSize=14,
                    alignment=TA_CENTER, textColor=colors.HexColor('#0F172A'),
                    wordWrap='CJK', leading=18,
                )
                pairs = list(zip(labels, values))
                rows = []
                for i in range(0, len(pairs), cols_per_row):
                    chunk = pairs[i:i+cols_per_row]
                    label_row = []
                    value_row = []
                    for lbl, val in chunk:
                        label_row.append(Paragraph(lbl, kpi_title_style))
                        # 对不良率等指标着色
                        val_str = str(val)
                        if '不良率' in lbl:
                            try:
                                rate = float(val_str)
                                if rate <= 0:
                                    val_str = f'<font color="#10B981">{val_str}%</font>'
                                elif rate > 5:
                                    val_str = f'<font color="#EF4444">{val_str}%</font>'
                                else:
                                    val_str = f'<font color="#F59E0B">{val_str}%</font>'
                            except (ValueError, TypeError):
                                pass
                        value_row.append(Paragraph(val_str, kpi_value_style))
                    while len(label_row) < cols_per_row:
                        label_row.append('')
                        value_row.append('')
                    rows.append(label_row)
                    rows.append(value_row)

                col_w = available_width / cols_per_row
                col_widths = fit_col_widths([col_w] * cols_per_row)

                tbl = Table(rows, colWidths=col_widths)
                style_cmds = [
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('BACKGROUND', (0, 0), (-1, -1), COLOR_LABEL_BG),
                    ('BOX', (0, 0), (-1, -1), 0.5, COLOR_CARD_BORDER),
                    ('ROUNDEDCORNERS', [4, 4, 4, 4]),
                ]
                for c in range(1, cols_per_row):
                    style_cmds.append(('LINEBEFORE', (c, 0), (c, -1), 0.5, COLOR_CARD_BORDER))
                for r in range(0, len(rows), 2):
                    style_cmds.extend([
                        ('TOPPADDING', (0, r), (-1, r), 12),
                        ('BOTTOMPADDING', (0, r), (-1, r), 2),
                    ])
                for r in range(1, len(rows), 2):
                    style_cmds.extend([
                        ('TOPPADDING', (0, r), (-1, r), 0),
                        ('BOTTOMPADDING', (0, r), (-1, r), 12),
                    ])
                tbl.setStyle(TableStyle(style_cmds))
                return tbl

            def build_data_table(headers, data_rows, header_bg=None, col_widths_hint=None):
                """构建现代数据表格（轻色表头、水平线分隔、交替行背景）"""
                if header_bg is None:
                    header_bg = COLOR_HEADER_BG
                table_data = []
                header_row = [Paragraph(h, header_cell_style) for h in headers]
                table_data.append(header_row)
                for row in data_rows:
                    styled_cells = []
                    for i, v in enumerate(row):
                        v_str = str(v)
                        # 对不良率列自动着色
                        if i < len(headers) and '不良率' in headers[i]:
                            try:
                                rate = float(v_str.replace('%', ''))
                                if rate <= 0:
                                    v_str = f'<font color="#10B981">{v_str}</font>'
                                elif rate > 5:
                                    v_str = f'<font color="#EF4444">{v_str}</font>'
                            except (ValueError, TypeError):
                                pass
                        styled_cells.append(Paragraph(v_str, cell_style))
                    table_data.append(styled_cells)

                if col_widths_hint:
                    col_widths = fit_col_widths(col_widths_hint)
                else:
                    num_cols = len(headers)
                    col_widths = fit_col_widths([available_width / num_cols] * num_cols)

                tbl = Table(table_data, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(TableStyle([
                    # 表头：轻色背景 + 灰色文字 + 底部粗线
                    ('BACKGROUND', (0, 0), (-1, 0), header_bg),
                    ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_HEADER_TEXT),
                    ('LINEBELOW', (0, 0), (-1, 0), 1.5, COLOR_BORDER),
                    # 对齐
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('FONTNAME', (0, 0), (-1, -1), font_name),
                    # 内边距
                    ('TOPPADDING', (0, 0), (-1, 0), 10),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
                    ('TOPPADDING', (0, 1), (-1, -1), 7),
                    ('BOTTOMPADDING', (0, 1), (-1, -1), 7),
                    ('LEFTPADDING', (0, 0), (-1, -1), 6),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                    # 仅水平线（无纵向网格，更简洁现代）
                    ('LINEBELOW', (0, 1), (-1, -2), 0.5, COLOR_GRID),
                    ('LINEBELOW', (0, -1), (-1, -1), 0.5, COLOR_BORDER),
                    # 交替行背景
                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COLOR_ROW_ALT]),
                ]))
                return tbl

            def build_line_stats_bar(line_name, line_stats, line_type='fibc'):
                """构建产线统计信息栏（类似 HTML 看板的 card-header）"""
                bar_label_style = ParagraphStyle(
                    'BarLabel', fontName=font_name, fontSize=9,
                    textColor=COLOR_TEXT_MUTED, wordWrap='CJK', leading=12,
                )
                bar_value_style = ParagraphStyle(
                    'BarValue', fontName=font_name, fontSize=10,
                    textColor=COLOR_PRIMARY, wordWrap='CJK', leading=12,
                )
                total_pkg = line_stats.get('total_packages', 0)
                defect_rate = line_stats.get('defect_rate', 0)
                avg_weight = line_stats.get('avg_weight', 0)
                weight_std = line_stats.get('weight_std', 0)
                # 不良率着色
                if pd.notna(defect_rate):
                    if defect_rate <= 0:
                        dr_str = f'<font color="#10B981">{defect_rate:.2f}%</font>'
                    elif defect_rate > 5:
                        dr_str = f'<font color="#EF4444">{defect_rate:.2f}%</font>'
                    else:
                        dr_str = f'<font color="#F59E0B">{defect_rate:.2f}%</font>'
                else:
                    dr_str = 'N/A'
                row = [
                    Paragraph('总包数:', bar_label_style),
                    Paragraph(f'<b>{total_pkg}</b>', bar_value_style),
                    Paragraph('不良率:', bar_label_style),
                    Paragraph(f'<b>{dr_str}</b>', bar_value_style),
                    Paragraph('平均重量:', bar_label_style),
                    Paragraph(f'<b>{avg_weight:.2f}</b>' if pd.notna(avg_weight) else '<b>N/A</b>', bar_value_style),
                    Paragraph('标准差:', bar_label_style),
                    Paragraph(f'<b>{weight_std:.4f}</b>' if pd.notna(weight_std) else '<b>N/A</b>', bar_value_style),
                ]
                cw = fit_col_widths([available_width * w for w in [0.08, 0.10, 0.08, 0.12, 0.10, 0.14, 0.08, 0.14]])
                tbl = Table([row], colWidths=cw)
                tbl.setStyle(TableStyle([
                    ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                    ('BACKGROUND', (0, 0), (-1, -1), COLOR_HEADER_BG),
                    ('BOX', (0, 0), (-1, -1), 0.5, COLOR_CARD_BORDER),
                    ('TOPPADDING', (0, 0), (-1, -1), 8),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                    ('LEFTPADDING', (0, 0), (-1, -1), 6),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ]))
                return tbl

            def section_divider():
                """返回科技蓝色调分隔符"""
                return HRFlowable(width="100%", thickness=1, color=COLOR_ACCENT, spaceAfter=10, spaceBefore=8)

            # 添加标题（现代看板风格：大标题 + 日期副标题 + 蓝色横线）
            elements.append(Paragraph(title, title_style))
            date_str = datetime.now().strftime('%Y年%m月%d日')
            elements.append(Paragraph(f'生成日期: {date_str}', subtitle_style))
            elements.append(HRFlowable(width="100%", thickness=1.5, color=COLOR_ACCENT, spaceAfter=16, spaceBefore=4))

            
            # 添加总结信息
            if not df.empty:
                # 使用新的统计计算方法
                stats = self._calculate_daily_statistics(df)
                line_type = stats.get('line_type', 'unknown')

                # 根据产线类型创建不同的总结表格（使用紧凑 key-value 布局）
                if line_type == 'pbp':
                    labels = ['总生产包数', '上限规格(KG)', '下限规格(KG)', 'A称平均(KG)', 'B称平均(KG)', '合计平均(KG)', '重量标准差(KG)']
                    values = [
                        f'{stats["total_packages"]}',
                        f'{stats["max_weight"]:.2f}' if pd.notna(stats["max_weight"]) else 'N/A',
                        f'{stats["min_weight"]:.2f}' if pd.notna(stats["min_weight"]) else 'N/A',
                        f'{stats.get("avg_weight_a", 0):.2f}' if pd.notna(stats.get("avg_weight_a")) else 'N/A',
                        f'{stats.get("avg_weight_b", 0):.2f}' if pd.notna(stats.get("avg_weight_b")) else 'N/A',
                        f'{stats["avg_weight"]:.2f}' if pd.notna(stats["avg_weight"]) else 'N/A',
                        f'{stats["weight_std"]:.4f}' if pd.notna(stats["weight_std"]) else 'N/A'
                    ]
                elif line_type == 'thf':
                    labels = ['总生产桶数', '上限规格(KG)', '下限规格(KG)', '重量不良桶数', '重量不良率(%)', '磅秤平均(KG)', '静电值平均', '重量标准差(KG)']
                    values = [
                        f'{stats["total_packages"]}',
                        f'{stats["max_weight"]:.2f}' if pd.notna(stats["max_weight"]) else 'N/A',
                        f'{stats["min_weight"]:.2f}' if pd.notna(stats["min_weight"]) else 'N/A',
                        f'{stats["defect_count"]}',
                        f'{stats["defect_rate"]:.2f}',
                        f'{stats["avg_weight"]:.2f}' if pd.notna(stats["avg_weight"]) else 'N/A',
                        f'{stats.get("avg_static_value", 0):.2f}' if pd.notna(stats.get("avg_static_value")) else 'N/A',
                        f'{stats["weight_std"]:.4f}' if pd.notna(stats["weight_std"]) else 'N/A'
                    ]
                else:
                    labels = ['总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
                    values = [
                        f'{stats["total_packages"]}',
                        f'{stats["max_weight"]:.2f}' if pd.notna(stats["max_weight"]) else 'N/A',
                        f'{stats["min_weight"]:.2f}' if pd.notna(stats["min_weight"]) else 'N/A',
                        f'{stats["defect_count"]}',
                        f'{stats["defect_rate"]:.2f}',
                        f'{stats["avg_weight"]:.2f}' if pd.notna(stats["avg_weight"]) else 'N/A',
                        f'{stats["weight_std"]:.4f}' if pd.notna(stats["weight_std"]) else 'N/A'
                    ]

                elements.append(Paragraph("总体生产总结", heading1_style))
                elements.append(build_kv_summary(labels, values))
                elements.append(Spacer(1, 0.2*inch))

                # 对于周报表和月报表，显示每日生产总结和各产线生产总结
                if (subdir == 'weekly' or subdir == 'monthly') and not df.empty:
                    # 二级：每日生产总结（一个表格显示所有天数）
                    if 'ts' in df.columns:
                        elements.append(Paragraph("每日生产总结", heading1_style))
                        elements.append(Spacer(1, 0.15*inch))

                        # 确保ts列是datetime类型
                        if not pd.api.types.is_datetime64_any_dtype(df['ts']):
                            try:
                                df['ts'] = pd.to_datetime(df['ts'])
                            except:
                                logger.warning("无法转换时间戳列")

                        # 提取日期部分
                        df['date'] = df['ts'].dt.date

                        # 创建每日统计表格（所有天数在一个表格中）
                        daily_table_headers = ['日期', '总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
                        daily_rows = []

                        for date in sorted(df['date'].unique()):
                            day_df = df[df['date'] == date]
                            day_stats = self._calculate_daily_statistics(day_df)

                            daily_rows.append([
                                date.strftime('%Y-%m-%d'),
                                f'{day_stats["total_packages"]}',
                                f'{day_stats["max_weight"]:.2f}' if pd.notna(day_stats["max_weight"]) else 'N/A',
                                f'{day_stats["min_weight"]:.2f}' if pd.notna(day_stats["min_weight"]) else 'N/A',
                                f'{day_stats["defect_count"]}',
                                f'{day_stats["defect_rate"]:.2f}',
                                f'{day_stats["avg_weight"]:.2f}' if pd.notna(day_stats["avg_weight"]) else 'N/A',
                                f'{day_stats["weight_std"]:.4f}' if pd.notna(day_stats["weight_std"]) else 'N/A'
                            ])

                        elements.append(build_data_table(daily_table_headers, daily_rows))
                        elements.append(Spacer(1, 0.2*inch))

                    # 三级：每天各产线生产总结（按天分组显示）
                    if 'ts' in df.columns and '产线' in df.columns:
                        for date_idx, date in enumerate(sorted(df['date'].unique())):
                            day_df = df[df['date'] == date]

                            # 添加日期标题
                            elements.append(Paragraph(f"{date.strftime('%Y-%m-%d')} 各产线生产总结", heading1_style))

                            # 创建产线统计表格（所有产线在一个表格中）
                            line_table_headers = ['产线名称', '总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
                            line_rows = []

                            for line in sorted(day_df['产线'].unique()):
                                line_df = day_df[day_df['产线'] == line]
                                line_stats = self._calculate_daily_statistics(line_df)
                                display_line_name = self._convert_line_name(line)

                                line_rows.append([
                                    display_line_name,
                                    f'{line_stats["total_packages"]}',
                                    f'{line_stats["max_weight"]:.2f}' if pd.notna(line_stats["max_weight"]) else 'N/A',
                                    f'{line_stats["min_weight"]:.2f}' if pd.notna(line_stats["min_weight"]) else 'N/A',
                                    f'{line_stats["defect_count"]}',
                                    f'{line_stats["defect_rate"]:.2f}',
                                    f'{line_stats["avg_weight"]:.2f}' if pd.notna(line_stats["avg_weight"]) else 'N/A',
                                    f'{line_stats["weight_std"]:.4f}' if pd.notna(line_stats["weight_std"]) else 'N/A'
                                ])

                            elements.append(build_data_table(line_table_headers, line_rows))

                            # 如果不是最后一天，添加分页
                            if date_idx < len(df['date'].unique()) - 1:
                                elements.append(PageBreak())

                # 对于日报表，按产线和批次层级显示统计
                if subdir == 'daily' and not df.empty:
                    # 检查是否有多个产线
                    if '产线' in df.columns and len(df['产线'].unique()) > 1:
                        # 多个产线：显示每个产线的统计和批次统计
                        unique_lines = df['产线'].drop_duplicates().tolist()
                        for line_idx, line in enumerate(unique_lines):
                            line_df = df[df['产线'] == line]

                            # 计算该产线的统计
                            line_stats = self._calculate_daily_statistics(line_df)
                            current_line_type = line_stats.get('line_type', 'unknown')
                            display_line_name = self._convert_line_name(line)

                            # 添加产线标题（带分隔线）
                            elements.append(section_divider())
                            elements.append(Paragraph(f"产线: {display_line_name}", heading1_style))

                            # 根据产线类型创建 key-value 统计表格
                            if current_line_type == 'pbp':
                                line_labels = ['总生产包数', '上限规格(KG)', '下限规格(KG)', 'A称平均(KG)', 'B称平均(KG)', '合计平均(KG)', '重量标准差(KG)']
                                line_values = [
                                    f'{line_stats["total_packages"]}',
                                    f'{line_stats["max_weight"]:.2f}' if pd.notna(line_stats["max_weight"]) else 'N/A',
                                    f'{line_stats["min_weight"]:.2f}' if pd.notna(line_stats["min_weight"]) else 'N/A',
                                    f'{line_stats.get("avg_weight_a", 0):.2f}' if pd.notna(line_stats.get("avg_weight_a")) else 'N/A',
                                    f'{line_stats.get("avg_weight_b", 0):.2f}' if pd.notna(line_stats.get("avg_weight_b")) else 'N/A',
                                    f'{line_stats["avg_weight"]:.2f}' if pd.notna(line_stats["avg_weight"]) else 'N/A',
                                    f'{line_stats["weight_std"]:.4f}' if pd.notna(line_stats["weight_std"]) else 'N/A'
                                ]
                            elif current_line_type == 'thf':
                                line_labels = ['总生产桶数', '上限规格(KG)', '下限规格(KG)', '重量不良桶数', '重量不良率(%)', '磅秤平均(KG)', '静电值平均', '重量标准差(KG)']
                                line_values = [
                                    f'{line_stats["total_packages"]}',
                                    f'{line_stats["max_weight"]:.2f}' if pd.notna(line_stats["max_weight"]) else 'N/A',
                                    f'{line_stats["min_weight"]:.2f}' if pd.notna(line_stats["min_weight"]) else 'N/A',
                                    f'{line_stats["defect_count"]}',
                                    f'{line_stats["defect_rate"]:.2f}',
                                    f'{line_stats["avg_weight"]:.2f}' if pd.notna(line_stats["avg_weight"]) else 'N/A',
                                    f'{line_stats.get("avg_static_value", 0):.2f}' if pd.notna(line_stats.get("avg_static_value")) else 'N/A',
                                    f'{line_stats["weight_std"]:.4f}' if pd.notna(line_stats["weight_std"]) else 'N/A'
                                ]
                            else:
                                line_labels = ['总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
                                line_values = [
                                    f'{line_stats["total_packages"]}',
                                    f'{line_stats["max_weight"]:.2f}' if pd.notna(line_stats["max_weight"]) else 'N/A',
                                    f'{line_stats["min_weight"]:.2f}' if pd.notna(line_stats["min_weight"]) else 'N/A',
                                    f'{line_stats["defect_count"]}',
                                    f'{line_stats["defect_rate"]:.2f}',
                                    f'{line_stats["avg_weight"]:.2f}' if pd.notna(line_stats["avg_weight"]) else 'N/A',
                                    f'{line_stats["weight_std"]:.4f}' if pd.notna(line_stats["weight_std"]) else 'N/A'
                                ]

                            elements.append(build_kv_summary(line_labels, line_values))
                            elements.append(Spacer(1, 0.15*inch))

                            # 显示该产线的批次统计
                            batch_col = self._find_batch_column(line_df)
                            if batch_col and batch_col in line_df.columns and line_stats["batches"]:
                                display_line_name = self._convert_line_name(line)
                                elements.append(Paragraph(f"产线 {display_line_name} - 各批次生产统计", heading2_style))

                                batch_line_type = self._get_line_type(line_df)
                                grade_col = None
                                for col in ['品级', 'grade', '等级', 'pj']:
                                    if col in line_df.columns:
                                        grade_col = col
                                        break
                                lot_col = None
                                for col in ['Lot no.', 'LOT NO.', 'lot_no', 'lot']:
                                    if col in line_df.columns:
                                        lot_col = col
                                        break

                                # 根据产线类型构建不同的表头和列宽
                                if batch_line_type == 'pbp':
                                    table_headers = ['序号', '批号', 'Lot no.', '规格号', '上限规格(kg)', '下限规格(kg)', '总生产包数', 'A称平均(kg)', 'B称平均(kg)', '合计平均(kg)', '重量标准差']
                                elif batch_line_type == 'thf':
                                    table_headers = ['序号', '批号', 'Lot no.', '上限规格(kg)', '下限规格(kg)', '总生产桶数', '磅秤平均(kg)', '静电值平均', '重量不良数', '重量不良率', '重量标准差']
                                else:
                                    table_headers = ['序号', '批号', '品级', 'Lot no.', '上限规格(kg)', '下限规格(kg)', '总生产包数', '重量不良包数', '重量不良率', '平均每包重量', '重量标准差']

                                batch_rows = []
                                sorted_batches = sorted(line_df[batch_col].dropna().unique())
                                for idx, batch_id in enumerate(sorted_batches, start=1):
                                    batch_df = line_df[line_df[batch_col] == batch_id]
                                    batch_stats = self._calculate_daily_statistics(batch_df)
                                    lot_no = batch_df[lot_col].iloc[0] if lot_col and lot_col in batch_df.columns and len(batch_df) > 0 else ''

                                    if batch_line_type == 'pbp':
                                        spec_col = None
                                        for col in ['规格号', 'ggh_cn', 'ggh']:
                                            if col in batch_df.columns:
                                                spec_col = col
                                                break
                                        spec_no = batch_df[spec_col].iloc[0] if spec_col and len(batch_df) > 0 else ''
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(lot_no) if lot_no else '', str(spec_no) if spec_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats.get("avg_weight_a", 0):.2f}' if pd.notna(batch_stats.get("avg_weight_a")) else 'N/A',
                                            f'{batch_stats.get("avg_weight_b", 0):.2f}' if pd.notna(batch_stats.get("avg_weight_b")) else 'N/A',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])
                                    elif batch_line_type == 'thf':
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(lot_no) if lot_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats.get("avg_static_value", 0):.2f}' if pd.notna(batch_stats.get("avg_static_value")) else 'N/A',
                                            f'{batch_stats["defect_count"]}',
                                            f'{batch_stats["defect_rate"]:.2f}%',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])
                                    else:
                                        grade = batch_df[grade_col].iloc[0] if grade_col and grade_col in batch_df.columns and len(batch_df) > 0 else ''
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(grade) if grade else '',
                                            str(lot_no) if lot_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats["defect_count"]}',
                                            f'{batch_stats["defect_rate"]:.2f}%',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])

                                elements.append(build_data_table(table_headers, batch_rows))

                            # 如果不是最后一个产线，添加分页
                            if line_idx < len(unique_lines) - 1:
                                elements.append(PageBreak())
                    else:
                        # 单个产线或无产线列：直接显示批次统计
                        if stats["batches"]:
                            line_name = df['产线'].iloc[0] if '产线' in df.columns and len(df) > 0 else None
                            if line_name:
                                display_line_name = self._convert_line_name(line_name)
                                elements.append(Paragraph(f"产线 {display_line_name} - 各批次生产统计", heading1_style))
                            else:
                                elements.append(Paragraph("各批次生产统计", heading1_style))

                            single_line_type = self._get_line_type(df)
                            batch_col = self._find_batch_column(df)
                            grade_col = None
                            for col in ['品级', 'grade', '等级', 'pj']:
                                if col in df.columns:
                                    grade_col = col
                                    break
                            lot_col = None
                            for col in ['Lot no.', 'LOT NO.', 'lot_no', 'lot']:
                                if col in df.columns:
                                    lot_col = col
                                    break

                            if batch_col and batch_col in df.columns:
                                if single_line_type == 'pbp':
                                    table_headers = ['序号', '批号', 'Lot no.', '规格号', '上限规格(kg)', '下限规格(kg)', '总生产包数', 'A称平均(kg)', 'B称平均(kg)', '合计平均(kg)', '重量标准差']
                                elif single_line_type == 'thf':
                                    table_headers = ['序号', '批号', 'Lot no.', '上限规格(kg)', '下限规格(kg)', '总生产桶数', '磅秤平均(kg)', '静电值平均', '重量不良数', '重量不良率', '重量标准差']
                                else:
                                    table_headers = ['序号', '批号', '品级', 'Lot no.', '上限规格(kg)', '下限规格(kg)', '总生产包数', '重量不良包数', '重量不良率', '平均每包重量', '重量标准差']

                                batch_rows = []
                                sorted_batches = sorted(df[batch_col].dropna().unique())
                                for idx, batch_id in enumerate(sorted_batches, start=1):
                                    batch_df = df[df[batch_col] == batch_id]
                                    batch_stats = self._calculate_daily_statistics(batch_df)
                                    lot_no = batch_df[lot_col].iloc[0] if lot_col and lot_col in batch_df.columns and len(batch_df) > 0 else ''

                                    if single_line_type == 'pbp':
                                        spec_col = None
                                        for col in ['规格号', 'ggh_cn', 'ggh']:
                                            if col in batch_df.columns:
                                                spec_col = col
                                                break
                                        spec_no = batch_df[spec_col].iloc[0] if spec_col and len(batch_df) > 0 else ''
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(lot_no) if lot_no else '', str(spec_no) if spec_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats.get("avg_weight_a", 0):.2f}' if pd.notna(batch_stats.get("avg_weight_a")) else 'N/A',
                                            f'{batch_stats.get("avg_weight_b", 0):.2f}' if pd.notna(batch_stats.get("avg_weight_b")) else 'N/A',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])
                                    elif single_line_type == 'thf':
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(lot_no) if lot_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats.get("avg_static_value", 0):.2f}' if pd.notna(batch_stats.get("avg_static_value")) else 'N/A',
                                            f'{batch_stats["defect_count"]}',
                                            f'{batch_stats["defect_rate"]:.2f}%',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])
                                    else:
                                        grade = batch_df[grade_col].iloc[0] if grade_col and grade_col in batch_df.columns and len(batch_df) > 0 else ''
                                        batch_rows.append([
                                            str(idx), str(batch_id),
                                            str(grade) if grade else '',
                                            str(lot_no) if lot_no else '',
                                            f'{batch_stats["max_weight"]:.2f}' if pd.notna(batch_stats["max_weight"]) else 'N/A',
                                            f'{batch_stats["min_weight"]:.2f}' if pd.notna(batch_stats["min_weight"]) else 'N/A',
                                            f'{batch_stats["total_packages"]}',
                                            f'{batch_stats["defect_count"]}',
                                            f'{batch_stats["defect_rate"]:.2f}%',
                                            f'{batch_stats["avg_weight"]:.2f}' if pd.notna(batch_stats["avg_weight"]) else 'N/A',
                                            f'{batch_stats["weight_std"]:.4f}' if pd.notna(batch_stats["weight_std"]) else 'N/A'
                                        ])

                                elements.append(build_data_table(table_headers, batch_rows))

                    # 日报表不添加PageBreak，直接结束

                # 添加每日统计表（如果是年报）
                if daily_stats is not None and not daily_stats.empty:
                    # 判断是年报（显示每月数据）
                    is_yearly_report = 'year_month' in daily_stats.columns

                    if is_yearly_report:
                        elements.append(Paragraph("每月统计汇总（月报平均值）", heading2_style))
                        yearly_headers = ['月份', '平均总包数', '平均上限(KG)', '平均下限(KG)', '平均不良数', '平均不良率(%)', '平均重量(KG)', '平均重量标准差']
                        yearly_rows = []

                        for _, row in daily_stats.iterrows():
                            yearly_rows.append([
                                str(row.get('year_month', '')),
                                f"{row.get('avg_total_packages', 0):.1f}",
                                f"{row.get('avg_max_weight', 0):.2f}" if pd.notna(row.get('avg_max_weight')) else 'N/A',
                                f"{row.get('avg_min_weight', 0):.2f}" if pd.notna(row.get('avg_min_weight')) else 'N/A',
                                f"{row.get('avg_defect_count', 0):.1f}",
                                f"{row.get('avg_defect_rate', 0):.2f}",
                                f"{row.get('avg_weight', 0):.2f}" if pd.notna(row.get('avg_weight')) else 'N/A',
                                f"{row.get('avg_weight_std', 0):.4f}" if pd.notna(row.get('avg_weight_std')) else 'N/A'
                            ])

                        elements.append(build_data_table(yearly_headers, yearly_rows))
                        elements.append(Spacer(1, 0.2*inch))

                        # 第三级：对于年报，显示每月的每日生产总结和各产线生产总结
                        if subdir == 'yearly' and not df.empty and 'ts' in df.columns:
                            # 确保ts列是datetime类型
                            if not pd.api.types.is_datetime64_any_dtype(df['ts']):
                                try:
                                    df['ts'] = pd.to_datetime(df['ts'])
                                except:
                                    logger.warning("无法转换时间戳列")

                            # 提取年月
                            df['year_month'] = df['ts'].dt.to_period('M')

                            # 按月份分组显示
                            for month_idx, month in enumerate(sorted(df['year_month'].unique())):
                                month_df = df[df['year_month'] == month]

                                # 添加月份标题
                                month_str = str(month)
                                elements.append(Paragraph(f"{month_str} 每日生产总结", heading1_style))

                                # 提取日期
                                month_df_copy = month_df.copy()
                                month_df_copy['date'] = month_df_copy['ts'].dt.date

                                # 创建每日统计表格
                                daily_table_headers = ['日期', '总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
                                month_daily_rows = []

                                for date in sorted(month_df_copy['date'].unique()):
                                    day_df = month_df_copy[month_df_copy['date'] == date]
                                    day_stats = self._calculate_daily_statistics(day_df)
                                    month_daily_rows.append([
                                        date.strftime('%Y-%m-%d'),
                                        f'{day_stats["total_packages"]}',
                                        f'{day_stats["max_weight"]:.2f}' if pd.notna(day_stats["max_weight"]) else 'N/A',
                                        f'{day_stats["min_weight"]:.2f}' if pd.notna(day_stats["min_weight"]) else 'N/A',
                                        f'{day_stats["defect_count"]}',
                                        f'{day_stats["defect_rate"]:.2f}',
                                        f'{day_stats["avg_weight"]:.2f}' if pd.notna(day_stats["avg_weight"]) else 'N/A',
                                        f'{day_stats["weight_std"]:.4f}' if pd.notna(day_stats["weight_std"]) else 'N/A'
                                    ])

                                elements.append(build_data_table(daily_table_headers, month_daily_rows))
                                elements.append(Spacer(1, 0.15*inch))

                                # 如果不是最后一个月，添加分页
                                if month_idx < len(df['year_month'].unique()) - 1:
                                    elements.append(PageBreak())

                elements.append(PageBreak())

            # 按产线分页显示数据明细（基于配置）
            # 日报表、周报表、月报表、年报表不显示原始数据明细，只显示统计信息
            if subdir not in ['daily', 'weekly', 'monthly', 'yearly'] and '产线' in df.columns:
                # 构建反向映射：友好名称 -> sub_table
                reverse_line_map = {}
                try:
                    # 使用脚本所在目录作为基础路径
                    script_dir = get_app_dir()
                    modbus_config_path = script_dir / 'modbus_config.json'
                    with open(modbus_config_path, 'r', encoding='utf-8') as f:
                        modbus_config = json.load(f)
                        for device in modbus_config.get('devices', []):
                            ip = device.get('ip', '').replace('.', '_')
                            port = device.get('port', '')
                            sub_table = f"d_{ip}_{port}"
                            device_name = device.get('device_name', sub_table)
                            reverse_line_map[device_name] = sub_table
                except Exception as e:
                    logger.warning(f"无法加载modbus_config.json构建反向映射: {e}")
                
                # 如果有line_mapping，也添加到反向映射
                if self.config and "line_mapping" in self.config:
                    for friendly_name, sub_table in self.config["line_mapping"].items():
                        reverse_line_map[friendly_name] = sub_table
                
                for line in df['产线'].unique():
                    line_df = df[df['产线'] == line]
                    
                    # 获取该产线的sub_table（用于查找配置）
                    sub_table_key = reverse_line_map.get(line, line)
                    
                    # 获取该产线的配置（PDF格式）
                    report_config = self._get_report_config_for_format(sub_table_key, "pdf")
                    
                    # 获取页面配置
                    pages = []
                    if report_config and isinstance(report_config.get('pages'), list):
                        pages = report_config['pages']
                    elif report_config:
                        # 向后兼容单页配置，包含column_names
                        pages = [{
                            'name': '第1页',
                            'columns': report_config.get('columns', []),
                            'calculations': report_config.get('calculations', []),
                            'formats': report_config.get('formats', []),
                            'column_names': report_config.get('column_names', [])
                        }]
                    
                    if not pages:
                        # 没有配置，使用所有列
                        logger.warning(f"产线 {line} (sub_table={sub_table_key}) 未配置 PDF 报表内容，使用全部列 (共{len(line_df.columns)}列)")
                        pages = [{'name': '第1页', 'columns': list(line_df.columns), 'calculations': [], 'formats': [], 'column_names': []}]
                    else:
                        logger.info(f"产线 {line} (sub_table={sub_table_key}) 已配置 {len(pages)} 页 PDF 报表内容")
                    
                    # 为每一页生成表格
                    for page_idx, page in enumerate(pages):
                        page_name = page.get('name', f'第{page_idx+1}页')
                        selected_cols = page.get('columns', [])
                        
                        # 为当前页构建字段名到显示名的映射（合并所有可能的来源）
                        field_to_display_map = {}
                        
                        # 1. 先从顶层配置收集映射
                        if report_config:
                            top_column_names = report_config.get('column_names', [])
                            if top_column_names:
                                for item in top_column_names:
                                    if isinstance(item, dict):
                                        field = item.get('field')
                                        display = item.get('display')
                                        if field and display:
                                            field_to_display_map[field] = display
                        
                        # 2. 从所有页面的column_names收集映射（可能不同页有不同的映射）
                        for p in pages:
                            p_column_names = p.get('column_names', [])
                            if p_column_names:
                                for item in p_column_names:
                                    if isinstance(item, dict):
                                        field = item.get('field')
                                        display = item.get('display')
                                        if field and display:
                                            field_to_display_map[field] = display
                        
                        # 3. 当前页的column_names优先级最高，覆盖之前的映射
                        page_column_names = page.get('column_names', [])
                        if page_column_names:
                            for item in page_column_names:
                                if isinstance(item, dict):
                                    field = item.get('field')
                                    display = item.get('display')
                                    if field and display:
                                        field_to_display_map[field] = display
                        
                        # 4. 从modbus_config.json的custom_name获取缺失列的显示名（后备来源）
                        try:
                            cfg = load_config()
                            # 通过sub_table_key找到对应的表配置
                            target_table_cfg = None
                            for table in cfg.tables:
                                if table.sub_table == sub_table_key:
                                    target_table_cfg = table
                                    break
                            
                            if target_table_cfg:
                                for col in target_table_cfg.columns:
                                    col_name = col.get("name", "")
                                    if col_name and col_name not in field_to_display_map:
                                        custom_name = col.get("custom_name", "").strip()
                                        if custom_name:
                                            field_to_display_map[col_name] = custom_name
                        except Exception as e:
                            logger.warning(f"从modbus_config加载custom_name失败: {e}")
                        
                        logger.info(f"产线 {line} {page_name} 构建了 {len(field_to_display_map)} 个字段映射")
                        if field_to_display_map:
                            sample_mappings = list(field_to_display_map.items())[:5]
                            logger.info(f"  映射示例: {sample_mappings}")

                        # 将配置中的字段名转换为DataFrame中实际的列名
                        # 确保产线列始终显示
                        if '产线' not in selected_cols:
                            actual_cols = ['产线'] + selected_cols
                        else:
                            actual_cols = list(selected_cols)  # 创建副本以便修改

                        logger.info(f"配置的列 (selected_cols): {selected_cols}")
                        logger.info(f"添加产线后的列 (actual_cols): {actual_cols}")
                        logger.info(f"DataFrame 实际列: {list(line_df.columns)}")
                        logger.info(f"字段到显示名的映射: {field_to_display_map}")

                        # 处理列名：优先使用DataFrame中存在的列名
                        validated_cols = []
                        for col in actual_cols:
                            # 检查原始字段名是否在DataFrame中
                            if col in line_df.columns:
                                validated_cols.append(col)
                                logger.debug(f"  ✓ 保留字段 {col} (在DataFrame中)")
                            else:
                                # 尝试使用映射后的显示名
                                display_col = field_to_display_map.get(col, col)
                                logger.debug(f"  ? 字段 {col} 不在DataFrame中，尝试显示名: {display_col}")
                                if display_col in line_df.columns:
                                    validated_cols.append(display_col)
                                    logger.debug(f"  ✓ 字段 {col} -> {display_col} (使用显示名)")
                                else:
                                    # 如果列名本身就是一个显示名（来自配置），检查是否存在
                                    # 例如：配置中的 column_names 可能直接使用了显示名
                                    if col in [v for k, v in field_to_display_map.items()]:
                                        validated_cols.append(col)
                                        logger.debug(f"  ✓ 显示名 {col} (已在DataFrame中)")
                                    else:
                                        logger.warning(f"  ✗ 字段 {col} 未找到对应的DataFrame列（映射为 {display_col}）")

                        actual_cols = validated_cols

                        # 添加计算列
                        for calc in page.get('calculations', []):
                            calc_col = calc.get('new_column')
                            if calc_col:
                                actual_cols.append(calc_col)

                        # 检查是否还有缺失的列（不包括计算列，因为计算列是动态生成的）
                        missing_cols = []
                        for col in actual_cols:
                            # 跳过计算列和产线列的检查（它们动态生成或已验证）
                            if col == '产线' or col in [c.get('new_column') for c in page.get('calculations', [])]:
                                continue
                            # 检查是否在DataFrame中（包括原始字段名和显示名）
                            if col not in line_df.columns:
                                missing_cols.append(col)

                        if missing_cols:
                            logger.warning(f"产线 {line} {page_name} 配置的列不存在于数据中: {missing_cols}")
                            logger.info(f"DataFrame可用列: {list(line_df.columns)}")

                        if not actual_cols or len(actual_cols) <= 1:  # 至少要有产线列和一个数据列
                            logger.warning(f"产线 {line} {page_name} 没有可显示的列")
                            continue
                        
                        # 为这些列创建显示名映射
                        col_display_names = []
                        for col in actual_cols:
                            display_name = field_to_display_map.get(col, col)
                            col_display_names.append(display_name)
                        
                        logger.info(f"产线 {line} {page_name} 显示 {len(actual_cols)} 列: {actual_cols[:5]}...")
                        logger.info(f"显示名映射: {list(zip(actual_cols, col_display_names))}")

                        # 按配置限制单页行数（默认不限制）
                        page_df = line_df[actual_cols].copy()

                        # 重命名列为显示名
                        rename_map = {col: display for col, display in zip(actual_cols, col_display_names)}
                        logger.debug(f"重命名映射: {rename_map}")
                        page_df = page_df.rename(columns=rename_map)
                        logger.info(f"重命名后的列: {list(page_df.columns)}")

                        # 应用字段小数位配置格式化浮点数
                        field_decimals = self._get_field_decimals(sub_table_key)
                        if field_decimals:
                            page_df = self._format_df_floats(page_df, field_decimals)
                            logger.info(f"产线 {line} 已应用字段小数位配置: {field_decimals}")

                        if pdf_page_row_limit:
                            page_df = page_df.head(pdf_page_row_limit)
                        else:
                            logger.debug(f"PDF页面不限制行数，当前行数: {len(page_df)}")

                        # 获取该产线的阈值规则（用于PDF标记）
                        threshold_rules = self._get_threshold_rules(line)
                        
                        # 检查是否存在批号列，按批号分组生成多个表格
                        batch_col = None
                        for col in ['批号', 'batch_id', 'batch']:
                            if col in page_df.columns:
                                batch_col = col
                                break
                        
                        if batch_col and not page_df[batch_col].isna().all():
                            # 按批号分组，每个批号一个表格
                            for batch_value in page_df[batch_col].unique():
                                if pd.isna(batch_value):
                                    continue
                                    
                                batch_df = page_df[page_df[batch_col] == batch_value]
                                
                                # 保留批号列在显示列中，与CSV保持一致
                                batch_display_cols = [c for c in batch_df.columns]
                                batch_df_display = batch_df[batch_display_cols]
                                
                                detail_title = f"数据明细 - {line} - {page_name} - 批号: {batch_value}"
                                
                                # 构建数据表格（应用阈值标记）
                                detail_data = [list(batch_df_display.columns)]
                                for _, row in batch_df_display.iterrows():
                                    row_data = []
                                    for col_name, val in row.items():
                                        val_str = str(val) if val is not None else ''
                                        # 检查是否需要添加阈值标记
                                        if val_str and threshold_rules:
                                            for rule in threshold_rules:
                                                if rule.get('column') == col_name:
                                                    level = self._check_threshold_level(val, rule)
                                                    if level == 'critical':
                                                        val_str = f"{val_str} [!!]"
                                                    elif level == 'warning':
                                                        val_str = f"{val_str} [!]"
                                                    break
                                        row_data.append(val_str)
                                    detail_data.append(row_data)
                                
                                # 设置合适的列宽
                                num_cols = len(batch_display_cols)
                                if num_cols <= 5:
                                    col_widths = [1.2*inch] * num_cols
                                elif num_cols <= 10:
                                    col_widths = [0.8*inch] * num_cols
                                elif num_cols <= 15:
                                    col_widths = [0.6*inch] * num_cols
                                else:
                                    col_widths = [0.5*inch] * num_cols
                                
                                col_widths = fit_col_widths(col_widths)
                                detail_table = Table(detail_data, colWidths=col_widths)
                                
                                # 基础表格样式（现代轻色表头）
                                table_style = [
                                    ('BACKGROUND', (0, 0), (-1, 0), COLOR_HEADER_BG),
                                    ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_HEADER_TEXT),
                                    ('LINEBELOW', (0, 0), (-1, 0), 1.5, COLOR_BORDER),
                                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                    ('FONTNAME', (0, 0), (-1, -1), font_name),
                                    ('FONTSIZE', (0, 0), (-1, 0), 8),
                                    ('FONTSIZE', (0, 1), (-1, -1), 6),
                                    ('TOPPADDING', (0, 0), (-1, 0), 8),
                                    ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                                    ('TOPPADDING', (0, 1), (-1, -1), 5),
                                    ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
                                    ('LINEBELOW', (0, 1), (-1, -2), 0.5, COLOR_GRID),
                                    ('LINEBELOW', (0, -1), (-1, -1), 0.5, COLOR_BORDER),
                                    ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COLOR_ROW_ALT]),
                                ]
                                
                                # 应用条件格式（PDF）- 使用显示后的数据框
                                table_style.extend(self._get_pdf_format_styles(batch_df_display, page))
                                
                                detail_table.setStyle(TableStyle(table_style))
                                
                                elements.append(Paragraph(detail_title, heading2_style))
                                elements.append(Spacer(1, 0.05*inch))
                                elements.append(detail_table)
                                elements.append(Spacer(1, 0.15*inch))
                        else:
                            # 没有批号列，生成单个表格
                            detail_title = f"数据明细 - {line} - {page_name} (显示前{len(page_df)}行)"
                            
                            # 构建数据表格（应用阈值标记）
                            detail_data = [list(page_df.columns)]
                            for _, row in page_df.iterrows():
                                row_data = []
                                for col_name, val in row.items():
                                    val_str = str(val) if val is not None else ''
                                    # 检查是否需要添加阈值标记
                                    if val_str and threshold_rules:
                                        for rule in threshold_rules:
                                            if rule.get('column') == col_name:
                                                level = self._check_threshold_level(val, rule)
                                                if level == 'critical':
                                                    val_str = f"{val_str} [!!]"
                                                elif level == 'warning':
                                                    val_str = f"{val_str} [!]"
                                                break
                                    row_data.append(val_str)
                                detail_data.append(row_data)
                            
                            # 设置合适的列宽
                            num_cols = len(page_df.columns)
                            if num_cols <= 5:
                                col_widths = [1.2*inch] * num_cols
                            elif num_cols <= 10:
                                col_widths = [0.8*inch] * num_cols
                            elif num_cols <= 15:
                                col_widths = [0.6*inch] * num_cols
                            else:
                                col_widths = [0.5*inch] * num_cols
                            
                            col_widths = fit_col_widths(col_widths)
                            detail_table = Table(detail_data, colWidths=col_widths)
                            
                            # 基础表格样式（现代轻色表头）
                            table_style = [
                                ('BACKGROUND', (0, 0), (-1, 0), COLOR_HEADER_BG),
                                ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_HEADER_TEXT),
                                ('LINEBELOW', (0, 0), (-1, 0), 1.5, COLOR_BORDER),
                                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                                ('FONTNAME', (0, 0), (-1, -1), font_name),
                                ('FONTSIZE', (0, 0), (-1, 0), 8),
                                ('FONTSIZE', (0, 1), (-1, -1), 6),
                                ('TOPPADDING', (0, 0), (-1, 0), 8),
                                ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                                ('TOPPADDING', (0, 1), (-1, -1), 5),
                                ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
                                ('LINEBELOW', (0, 1), (-1, -2), 0.5, COLOR_GRID),
                                ('LINEBELOW', (0, -1), (-1, -1), 0.5, COLOR_BORDER),
                                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COLOR_ROW_ALT]),
                            ]
                            
                            # 应用条件格式（PDF）
                            table_style.extend(self._get_pdf_format_styles(page_df, page))
                            
                            detail_table.setStyle(TableStyle(table_style))
                            
                            elements.append(Paragraph(detail_title, heading2_style))
                            elements.append(Spacer(1, 0.05*inch))
                            elements.append(detail_table)
                            elements.append(PageBreak())
                
                logger.info(f"PDF已生成 {len(df['产线'].unique())} 条产线的数据，共{len(df)}行")
            else:
                # 如果没有产线列，显示所有数据和所有列（日报表、周报表、月报表、年报表除外）
                if subdir in ['daily', 'weekly', 'monthly', 'yearly']:
                    # 日报表、周报表、月报表、年报表不显示原始数据
                    logger.info(f"{subdir}报表跳过原始数据显示")
                else:
                    detail_df_limited = df
                    logger.info(f"PDF显示所有数据，共{len(df)}行")

                    # 获取阈值规则（没有产线时使用空规则）
                    threshold_rules = []

                    # 构建数据明细表格（应用阈值标记）
                    detail_data = [list(detail_df_limited.columns)]
                    for _, row in detail_df_limited.iterrows():
                        row_data = []
                        for col_name, val in row.items():
                            val_str = str(val) if val is not None else ''
                            # 检查是否需要添加阈值标记
                            if val_str and threshold_rules:
                                for rule in threshold_rules:
                                    if rule.get('column') == col_name:
                                        level = self._check_threshold_level(val, rule)
                                        if level == 'critical':
                                            val_str = f"{val_str} [!!]"
                                        elif level == 'warning':
                                            val_str = f"{val_str} [!]"
                                        break
                            row_data.append(val_str)
                        detail_data.append(row_data)

                    col_count = len(detail_df_limited.columns)
                    fallback_widths = fit_col_widths([available_width / col_count] * col_count) if col_count else None
                    detail_table = Table(detail_data, colWidths=fallback_widths)
                    detail_table.setStyle(TableStyle([
                        ('BACKGROUND', (0, 0), (-1, 0), COLOR_HEADER_BG),
                        ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_HEADER_TEXT),
                        ('LINEBELOW', (0, 0), (-1, 0), 1.5, COLOR_BORDER),
                        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                        ('FONTNAME', (0, 0), (-1, -1), font_name),
                        ('FONTSIZE', (0, 0), (-1, 0), 9),
                        ('FONTSIZE', (0, 1), (-1, -1), 7),
                        ('TOPPADDING', (0, 0), (-1, 0), 8),
                        ('BOTTOMPADDING', (0, 0), (-1, 0), 8),
                        ('TOPPADDING', (0, 1), (-1, -1), 5),
                        ('BOTTOMPADDING', (0, 1), (-1, -1), 5),
                        ('LINEBELOW', (0, 1), (-1, -2), 0.5, COLOR_GRID),
                        ('LINEBELOW', (0, -1), (-1, -1), 0.5, COLOR_BORDER),
                        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, COLOR_ROW_ALT]),
                    ]))

                    elements.append(Paragraph("数据明细", heading2_style))
                    elements.append(Spacer(1, 0.1*inch))
                    elements.append(detail_table)
            
            # 生成PDF
            doc.build(elements)
            logger.info(f"PDF报表已生成: {filepath}")

            # 复制文件到所有配置的输出目录（用于冗余备份）
            self._copy_file_to_all_dirs(filepath, subdir)

        except Exception as e:
            logger.error(f"保存PDF报表失败 {filename}: {e}", exc_info=True)
    
    def _save_report_csv_zip(self, base_filename: str, subdir: str):
        """保存报表为CSV ZIP压缩包格式（调用现有的CSV导出功能）

        Args:
            base_filename: 文件名基础部分（不含扩展名）
            subdir: 子目录 (daily, weekly, monthly, yearly)
        """
        try:
            # 延迟导入以避免循环依赖
            from api.reports import export_csv_streaming, ReportExportRequest
            import asyncio
            from concurrent.futures import ThreadPoolExecutor
            
            # 根据subdir确定时间范围
            today = datetime.now().date()
            
            if subdir == 'daily':
                # 从文件名解析日期，如 "日报表_20260118"
                try:
                    date_str = base_filename.split('_')[-1]
                    report_date = datetime.strptime(date_str, '%Y%m%d').date()
                except:
                    report_date = today
                start_time = datetime.combine(report_date, datetime.min.time()).isoformat()
                end_time = datetime.combine(report_date + timedelta(days=1), datetime.min.time()).isoformat()
                
            elif subdir == 'weekly':
                # 从文件名解析日期范围
                try:
                    parts = base_filename.split('_')
                    # 假设格式如 "周报表_20260101_20260107"
                    start_date_str = parts[-2]
                    # end_date_str = parts[-1]
                    report_date = datetime.strptime(start_date_str, '%Y%m%d').date()
                except:
                    report_date = today - timedelta(days=today.weekday())
                week_start = report_date
                week_end = week_start + timedelta(days=7)
                start_time = datetime.combine(week_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(week_end, datetime.min.time()).isoformat()
                
            elif subdir == 'monthly':
                # 从文件名解析月份，如 "月报表_202601"
                try:
                    month_str = base_filename.split('_')[-1]
                    report_date = datetime.strptime(month_str, '%Y%m').date()
                except:
                    report_date = today.replace(day=1)
                month_start = report_date
                if month_start.month == 12:
                    month_end = month_start.replace(year=month_start.year + 1, month=1)
                else:
                    month_end = month_start.replace(month=month_start.month + 1)
                start_time = datetime.combine(month_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(month_end, datetime.min.time()).isoformat()
                
            elif subdir == 'yearly':
                # 从文件名解析年份，如 "年报表_2026"
                try:
                    year_str = base_filename.split('_')[-1]
                    report_date = datetime.strptime(year_str, '%Y').date()
                except:
                    report_date = today.replace(month=1, day=1)
                year_start = report_date
                year_end = year_start.replace(year=year_start.year + 1)
                start_time = datetime.combine(year_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(year_end, datetime.min.time()).isoformat()
            else:
                logger.warning(f"未知的报表类型: {subdir}")
                return
            
            # 获取配置的产线
            sub_tables = self._get_configured_lines()
            if not sub_tables:
                logger.warning("未找到任何生产线配置，跳过CSV导出")
                return
            
            # 创建请求对象
            request = ReportExportRequest(
                sub_tables=sub_tables,
                start_time=start_time,
                end_time=end_time,
                format="csv"
            )
            
            # 在新线程中执行异步导出函数，避免冲突
            def run_async_export():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    return loop.run_until_complete(export_csv_streaming(request))
                finally:
                    loop.close()
            
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(run_async_export)
                response = future.result()
            
            # 保存ZIP文件
            output_dir = self.report_dir / subdir
            output_dir.mkdir(parents=True, exist_ok=True)
            
            zip_filename = f"{base_filename}.zip"
            filepath = output_dir / zip_filename
            
            # 从Response中获取内容并保存
            with open(filepath, 'wb') as f:
                f.write(response.body)
            
            logger.info(f"CSV ZIP报表已保存: {filepath}")
            
            # 复制到配置的其他目录
            self._copy_file_to_all_dirs(filepath, subdir)
            
        except Exception as e:
            logger.error(f"保存CSV ZIP报表失败: {e}", exc_info=True)

    def _save_report(self, df: pd.DataFrame, base_filename: str, subdir: str, title: str = "生产统计报表", daily_stats: pd.DataFrame = None):
        """保存报表为PDF和CSV格式（根据配置）

        Args:
            df: 生产数据DataFrame
            base_filename: 文件名
            subdir: 子目录
            title: 报表标题
            daily_stats: 每日统计数据（可选，用于月报和年报）
        """
        # 获取格式配置
        enable_pdf = True
        enable_csv = True
        if self.config and "basic" in self.config:
            enable_pdf = self.config["basic"].get("enable_pdf", True)
            enable_csv = self.config["basic"].get("enable_csv", True)

        # 保存PDF
        if enable_pdf:
            pdf_filename = base_filename.replace('.xlsx', '') + '.pdf'
            self._save_report_pdf(df, pdf_filename, subdir, title, daily_stats=daily_stats)

        # 保存CSV
        if enable_csv:
            # 恢复为ZIP压缩包格式（每个产线独立CSV）
            self._save_report_csv_zip(base_filename, subdir)
            # 之前的单文件合并导出
            # csv_filename = base_filename.replace('.xlsx', '') + '.csv'
            # self._save_report_csv(df, csv_filename, subdir, title, daily_stats=daily_stats)

    def _save_report_csv(self, df: pd.DataFrame, filename: str, subdir: str, title: str = "生产统计报表", daily_stats: pd.DataFrame = None):
        """保存报表为CSV格式

        Args:
            df: 生产数据DataFrame
            filename: 文件名
            subdir: 子目录
            title: 报表标题
            daily_stats: 每日统计数据（可选，用于月报和年报）
        """
        if df.empty:
            logger.warning(f"报表数据为空，跳过生成CSV: {filename}")
            return

        filepath = self.report_dir / subdir / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)

        try:
            # 创建数据副本，避免修改原始数据
            csv_df = df.copy()
            
            # 获取字段到显示名的映射（与PDF预览使用相同的映射）
            field_to_display_map = {}
            
            # 获取所有产线
            lines = csv_df['产线'].unique() if '产线' in csv_df.columns else []
            
            # 构建反向映射（产线显示名到sub_table的映射）
            reverse_line_map = {}
            try:
                cfg = load_config()
                # 从tables中获取custom_name映射
                for table in cfg.tables:
                    if hasattr(table, 'custom_name') and table.custom_name:
                        reverse_line_map[table.custom_name] = table.sub_table
                    reverse_line_map[table.sub_table] = table.sub_table
                # 从merged_tables中获取映射
                if hasattr(cfg, 'merged_tables') and cfg.merged_tables:
                    for table in cfg.merged_tables:
                        reverse_line_map[table.name] = table.name
                # 从line_to_sub_table_mapping中获取映射
                if hasattr(cfg, 'line_to_sub_table_mapping') and cfg.line_to_sub_table_mapping:
                    for display_name, sub_table_name in cfg.line_to_sub_table_mapping.items():
                        reverse_line_map[display_name] = sub_table_name
            except Exception as e:
                logger.warning(f"构建产线映射失败: {e}")
            
            # 为每个产线获取报表配置并构建字段映射
            for line in lines:
                line_df = csv_df[csv_df['产线'] == line]
                
                # 获取该产线的sub_table（用于查找配置）
                sub_table_key = reverse_line_map.get(line, line)
                
                # 获取该产线的配置（PDF格式，包含column_names）
                report_config = self._get_report_config_for_format(sub_table_key, "pdf")
                
                # 从配置中获取字段映射
                if report_config:
                    # 1. 顶层column_names
                    top_column_names = report_config.get('column_names', [])
                    if top_column_names:
                        for item in top_column_names:
                            if isinstance(item, dict):
                                field = item.get('field')
                                display = item.get('display')
                                if field and display:
                                    field_to_display_map[field] = display
                    
                    # 2. 页面级column_names
                    pages = report_config.get('pages', [])
                    if pages:
                        for page in pages:
                            page_column_names = page.get('column_names', [])
                            if page_column_names:
                                for item in page_column_names:
                                    if isinstance(item, dict):
                                        field = item.get('field')
                                        display = item.get('display')
                                        if field and display:
                                            field_to_display_map[field] = display
            
            # 从modbus_config中获取custom_name（后备来源）
            try:
                cfg = load_config()
                for table in cfg.tables:
                    for col in table.columns:
                        col_name = col.get("name", "")
                        if col_name and col_name not in field_to_display_map:
                            custom_name = col.get("custom_name", "").strip()
                            if custom_name:
                                field_to_display_map[col_name] = custom_name
            except Exception as e:
                logger.warning(f"从modbus_config加载custom_name失败: {e}")
            
            # 应用字段映射到DataFrame的列名
            if field_to_display_map:
                # 创建列名映射
                rename_map = {}
                for col in csv_df.columns:
                    if col in field_to_display_map:
                        rename_map[col] = field_to_display_map[col]
                
                # 重命名列
                if rename_map:
                    csv_df = csv_df.rename(columns=rename_map)
                    logger.info(f"CSV列名映射应用成功: {rename_map}")
            
            # 保存为CSV，使用UTF-8 BOM编码以确保Excel正确打开
            csv_df.to_csv(filepath, index=False, encoding='utf-8-sig')
            logger.info(f"CSV报表已保存: {filepath}")
            logger.debug(f"CSV最终列名: {list(csv_df.columns)}")
            
            # 复制文件到所有配置的输出目录（用于冗余备份）
            self._copy_file_to_all_dirs(filepath, subdir)
            
        except Exception as e:
            logger.error(f"保存CSV报表失败: {filepath}, 错误: {e}")
            raise
    
    def generate_daily_report(self, sub_tables=None, report_date=None, output_dirs_override=None):
        """生成日报表

        Args:
            sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
            report_date: 报表日期（可选，不指定则使用今日）
            output_dirs_override: 输出目录覆盖列表（可选）
        """
        try:
            self.reload_config(rebuild_jobs=False)
            self._output_dirs_override = output_dirs_override

            # 使用指定日期或今日
            if report_date is None:
                report_date = datetime.now().date()

            start_time = datetime.combine(report_date, datetime.min.time()).isoformat()
            end_time = datetime.combine(report_date + timedelta(days=1), datetime.min.time()).isoformat()

            logger.info(f"开始生成日报表: {report_date}, 时间范围: {start_time} 至 {end_time}")

            # 如果未指定产线，从配置文件获取
            if sub_tables is None:
                sub_tables = self._get_configured_lines()

            if not sub_tables:
                logger.warning("未找到任何生产线配置")
                raise ValueError("未找到任何生产线配置，请检查配置文件")

            logger.info(f"查询产线: {sub_tables}")

            df = self._query_production_data(sub_tables, start_time, end_time)

            if df.empty:
                logger.warning(f"指定时间范围内无数据: {start_time} 至 {end_time}")
                raise ValueError(f"指定时间范围内无数据，请检查数据库中是否有数据")

            logger.info(f"查询到 {len(df)} 行数据")

            filename = f"日报表_{report_date.strftime('%Y%m%d')}"
            self._save_report(df, filename, 'daily', f"生产日报表 - {report_date.strftime('%Y年%m月%d日')}")

            # 验证文件是否生成
            pdf_filename = f"{filename}.pdf"
            filepath = self.report_dir / 'daily' / pdf_filename

            if not filepath.exists():
                logger.error(f"PDF文件未生成: {filepath}")
                raise RuntimeError("PDF文件生成失败")

            logger.info(f"日报表生成完成: {filepath}")

        except Exception as e:
            logger.error(f"生成日报表失败: {e}", exc_info=True)
            raise
        finally:
            self._output_dirs_override = None
    
    def generate_weekly_report(self, sub_tables=None, start_date=None, end_date=None, output_dirs_override=None):
        """生成周报表

        Args:
            sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
            start_date: 周开始日期（可选，不指定则使用本周一）
            end_date: 周结束日期（可选，不指定则使用本周日）
            output_dirs_override: 输出目录覆盖列表（可选）
        """
        try:
            self.reload_config(rebuild_jobs=False)
            self._output_dirs_override = output_dirs_override

            # 使用指定日期或本周
            if start_date is None or end_date is None:
                today = datetime.now().date()
                # 计算本周一
                week_start = today - timedelta(days=today.weekday())
                week_end = week_start + timedelta(days=7)
            else:
                week_start = start_date
                week_end = end_date + timedelta(days=1)  # 加1天以包含结束日期当天

            start_time = datetime.combine(week_start, datetime.min.time()).isoformat()
            end_time = datetime.combine(week_end, datetime.min.time()).isoformat()

            logger.info(f"开始生成周报表: {week_start} 至 {week_end - timedelta(days=1)}")

            # 如果未指定产线，从配置文件获取
            if sub_tables is None:
                sub_tables = self._get_configured_lines()

            if not sub_tables:
                logger.warning("未找到任何生产线配置")
                return

            df = self._query_production_data(sub_tables, start_time, end_time)
            filename = f"周报表_{week_start.strftime('%Y%m%d')}_{(week_end - timedelta(days=1)).strftime('%Y%m%d')}"
            # 使用更简洁的标题格式
            title = f"生产周报表<br/>{week_start.strftime('%Y%m%d')}~{(week_end - timedelta(days=1)).strftime('%Y%m%d')}"
            self._save_report(df, filename, 'weekly', title)

            logger.info(f"周报表生成完成: {filename}")

        except Exception as e:
            logger.error(f"生成周报表失败: {e}")
        finally:
            self._output_dirs_override = None
    
    def generate_monthly_report(self, sub_tables=None, report_month=None, output_dirs_override=None):
        """生成月报表（显示当月每日日报平均值）

        Args:
            sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
            report_month: 报表月份（可选，不指定则使用本月）
            output_dirs_override: 输出目录覆盖列表（可选）
        """
        try:
            self.reload_config(rebuild_jobs=False)
            self._output_dirs_override = output_dirs_override

            # 使用指定月份或本月
            if report_month is None:
                today = datetime.now().date()
                month_start = today.replace(day=1)
            else:
                month_start = report_month.replace(day=1)

            # 下月第一天
            if month_start.month == 12:
                month_end = month_start.replace(year=month_start.year + 1, month=1, day=1)
            else:
                month_end = month_start.replace(month=month_start.month + 1, day=1)

            start_time = datetime.combine(month_start, datetime.min.time()).isoformat()
            end_time = datetime.combine(month_end, datetime.min.time()).isoformat()

            logger.info(f"开始生成月报表: {month_start} 至 {month_end}")

            # 如果未指定产线，从配置文件获取
            if sub_tables is None:
                sub_tables = self._get_configured_lines()

            if not sub_tables:
                logger.warning("未找到任何生产线配置")
                return

            df = self._query_production_data(sub_tables, start_time, end_time)

            # 计算每日统计数据
            daily_stats = self._calculate_monthly_statistics(df)

            # 如果有每日统计数据，生成包含日报平均值的月报表
            if daily_stats:
                # 创建月报表的DataFrame，包含每日统计
                monthly_df = pd.DataFrame(daily_stats)
                filename = f"月报表_{month_start.strftime('%Y%m')}"
                self._save_report(df, filename, 'monthly', f"生产月报表 - {month_start.strftime('%Y年%m月')}", daily_stats=monthly_df)
            else:
                # 回退到原始方式
                filename = f"月报表_{month_start.strftime('%Y%m')}"
                self._save_report(df, filename, 'monthly', f"生产月报表 - {month_start.strftime('%Y年%m月')}")

            logger.info(f"月报表生成完成: {filename}")

        except Exception as e:
            logger.error(f"生成月报表失败: {e}")
        finally:
            self._output_dirs_override = None
    
    def generate_yearly_report(self, sub_tables=None, report_year=None, output_dirs_override=None):
        """生成年报表（显示每月月报平均值）

        Args:
            sub_tables: 产线列表（可选，不指定则使用配置中的所有产线）
            report_year: 报表年份（可选，不指定则使用本年）
            output_dirs_override: 输出目录覆盖列表（可选）
        """
        try:
            self.reload_config(rebuild_jobs=False)
            self._output_dirs_override = output_dirs_override

            # 使用指定年份或本年
            if report_year is None:
                today = datetime.now().date()
                year_start = today.replace(month=1, day=1)
            else:
                year_start = report_year.replace(month=1, day=1)

            year_end = year_start.replace(year=year_start.year + 1, month=1, day=1)

            start_time = datetime.combine(year_start, datetime.min.time()).isoformat()
            end_time = datetime.combine(year_end, datetime.min.time()).isoformat()

            logger.info(f"开始生成年报表: {year_start.year}")

            # 如果未指定产线，从配置文件获取
            if sub_tables is None:
                sub_tables = self._get_configured_lines()

            if not sub_tables:
                logger.warning("未找到任何生产线配置")
                return

            df = self._query_production_data(sub_tables, start_time, end_time)

            # 计算每月统计数据
            monthly_stats = self._calculate_yearly_statistics(df)

            # 如果有每月统计数据，生成包含月报平均值的年报表
            if monthly_stats:
                # 创建年报表的DataFrame，包含每月统计
                yearly_df = pd.DataFrame(monthly_stats)
                filename = f"年报表_{year_start.year}"
                self._save_report(df, filename, 'yearly', f"生产年报表 - {year_start.year}年", daily_stats=yearly_df)
            else:
                # 回退到原始方式
                filename = f"年报表_{year_start.year}"
                self._save_report(df, filename, 'yearly', f"生产年报表 - {year_start.year}年")

            logger.info(f"年报表生成完成: {filename}")

        except Exception as e:
            logger.error(f"生成年报表失败: {e}")
        finally:
            self._output_dirs_override = None
    
    def generate_custom_report(
        self, 
        sub_tables: List[str], 
        start_time: str, 
        end_time: str, 
        format: str = "pdf",
        filename_prefix: str = "自定义报表"
    ) -> Optional[Path]:
        """
        生成自定义报表（按需导出）
        
        Args:
            sub_tables: 产线列表
            start_time: 开始时间（ISO格式）
            end_time: 结束时间（ISO格式）
            format: 导出格式 'pdf'
            filename_prefix: 文件名前缀
            
        Returns:
            生成的文件路径，失败返回None
        """
        try:
            # 每次生成报表前重新加载配置，确保使用最新的配置
            self.reload_config()
            
            start_date = datetime.fromisoformat(start_time).strftime("%Y%m%d")
            end_date = datetime.fromisoformat(end_time).strftime("%Y%m%d")
            
            logger.info(f"开始生成自定义报表: {start_time} 至 {end_time}, 产线: {sub_tables}")
            
            # 验证产线
            cfg = load_config()
            # 获取所有产线（包括普通表和合并表）
            all_sub_tables = []

            # 1. 添加所有普通表（不限制超级表类型）
            all_sub_tables.extend([t.sub_table for t in cfg.tables])

            # 2. 添加合并表
            if hasattr(cfg, 'merged_tables') and cfg.merged_tables:
                all_sub_tables.extend([mt.name for mt in cfg.merged_tables])

            logger.debug(f"有效的产线列表: {all_sub_tables}")
            invalid_tables = [t for t in sub_tables if t not in all_sub_tables]
            if invalid_tables:
                logger.error(f"无效的产线: {invalid_tables}, 有效产线: {all_sub_tables}")
                raise ValueError(f"无效的产线: {', '.join(invalid_tables)}")
            
            # 查询数据（PDF格式）
            df = self._query_production_data(sub_tables, start_time, end_time, format_type="pdf")
            
            if df.empty:
                logger.warning("指定时间范围内无数据")
                raise ValueError("指定时间范围内无数据")
            
            # 确保temp目录存在
            temp_dir = self.report_dir / "temp"
            temp_dir.mkdir(exist_ok=True)
            
            # 生成报表标题
            title = f"{filename_prefix} - {start_date} 至 {end_date}"
            base_filename = f"{filename_prefix}_{start_date}_{end_date}"
            
            # 根据格式保存文件
            if format == "pdf":
                filename = f"{base_filename}.pdf"
                self._save_report_pdf(df, filename, "temp", title)
                filepath = temp_dir / filename
            else:
                raise ValueError(f"不支持的格式: {format}")
            
            if not filepath.exists():
                logger.error(f"报表生成失败: {filepath}")
                raise RuntimeError("报表文件生成失败")
            
            logger.info(f"自定义报表生成完成: {filepath}")
            return filepath
            
        except Exception as e:
            logger.error(f"生成自定义报表失败: {e}", exc_info=True)
            raise
    
    def list_reports(self, report_type: Optional[str] = None) -> List[dict]:
        """
        获取已生成的报表列表
        
        Args:
            report_type: 报表类型筛选，可选 'daily', 'weekly', 'monthly', 'yearly', 'temp'
            
        Returns:
            报表文件信息列表
        """
        reports = []
        
        # 确定要扫描的目录
        if report_type:
            subdirs = [report_type]
        else:
            subdirs = ['daily', 'weekly', 'monthly', 'yearly', 'temp']
        
        # 遍历所有子目录
        for subdir in subdirs:
            subdir_path = self.report_dir / subdir
            if not subdir_path.exists():
                continue
            
            for file in subdir_path.glob("*"):
                if file.is_file() and file.suffix in ['.xlsx', '.pdf']:
                    reports.append({
                        "name": file.name,
                        "path": f"{subdir}/{file.name}",
                        "type": subdir,
                        "format": file.suffix[1:],  # 去掉点号
                        "size": file.stat().st_size,
                        "created_time": datetime.fromtimestamp(file.stat().st_ctime).isoformat(),
                        "modified_time": datetime.fromtimestamp(file.stat().st_mtime).isoformat()
                    })
        
        # 按修改时间降序排序
        reports.sort(key=lambda x: x["modified_time"], reverse=True)
        
        return reports
    
    def _get_configured_lines(self) -> List[str]:
        """从配置文件获取已配置的产线列表"""
        if not self.config:
            return []

        candidates = []

        production_lines = self.config.get("production_lines", [])
        if isinstance(production_lines, list):
            candidates.extend(production_lines)

        report_contents = self.config.get("report_contents", {})
        if isinstance(report_contents, dict):
            candidates.extend(report_contents.keys())

        if not candidates:
            line_mapping = self.config.get("line_mapping", {})
            if isinstance(line_mapping, dict):
                candidates.extend(line_mapping.keys())
                candidates.extend(line_mapping.values())

        try:
            cfg = load_config()
        except Exception as e:
            logger.warning(f"加载数据库配置失败，产线名将保持原样: {e}")
            cfg = None

        normalized = []
        for candidate in self._dedupe_lines(candidates):
            normalized.append(self._resolve_query_line(candidate, cfg=cfg))

        return self._dedupe_lines(normalized)

    def _convert_line_name(self, line: str) -> str:
        """转换产线名称为显示名称"""
        # 从 report_config.json 的 line_mapping 获取映射
        if self.config and "line_mapping" in self.config:
            # 查找显示名（反向映射）
            for display_name, sub_table in self.config["line_mapping"].items():
                if sub_table == line:
                    return display_name

        # 从 modbus_config.json 的 devices 获取 device_name
        try:
            cfg = load_config()
            for table in cfg.tables:
                if table.sub_table == line:
                    # 如果有 custom_name，使用它；否则使用 sub_table
                    if hasattr(table, 'custom_name') and table.custom_name:
                        return table.custom_name
                    # 尝试从 line_to_sub_table_mapping 反向查找
                    if hasattr(cfg, 'line_to_sub_table_mapping') and cfg.line_to_sub_table_mapping:
                        for friendly_name, sub_table_name in cfg.line_to_sub_table_mapping.items():
                            if sub_table_name == line:
                                return friendly_name
                    break
        except Exception as e:
            logger.warning(f"转换产线名称失败 {line}: {e}")

        return line

    def _find_batch_column(self, df: pd.DataFrame) -> Optional[str]:
        """查找批号列"""
        for col in ['batch_id', '批号', 'batch', 'lot_no', 'LOT NO.', 'Lot no.']:
            if col in df.columns:
                return col
        return None

    def _get_threshold_rules(self, line: str) -> list:
        """获取产线的阈值规则"""
        if not line:
            logger.warning("设备ID为空，返回空阈值规则")
            return []
            
        # 直接使用数据库表名作为device_id，不需要转换为友好名称
        # 因为阈值配置文件是以数据库表名命名的（如 cp3_threshold.json）
        device_id = line

        # 使用脚本所在目录作为基础路径
        script_dir = get_app_dir()
        path = script_dir / "threshold_configs" / f"{device_id}_threshold.json"

        if not path.exists():
            logger.debug(f"阈值配置文件不存在: {path}")
            return []

        try:
            with open(path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)

            if not cfg or not isinstance(cfg.get('configs'), list):
                logger.debug(f"阈值配置文件格式无效: {path}")
                return []

            field_alias_map = {}
            for item in cfg['configs']:
                if not isinstance(item, dict):
                    continue
                field = item.get('field')
                aliases = []
                for alias in [item.get('field'), item.get('name'), item.get('display')]:
                    if alias and alias not in aliases:
                        aliases.append(alias)
                if field and aliases:
                    field_alias_map[field] = aliases

            rules = []
            for item in cfg['configs']:
                if not isinstance(item, dict):
                    continue

                field = item.get('field')
                display_name = item.get('name') or item.get('display') or field
                if not display_name:
                    continue

                threshold_mode = item.get('thresholdMode') or 'fixed'
                ref_field = item.get('refField')
                warning_min = item.get('warningMin')
                warning_max = item.get('warningMax')
                critical_min = item.get('criticalMin')
                critical_max = item.get('criticalMax')
                warning_offset_min = item.get('warningOffsetMin')
                warning_offset_max = item.get('warningOffsetMax')
                critical_offset_min = item.get('criticalOffsetMin')
                critical_offset_max = item.get('criticalOffsetMax')
                enabled = item.get('enabled', True)

                has_fixed_threshold = any(v is not None for v in [warning_min, warning_max, critical_min, critical_max])
                has_dynamic_threshold = threshold_mode == 'dynamic' and ref_field and any(
                    v is not None for v in [warning_offset_min, warning_offset_max, critical_offset_min, critical_offset_max]
                )

                if enabled and (has_fixed_threshold or has_dynamic_threshold):
                    aliases = []
                    for alias in [field, display_name, item.get('display'), item.get('name')]:
                        if alias and alias not in aliases:
                            aliases.append(alias)

                    ref_aliases = []
                    if ref_field:
                        for alias in field_alias_map.get(ref_field, [ref_field]):
                            if alias and alias not in ref_aliases:
                                ref_aliases.append(alias)

                    rules.append({
                        "column": display_name,
                        "field": field,
                        "aliases": aliases,
                        "thresholdMode": threshold_mode,
                        "refField": ref_field,
                        "refAliases": ref_aliases,
                        "zeroGuardAbs": item.get('zeroGuardAbs'),
                        "warningMin": warning_min,
                        "warningMax": warning_max,
                        "criticalMin": critical_min,
                        "criticalMax": critical_max,
                        "warningOffsetMin": warning_offset_min,
                        "warningOffsetMax": warning_offset_max,
                        "criticalOffsetMin": critical_offset_min,
                        "criticalOffsetMax": critical_offset_max
                    })

            logger.debug(f"成功加载 {device_id} 的 {len(rules)} 条阈值规则")
            return rules
        except Exception as e:
            logger.warning(f"加载阈值配置失败 {device_id}: {e}")
            return []

    def _normalize_threshold_key(self, value) -> str:
        """标准化阈值字段名，兼容原始字段名和显示名。"""
        if value is None:
            return ''
        return str(value).strip().lower()

    def _rule_matches_column(self, rule: dict, column_name: str) -> bool:
        """判断阈值规则是否适用于当前列。"""
        target = self._normalize_threshold_key(column_name)
        aliases = rule.get('aliases') or [rule.get('column'), rule.get('field')]
        return any(self._normalize_threshold_key(alias) == target for alias in aliases if alias)

    def _get_row_value_by_aliases(self, row_context, aliases: list):
        """按字段别名从行上下文中读取参考值。"""
        if row_context is None:
            return None

        for alias in aliases:
            if alias in row_context:
                return row_context.get(alias)

        normalized_aliases = {self._normalize_threshold_key(alias) for alias in aliases if alias}
        for key in getattr(row_context, 'index', []):
            if self._normalize_threshold_key(key) in normalized_aliases:
                return row_context.get(key)

        return None

    def _check_threshold_level(self, value, rule: dict, row_context=None) -> str:
        """检查值是否超过阈值，返回告警级别"""
        return get_threshold_alarm_level(
            value,
            rule,
            row_context=row_context,
            ref_value_resolver=lambda ctx, current_rule: self._get_row_value_by_aliases(
                ctx,
                current_rule.get('refAliases') or [current_rule.get('refField')],
            ),
        ) or ''

    def _query_production_data(self, sub_tables: List[str], start_time: str, end_time: str, format_type: str = "csv") -> pd.DataFrame:
        """查询生产数据"""
        try:
            cfg = load_config()
            conn = get_tdengine_connection(cfg.database)
            cursor = conn.cursor()

            all_data = []

            for sub_table in sub_tables:
                query_sub_table = self._resolve_query_line(sub_table, cfg=cfg)
                # 查找表配置
                target_table = None
                is_merged = False

                # 先在普通表中查找
                for table in cfg.tables:
                    if table.sub_table == query_sub_table:
                        target_table = table
                        break

                # 如果没找到，查找合并表
                if not target_table and hasattr(cfg, 'merged_tables') and cfg.merged_tables:
                    for merged_table in cfg.merged_tables:
                        if merged_table.name == query_sub_table:
                            target_table = merged_table
                            is_merged = True
                            break

                if not target_table:
                    logger.warning(f"未找到表配置: {sub_table} (resolved={query_sub_table})")
                    continue

                # 根据格式选择列
                if format_type == "pdf":
                    # PDF格式：使用配置的列
                    report_config = self._get_report_config_for_format(query_sub_table, "pdf")
                    if report_config and "columns" in report_config:
                        columns = report_config["columns"]
                    else:
                        # 使用所有可见列
                        columns = [col['name'] for col in target_table.columns if col.get('visible', True)]
                else:
                    # CSV格式：使用所有可见列
                    columns = [col['name'] for col in target_table.columns if col.get('visible', True)]

                # 确保有 ts 列
                if "ts" not in columns:
                    columns = ["ts"] + columns

                # 构建查询
                time_condition = f"ts >= '{start_time}' AND ts <= '{end_time}'"

                # 获取数据库名称
                db_name = getattr(target_table, 'database_name', cfg.database)

                if is_merged:
                    # 合并表：从所有子表中查询
                    sub_tables_list = getattr(target_table, 'sub_tables', [])
                    for sub in sub_tables_list:
                        query = f"""
                            SELECT {', '.join(columns)}
                            FROM {db_name}.{sub}
                            WHERE {time_condition}
                            ORDER BY ts ASC
                        """
                        try:
                            cursor.execute(query)
                            rows = cursor.fetchall()
                            for row in rows:
                                row_dict = dict(zip(columns, row))
                                row_dict['产线'] = query_sub_table  # 添加产线列
                                all_data.append(row_dict)
                        except Exception as e:
                            logger.warning(f"查询子表 {sub} 失败: {e}")

                    # PBP合并表特殊处理
                    if query_sub_table == 'pbp_merged' and len(all_data) > 0:
                        # 按3秒时间窗口合并数据
                        all_data = self._merge_pbp_data(all_data, columns)
                else:
                    # 普通表：直接查询
                    query = f"""
                        SELECT {', '.join(columns)}
                        FROM {db_name}.{query_sub_table}
                        WHERE {time_condition}
                        ORDER BY ts ASC
                    """
                    try:
                        cursor.execute(query)
                        rows = cursor.fetchall()
                        for row in rows:
                            row_dict = dict(zip(columns, row))
                            row_dict['产线'] = query_sub_table  # 添加产线列
                            all_data.append(row_dict)
                    except Exception as e:
                        logger.warning(f"查询表 {query_sub_table} 失败: {e}")

            cursor.close()
            conn.close()

            if not all_data:
                return pd.DataFrame()

            df = pd.DataFrame(all_data)

            # 确保 ts 列是 datetime 类型
            if 'ts' in df.columns:
                df['ts'] = pd.to_datetime(df['ts'])

            return df

        except Exception as e:
            logger.error(f"查询生产数据失败: {e}", exc_info=True)
            return pd.DataFrame()

    def _merge_pbp_data(self, data: list, columns: list) -> list:
        """合并PBP数据（3秒时间窗口）"""
        if not data:
            return []

        # 按时间戳排序
        data.sort(key=lambda x: str(x.get('ts', '')))

        merged = []
        TIME_WINDOW = 3  # 3秒

        for item in data:
            item_ts = item.get('ts')
            if not item_ts:
                merged.append(item)
                continue

            # 查找可以合并的行
            found = False
            for existing in merged:
                existing_ts = existing.get('ts')
                if not existing_ts:
                    continue

                try:
                    # 计算时间差
                    if hasattr(item_ts, 'total_seconds'):
                        item_ts_seconds = item_ts.total_seconds()
                    elif hasattr(item_ts, 'timestamp'):
                        item_ts_seconds = item_ts.timestamp()
                    else:
                        item_ts_seconds = 0

                    if hasattr(existing_ts, 'total_seconds'):
                        existing_ts_seconds = existing_ts.total_seconds()
                    elif hasattr(existing_ts, 'timestamp'):
                        existing_ts_seconds = existing_ts.timestamp()
                    else:
                        existing_ts_seconds = 0

                    time_diff = abs(item_ts_seconds - existing_ts_seconds)

                    if time_diff <= TIME_WINDOW:
                        # 合并到这一行
                        for col, value in item.items():
                            if value is not None and value != '':
                                existing[col] = value
                        found = True
                        break
                except Exception:
                    pass

            if not found:
                merged.append(item)

        return merged

    def _get_report_config_for_format(self, sub_table: str, format_type: str) -> dict:
        """获取指定格式的报表配置"""
        if not self.config or "report_contents" not in self.config:
            return None

        report_contents = self.config["report_contents"]

        try:
            cfg = load_config()
        except Exception:
            cfg = None

        for line_key in self._get_line_aliases(sub_table, cfg=cfg):
            config = report_contents.get(line_key)
            if not config:
                continue

            if format_type in config:
                return config[format_type]

            if "columns" in config:
                return config

        return None

    def _get_pdf_format_styles(self, df: pd.DataFrame, page: dict) -> list:
        """获取PDF条件格式样式"""
        styles = []
        return styles

    def _copy_file_to_all_dirs(self, filepath: Path, subdir: str):
        """复制文件到所有配置的输出目录"""
        if not filepath.exists():
            return

        output_dirs = None
        if isinstance(self._output_dirs_override, list):
            output_dirs = [str(d).strip() for d in self._output_dirs_override if str(d).strip()]
        elif self.config and "basic" in self.config:
            output_dirs = self.config["basic"].get("output_dirs", [])

        if not output_dirs:
            return

        for output_dir in output_dirs:
            try:
                # 使用脚本所在目录作为基础路径
                script_dir = get_app_dir()
                output_root = Path(output_dir)
                if not output_root.is_absolute():
                    output_root = script_dir / output_root

                # 支持直接配置到 daily/weekly 等子目录，避免重复拼接子目录
                if output_root.name.lower() == subdir.lower():
                    target_dir = output_root
                else:
                    target_dir = output_root / subdir

                target_dir.mkdir(parents=True, exist_ok=True)

                target_path = target_dir / filepath.name
                
                # 检查是否是同一个文件，避免自我复制
                if filepath.resolve() == target_path.resolve():
                    continue
                    
                import shutil
                shutil.copy2(filepath, target_path)
                logger.info(f"已复制报表到: {target_path}")
            except Exception as e:
                logger.warning(f"复制报表到 {output_dir} 失败: {e}")

    def _setup_scheduled_jobs(self):
        """设置定时调度任务"""
        self._remove_managed_jobs()

        if not self.config or 'schedules' not in self.config:
            logger.warning("未配置调度任务")
            return

        schedules = self.config['schedules']
        basic = self.config.get('basic', {}) if self.config else {}

        default_formats = []
        if basic.get('enable_pdf', True):
            default_formats.append('pdf')
        if basic.get('enable_csv', False):
            default_formats.append('csv')
        if not default_formats:
            default_formats = ['pdf']

        # 日报表调度
        if schedules.get('daily', {}).get('enabled', False):
            daily_config = schedules['daily']
            formats = daily_config.get('formats', default_formats)

            # 根据配置的格式添加调度任务
            if 'pdf' in formats:
                self.scheduler.add_job(
                    self._generate_daily_pdf,
                    'cron',
                    hour=daily_config.get('hour', 23),
                    minute=daily_config.get('minute', 59),
                    id='daily_pdf_report',
                    replace_existing=True
                )
                logger.info(f"已添加日报表PDF调度任务: {daily_config.get('hour', 23)}:{daily_config.get('minute', 59)}")

            if 'csv' in formats:
                self.scheduler.add_job(
                    self._generate_daily_csv,
                    'cron',
                    hour=daily_config.get('hour', 23),
                    minute=daily_config.get('minute', 59),
                    id='daily_csv_report',
                    replace_existing=True
                )
                logger.info(f"已添加日报表CSV调度任务: {daily_config.get('hour', 23)}:{daily_config.get('minute', 59)}")

        # 周报表调度
        if schedules.get('weekly', {}).get('enabled', False):
            weekly_config = schedules['weekly']
            formats = weekly_config.get('formats', default_formats)
            day_of_week = weekly_config.get('day_of_week', 6)  # 默认周六 (0=周一, 6=周日)

            if 'pdf' in formats:
                self.scheduler.add_job(
                    self._generate_weekly_pdf,
                    'cron',
                    day_of_week=day_of_week,
                    hour=weekly_config.get('hour', 23),
                    minute=weekly_config.get('minute', 59),
                    id='weekly_pdf_report',
                    replace_existing=True
                )
                logger.info(f"已添加周报表PDF调度任务: 周{day_of_week} {weekly_config.get('hour', 23)}:{weekly_config.get('minute', 59)}")

            if 'csv' in formats:
                self.scheduler.add_job(
                    self._generate_weekly_csv,
                    'cron',
                    day_of_week=day_of_week,
                    hour=weekly_config.get('hour', 23),
                    minute=weekly_config.get('minute', 59),
                    id='weekly_csv_report',
                    replace_existing=True
                )
                logger.info(f"已添加周报表CSV调度任务: 周{day_of_week} {weekly_config.get('hour', 23)}:{weekly_config.get('minute', 59)}")

        # 月报表调度
        if schedules.get('monthly', {}).get('enabled', False):
            monthly_config = schedules['monthly']
            formats = monthly_config.get('formats', default_formats)
            day = monthly_config.get('day', 'last')

            if 'pdf' in formats:
                self.scheduler.add_job(
                    self._generate_monthly_pdf,
                    'cron',
                    day=day if day != 'last' else 'last',
                    hour=monthly_config.get('hour', 23),
                    minute=monthly_config.get('minute', 59),
                    id='monthly_pdf_report',
                    replace_existing=True
                )
                logger.info(f"已添加月报表PDF调度任务: 每月{day}日 {monthly_config.get('hour', 23)}:{monthly_config.get('minute', 59)}")

            if 'csv' in formats:
                self.scheduler.add_job(
                    self._generate_monthly_csv,
                    'cron',
                    day=day if day != 'last' else 'last',
                    hour=monthly_config.get('hour', 23),
                    minute=monthly_config.get('minute', 59),
                    id='monthly_csv_report',
                    replace_existing=True
                )
                logger.info(f"已添加月报表CSV调度任务: 每月{day}日 {monthly_config.get('hour', 23)}:{monthly_config.get('minute', 59)}")

        # 年报表调度
        if schedules.get('yearly', {}).get('enabled', False):
            yearly_config = schedules['yearly']
            formats = yearly_config.get('formats', default_formats)
            month = yearly_config.get('month', 12)
            day = yearly_config.get('day', 31)

            if 'pdf' in formats:
                self.scheduler.add_job(
                    self._generate_yearly_pdf,
                    'cron',
                    month=month,
                    day=day,
                    hour=yearly_config.get('hour', 23),
                    minute=yearly_config.get('minute', 59),
                    id='yearly_pdf_report',
                    replace_existing=True
                )
                logger.info(f"已添加年报表PDF调度任务: 每年{month}月{day}日 {yearly_config.get('hour', 23)}:{yearly_config.get('minute', 59)}")

            if 'csv' in formats:
                self.scheduler.add_job(
                    self._generate_yearly_csv,
                    'cron',
                    month=month,
                    day=day,
                    hour=yearly_config.get('hour', 23),
                    minute=yearly_config.get('minute', 59),
                    id='yearly_csv_report',
                    replace_existing=True
                )
                logger.info(f"已添加年报表CSV调度任务: 每年{month}月{day}日 {yearly_config.get('hour', 23)}:{yearly_config.get('minute', 59)}")

    def _generate_daily_pdf(self):
        """定时生成日报表PDF"""
        try:
            logger.info("开始定时生成日报表PDF...")
            self.generate_daily_report()
            logger.info("日报表PDF生成完成")
        except Exception as e:
            logger.error(f"定时生成日报表PDF失败: {e}", exc_info=True)

    def _generate_daily_csv(self):
        """定时生成日报表CSV"""
        try:
            logger.info("开始定时生成日报表CSV...")
            self._generate_report_csv('daily')
            logger.info("日报表CSV生成完成")
        except Exception as e:
            logger.error(f"定时生成日报表CSV失败: {e}", exc_info=True)

    def _generate_weekly_pdf(self):
        """定时生成周报表PDF"""
        try:
            logger.info("开始定时生成周报表PDF...")
            self.generate_weekly_report()
            logger.info("周报表PDF生成完成")
        except Exception as e:
            logger.error(f"定时生成周报表PDF失败: {e}", exc_info=True)

    def _generate_weekly_csv(self):
        """定时生成周报表CSV"""
        try:
            logger.info("开始定时生成周报表CSV...")
            self._generate_report_csv('weekly')
            logger.info("周报表CSV生成完成")
        except Exception as e:
            logger.error(f"定时生成周报表CSV失败: {e}", exc_info=True)

    def _generate_monthly_pdf(self):
        """定时生成月报表PDF"""
        try:
            logger.info("开始定时生成月报表PDF...")
            self.generate_monthly_report()
            logger.info("月报表PDF生成完成")
        except Exception as e:
            logger.error(f"定时生成月报表PDF失败: {e}", exc_info=True)

    def _generate_monthly_csv(self):
        """定时生成月报表CSV"""
        try:
            logger.info("开始定时生成月报表CSV...")
            self._generate_report_csv('monthly')
            logger.info("月报表CSV生成完成")
        except Exception as e:
            logger.error(f"定时生成月报表CSV失败: {e}", exc_info=True)

    def _generate_yearly_pdf(self):
        """定时生成年报表PDF"""
        try:
            logger.info("开始定时生成年报表PDF...")
            self.generate_yearly_report()
            logger.info("年报表PDF生成完成")
        except Exception as e:
            logger.error(f"定时生成年报表PDF失败: {e}", exc_info=True)

    def _generate_yearly_csv(self):
        """定时生成年报表CSV"""
        try:
            logger.info("开始定时生成年报表CSV...")
            self._generate_report_csv('yearly')
            logger.info("年报表CSV生成完成")
        except Exception as e:
            logger.error(f"定时生成年报表CSV失败: {e}", exc_info=True)

    def _generate_report_csv(self, report_type: str):
        """生成指定类型的CSV报表
        
        Args:
            report_type: 报表类型 'daily', 'weekly', 'monthly', 'yearly'
        """
        try:
            self.reload_config(rebuild_jobs=False)

            # 获取产线列表
            sub_tables = self._get_configured_lines()
            if not sub_tables:
                logger.warning("未找到任何生产线配置")
                return
            
            # 根据报表类型确定时间范围
            today = datetime.now().date()
            
            if report_type == 'daily':
                report_date = today
                start_time = datetime.combine(report_date, datetime.min.time()).isoformat()
                end_time = datetime.combine(report_date + timedelta(days=1), datetime.min.time()).isoformat()
                filename = f"日报表_{report_date.strftime('%Y%m%d')}.csv"
                title = f"生产日报表 - {report_date.strftime('%Y年%m月%d日')}"
                
            elif report_type == 'weekly':
                week_start = today - timedelta(days=today.weekday())
                week_end = week_start + timedelta(days=7)
                start_time = datetime.combine(week_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(week_end, datetime.min.time()).isoformat()
                filename = f"周报表_{week_start.strftime('%Y%m%d')}_{(week_end - timedelta(days=1)).strftime('%Y%m%d')}.csv"
                title = f"生产周报表 - {week_start.strftime('%Y年%m月%d日')} 至 {(week_end - timedelta(days=1)).strftime('%Y年%m月%d日')}"
                
            elif report_type == 'monthly':
                month_start = today.replace(day=1)
                if month_start.month == 12:
                    month_end = month_start.replace(year=month_start.year + 1, month=1)
                else:
                    month_end = month_start.replace(month=month_start.month + 1)
                start_time = datetime.combine(month_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(month_end, datetime.min.time()).isoformat()
                filename = f"月报表_{month_start.strftime('%Y%m')}.csv"
                title = f"生产月报表 - {month_start.strftime('%Y年%m月')}"
                
            elif report_type == 'yearly':
                year_start = today.replace(month=1, day=1)
                year_end = year_start.replace(year=year_start.year + 1)
                start_time = datetime.combine(year_start, datetime.min.time()).isoformat()
                end_time = datetime.combine(year_end, datetime.min.time()).isoformat()
                filename = f"年报表_{year_start.year}.csv"
                title = f"生产年报表 - {year_start.year}年"
            else:
                logger.error(f"不支持的报表类型: {report_type}")
                return
            
            logger.info(f"开始生成{report_type}报表CSV: 时间范围 {start_time} 至 {end_time}")
            
            # 查询数据
            df = self._query_production_data(sub_tables, start_time, end_time)
            
            if df.empty:
                logger.warning(f"指定时间范围内无数据: {start_time} 至 {end_time}")
                return
            
            logger.info(f"查询到 {len(df)} 行数据")
            
            # 保存CSV
            self._save_report_csv(df, filename, report_type, title)
            
            logger.info(f"{report_type}报表CSV生成完成: {filename}")
            
        except Exception as e:
            logger.error(f"生成{report_type}报表CSV失败: {e}", exc_info=True)
            raise

    def reload_config(self, rebuild_jobs: bool = False):
        """重新加载配置文件，可选同步重建调度任务。"""
        self.config = self._load_config()
        logger.info("已重新加载报表配置")

        if rebuild_jobs:
            self._setup_scheduled_jobs()
            logger.info("已按最新配置重建调度任务")

    def get_report_file(self, report_type: str, filename: str) -> Optional[Path]:
        """
        获取报表文件路径

        Args:
            report_type: 报表类型 'daily', 'weekly', 'monthly', 'yearly', 'temp'
            filename: 文件名

        Returns:
            文件路径，不存在返回None
        """
        filepath = self.report_dir / report_type / filename
        if filepath.exists():
            return filepath
        return None


# 全局调度器实例
_scheduler: Optional[ReportScheduler] = None


def get_scheduler() -> ReportScheduler:
    """获取全局调度器实例"""
    global _scheduler
    if _scheduler is None:
        _scheduler = ReportScheduler()
    return _scheduler


def start_report_scheduler():
    """启动报表调度服务"""
    scheduler = get_scheduler()
    if not scheduler.scheduler.running:
        scheduler.reload_config(rebuild_jobs=True)
        scheduler.scheduler.add_job(
            scheduler.sync_config_if_changed,
            'interval',
            seconds=30,
            id=ReportScheduler.CONFIG_SYNC_JOB_ID,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
        )
        scheduler.scheduler.start()
        logger.info("报表调度器已启动")
    else:
        scheduler.reload_config(rebuild_jobs=True)
        logger.info("报表调度器已在运行中")
    return scheduler


def stop_report_scheduler():
    """停止报表调度服务"""
    global _scheduler
    if _scheduler and _scheduler.scheduler.running:
        _scheduler.scheduler.shutdown(wait=False)
        logger.info("报表调度器已停止")
        _scheduler = None
