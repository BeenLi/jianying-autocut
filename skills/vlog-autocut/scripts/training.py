# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow"]
# ///
"""训练片片头（可选）：W/training.json → 一段交代场地和训练计划的动画 mp4，登记成图形素材放在正片最前面

用法:
  uv run --script training.py --work W --check                  # 只读配置和轨迹：计划、全长、截在哪，不渲染
  uv run --script training.py --work W --preview 6              # 出第 6 秒的一张图 W/training_preview.png，先看样子
  uv run --script training.py --work W [--res 1080]             # 出 1080p 预览
  uv run --script training.py --work W --res 2160 --register    # 出 4K 成片，并登记成图形素材（新编号）
  uv run --script training.py --work W --cover c005@4.5 [--ratio auto|4:3|3:4] [--replace]   # 训练封面（小红书）

  · 画面：左边标题（这次练什么）、日期 · 场地，下面逐行亮出训练计划（每段一根条，长度按距离）；
    右边是 GPX 轨迹一笔画出来，按计划分段上色，下面里程数跟着走。没有 GPX 就只有左边
  · GPX 比计划长（跑完忘了停表）时按计划总距离截断，多出来的不画；--check 会写截在哪
  · 不联网：轨迹只画线，不取地图底图，坐标不发给任何服务
  · 封面：一帧素材铺满，压暗的一侧写训练类别、标题、日期、场地、训练计划（有 GPX 再加一个轨迹小图），
    输出到 <素材目录>/封面/<标题>-训练封面-小红书4x3.png，并换掉最近那个剪映草稿的首页封面
  · 没有声音（静音音轨），BGM 照常从正片开头铺；输出到 <素材目录>/training/<名>_训练片头_<4K|1080p>.mp4
写法和字段见 references/training.md。
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

from common import load_json, read_csv, write_csv
from opening import register_rows

FPS = 30
DEFAULT_FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"     # index 2 = W6（粗），0 = W3
SPORTS = {"run": "跑步", "ride": "骑行", "strength": "力量"}
SEG_COLORS = [(120, 220, 200), (255, 150, 60), (120, 170, 255), (240, 110, 150), (210, 210, 120)]
KEYS = {"sport", "title", "date", "venue", "gpx", "plan", "bg", "route_km", "dur", "name"}
SEG_KEYS = {"label", "km", "pace", "speed", "detail", "color"}


# ---------------- 配置和轨迹（纯计算，可测试）----------------
def pace_s(p):
    """配速 "6:30" / "6'30" / "6'30\"" / 390 → 每公里秒数。"""
    if isinstance(p, (int, float)):
        return float(p)
    m = re.fullmatch(r"\s*(\d+)\s*[:'′’]\s*(\d{1,2})\s*[\"″”]?\s*", str(p))
    if not m:
        raise ValueError(f"配速写成 6'30 或 6:30（每公里几分几秒），不是 {p!r}")
    return int(m.group(1)) * 60 + int(m.group(2))


def fmt_pace(sec):
    sec = round(sec)
    return f"{sec // 60}'{sec % 60:02d}\""


def check_config(cfg):
    """返回 errs 列表；配置写坏时信息直接给用户看。"""
    errs = []
    if not isinstance(cfg, dict):
        return ["training.json 要是一个对象"]
    extra = sorted(set(cfg) - KEYS)
    if extra:
        errs.append(f"training.json 有不认识的键 {'、'.join(extra)}（只能写 {'、'.join(sorted(KEYS))}）")
    if cfg.get("sport", "run") not in SPORTS:
        errs.append(f"sport 只能是 {' / '.join(SPORTS)}，不是 {cfg.get('sport')!r}")
    if not str(cfg.get("title", "")).strip():
        errs.append("缺 title（这次练什么，比如「周一 10KM 慢跑」）")
    plan = cfg.get("plan")
    if not isinstance(plan, list) or not plan:
        errs.append("缺 plan：训练计划，一段一项，比如 [{\"label\": \"慢跑\", \"km\": 9, \"pace\": \"6:30\"}]")
        return errs
    for k, seg in enumerate(plan, 1):
        if not isinstance(seg, dict) or not str(seg.get("label", "")).strip():
            errs.append(f"plan 第 {k} 段缺 label")
            continue
        extra = sorted(set(seg) - SEG_KEYS)
        if extra:
            errs.append(f"plan 第 {k} 段有不认识的键 {'、'.join(extra)}（只能写 {'、'.join(sorted(SEG_KEYS))}）")
        if "km" in seg and (not isinstance(seg["km"], (int, float)) or seg["km"] <= 0):
            errs.append(f"plan 第 {k} 段的 km 要是正数")
        if "pace" in seg:
            try:
                pace_s(seg["pace"])
            except ValueError as e:
                errs.append(f"plan 第 {k} 段：{e}")
        if "speed" in seg and (not isinstance(seg["speed"], (int, float)) or seg["speed"] <= 0):
            errs.append(f"plan 第 {k} 段的 speed 要是正数（km/h）")
        if not any(x in seg for x in ("km", "pace", "speed", "detail")):
            errs.append(f"plan 第 {k} 段至少写 km、pace、speed、detail 之一")
    return errs


def seg_text(seg):
    """一段计划右边那行小字：9 km · 6'30"/km、40 km · 28 km/h、5×5 · 80kg。"""
    parts = []
    if seg.get("km") is not None:
        parts.append(f"{seg['km']:g} km")
    if seg.get("pace") is not None:
        parts.append(f"{fmt_pace(pace_s(seg['pace']))}/km")
    if seg.get("speed") is not None:
        parts.append(f"{seg['speed']:g} km/h")
    if seg.get("detail"):
        parts.append(str(seg["detail"]))
    return " · ".join(parts)


