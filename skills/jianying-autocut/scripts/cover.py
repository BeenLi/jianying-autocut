# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow"]
# ///
"""第 6.5 步 小红书封面：主图 + 标题 + 副标题 + 0–3 张小图 → 一张 PNG

用法: uv run --script cover.py --work W --hero c018@4.2 --title 枸杞岛骑行 [--sub 因祸得福]
        [--thumb c027@3:祸 --thumb c060@8 --thumb 日落.jpg:福] [--tag Vlog]
        [--ratio auto|4:3|3:4] [--font 字体文件] [--out 路径] [--replace]

  图的写法   素材@秒数（按 W/inventory.csv 找到文件，原分辨率截帧），或一个图片文件的路径。
             小图后面可以跟 :角标（一个字，比如 祸 / 福），画成右下角的印章。
  --work     调过色的片子指到派生目录（如 W/_build_lut）：那里的 inventory 指向烧过 LUT 的副本，
             截出来才不是灰片。
  --ratio    auto 跟成片画布走（读 W/shots.csv）：横屏出 4:3（1440×1080），竖屏出 3:4（1242×1656）。
  输出       默认 <素材目录>/封面/<标题>-<副标题>-小红书4x3.png；同名文件存在时加 --replace 才覆盖。

选哪张图、写什么文案是 Claude 的活（见 SKILL.md 第 6.5 步），这个脚本只截帧和拼图。
"""
import argparse
import io
import os
import re
import subprocess
from collections import Counter

from PIL import Image, ImageDraw, ImageFont, ImageOps

from common import have, load_json, read_csv

SIZES = {"4:3": (1440, 1080), "3:4": (1242, 1656)}   # 小红书只认 3:4 / 1:1 / 4:3，其他比例会被裁
DEFAULT_FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
DEFAULT_FONT_INDEX = 2                                # 这个 ttc 里 0 是 W3，2 是 W6（粗的）
PAPER, INK, YELLOW, RED, CREAM = (246, 240, 225), (42, 34, 29), (255, 210, 63), (217, 58, 43), (255, 250, 240)
GAP = 16                                              # 四周留边和图之间的缝
HERO_W_43, HERO_H_34 = 980, 960                       # 有小图时主图的宽（4:3）/ 高（3:4）
# 各比例的基准字号（标题, 副标题, 标签）和文字到主图左、右、下边的距离
TYPE = {"4:3": (164, 124, 58), "3:4": (186, 140, 64)}
PAD_L, PAD_R, PAD_B = 52, 30, 54
MIN_FONT = 40
MAX_THUMBS = 3
CROP_WARN = 0.5                                       # 一张图被裁掉超过一半面积就提醒（横屏主图进 4:3 主图框约裁 47%，属正常）
HDR_TRANSFERS = {"arib-std-b67", "smpte2084"}         # HLG（iPhone）/ PQ：直接截出来发灰，要先压到 SDR
def is_hdr(ffprobe_stdout):
    """ffprobe 查 color_transfer 的输出 → 是不是 HDR。流上带旋转等附加数据时，输出会多出逗号或多几行，只认第一个值。"""
    return re.split(r"[,\s]", ffprobe_stdout.strip(), maxsplit=1)[0] in HDR_TRANSFERS


TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=rgb24")
SHADE_FROM, SHADE_ALPHA = 0.45, 0.72                  # 主图从 45% 高度往下渐渐压暗，到底 72% 黑
CLIP_AT = re.compile(r"^([A-Za-z]\w*)@(\d+(?:\.\d+)?)$")


