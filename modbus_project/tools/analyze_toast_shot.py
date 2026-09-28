"""精确分析截图：检测 Toast 特有元素（红色 accent 竖条 / 白色文字 / 图标区）。"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

shot = Path(r"C:\Users/user\Documents\user\modbus_project\_ui_shots\toast_e2e.png")
img = Image.open(shot).convert("RGB")
w, h = img.size
print(f"截图尺寸: {w}x{h}")

# 1. 检测红色 accent 竖条 (#ef4444 ≈ 239,68,68)
region = img.crop((w - 400, 0, w, 400))
px = region.load()
rw, rh = region.size

red_pixels = []
for y in range(rh):
    for x in range(rw):
        r, g, b = px[x, y]
        if r > 180 and g < 110 and b < 110:
            red_pixels.append((x, y))

print(f"红色像素数: {len(red_pixels)}")
if red_pixels:
    xs = [p[0] for p in red_pixels]
    ys = [p[1] for p in red_pixels]
    print(f"红色区域: x=[{min(xs)}..{max(xs)}] y=[{min(ys)}..{max(ys)}]")
    # 竖条特征：x 跨度小（3px 左右）、y 跨度大（>40）
    if max(xs) - min(xs) <= 8 and max(ys) - min(ys) > 40:
        print("[OK] 检测到红色 accent 竖条（Critical 级 Toast）")
    else:
        print("[?] 红色像素存在但形状异常")
else:
    print("[FAIL] 未检测到红色 accent 竖条")

# 2. 检测白色文字（亮像素在深色卡片上的分布）
white = [(x, y) for y in range(rh) for x in range(rw) if all(v > 200 for v in px[x, y])]
print(f"白色像素数: {len(white)}")
if white:
    xs = [p[0] for p in white]
    ys = [p[1] for p in white]
    print(f"白色区域: x=[{min(xs)}..{max(xs)}] y=[{min(ys)}..{max(ys)}]")
    if max(xs) - min(xs) > 50 and max(ys) - min(ys) > 10:
        print("[OK] 检测到白色文字（标题+正文）")
    else:
        print("[?] 白色像素存在但不足以判断为文字")
else:
    print("[FAIL] 未检测到白色文字")

ok = len(red_pixels) > 30 and len(white) > 100
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
