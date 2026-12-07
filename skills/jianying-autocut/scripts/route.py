# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""可选：路线轨迹叠层（画中画）。GPX 轨迹 + shots.csv → 两条带透明通道的叠层视频，build.py --route 把它们加进草稿

  右上角小窗：小地图（走过的一段高亮）、已走里程、累计爬升、距终点、用时、现在时间
  底部进度条：海拔剖面 + 路标名字，走过的部分高亮

用法:
  uv run --script route.py --work W --check                 # 读轨迹和配置，列出每个镜头落在第几公里
  uv run --script route.py --work W --preview 8.5           # 出一张第 8.5 公里的预览图 W/route_preview.png
  uv run --script route.py --work W                         # 渲染 W/derived/ov_card.mov、ov_bar.mov，写 W/route_overlay.json
  之后: build.py … --narration W/narration_track.json --route W/route_overlay.json
  同一个素材目录要出第二个草稿时加 --tag v2：叠层存成 ov_card_v2.mov / ov_bar_v2.mov / route_overlay_v2.json，
  不覆盖第一个草稿还在引用的文件

配置 W/route.json（都可省）:
  {"gpx": "/abs/轨迹.gpx",            不写就用素材目录里唯一的那个 .gpx
   "tz_hours": 8,                     当地时间比 UTC 快几小时（GPX 和素材拍摄时间都是 UTC）
   "nodes": [[0, "老和云起"], [1.07, "老和山"]],   路标：[轨迹里程 km, 名字]，画在小地图和进度条上
   "start_clip": "c007",              成片里第一次出现这段素材时开始显示；不写就从第一个拍摄时间落在轨迹里的镜头开始
   "manual": {"c100": "15:16:30"},    拍摄时间不准的素材（别人传来的）：手工指定当地时间
   "final": ["c102"],                 这些素材出现时定在终点
   "gain_total": 1580}                手表上的累计爬升（米）；不写就用轨迹算出来的

