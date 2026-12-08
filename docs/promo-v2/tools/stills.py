# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""准备宣传片用的静态图（全部本机打码）：素材墙缩略图、小红书封面、成片截帧。

用法: uv run --script tools/stills.py <素材目录>
"""
import pathlib
import subprocess
import sys

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent.parent
FACES = HERE / "build" / "faces"
M = pathlib.Path(sys.argv[1])
OUT = HERE / "public" / "footage"
(OUT / "wall").mkdir(parents=True, exist_ok=True)


def detect(paths):
    res = {}
    for i in range(0, len(paths), 100):
        out = subprocess.run([str(FACES), *map(str, paths[i:i + 100])], capture_output=True, text=True, check=True).stdout
        for line in out.strip().split("\n"):
            p, _, spec = line.partition("\t")
            res[p] = [tuple(map(float, r.split(","))) for r in spec.split(";") if r and r != "ERR"]
    return res


def mosaic(im, boxes, n=6):
    W, H = im.size
    for x, y, w, h in boxes:
        b = (int(max(0, (x - w * 0.35) * W)), int(max(0, (y - h * 0.6) * H)),
             int(min(W, (x + w * 1.35) * W)), int(min(H, (y + h * 1.25) * H)))
        reg = im.crop(b)
        small = reg.resize((n, max(1, round(n * reg.height / reg.width))), Image.BILINEAR)
        im.paste(small.resize(reg.size, Image.NEAREST), b)
    return im


# 1 素材墙：每段素材取第一张缩略图（_autocut/thumbs）。自动检测会漏侧脸和小脸，所以沿用 1.0 的做法：
#   只有下面逐张看过、画面里没有人的风景清晰出现，其余整张打成大马赛克。
CLEAR = {"c011", "c012", "c013", "c020", "c021", "c029", "c031", "c034", "c035", "c036", "c038", "c055", "c057", "c084", "c100"}
thumbs = sorted((M / "_autocut" / "thumbs").glob("c*.jpg"))
first = {}
for t in thumbs:
    first.setdefault(t.name[:4], t)
for cid, p in first.items():
    im = Image.open(p).convert("RGB")
    im.thumbnail((240, 240))
    if cid not in CLEAR:
        im = im.resize((10, max(1, round(10 * im.height / im.width))), Image.BILINEAR).resize(im.size, Image.NEAREST)
    im.save(OUT / "wall" / f"{cid}.jpg", quality=82)
print(f"素材墙 {len(first)} 张，清晰 {len(CLEAR & set(first))} 张，其余整张马赛克")

# 2 封面（4:3）：自动检测 + 一张漏检的脸手工补框（喝水挡住了半张脸）
cover = M / "cover" / "标毅线_拉练_小红书封面_4x3.png"
im = mosaic(Image.open(cover).convert("RGB"), detect([str(cover)])[str(cover)] + [(0.176, 0.456, 0.033, 0.056)], n=5)
im.save(OUT / "cover.jpg", quality=88)

# 3 成片截帧（发布那一段的手机画框里用）
film = M / "成片" / "标毅线_拉练_正片_v2.mov"
for i, t in enumerate([40, 260, 420]):
    dst = OUT / f"film_{i}.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(film), "-frames:v", "1", "-vf", "scale=1280:-2", str(dst)], check=True)
    f = detect([str(dst)])[str(dst)]
    mosaic(Image.open(dst).convert("RGB"), f).save(dst, quality=88)
print("封面、成片截帧 → public/footage/")
