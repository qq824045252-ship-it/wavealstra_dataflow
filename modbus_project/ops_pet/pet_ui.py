"""PyQt6 悬浮像素猫 + 托盘 + 详情页 + 配置。"""

from __future__ import annotations

import copy
import logging
import math
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QDate, QPoint, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont, QIcon, QPainter
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .config import (
    load_raw_config,
    logs_dir,
    parse_config,
    pick_log_in_directory,
    resolve_stats_db_path,
    save_config,
)
from .ai_diag_export import (
    build_ai_diag_pack,
    export_diag_files,
    pack_to_json,
    pack_to_markdown,
)
from .lifecycle import LifecycleEvent, LifecycleMonitor, open_lifecycle_dir
from .log_ingest import business_day, create_ingestor
from .models import HealthLevel, PetMood, Snapshot, TargetRuntime
from .pet_draw import (
    _draw_status_chip,
    assets_dir,
    make_pet_icon,
    mood_label_color,
    mood_status_text,
    mood_title,
    paint_companion,
    render_pet_pixmap,
)
from .state_machine import HealthMonitor
from .stats_store import StatsStore
from .toast import ToastManager

logger = logging.getLogger("ops_pet.ui")

# 对齐参考 mockup：猫 + 气泡 + 底部状态条（略加宽加高，保证中文可读）
PET_W = 128
PET_H = 148
CHAR_H = 108
STATUS_CHIP_H = 22

LEVEL_COLOR = {
    HealthLevel.OK: "#22c55e",
    HealthLevel.WARN: "#eab308",
    HealthLevel.FAIL: "#ef4444",
    HealthLevel.UNKNOWN: "#94a3b8",
}


def _fmt_ts(ts: float) -> str:
    if not ts:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


class PetBubble(QWidget):
    """可拖拽的复古像素猫桌宠。"""

    double_clicked = pyqtSignal()
    moved = pyqtSignal()
    context_menu_at = pyqtSignal(QPoint)

    def __init__(self, always_on_top: bool = True):
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(PET_W, PET_H)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._emit_context_menu)

        self._mood = PetMood.SLEEPY
        self._summary = "启动中…"
        self._drag_pos: QPoint | None = None
        self._alert_flash = False
        self._phase = 0.0

        self.setToolTip("运维像素猫 · 双击详情 · 右键配置")

        self._anim = QTimer(self)
        self._anim.setInterval(40)
        self._anim.timeout.connect(self._tick_anim)
        self._anim.start()

    def _emit_context_menu(self, pos: QPoint) -> None:
        self.context_menu_at.emit(self.mapToGlobal(pos))

    def apply_mood(self, mood: PetMood, summary: str) -> None:
        self._mood = mood
        self._summary = summary
        self.setToolTip(f"{mood_title(mood)} · {summary}")
        self.update()

    def set_alert_flash(self, on: bool) -> None:
        self._alert_flash = on
        self.update()

    def tick_blink(self) -> None:
        self.update()

    def _tick_anim(self) -> None:
        self._phase = (self._phase + 0.08) % (math.pi * 2)
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        # 角色区
        char_rect = QRectF(2, 0, PET_W - 4, CHAR_H)
        paint_companion(
            p,
            char_rect,
            self._mood,
            phase=self._phase,
            alert_flash=self._alert_flash,
        )

        # 底部状态条：更宽更高，中文清晰
        chip = QRectF(6, PET_H - STATUS_CHIP_H - 4, PET_W - 12, STATUS_CHIP_H)
        _draw_status_chip(p, chip, self._mood)
        p.end()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        self._drag_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.moved.emit()
        event.accept()

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        self.double_clicked.emit()
        event.accept()


class _LogPathRow(QWidget):
    """单目标：路径输入 + 选文件 + 选目录。"""

    def __init__(self, target_id: str, target_name: str, paths: list[str], parent=None):
        super().__init__(parent)
        self.target_id = target_id
        self.target_name = target_name
        self._fallback_paths = list(paths[1:]) if len(paths) > 1 else []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(4)

        title = QLabel(f"<b>{target_name}</b>  <span style='color:#64748b'>({target_id})</span>")
        layout.addWidget(title)

        row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("日志文件路径，或日志所在目录…")
        self.path_edit.setText(paths[0] if paths else "")
        self.path_edit.setMinimumWidth(320)
        row.addWidget(self.path_edit, stretch=1)

        btn_file = QPushButton("选文件…")
        btn_file.setFixedWidth(72)
        btn_file.clicked.connect(self._pick_file)
        row.addWidget(btn_file)

        btn_dir = QPushButton("选目录…")
        btn_dir.setFixedWidth(72)
        btn_dir.clicked.connect(self._pick_dir)
        row.addWidget(btn_dir)

        btn_clear = QPushButton("清空")
        btn_clear.setFixedWidth(48)
        btn_clear.clicked.connect(lambda: self.path_edit.clear())
        row.addWidget(btn_clear)

        layout.addLayout(row)
        hint = QLabel("打包部署时请选 exe 旁的 logs 目录，或直接选 .log 文件。")
        hint.setStyleSheet("color: #94a3b8; font-size: 11px;")
        layout.addWidget(hint)

    def _start_dir(self) -> str:
        cur = self.path_edit.text().strip()
        if cur:
            p = Path(cur)
            if p.is_file():
                return str(p.parent)
            if p.is_dir():
                return str(p)
            if p.parent.is_dir():
                return str(p.parent)
        return str(Path.cwd())

    def _pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            f"选择 {self.target_name} 日志文件",
            self._start_dir(),
            "日志 (*.log *.txt);;所有文件 (*.*)",
        )
        if path:
            self.path_edit.setText(str(Path(path).resolve()))

    def _pick_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self,
            f"选择 {self.target_name} 日志目录",
            self._start_dir(),
        )
        if not directory:
            return
        picked = pick_log_in_directory(Path(directory), self.target_id)
        if picked is None:
            self.path_edit.setText(str(Path(directory).resolve()))
            QMessageBox.information(
                self,
                "已设置目录",
                f"目录内暂未找到 .log 文件，已保存目录路径：\n{directory}\n"
                "宠物会在该目录（及 logs 子目录）中自动查找最新日志。",
            )
        else:
            self.path_edit.setText(str(picked))
            if picked.is_dir():
                QMessageBox.information(
                    self,
                    "已设置目录",
                    f"已使用目录：\n{picked}\n将自动匹配其中的日志文件。",
                )
            else:
                QMessageBox.information(
                    self,
                    "已匹配日志",
                    f"在目录中找到：\n{picked}",
                )

    def primary_path(self) -> str:
        return self.path_edit.text().strip()

    def all_paths(self) -> list[str]:
        primary = self.primary_path()
        out: list[str] = []
        if primary:
            out.append(primary)
        for p in self._fallback_paths:
            if p and p not in out:
                out.append(p)
        return out


