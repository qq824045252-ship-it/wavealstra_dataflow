"""复古像素猫绘制：加载精灵图 + 对话框 + 状态条（风格对齐参考 mockup）。"""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QPolygon,
)

from .models import PetMood

# 心情 → 文案 / 强调色（状态条 + 气泡）
# status 用中文短句，保证小窗体上也能一眼看清
MOOD_THEME: dict[PetMood, dict[str, str]] = {
    PetMood.SLEEPY: {
        "title": "暖机",
        "status": "状态：暖机中",
        "label": "#6D28D9",
        "accent": "#C4B5FD",
        "text": "#F5F3FF",
        "chip_bg": "#1E1B4B",
        "bubble": "…",
    },
    PetMood.HAPPY: {
        "title": "健康",
        "status": "状态：正常",
        "label": "#15803D",
        "accent": "#4ADE80",
        "text": "#ECFDF5",
        "chip_bg": "#052E16",
        "bubble": "check",
    },
    PetMood.WORRIED: {
        "title": "担心",
        "status": "状态：警告",
        "label": "#A16207",
        "accent": "#FACC15",
        "text": "#FEFCE8",
        "chip_bg": "#422006",
        "bubble": "!",
    },
    PetMood.SICK: {
        "title": "生病",
        "status": "状态：异常",
        "label": "#C2410C",
        "accent": "#FB923C",
        "text": "#FFF7ED",
        "chip_bg": "#431407",
        "bubble": "!",
    },
    PetMood.DEAD: {
        "title": "危急",
        "status": "状态：宕机",
        "label": "#B91C1C",
        "accent": "#F87171",
        "text": "#FEF2F2",
        "chip_bg": "#450A0A",
        "bubble": "x",
    },
}

_SPRITE_NAME = {
    PetMood.SLEEPY: "sleepy.png",
    PetMood.HAPPY: "happy.png",
    PetMood.WORRIED: "worried.png",
    PetMood.SICK: "sick.png",
    PetMood.DEAD: "dead.png",
}


def mood_title(mood: PetMood) -> str:
    return MOOD_THEME.get(mood, MOOD_THEME[PetMood.SLEEPY])["title"]


def mood_label_color(mood: PetMood) -> str:
    return MOOD_THEME.get(mood, MOOD_THEME[PetMood.SLEEPY])["label"]


def mood_accent(mood: PetMood) -> str:
    return MOOD_THEME.get(mood, MOOD_THEME[PetMood.SLEEPY])["accent"]


def mood_status_text(mood: PetMood) -> str:
    return MOOD_THEME.get(mood, MOOD_THEME[PetMood.SLEEPY])["status"]


def assets_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
        candidates = [
            base / "ops_pet" / "assets" / "pixel_cat",
            base / "assets" / "pixel_cat",
            base / "_internal" / "ops_pet" / "assets" / "pixel_cat",
        ]
    else:
        candidates = [Path(__file__).resolve().parent / "assets" / "pixel_cat"]
    for c in candidates:
        if c.is_dir():
            return c
    return candidates[0]


# 按文件 mtime 做简易缓存失效，避免改图后仍显示旧精灵
_sprite_cache: dict[str, tuple[float, QPixmap]] = {}


def load_sprite(mood: PetMood) -> QPixmap:
    """每种心情必须对应独立 PNG：happy/sleepy/worried/sick/dead.png。"""
    name = _SPRITE_NAME.get(mood, "happy.png")
    path = assets_dir() / name
    if not path.is_file():
        path = assets_dir() / "happy.png"
    key = str(path.resolve()) if path.is_file() else name
    mtime = path.stat().st_mtime if path.is_file() else 0.0
    cached = _sprite_cache.get(key)
    if cached and cached[0] == mtime and not cached[1].isNull():
        return cached[1]

    pm = QPixmap(str(path)) if path.is_file() else QPixmap()
    if pm.isNull():
        pm = QPixmap(64, 64)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.fillRect(8, 8, 48, 48, QColor("#F59E0B"))
        p.end()
    _sprite_cache[key] = (mtime, pm)
    return pm


def clear_sprite_cache() -> None:
    _sprite_cache.clear()