def parse_image(spec, inv, allow_badge):
    """一张图的写法 → {"path", "t", "clip_id", "badge"}。inv: {clip_id: inventory 行}。
    已存在的文件优先按文件解析（路径里可以有 @ 和 :）；t 为 None 表示是图片文件。"""
    def as_image(s):
        if os.path.isfile(s):
            return {"path": s, "t": None, "clip_id": None}
        m = CLIP_AT.match(s)
        if not m:
            return None
        cid, t = m.group(1), float(m.group(2))
        if cid not in inv:
            raise SystemExit(f"{spec}：inventory.csv 里没有素材 {cid}")
        dur = float(inv[cid]["duration_s"])
        if t > dur:
            raise SystemExit(f"{spec}：{cid} 只有 {dur:g} 秒，截不到 {t:g} 秒")
        return {"path": inv[cid]["path"], "t": t, "clip_id": cid}

    img = as_image(spec)
    if img:
        return {**img, "badge": ""}
    head, sep, badge = spec.rpartition(":")
    if allow_badge and sep and (img := as_image(head)):
        if len(badge) != 1:
            raise SystemExit(f"{spec}：角标只能是一个字，现在是「{badge}」")
        return {**img, "badge": badge}
    raise SystemExit(f"{spec}：既不是存在的图片文件，也不是「素材@秒数」（如 c018@4.2）"
                     + ("；小图可以再跟 :角标" if allow_badge else ""))


def main_aspect(shots, inv_by_path):
    """成片的主导画幅（宽 / 高，两位小数）：按镜头时长加权，和 build.py 选画布的算法一致。"""
    aspect = Counter()
    for s in shots:
        r = inv_by_path[s["source"]]
        aspect[round(int(r["width"]) / int(r["height"]), 2)] += int(s["dur_us"])
    return aspect.most_common(1)[0][0]


def cover_ratio(aspect):
    """成片画幅（宽 / 高）→ 封面比例 "4:3" 或 "3:4"。
    方形成片归到 3:4：小红书信息流里竖图占的面积更大；想要横版用 --ratio 4:3。"""
    return "4:3" if aspect > 1 else "3:4"


def resolve_ratio(arg, work, inv):
    """--ratio 的取值 → "4:3" / "3:4"。auto 时读 work/shots.csv 跟成片画布走。"""
    if arg != "auto":
        return arg
    path = os.path.join(work, "shots.csv")
    if not os.path.exists(path):
        raise SystemExit(f"{path} 不存在，判断不了成片是横屏还是竖屏：用 --ratio 4:3 或 --ratio 3:4 指定")
    by_path = {r["path"]: r for r in inv.values()}
    shots = [s for s in read_csv(path) if s["source"] in by_path]
    if not shots:
        raise SystemExit(f"{path} 里的镜头在 inventory.csv 里都找不到：用 --ratio 4:3 或 --ratio 3:4 指定")
    return cover_ratio(main_aspect(shots, by_path))


def default_out(work, title, sub, ratio):
    """默认输出路径：<素材目录>/封面/<标题>[-<副标题>]-小红书4x3.png。
    素材目录是 _autocut 的上一级（work 是 _autocut 里的派生目录时往上找）；找不到就取 work 的上一级。"""
    work = os.path.abspath(work)
    parts = work.split(os.sep)
    root = os.sep.join(parts[:parts.index("_autocut")]) if "_autocut" in parts else os.path.dirname(work)
    name = "-".join(re.sub(r"[/\\:]", " ", x).strip() for x in (title, sub) if x)
    return os.path.join(root or os.sep, "封面", f"{name}-小红书{ratio.replace(':', 'x')}.png")


def layout(ratio, n_thumbs):
    """→ (主图框, [小图框…])，框是 (x, y, w, h)。4:3 小图在右侧排成一列，3:4 在下方排成一排；
    没有小图时主图占满。"""
    W, H = SIZES[ratio]
    full_w, full_h = W - 2 * GAP, H - 2 * GAP
    if not n_thumbs:
        return (GAP, GAP, full_w, full_h), []
    if ratio == "4:3":
        x = GAP + HERO_W_43 + GAP
        w, h = W - GAP - x, (full_h - (n_thumbs - 1) * GAP) // n_thumbs
        thumbs = [(x, GAP + i * (h + GAP), w, h) for i in range(n_thumbs)]
        thumbs[-1] = (x, thumbs[-1][1], w, H - GAP - thumbs[-1][1])      # 除不尽的几个像素给最后一张
        return (GAP, GAP, HERO_W_43, full_h), thumbs
    y = GAP + HERO_H_34 + GAP
    w, h = (full_w - (n_thumbs - 1) * GAP) // n_thumbs, H - GAP - y
    thumbs = [(GAP + i * (w + GAP), y, w, h) for i in range(n_thumbs)]
    thumbs[-1] = (thumbs[-1][0], y, W - GAP - thumbs[-1][0], h)
    return (GAP, GAP, full_w, HERO_H_34), thumbs


