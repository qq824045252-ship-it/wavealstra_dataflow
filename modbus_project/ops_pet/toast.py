"""仿 Windows 11 原生通知的右上角 Toast 卡片（纯 Qt 自绘）。

替代 QSystemTrayIcon.showMessage：
- 位置在屏幕右上角，与 Win11 通知中心一致；
- 深色圆角卡片 + 像素猫图标 + 标题 + 正文，视觉接近原生通知；
- 全程 Qt 事件循环内完成（QPropertyAnimation），不调用 Shell_NotifyIcon，
  从根本上避免 explorer 繁忙时 showMessage 同步 IPC 阻塞主线程的问题。
"""

from __future__ import annotations

import logging
from typing import Callable

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QRectF,
    Qt,
    QTimer,
    QPropertyAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from .models import PetMood
from .pet_draw import make_pet_icon

logger = logging.getLogger("ops_pet.toast")

# 卡片尺寸 / 布局常量
TOAST_W = 360
TOAST_MAX_H = 128
MARGIN = 12          # 距屏幕右 / 上边缘
GAP = 8              # 卡片间垂直间距
DURATION_MS = 7000   # 自动关闭前停留时长
ANIM_MS = 220        # 滑入 / 滑出动画时长
MAX_TOASTS = 4       # 同时最多显示的条数，超出自动关最旧的

_LEVEL_MOOD = {
    "critical": PetMood.SICK,
    "warning": PetMood.WORRIED,
    "info": PetMood.HAPPY,
}
_LEVEL_ACCENT = {
    "critical": "#ef4444",
    "warning": "#eab308",
    "info": "#3b82f6",
}


def _level_of(icon) -> str:
    """把 QSystemTrayIcon.MessageIcon 映射为内部级别。"""
    if icon is QSystemTrayIcon.MessageIcon.Critical:
        return "critical"
    if icon is QSystemTrayIcon.MessageIcon.Warning:
        return "warning"
    return "info"


