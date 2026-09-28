"""将生成的像素猫 JPG 抠成透明 PNG，写入 ops_pet/assets/pixel_cat/。"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "assets" / "pixel_cat"

# session images 路径可通过参数传入；默认尝试常见位置
DEFAULT_MAP = {
    "happy": "7.jpg",
    "sleepy": "11.jpg",
    "worried": "10.jpg",
    "sick": "8.jpg",
    "dead": "12.jpg",
}


def to_transparent(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    pixels = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = pixels[x, y]
            # magenta chroma
            if r > 220 and g < 50 and b > 220:
                pixels[x, y] = (0, 0, 0, 0)
                continue
            # near white
            if r >= 235 and g >= 235 and b >= 235:
                pixels[x, y] = (0, 0, 0, 0)
                continue
            if (255 - r) + (255 - g) + (255 - b) < 28:
                pixels[x, y] = (0, 0, 0, 0)
    return img


def trim_alpha(img: Image.Image, pad: int = 4) -> Image.Image:
    bbox = img.getbbox()
    if not bbox:
        return img
    l, t, r, b = bbox
    l = max(0, l - pad)
    t = max(0, t - pad)
    r = min(img.width, r + pad)
    b = min(img.height, b + pad)
    return img.crop((l, t, r, b))


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: prepare_pixel_cat.py <source_images_dir>")
        return 2
    src_dir = Path(sys.argv[1])
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for mood, name in DEFAULT_MAP.items():
        path = src_dir / name
        if not path.is_file():
            print("missing", path)
            continue
        im = Image.open(path)
        im = to_transparent(im)
        im = trim_alpha(im)
        out = OUT_DIR / f"{mood}.png"
        im.save(out, "PNG")
        print(f"{mood}: {im.size} -> {out}")

    happy = OUT_DIR / "happy.png"
    if happy.is_file():
        shutil.copy(happy, OUT_DIR / "unknown.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