def plan_km(cfg):
    """计划总距离；有一段没写 km 就返回 None（不按计划截轨迹）。"""
    kms = [s.get("km") for s in cfg["plan"]]
    return float(sum(kms)) if all(isinstance(k, (int, float)) for k in kms) else None


def _hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def load_track(path):
    """GPX → [(lat, lon, 累计米)]。手表写了逐点距离（COROS 的 gpxdata:distance）就用它，否则按球面距离累加。"""
    pts, dist = [], []
    for el in ET.parse(path).iter():
        if not el.tag.endswith("trkpt"):
            continue
        pts.append((float(el.get("lat")), float(el.get("lon"))))
        d = next((c.text for c in el.iter() if c.tag.endswith("distance") and c.text), None)
        dist.append(float(d) if d is not None else None)
    if len(pts) < 2:
        raise ValueError(f"{path} 里没有轨迹点")
    if any(d is None for d in dist):
        dist = [0.0]
        for a, b in zip(pts, pts[1:]):
            dist.append(dist[-1] + _hav(a, b))
    return [(la, lo, d) for (la, lo), d in zip(pts, dist)]


def cut_track(track, km):
    """截到 km 公里（最后一点插值落在正好 km 处）。km 为 None 或不短于全长时原样返回。"""
    end = km * 1000 if km else None
    if end is None or end >= track[-1][2]:
        return track
    out = []
    for p, q in zip(track, track[1:]):
        out.append(p)
        if q[2] >= end:
            f = (end - p[2]) / (q[2] - p[2]) if q[2] > p[2] else 0
            out.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, end))
            return out
    return track


def project(track, box):
    """经纬度 → box (x0, y0, x1, y1) 里的像素点，等比例、居中（经度按纬度余弦缩）。"""
    lat0 = sum(p[0] for p in track) / len(track)
    xs = [p[1] * math.cos(math.radians(lat0)) for p in track]
    ys = [p[0] for p in track]
    x0, y0, x1, y1 = box
    w, h = max(xs) - min(xs) or 1e-9, max(ys) - min(ys) or 1e-9
    s = min((x1 - x0) / w, (y1 - y0) / h)
    ox = x0 + ((x1 - x0) - w * s) / 2
    oy = y0 + ((y1 - y0) - h * s) / 2
    return [(ox + (x - min(xs)) * s, oy + (max(ys) - y) * s) for x, y in zip(xs, ys)]


def seg_bounds(cfg):
    """每段计划在轨迹上的起止米数（只在每段都写了 km 时有）。"""
    out, t = [], 0.0
    for s in cfg["plan"]:
        if not isinstance(s.get("km"), (int, float)):
            return None
        out.append((t, t + s["km"] * 1000))
        t += s["km"] * 1000
    return out


def timeline(cfg):
    """各元素出现的时刻（秒）。先亮标题、场地，再逐行亮出计划，最后轨迹一笔画完（条跟着里程涨），停 2 秒让人看清再切正片。"""
    n = len(cfg["plan"])
    rows = [1.4 + 0.45 * k for k in range(n)]
    r0 = rows[-1] + 0.7
    dur = float(cfg.get("dur", r0 + 4.0 + 2.0))
    r1 = max(r0 + 1.5, min(r0 + 4.0, dur - 1.5))
    return {"dur": dur, "title": 0.3, "sub": 0.8, "route": (r0, r1), "rows": rows, "row_fill": 0.9}