def fit_font(font_path, text, size, max_w, index=0):
    """从 size 起每次缩 4，直到 text 一行放进 max_w（最小缩到 MIN_FONT）。"""
    while True:
        font = ImageFont.truetype(font_path, size, index=index)
        if font.getlength(text) <= max_w or size <= MIN_FONT:
            return font
        size = max(MIN_FONT, size - 4)


def _fit_or_exit(what, font_path, text, size, max_w, index):
    """fit_font，但缩到最小字号还放不下就退出：宁可不出图，也不把字画到主图外面。"""
    font = fit_font(font_path, text, size, max(max_w, 0), index)
    if font.getlength(text) > max_w:
        raise SystemExit(f"{what}「{text}」太长，缩到最小字号也放不下：改短一些（标题、副标题各 6 个字以内最好看）")
    return font


def crop_loss(img_size, box_size):
    """图按框的比例居中裁切后，被裁掉的面积占比（0–1）。"""
    (iw, ih), (bw, bh) = img_size, box_size
    scale = max(bw / iw, bh / ih)
    return max(0.0, 1 - (bw * bh) / (iw * ih * scale * scale))


def _paste(canvas, img, box, radius, shade=False):
    """把 img 裁成 box 的比例（居中）贴上去，圆角；shade 时下半部分渐渐压暗，给标题垫底。"""
    x, y, w, h = box
    tile = ImageOps.fit(img.convert("RGB"), (w, h), Image.LANCZOS)
    if shade:
        ramp = Image.new("L", (1, h))
        y0 = int(h * SHADE_FROM)
        ramp.putdata([0 if j < y0 else round(255 * SHADE_ALPHA * (j - y0) / max(1, h - 1 - y0)) for j in range(h)])
        tile.paste((10, 14, 20), (0, 0), ramp.resize((w, h)))
    mask = Image.new("L", (w * 2, h * 2), 0)      # 两倍大再缩小，圆角边缘才平滑
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), radius * 2, fill=255)
    canvas.paste(tile, (x, y), mask.resize((w, h), Image.LANCZOS))