def _scale_nearest(src: QPixmap, target_h: int) -> QPixmap:
    if src.isNull() or target_h <= 0:
        return src
    if src.height() == target_h:
        return src
    w = max(1, int(src.width() * (target_h / src.height())))
    img = src.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    # FastTransformation ≈ nearest neighbor，保持像素硬边
    img = img.scaled(
        w,
        target_h,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    return QPixmap.fromImage(img)


def _draw_pixel_bubble(
    p: QPainter,
    origin: QPointF,
    mood: PetMood,
    flash: bool,
    phase: float,
) -> None:
    """像素风对话框（对齐参考图：白底黑框 + 勾/叹号）。"""
    theme = MOOD_THEME.get(mood, MOOD_THEME[PetMood.HAPPY])
    accent = QColor(theme["accent"])
    if flash and mood in (PetMood.SICK, PetMood.DEAD) and int(phase * 5) % 2 == 0:
        accent = QColor("#FFFFFF")

    # 气泡主体（像素矩形 + 小三角）
    bw, bh = 28, 24
    x, y = origin.x(), origin.y()
    p.setPen(QPen(QColor("#0A0A0A"), 2))
    p.setBrush(QColor("#FFFBEB"))
    p.drawRect(QRectF(x, y, bw, bh))

    # 三角指向猫
    tri = QPolygon(
        [
            QPoint(int(x + 4), int(y + bh)),
            QPoint(int(x + 12), int(y + bh)),
            QPoint(int(x + 2), int(y + bh + 8)),
        ]
    )
    p.setBrush(QColor("#FFFBEB"))
    p.drawPolygon(tri)

    kind = theme["bubble"]
    p.setPen(QPen(accent, 2.4))
    cx, cy = x + bw / 2, y + bh / 2
    if kind == "check":
        # 绿色勾
        p.drawLine(QPointF(cx - 6, cy + 1), QPointF(cx - 1, cy + 6))
        p.drawLine(QPointF(cx - 1, cy + 6), QPointF(cx + 7, cy - 5))
    elif kind == "x":
        p.drawLine(QPointF(cx - 6, cy - 5), QPointF(cx + 6, cy + 5))
        p.drawLine(QPointF(cx + 6, cy - 5), QPointF(cx - 6, cy + 5))
    elif kind == "!":
        p.drawLine(QPointF(cx, cy - 6), QPointF(cx, cy + 2))
        p.setBrush(accent)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(cx - 1.5, cy + 5, 3, 3))
    else:
        font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        p.setFont(font)
        p.setPen(accent)
        p.drawText(QRectF(x, y, bw, bh), int(Qt.AlignmentFlag.AlignCenter), "…")


def _draw_status_chip(p: QPainter, rect: QRectF, mood: PetMood) -> None:
    """底部状态条：中文大字 + 高对比底色，避免 7px 英文看不清。"""
    theme = MOOD_THEME.get(mood, MOOD_THEME[PetMood.HAPPY])
    accent = QColor(theme["accent"])
    text_color = QColor(theme.get("text") or "#FFFFFF")
    bg = QColor(theme.get("chip_bg") or "#0F172A")
    text = theme["status"]

    # 外黑框 + 深色实心底 + 彩色内框
    p.setPen(QPen(QColor("#0A0A0A"), 2))
    p.setBrush(bg)
    p.drawRoundedRect(rect, 3, 3)
    inner = rect.adjusted(2, 2, -2, -2)
    p.setPen(QPen(accent, 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(inner, 2, 2)

    # 优先清晰中文字体；字号按条高度自适应（再缩小约 20%），不低于 8pt
    pt = max(8, int(rect.height() * 0.44))
    font = QFont("Microsoft YaHei UI", pt, QFont.Weight.Bold)
    if not font.exactMatch():
        font = QFont("Microsoft YaHei", pt, QFont.Weight.Bold)
    if not font.exactMatch():
        font = QFont("Segoe UI", pt, QFont.Weight.Bold)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    p.setFont(font)
    # 轻微描边增强可读性
    p.setPen(QColor(0, 0, 0, 160))
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        p.drawText(rect.translated(dx, dy), int(Qt.AlignmentFlag.AlignCenter), text)
    p.setPen(text_color)
    p.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)


def paint_companion(
    p: QPainter,
    box: QRectF,
    mood: PetMood,
    *,
    phase: float = 0.0,
    alert_flash: bool = False,
    blink: bool = False,  # 保留接口，像素精灵不逐帧眨眼
) -> None:
    """在 box 内画：像素猫 + 右侧对话框。状态条由 UI 层单独画更稳。"""
    p.save()
    # 关闭抗锯齿，保持像素硬边
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

    bob = math.sin(phase) * 1.5
    if mood == PetMood.DEAD:
        bob = 2.0
    elif mood == PetMood.SLEEPY:
        bob = math.sin(phase * 0.4) * 0.8

    # 猫约占宽度 72%，右侧留给气泡
    cat_h = int(box.height() * 0.92)
    sprite = load_sprite(mood)
    cat_pm = _scale_nearest(sprite, max(24, cat_h))

    cat_x = box.x() + (box.width() - cat_pm.width()) * 0.38 - 4
    cat_y = box.y() + (box.height() - cat_pm.height()) * 0.55 + bob

    # 轻阴影（像素块）
    p.fillRect(
        QRectF(cat_x + 4, cat_y + cat_pm.height() - 4, cat_pm.width() - 8, 4),
        QColor(0, 0, 0, 40),
    )

    p.drawPixmap(int(cat_x), int(cat_y), cat_pm)

    # 对话框在猫头右上
    bubble_origin = QPointF(
        cat_x + cat_pm.width() * 0.72,
        cat_y + cat_pm.height() * 0.08,
    )
    _draw_pixel_bubble(p, bubble_origin, mood, alert_flash, phase)

    p.restore()


def render_pet_pixmap(
    size: int,
    mood: PetMood,
    *,
    phase: float = 0.0,
    alert_flash: bool = False,
    blink: bool = False,
    dpr: float = 1.0,
) -> QPixmap:
    px = max(16, int(size * dpr))
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)
    painter = QPainter(pm)
    paint_companion(
        painter,
        QRectF(0, 0, size, size),
        mood,
        phase=phase,
        alert_flash=alert_flash,
        blink=blink,
    )
    painter.end()
    return pm


def make_pet_icon(mood: PetMood, size: int = 64) -> QIcon:
    sprite = load_sprite(mood)
    pm = _scale_nearest(sprite, size)
    # 画到正方形透明底
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    x = (size - pm.width()) // 2
    y = (size - pm.height()) // 2
    p.drawPixmap(x, y, pm)
    p.end()
    return QIcon(out)
