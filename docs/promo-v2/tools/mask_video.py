# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""从素材切一段，逐帧检测人脸打马赛克，输出 1080p H.264（SDR）。全在本机做。

用法: uv run --script tools/mask_video.py 源.mp4 输出.mp4 --ss 4.1 --t 18 [--audio] [--vertical-fill]
  --audio          保留这段的声音（只用于自带原创音乐的快切开场；素材原声一律不要）
  --hold 3         检测到的脸在前后各 3 帧也打码（防止个别帧漏检闪出来）
  --extra 'f0-f1:x,y,w,h;…'  人工补框（帧号范围:归一化框），检测漏掉时用
竖拍素材自动加模糊背景铺满 16:9。
"""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent.parent
FACES = HERE / "build" / "faces"

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--ss", type=float, default=0); ap.add_argument("--t", type=float, required=True)
ap.add_argument("--audio", action="store_true")
ap.add_argument("--hold", type=int, default=3)
ap.add_argument("--extra", default="")
ap.add_argument("--fps", type=int, default=30)
a = ap.parse_args()

tmp = pathlib.Path(tempfile.mkdtemp(prefix="mask_"))
# 1080p、SDR（HDR 素材做色调映射）、竖拍铺模糊背景
vf = ("scale=1920:1080:force_original_aspect_ratio=decrease,"
      "split[fg][bg];[bg]scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,boxblur=40:5[bb];"
      "[bb][fg]overlay=(W-w)/2:(H-h)/2,format=rgb24")
hdr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                      "-of", "csv=p=0", a.src], capture_output=True, text=True).stdout.strip()
if hdr in ("arib-std-b67", "smpte2084"):
    vf = "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p," + vf
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a.ss), "-t", str(a.t), "-i", a.src, "-vf", vf,
                "-r", str(a.fps), str(tmp / "f_%05d.png")], check=True)
frames = sorted(tmp.glob("f_*.png"))

boxes = []
for i in range(0, len(frames), 200):
    out = subprocess.run([str(FACES), *map(str, frames[i:i + 200])], capture_output=True, text=True, check=True).stdout
    for line in out.strip().split("\n"):
        spec = line.split("\t", 1)[1] if "\t" in line else ""
        boxes.append([tuple(map(float, r.split(","))) for r in spec.split(";") if r and r != "ERR"])
for item in filter(None, a.extra.split(";")):
    rng, box = item.split(":")
    f0, f1 = map(int, rng.split("-"))
    for k in range(f0, min(f1 + 1, len(boxes))):
        boxes[k].append(tuple(map(float, box.split(","))))


def mosaic(im, x, y, w, h):
    W, H = im.size
    b = (int(max(0, (x - w * 0.35) * W)), int(max(0, (y - h * 0.6) * H)),
         int(min(W, (x + w * 1.35) * W)), int(min(H, (y + h * 1.25) * H)))
    if b[2] - b[0] < 2 or b[3] - b[1] < 2:
        return
    reg = im.crop(b)
    n = 6
    small = reg.resize((n, max(1, round(n * reg.height / reg.width))), Image.BILINEAR)
    im.paste(small.resize(reg.size, Image.NEAREST), b)


hits = 0
for k, f in enumerate(frames):
    near = [bx for j in range(max(0, k - a.hold), min(len(frames), k + a.hold + 1)) for bx in boxes[j]]
    if near:
        hits += 1
        im = Image.open(f).convert("RGB")
        for bx in near:
            mosaic(im, *bx)
        im.save(f)

cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", str(a.fps), "-i", str(tmp / "f_%05d.png")]
if a.audio:
    cmd += ["-ss", str(a.ss), "-t", str(a.t), "-i", a.src, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]
cmd += ["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.dst]
pathlib.Path(a.dst).parent.mkdir(parents=True, exist_ok=True)
subprocess.run(cmd, check=True)
shutil.rmtree(tmp)
print(f"{len(frames)} 帧，{hits} 帧打了码 → {a.dst}")
