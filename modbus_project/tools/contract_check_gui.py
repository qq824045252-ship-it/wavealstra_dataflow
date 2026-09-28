#!/usr/bin/env python3
"""系统契约对齐检查 GUI（PyQt6）

功能：
  - 导入 Modbus / FastAPI JSON
  - 按设备查看寄存器：地址、名称、备注(description/note)、类型
  - 对照 FastAPI 列配置，标出匹配 / 仅采集有 / 仅 FastAPI 有
  - 汇总 ERROR/WARN 差异列表

只读，不修改配置文件。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QBrush, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QTableWidget,
    QTableWidgetItem,
    QSplitter,
    QGroupBox,
    QTextEdit,
    QHeaderView,
    QMessageBox,
    QAbstractItemView,
    QComboBox,
    QTabWidget,
    QStatusBar,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
MODBUS_ROOT = REPO_ROOT / "ModbusToDB"
FASTAPI_ROOT = REPO_ROOT / "Fastapi"
TOOLS_DIR = Path(__file__).resolve().parent

if str(MODBUS_ROOT) not in sys.path:
    sys.path.insert(0, str(MODBUS_ROOT))
if str(MODBUS_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(MODBUS_ROOT / "tools"))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

DEFAULT_MODBUS = MODBUS_ROOT / "modbus_config.json"
DEFAULT_FASTAPI = FASTAPI_ROOT / "db_query_config.json"

# 状态底色（浅底）+ 深色字：兼容系统暗色主题（否则前景随主题变浅，叠在浅绿/粉上会看不清）
COLOR_OK = QColor(198, 239, 206)          # 绿：两侧都有
COLOR_ONLY_MODBUS = QColor(255, 224, 178)  # 橙：仅采集
COLOR_ONLY_API = QColor(187, 222, 251)     # 蓝：仅 FastAPI
COLOR_ERROR = QColor(255, 205, 210)        # 红：严重缺失
COLOR_INFO = QColor(238, 238, 238)         # 灰：信息/TAG
COLOR_TEXT = QColor(20, 20, 20)            # 着色单元格统一深色字
COLOR_LIST_SELECT_BG = QColor(25, 118, 210)
COLOR_LIST_SELECT_FG = QColor(255, 255, 255)

ALIAS_DEFAULT = {"pbp1": "pbp"}


def style_item(item: QTableWidgetItem, bg: QColor, fg: QColor = COLOR_TEXT) -> QTableWidgetItem:
    """设置单元格底色与前景色，避免暗色主题下字色被主题盖成浅色。"""
    item.setBackground(QBrush(bg))
    item.setForeground(QBrush(fg))
    return item


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def try_import_cfc():
    try:
        import check_field_consistency as cfc
        return cfc
    except Exception:
        return None


def derive_field_names(register: dict) -> List[str]:
    """根据寄存器配置推导入库字段名（与 database.build_tdengine_fields 尽量一致）。"""
    try:
        from modbus_collector.utils import clean_field_name
        from modbus_collector.database import build_tdengine_fields
    except Exception:
        name = str(register.get("name") or f"reg_{register.get('address')}")
        return [name]

    # 单寄存器临时列表 + 无批号
    fields_sql = build_tdengine_fields([register], None)
    if not fields_sql.strip():
        return [clean_field_name(str(register.get("name") or "reg"))]
    return [part.strip().split()[0] for part in fields_sql.split(",") if part.strip()]


def fastapi_columns_map(fastapi_cfg: dict) -> Dict[str, Dict[str, dict]]:
    """sub_table -> { col_name: col_dict }"""
    out: Dict[str, Dict[str, dict]] = {}
    for table in fastapi_cfg.get("tables", []):
        st = table.get("sub_table")
        if not st:
            continue
        cols = {}
        for c in table.get("columns", []):
            n = c.get("name")
            if n:
                cols[n] = c
        out[st] = cols
    return out


def resolve_api_table(sub_table: str, aliases: dict, fastapi_cols: dict) -> str:
    key = aliases.get(sub_table, sub_table)
    if key in fastapi_cols:
        return key
    return key


class ContractCheckWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("系统契约对齐检查 - 寄存器 / 字段差异")
        self.resize(1280, 800)

        self.modbus_cfg: Optional[dict] = None
        self.fastapi_cfg: Optional[dict] = None
        self.aliases = dict(ALIAS_DEFAULT)
        self.devices: List[dict] = []
        self.fastapi_cols: Dict[str, Dict[str, dict]] = {}
        self.mapping: Dict[str, str] = {}

        self._build_ui()
        self._try_load_defaults()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # --- 文件选择 ---
        file_box = QGroupBox("配置文件（JSON）")
        file_layout = QVBoxLayout(file_box)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("采集 Modbus:"))
        self.modbus_path_edit = QLineEdit(str(DEFAULT_MODBUS))
        row1.addWidget(self.modbus_path_edit, 1)
        btn_m = QPushButton("浏览…")
        btn_m.clicked.connect(self._browse_modbus)
        row1.addWidget(btn_m)
        file_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("FastAPI 查询:"))
        self.fastapi_path_edit = QLineEdit(str(DEFAULT_FASTAPI))
        row2.addWidget(self.fastapi_path_edit, 1)
        btn_f = QPushButton("浏览…")
        btn_f.clicked.connect(self._browse_fastapi)
        row2.addWidget(btn_f)
        file_layout.addLayout(row2)

        row3 = QHBoxLayout()
        self.btn_load = QPushButton("加载并对比")
        self.btn_load.setStyleSheet(
            "QPushButton { background:#1976D2; color:white; font-weight:bold; padding:6px 16px; }"
        )
        self.btn_load.clicked.connect(self.load_and_compare)
        row3.addWidget(self.btn_load)
        self.btn_export = QPushButton("导出差异报告…")
        self.btn_export.clicked.connect(self.export_report)
        row3.addWidget(self.btn_export)
        row3.addStretch()
        self.summary_label = QLabel("尚未加载")
        row3.addWidget(self.summary_label)
        file_layout.addLayout(row3)

        # 图例 + P3 约定提示
        legend = QLabel(
            "图例：  "
            "<span style='background:#c6efce;color:#141414;padding:2px 8px;'>两侧都有(技术键)</span>  "
            "<span style='background:#ffe0b2;color:#141414;padding:2px 8px;'>仅采集有</span>  "
            "<span style='background:#bbdefb;color:#141414;padding:2px 8px;'>仅 FastAPI 有</span>  "
            "<span style='background:#ffcdd2;color:#141414;padding:2px 8px;'>技术键缺失/错误</span><br/>"
            "<b>P3 约定</b>：<code>name</code>=稳定技术键（入库列）；"
            "<code>description/note</code>=备注；"
            "FastAPI <code>custom_name</code>=显示名（可改，与 description 不同不算错误）。"
            "详见 ModbusToDB/配置与字段命名约定.md"
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setWordWrap(True)
        file_layout.addWidget(legend)
        root.addWidget(file_box)

        # --- 主体 ---
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左：设备列表
        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.addWidget(QLabel("设备 / 子表"))
        self.device_list = QListWidget()
        self.device_list.currentRowChanged.connect(self._on_device_selected)
        left_l.addWidget(self.device_list)
        splitter.addWidget(left)

        # 右：Tabs
        right = QTabWidget()

        # Tab1 寄存器对照
        tab_reg = QWidget()
        tab_reg_l = QVBoxLayout(tab_reg)
        self.device_info = QLabel("")
        self.device_info.setWordWrap(True)
        tab_reg_l.addWidget(self.device_info)

        self.reg_table = QTableWidget(0, 10)
        self.reg_table.setHorizontalHeaderLabels(
            [
                "地址",
                "技术键 name",
                "备注 description",
                "note",
                "类型",
                "入库字段(键)",
                "FastAPI 列(键)",
                "显示名 custom_name",
                "键状态",
                "显示名备注",
            ]
        )
        self.reg_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self.reg_table.horizontalHeader().setStretchLastSection(True)
        self.reg_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.reg_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.reg_table.setAlternatingRowColors(False)
        self._apply_readable_table_style(self.reg_table)
        tab_reg_l.addWidget(self.reg_table)
        right.addTab(tab_reg, "寄存器 ↔ 字段对照")

        # Tab2 FastAPI 仅有
        tab_api = QWidget()
        tab_api_l = QVBoxLayout(tab_api)
        tab_api_l.addWidget(
            QLabel("当前子表在 FastAPI 中配置、但采集未生成的列（可能是历史列/TAG/隐藏列）")
        )
        self.api_only_table = QTableWidget(0, 4)
        self.api_only_table.setHorizontalHeaderLabels(
            ["列 name", "custom_name", "visible", "说明"]
        )
        self.api_only_table.horizontalHeader().setStretchLastSection(True)
        self.api_only_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._apply_readable_table_style(self.api_only_table)
        tab_api_l.addWidget(self.api_only_table)
        right.addTab(tab_api, "仅 FastAPI 有")

        # Tab3 汇总问题
        tab_sum = QWidget()
        tab_sum_l = QVBoxLayout(tab_sum)
        filt = QHBoxLayout()
        filt.addWidget(QLabel("级别:"))
        self.level_filter = QComboBox()
        self.level_filter.addItems(["全部", "ERROR", "WARN", "INFO"])
        self.level_filter.currentTextChanged.connect(self._refresh_issue_table)
        filt.addWidget(self.level_filter)
        filt.addStretch()
        tab_sum_l.addLayout(filt)
        self.issue_table = QTableWidget(0, 4)
        self.issue_table.setHorizontalHeaderLabels(["级别", "类别", "对象", "说明"])
        self.issue_table.horizontalHeader().setStretchLastSection(True)
        self.issue_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.issue_table.setSortingEnabled(True)
        self._apply_readable_table_style(self.issue_table)
        tab_sum_l.addWidget(self.issue_table)
        right.addTab(tab_sum, "汇总差异")

        # Tab4 日志
        tab_log = QWidget()
        tab_log_l = QVBoxLayout(tab_log)
        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        tab_log_l.addWidget(self.log_edit)
        right.addTab(tab_log, "日志")

        splitter.addWidget(right)
        splitter.setSizes([280, 1000])
        root.addWidget(splitter, 1)

        self.setStatusBar(QStatusBar())
        self._all_issues: List[Tuple[str, str, str, str]] = []
        self._apply_list_style(self.device_list)

    @staticmethod
    def _apply_readable_table_style(table: QTableWidget) -> None:
        """表格在暗色系统主题下仍用深色字 + 清晰网格。"""
        table.setStyleSheet(
            """
            QTableWidget {
                background-color: #fafafa;
                color: #141414;
                gridline-color: #bdbdbd;
                outline: none;
            }
            QTableWidget::item {
                color: #141414;
                padding: 2px;
            }
            QTableWidget::item:selected {
                background-color: #1976d2;
                color: #ffffff;
            }
            QHeaderView::section {
                background-color: #eceff1;
                color: #212121;
                padding: 4px;
                border: 1px solid #b0bec5;
                font-weight: bold;
            }
            """
        )

    @staticmethod
    def _apply_list_style(lst: QListWidget) -> None:
        lst.setStyleSheet(
            """
            QListWidget {
                background-color: #fafafa;
                color: #141414;
            }
            QListWidget::item {
                color: #141414;
                padding: 4px;
            }
            QListWidget::item:selected {
                background-color: #1976d2;
                color: #ffffff;
            }
            """
        )

    def log(self, msg: str) -> None:
        self.log_edit.append(msg)
        self.statusBar().showMessage(msg, 5000)

    def _browse_modbus(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择采集配置 JSON", str(MODBUS_ROOT), "JSON (*.json)"
        )
        if path:
            self.modbus_path_edit.setText(path)

    def _browse_fastapi(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 FastAPI db_query_config JSON", str(FASTAPI_ROOT), "JSON (*.json)"
        )
        if path:
            self.fastapi_path_edit.setText(path)

    def _try_load_defaults(self) -> None:
        if DEFAULT_MODBUS.exists() and DEFAULT_FASTAPI.exists():
            self.load_and_compare()

    def load_and_compare(self) -> None:
        m_path = Path(self.modbus_path_edit.text().strip())
        f_path = Path(self.fastapi_path_edit.text().strip())
        if not m_path.exists():
            QMessageBox.warning(self, "错误", f"采集配置不存在:\n{m_path}")
            return
        if not f_path.exists():
            QMessageBox.warning(self, "错误", f"FastAPI 配置不存在:\n{f_path}")
            return
        try:
            self.modbus_cfg = load_json(m_path)
            self.fastapi_cfg = load_json(f_path)
        except Exception as e:
            QMessageBox.critical(self, "解析失败", str(e))
            return

        self.devices = list(self.modbus_cfg.get("devices") or [])
        self.fastapi_cols = fastapi_columns_map(self.fastapi_cfg)
        self.mapping = dict(self.fastapi_cfg.get("line_to_sub_table_mapping") or {})
        self.aliases = dict(ALIAS_DEFAULT)

        self.device_list.clear()
        cfc = try_import_cfc()
        for i, dev in enumerate(self.devices):
            name = dev.get("device_name") or f"设备{i+1}"
            ip = dev.get("ip", "?")
            port = dev.get("port", "?")
            sub = "?"
            if cfc:
                try:
                    sub = cfc.get_device_table_name(dev) if hasattr(cfc, "get_device_table_name") else self._table_name(dev)
                except Exception:
                    sub = self._table_name(dev)
            else:
                sub = self._table_name(dev)
            api = self.aliases.get(sub, sub)
            n_reg = len(dev.get("registers") or [])
            label = f"{name}  |  {ip}:{port}  |  表:{sub}"
            if api != sub:
                label += f"→{api}"
            label += f"  |  {n_reg} 寄存器"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setForeground(QBrush(COLOR_TEXT))
            # 标色：无 FastAPI 表则橙
            if api not in self.fastapi_cols:
                item.setBackground(QBrush(COLOR_ONLY_MODBUS))
            else:
                item.setBackground(QBrush(QColor(250, 250, 250)))
            self.device_list.addItem(item)

        self._run_full_check(m_path, f_path)
        self.log(f"已加载采集: {m_path.name} ({len(self.devices)} 设备)")
        self.log(f"已加载 FastAPI: {f_path.name} ({len(self.fastapi_cols)} 表)")
        if self.device_list.count():
            self.device_list.setCurrentRow(0)

    def _table_name(self, dev: dict) -> str:
        try:
            from modbus_collector.database import get_device_table_name
            return get_device_table_name(dev)
        except Exception:
            ip = str(dev.get("ip", "0.0.0.0")).replace(".", "_")
            return f"d_{ip}_{dev.get('port', 502)}".lower()

    def _run_full_check(self, m_path: Path, f_path: Path) -> None:
        self._all_issues = []
        # 调用 CLI 契约检查逻辑（不写文件）
        try:
            import check_system_contract as csc

            rep = csc.Report()
            fastapi_cfg = load_json(f_path)
            mapping, _ = csc.check_mapping_and_tables(fastapi_cfg, rep)
            csc.check_modbus_vs_fastapi_fields(m_path, f_path, rep)
            # 前端可选
            if (csc.DEFAULT_PRODUCTION_LINES_TS).exists():
                csc.check_frontend_lines(
                    mapping,
                    csc.DEFAULT_PRODUCTION_LINES_TS,
                    csc.DEFAULT_PRODUCTION_API_TS,
                    rep,
                )
            if csc.DEFAULT_THRESHOLD_DIR.exists():
                csc.check_thresholds(mapping, csc.DEFAULT_THRESHOLD_DIR, rep)
            if csc.DEFAULT_REPORT.exists():
                csc.check_report_config(mapping, csc.DEFAULT_REPORT, rep)

            for it in rep.issues:
                self._all_issues.append((it.level, it.category, it.subject, it.message))
            self.summary_label.setText(
                f"ERROR={rep.error_count}  WARN={rep.warn_count}  共 {len(rep.issues)} 条"
            )
            if rep.error_count:
                self.summary_label.setStyleSheet("color:#c62828; font-weight:bold;")
            elif rep.warn_count:
                self.summary_label.setStyleSheet("color:#ef6c00; font-weight:bold;")
            else:
                self.summary_label.setStyleSheet("color:#2e7d32; font-weight:bold;")
        except Exception as e:
            self.log(f"完整契约检查失败（寄存器对照仍可用）: {e}")
            self.summary_label.setText(f"检查部分失败: {e}")

        self._refresh_issue_table()

    def _refresh_issue_table(self) -> None:
        level = self.level_filter.currentText()
        rows = self._all_issues
        if level != "全部":
            rows = [r for r in rows if r[0] == level]
        self.issue_table.setRowCount(0)
        self.issue_table.setSortingEnabled(False)
        for level_s, cat, sub, msg in rows:
            r = self.issue_table.rowCount()
            self.issue_table.insertRow(r)
            items = [
                QTableWidgetItem(level_s),
                QTableWidgetItem(cat),
                QTableWidgetItem(sub),
                QTableWidgetItem(msg),
            ]
            color = COLOR_INFO
            if level_s == "ERROR":
                color = COLOR_ERROR
            elif level_s == "WARN":
                color = COLOR_ONLY_MODBUS
            for c, it in enumerate(items):
                style_item(it, color)
                self.issue_table.setItem(r, c, it)
        self.issue_table.setSortingEnabled(True)
        self.issue_table.resizeColumnsToContents()

    def _on_device_selected(self, row: int) -> None:
        if row < 0 or not self.devices:
            return
        item = self.device_list.item(row)
        if not item:
            return
        idx = item.data(Qt.ItemDataRole.UserRole)
        if idx is None or idx >= len(self.devices):
            return
        self._fill_device(self.devices[idx])

    def _fill_device(self, dev: dict) -> None:
        name = dev.get("device_name", "")
        ip, port = dev.get("ip"), dev.get("port")
        sub = self._table_name(dev)
        api = resolve_api_table(sub, self.aliases, self.fastapi_cols)
        desc = dev.get("description") or ""
        loc = dev.get("location") or ""
        n = len(dev.get("registers") or [])
        has_api = api in self.fastapi_cols
        map_hint = ""
        for ln, st in self.mapping.items():
            if st == api:
                map_hint = f"  |  产线映射: {ln}"
                break

        self.device_info.setText(
            f"<b>{name}</b>  {ip}:{port}  |  采集子表: <code>{sub}</code>  "
            f"→ FastAPI: <code>{api}</code>"
            f"{' ✅' if has_api else ' ⚠️ 无 tables 条目'}"
            f"{map_hint}<br/>"
            f"位置: {loc}  说明: {desc}  寄存器数: {n}"
        )

        api_cols = self.fastapi_cols.get(api, {})
        registers = dev.get("registers") or []

        # 收集采集侧所有入库字段
        modbus_fields: Set[str] = set()
        reg_rows: List[dict] = []
        for reg in registers:
            fields = derive_field_names(reg)
            modbus_fields.update(fields)
            statuses = []
            api_names = []
            customs = []
            display_notes = []
            desc = str(reg.get("description") or "").strip()
            for fn in fields:
                if fn in api_cols:
                    statuses.append("匹配")
                    api_names.append(fn)
                    cn = str(api_cols[fn].get("custom_name") or "")
                    customs.append(cn)
                    if cn and desc and cn != desc and desc not in cn and cn not in desc:
                        display_notes.append(f"{fn}: 显示名≠备注(允许)")
                    else:
                        display_notes.append("")
                else:
                    statuses.append("仅采集")
                    api_names.append("—")
                    customs.append("")
                    display_notes.append("")
            # 聚合状态（技术键）
            if all(s == "匹配" for s in statuses):
                status = "键匹配"
            elif any(s == "匹配" for s in statuses):
                status = "键部分匹配"
            else:
                status = "仅采集有键"

            reg_rows.append(
                {
                    "address": reg.get("address"),
                    "name": reg.get("name", ""),
                    "description": reg.get("description") or "",
                    "note": reg.get("note") or "",
                    "type": reg.get("type", ""),
                    "fields": ", ".join(fields),
                    "api_cols": ", ".join(api_names),
                    "customs": ", ".join(customs),
                    "status": status,
                    "display_note": "; ".join(x for x in display_notes if x) or "—",
                }
            )

        self.reg_table.setRowCount(0)
        for row in reg_rows:
            r = self.reg_table.rowCount()
            self.reg_table.insertRow(r)
            values = [
                str(row["address"]),
                str(row["name"]),
                str(row["description"]),
                str(row["note"]),
                str(row["type"]),
                str(row["fields"]),
                str(row["api_cols"]),
                str(row["customs"]),
                str(row["status"]),
                str(row["display_note"]),
            ]
            if row["status"] == "键匹配":
                bg = COLOR_OK
            elif row["status"] == "键部分匹配":
                bg = COLOR_ONLY_MODBUS
            else:
                bg = COLOR_ERROR if has_api else COLOR_ONLY_MODBUS

            for c, val in enumerate(values):
                it = QTableWidgetItem(val)
                style_item(it, bg)
                if c in (1, 2, 3, 7, 9):
                    it.setToolTip(val)
                self.reg_table.setItem(r, c, it)

        self.reg_table.resizeColumnsToContents()
        # 备注列宽一点
        self.reg_table.setColumnWidth(2, max(120, self.reg_table.columnWidth(2)))
        self.reg_table.setColumnWidth(3, max(100, self.reg_table.columnWidth(3)))

        # FastAPI only
        only_api = sorted(set(api_cols.keys()) - modbus_fields)
        # 去掉常见 TAG
        tags = {
            "device_id",
            "ip_addr",
            "port_num",
            "device_name",
            "device_type",
            "location",
            "description",
            "manufacturer",
            "model",
            "protocol",
            "group_name",
        }
        self.api_only_table.setRowCount(0)
        for col_name in only_api:
            meta = api_cols[col_name]
            r = self.api_only_table.rowCount()
            self.api_only_table.insertRow(r)
            note = "TAG/设备属性" if col_name in tags else "历史或未在当前采集配置中生成"
            vals = [
                col_name,
                str(meta.get("custom_name") or ""),
                str(meta.get("visible", True)),
                note,
            ]
            bg = COLOR_INFO if col_name in tags else COLOR_ONLY_API
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                style_item(it, bg)
                self.api_only_table.setItem(r, c, it)
        self.api_only_table.resizeColumnsToContents()

        miss = sum(1 for x in reg_rows if x["status"] != "键匹配")
        self.log(
            f"设备 {name}: 寄存器 {len(reg_rows)}, 技术键非完全匹配 {miss}, "
            f"仅 FastAPI 列 {len(only_api)} (含 TAG)"
        )

    def export_report(self) -> None:
        if not self._all_issues and not self.devices:
            QMessageBox.information(self, "提示", "请先加载配置")
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出报告",
            str(REPO_ROOT / "tools" / "reports" / "contract_gui_report.md"),
            "Markdown (*.md);;Text (*.txt)",
        )
        if not path:
            return
        lines = [
            "# 系统契约对齐报告（GUI 导出）",
            "",
            f"- 采集: `{self.modbus_path_edit.text()}`",
            f"- FastAPI: `{self.fastapi_path_edit.text()}`",
            "",
            "## 汇总问题",
            "",
        ]
        for level, cat, sub, msg in self._all_issues:
            lines.append(f"- **[{level}]** [{cat}] `{sub}`: {msg}")

        lines.append("")
        lines.append("## 各设备寄存器差异摘要")
        lines.append("")
        for dev in self.devices:
            sub = self._table_name(dev)
            api = resolve_api_table(sub, self.aliases, self.fastapi_cols)
            api_cols = set(self.fastapi_cols.get(api, {}).keys())
            regs = dev.get("registers") or []
            only_m = []
            for reg in regs:
                for fn in derive_field_names(reg):
                    if fn not in api_cols:
                        only_m.append(
                            f"{reg.get('address')} {reg.get('name')} "
                            f"({reg.get('description') or ''}) → `{fn}`"
                        )
            lines.append(f"### {dev.get('device_name')} (`{sub}`→`{api}`)")
            if only_m:
                lines.append("仅采集有：")
                for x in only_m:
                    lines.append(f"- {x}")
            else:
                lines.append("- 寄存器派生字段均在 FastAPI 中找到（或无 API 表）")
            lines.append("")

        Path(path).write_text("\n".join(lines), encoding="utf-8")
        QMessageBox.information(self, "完成", f"已导出:\n{path}")
        self.log(f"已导出报告: {path}")


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    # 强制偏亮的应用级文字色，避免 Win11 暗色主题把默认字改成浅灰
    app.setStyleSheet(
        """
        QWidget { color: #e8e8e8; }
        QGroupBox { font-weight: bold; }
        QLineEdit, QComboBox, QTextEdit {
            background-color: #2b2b2b;
            color: #f0f0f0;
            border: 1px solid #555;
            padding: 3px;
        }
        QPushButton {
            padding: 5px 12px;
        }
        QLabel { color: #e8e8e8; }
        """
    )
    win = ContractCheckWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