def _stamp(canvas, box, char, color, font_path, index):
    """小图右下角的圆形印章。"""
    x, y, w, h = box
    d = min(128, min(w, h) // 3)
    cx, cy = x + w - 14 - d // 2, y + h - 14 - d // 2
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.ellipse((cx - d // 2, cy - d // 2, cx + d // 2, cy + d // 2), fill=CREAM + (224,), outline=color + (255,),
                 width=max(4, d // 18))
    draw.text((cx, cy), char, font=ImageFont.truetype(font_path, round(d * 0.6), index=index), fill=color + (255,),
              anchor="mm")
    canvas.paste(layer, (0, 0), layer)


def compose(ratio, hero, thumbs, title, sub, tag, font_path, font_index=None):
    """拼出成品图（RGB，尺寸 SIZES[ratio]）。thumbs: [(图, 角标)]，角标可以是空串。
    最后一张带角标的小图用红章，其余用墨色：一般前面是起因，最后是结果。"""
    if font_index is None:
        font_index = DEFAULT_FONT_INDEX if font_path == DEFAULT_FONT else 0
    canvas = Image.new("RGB", SIZES[ratio], PAPER)
    hero_box, thumb_boxes = layout(ratio, len(thumbs))
    _paste(canvas, hero, hero_box, 16, shade=True)
    for i, ((img, badge), box) in enumerate(zip(thumbs, thumb_boxes)):
        _paste(canvas, img, box, 12)
        if badge:
            _stamp(canvas, box, badge, RED if i == len(thumbs) - 1 else INK, font_path, font_index)

    draw = ImageDraw.Draw(canvas)
    title_size, sub_size, tag_size = TYPE[ratio]
    hx, hy, hw, hh = hero_box
    x, bottom, max_w = hx + PAD_L, hy + hh - PAD_B, hw - PAD_L - PAD_R
    if sub or tag:
        tag_font = ImageFont.truetype(font_path, tag_size, index=font_index)
        tag_w = round(tag_font.getlength(tag)) + 2 * round(tag_size * 0.45) if tag else 0
        if tag_w > max_w:
            raise SystemExit(f"标签「{tag}」太长，主图里放不下：改短一些（如 Vlog）")
        sub_font = _fit_or_exit("副标题" + ("（和标签排在一行）" if tag else ""), font_path, sub, sub_size,
                                max_w - (tag_w + 28 if tag else 0), font_index) if sub else None
        row_h = max(sub_font.size if sub else 0, round(tag_size * 1.4) if tag else 0)
        mid = bottom - row_h // 2
        tx = x
        if sub:
            draw.text((tx + 5, mid + 5), sub, font=sub_font, fill=INK, anchor="lm")      # 硬投影
            draw.text((tx, mid), sub, font=sub_font, fill=YELLOW, anchor="lm")
            tx += round(sub_font.getlength(sub)) + 28
        if tag:
            th = round(tag_size * 1.4)
            for dx, color in ((4, YELLOW), (0, (255, 255, 255))):                     # 黄色硬投影 + 白底
                draw.rounded_rectangle((tx + dx, mid - th // 2 + dx, tx + tag_w + dx, mid + th // 2 + dx), th // 2,
                                       fill=color)
            draw.text((tx + tag_w // 2, mid), tag, font=tag_font, fill=INK, anchor="mm")
        bottom -= row_h + 24
    if title:
        font = _fit_or_exit("标题", font_path, title, title_size, max_w, font_index)
        draw.text((x, bottom + 6), title, font=font, fill=(0, 0, 0), anchor="ld")       # 压一层黑影，亮背景上也看得清
        draw.text((x, bottom), title, font=font, fill=(255, 255, 255), anchor="ld")
    return canvas


def _ffmpeg_frame(path, t, vf):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1"]
    r = subprocess.run(cmd + (["-vf", vf] if vf else []) + ["-f", "image2pipe", "-c:v", "png", "-"],
                       capture_output=True)
    return r.stdout if r.returncode == 0 and r.stdout else None


def grab_frame(path, t, rotate=0):
    """从视频 path 的第 t 秒截一帧（原分辨率，精确到帧）。HDR 素材压到 SDR；rotate=180 时转过来。"""
    if not have("ffmpeg"):
        raise SystemExit("截帧需要 ffmpeg：brew install ffmpeg")
    if not os.path.exists(path):
        raise SystemExit(f"素材文件不存在：{path}")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=color_transfer", "-of", "csv=p=0", path], capture_output=True, text=True)
    data = None
    if is_hdr(probe.stdout):
        data = _ffmpeg_frame(path, t, TONEMAP)
        if data is None:
            print(f"⚠ {os.path.basename(path)} 是 HDR 素材，但这个 ffmpeg 没有 zscale 滤镜，截出来的颜色会偏灰")
    data = data or _ffmpeg_frame(path, t, None)
    if data is None:
        raise SystemExit(f"从 {path} 的 {t:g} 秒截帧失败（秒数太靠近结尾时往前挪一点）")
    img = Image.open(io.BytesIO(data)).convert("RGB")
    return img.rotate(180) if rotate == 180 else img


def load_image(item, rotate):
    """parse_image 的结果 → PIL 图。rotate: {clip_id: 角度}，来自 orientation.json。"""
    if item["t"] is not None:
        return grab_frame(item["path"], item["t"], rotate.get(item["clip_id"], 0))
    try:
        return ImageOps.exif_transpose(Image.open(item["path"])).convert("RGB")
    except OSError as e:
        raise SystemExit(f"读不了图片 {item['path']}：{e}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="小红书封面：主图 + 标题 + 副标题 + 0–3 张小图")
    ap.add_argument("--work", required=True, help="工作目录；调过色的片子指到派生目录（如 W/_build_lut）")
    ap.add_argument("--hero", required=True, help="主图：素材@秒数，或图片文件")
    ap.add_argument("--thumb", action="append", default=[], help="小图，可重复，最多 3 张；后面可跟 :角标")
    ap.add_argument("--title", required=True)
    ap.add_argument("--sub", default="", help="副标题")
    ap.add_argument("--tag", default="", help="副标题旁边的小标签，如 Vlog")
    ap.add_argument("--ratio", choices=["auto", *SIZES], default="auto")
    ap.add_argument("--font", default=DEFAULT_FONT, help="字体文件（ttf / otf / ttc）")
    ap.add_argument("--out")
    ap.add_argument("--replace", action="store_true", help="覆盖已有的同名文件")
    args = ap.parse_args(argv)

    if len(args.thumb) > MAX_THUMBS:
        raise SystemExit(f"小图最多 {MAX_THUMBS} 张，现在给了 {len(args.thumb)} 张")
    if not os.path.isfile(args.font):
        raise SystemExit(f"找不到字体 {args.font}：用 --font 指定一个带中文的字体文件")
    inv_path = os.path.join(args.work, "inventory.csv")
    inv = {r["clip_id"]: r for r in read_csv(inv_path)} if os.path.exists(inv_path) else {}
    hero = parse_image(args.hero, inv, False)
    thumbs = [parse_image(t, inv, True) for t in args.thumb]
    ratio = resolve_ratio(args.ratio, args.work, inv)
    out = args.out or default_out(args.work, args.title, args.sub, ratio)
    if os.path.exists(out) and not args.replace:
        raise SystemExit(f"{out} 已经存在：要覆盖加 --replace，或用 --out 换个名字")

    orientation = load_json(os.path.join(args.work, "orientation.json"), default={}, kind=dict)
    rotate = {c: d.get("rotate", 0) for c, d in orientation.get("clips", {}).items()}
    images = [load_image(x, rotate) for x in (hero, *thumbs)]
    hero_box, thumb_boxes = layout(ratio, len(thumbs))
    for spec, im, box in zip((args.hero, *args.thumb), images, (hero_box, *thumb_boxes)):
        loss = crop_loss(im.size, box[2:])
        if loss > CROP_WARN:      # 居中裁的，主体偏在一边时会被裁掉：说出来，让人看一眼成品
            print(f"⚠ {spec}：图是 {im.width}×{im.height}，框是 {box[2]}×{box[3]}，居中裁掉了 {loss:.0%}；"
                  "主体被裁到的话换一帧，或增减小图的张数")
    try:
        img = compose(ratio, images[0], [(im, t["badge"]) for im, t in zip(images[1:], thumbs)],
                      args.title, args.sub, args.tag, args.font)
    except OSError as e:       # 字体文件打不开
        raise SystemExit(f"字体 {args.font} 用不了（{e}）：用 --font 换一个")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    img.save(out)
    print(f"封面已生成：{out}（{img.width}×{img.height}，{ratio}）")
    print(update_draft_cover(args.work, out))


def update_draft_cover(work, image):
    """封面图出来了：把同一工作目录最近生成的那个剪映草稿的首页封面也换成它。返回一句说明。"""
    import draft_cover
    from common import jianying_running
    last = load_json(os.path.join(work, "last_draft.json"), default={}, kind=dict)
    if not last.get("dir") or not os.path.isdir(last["dir"]):
        return "（还没生成过草稿，或草稿已经删了：草稿封面等 build.py 生成时自动用这张图）"
    if jianying_running():
        return (f"剪映正在运行，草稿「{last['name']}」的封面没动：退出剪映后跑 "
                f"draft_cover.py --work {work} --name {last['name']}")
    return draft_cover.set_cover(last["dir"], work, image)


if __name__ == "__main__":
    main()