class ConfigDialog(QDialog):
    """右键 / 托盘打开的配置窗口：日志路径 + 常用选项。"""

    def __init__(self, config_path: Path, parent=None):
        super().__init__(parent)
        self.config_path = Path(config_path)
        self.setWindowTitle("运维宠物 · 配置")
        self.resize(640, 520)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        root = QVBoxLayout(self)
        tip = QLabel(
            "可手动指定各软件日志文件或目录（打包后日志常在 exe 同级）。"
            "保存后立即生效，无需重启宠物。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet("color: #334155; padding: 4px;")
        root.addWidget(tip)

        # 通用选项
        gen = QGroupBox("通用")
        gen_form = QFormLayout(gen)
        self.spin_poll = QSpinBox()
        self.spin_poll.setRange(5, 300)
        self.spin_poll.setSuffix(" 秒")
        self.chk_sound = QCheckBox("告警时蜂鸣")
        self.chk_top = QCheckBox("宠物窗口置顶")
        self.chk_show = QCheckBox("启动时显示宠物")
        gen_form.addRow("巡检间隔", self.spin_poll)
        gen_form.addRow(self.chk_sound)
        gen_form.addRow(self.chk_top)
        gen_form.addRow(self.chk_show)
        root.addWidget(gen)

        # 日志路径滚动区
        log_box = QGroupBox("业务日志路径（手动选择）")
        log_layout = QVBoxLayout(log_box)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        self._log_rows_layout = QVBoxLayout(inner)
        self._log_rows_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._log_rows: list[_LogPathRow] = []
        scroll.setWidget(inner)
        log_layout.addWidget(scroll)
        root.addWidget(log_box, stretch=1)

        cfg_label = QLabel(f"配置文件：{self.config_path}")
        cfg_label.setStyleSheet("color: #94a3b8; font-size: 11px;")
        cfg_label.setWordWrap(True)
        root.addWidget(cfg_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._raw: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        try:
            self._raw, _ = load_raw_config(self.config_path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "读取配置失败", str(exc))
            self._raw = {}
            return

        self.spin_poll.setValue(int(self._raw.get("poll_interval_sec", 15)))
        self.chk_sound.setChecked(bool(self._raw.get("sound", True)))
        self.chk_top.setChecked(bool(self._raw.get("always_on_top", True)))
        self.chk_show.setChecked(bool(self._raw.get("show_on_start", True)))

        # 清空旧行
        while self._log_rows_layout.count():
            item = self._log_rows_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._log_rows.clear()

        targets = self._raw.get("targets") or []
        for item in targets:
            if not isinstance(item, dict):
                continue
            tid = str(item.get("id") or "")
            name = str(item.get("name") or tid)
            if not tid:
                continue
            log = item.get("log") if isinstance(item.get("log"), dict) else {}
            paths = []
            if log:
                raw_paths = log.get("paths") or log.get("path") or []
                if isinstance(raw_paths, str):
                    paths = [raw_paths]
                elif isinstance(raw_paths, list):
                    paths = [str(x) for x in raw_paths if str(x).strip()]
            row = _LogPathRow(tid, name, paths)
            self._log_rows.append(row)
            self._log_rows_layout.addWidget(row)

        if not self._log_rows:
            self._log_rows_layout.addWidget(QLabel("当前配置没有监控目标。"))

    def _on_save(self) -> None:
        data = copy.deepcopy(self._raw) if self._raw else {}
        data["poll_interval_sec"] = int(self.spin_poll.value())
        data["sound"] = self.chk_sound.isChecked()
        data["always_on_top"] = self.chk_top.isChecked()
        data["show_on_start"] = self.chk_show.isChecked()

        by_id = {row.target_id: row for row in self._log_rows}
        targets = data.get("targets") or []
        for item in targets:
            if not isinstance(item, dict):
                continue
            tid = str(item.get("id") or "")
            row = by_id.get(tid)
            if not row:
                continue
            paths = row.all_paths()
            if not paths:
                # 清空主路径：若原先有 log，保留结构但 paths 空则探测会跳过/失败
                # 无路径则移除 log 段中的 paths，若整段只靠 paths 则删除 log
                if isinstance(item.get("log"), dict):
                    item["log"]["paths"] = []
                continue

            log = item.get("log")
            if not isinstance(log, dict):
                # 为无 log 配置的目标补一份简易 activity 探测
                log = {
                    "mode": "activity",
                    "max_age_sec": 600,
                    "read_bytes": 131072,
                    "alive_regex": [],
                    "dead_regex": ["应用程序退出", "用户主动退出"],
                }
                item["log"] = log
            log["paths"] = paths

        try:
            save_config(self.config_path, data)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self._raw = data
        self.accept()


def _fill_table(table: QTableWidget, headers: list[str], rows: list[list[str]]) -> None:
    table.clear()
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            table.setItem(r, c, QTableWidgetItem(str(val)))
    table.resizeColumnsToContents()


class DetailWindow(QMainWindow):
    def __init__(self, title: str = "运维宠物"):
        super().__init__()
        self.setWindowTitle(title)
        self.resize(900, 620)
        self._store: StatsStore | None = None
        self._history_days = 30
        self._tz = "Asia/Shanghai"

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        head = QHBoxLayout()
        self.avatar = QLabel()
        self.avatar.setFixedSize(56, 56)
        self.avatar.setScaledContents(False)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(self.avatar)

        self.summary_label = QLabel("—")
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("font-size: 13px; font-weight: 600; padding: 4px;")
        head.addWidget(self.summary_label, stretch=1)
        layout.addLayout(head)

        # 日期 / 刷新（统计 Tab 共用）
        tools = QHBoxLayout()
        tools.addWidget(QLabel("统计日期:"))
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        tools.addWidget(self.date_edit)
        self.btn_refresh_stats = QPushButton("刷新统计")
        tools.addWidget(self.btn_refresh_stats)
        tools.addStretch()
        layout.addLayout(tools)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, stretch=1)

        # ── Tab 实时诊断 ──
        tab_live = QWidget()
        live_l = QVBoxLayout(tab_live)
        legend = QLabel(
            "实时探测：进程 / HTTP / 业务日志。统计见其它 Tab（心跳与日汇总来自 SQLite）。"
        )
        legend.setWordWrap(True)
        legend.setStyleSheet("color: #64748b; font-size: 11px;")
        live_l.addWidget(legend)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["目标", "级别", "关键", "确认状态", "最近探测", "说明"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        live_l.addWidget(self.table, stretch=2)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(120)
        self.log_view.setPlaceholderText("告警与巡检日志…")
        live_l.addWidget(self.log_view)
        self.tabs.addTab(tab_live, "实时诊断")

        # ── Tab 今日总览 ──
        tab_today = QWidget()
        today_l = QVBoxLayout(tab_today)
        self.table_daily = QTableWidget(0, 0)
        self.table_daily.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_daily.horizontalHeader().setStretchLastSection(True)
        today_l.addWidget(self.table_daily)
        self.tabs.addTab(tab_today, "日总览")

        # ── Tab 按日汇总 ──
        tab_hist = QWidget()
        hist_l = QVBoxLayout(tab_hist)
        hist_tools = QHBoxLayout()
        hist_tools.addWidget(QLabel("最近天数:"))
        self.spin_history = QSpinBox()
        self.spin_history.setRange(1, 365)
        self.spin_history.setValue(30)
        hist_tools.addWidget(self.spin_history)
        hist_tools.addStretch()
        hist_l.addLayout(hist_tools)
        self.table_history = QTableWidget(0, 0)
        self.table_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_history.horizontalHeader().setStretchLastSection(True)
        hist_l.addWidget(self.table_history)
        self.tabs.addTab(tab_hist, "按日汇总")

        # ── Tab 心跳明细 ──
        tab_hb = QWidget()
        hb_l = QVBoxLayout(tab_hb)
        self.table_heartbeat = QTableWidget(0, 0)
        self.table_heartbeat.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_heartbeat.horizontalHeader().setStretchLastSection(True)
        hb_l.addWidget(self.table_heartbeat)
        self.tabs.addTab(tab_hb, "心跳明细")

        # ── Tab 重启记录 ──
        tab_rs = QWidget()
        rs_l = QVBoxLayout(tab_rs)
        self.table_restart = QTableWidget(0, 0)
        self.table_restart.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_restart.horizontalHeader().setStretchLastSection(True)
        rs_l.addWidget(self.table_restart)
        self.tabs.addTab(tab_rs, "重启记录")

        # ── Tab 错误汇总 ──
        tab_err = QWidget()
        err_l = QVBoxLayout(tab_err)
        self.table_error = QTableWidget(0, 0)
        self.table_error.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table_error.horizontalHeader().setStretchLastSection(True)
        err_l.addWidget(self.table_error)
        self.tabs.addTab(tab_err, "错误汇总")

        btn_row = QHBoxLayout()
        self.btn_poll = QPushButton("立即巡检")
        self.btn_open_log = QPushButton("打开日志目录")
        self.btn_lifecycle = QPushButton("生命周期归档")
        self.btn_stats_db = QPushButton("打开统计库目录")
        self.btn_copy = QPushButton("复制探测摘要")
        self.btn_copy_ai = QPushButton("复制 AI 诊断包")
        self.btn_export_ai = QPushButton("导出 AI 诊断包")
        self.btn_copy_ai.setToolTip(
            "复制结构化 JSON（日汇总+AIOPS+重启+实时探测），粘贴给大模型诊断"
        )
        self.btn_export_ai.setToolTip("导出 JSON + Markdown 到 logs/diag_exports/")
        btn_row.addWidget(self.btn_poll)
        btn_row.addWidget(self.btn_open_log)
        btn_row.addWidget(self.btn_lifecycle)
        btn_row.addWidget(self.btn_stats_db)
        btn_row.addWidget(self.btn_copy)
        btn_row.addWidget(self.btn_copy_ai)
        btn_row.addWidget(self.btn_export_ai)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.btn_refresh_stats.clicked.connect(self.refresh_stats_tables)
        self.date_edit.dateChanged.connect(lambda *_: self.refresh_stats_tables())
        self.spin_history.valueChanged.connect(self._on_history_days)
        self.tabs.currentChanged.connect(lambda *_: self.refresh_stats_tables())

    def set_stats_store(self, store: StatsStore | None, history_days: int = 30, tz: str = "Asia/Shanghai") -> None:
        self._store = store
        self._history_days = max(1, history_days)
        self._tz = tz
        self.spin_history.setValue(self._history_days)

    def _on_history_days(self, v: int) -> None:
        self._history_days = int(v)
        self.refresh_stats_tables()

    def _selected_day(self) -> str:
        d = self.date_edit.date()
        return f"{d.year():04d}-{d.month():02d}-{d.day():02d}"

    def update_snapshot(self, snap: Snapshot) -> None:
        color = mood_label_color(snap.mood)
        title = mood_title(snap.mood)
        status = mood_status_text(snap.mood)
        self.summary_label.setText(
            f"{title}  ·  {status}\n{snap.summary}\n"
            f"巡检次数: {snap.poll_count}  时间: {_fmt_ts(snap.polled_at)}"
        )
        self.summary_label.setStyleSheet(
            f"font-size: 13px; font-weight: 600; padding: 4px; color: {color};"
        )
        self.avatar.setPixmap(render_pet_pixmap(56, snap.mood, phase=0.6))

        self.table.setRowCount(0)
        for rt in snap.targets:
            row = self.table.rowCount()
            self.table.insertRow(row)
            level = rt.confirmed_level
            values = [
                rt.config.name,
                level.value,
                "是" if rt.config.critical else "否",
                f"fail×{rt.consecutive_fail} ok×{rt.consecutive_ok}",
                _fmt_ts(rt.last_checked_at),
                rt.last_message,
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col == 1:
                    item.setForeground(QBrush(QColor(LEVEL_COLOR.get(level, "#94a3b8"))))
                self.table.setItem(row, col, item)
        self.table.resizeColumnsToContents()

    def refresh_stats_tables(self) -> None:
        store = self._store
        if store is None:
            empty = [["—", "统计未启用或库未就绪"]]
            _fill_table(self.table_daily, ["提示", "说明"], empty)
            _fill_table(self.table_history, ["提示", "说明"], empty)
            _fill_table(self.table_heartbeat, ["提示", "说明"], empty)
            _fill_table(self.table_restart, ["提示", "说明"], empty)
            _fill_table(self.table_error, ["提示", "说明"], empty)
            return

        day = self._selected_day()
        headers = [
            "日期", "软件", "心跳", "期望", "缺失", "最长缺口(s)",
            "在线(h)", "内存均/峰", "启动", "停止", "重启", "ERROR", "WARN", "最后心跳",
        ]

        def row_from_stat(s: dict) -> list[str]:
            mem = "—"
            if s.get("mem_avg") is not None:
                avg = f"{float(s['mem_avg']):.1f}"
                mx = f"{float(s['mem_max']):.1f}" if s.get("mem_max") is not None else "—"
                mem = f"{avg}/{mx}"
            online_h = float(s.get("online_sec_est") or 0) / 3600.0
            last = _fmt_ts(float(s["last_heartbeat_ts"])) if s.get("last_heartbeat_ts") else "—"
            return [
                str(s.get("day") or ""),
                str(s.get("target_name") or s.get("target_id") or ""),
                str(s.get("heartbeat_count") or 0),
                str(s.get("heartbeat_expected") or 0),
                str(s.get("heartbeat_gaps") or 0),
                f"{float(s.get('max_gap_sec') or 0):.0f}",
                f"{online_h:.2f}",
                mem,
                str(s.get("start_count") or 0),
                str(s.get("stop_count") or 0),
                str(s.get("restart_count") or 0),
                str(s.get("error_count") or 0),
                str(s.get("warn_count") or 0),
                last,
            ]

        try:
            daily = store.query_daily(day=day)
            _fill_table(self.table_daily, headers, [row_from_stat(s) for s in daily] or [["—"] * len(headers)])

            # 历史：最近 N 天
            from datetime import datetime, timedelta

            try:
                from zoneinfo import ZoneInfo

                today = datetime.now(ZoneInfo(self._tz)).date()
            except Exception:
                today = datetime.now().date()
            day_from = (today - timedelta(days=self._history_days - 1)).strftime("%Y-%m-%d")
            hist = store.query_daily(day_from=day_from)
            _fill_table(self.table_history, headers, [row_from_stat(s) for s in hist] or [["—"] * len(headers)])

            # 心跳
            hbs = store.query_events(day=day, event_type="heartbeat", limit=300)
            hb_rows: list[list[str]] = []
            prev_ts: dict[str, float] = {}
            # query 是 DESC，反转为 ASC 算间隔
            for e in reversed(hbs):
                tid = e["target_id"]
                ts = float(e["ts"])
                gap = ""
                if tid in prev_ts:
                    gap = f"{ts - prev_ts[tid]:.0f}"
                prev_ts[tid] = ts
                ex = e.get("extras") or {}
                mem = ex.get("memory_mb", "—")
                st = ex.get("status", "—")
                hb_rows.append(
                    [
                        _fmt_ts(ts),
                        e.get("target_name") or tid,
                        str(st),
                        str(ex.get("pid", "—")),
                        str(mem),
                        gap or "—",
                        e.get("message", "")[:80],
                    ]
                )
            hb_rows.reverse()  # 再改回新的在上
            _fill_table(
                self.table_heartbeat,
                ["时间", "软件", "状态", "PID", "内存MB", "距上次(s)", "摘要"],
                hb_rows or [["—", "无心跳", "", "", "", "", ""]],
            )

            restarts = store.query_restarts(day=day, limit=100)
            rs_rows = [
                [
                    r.get("day") or "",
                    r.get("target_name") or r.get("target_id") or "",
                    _fmt_ts(float(r["exit_ts"])) if r.get("exit_ts") else "—",
                    _fmt_ts(float(r["start_ts"])) if r.get("start_ts") else "—",
                    f"{float(r['downtime_sec']):.0f}" if r.get("downtime_sec") is not None else "—",
                    (r.get("exit_line") or "")[:60],
                    (r.get("start_line") or "")[:60],
                    Path(r["archive_path"]).name if r.get("archive_path") else "—",
                ]
                for r in restarts
            ]
            _fill_table(
                self.table_restart,
                ["日期", "软件", "停止时间", "启动时间", "中断(s)", "停止摘要", "启动摘要", "归档"],
                rs_rows or [["—", "无记录", "", "", "", "", "", ""]],
            )

            # 错误/警告 + AIOPS 关键事件
            mixed: list[dict] = []
            for et in (
                "error",
                "warn",
                "write_fail",
                "device_offline",
                "device_online",
                "alert_fired",
                "slow_request",
                "freshness",
                "config_changed",
            ):
                mixed.extend(store.query_events(day=day, event_type=et, limit=120))
            from collections import Counter

            bag: Counter[tuple[str, str, str]] = Counter()
            latest: dict[tuple[str, str, str], float] = {}
            sample: dict[tuple[str, str, str], str] = {}
            for e in mixed:
                # freshness 仅展示 lag 偏大的
                if e.get("event_type") == "freshness":
                    lag = (e.get("extras") or {}).get("lag_sec")
                    try:
                        if lag is None or float(lag) <= 120:
                            continue
                    except (TypeError, ValueError):
                        continue
                key = (
                    e.get("target_name") or e["target_id"],
                    e.get("event_type") or e.get("level") or "",
                    (e.get("message") or "")[:80],
                )
                bag[key] += 1
                latest[key] = max(latest.get(key, 0), float(e["ts"]))
                sample[key] = e.get("message") or ""
            err_rows = [
                [
                    k[0],
                    k[1],
                    str(bag[k]),
                    _fmt_ts(latest[k]),
                    sample[k][:100],
                ]
                for k in sorted(bag.keys(), key=lambda x: -bag[x])[:80]
            ]
            _fill_table(
                self.table_error,
                ["软件", "类型", "次数", "最近出现", "样例消息"],
                err_rows or [["—", "—", "0", "—", "无错误/AIOPS 事件"]],
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("刷新统计表失败")
            _fill_table(self.table_daily, ["错误"], [[str(exc)]])

    def append_log(self, line: str) -> None:
        self.log_view.append(line)
        plain = self.log_view.toPlainText()
        lines = plain.splitlines()
        if len(lines) > 200:
            self.log_view.setPlainText("\n".join(lines[-180:]))


class PetAppController:
    def __init__(self, monitor: HealthMonitor, config_path: Path):
        self.monitor = monitor
        self.config_path = config_path
        self.cfg = monitor.config
        self.app = QApplication.instance() or QApplication([])
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setApplicationName(self.cfg.window_title)
        # 任务栏 / 窗口图标：像素猫 ICO
        try:
            ico = assets_dir() / "virtual_pet.ico"
            if not ico.is_file():
                ico = assets_dir() / "happy.png"
            if ico.is_file():
                self.app.setWindowIcon(QIcon(str(ico)))
        except Exception:
            pass

        self.pet = PetBubble(always_on_top=self.cfg.always_on_top)
        self.detail = DetailWindow(self.cfg.window_title)
        try:
            if self.app.windowIcon() and not self.app.windowIcon().isNull():
                self.detail.setWindowIcon(self.app.windowIcon())
        except Exception:
            pass
        self.tray = QSystemTrayIcon(make_pet_icon(PetMood.SLEEPY), self.app)
        self.tray.setToolTip(self.cfg.window_title)
        # 右上角仿原生通知（替代 tray.showMessage，避免 Windows 托盘 IPC 阻塞主线程）
        self.toasts = ToastManager(on_clicked=self._toast_clicked)

        self._alert_log_path = logs_dir() / "pet_alerts.log"
        self._last_mood = PetMood.SLEEPY
        self._flash_until = 0.0
        # 每个目标上次已通知的确认级别，避免同一故障刷屏；恢复后再坏会再报
        self._notified_level: dict[str, HealthLevel] = {}
        # Windows 托盘同一时刻只显示一条：排队依次弹出
        self._notify_queue: list[tuple[str, str, QSystemTrayIcon.MessageIcon]] = []
        self._notify_timer = QTimer()
        self._notify_timer.setSingleShot(True)
        self._notify_timer.timeout.connect(self._flush_next_notify)
        # 业务日志：退出 / 退出并重启 特别检测与归档
        self.lifecycle = LifecycleMonitor()
        # 日志增量 + 日统计 SQLite
        self.ingestor = create_ingestor(self.cfg)
        self._last_ingest_at = 0.0
        if self.ingestor is not None:
            self.detail.set_stats_store(
                self.ingestor.store,
                history_days=self.cfg.stats.default_history_days,
                tz=self.cfg.stats.timezone,
            )

        self._build_tray_menu()
        self._wire()
        self._place_pet()

        self.poll_timer = QTimer()
        self.poll_timer.setInterval(int(self.cfg.poll_interval_sec * 1000))
        self.poll_timer.timeout.connect(self.run_poll)

        if self.cfg.show_on_start:
            self.pet.show()
        self.tray.show()

    def _build_tray_menu(self) -> None:
        menu = QMenu()
        act_show = QAction("显示宠物", menu)
        act_show.triggered.connect(self.pet.show)
        act_hide = QAction("隐藏宠物", menu)
        act_hide.triggered.connect(self.pet.hide)
        act_detail = QAction("详情 / 诊断", menu)
        act_detail.triggered.connect(self.detail.show)
        act_config = QAction("配置…", menu)
        act_config.triggered.connect(self.open_config)
        act_poll = QAction("立即巡检", menu)
        act_poll.triggered.connect(self.run_poll)
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self.quit)

        menu.addAction(act_show)
        menu.addAction(act_hide)
        menu.addAction(act_detail)
        menu.addAction(act_config)
        menu.addAction(act_poll)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)

    def _wire(self) -> None:
        self.pet.double_clicked.connect(self.detail.show)
        self.pet.context_menu_at.connect(self._show_pet_menu)
        self.detail.btn_poll.clicked.connect(self.run_poll)
        self.detail.btn_open_log.clicked.connect(self._open_logs)
        self.detail.btn_lifecycle.clicked.connect(self._open_lifecycle)
        self.detail.btn_stats_db.clicked.connect(self._open_stats_dir)
        self.detail.btn_copy.clicked.connect(self._copy_summary)
        self.detail.btn_copy_ai.clicked.connect(self._copy_ai_diag_pack)
        self.detail.btn_export_ai.clicked.connect(self._export_ai_diag_pack)

    def _show_pet_menu(self, global_pos: QPoint) -> None:
        menu = QMenu()
        act_detail = QAction("详情 / 诊断", menu)
        act_detail.triggered.connect(self.detail.show)
        act_config = QAction("配置…", menu)
        act_config.triggered.connect(self.open_config)
        act_life = QAction("生命周期归档", menu)
        act_life.triggered.connect(self._open_lifecycle)
        act_ai = QAction("复制 AI 诊断包", menu)
        act_ai.triggered.connect(self._copy_ai_diag_pack)
        act_poll = QAction("立即巡检", menu)
        act_poll.triggered.connect(self.run_poll)
        act_hide = QAction("隐藏宠物", menu)
        act_hide.triggered.connect(self.pet.hide)
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self.quit)
        menu.addAction(act_detail)
        menu.addAction(act_config)
        menu.addAction(act_life)
        menu.addAction(act_ai)
        menu.addAction(act_poll)
        menu.addSeparator()
        menu.addAction(act_hide)
        menu.addAction(act_quit)
        menu.exec(global_pos)

    def open_config(self) -> None:
        dlg = ConfigDialog(self.config_path, parent=self.detail)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self._reload_config()
        self._log_line("配置已保存并重新加载", also_alert_file=True)
        QTimer.singleShot(200, self.run_poll)

    def _reload_config(self) -> None:
        try:
            cfg, path = load_raw_config(self.config_path)
            parsed = parse_config(cfg)
        except Exception as exc:  # noqa: BLE001
            logger.exception("重载配置失败")
            QMessageBox.warning(self.detail, "重载失败", str(exc))
            return
        self.config_path = path
        self.cfg = parsed
        self.monitor.reload_config(parsed)
        self.poll_timer.setInterval(int(parsed.poll_interval_sec * 1000))
        self.detail.setWindowTitle(parsed.window_title)
        self.app.setApplicationName(parsed.window_title)
        self.tray.setToolTip(parsed.window_title)
        # 统计配置变更时重建 ingestor
        self.ingestor = create_ingestor(parsed)
        if self.ingestor is not None:
            self.detail.set_stats_store(
                self.ingestor.store,
                history_days=parsed.stats.default_history_days,
                tz=parsed.stats.timezone,
            )
        else:
            self.detail.set_stats_store(None)
        self._log_line(f"已加载配置: {path}", also_alert_file=False)

    def _place_pet(self) -> None:
        screen = self.app.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.pet.move(
                geo.right() - self.pet.width() - 20,
                geo.bottom() - self.pet.height() - 40,
            )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.detail.show()
            self.detail.raise_()
        elif reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.pet.setVisible(not self.pet.isVisible())

    def start(self) -> int:
        QTimer.singleShot(400, self.run_poll)
        self.poll_timer.start()
        self._log_line("运维像素猫已启动", also_alert_file=True)
        return self.app.exec()

    def quit(self) -> None:
        self.poll_timer.stop()
        if hasattr(self.pet, "_anim"):
            self.pet._anim.stop()
        self.toasts.close_all()
        self.tray.hide()
        self.pet.close()
        self.detail.close()
        self.app.quit()

    def run_poll(self) -> None:
        try:
            snap = self.monitor.poll_once()
        except Exception as exc:  # noqa: BLE001
            logger.exception("巡检失败")
            self._log_line(f"巡检异常: {exc}", also_alert_file=True)
            return

        # 表情 = 诊断汇总结果（state_machine → PetMood → 对应 PNG）
        self.pet.apply_mood(snap.mood, snap.summary)
        self.tray.setIcon(make_pet_icon(snap.mood))
        self.tray.setToolTip(f"{self.cfg.window_title}\n{snap.summary}")
        self.detail.update_snapshot(snap)

        # 日志生命周期：退出 / 退出并重启 → 特别归档 + 分条通知
        try:
            life_events = self.lifecycle.scan_targets(self.cfg.targets)
        except Exception:  # noqa: BLE001
            logger.exception("生命周期扫描失败")
            life_events = []
        if life_events:
            self._record_lifecycle_to_stats(life_events)
            self._on_lifecycle_events(life_events)

        # 日志/心跳增量入库（按 stats.ingest_interval_sec 节流）
        self._maybe_ingest_logs()

        # 按目标分别告警：谁坏了就单独弹一条，标题写清软件名与故障类型
        self._notify_targets(snap)

        # 详情打开时轻量刷新统计表
        if self.detail.isVisible():
            try:
                self.detail.refresh_stats_tables()
            except Exception:
                pass

        if snap.mood in (PetMood.SICK, PetMood.DEAD):
            self.pet.set_alert_flash(True)
            self._flash_until = time.time() + 30
        elif time.time() > self._flash_until:
            self.pet.set_alert_flash(False)

        self._last_mood = snap.mood
        self._log_line(
            f"[巡检#{snap.poll_count}] {snap.mood.value} | {snap.summary}",
            also_alert_file=False,
        )

    def _alert_kind_label(self, rt: TargetRuntime) -> str:
        """告警类型短标签（采集 / API / GUI / 模拟器）。"""
        mapping = {
            "modbus_tool": "采集",
            "fastapi_service": "API服务",
            "fastapi_gui": "API界面",
            "simulator": "模拟器",
        }
        return mapping.get(rt.config.id, rt.config.name)

    def _problem_brief(self, rt: TargetRuntime) -> str:
        """从探测明细提炼一句人话问题描述。"""
        fails = [d for d in rt.last_details if not d.ok]
        if fails:
            # 优先展示失败项，去掉「未运行（…）」外壳便于阅读
            bits: list[str] = []
            for d in fails[:3]:
                m = d.message or ""
                for prefix in ("未运行（", "未运行("):
                    if m.startswith(prefix) and m.endswith("）"):
                        m = m[len(prefix) : -1]
                        break
                    if m.startswith(prefix) and m.endswith(")"):
                        m = m[len(prefix) : -1]
                        break
                kind_zh = {
                    "process": "进程",
                    "http": "接口",
                    "tcp": "端口",
                    "log": "日志",
                }.get(d.kind, d.kind)
                bits.append(f"{kind_zh}: {m}")
            return "；".join(bits)
        return rt.last_message or "状态异常"

    def _notify_targets(self, snap: Snapshot) -> None:
        """每个监控目标独立通知，恢复后清标记以便再次告警。"""
        queued: list[tuple[str, str, QSystemTrayIcon.MessageIcon]] = []
        for rt in snap.targets:
            if not rt.config.enabled:
                self._notified_level.pop(rt.config.id, None)
                continue

            level = rt.confirmed_level
            prev = self._notified_level.get(rt.config.id)

            if level == HealthLevel.OK:
                if prev is not None and prev != HealthLevel.OK:
                    # 恢复通知（信息级）
                    kind = self._alert_kind_label(rt)
                    title = f"【{kind}】已恢复"
                    body = f"{rt.config.name} 已恢复正常运行。"
                    queued.append((title, body, QSystemTrayIcon.MessageIcon.Information))
                    self._log_line(f"[恢复] {rt.config.name}", also_alert_file=True)
                self._notified_level[rt.config.id] = HealthLevel.OK
                continue

            if level not in (HealthLevel.FAIL, HealthLevel.WARN):
                continue

            # 仅在级别变差或首次确认异常时通知（同级不重复）
            worse = prev is None or level.rank > prev.rank
            first_bad = prev in (None, HealthLevel.OK, HealthLevel.UNKNOWN)
            if not (worse or first_bad or rt.just_worsened):
                self._notified_level[rt.config.id] = level
                continue

            kind = self._alert_kind_label(rt)
            crit = "关键" if rt.config.critical else "可选"
            if level == HealthLevel.FAIL:
                title = f"【{kind}】未运行 · {crit}"
                icon = (
                    QSystemTrayIcon.MessageIcon.Critical
                    if rt.config.critical
                    else QSystemTrayIcon.MessageIcon.Warning
                )
            else:
                title = f"【{kind}】运行异常 · {crit}"
                icon = QSystemTrayIcon.MessageIcon.Warning

            problem = self._problem_brief(rt)
            body = f"{rt.config.name}\n{problem}"
            # 托盘正文过长会被截断
            if len(body) > 180:
                body = body[:177] + "…"

            queued.append((title, body, icon))
            self._log_line(
                f"[告警] {title} | {rt.config.name}: {problem}",
                also_alert_file=True,
            )
            self._notified_level[rt.config.id] = level

        if not queued:
            return

        if self.cfg.sound:
            try:
                self.app.beep()
            except Exception:
                pass

        self.pet.show()
        self.pet.raise_()
        self._enqueue_notifications(queued)

    def _enqueue_notifications(
        self, items: list[tuple[str, str, QSystemTrayIcon.MessageIcon]]
    ) -> None:
        """排队弹出，避免多目标告警时互相覆盖。"""
        self._notify_queue.extend(items)
        if not self._notify_timer.isActive():
            self._flush_next_notify()

    def _toast_clicked(self) -> None:
        """点击通知卡片：打开详情窗口。"""
        try:
            self.detail.show()
            self.detail.raise_()
        except Exception:
            logger.debug("打开详情窗口失败", exc_info=True)

    def _flush_next_notify(self) -> None:
        if not self._notify_queue:
            return
        title, body, icon = self._notify_queue.pop(0)
        try:
            self.toasts.show(title, body, icon)
        except Exception:
            logger.debug("通知弹出失败", exc_info=True)
        if self._notify_queue:
            # 间隔弹出，让用户能看清每条是哪个软件
            self._notify_timer.start(3200)

    def _log_line(self, text: str, also_alert_file: bool) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{stamp} {text}"
        self.detail.append_log(line)
        if also_alert_file:
            try:
                with self._alert_log_path.open("a", encoding="utf-8") as f:
                    f.write(line + "\n")
            except Exception as exc:  # noqa: BLE001
                logger.warning("写告警日志失败: %s", exc)

    def _open_path(self, path: Path) -> None:
        try:
            import os
            import subprocess
            import sys

            path.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self.detail, "打开失败", str(exc))

    def _open_logs(self) -> None:
        self._open_path(logs_dir())

    def _open_lifecycle(self) -> None:
        self._open_path(open_lifecycle_dir())

    def _open_stats_dir(self) -> None:
        try:
            p = resolve_stats_db_path(self.cfg.stats)
            self._open_path(p.parent)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self.detail, "打开失败", str(exc))

    def _maybe_ingest_logs(self) -> None:
        if self.ingestor is None or not self.cfg.stats.enabled:
            return
        interval = max(10.0, float(self.cfg.stats.ingest_interval_sec or 30))
        now = time.time()
        if now - self._last_ingest_at < interval and self._last_ingest_at > 0:
            return
        try:
            counts = self.ingestor.ingest_all(self.cfg)
            self._last_ingest_at = now
            total = sum(counts.values())
            if total:
                detail = ", ".join(f"{k}:{v}" for k, v in counts.items() if v)
                self._log_line(f"[统计] 入库事件 {total}（{detail}）", also_alert_file=False)
        except Exception:
            logger.exception("日志统计入库失败")

    def _record_lifecycle_to_stats(self, events: list[LifecycleEvent]) -> None:
        if self.ingestor is None:
            return
        store = self.ingestor.store
        tz = self.cfg.stats.timezone
        for e in events:
            if e.kind not in ("restart", "exit"):
                continue
            ts = e.start_ts or e.exit_ts or e.detected_at or time.time()
            day = business_day(ts, tz)
            if e.kind == "restart":
                try:
                    store.insert_restart(
                        day=day,
                        target_id=e.target_id,
                        target_name=e.target_name,
                        exit_ts=e.exit_ts,
                        start_ts=e.start_ts,
                        exit_line=e.exit_line or "",
                        start_line=e.start_line or "",
                        downtime_sec=e.downtime_sec,
                        archive_path=e.archive_path or "",
                    )
                    store.upsert_daily_delta(
                        day=day,
                        target_id=e.target_id,
                        target_name=e.target_name,
                        restart_delta=1,
                        downtime_delta=float(e.downtime_sec or 0),
                    )
                except Exception:
                    logger.warning("写入 restart 统计失败", exc_info=True)

    def _alert_kind_for_id(self, target_id: str) -> str:
        mapping = {
            "modbus_tool": "采集",
            "fastapi_service": "API服务",
            "fastapi_gui": "API界面",
            "simulator": "模拟器",
        }
        return mapping.get(target_id, target_id)

    def _on_lifecycle_events(self, events: list[LifecycleEvent]) -> None:
        """退出并重启优先通知；同目标若已有 restart 则不再弹纯 exit。"""
        restarts = [e for e in events if e.kind == "restart"]
        exits = [e for e in events if e.kind == "exit"]
        restart_ids = {e.target_id for e in restarts}
        notify_exits = [e for e in exits if e.target_id not in restart_ids]

        queued: list[tuple[str, str, QSystemTrayIcon.MessageIcon]] = []
        for e in restarts:
            kind = self._alert_kind_for_id(e.target_id)
            title = f"【{kind}】退出并重启"
            down = f"中断约 {e.downtime_sec:.0f}s" if e.downtime_sec is not None else ""
            body = (
                f"{e.target_name}\n"
                f"停止: {(e.exit_line or '')[:70]}\n"
                f"启动: {(e.start_line or '')[:70]}\n"
                f"{down}"
            ).strip()
            if e.archive_path:
                body += f"\n已归档: {Path(e.archive_path).name}"
            if len(body) > 200:
                body = body[:197] + "…"
            queued.append((title, body, QSystemTrayIcon.MessageIcon.Warning))
            self._log_line(
                f"[生命周期] {e.summary} | 归档={e.archive_path or '—'}",
                also_alert_file=True,
            )

        for e in notify_exits:
            kind = self._alert_kind_for_id(e.target_id)
            title = f"【{kind}】日志退出"
            body = f"{e.target_name}\n{(e.exit_line or '')[:120]}"
            if e.archive_path:
                body += f"\n已归档: {Path(e.archive_path).name}"
            if len(body) > 200:
                body = body[:197] + "…"
            queued.append((title, body, QSystemTrayIcon.MessageIcon.Warning))
            self._log_line(
                f"[生命周期] {e.summary} | 归档={e.archive_path or '—'}",
                also_alert_file=True,
            )

        if not queued:
            return
        if self.cfg.sound:
            try:
                self.app.beep()
            except Exception:
                pass
        self.pet.show()
        self.pet.raise_()
        self._enqueue_notifications(queued)

    def _copy_summary(self) -> None:
        """短文本：仅当前探测快照（给人快速看）。"""
        snap = self.monitor.last_snapshot
        if not snap:
            return
        lines = [
            f"运维像素猫探测摘要 @ {_fmt_ts(snap.polled_at)}",
            f"心情: {snap.mood.value} | {snap.summary}",
            f"配置: {self.config_path}",
            "",
        ]
        for rt in snap.targets:
            lines.append(
                f"[{rt.config.id}] {rt.config.name} "
                f"critical={rt.config.critical} "
                f"level={rt.confirmed_level.value} raw={rt.last_raw_level.value}"
            )
            lines.append(f"  {rt.last_message}")
            for d in rt.last_details:
                lines.append(f"  - {d.kind}: {'OK' if d.ok else 'FAIL'} {d.message}")
        text = "\n".join(lines)
        self.app.clipboard().setText(text)
        self._log_line("已复制探测摘要到剪贴板", also_alert_file=False)

    def _build_ai_pack(self) -> dict:
        # 导出前尽量 ingest 一轮，保证事件较新
        try:
            if self.ingestor is not None:
                self.ingestor.ingest_all(self.cfg)
                self._last_ingest_at = time.time()
        except Exception:
            logger.debug("导出前 ingest 跳过", exc_info=True)
        store = self.ingestor.store if self.ingestor else None
        day = self.detail._selected_day() if hasattr(self.detail, "_selected_day") else None
        return build_ai_diag_pack(
            config=self.cfg,
            snapshot=self.monitor.last_snapshot,
            store=store,
            day=day,
            include_http_health=True,
        )

    def _copy_ai_diag_pack(self) -> None:
        """复制完整 AI 诊断包 JSON 到剪贴板。"""
        try:
            pack = self._build_ai_pack()
            text = pack_to_json(pack)
            self.app.clipboard().setText(text)
            n_ev = len(pack.get("aiops_events") or [])
            n_rs = len(pack.get("restarts") or [])
            self._log_line(
                f"[AI诊断] 已复制 JSON 诊断包（AIOPS事件 {n_ev} / 重启 {n_rs} / 日={pack.get('day')}）",
                also_alert_file=True,
            )
            QMessageBox.information(
                self.detail,
                "已复制 AI 诊断包",
                "结构化 JSON 已在剪贴板。\n"
                "请粘贴给大模型，并说明：根据诊断包分析根因与建议。\n\n"
                f"业务日: {pack.get('day')}\n"
                f"AIOPS 事件: {n_ev}\n"
                f"重启记录: {n_rs}\n"
                f"规则线索: {len(pack.get('rule_hints') or [])} 条",
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("复制 AI 诊断包失败")
            QMessageBox.warning(self.detail, "复制失败", str(exc))

    def _export_ai_diag_pack(self) -> None:
        """导出 JSON + Markdown 到 logs/diag_exports/。"""
        try:
            pack = self._build_ai_pack()
            json_path, md_path = export_diag_files(pack)
            self._log_line(
                f"[AI诊断] 已导出 {json_path.name} / {md_path.name}",
                also_alert_file=True,
            )
            # 同时把 Markdown 放进剪贴板，方便直接贴聊天
            try:
                self.app.clipboard().setText(pack_to_markdown(pack))
            except Exception:
                pass
            ret = QMessageBox.information(
                self.detail,
                "已导出 AI 诊断包",
                f"JSON:\n{json_path}\n\nMarkdown（已尝试复制到剪贴板）:\n{md_path}\n\n"
                "是否打开导出目录？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ret == QMessageBox.StandardButton.Yes:
                self._open_path(json_path.parent)
        except Exception as exc:  # noqa: BLE001
            logger.exception("导出 AI 诊断包失败")
            QMessageBox.warning(self.detail, "导出失败", str(exc))