def font_at(path, size, bold=False):
    """取字体：.ttc 里 index 2 是粗体（冬青黑体 W6）、0 是常规；单个 .ttf / .otf 只有一种。"""
    from PIL import ImageFont
    idx = (2 if bold else 0) if path.lower().endswith(".ttc") else 0
    return ImageFont.truetype(path, size, index=idx)


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


# ---------------- 渲染 ----------------
class Card:
    def __init__(self, cfg, track, res, font, bg=None):
        from PIL import Image, ImageFont
        self.Image = Image
        self.cfg, self.H = cfg, res
        self.W = res * 16 // 9
        self.k = res / 1080
        self.font = font
        self.F = lambda size, bold=False: font_at(font, round(size * self.k), bold)
        self.tl = timeline(cfg)
        self.track = track
        self.bounds = seg_bounds(cfg)
        self.colors = [tuple(s.get("color") or SEG_COLORS[i % len(SEG_COLORS)]) for i, s in enumerate(cfg["plan"])]
        if track:
            K = self.k
            self.pts = project(track, (1120 * K, 170 * K, 1800 * K, 800 * K))
        self.base = self._base(bg)

    def _base(self, bg):
        from PIL import ImageDraw, ImageFilter
        if bg is not None:
            im = bg.convert("RGB").resize((self.W, self.H)).filter(ImageFilter.GaussianBlur(24 * self.k))
            im = self.Image.blend(im, self.Image.new("RGB", im.size, (8, 10, 14)), 0.62)
        else:
            im = self.Image.new("RGB", (self.W, self.H), (12, 14, 20))
            d = ImageDraw.Draw(im)
            for y in range(self.H):                     # 竖向渐变
                c = round(12 + 16 * y / self.H)
                d.line([(0, y), (self.W, y)], fill=(c, c + 2, c + 8))
        return im

    def _color_at(self, m):
        if not self.bounds:
            return self.colors[0]
        for (a, b), c in zip(self.bounds, self.colors):
            if m <= b:
                return c
        return self.colors[-1]

    def progress(self, t):
        """轨迹画到了第几米（没有轨迹时 None）。"""
        if not self.track:
            return None
        t0, t1 = self.tl["route"]
        x = max(0.0, min(1.0, (t - t0) / (t1 - t0)))
        return x * x * (3 - 2 * x) * self.track[-1][2]      # 慢起慢停，中间匀速跑

    def frame(self, t):
        from PIL import ImageDraw
        K, tl, cfg = self.k, self.tl, self.cfg
        upto = self.progress(t)
        im = self.base.copy()
        fade = ease(t / 0.6)
        ov = self.Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        left = 140 * K if self.track else 360 * K
        # 标题、日期 · 场地：上浮淡入
        a = ease((t - tl["title"]) / 0.6)
        tag = SPORTS[cfg.get("sport", "run")] + "训练"
        d.text((left, (150 + 20 * (1 - a)) * K), tag, font=self.F(34, True), fill=(255, 150, 60, round(255 * a)))
        d.text((left, (200 + 20 * (1 - a)) * K), cfg["title"], font=self.F(84, True), fill=(255, 255, 255, round(255 * a)))
        a = ease((t - tl["sub"]) / 0.6)
        sub = " · ".join(x for x in (cfg.get("date", ""), cfg.get("venue", "")) if x)
        if sub:
            d.text((left, (320 + 14 * (1 - a)) * K), sub, font=self.F(36), fill=(220, 225, 235, round(230 * a)))
        # 训练计划：逐行亮出，条按距离比例填满
        a = ease((t - tl["rows"][0] + 0.4) / 0.5)
        d.text((left, 430 * K), "训练计划", font=self.F(30, True), fill=(200, 205, 215, round(255 * a)))
        total_km = plan_km(cfg)
        bar_w = 760 * K if self.track else 1200 * K
        y = 490 * K
        for k, seg in enumerate(cfg["plan"]):
            a = ease((t - tl["rows"][k]) / 0.5)
            if a <= 0:
                break
            c = self.colors[k]
            dy = 18 * (1 - a) * K
            d.text((left, y + dy), seg["label"], font=self.F(46, True), fill=c + (round(255 * a),))
            d.text((left + 210 * K, y + 8 * K + dy), seg_text(seg), font=self.F(38), fill=(240, 240, 245, round(255 * a)))
            if total_km:
                if upto is not None and self.bounds:     # 有轨迹：条跟着里程走，跑到哪一段哪一段在涨
                    a0, a1 = self.bounds[k]
                    fill = max(0.0, min(1.0, (upto - a0) / (a1 - a0)))
                else:
                    fill = ease((t - tl["rows"][k] - 0.2) / tl["row_fill"])
                by = y + 70 * K
                d.rounded_rectangle([left, by, left + bar_w, by + 12 * K], radius=6 * K, fill=(255, 255, 255, round(40 * a)))
                w = bar_w * seg["km"] / total_km * fill
                if w > 2:
                    d.rounded_rectangle([left, by, left + w, by + 12 * K], radius=6 * K, fill=c + (round(255 * a),))
            y += 120 * K
        # 轨迹：一笔画出来（绕圈跑时后一圈会盖住前一圈，所以线一律白色），小点用当前这段计划的颜色，下面里程跟着走
        if self.track:
            if upto > 0:
                pts, tr = self.pts, self.track
                for i in range(1, len(pts)):
                    if tr[i - 1][2] > upto:
                        break
                    d.line([pts[i - 1], pts[i]], fill=(255, 255, 255, 200), width=round(6 * K))
                i = max(j for j in range(len(tr)) if tr[j][2] <= upto) if upto > 0 else 0
                hx, hy = pts[i]
                r = 13 * K
                d.ellipse([pts[0][0] - 9 * K, pts[0][1] - 9 * K, pts[0][0] + 9 * K, pts[0][1] + 9 * K],
                          fill=(255, 255, 255, 255))
                d.ellipse([hx - r, hy - r, hx + r, hy + r], fill=(255, 255, 255, 255), outline=self._color_at(upto) + (255,),
                          width=round(5 * K))
                km = upto / 1000
                d.text((1120 * K, 860 * K), f"{km:.1f}", font=self.F(72, True), fill=(255, 255, 255, 255))
                d.text((1120 * K + self.F(72, True).getlength(f"{km:.1f}") + 14 * K, 892 * K), "km",
                       font=self.F(34), fill=(210, 215, 225, 255))
        im = im.convert("RGBA")
        im.alpha_composite(ov)
        im = im.convert("RGB")
        if fade < 1:
            im = self.Image.blend(self.Image.new("RGB", im.size, (0, 0, 0)), im, fade)
        return im


