# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""给图片里的人脸打马赛克（本机 Vision 检测，见 faces.swift）。

用法: uv run --script mosaic.py --faces <faces 可执行文件> 输入.jpg 输出.jpg [--extra x,y,w,h;…]
--extra：检测漏掉的脸，手工补的归一化框（左上原点）。
"""
import argparse
import subprocess

from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("src")
ap.add_argument("dst")
ap.add_argument("--faces", required=True)
ap.add_argument("--extra", default="")
ap.add_argument("--block", type=int, default=12, help="马赛克块数（脸的宽度方向）")
a = ap.parse_args()


def boxes_of(path):
    out = subprocess.run([a.faces, path], capture_output=True, text=True, check=True).stdout
    spec = out.split("\t", 1)[1].strip()
    return [tuple(map(float, r.split(","))) for r in spec.split(";") if r]


im = Image.open(a.src).convert("RGB")
W, H = im.size
boxes = boxes_of(a.src) + [tuple(map(float, r.split(","))) for r in a.extra.split(";") if r]
for x, y, w, h in boxes:
    # Vision 的框只框五官：往上扩到头发、往两边扩到耳朵，免得打码后还认得出发型轮廓
    x0, x1 = (x - w * 0.35) * W, (x + w * 1.35) * W
    y0, y1 = (y - h * 0.6) * H, (y + h * 1.25) * H
    box = tuple(int(v) for v in (max(0, x0), max(0, y0), min(W, x1), min(H, y1)))
    reg = im.crop(box)
    n = max(1, a.block // 2)
    small = reg.resize((n, max(1, round(n * reg.height / reg.width))), Image.BILINEAR)
    im.paste(small.resize(reg.size, Image.NEAREST), box)
im.save(a.dst, quality=90)
print(f"{len(boxes)} 张脸 → {a.dst}")
