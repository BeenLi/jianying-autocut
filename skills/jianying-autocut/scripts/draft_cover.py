# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""剪映草稿的封面（首页卡片上那张图）：<草稿目录>/draft_cover.jpg

剪映默认拿时间线第一帧当封面，开头有渐显、黑场时卡片就是全黑的。build.py 生成草稿后会自动调这里；
封面图做好以后（cover.py），再单独跑一次把它换成正式封面。

用法:
  uv run --script draft_cover.py --work W --name 草稿名                # 按下面的规则自动选
  uv run --script draft_cover.py --work W --name 草稿名 --image 图.png  # 指定一张图

规则（从上往下，先有的用）：
  1. --image 指定的图
  2. <素材目录>/封面/ 里的封面图（cover.py 出的小红书封面；有横竖两版时用和成片方向一致的，同方向取最新的）
  3. 成片第一个不黑的画面：从第一个镜头起每 0.5 秒看一帧，取第一帧平均亮度够的（跳过黑场和夜里全黑的开头）
注意：剪映要先 ⌘Q 退出再写（它退出时会写草稿目录），首页有缓存，改完重开剪映才看得到。
剪映里编辑保存后它可能用第一帧重新生成封面：变回去了就退出剪映再跑一次，或在剪映主轨左侧的「封面」里导入封面图。
用户自己在剪映「封面」里设过的以用户为准，不要再覆盖。
"""
import argparse
import glob
import os
import subprocess
import sys

from common import DRAFTS_DIR, have, jianying_running, load_json, read_csv

COVER_NAME = "draft_cover.jpg"
MIN_LUMA = 40             # 0–255：平均亮度低于它算黑帧（纯黑约 16，夜景一般 > 50）
STEP_S, MAX_TRIES = 0.5, 40
MAX_W = 1920


def find_cover_image(footage_dir, landscape=True):
    """素材目录的「封面」文件夹里挑一张：名字带 4x3 / 3x4 的优先取和成片方向一致的，再取最新的；没有返回 None。"""
    d = os.path.join(footage_dir, "封面")
    files = [f for ext in ("png", "jpg", "jpeg", "PNG", "JPG") for f in glob.glob(os.path.join(d, f"*小红书*.{ext}"))]
    if not files:
        return None
    want, other = ("4x3", "3x4") if landscape else ("3x4", "4x3")

    def rank(f):
        n = os.path.basename(f)
        return (0 if want in n else 2 if other in n else 1, -os.path.getmtime(f))
    return sorted(files, key=rank)[0]


def luma(path, t):
    """素材 path 第 t 秒那一帧的平均亮度（0–255）；截不出来返回 None。"""
    seek = ["-ss", f"{t:.3f}"] if t > 0 else []      # 图片文件带 -ss 0 会一帧都读不出来
    r = subprocess.run(["ffmpeg", "-loglevel", "error", *seek, "-i", path, "-frames:v", "1",
                        "-vf", "scale=32:18,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    return sum(r.stdout) / len(r.stdout) if r.returncode == 0 and r.stdout else None


def first_bright_frame(shots, luma_at=luma):
    """成片里第一个不黑的画面 → (素材路径, 素材内秒数)；都黑就退回第一个镜头的中间。shots：[(路径, 入点秒, 时长秒)]。"""
    tries = broken = 0
    for path, a, d in shots:
        t = a + STEP_S                  # 入点后 0.5 秒起：避开入点那一帧的转场 / 晃动
        while t < a + d and tries < MAX_TRIES:
            tries += 1
            v = luma_at(path, t)
            if v is None:               # 这段素材截不出画面：换下一个镜头，连着两段都不行就不试了
                broken += 1
                break
            if v >= MIN_LUMA:
                return path, t
            t += STEP_S
        if tries >= MAX_TRIES or broken >= 2:
            break
    path, a, d = shots[0]
    return path, a + d / 2


def write_jpg(src, dst, t=None, flip=False):
    """图片或视频的一帧 → dst（JPEG，宽不超过 1920）。成功返回 True。"""
    cmd = ["ffmpeg", "-loglevel", "error", "-y"]
    if t is not None:
        cmd += ["-ss", f"{t:.3f}"]
    vf = f"scale='min({MAX_W},iw)':-2" + (",hflip,vflip" if flip else "")
    cmd += ["-i", src, "-frames:v", "1", "-vf", vf, "-q:v", "2", "-f", "image2", "-c:v", "mjpeg", dst + ".tmp"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not os.path.exists(dst + ".tmp") or os.path.getsize(dst + ".tmp") == 0:
        if os.path.exists(dst + ".tmp"):
            os.remove(dst + ".tmp")
        return False
    os.replace(dst + ".tmp", dst)
    return True


def set_cover(draft_dir, work, image=None):
    """给草稿写封面。返回一句说明（写成了什么 / 为什么没写）。任何失败都只是没有封面，不影响草稿本身。"""
    dst = os.path.join(draft_dir, COVER_NAME)
    if not os.path.isdir(draft_dir):
        return f"没有这个草稿目录：{draft_dir}"
    if not have("ffmpeg"):
        return "没有 ffmpeg，草稿封面没写（剪映会用时间线第一帧）"
    inv = {r["path"]: r for r in read_csv(os.path.join(work, "inventory.csv"))}
    rows = read_csv(os.path.join(work, "shots.csv"))
    if not rows:
        return "shots.csv 是空的，草稿封面没写"
    first = inv.get(rows[0]["source"], {})
    landscape = int(first.get("width") or 16) >= int(first.get("height") or 9)
    image = image or find_cover_image(os.path.dirname(os.path.abspath(work)), landscape)
    if image:
        if not os.path.exists(image):
            return f"封面图不存在：{image}"
        return f"草稿封面：{image}" if write_jpg(image, dst) else f"封面图转不了（{image}），草稿封面没写"
    sdr = load_json(os.path.join(work, "sdr.json"), default={}, kind=dict).get("clips", {})
    orient = load_json(os.path.join(work, "orientation.json"), default={}, kind=dict).get("clips", {})

    def real(src):      # HDR 素材从 SDR 副本截，颜色才不发灰
        c = sdr.get(inv.get(src, {}).get("clip_id"), {}).get("sdr")
        return c if c and os.path.exists(c) else src
    shots = [(real(r["source"]), int(r["in_us"]) / 1e6, int(r["dur_us"]) / 1e6) for r in rows[:6]]
    path, t = first_bright_frame(shots)
    src = next((r["source"] for r in rows[:6] if real(r["source"]) == path), rows[0]["source"])
    flip = orient.get(inv.get(src, {}).get("clip_id"), {}).get("rotate") == 180
    if write_jpg(path, dst, t, flip):
        return f"草稿封面：成片第一个不黑的画面（{os.path.basename(src)} @ {t:.1f}s）。封面图做好后跑 draft_cover.py 换成正式封面"
    return "截不出画面，草稿封面没写（剪映会用时间线第一帧）"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--name", required=True, help="草稿名")
    ap.add_argument("--image", help="封面图；不给就按规则自动选")
    ap.add_argument("--drafts-dir", default=DRAFTS_DIR)
    args = ap.parse_args(argv)
    if args.name in ("", ".", "..") or "/" in args.name:
        print(f"草稿名「{args.name}」不合法", file=sys.stderr)
        return 1
    if jianying_running():
        print("剪映正在运行：先 ⌘Q 完全退出再写草稿封面（它退出时会改草稿目录，首页也要重开才刷新）", file=sys.stderr)
        return 1
    msg = set_cover(os.path.join(args.drafts_dir, args.name), args.work, args.image)
    print(msg)
    return 0 if msg.startswith("草稿封面：") else 1


if __name__ == "__main__":
    sys.exit(main())