# ---------------- 训练封面 ----------------
def cover_layout(ratio):
    """封面版式：(画布宽高, 文字区 (x0, y0, x1), 压暗方向, 轨迹小图框或 None 的位置)。
    4:3（横屏片）文字在左半边、从左往右压暗；3:4（竖屏片）文字在下半部、从下往上压暗。"""
    if ratio == "4:3":
        return {"size": (1440, 1080), "text": (88, 110, 760), "shade": "left", "route": (88, 800, 470, 1000)}
    return {"size": (1242, 1656), "text": (80, 860, 1162), "shade": "bottom", "route": (900, 110, 1160, 370)}


def make_cover(cfg, track, hero, ratio, font):
    """hero（PIL 图）铺满 → 压暗 → 写类别、标题、日期 · 场地、训练计划；有轨迹画一个白色小轨迹。"""
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    L = cover_layout(ratio)
    W, H = L["size"]
    im = ImageOps.fit(hero.convert("RGB"), (W, H), Image.LANCZOS)
    shade = Image.new("L", (W, H))
    sd = ImageDraw.Draw(shade)
    if L["shade"] == "left":
        for x in range(W):
            sd.line([(x, 0), (x, H)], fill=round(225 * max(0.0, 1 - x / (W * 0.62)) ** 0.8))
    else:
        for y in range(H):
            sd.line([(0, y), (W, y)], fill=round(230 * max(0.0, (y - H * 0.42) / (H * 0.58)) ** 0.8))
    im = Image.composite(Image.new("RGB", (W, H), (8, 10, 14)), im, shade)
    d = ImageDraw.Draw(im)
    F = lambda size, bold=False: font_at(font, size, bold)
    x0, y, x1 = L["text"]
    maxw = x1 - x0

    def fit(text, size, bold=True):
        while size > 30 and F(size, bold).getlength(text) > maxw:
            size -= 4
        if F(size, bold).getlength(text) > maxw:
            raise SystemExit(f"「{text}」太长，封面上放不下：改短 title / venue")
        return F(size, bold)

    tag = SPORTS[cfg.get("sport", "run")] + "训练"
    f = F(44, True)
    tw = f.getlength(tag)
    d.rounded_rectangle([x0, y, x0 + tw + 36, y + 66], radius=12, fill=(255, 150, 60))
    d.text((x0 + 18, y + 8), tag, font=f, fill=(20, 16, 12))
    y += 100
    f = fit(cfg["title"], 132)
    d.text((x0, y), cfg["title"], font=f, fill=(255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0))
    y += f.size + 46
    for line in (cfg.get("date"), cfg.get("venue")):
        if line:
            f = fit(line, 54, bold=False)
            d.text((x0, y), line, font=f, fill=(235, 238, 245))
            y += f.size + 18
    y += 34
    d.line([(x0, y), (x0 + min(maxw, 560), y)], fill=(255, 255, 255), width=3)
    y += 34
    colors = [tuple(s.get("color") or SEG_COLORS[i % len(SEG_COLORS)]) for i, s in enumerate(cfg["plan"])]
    for seg, c in zip(cfg["plan"], colors):
        f = F(58, True)
        d.text((x0, y), seg["label"], font=f, fill=c)
        lw = max(f.getlength(sg["label"]) for sg in cfg["plan"]) + 32
        f2 = fit(seg_text(seg), 50, bold=False) if maxw - lw > 0 else F(40)
        d.text((x0 + lw, y + 6), seg_text(seg), font=f2, fill=(255, 255, 255))
        y += 84
    if track:
        bx0, by0, bx1, by1 = L["route"]
        if L["shade"] == "bottom":            # 竖版的小轨迹在右上角，落在主图上：垫一块半透明深色底
            ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(ov).rounded_rectangle(L["route"], radius=20, fill=(8, 10, 14, 150))
            im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
            d = ImageDraw.Draw(im)
        pts = project(track, (bx0 + 18, by0 + 18, bx1 - 18, by1 - 18))
        d.line(pts, fill=(255, 255, 255), width=5, joint="curve")
        d.ellipse([pts[0][0] - 8, pts[0][1] - 8, pts[0][0] + 8, pts[0][1] + 8], fill=(255, 150, 60))
    return im


