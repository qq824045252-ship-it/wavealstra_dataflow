"""从 happy.png 生成 Windows 多尺寸 ICO（像素最近邻缩放）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "pixel_cat" / "happy.png"
OUT_ICO = ROOT / "assets" / "pixel_cat" / "virtual_pet.ico"
OUT_PNG = ROOT / "assets" / "pixel_cat" / "virtual_pet_icon_256.png"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def main() -> None:
    im = Image.open(SRC).convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    w, h = im.size
    side = max(w, h)
    pad = max(2, side // 16)
    side2 = side + pad * 2
    canvas = Image.new("RGBA", (side2, side2), (0, 0, 0, 0))
    canvas.paste(im, (pad + (side - w) // 2, pad + (side - h) // 2), im)

    frames: list[Image.Image] = []
    for s in SIZES:
        frames.append(canvas.resize((s, s), Image.Resampling.NEAREST))

    frames[-1].save(OUT_PNG)
    # 多尺寸 ICO：以最大帧为基准，sizes 声明全部尺寸
    frames[-1].save(
        OUT_ICO,
        format="ICO",
        sizes=[(f.width, f.height) for f in frames],
    )

    data = OUT_ICO.read_bytes()
    count = int.from_bytes(data[4:6], "little")
    print(f"wrote {OUT_ICO} ({OUT_ICO.stat().st_size} bytes), entries={count}")
    print(f"wrote {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")
    off = 6
    for i in range(count):
        e = data[off : off + 16]
        ew = e[0] or 256
        eh = e[1] or 256
        nbytes = int.from_bytes(e[8:12], "little")
        print(f"  [{i}] {ew}x{eh} payload={nbytes}")
        off += 16


if __name__ == "__main__":
    main()
