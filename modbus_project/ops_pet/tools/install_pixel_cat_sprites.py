"""从生成的像素猫 JPG（品红底）抠透明 PNG，写入 assets/pixel_cat。"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "pixel_cat"

# 文件名由调用方传入映射；默认用 session 最新生成
DEFAULT = {
    "happy": "13.jpg",
    "worried": "14.jpg",
    "sick": "15.jpg",
    "dead": "16.jpg",
    "sleepy": "17.jpg",
}


def chroma_key(im: Image.Image) -> Image.Image:
    im = im.convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            # solid magenta / hot pink bg
            if r > 180 and b > 150 and g < 120:
                px[x, y] = (0, 0, 0, 0)
                continue
            # near pure magenta
            if r > 200 and g < 80 and b > 180:
                px[x, y] = (0, 0, 0, 0)
                continue
            # leftover pink fringes
            if r > 210 and g < 100 and b > 160 and (r + b) > g * 2.2:
                px[x, y] = (0, 0, 0, 0)
    return im


def trim(im: Image.Image, pad: int = 2) -> Image.Image:
    bb = im.getbbox()
    if not bb:
        return im
    l, t, r, b = bb
    return im.crop(
        (
            max(0, l - pad),
            max(0, t - pad),
            min(im.width, r + pad),
            min(im.height, b + pad),
        )
    )


def scale_h(im: Image.Image, height: int = 120) -> Image.Image:
    w = max(1, int(im.width * (height / im.height)))
    return im.resize((w, height), Image.Resampling.NEAREST)


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: install_pixel_cat_sprites.py <src_dir> [happy.jpg sleepy.jpg ...]")
        return 2
    src = Path(sys.argv[1])
    mapping = DEFAULT
    if len(sys.argv) >= 7:
        mapping = {
            "happy": sys.argv[2],
            "sleepy": sys.argv[3],
            "worried": sys.argv[4],
            "sick": sys.argv[5],
            "dead": sys.argv[6],
        }
    OUT.mkdir(parents=True, exist_ok=True)
    for mood, name in mapping.items():
        path = src / name
        if not path.is_file():
            print("missing", path)
            continue
        im = scale_h(trim(chroma_key(Image.open(path))))
        out = OUT / f"{mood}.png"
        im.save(out, "PNG")
        print(f"{mood}: {im.size} -> {out}")
    if (OUT / "happy.png").is_file():
        shutil.copy(OUT / "happy.png", OUT / "unknown.png")
    # 备份 canonical 原图
    base = src / mapping["happy"]
    if base.is_file():
        shutil.copy(base, OUT / "source_happy.jpg")
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
