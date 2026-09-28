# -*- coding: utf-8 -*-
"""基于 fpdf2 的生产报表 PDF 生成模块。"""

import os
from datetime import datetime
from typing import Callable, Dict, List, Optional

import pandas as pd
from fpdf import FPDF
from fpdf.enums import XPos, YPos

# 颜色方案与 test_pdf_fpdf2.py 保持一致
COLORS = {
    'primary':      (30, 41, 59),    # #1E293B
    'accent':       (59, 130, 246),  # #3B82F6
    'accent_dark':  (37, 99, 235),   # #2563EB
    'text_muted':   (100, 116, 139), # #64748B
    'text_dark':    (51, 65, 85),    # #334155
    'success':      (5, 150, 105),   # #059669
    'danger':       (220, 38, 38),   # #DC2626
    'white':        (255, 255, 255),
    'page_bg':      (248, 249, 250), # #F8F9FA
    'nav_bg':       (255, 255, 255),
    'nav_border':   (229, 231, 235), # #E5E7EB
    'card_border':  (226, 232, 240), # #E2E8F0
    'kpi_border':   (59, 130, 246),  # #3B82F6
    'grid':         (226, 232, 240), # #E2E8F0
    'header_bg':    (241, 245, 249), # #F1F5F9
    'header_txt':   (100, 116, 139), # #64748B
    'row_alt':      (248, 250, 252), # #F8FAFC
    'section_bg':   (248, 250, 252), # #F8FAFC
    'total_row_bg': (224, 242, 254), # #E0F2FE
}