class ToastWindow(QWidget):
    """单条仿原生通知卡片。"""

    clicked = pyqtSignal()

    def __init__(
        self,
        title: str,
        body: str,
        level: str,
        on_close: Callable[["ToastWindow"], None] | None = None,
    ) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._title = title
        self._body = body
        self._level = level
        self._on_close = on_close
        self._hover_close = False

        accent = QColor(_LEVEL_ACCENT.get(level, "#3b82f6"))
        mood = _LEVEL_MOOD.get(level, PetMood.HAPPY)
        self._icon = make_pet_icon(mood, 40)
        self._accent = accent
        self._font_title = QFont("Microsoft YaHei", 10)
        self._font_title.setBold(True)
        self._font_body = QFont("Microsoft YaHei", 9)
        self._font_close = QFont("Segoe UI", 11)

        # 计算高度：标题一行 + 正文最多 3 行
        fm_t = QFontMetrics(self._font_title)
        fm_b = QFontMetrics(self._font_body)
        pad = 12
        title_h = fm_t.height()
        body_h = min(fm_b.height() * 3, fm_b.height() * 3)
        content_w = TOAST_W - pad * 2 - 40 - 10  # 图标 40 + 间距 10
        # 粗略按字符宽度估算正文行数，防止长文本溢出
        est_lines = max(1, (len(body) + 22) // 24)
        est_lines = min(est_lines, 3)
        h = pad + title_h + 4 + fm_b.height() * est_lines + pad
        h = max(72, min(h, TOAST_MAX_H))
        self.setFixedSize(TOAST_W, h)

        self._anim = None

    # ---- 动画 ----

    def slide_in(self) -> None:
        """从屏幕右侧滑入。"""
        geo = self.geometry()
        start_x = QApplication.primaryScreen().availableGeometry().right() + 20
        self.move(start_x, geo.y())
        self.show()
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(ANIM_MS)
        anim.setStartValue(QPoint(start_x, geo.y()))
        anim.setEndValue(QPoint(geo.x(), geo.y()))
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        QTimer.singleShot(DURATION_MS, self.slide_out)

    def slide_out(self) -> None:
        """滑出并销毁。"""
        if self._anim is not None:
            return
        geo = self.geometry()
        end_x = QApplication.primaryScreen().availableGeometry().right() + 20
        anim = QPropertyAnimation(self, b"pos", self)
        anim.setDuration(ANIM_MS)
        anim.setStartValue(QPoint(geo.x(), geo.y()))
        anim.setEndValue(QPoint(end_x, geo.y()))
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self._destroy)
        anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._anim = anim

    def close_now(self) -> None:
        """立即销毁（不播动画），用于超量淘汰。"""
        if self._anim is not None:
            return
        self._destroy()

    def _destroy(self) -> None:
        if self._on_close is not None:
            self._on_close(self)
        self.deleteLater()

    # ---- 交互 ----

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if self._hover_close:
                self.slide_out()
            else:
                self.clicked.emit()
            event.accept()

    def mouseMoveEvent(self, event):  # noqa: N802
        close_rect = QRectF(self.width() - 30, 4, 24, 24)
        self._hover_close = close_rect.contains(event.position())
        self.update()
        event.accept()

    def leaveEvent(self, event):  # noqa: N802
        self._hover_close = False
        self.update()
        super().leaveEvent(event)

    # ---- 绘制 ----

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)

        # 卡片底：深色半透明
        p.fillPath(path, QColor(34, 34, 38, 246))
        # 边框
        p.setPen(QPen(QColor(70, 70, 76, 200), 1))
        p.drawPath(path)
        # 左侧级别色条
        bar = QRectF(0.5, 10, 3.5, self.height() - 20)
        p.fillRect(bar, self._accent)

        pad = 12
        # 图标
        icon_rect = QRectF(pad, 14, 40, 40)
        p.drawPixmap(icon_rect.toAlignedRect(), self._icon.pixmap(40, 40))

        # 关闭按钮 ×
        if self._hover_close:
            p.setPen(QPen(QColor(255, 255, 255, 220), 1.6))
        else:
            p.setPen(QPen(QColor(160, 160, 166, 180), 1.6))
        p.setFont(self._font_close)
        cx = self.width() - 18
        p.drawText(QRectF(cx - 8, 2, 16, 20), Qt.AlignmentFlag.AlignCenter, "×")

        text_x = pad + 40 + 10
        text_w = self.width() - text_x - pad - 6
        # 标题（单行截断）
        p.setPen(QColor(255, 255, 255, 240))
        p.setFont(self._font_title)
        title = QFontMetrics(self._font_title).elidedText(
            self._title, Qt.TextElideMode.ElideRight, int(text_w)
        )
        p.drawText(
            QRectF(text_x, 12, text_w, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )
        # 正文（最多 3 行，超长截断）
        p.setPen(QColor(200, 200, 206, 235))
        p.setFont(self._font_body)
        body_rect = QRectF(text_x, 36, text_w, self.height() - 40)
        fm = QFontMetrics(self._font_body)
        flags = (
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap
        )
        # 手动 3 行截断
        lines: list[str] = []
        for para in self._body.splitlines() or [""]:
            cur = para
            while cur and len(lines) < 3:
                elided = fm.elidedText(
                    cur, Qt.TextElideMode.ElideRight, int(text_w)
                )
                if elided == cur and fm.horizontalAdvance(cur) <= text_w:
                    lines.append(cur)
                    break
                lines.append(elided)
                cur = ""
        shown = "\n".join(lines[:3])
        p.drawText(body_rect, flags, shown)
        p.end()


class ToastManager:
    """管理右上角通知堆叠：新通知在上，最多 MAX_TOASTS 条。"""

    def __init__(self, on_clicked: Callable[[], None] | None = None) -> None:
        self._on_clicked = on_clicked
        self._windows: list[ToastWindow] = []

    def show(self, title: str, body: str, icon=None) -> None:
        """弹出通知。icon 兼容 QSystemTrayIcon.MessageIcon，缺省为信息级。"""
        level = _level_of(icon) if icon is not None else "info"
        # 超量淘汰最旧一条
        while len(self._windows) >= MAX_TOASTS:
            oldest = self._windows[-1]
            oldest.close_now()
        win = ToastWindow(title, body, level, on_close=self._on_win_closed)
        win.clicked.connect(self._on_clicked or (lambda: None))
        self._windows.insert(0, win)
        self._relayout()
        win.slide_in()

    def _on_win_closed(self, win: ToastWindow) -> None:
        if win in self._windows:
            self._windows.remove(win)
        self._relayout()

    def _relayout(self) -> None:
        """垂直堆叠：最上面是最后一条通知。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        top = geo.top() + MARGIN
        x = geo.right() - MARGIN - TOAST_W
        y = top
        for w in self._windows:
            w.move(x, y)
            y += w.height() + GAP

    def close_all(self) -> None:
        for w in list(self._windows):
            w.close_now()
        self._windows.clear()
