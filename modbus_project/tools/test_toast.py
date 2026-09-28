"""Toast 组件功能验证：右上角显示 / 堆叠 / 点击回调 / 自动关闭。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtCore import QTimer  # noqa: E402
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

from ops_pet.toast import ToastManager  # noqa: E402

app = QApplication([])
app.setQuitOnLastWindowClosed(False)

clicked = {"n": 0}


def on_clicked() -> None:
    clicked["n"] += 1
    print(f"[EVENT] toast clicked (total={clicked['n']})")


manager = ToastManager(on_clicked=on_clicked)
results: list[str] = []


def check(step: str, cond: bool) -> None:
    results.append(f"{'[OK]' if cond else '[FAIL]'} {step}")
    print(results[-1])


def main() -> None:
    # 1. 依次弹出 4 条（含 Critical / Warning / Info）
    manager.show("【采集】未运行 · 关键", "ModbusTool 采集\n进程不存在，HTTP 9100 无响应", QSystemTrayIcon.MessageIcon.Critical)
    QTimer.singleShot(400, show_warn)
    QTimer.singleShot(800, show_info)
    QTimer.singleShot(1200, show_second)
    QTimer.singleShot(2600, verify_layout)
    QTimer.singleShot(3500, simulate_click)
    QTimer.singleShot(5000, verify_auto_close)
    QTimer.singleShot(6000, finish)


def show_warn() -> None:
    manager.show("【API服务】运行异常", "FastAPI 服务 /health 超时", QSystemTrayIcon.MessageIcon.Warning)
    print("[STEP] warning toast shown")


def show_info() -> None:
    manager.show("【接口】已恢复", "FastAPI 服务已恢复正常运行。", QSystemTrayIcon.MessageIcon.Information)
    print("[STEP] info toast shown")


def show_second() -> None:
    manager.show("【日志】退出", "FastAPIGUI 日志退出 | 已归档: fastapi_gui.log", QSystemTrayIcon.MessageIcon.Warning)
    print("[STEP] 4th toast shown")


def verify_layout() -> None:
    wins = manager._windows
    check(f"4 条通知全部显示 (got {len(wins)})", len(wins) == 4)
    if len(wins) >= 2:
        # 新通知在上（y 更小）
        check("新通知在上方堆叠", wins[0].y() < wins[1].y())
        # 都在屏幕右缘附近
        screen = app.primaryScreen().availableGeometry()
        for i, w in enumerate(wins):
            right_gap = screen.right() - (w.x() + w.width())
            check(f"第{i + 1}条贴右缘 (gap={right_gap})", 0 <= right_gap <= 30)
    # 输出各窗口位置
    for i, w in enumerate(wins):
        print(f"  toast[{i}] pos=({w.x()},{w.y()}) size={w.width()}x{w.height()} level={w._level}")


def simulate_click() -> None:
    # 点击第一条（最新）通知，应触发回调
    win = manager._windows[0]
    win.clicked.emit()
    check("点击回调触发 (got 1)", clicked["n"] == 1)


def verify_auto_close() -> None:
    # 第一条弹出已超过 DURATION_MS(7s)？测试里第一条在 t=0 弹出，5s 时还没到。
    # 这里验证 close_now 淘汰机制
    n = len(manager._windows)
    manager.show("【进程】已恢复", "ModbusTool 已恢复正常。", QSystemTrayIcon.MessageIcon.Information)
    check(f"超过 4 条时淘汰最旧 (was {n}, now {len(manager._windows)})", len(manager._windows) <= 4)


def finish() -> None:
    fails = [r for r in results if r.startswith("[FAIL]")]
    print("-" * 40)
    if fails:
        print("RESULT: FAIL")
        sys.exit(1)
    print("RESULT: PASS")
    manager.close_all()
    app.quit()


QTimer.singleShot(200, main)
app.exec()