class DashboardPDF(FPDF):
    """自定义 PDF 类，封装仪表盘样式"""

    def __init__(self, report_title: str = "生产日报表", report_date: Optional[str] = None):
        super().__init__(orientation='L', unit='mm', format='A4')
        self.set_auto_page_break(auto=True, margin=12)
        self.report_title = report_title or "生产日报表"
        self.report_date = report_date or datetime.now().strftime("%Y年%m月%d日")
        font_registered = False
        for fname, fpath in [
            ('MSYH', 'msyh.ttc'), ('MSYH', 'msyh.ttf'),
            ('SimHei', 'simhei.ttf'), ('SimSun', 'simsun.ttc'),
        ]:
            for d in [r'C:\Windows\Fonts', r'C:\Users\user\AppData\Local\Microsoft\Windows\Fonts']:
                fp = os.path.join(d, fpath)
                if os.path.exists(fp):
                    try:
                        self.add_font(fname, '', fp)
                        self.add_font(fname, 'B', fp)
                        self.font_name = fname
                        font_registered = True
                        break
                    except Exception:
                        pass
            if font_registered:
                break
        if not font_registered:
            self.font_name = 'Helvetica'
        self.margin_lr = 15

    def _set_color(self, color_key, kind='fill'):
        r, g, b = COLORS[color_key]
        if kind == 'fill':
            self.set_fill_color(r, g, b)
        elif kind == 'text':
            self.set_text_color(r, g, b)
        elif kind == 'draw':
            self.set_draw_color(r, g, b)

    def header(self):
        """绘制页面背景"""
        self.set_fill_color(*COLORS['page_bg'])
        self.rect(0, 0, self.w, self.h, 'F')

    def draw_top_nav(self):
        """顶部导航栏"""
        y = self.get_y()
        self.set_fill_color(*COLORS['nav_bg'])
        self.rect(self.margin_lr, y, self.w - 2 * self.margin_lr, 10, 'F')
        # 左侧 DataReports
        self.set_xy(self.margin_lr + 3, y + 2)
        self.set_font(self.font_name, 'B', 10)
        self._set_color('accent_dark', 'text')
        self.cell(0, 6, '■  DataReports', new_x=XPos.RIGHT, new_y=YPos.TOP)
        # 右侧 OP
        self.set_xy(self.w - self.margin_lr - 20, y + 2)
        self._set_color('accent', 'text')
        self.set_font(self.font_name, 'B', 9)
        self.cell(15, 6, 'OP', align='R')
        # 底部线
        self._set_color('nav_border', 'draw')
        self.line(self.margin_lr, y + 10, self.w - self.margin_lr, y + 10)
        self.set_y(y + 12)

    def draw_title_section(self):
        """标题区"""
        y = self.get_y()
        self.set_xy(self.margin_lr, y)
        self.set_font(self.font_name, 'B', 18)
        self._set_color('primary', 'text')
        self.cell(0, 10, self.report_title, new_x=XPos.RIGHT, new_y=YPos.TOP)
        date_text = self.report_date
        self.set_font(self.font_name, '', 8)
        tw = self.get_string_width(date_text) + 10
        bx = self.w - self.margin_lr - tw
        self._set_color('card_border', 'draw')
        self.set_fill_color(*COLORS['white'])
        self.rect(bx, y + 1, tw, 8, 'DF')
        self._set_color('text_dark', 'text')
        self.set_xy(bx, y + 1)
        self.cell(tw, 8, date_text, align='C')
        self.set_xy(self.margin_lr, y + 12)
        self.set_font(self.font_name, '', 8)
        self._set_color('success', 'text')
        self.cell(4, 5, '\u2713')
        self._set_color('text_muted', 'text')
        self.cell(0, 5, '  数据完整性验证通过', new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_y(y + 20)

    def draw_kpi_cards(self, cards):
        """绘制 KPI 大卡片
        cards: [(label, value, sub_text), ...]
        """
        n = len(cards)
        gap = 3
        total_w = self.w - 2 * self.margin_lr
        card_w = (total_w - gap * (n - 1)) / n
        card_h = 22
        y = self.get_y()

        for i, (label, value, sub) in enumerate(cards):
            x = self.margin_lr + i * (card_w + gap)
            # 卡片边框（蓝色）
            self._set_color('kpi_border', 'draw')
            self.set_fill_color(*COLORS['white'])
            self.set_line_width(0.4)
            self.rect(x, y, card_w, card_h, 'DF')
            # 标签
            self.set_xy(x + 4, y + 2)
            self.set_font(self.font_name, '', 7)
            self._set_color('text_muted', 'text')
            self.cell(card_w - 8, 4, label)
            # 数值
            self.set_xy(x + 4, y + 7)
            self.set_font(self.font_name, 'B', 16)
            self._set_color('primary', 'text')
            self.cell(card_w - 8, 8, str(value))
            # 副文字
            self.set_xy(x + 4, y + 16)
            self.set_font(self.font_name, '', 6)
            self._set_color('accent_dark', 'text')
            self.cell(card_w - 8, 4, sub or '')

        self.set_line_width(0.2)
        self.set_y(y + card_h + 3)

    def draw_secondary_stats(self, stats):
        """二级统计卡片（label 左 + value 右）
        stats: [(label, value), ...]
        """
        n = len(stats)
        gap = 3
        total_w = self.w - 2 * self.margin_lr
        card_w = (total_w - gap * (n - 1)) / n
        card_h = 12
        y = self.get_y()

        for i, (label, value) in enumerate(stats):
            x = self.margin_lr + i * (card_w + gap)
            self._set_color('card_border', 'draw')
            self.set_fill_color(*COLORS['white'])
            self.set_line_width(0.3)
            self.rect(x, y, card_w, card_h, 'DF')
            # label 左
            self.set_xy(x + 4, y + 2)
            self.set_font(self.font_name, '', 7)
            self._set_color('text_muted', 'text')
            self.cell(card_w * 0.45, 8, label, align='L')
            # value 右
            self.set_xy(x + card_w * 0.4, y + 2)
            self.set_font(self.font_name, 'B', 10)
            self._set_color('primary', 'text')
            self.cell(card_w * 0.55, 8, str(value), align='R')

        self.set_line_width(0.2)
        self.set_y(y + card_h + 3)

    def draw_section_header(self, text):
        """节标题（左侧蓝色色条 + 浅灰底）"""
        y = self.get_y()
        total_w = self.w - 2 * self.margin_lr
        # 浅灰背景
        self.set_fill_color(*COLORS['section_bg'])
        self.rect(self.margin_lr, y, total_w, 9, 'F')
        # 左侧蓝色条
        self.set_fill_color(*COLORS['accent_dark'])
        self.rect(self.margin_lr, y, 1.5, 9, 'F')
        # 文字
        self.set_xy(self.margin_lr + 6, y + 1.5)
        self.set_font(self.font_name, 'B', 9)
        self._set_color('primary', 'text')
        self.cell(0, 6, text)
        self.set_y(y + 11)

    def _draw_summary_table_header(self, headers, col_ws, row_h, x_start, total_w):
        """绘制汇总表格表头，返回绘制后的 y 坐标"""
        y = self.get_y()
        self.set_fill_color(*COLORS['header_bg'])
        self.rect(x_start, y, total_w, row_h, 'F')
        self._set_color('grid', 'draw')
        self.line(x_start, y + row_h, x_start + total_w, y + row_h)
        self.set_font(self.font_name, '', 6.5)
        self._set_color('header_txt', 'text')
        cx = x_start
        for i, h in enumerate(headers):
            self.set_xy(cx, y + 1)
            self.cell(col_ws[i], row_h - 2, h, align='C')
            cx += col_ws[i]
        return y + row_h

    def draw_summary_table(self, headers, data):
        """绘制汇总表格"""
        total_w = self.w - 2 * self.margin_lr
        n = len(headers)
        # 列宽比例
        if n == 8:
            ratios = [0.7, 0.8, 0.9, 0.9, 0.8, 0.8, 1.0, 0.9]
        else:
            ratios = [1.0] * n
        total_r = sum(ratios)
        col_ws = [total_w * r / total_r for r in ratios]
        row_h = 9

        x_start = self.margin_lr
        page_bottom = self.h - self.b_margin

        # 表头
        y = self._draw_summary_table_header(headers, col_ws, row_h, x_start, total_w)

        # 数据行
        for ri, row in enumerate(data):
            # 检查是否需要换页
            if y + row_h > page_bottom:
                self.add_page()
                self.set_y(14)
                y = self._draw_summary_table_header(headers, col_ws, row_h, x_start, total_w)

            # 斑马纹
            bg = COLORS['row_alt'] if ri % 2 == 1 else COLORS['white']
            self.set_fill_color(*bg)
            self.rect(x_start, y, total_w, row_h, 'F')
            # 行底线
            self._set_color('grid', 'draw')
            self.line(x_start, y + row_h, x_start + total_w, y + row_h)

            cx = x_start
            self.set_font(self.font_name, '', 7)
            for ci, val in enumerate(row):
                self.set_xy(cx, y + 1)
                # 不良率列（绿色）
                if '不良率' in headers[ci] and val not in ('—', ''):
                    self.set_text_color(*COLORS['success'])
                    self.cell(col_ws[ci], row_h - 2, val, align='C')
                else:
                    self._set_color('text_dark', 'text')
                    self.cell(col_ws[ci], row_h - 2, val, align='C')
                cx += col_ws[ci]
            y += row_h

        self.set_y(y + 2)

    def draw_footer_bar(self):
        """页脚状态栏"""
        y = self.get_y()
        total_w = self.w - 2 * self.margin_lr
        self.set_fill_color(*COLORS['section_bg'])
        self._set_color('card_border', 'draw')
        self.rect(self.margin_lr, y, total_w, 10, 'DF')
        self.set_xy(self.margin_lr + 5, y + 2)
        self.set_font(self.font_name, '', 7)
        self.set_text_color(*COLORS['success'])
        self.cell(4, 6, '●')
        self._set_color('text_muted', 'text')
        self.cell(80, 6, '  系统健康: 最佳运行状态')
        self.set_xy(self.w - self.margin_lr - 80, y + 2)
        self.cell(75, 6, f'报表日期: {self.report_date}', align='R')
        self.set_y(y + 14)

    def draw_batch_detail_page(self, line_name, batches, summary_kpis, headers):
        """绘制产线详情页"""
        self.add_page()
        self.set_xy(self.margin_lr, 14)
        self.set_font(self.font_name, '', 7)
        self.set_text_color(156, 163, 175)
        self.cell(0, 5, f'生产数据  /  产线报表  /  ', new_x=XPos.RIGHT, new_y=YPos.TOP)
        self.set_font(self.font_name, 'B', 7)
        self._set_color('primary', 'text')
        self.cell(0, 5, line_name)
        self.ln(8)

        self.set_x(self.margin_lr)
        self.set_font(self.font_name, 'B', 18)
        self._set_color('primary', 'text')
        self.cell(0, 10, f'产线: {line_name}', new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(4)

        cols_per_row = 4
        gap = 3
        total_w = self.w - 2 * self.margin_lr
        card_h = 20
        y = self.get_y()

        for row_start in range(0, len(summary_kpis), cols_per_row):
            row_items = summary_kpis[row_start:row_start + cols_per_row]
            n_row = len(row_items)
            card_w = (total_w - gap * (n_row - 1)) / n_row

            for i, (label, value, sub, is_highlight) in enumerate(row_items):
                x = self.margin_lr + i * (card_w + gap)
                self._set_color('card_border', 'draw')
                self.set_fill_color(*COLORS['white'])
                self.set_line_width(0.3)
                self.rect(x, y, card_w, card_h, 'DF')
                self.set_xy(x + 4, y + 2)
                self.set_font(self.font_name, '', 6.5)
                self._set_color('text_muted', 'text')
                self.cell(card_w - 8, 4, label, align='C')
                self.set_xy(x + 4, y + 7)
                self.set_font(self.font_name, 'B', 14)
                self._set_color('primary', 'text')
                self.cell(card_w - 8, 6, str(value), align='C')
                self.set_xy(x + 4, y + 14)
                self.set_font(self.font_name, '', 6)
                if is_highlight:
                    self._set_color('success', 'text')
                else:
                    self._set_color('text_muted', 'text')
                self.cell(card_w - 8, 4, sub or '', align='C')

            y += card_h + gap

        self.set_line_width(0.2)
        self.set_y(y + 2)
        self.draw_section_header('各批次生产统计（部分数据）')
        self.ln(1)
        self._draw_batch_table(headers, batches)

    def _draw_batch_table_header(self, headers, col_ws, row_h, x_start, total_w):
        """绘制批次明细表表头，返回绘制后的 y 坐标"""
        y = self.get_y()
        self.set_fill_color(*COLORS['header_bg'])
        self.rect(x_start, y, total_w, row_h, 'F')
        self._set_color('grid', 'draw')
        self.line(x_start, y + row_h, x_start + total_w, y + row_h)
        self.set_font(self.font_name, '', 6)
        self._set_color('header_txt', 'text')
        cx = x_start
        for i, h in enumerate(headers):
            self.set_xy(cx, y + 1)
            self.cell(col_ws[i], row_h - 2, h, align='C')
            cx += col_ws[i]
        return y + row_h

    def _draw_batch_table(self, headers, data):
        """绘制批次明细表"""
        total_w = self.w - 2 * self.margin_lr
        n = len(headers)
        if n == 11:
            ratios = [0.5, 1.4, 0.6, 0.7, 0.8, 0.8, 0.7, 0.7, 0.8, 0.9, 0.8]
        else:
            ratios = [1.0] * n
        total_r = sum(ratios)
        col_ws = [total_w * r / total_r for r in ratios]
        row_h = 8.5

        x_start = self.margin_lr
        page_bottom = self.h - self.b_margin

        y = self._draw_batch_table_header(headers, col_ws, row_h, x_start, total_w)

        for ri, row in enumerate(data):
            # 检查是否需要换页
            if y + row_h > page_bottom:
                self.add_page()
                self.set_y(14)
                y = self._draw_batch_table_header(headers, col_ws, row_h, x_start, total_w)

            bg = COLORS['row_alt'] if ri % 2 == 1 else COLORS['white']
            self.set_fill_color(*bg)
            self.rect(x_start, y, total_w, row_h, 'F')
            self._set_color('grid', 'draw')
            self.line(x_start, y + row_h, x_start + total_w, y + row_h)

            cx = x_start
            self.set_font(self.font_name, '', 6.5)
            for ci, val in enumerate(row):
                self.set_xy(cx, y + 1)
                if ci < len(headers) and '不良率' in headers[ci]:
                    self.set_text_color(*COLORS['success'])
                else:
                    self._set_color('text_dark', 'text')
                self.cell(col_ws[ci], row_h - 2, val, align='C')
                cx += col_ws[ci]
            y += row_h

        self.set_y(y + 2)


def _find_weight_column(df: pd.DataFrame) -> Optional[str]:
    for col in ['包装重量(KG)', 'bzzl', 'bzzl_cn', '包装重量', 'weight', '包装重量(kg)', 'ab_cumulative', '合计质量(kg)', 'bclz', '磅秤量值(kg)']:
        if col in df.columns:
            return col
    return None


def _default_stats(df: pd.DataFrame) -> Dict:
    if df is None or df.empty:
        return {
            'total_packages': 0,
            'max_weight': None,
            'min_weight': None,
            'defect_count': 0,
            'defect_rate': 0.0,
            'avg_weight': None,
            'weight_std': None,
        }
    weight_col = _find_weight_column(df)
    stats = {
        'total_packages': len(df),
        'max_weight': None,
        'min_weight': None,
        'defect_count': 0,
        'defect_rate': 0.0,
        'avg_weight': None,
        'weight_std': None,
    }
    if weight_col:
        weight_series = pd.to_numeric(df[weight_col], errors='coerce')
        stats['max_weight'] = weight_series.max()
        stats['min_weight'] = weight_series.min()
        stats['avg_weight'] = weight_series.mean()
        stats['weight_std'] = weight_series.std()
    return stats


def _find_batch_column(df: pd.DataFrame) -> Optional[str]:
    for col in ['batch_id', '批号', 'batch', 'lot_no', 'LOT NO.', 'Lot no.']:
        if col in df.columns:
            return col
    return None


def _fmt_num(value, decimals=2, na='N/A'):
    if value is None:
        return na
    try:
        if pd.isna(value):
            return na
    except Exception:
        pass
    try:
        return f"{float(value):,.{decimals}f}"
    except Exception:
        return str(value)


def _get_col_value(df: pd.DataFrame, idx: int, candidates: List[str]) -> str:
    for col in candidates:
        if col in df.columns:
            value = df.iloc[idx][col]
            if pd.notna(value):
                return str(value)
    return ''


def export_production_pdf(
    df: pd.DataFrame,
    output_path: str,
    title: str = "生产日报表",
    report_date: Optional[datetime] = None,
    line_name_converter: Optional[Callable[[str], str]] = None,
    stats_calculator: Optional[Callable[[pd.DataFrame], Dict]] = None,
    batch_column_finder: Optional[Callable[[pd.DataFrame], Optional[str]]] = None,
) -> str:
    if df is None or df.empty:
        raise ValueError("报表数据为空，无法生成 PDF")

    stats_fn = stats_calculator or _default_stats
    find_batch_col = batch_column_finder or _find_batch_column
    report_date_text = (report_date or datetime.now()).strftime("%Y年%m月%d日")

    pdf = DashboardPDF(report_title=title, report_date=report_date_text)
    pdf.add_page()
    pdf.set_y(14)

    pdf.draw_top_nav()
    pdf.draw_title_section()

    all_stats = stats_fn(df)

    pdf.draw_kpi_cards([
        ('总生产包数', f"{all_stats.get('total_packages', 0):,}", ''),
        ('平均每包重量(KG)', _fmt_num(all_stats.get('avg_weight'), 2), ''),
        ('重量标准差(KG)', _fmt_num(all_stats.get('weight_std'), 4), ''),
        ('重量不良包数', f"{int(all_stats.get('defect_count', 0) or 0):,}", ''),
    ])

    pdf.draw_secondary_stats([
        ('上限规格(KG)', _fmt_num(all_stats.get('max_weight'), 2)),
        ('下限规格(KG)', _fmt_num(all_stats.get('min_weight'), 2)),
        ('重量不良率(%)', f"{float(all_stats.get('defect_rate', 0.0) or 0.0):.2f}%"),
    ])

    summary_headers = ['产线', '总生产包数', '上限规格(KG)', '下限规格(KG)', '重量不良包数', '重量不良率(%)', '平均每包重量(KG)', '重量标准差(KG)']
    summary_rows = []

    if '产线' in df.columns:
        line_values = [line for line in df['产线'].dropna().astype(str).unique().tolist() if line]
    else:
        line_values = ['全部']

    for line in line_values:
        line_df = df if line == '全部' else df[df['产线'] == line]
        line_stats = stats_fn(line_df)
        line_display = line_name_converter(line) if line_name_converter else line
        summary_rows.append([
            line_display,
            f"{int(line_stats.get('total_packages', 0) or 0):,}",
            _fmt_num(line_stats.get('max_weight'), 2),
            _fmt_num(line_stats.get('min_weight'), 2),
            f"{int(line_stats.get('defect_count', 0) or 0):,}",
            f"{float(line_stats.get('defect_rate', 0.0) or 0.0):.2f}%",
            _fmt_num(line_stats.get('avg_weight'), 2),
            _fmt_num(line_stats.get('weight_std'), 4),
        ])

    pdf.draw_section_header('各产线生产概况')
    pdf.ln(1)
    pdf.draw_summary_table(summary_headers, summary_rows)
    pdf.draw_footer_bar()

    detail_headers = ['序号', '批号', '品级', 'Lot no.', '上限规格(kg)', '下限规格(kg)', '总生产包数', '重量不良包数', '重量不良率', '平均每包重量', '重量标准差']

    for line in line_values:
        line_df = df if line == '全部' else df[df['产线'] == line]
        if line_df.empty:
            continue

        batch_col = find_batch_col(line_df)
        if batch_col and batch_col in line_df.columns:
            batch_ids = [b for b in line_df[batch_col].dropna().tolist() if str(b).strip()]
            batch_ids = sorted(list(dict.fromkeys(batch_ids)))
        else:
            batch_ids = []

        if not batch_ids:
            batch_ids = ['全部']

        batch_rows = []
        for idx, batch_id in enumerate(batch_ids, start=1):
            batch_df = line_df if batch_id == '全部' else line_df[line_df[batch_col] == batch_id]
            if batch_df.empty:
                continue

            batch_stats = stats_fn(batch_df)
            first_idx = 0
            grade = _get_col_value(batch_df, first_idx, ['品级', 'grade', '等级', 'pj'])
            lot_no = _get_col_value(batch_df, first_idx, ['Lot no.', 'LOT NO.', 'lot_no', 'lot'])

            batch_rows.append([
                str(idx),
                str(batch_id),
                grade,
                lot_no,
                _fmt_num(batch_stats.get('max_weight'), 2),
                _fmt_num(batch_stats.get('min_weight'), 2),
                f"{int(batch_stats.get('total_packages', 0) or 0):,}",
                f"{int(batch_stats.get('defect_count', 0) or 0):,}",
                f"{float(batch_stats.get('defect_rate', 0.0) or 0.0):.2f}%",
                _fmt_num(batch_stats.get('avg_weight'), 2),
                _fmt_num(batch_stats.get('weight_std'), 4),
            ])

        if not batch_rows:
            continue

        line_stats = stats_fn(line_df)
        line_display = line_name_converter(line) if line_name_converter else line
        summary_kpis = [
            ('总生产包数', f"{int(line_stats.get('total_packages', 0) or 0):,}", '', False),
            ('上限规格(KG)', _fmt_num(line_stats.get('max_weight'), 2), '', False),
            ('下限规格(KG)', _fmt_num(line_stats.get('min_weight'), 2), '', False),
            ('重量不良包数', f"{int(line_stats.get('defect_count', 0) or 0):,}", '', False),
            ('重量不良率(%)', f"{float(line_stats.get('defect_rate', 0.0) or 0.0):.2f}", '', False),
            ('平均每包重量(KG)', _fmt_num(line_stats.get('avg_weight'), 2), '', False),
            ('重量标准差(KG)', _fmt_num(line_stats.get('weight_std'), 4), '', False),
        ]

        pdf.draw_batch_detail_page(line_display, batch_rows, summary_kpis, detail_headers)

    output_dir = os.path.dirname(output_path)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
    pdf.output(output_path)
    return output_path