def grab_frame(work, ref):
    """"c001@20" → 素材那一秒的一帧（PIL）。"""
    from PIL import Image
    m = re.fullmatch(r"(c\d+)@([\d.]+)", ref or "")
    if not m:
        raise ValueError(f"bg 写成 c001@20（素材编号@秒），不是 {ref!r}")
    inv = {r["clip_id"]: r for r in read_csv(os.path.join(work, "inventory.csv"))}
    if m.group(1) not in inv:
        raise ValueError(f"bg 的素材 {m.group(1)} 不在 inventory 里")
    out = os.path.join(work, "derived", "training_bg.jpg")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", m.group(2), "-i", inv[m.group(1)]["path"],
                    "-frames:v", "1", "-vf", "scale=1920:-2", out], check=True)
    return Image.open(out)


def render(card, out):
    n = round(card.tl["dur"] * FPS)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{card.W}x{card.H}",
           "-r", str(FPS), "-i", "-", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-shortest", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(card.frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg 出错")
    return n / FPS


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true", help="只读配置和轨迹，不渲染")
    ap.add_argument("--preview", type=float, metavar="秒", help="出这一秒的一张图 W/training_preview.png")
    ap.add_argument("--res", type=int, default=1080, choices=(1080, 2160))
    ap.add_argument("--register", action="store_true", help="把成片登记成图形素材（新编号、场景描述）")
    ap.add_argument("--font", default=DEFAULT_FONT)
    ap.add_argument("--cover", metavar="素材@秒", help="出训练封面：主图（素材@秒，或图片文件路径）")
    ap.add_argument("--ratio", choices=("auto", "4:3", "3:4"), default="auto", help="封面比例，auto 跟成片走")
    ap.add_argument("--replace", action="store_true", help="封面同名文件已存在时覆盖")
    args = ap.parse_args(argv)
    W = os.path.abspath(args.work)
    cfg = load_json(os.path.join(W, "training.json"), default=None)
    if cfg is None:
        sys.exit(f"没有 {os.path.join(W, 'training.json')}：按 references/training.md 写好再跑")
    errs = check_config(cfg)
    if errs:
        sys.exit("training.json 有问题：\n  " + "\n  ".join(errs))
    folder = os.path.dirname(W)
    track = None
    gpx = cfg.get("gpx")
    if gpx is None:
        found = [f for f in os.listdir(folder) if f.lower().endswith(".gpx")]
        gpx = os.path.join(folder, found[0]) if len(found) == 1 else None
    if gpx:
        full = load_track(gpx)
        km = cfg.get("route_km", plan_km(cfg))
        track = cut_track(full, km)
    print(f"{cfg['title']}（{SPORTS[cfg.get('sport', 'run')]}）  {cfg.get('date', '')} · {cfg.get('venue', '（没写场地）')}")
    for s in cfg["plan"]:
        print(f"  {s['label']}：{seg_text(s)}")
    if track:
        print(f"  轨迹 {os.path.basename(gpx)}：全长 {full[-1][2] / 1000:.2f} km"
              + (f"，按计划截到 {track[-1][2] / 1000:.2f} km（多出的 {(full[-1][2] - track[-1][2]) / 1000:.2f} km 不画）"
                 if track[-1][2] < full[-1][2] - 1 else "，全画"))
        pk = plan_km(cfg)
        if pk and full[-1][2] < pk * 1000 - 200:
            print(f"  ⚠ 轨迹只有 {full[-1][2] / 1000:.2f} km，比计划的 {pk:g} km 短；条按计划画，轨迹按实际画")
    else:
        print("  没有 GPX：只画标题和训练计划")
    if not cfg.get("venue"):
        print("  ⚠ 没写 venue（训练场地）：片头会少一行，问用户在哪练的")
    print(f"  片头 {timeline(cfg)['dur']:.1f}s")
    if args.check:
        return
    if args.cover:
        import cover as xhs
        inv = {r["clip_id"]: r for r in read_csv(os.path.join(W, "inventory.csv"))}
        hero_spec = xhs.parse_image(args.cover, inv, False)
        rot = {c: d_.get("rotate", 0) for c, d_ in
               load_json(os.path.join(W, "orientation.json"), default={}, kind=dict).get("clips", {}).items()}
        ratio = xhs.resolve_ratio(args.ratio, W, inv)
        safe = re.sub(r"[/:]", " ", cfg["title"]).strip()
        out = os.path.join(folder, "封面", f"{safe}-训练封面-小红书{ratio.replace(':', 'x')}.png")
        if os.path.exists(out) and not args.replace:
            sys.exit(f"{out} 已经存在：要覆盖加 --replace")
        img = make_cover(cfg, track, xhs.load_image(hero_spec, rot), ratio, args.font)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        img.save(out)
        print(f"训练封面：{out}（{img.width}×{img.height}，{ratio}）")
        print(xhs.update_draft_cover(W, out))
        return
    bg = grab_frame(W, cfg["bg"]) if cfg.get("bg") else None
    if args.preview is not None:
        out = os.path.join(W, "training_preview.png")
        Card(cfg, track, 1080, args.font, bg).frame(args.preview).save(out)
        print(f"→ {out}")
        return
    card = Card(cfg, track, args.res, args.font, bg)
    name = cfg.get("name") or os.path.basename(folder)
    out = os.path.join(folder, "training", f"{name}_训练片头_{'4K' if args.res == 2160 else '1080p'}.mp4")
    total = render(card, out)
    print(f"→ {out}（{total:.2f}s）")
    if args.register:
        inv_rows = read_csv(os.path.join(W, "inventory.csv"))
        row, cid = register_rows(inv_rows, out, total, card.W, card.H, folder="training")
        write_csv(os.path.join(W, "inventory.csv"), inv_rows, list(inv_rows[0].keys()))
        op = os.path.join(W, "orientation.json")
        o = load_json(op, default={"clips": {}}, kind=dict)
        o.setdefault("clips", {}).setdefault(cid, {}).update(graphic=True)
        with open(op, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False, indent=1)
        sp = os.path.join(W, "scene_notes.json")
        notes = load_json(sp, default={}, kind=dict)
        notes[cid] = [{"start": 0, "end": round(total, 3), "description": "训练片头：场地、训练计划和轨迹（整段用）"}]
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(notes, f, ensure_ascii=False, indent=1)
        print(f"  已登记为素材 {cid}（{total:.2f}s，图形素材）：编排第一项写点名的纯画面段 "
              f"{{\"visuals\": [{{\"clip_id\": \"{cid}\", \"at\": 0}}], \"dur\": {total:.2f}}}")


if __name__ == "__main__":
    main()
