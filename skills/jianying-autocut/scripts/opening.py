# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow"]
# ///
"""第 4.5 步（可选）快切开场：W/opening_plan.json → 一段自带音乐和标题的开场 mp4，再登记成素材接到正片最前面

用法:
  uv run --script opening.py --work W --check                 # 只查节拍表：素材在不在、入出点越不越界，打印时间线
  uv run --script opening.py --work W [--res 1080]            # 先出 1080p 预览，看过再出 4K
  uv run --script opening.py --work W --res 2160 --register   # 出 4K 成片，并登记成素材（inventory / orientation / scene_notes）

  · 一张节拍表同时决定视频切点和原创 BGM 的鼓点：镜头长度按拍写（2 拍、1 拍、半拍、1/4 拍），越切越快
  · 全程原速：每个镜头只取素材里同样长的一段，不慢放、不定格（--check 和成片后的逐帧检查都会查）
  · 可选原声开场：一句有意思的原话（带正片同款字幕），说完重拍进快切
  · 竖拍素材裁成 16:9 时按 crop 给的高度比例取横带（主体常在画面偏下），默认取中间
  · 收尾：黑场吸一口气 → 暖光炫光 → 干净空镜上落标题和副标题
  · 输出到 <素材目录>/opening/：<name>_快切开场_<4K|1080p>.mp4 和 opening_shots.json；中间文件在 opening/work/
  · --register 把成片登记成一段图形素材（新编号，整段都能取），第 4 步写故事时把它 pin 进钩子章即可
节拍表的写法、选镜头和节奏的方法见 references/opening.md。
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys

from common import load_json, read_csv, write_csv

FPS = 30
HANDLE = 0.3                   # 中间文件前后各多取的余量（秒）
HF = round(HANDLE * FPS)
TRANSITIONS = {"slideleft": "x", "slideright": "x", "smoothup": "y", "smoothdown": "y"}
FX = {"impact", "flash", "rot+", "rot-", "hard"}
DEFAULT_FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"   # 与 cover.py 一致；index 2 是 W6，0 是 W3
LUFS, TRUE_PEAK = -16.0, -1.0
INV_FIELDS = ["clip_id", "path", "name", "folder", "duration_s", "width", "height", "fps",
              "has_audio", "rotation", "shot_time", "size_mb"]


def fr(t):
    """秒 → 帧，四舍五入（半拍不漂移）。"""
    return int(math.floor(t * FPS + 0.5))


# ---------------- 节拍表 → 时间线（纯计算，可测试）----------------
def build_timeline(plan):
    """返回 dict：intro（或 None）、shots（每镜 f0 / n / pre / post）、black、title、total_f、beat 等，单位帧。
    节拍表写坏时抛 ValueError，信息直接给用户看。"""
    bpm = float(plan.get("bpm", 120))
    beat = 60 / bpm
    intro = plan.get("intro")
    t0f = 0
    if intro:
        if intro["out"] <= intro["in"]:
            raise ValueError(f"intro 的 out（{intro['out']}）要大于 in（{intro['in']}）")
        t0f = fr(intro["out"] - intro["in"])
    shots_in = plan.get("shots") or []
    if len(shots_in) < 3:
        raise ValueError("shots 至少 3 个镜头")
    shots, b = [], 0.0
    for i, s in enumerate(shots_in):
        if s.get("beats", 0) <= 0:
            raise ValueError(f"第 {i + 1} 个镜头（{s.get('clip')}）的 beats 要大于 0")
        bad = set(s.get("fx", [])) - FX
        if bad:
            raise ValueError(f"第 {i + 1} 个镜头的特效 {sorted(bad)} 不认识，可用：{sorted(FX)}")
        f0, f1 = t0f + fr(b * beat), t0f + fr((b + s["beats"]) * beat)
        if f1 - f0 < 3:
            raise ValueError(f"第 {i + 1} 个镜头（{s['clip']}）只有 {f1 - f0} 帧，最短 3 帧（120 BPM 下 1/4 拍是 4 帧）")
        shots.append(dict(clip=s["clip"], tin=float(s["in"]), f0=f0, n=f1 - f0, fx=list(s.get("fx", [])),
                          beat=b, pre=0, post=0, trans=None))
        b += s["beats"]
    for i, s in enumerate(shots_in[:-1]):
        tr = s.get("trans")
        if not tr:
            continue
        kind, frames = (tr, 8) if isinstance(tr, str) else (tr[0], int(tr[1]))
        if kind not in TRANSITIONS:
            raise ValueError(f"第 {i + 1} 个镜头的转场 {kind} 不认识，可用：{sorted(TRANSITIONS)}")
        if frames % 2 or not 4 <= frames <= 2 * HF:
            raise ValueError(f"第 {i + 1} 个镜头的转场帧数要是 4–{2 * HF} 之间的偶数（切点落在正中），现在是 {frames}")
        if frames // 2 >= min(shots[i]["n"], shots[i + 1]["n"]):
            raise ValueError(f"第 {i + 1} 个镜头的转场 {frames} 帧太长，前后镜头放不下")
        shots[i]["trans"] = (kind, frames)
        shots[i]["post"] = frames // 2
        shots[i + 1]["pre"] = frames // 2
    fast_end = t0f + fr(b * beat)
    title = plan["title"]
    black_beats = float(plan.get("black_beats", 1.5))
    hit_f = t0f + fr((b + black_beats) * beat)
    if hit_f - fast_end < 6:
        raise ValueError("black_beats 太短：黑场至少 6 帧，才吸得住一口气")
    title_n = fr(float(title.get("beats", 9)) * beat)
    return dict(bpm=bpm, beat=beat, t0f=t0f, intro=intro, shots=shots, fast_beats=b,
                black=dict(f0=fast_end, n=hit_f - fast_end),
                title=dict(clip=title["clip"], tin=float(title["in"]), f0=hit_f, n=title_n),
                total_f=hit_f + title_n)


def check_plan(plan, inv):
    """素材在不在、每镜取的区间（含余量和转场重叠）是否落在素材里、原声有没有越过 max_out。返回 (timeline, 问题列表)。"""
    tl = build_timeline(plan)
    errs = []
    def dur(cid):
        return float(inv[cid]["duration_s"])
    segs = [(f"第 {i + 1} 个镜头", s["clip"], s["tin"] - HANDLE,
             s["tin"] + (s["n"] + s["post"]) / FPS + HANDLE) for i, s in enumerate(tl["shots"])]
    t = tl["title"]
    segs.append(("标题镜头", t["clip"], t["tin"] - HANDLE, t["tin"] + t["n"] / FPS + HANDLE))
    for name, cid, a, z in segs:
        if cid not in inv:
            errs.append(f"{name}：素材 {cid} 不在 inventory.csv 里")
            continue
        if a < 0:
            errs.append(f"{name}（{cid}）入点太靠前：连余量要从 {a:.2f}s 取，入点至少往后挪 {-a:.2f}s")
        if z > dur(cid):
            errs.append(f"{name}（{cid}）出点超出素材：要取到 {z:.2f}s，素材只有 {dur(cid):.2f}s")
    intro = plan.get("intro")
    if intro:
        cid = intro["clip"]
        if cid not in inv:
            errs.append(f"原声开场：素材 {cid} 不在 inventory.csv 里")
        elif intro["out"] > dur(cid):
            errs.append(f"原声开场（{cid}）出点 {intro['out']}s 超出素材长度 {dur(cid):.2f}s")
        if "max_out" in intro and intro["out"] > intro["max_out"]:
            errs.append(f"原声开场出点 {intro['out']}s 越过了 max_out {intro['max_out']}s（后面的话不能用）")
        for s in intro.get("subs", []):
            if not (intro["in"] <= s["start"] < s["end"] <= intro["out"] + 0.2):
                errs.append(f"原声字幕「{s['text']}」{s['start']}–{s['end']}s 不在原声区间里")
    return tl, errs


def register_rows(inv_rows, video, dur, w, h, folder="opening"):
    """把开场成片登记成新素材：下一个空闲编号（cNNN），返回 (新行, clip_id)。同一路径已登记过就更新时长并沿用编号。"""
    for r in inv_rows:
        if os.path.abspath(r["path"]) == os.path.abspath(video):
            r["duration_s"] = f"{dur:.3f}"
            return r, r["clip_id"]
    nums = [int(m.group(1)) for r in inv_rows if (m := re.fullmatch(r"c(\d+)", r["clip_id"]))]
    cid = f"c{(max(nums) + 1 if nums else 1):03d}"
    row = {k: "" for k in INV_FIELDS}
    row.update(clip_id=cid, path=video, name=os.path.basename(video), folder=folder, duration_s=f"{dur:.3f}",
               width=str(w), height=str(h), fps=str(float(FPS)), has_audio="True", rotation="0",
               size_mb=str(round(os.path.getsize(video) / 1e6, 1)) if os.path.exists(video) else "0")
    inv_rows.append(row)
    return row, cid


# ---------------- 渲染（ffmpeg + numpy + pillow）----------------
class Renderer:
    def __init__(self, plan, tl, inv, out_dir, res, font):
        self.plan, self.tl, self.inv, self.out, self.font = plan, tl, inv, out_dir, font
        self.H = res; self.W = res * 16 // 9
        self.work = os.path.join(out_dir, "work")
        self.ext = os.path.join(self.work, f"ext_{res}"); self.seg = os.path.join(self.work, f"seg_{res}")
        os.makedirs(self.ext, exist_ok=True); os.makedirs(self.seg, exist_ok=True)
        self.crop = plan.get("crop", {}); self.zoom = plan.get("zoom", {})

    def p(self, *a):
        return os.path.join(*a)

    @staticmethod
    def run(cmd):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            print(" ".join(cmd)); print(r.stderr[-3000:])
            raise SystemExit("ffmpeg 出错，见上")
        return r

    def color_chain(self, cid, path):
        W, H = self.W, self.H
        pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                             "stream=pix_fmt,color_transfer,width,height", "-of", "json", path],
                            capture_output=True, text=True)
        s = json.loads(pr.stdout)["streams"][0]
        z = float(self.zoom.get(cid, 1.0))
        rng = ":in_range=full:out_range=tv" if s.get("pix_fmt", "").startswith("yuvj") else ""
        a = self.crop.get(cid)
        if a is not None:          # 竖拍（或想取某一条横带）：按宽铺满，横带中心落在高度的 a 处
            cover = (f"scale={round(W * z)}:-2:flags=lanczos{rng},"
                     f"crop={W}:{H}:(iw-{W})/2:'max(0,min(ih-{H},ih*{a}-{H}/2))'")
        else:
            cover = (f"scale={round(W * z)}:{round(H * z)}:force_original_aspect_ratio=increase:flags=lanczos{rng},"
                     f"crop={W}:{H}")
        if s.get("color_transfer") in ("arib-std-b67", "smpte2084"):     # iPhone HLG / PQ → SDR
            return ("zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=mobius:param=0.3:desat=0,"
                    "zscale=t=bt709:m=bt709:r=tv,format=yuv420p," + cover.replace(rng, ""))
        return cover + ",format=yuv420p"

    def extract(self, cid, tin, n, tag):
        dst = self.p(self.ext, f"{tag}.mp4")
        src = self.inv[cid]["path"]
        self.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{tin - HANDLE:.3f}", "-i", src,
                  "-t", f"{n / FPS + 2 * HANDLE:.3f}", "-an",
                  "-vf", f"fps={FPS}," + self.color_chain(cid, src) + ",setsar=1",
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", dst])
        return dst

    def fx_chain(self, s):
        W, H = self.W, self.H
        n, fx, pre, post = s["n"], s["fx"], s["pre"], s["post"]
        m = n + pre + post
        chain = f"trim=start_frame={HF - pre}:end_frame={HF + n + post},setpts=PTS-STARTPTS"
        z = None; rot = ""
        if "impact" in fx:          # 缩放冲击：7 帧内 1.42 → 1.12，三次方缓出
            z = f"1.12+0.30*pow(1-min(1,max(0,on-{pre})/7),3)"
        if "rot+" in fx or "rot-" in fx:    # 旋转变焦
            sgn = 1 if "rot+" in fx else -1
            rot = f"rotate=a='{sgn}*(0.015+0.045*n/{m})':c=black,"
            z = f"1.16+0.22*on/{m}" if "hard" not in fx else f"1.22+0.30*on/{m}"
        if z:
            chain += f",{rot}zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s={W}x{H}:fps={FPS}"
        if "flash" in fx:
            chain += f",fade=t=in:st={pre / FPS:.4f}:d={min(3, n - 1) / FPS:.4f}:color=white"
        return chain + ",format=yuv420p,setsar=1", m

    def render_shot(self, s, i):
        src = self.extract_shot(s, i)
        vf, m = self.fx_chain(s)
        dst = self.p(self.seg, f"{i:02d}_{s['clip']}.mp4")
        self.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf", vf, "-frames:v", str(m),
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-r", str(FPS), dst])
        return dst

    def extract_shot(self, s, i):
        # 中间文件从 tin-HANDLE 起；转场的 pre 帧从余量里取（pre ≤ HF 由转场帧数上限保证）
        return self.extract(s["clip"], s["tin"], s["n"] + s["post"], f"{i:02d}_{s['clip']}")

    def compose_fast(self, files):
        W, tl = self.W, self.tl
        shots, t0f = tl["shots"], tl["t0f"]
        fc = [f"[{i}:v]setpts=PTS-STARTPTS,settb=1/{FPS},fps={FPS}[s{i}]" for i in range(len(files))]
        cur, cur_len, blurs = "s0", shots[0]["n"] + shots[0]["post"], []
        for i in range(1, len(files)):
            s = shots[i]; m = s["n"] + s["pre"] + s["post"]; out = f"c{i}"
            if shots[i - 1]["trans"]:
                kind, D = shots[i - 1]["trans"]; axis = TRANSITIONS[kind]
                fc.append(f"[{cur}][s{i}]xfade=transition={kind}:duration={D / FPS:.6f}:offset={(cur_len - D) / FPS:.6f}[{out}]")
                c = s["f0"] - t0f; half = D // 2; B = W // 22
                for k in range(-half, half):       # 甩镜模糊：切点处最糊，两侧递减
                    sz = max(1, round(B * (1 - abs(k + 0.5) / (half + 0.5))))
                    if axis == "x":
                        blurs.append(f"avgblur=sizeX={sz}:sizeY=1:enable='eq(n,{c + k})'")
                    else:
                        blurs.append(f"gblur=sigma=0.5:sigmaV={sz / 6:.1f}:enable='eq(n,{c + k})'")
                cur_len += m - D
            else:
                fc.append(f"[{cur}][s{i}]concat=n=2:v=1:a=0,settb=1/{FPS}[{out}]")
                cur_len += m
            cur = out
        want = tl["black"]["f0"] - t0f
        assert cur_len == want, (cur_len, want)
        fc.append(f"[{cur}]" + ",".join(blurs + ["format=yuv420p"]) + "[v]")
        args = ["ffmpeg", "-v", "error", "-y"]
        for f in files:
            args += ["-i", f]
        dst = self.p(self.seg, "80_fast.mp4")
        self.run(args + ["-filter_complex", ";".join(fc), "-map", "[v]", "-frames:v", str(want),
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-r", str(FPS), dst])
        return dst

    # ---- 文字图层 ----
    def _font(self, size, bold):
        from PIL import ImageFont
        idx = 2 if bold else 0
        try:
            return ImageFont.truetype(self.font, size, index=idx)
        except OSError:
            return ImageFont.truetype(self.font, size)

    def text_layer(self, text, font, spacing, y, glow):
        from PIL import Image, ImageDraw, ImageFilter
        W, H = self.W, self.H; s = H / 1080
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
        widths = [d.textlength(c, font=font) for c in text]
        x = (W - sum(widths) - spacing * (len(text) - 1)) / 2
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
        for c, w in zip(text, widths):
            ds.text((x, y), c, font=font, fill=(30, 12, 0, 150)); d.text((x, y), c, font=font, fill=(255, 250, 240, 255))
            x += w + spacing
        return Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(glow * s)), img)

    def make_layers(self):
        import numpy as np
        from PIL import Image, ImageDraw
        W, H = self.W, self.H; s = H / 1080
        t = self.plan["title"]
        ty = int(H * float(t.get("y", 0.28)))
        big, small = self._font(int(128 * s), True), self._font(int(40 * s), False)
        self.text_layer(t["text"], big, int(14 * s), ty, 10).save(self.p(self.work, f"title_{H}.png"))
        sub = self.text_layer(" ".join(t.get("sub", "").replace(" ", "")), small, int(10 * s), ty + int(185 * s), 4)
        if t.get("sub"):
            d = ImageDraw.Draw(sub)
            lw, cy, gap = int(120 * s), ty + int(215 * s), int(185 * s)
            for xa, xb in ((W / 2 - gap - lw, W / 2 - gap), (W / 2 + gap, W / 2 + gap + lw)):
                d.line([(xa, cy), (xb, cy)], fill=(255, 245, 230, 220), width=max(1, int(2 * s)))
        sub.save(self.p(self.work, f"tsub_{H}.png"))
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)          # 暖色径向炫光
        r = np.sqrt(((xx - W * 0.62) / W) ** 2 + ((yy - H * 0.55) / H) ** 2)
        fl = np.zeros((H, W, 4), np.uint8); fl[..., 0] = 255; fl[..., 1] = 196; fl[..., 2] = 120
        fl[..., 3] = (np.clip(1.15 - r * 1.6, 0, 1) ** 1.5 * 255).astype(np.uint8)
        Image.fromarray(fl, "RGBA").save(self.p(self.work, f"flare_{H}.png"))
        subs = []                                                # 原声字幕：正片同款（白字、55% 黑底圆角条）
        for k, line in enumerate((self.plan.get("intro") or {}).get("subs", [])):
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
            f = self._font(int(52 * s), True)
            l, tt, rr, bb = d.textbbox((0, 0), line["text"], font=f)
            tw, th = rr - l, bb - tt; px, py, cy = int(22 * s), int(12 * s), int(H * 0.925)
            x0, y0 = (W - tw) // 2 - px, cy - th // 2 - py
            d.rounded_rectangle([x0, y0, x0 + tw + 2 * px, y0 + th + 2 * py], radius=int(10 * s), fill=(0, 0, 0, 140))
            d.text(((W - tw) // 2 - l, cy - th // 2 - tt), line["text"], font=f, fill=(255, 255, 255, 255))
            p = self.p(self.work, f"sub{k}_{H}.png"); img.save(p); subs.append(p)
        return subs

    def render_intro(self, subs):
        it = self.plan["intro"]; n = self.tl["t0f"]; dur = n / FPS
        src = self.inv[it["clip"]]["path"]
        raw = self.p(self.ext, "00_intro_raw.mov")
        self.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{it['in']:.3f}", "-i", src, "-t", f"{dur:.4f}",
                  "-vf", f"fps={FPS}," + self.color_chain(it["clip"], src) + ",setsar=1",
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p",
                  "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", raw])
        fc, cur = f"[0:v]trim=end_frame={n},setpts=PTS-STARTPTS[b0];", "b0"
        for k, line in enumerate(it.get("subs", [])):
            a, z = line["start"] - it["in"], line["end"] - it["in"] + 0.15
            fc += f"[{cur}][{k + 1}:v]overlay=0:0:enable='between(t,{a:.3f},{z:.3f})'[b{k + 1}];"; cur = f"b{k + 1}"
        args = ["ffmpeg", "-v", "error", "-y", "-i", raw]
        for p in subs:
            args += ["-loop", "1", "-t", f"{dur}", "-i", p]
        dst = self.p(self.seg, "00_intro.mp4")
        self.run(args + ["-filter_complex", fc + f"[{cur}]format=yuv420p[v]", "-map", "[v]", "-frames:v", str(n),
                         "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", dst])
        wav = self.p(self.work, "intro_voice.wav")        # 原声对到 -16 LUFS，尾巴 60ms 淡出，切点不爆音
        self.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-vn", "-af",
                  f"afade=t=in:d=0.03,afade=t=out:st={dur - 0.06:.3f}:d=0.06,loudnorm=I={LUFS}:TP=-1.5:LRA=7,aresample=48000",
                  "-ar", "48000", "-ac", "2", "-t", f"{dur:.4f}", wav])
        return dst, wav

    def render_black(self):
        n = self.tl["black"]["n"]; dur = n / FPS
        dst = self.p(self.seg, "90_black.mp4")       # 最后 3 帧被暖光吃掉，接标题的炫光
        self.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={self.W}x{self.H}:r={FPS}:d={dur}",
                  "-vf", f"fade=t=out:st={dur - 3 / FPS:.4f}:d={3 / FPS:.4f}:color=0xFFE2B8,format=yuv420p",
                  "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", dst])
        return dst

    def render_title(self):
        t = self.tl["title"]; n = t["n"]; dur = n / FPS; H = self.H
        src = self.extract(t["clip"], t["tin"], n, "99_title_" + t["clip"])
        t0, rise = 0.25, 0.7
        fc = (f"[0:v]trim=start_frame={HF}:end_frame={HF + n},setpts=PTS-STARTPTS,"
              f"fade=t=in:st=0:d=0.5:color=0xFFE2B8,format=yuva420p[bg];"
              f"[1:v]format=rgba,fade=t=out:st=0.05:d=1.1:alpha=1[fl];"
              f"[2:v]format=rgba,fade=t=in:st={t0}:d={rise}:alpha=1[ti];"
              f"[3:v]format=rgba,fade=t=in:st={t0 + 0.6}:d=0.6:alpha=1[su];"
              f"[bg][fl]overlay=0:0:format=auto[a];"
              f"[a][ti]overlay=x=0:y='{H}*0.03*pow(1-min(1,max(0,(t-{t0})/{rise})),3)':eval=frame[b];"
              f"[b][su]overlay=0:0,fade=t=out:st={dur - 0.35:.3f}:d=0.35,format=yuv420p[v]")
        dst = self.p(self.seg, "99_title.mp4")
        self.run(["ffmpeg", "-v", "error", "-y", "-i", src,
                  "-loop", "1", "-t", f"{dur}", "-i", self.p(self.work, f"flare_{H}.png"),
                  "-loop", "1", "-t", f"{dur}", "-i", self.p(self.work, f"title_{H}.png"),
                  "-loop", "1", "-t", f"{dur}", "-i", self.p(self.work, f"tsub_{H}.png"),
                  "-filter_complex", fc, "-map", "[v]", "-frames:v", str(n), "-r", str(FPS),
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", dst])
        return dst


# ---------------- 原创 BGM：节拍表驱动 ----------------
def synth_bgm(tl, path, sr=48000, seed=7):
    """底鼓每拍一下、拍手 / 镲渐密；最后一段军鼓落在每个切点上，riser 推到黑场顶点硬停；
    黑场里反向镲吸气，重拍落标题，后面风铃。有原声开场时 T0 之前只有一声反向镲。"""
    import numpy as np
    beat, t0 = tl["beat"], tl["t0f"] / FPS
    total = tl["total_f"] / FPS
    fast_end = tl["black"]["f0"] / FPS; hit = tl["title"]["f0"] / FPS
    nb = int(round(tl["fast_beats"]))
    N = int(total * sr) + sr; L = np.zeros(N); R = np.zeros(N)
    rng = np.random.default_rng(seed)

    def add(sig, t, gain=1.0, pan=0.0):
        i = int(t * sr); j = min(N, i + len(sig))
        if i < 0 or j <= i:
            return
        L[i:j] += sig[:j - i] * gain * (1 - max(0, pan)); R[i:j] += sig[:j - i] * gain * (1 + min(0, pan))

    def env(d, dec):
        tt = np.arange(int(d * sr)) / sr; return tt, np.exp(-tt / dec)

    def hp(x, n=2):
        for _ in range(n):
            x = np.diff(x, prepend=0)
        return x

    def kick(big=False):
        tt, e = env(1.2 if big else 0.4, 0.35 if big else 0.12)
        ph = 2 * np.pi * np.cumsum(45 + 110 * np.exp(-tt / 0.03)) / sr
        s = np.sin(ph) * e; s[:200] += rng.normal(0, 0.3, 200) * np.linspace(1, 0, 200)
        return np.tanh(s * 1.6)

    def snare():
        tt, e = env(0.25, 0.06)
        return 0.6 * hp(rng.normal(0, 1, len(tt)), 1) * e + 0.5 * np.sin(2 * np.pi * 190 * tt) * np.exp(-tt / 0.04)

    def clap():
        tt, e = env(0.3, 0.08); m = np.zeros_like(tt)
        for o in (0, 0.011, 0.022):
            m += (tt >= o) * np.exp(-np.clip(tt - o, 0, None) / 0.012)
        return hp(rng.normal(0, 1, len(tt)), 1) * (0.5 * m + 0.5 * e) * 0.7

    def hat():
        tt, e = env(0.05, 0.012); return hp(rng.normal(0, 1, len(tt)), 2) * e * 0.25

    def sweep(n, fc, q):       # 带通扫频：Chamberlin 状态变量滤波器，中心频率逐样本变化
        x = rng.normal(0, 1, n); f = 2 * np.sin(np.pi * np.minimum(fc, 7000) / sr)
        lo = bp = 0.0; out = np.empty(n)
        for i in range(n):
            hi = x[i] - lo - q * bp; bp += f[i] * hi; lo += f[i] * bp; out[i] = bp
        return out / (np.abs(out).max() + 1e-9)

    def tone(freq, d, dec, saw=False, att=0.005):
        tt = np.arange(int(d * sr)) / sr; a = np.minimum(1, tt / att) * np.exp(-tt / dec)
        s = sum(np.sin(2 * np.pi * freq * k * tt) / k for k in range(1, 9)) if saw else np.sin(2 * np.pi * freq * tt)
        return s * a

    if t0 > 0:                 # 原声说完 → 反向镲吸一口气 → 重拍进快切
        rd = 0.4; tt = np.arange(int(rd * sr)) / sr
        add(hp(rng.normal(0, 1, len(tt)), 1) * np.exp((tt - rd) / 0.1) * 0.4, t0 - rd, 0.8)
        tt, e = env(2.0, 0.6); add(hp(rng.normal(0, 1, len(tt)), 2) * e * 0.15, t0)
    roots = [55.0, 43.65, 65.41, 49.0]                      # Am - F - C - G
    chords = [[220, 261.6, 329.6], [174.6, 220, 261.6], [261.6, 329.6, 392], [196, 246.9, 293.7]]
    span = max(1e-6, fast_end - t0)
    for bi in range(nb + 1):
        t = t0 + bi * beat; bar = (bi // 4) % 4
        if t >= fast_end - 1e-6:
            break
        add(kick(big=(bi == 0 and t0 > 0)), t, 1.3 if (bi == 0 and t0 > 0) else 0.5 + 0.4 * (t - t0) / span)
        if bi >= 6 and bi % 2 == 1:
            add(clap(), t, 0.8)
        hats = 2 if bi < 6 else 4
        for h in range(1 if hats == 2 else 0, hats):
            add(hat(), t + h * beat / hats, 0.8 if h % 2 else 0.5, pan=0.3 * (-1) ** h)
        for h in range(2):
            add(tone(roots[bar], beat / 2 * 0.9, 0.12, saw=True), t + h * beat / 2, 0.22)
        if bi % 4 == 0:
            for fq in chords[bar]:
                add(tone(fq, 4 * beat, 1.2, saw=True, att=0.3), t, 0.035, pan=0.2)
    # build-up：最后三分之一的镜头，每个切点一下军鼓，越来越响
    r0 = t0 + nb * beat * 2 / 3
    for s in tl["shots"]:
        ts = s["f0"] / FPS
        if ts >= r0:
            add(snare(), ts, 0.30 + 0.5 * (ts - r0) / max(1e-6, fast_end - r0))
    for k in range(2):
        add(snare(), fast_end - beat / 8 + k * beat / 16, 0.7)
    for s in tl["shots"]:      # 甩镜 whoosh
        if s["trans"]:
            i = tl["shots"].index(s); c = tl["shots"][i + 1]["f0"] / FPS; wd = 0.32
            n = int(wd * sr); p = np.arange(n) / n
            add(sweep(n, 600 * (12 ** p), 0.7) * np.sin(np.pi * p) ** 2, c - wd * 0.6, 0.55,
                pan=0.4 if TRANSITIONS[s["trans"][0]] == "x" else 0.0)
    rs = t0 + nb * beat * 0.45                              # riser：快切中段起，到进黑场时顶点硬停
    n = int((fast_end - rs) * sr); p = np.arange(n) / max(1, n - 1)
    ph = 2 * np.pi * np.cumsum(110 * (8 ** (p ** 1.3))) / sr
    saw = sum(np.sin(k * ph) / k for k in range(1, 7)) * 0.5 + 0.5 * np.sin(1.005 * ph)
    riser = (0.9 * sweep(n, 400 * (18 ** p), 0.9) + 0.22 * saw) * (0.08 + 0.92 * p ** 1.6)
    riser[-int(0.012 * sr):] *= np.linspace(1, 0, int(0.012 * sr))
    add(riser, rs)
    rd = min(0.45, hit - fast_end - 0.05); tt = np.arange(int(rd * sr)) / sr
    add(hp(rng.normal(0, 1, len(tt)), 1) * np.exp((tt - rd) / 0.12) * 0.5, hit - rd, 0.9)
    add(kick(big=True), hit, 1.7)
    tt, e = env(2.5, 0.7); add(np.sin(2 * np.pi * 41 * tt) * e, hit, 0.8)
    tt, e = env(3.0, 0.9); add(hp(rng.normal(0, 1, len(tt)), 2) * e * 0.18, hit)
    for fq in [110, 220, 261.6, 329.6, 440, 523.3]:
        add(tone(fq, total - hit + 1, 1.6, saw=True, att=0.01), hit, 0.08)
    pent = [880, 987.8, 1174.7, 1318.5, 1568, 1760, 1975.5, 2349.3]     # 风铃：A 小调五声音阶
    t = hit + 0.15
    while t < total - 0.8:
        fq = pent[rng.integers(len(pent))]
        add(tone(fq, 1.8, 0.5) + 0.3 * tone(fq * 2.76, 1.8, 0.2), t, 0.11, pan=float(rng.uniform(-0.6, 0.6)))
        t += float(rng.uniform(0.12, 0.38))
    irt = np.arange(int(1.2 * sr)) / sr; ir = rng.normal(0, 1, len(irt)) * np.exp(-irt / 0.3); ir /= np.abs(ir).sum() / 6
    def conv(x):
        n2 = 1 << int(np.ceil(np.log2(len(x) + len(ir))))
        return np.fft.irfft(np.fft.rfft(x, n2) * np.fft.rfft(ir, n2), n2)[:len(x)]
    L = L + 0.25 * conv(L); R = R + 0.25 * conv(R)
    n_out = int(total * sr); L, R = L[:n_out], R[:n_out]
    w = np.linspace(1, 0, int(0.5 * sr)); L[-len(w):] *= w; R[-len(w):] *= w
    st = np.stack([L, R], 1); st /= np.abs(st).max()
    import wave
    def write(x):
        with wave.open(path, "wb") as wf:
            wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(sr)
            wf.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    g = 0.5
    for _ in range(6):          # 响度对到 -16 LUFS（只量快切起点之后）；真峰值交给最后的过采样限幅
        write(st * g); I, _ = measure(path, start=t0)
        if abs(I - LUFS) < 0.3:
            break
        g *= 10 ** ((LUFS - I) / 20)
    print(f"  BGM {I:.1f} LUFS")


def measure(path, start=0.0):
    r = subprocess.run(["ffmpeg", "-nostats", "-ss", f"{start:.3f}", "-i", path, "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    tail = r[r.rindex("Summary"):]
    return (float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail).group(1)),
            float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail).group(1)))


def freeze_frames(video, skip):
    """逐帧亮度差为 0 的帧号（跳过 skip 里的区间，比如黑场）。24/25fps 素材转 30fps 的规律重复帧会被列出来，属正常。"""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", video, "-vf",
                        "scale=320:-2,signalstats,metadata=print:key=lavfi.signalstats.YDIF:file=-",
                        "-f", "null", "-"], capture_output=True, text=True)
    v = [float(x) for x in re.findall(r"YDIF=([\d.]+)", r.stdout)]
    return [i for i, x in enumerate(v) if i and x < 0.3 and not any(a <= i < b for a, b in skip)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--plan", help="节拍表，默认 W/opening_plan.json")
    ap.add_argument("--res", type=int, choices=[1080, 2160], default=1080)
    ap.add_argument("--check", action="store_true", help="只检查节拍表、打印时间线，不渲染")
    ap.add_argument("--register", action="store_true", help="把成片登记成素材（新编号、图形素材、场景描述）")
    ap.add_argument("--font", default=DEFAULT_FONT, help="标题和字幕字体（ttc 取 index 2 做粗体、0 做细体）")
    args = ap.parse_args()
    W = os.path.abspath(args.work)
    plan = load_json(args.plan or os.path.join(W, "opening_plan.json"), kind=dict)
    inv_rows = read_csv(os.path.join(W, "inventory.csv"))
    inv = {r["clip_id"]: r for r in inv_rows}
    try:
        tl, errs = check_plan(plan, inv)
    except (KeyError, ValueError) as e:
        raise SystemExit(f"opening_plan.json 写得不对：{e}")
    print(f"总长 {tl['total_f'] / FPS:.2f}s  原声 0–{tl['t0f'] / FPS:.2f}s  快切 {tl['fast_beats']:g} 拍 @ {tl['bpm']:g} BPM  "
          f"黑场 {tl['black']['f0'] / FPS:.2f}s  标题 {tl['title']['f0'] / FPS:.2f}s")
    for i, s in enumerate(tl["shots"]):
        print(f"  {i + 1:2d} {s['clip']} 入点 {s['tin']:6.2f}s  {s['n']:2d} 帧  {' '.join(s['fx'])}"
              f"{'  → ' + s['trans'][0] if s['trans'] else ''}")
    if errs:
        raise SystemExit("节拍表有问题：\n  " + "\n  ".join(errs))
    if args.check:
        return
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"找不到 {tool}，先 brew install ffmpeg")
    if not os.path.exists(args.font):
        raise SystemExit(f"字体 {args.font} 不存在，用 --font 指定")
    out_dir = os.path.join(os.path.dirname(W), "opening")
    r = Renderer(plan, tl, inv, out_dir, args.res, args.font)
    subs = r.make_layers()
    segs = []
    voice = None
    if tl["intro"]:
        v, voice = r.render_intro(subs); segs.append(v)
    segs += [r.compose_fast([r.render_shot(s, i + 1) for i, s in enumerate(tl["shots"])]), r.render_black(), r.render_title()]
    total = tl["total_f"] / FPS
    bgm = os.path.join(r.work, "bgm.wav"); synth_bgm(tl, bgm)
    mix = os.path.join(r.work, "mix.wav")
    lim = ",aresample=192000,alimiter=limit=0.8:level=false:attack=1:release=30,aresample=48000"   # 4 倍过采样限幅：AAC 之后真峰值仍 ≤ -1
    if voice:
        fc = (f"[0:a]apad=whole_dur={total:.4f}[v];[v][1:a]amix=inputs=2:normalize=0:duration=longest{lim},"
              f"atrim=end={total:.4f}[a]")
        r.run(["ffmpeg", "-v", "error", "-y", "-i", voice, "-i", bgm, "-filter_complex", fc, "-map", "[a]", "-ar", "48000", mix])
    else:
        r.run(["ffmpeg", "-v", "error", "-y", "-i", bgm, "-af", lim.lstrip(",") + f",atrim=end={total:.4f}", "-ar", "48000", mix])
    lst = os.path.join(r.seg, "list.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{p}'\n" for p in segs)
    name = f"{plan.get('name', 'vlog')}_快切开场_{'4K' if args.res == 2160 else '1080p'}.mp4"
    video = os.path.join(out_dir, name)
    vargs = ["-c:v", "libx264", "-preset", "slow" if args.res == 1080 else "medium",
             "-crf", "17" if args.res == 1080 else "16", "-profile:v", "high"]
    r.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", mix, "-map", "0:v", "-map", "1:a",
           *vargs, "-pix_fmt", "yuv420p", "-r", str(FPS), "-color_primaries", "bt709", "-color_trc", "bt709",
           "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", video])
    I, tp = measure(video)
    frz = freeze_frames(video, [(tl["black"]["f0"], tl["title"]["f0"])])
    print(f"成片 {video}\n  响度 {I:.1f} LUFS，真峰值 {tp:.1f} dBTP")
    if tp > TRUE_PEAK + 0.2:
        print(f"  ⚠ 真峰值 {tp:.1f} dBTP 高于 {TRUE_PEAK}")
    if frz:
        print(f"  ⚠ 有 {len(frz)} 帧和前一帧一样（帧号 {frz[:12]}{'…' if len(frz) > 12 else ''}）：低帧率素材转 30fps 的规律重复属正常，"
              "成片段的连续重复是定格，要查")
    log = dict(bpm=tl["bpm"], total_s=total, intro=plan.get("intro"), title=plan["title"],
               shots=[dict(clip=s["clip"], file=inv[s["clip"]]["name"], src_in=s["tin"], src_out=round(s["tin"] + s["n"] / FPS, 3),
                           t_out=round(s["f0"] / FPS, 3), frames=s["n"], fx=s["fx"],
                           trans_out=list(s["trans"]) if s["trans"] else "cut") for s in tl["shots"]])
    with open(os.path.join(out_dir, "opening_shots.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    if args.register:
        row, cid = register_rows(inv_rows, video, total, r.W, r.H)
        write_csv(os.path.join(W, "inventory.csv"), inv_rows, list(inv_rows[0].keys()))
        op = os.path.join(W, "orientation.json")
        o = load_json(op, default={"clips": {}}, kind=dict)
        for d in o.setdefault("clips", {}).values():       # 只认最新登记的这一段开场
            d.pop("opening", None)
        o["clips"].setdefault(cid, {}).update(graphic=True, opening=True)
        with open(op, "w", encoding="utf-8") as f:
            json.dump(o, f, ensure_ascii=False, indent=1)
        sp = os.path.join(W, "scene_notes.json")
        notes = load_json(sp, default={}, kind=dict)
        notes[cid] = [{"start": 0, "end": round(total, 3), "description": "快切开场成片（自带音乐和标题，整段用）"}]
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(notes, f, ensure_ascii=False, indent=1)
        print(f"  已登记为素材 {cid}（{total:.2f}s，图形素材）：在 narration_plan.json 顶层写 "
              "\"opening\": {\"style\": \"fastcut\"}，narrate.py 会把它整段放在最前面，BGM 从它结束后才开始")


if __name__ == "__main__":
    main()