规则：每个镜头按它的实际拍摄时刻（素材拍摄时间 + 入点）在轨迹上定位；位置只进不退（闪回的镜头停在当前位置，--check 会报出来）；
切镜头时用 0.8 秒滚到新位置；快切开场和拍摄时间早于轨迹起点的镜头不动位置。只支持横屏成片。
"""
import argparse
import bisect
import datetime as dt
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

import fx
from common import ROUTE_TRACKS, load_json, read_csv

FONTS = ["/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/PingFang.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
GAIN_STEP = 3.0            # 海拔比上一个参考点高出这么多米才计入爬升（滤掉 GPS 抖动）
FPS = 15                   # 叠层帧率：数字和小点动得慢，15 帧够了
ROLL = 0.8                 # 切镜头后用这么多秒滚到新位置
S2 = 2                     # 按 1920×1080 设计稿的 2 倍画（4K 画布上不糊）
CARD = (430 * S2, 412 * S2)             # 小窗
BAR = (1920 * S2, 170 * S2)             # 进度条（存成 1920×170）
BAR_OUT = (1920, 170)
ORANGE, WHITE, DIM = (255, 138, 36, 255), (255, 255, 255, 255), (255, 255, 255, 110)
# 在画布上的位置（和 build.py 共用 common.ROUTE_TRACKS）：小窗右、上各留 36；进度条贴底
CARD_W_FRAC, CARD_CENTER = next((w, c) for _, key, w, c in ROUTE_TRACKS if key == "card")

TRKPT = re.compile(r'<trkpt lat="([\d.-]+)" lon="([\d.-]+)">\s*<ele>([\d.-]+)</ele>\s*<time>([^<]+)</time>')


class Route:
    """一条轨迹：pts [(lon, lat, ele)]、cum 累计 km、gain 累计爬升 m、times 当地时间；nodes [(km, 名字)]。"""

    def __init__(self, pts, times, nodes=(), gain_total=None, font=None):
        if len(pts) < 2:
            raise ValueError("轨迹里不到两个带时间的点：确认 GPX 是手表 / App 导出的完整轨迹")
        self.pts, self.times = pts, times
        cum, gain, ref = [0.0], [0.0], pts[0][2]
        for a, b in zip(pts, pts[1:]):
            x = (b[0] - a[0]) * math.cos(math.radians(a[1])) * 111320
            y = (b[1] - a[1]) * 110540
            cum.append(cum[-1] + math.hypot(x, y) / 1000)
            g = gain[-1]
            if b[2] > ref + GAIN_STEP:
                g, ref = g + b[2] - ref, b[2]
            elif b[2] < ref - GAIN_STEP:
                ref = b[2]
            gain.append(g)
        if gain_total and gain[-1] > 0:
            gain = [g * gain_total / gain[-1] for g in gain]
        self.cum, self.gain, self.total = cum, gain, cum[-1]
        self.nodes = sorted((float(k), str(n)) for k, n in nodes)
        self.font_path = font or next((f for f in FONTS if os.path.exists(f)), None)
        self._c = {}

    def idx(self, km):
        return min(bisect.bisect_left(self.cum, km), len(self.pts) - 1)

    def idx_at(self, t):
        """当地时间 → 点序号（停表期间停在最后一个点）。"""
        return min(max(bisect.bisect_right(self.times, t) - 1, 0), len(self.pts) - 1)

    # ---------- 画图 ----------

    def _font(self, size, bold=False):
        if self.font_path is None:
            raise ValueError("没找到能用的字体：用 --font 指定一个字体文件")
        index = 2 if bold and self.font_path.endswith("Hiragino Sans GB.ttc") else 0
        return ImageFont.truetype(self.font_path, size, index=index)

    def _proj(self):
        if "P" not in self._c:
            s = S2
            mx, my, mw, mh = 22 * s, 20 * s, CARD[0] - 44 * s, 190 * s
            lon, lat = [p[0] for p in self.pts], [p[1] for p in self.pts]
            kx = math.cos(math.radians(lat[0]))
            sx, sy = max((max(lon) - min(lon)) * kx, 1e-9), max(max(lat) - min(lat), 1e-9)
            k = min(mw / sx, mh / sy)
            ox, oy = mx + (mw - sx * k) / 2, my + (mh - sy * k) / 2
            lo, la = min(lon), max(lat)
            self._c["P"] = [(ox + (p[0] - lo) * kx * k, oy + (la - p[1]) * k) for p in self.pts]
            self._c["ty"] = my + mh + 18 * s
        return self._c["P"]

    def _card_base(self):
        if "cb" not in self._c:
            s, P = S2, self._proj()
            im = Image.new("RGBA", CARD, (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle([0, 0, CARD[0] - 1, CARD[1] - 1], 22 * s, fill=(14, 18, 22, 190))
            d.line(P[::8] + [P[-1]], fill=DIM, width=3 * s, joint="curve")
            col_w = (CARD[0] - 44 * s) / 3
            for col, lab in enumerate(["已走", "累计爬升", "距终点"]):
                d.text((22 * s + col * col_w, self._c["ty"]), lab, font=self._font(17 * s), fill=(255, 255, 255, 170))
            for col, lab in enumerate(["用时", "现在时间"]):
                d.text((22 * s + col * col_w, self._c["ty"] + 86 * s), lab, font=self._font(17 * s), fill=(255, 255, 255, 170))
            self._c["cb"] = im
        return self._c["cb"]

    def draw_card(self, i):
        """右上角小窗（860×824，透明底）：走到第 i 个点时的样子。"""
        s, P = S2, self._proj()
        im = self._card_base().copy()
        d = ImageDraw.Draw(im)
        if i > 0:
            d.line(P[:i + 1:4] + [P[i]], fill=ORANGE, width=5 * s, joint="curve")
        for nk, _ in self.nodes:
            j = self.idx(nk)
            x, y = P[j]
            r = 4 * s
            d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE if j <= i else (255, 255, 255, 140))
        x, y = P[i]
        r = 9 * s
        d.ellipse([x - r * 1.7, y - r * 1.7, x + r * 1.7, y + r * 1.7], fill=(255, 138, 36, 90))
        d.ellipse([x - r, y - r, x + r, y + r], fill=ORANGE, outline=WHITE, width=2 * s)
        el = int((self.times[i] - self.times[0]).total_seconds())
        ty, f, fu = self._c["ty"], self._font(40 * s, bold=True), self._font(17 * s)
        row1 = [(f"{self.cum[i]:.1f}", "km"), (f"{self.gain[i]:.0f}", "m"), (f"{max(self.total - self.cum[i], 0):.1f}", "km")]
        row2 = [(f"{el // 3600}:{el % 3600 // 60:02d}", ""), (self.times[i].strftime("%H:%M"), "")]
        for r_, row in enumerate((row1, row2)):
            for col, (val, unit) in enumerate(row):
                cx, y = 22 * s + col * (CARD[0] - 44 * s) / 3, ty + 26 * s + r_ * 86 * s
                d.text((cx, y), val, font=f, fill=WHITE)
                if unit:
                    d.text((cx + d.textlength(val, font=f) + 5 * s, y + 20 * s), unit, font=fu, fill=(255, 255, 255, 170))
        return im

    def _bar_geo(self):
        if "bg" not in self._c:
            s = S2
            x0, x1, base, eh = 70 * s, BAR[0] - 70 * s, BAR[1] - 26 * s, 58 * s
            amin, amax = min(p[2] for p in self.pts), max(p[2] for p in self.pts)
            span = max(amax - amin, 1e-9)

            def X(km):
                return x0 + (x1 - x0) * km / max(self.total, 1e-9)

            def Y(a):
                return base - eh * (a - amin) / span
            prof = [(X(self.cum[j]), Y(self.pts[j][2])) for j in range(0, len(self.pts), 10)] + \
                   [(X(self.total), Y(self.pts[-1][2]))]
            lab, last_x, f = [], [-1e9, -1e9], self._font(19 * s)
            for nk, nm in self.nodes:       # 名字挨得近就错开成两行
                x, j, w = X(nk), self.idx(nk), f.getlength(nm)
                row = 0 if x - w / 2 > last_x[0] + 8 * s else 1
                ly = base - eh - 34 * s - row * 25 * s
                last_x[row] = x + w / 2
                lab.append((j, nm, x, Y(self.pts[j][2]), ly, min(max(x - w / 2, 8 * s), BAR[0] - w - 8 * s)))
            g = Image.new("RGBA", BAR, (0, 0, 0, 0))
            gd = ImageDraw.Draw(g)
            for yy in range(BAR[1]):        # 自下而上的黑色渐变，托住白字
                gd.line([(0, yy), (BAR[0], yy)], fill=(0, 0, 0, int(215 * (yy / BAR[1]) ** 1.1)))
            gd.polygon([(x0, base)] + prof + [(x1, base)], fill=(255, 255, 255, 95))
            gd.line([(x0, base), (x1, base)], fill=(255, 255, 255, 160), width=2 * s)
            self._c["bg"] = (g, x0, base, X, Y, prof, lab, f)
        return self._c["bg"]

    def draw_bar(self, i):
        """底部进度条（3840×340，透明底）：走到第 i 个点时的样子。"""
        s = S2
        g, x0, base, X, Y, prof, lab, f = self._bar_geo()
        im = g.copy()
        d = ImageDraw.Draw(im)
        xk, yk = X(self.cum[i]), Y(self.pts[i][2])
        if i > 0:
            d.polygon([(x0, base)] + [(x, y) for x, y in prof if x <= xk] + [(xk, yk), (xk, base)], fill=(255, 138, 36, 235))
        for j, nm, x, ya, ly, tx in lab:
            passed = j <= i
            d.line([(x, ya - 4 * s), (x, ly + 24 * s)], fill=(255, 255, 255, 200 if passed else 110), width=1 * s)
            d.text((tx, ly), nm, font=f, fill=WHITE if passed else (255, 255, 255, 150), stroke_width=2 * s,
                   stroke_fill=(0, 0, 0, 120))
        r = 7 * s
        d.ellipse([xk - r, yk - r, xk + r, yk + r], fill=ORANGE, outline=WHITE, width=2 * s)
        return im

    def preview(self, km, size=(1920, 1080)):
        """一张示意图：深灰底上放小窗和进度条，位置和成片里一样。"""
        i = self.idx(km)
        im = Image.new("RGBA", size, (58, 62, 68, 255))
        card = self.draw_card(i).resize((round(size[0] * CARD_W_FRAC), round(size[0] * CARD_W_FRAC * CARD[1] / CARD[0])), Image.LANCZOS)
        bar = self.draw_bar(i).resize((size[0], round(size[0] * BAR[1] / BAR[0])), Image.LANCZOS)
        im.alpha_composite(card, (round(size[0] * CARD_CENTER[0] - card.width / 2), round(size[1] * CARD_CENTER[1] - card.height / 2)))
        im.alpha_composite(bar, (0, size[1] - bar.height))
        return im.convert("RGB")


def load_gpx(path, tz_hours=8):
    """GPX → ([(lon, lat, ele)], [当地时间])。只认带海拔和时间的轨迹点。"""
    with open(path, encoding="utf-8") as f:
        s = f.read()
    pts, times = [], []
    for m in TRKPT.finditer(s):
        pts.append((float(m.group(2)), float(m.group(1)), float(m.group(3))))
        t = dt.datetime.strptime(m.group(4)[:19], "%Y-%m-%dT%H:%M:%S")
        times.append(t + dt.timedelta(hours=tz_hours))
    return pts, times


def load_config(work):
    """W/route.json（可以没有）+ 找到 GPX 文件。返回 (cfg, gpx 路径)；找不到唯一的 GPX 抛 ValueError。"""
    cfg = load_json(os.path.join(work, "route.json"), default={}, kind=dict)
    extra = sorted(set(cfg) - {"gpx", "tz_hours", "nodes", "start_clip", "manual", "final", "gain_total"})
    if extra:
        raise ValueError(f"route.json 有不认识的键 {'、'.join(extra)}")
    gpx = cfg.get("gpx")
    if gpx:
        gpx = os.path.expanduser(gpx)
        if not os.path.exists(gpx):
            raise ValueError(f"找不到轨迹文件 {gpx}")
    else:
        found = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(work)), "*.gpx")))
        if len(found) != 1:
            raise ValueError(("素材目录里没有 .gpx 文件" if not found else f"素材目录里有 {len(found)} 个 .gpx 文件")
                             + "：在 W/route.json 里写 \"gpx\": \"轨迹文件的路径\"")
        gpx = found[0]
    for n in cfg.get("nodes", []):
        if not (isinstance(n, (list, tuple)) and len(n) == 2 and isinstance(n[0], (int, float)) and isinstance(n[1], str)):
            raise ValueError(f"route.json 的 nodes 每一项写成 [里程 km, \"名字\"]，现在是 {n!r}")
    return cfg, gpx


def _clip_time(cfg, row, shot, day):
    """这个镜头开始时的当地时间；拍摄时间读不出来返回 None。manual 里的素材用手工指定的时间。"""
    cid = row["clip_id"]
    manual = cfg.get("manual", {})
    if cid in manual:
        h, m, s = (list(map(int, str(manual[cid]).split(":"))) + [0, 0])[:3]
        return dt.datetime.combine(day, dt.time(h, m, s))
    try:
        t = dt.datetime.fromisoformat(str(row.get("shot_time", ""))[:19])
    except ValueError:
        return None
    return t + dt.timedelta(hours=cfg.get("tz_hours", 8)) + dt.timedelta(seconds=float(shot["in_s"]))


def plan_keys(route, shots, inv, cfg):
    """每个镜头在轨迹上的起止点。返回 (叠层开始的成片秒, [{start, dur, a, b, clip_id, true}])。
    a / b：这个镜头开始、结束时显示的点序号；true：按拍摄时间算出的真实位置（a 比它大说明被前面的镜头顶住了）。"""
    last, day = len(route.pts) - 1, route.times[0].date()
    final, start_clip = set(cfg.get("final", [])), cfg.get("start_clip")
    t_on = None
    for r in shots:
        row = inv[r["source"]]
        if r.get("kind") == "opening":
            continue
        if start_clip is not None:
            if row["clip_id"] == start_clip:
                t_on = float(r["start_s"])
                break
        else:
            t0 = _clip_time(cfg, row, r, day)
            if t0 is not None and route.times[0] <= t0 <= route.times[-1]:
                t_on = float(r["start_s"])
                break
    if t_on is None:
        raise ValueError(f"成片里没有 start_clip={start_clip}" if start_clip is not None else
                         "成片里没有一个镜头的拍摄时间落在轨迹的时间范围里：检查 tz_hours，或用 start_clip / manual 指定")
    keys, cur = [], 0
    for r in shots:
        st, du = float(r["start_s"]), float(r["dur_s"])
        if st < t_on - 1e-6:
            continue
        row = inv[r["source"]]
        cid = row["clip_id"]
        t0 = None if r.get("kind") == "opening" else _clip_time(cfg, row, r, day)
        if cid in final:
            a = b = last
        elif t0 is None or t0 < route.times[0]:
            a = b = cur                                 # 拍摄时间早于起点、或读不出来：停在当前位置
        elif t0 > route.times[-1]:
            a = b = last
        else:
            a, b = route.idx_at(t0), route.idx_at(t0 + dt.timedelta(seconds=du))
        true = a
        a = max(a, cur)                                 # 只进不退
        b = max(b, a)
        keys.append({"start": st, "dur": du, "a": a, "b": b, "clip_id": cid, "true": true})
        cur = b
    return t_on, keys


def frame_seq(keys, t_on, total, fps=FPS, roll=ROLL):
    """逐帧的点序号：镜头内从 a 匀速走到 b；切镜头后的 roll 秒里从上一个镜头的终点缓出滚过来。"""
    n = int(round((total - t_on) * fps))
    seq, k = [], 0
    for f in range(n):
        t = t_on + f / fps
        while k + 1 < len(keys) and t >= keys[k + 1]["start"] - 1e-9:
            k += 1
        key = keys[k]
        i = key["a"] + (key["b"] - key["a"]) * min(1, max(0, (t - key["start"]) / max(key["dur"], 1e-6)))
        if k > 0 and t - key["start"] < roll:
            p, x = keys[k - 1]["b"], (t - key["start"]) / roll
            i = p + (i - p) * (1 - (1 - x) ** 3)
        seq.append(int(round(i)))
    return seq


def _runs(seq):
    runs = []
    for v in seq:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    return runs


_ROUTE = None


def _init_worker(pts, times, nodes, gain, font):
    """子进程里重建轨迹对象（macOS 的多进程是 spawn，父进程的全局变量带不过去）。"""
    global _ROUTE
    _ROUTE = Route(pts, times, nodes, font=font)
    _ROUTE.gain = gain


def _render_one(job):
    i, tmp = job
    _ROUTE.draw_card(i).save(f"{tmp}/card_{i:05d}.png", compress_level=1)
    _ROUTE.draw_bar(i).resize(BAR_OUT, Image.LANCZOS).save(f"{tmp}/bar_{i:05d}.png", compress_level=1)


def render(route, seq, work, fps=FPS, tag=""):
    """渲染两条带透明通道的 ProRes 4444 叠层。返回 {card: {path, w, h}, bar: {…}}。"""
    from multiprocessing import Pool
    tmp = os.path.join(work, "_ovframes")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    os.makedirs(os.path.join(work, "derived"), exist_ok=True)
    route._font(10)                # 没有字体就在这里报错，不等子进程里炸
    uniq = sorted(set(seq))
    with Pool(min(8, os.cpu_count() or 2), _init_worker,
              (route.pts, route.times, route.nodes, route.gain, route.font_path)) as p:
        p.map(_render_one, [(i, tmp) for i in uniq], chunksize=8)
    out, runs = {}, _runs(seq)
    for name, size in (("card", CARD), ("bar", BAR_OUT)):
        with open(f"{tmp}/{name}.txt", "w") as f:
            for v, c in runs:
                f.write(f"file '{name}_{v:05d}.png'\nduration {c / fps:.6f}\n")
            f.write(f"file '{name}_{runs[-1][0]:05d}.png'\n")
        path = os.path.join(work, "derived", f"ov_{name}{'_' + tag if tag else ''}.mov")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{tmp}/{name}.txt",
                        "-vf", f"fps={fps},format=yuva444p10le", "-c:v", "prores_ks", "-profile:v", "4444", "-q:v", "18",
                        "-vendor", "apl0", "-t", f"{len(seq) / fps:.3f}", path], check=True)
        out[name] = {"path": os.path.abspath(path), "w": size[0], "h": size[1]}
    shutil.rmtree(tmp)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true", help="只读轨迹和配置，列出每个镜头的位置，不渲染")
    ap.add_argument("--preview", type=float, metavar="KM", help="出一张这个里程处的预览图 W/route_preview.png")
    ap.add_argument("--font", help="字体文件（默认冬青黑体）")
    ap.add_argument("--tag", default="", help="文件名后缀：同一素材目录出第二个草稿时用，免得覆盖别的草稿在用的叠层")
    args = ap.parse_args(argv)
    W = args.work
    if args.tag and not re.fullmatch(r"[\w-]+", args.tag):
        print("--tag 只能用字母、数字、下划线和短横线", file=sys.stderr)
        return 1
    try:
        cfg, gpx = load_config(W)
        pts, times = load_gpx(gpx, cfg.get("tz_hours", 8))
        route = Route(pts, times, cfg.get("nodes", []), cfg.get("gain_total"), args.font)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"{os.path.basename(gpx)}：{len(pts)} 个点，{route.total:.2f} km，爬升 {route.gain[-1]:.0f} m，"
          f"{times[0]:%m-%d %H:%M} – {times[-1]:%H:%M}，路标 {len(route.nodes)} 个")
    for km, name in route.nodes:
        if km > route.total + 0.05:
            print(f"  ⚠ 路标「{name}」写的是 {km:g} km，超出了轨迹全长 {route.total:.2f} km")
    if not route.nodes:
        print("  · 没写路标（route.json 的 nodes）：小地图和进度条上不会有地名")
    if args.preview is not None:
        out = os.path.join(W, "route_preview.png")
        try:
            route.preview(args.preview).save(out)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 1
        print(f"→ {out}")
        return 0
    sp = os.path.join(W, "shots.csv")
    if not os.path.exists(sp):
        print(f"{sp} 不存在：先跑 narrate.py 排出镜头，再做轨迹叠层", file=sys.stderr)
        return 1
    shots = read_csv(sp)
    inv = {r["path"]: r for r in read_csv(os.path.join(W, "inventory.csv"))}
    aspect = [int(inv[r["source"]]["width"]) >= int(inv[r["source"]]["height"]) for r in shots if r["source"] in inv]
    if aspect and sum(aspect) * 2 < len(aspect):
        print("成片以竖屏素材为主：轨迹叠层的版式是按横屏画的，目前只支持横屏成片", file=sys.stderr)
        return 1
    try:
        t_on, keys = plan_keys(route, shots, inv, cfg)
    except (ValueError, KeyError) as e:
        print(str(e), file=sys.stderr)
        return 1
    total = max(float(r["start_s"]) + float(r["dur_s"]) for r in shots)
    seq = frame_seq(keys, t_on, total)
    print(f"成片 {total:.1f}s，叠层从 {t_on:.1f}s 开始，{len(seq)} 帧，{len(set(seq))} 张不同的图")
    for k in keys:
        gap = route.cum[k["a"]] - route.cum[k["true"]]
        line = f"  {k['start']:7.1f}s {k['clip_id']}  {route.cum[k['a']]:.2f} → {route.cum[k['b']]:.2f} km"
        if gap > 0.1:
            line += f"  ⚠ 实际拍在 {route.cum[k['true']]:.2f} km（被前面的镜头顶住了：位置只进不退）"
        if args.check or gap > 0.1:
            print(line)
    if args.check:
        print("（--check，没渲染）")
        return 0
    try:
        parts = render(route, seq, W, tag=args.tag)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        print(f"渲染失败（需要 ffmpeg）：{e}", file=sys.stderr)
        return 1
    out = os.path.join(W, f"route_overlay{'_' + args.tag if args.tag else ''}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"start": t_on, "dur": len(seq) / FPS, **parts,
                   "shots_sig": fx.shots_sig(shots, [inv[r["source"]]["clip_id"] for r in shots]),
                   "keys": [[round(k["start"], 2), k["clip_id"], round(route.cum[k["a"]], 2), round(route.cum[k["b"]], 2)]
                            for k in keys]}, f, ensure_ascii=False, indent=1)
    for p in parts.values():
        print(f"→ {p['path']}（{os.path.getsize(p['path']) / 1e6:.0f} MB）")
    print(f"→ {out}\n下一步：build.py … --route {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
