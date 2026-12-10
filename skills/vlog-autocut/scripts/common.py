"""各步脚本共用的小工具：路径、CSV 读写、本机剪映版本探测。"""
import csv
import json
import os
import plistlib
import shutil
import subprocess

US = 1_000_000  # 1 秒 = 1,000,000 微秒

AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".aac", ".flac"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mts", ".m2ts", ".mxf"}
JIANYING_APP = "/Applications/VideoFusion-macOS.app"
DRAFTS_DIR = os.path.expanduser(
    "~/Movies/JianyingPro/User Data/Projects/com.lveditor.draft")


# 一条片子的「声音」选哪种，决定编排里允许出现哪几种项（narrate.py 校验、剪辑确认.md 的说明都从这里来）
VOICES = {"record": "自己录旁白", "live": "只用原声", "none": "不配人声，只放 BGM", "tts": "AI 配音"}
VOICES_READY = ("record", "live", "none")          # tts 只留了选项，还没实现
VOICE_ITEMS = {"record": ("line", "live", "visual"), "live": ("live", "visual"), "none": ("visual",),
               "tts": ("line", "live", "visual")}
ITEM_LABEL = {"line": "旁白句", "live": "原声段", "visual": "纯画面段"}
# 开场风格：以后加新风格就加在这里
OPENING_STYLES = {"fastcut": "快切开场（opening.py）", "none": "不要开场"}
OPENING_ITEM = "__opening__"                         # 开场在 shots / srcs 里占的「项」id


# 路线轨迹叠层（route.py 渲染、build.py --route 摆放）在 1920×1080 设计稿上的位置：
# (轨道名, route_overlay.json 里的键, 宽度占画布宽的比例, 中心点占画布的比例（左上为 0,0）)。先进度条后小窗：小窗在上层
ROUTE_TRACKS = (("路标进度条", "bar", 1.0, (0.5, (1080 - 85) / 1080)),
                ("轨迹小窗", "card", 430 / 1920, ((1920 - 36 - 215) / 1920, (36 + 206) / 1080)))
ROUTE_SUB_Y = -0.62          # 有进度条时字幕抬到它上方
# ---------- 同框（画中画）：两段视频放进一个画面 ----------
# 分屏：第二段画面放在 side 那一边，主画面在另一边，各裁成半幅；小窗：主画面铺满，第二段缩小放在 corner 那个角
PIP_SIDES = {"left": "左", "right": "右", "top": "上", "bottom": "下"}
PIP_CORNERS = {"tl": "左上", "tr": "右上", "bl": "左下", "br": "右下"}
PIP_KEYS = {"layout", "clip_id", "at", "side", "focus", "main_focus", "corner", "size", "audio"}
PIP_MARGIN = 0.03            # 小窗离画面边缘的距离（占画面宽 / 高的比例）
PIP_TRACK = "同框"
# ---------- 说明文字：训练片等不配旁白的片子，用画面上的一行字交代内容 / 地点 / 补充说明 ----------
CAPTION_KEYS = {"text", "at", "dur"}
CAPTION_MAX = 6.0            # 不写 dur 时最多显示这么久（这一项更短就到项尾）
CAPTION_TRACK = "说明文字"
CAPTION_Y = 0.78             # 画面上方（剪映 transform_y：1 顶 -1 底），避开底部字幕和进度条


def caption_of(it):
    """项上的 caption 统一成 {text, at, dur?}；没写返回 None。写成字符串就是整句、从项首开始。"""
    c = it.get("caption")
    if c is None:
        return None
    return {"text": c, "at": 0} if isinstance(c, str) else {"at": 0, **c}


def split_cells(side):
    """分屏时两段画面各占哪一格：返回 (主画面的格, 第二段的格)，格 = (中心 x, 中心 y, 宽, 高)，都是占画布的比例，左上为原点。"""
    lr = side in ("left", "right")
    a, b = ((0.25, 0.5, 0.5, 1.0), (0.75, 0.5, 0.5, 1.0)) if lr else ((0.5, 0.25, 1.0, 0.5), (0.5, 0.75, 1.0, 0.5))
    return (b, a) if side in ("left", "top") else (a, b)


def crop_to_cell(clip_w, clip_h, cell_w, cell_h, focus=0.5):
    """把素材裁成格子的长宽比，返回 (x0, x1, y0, y1)（占素材的比例）。focus：沿着被裁掉的那个方向，想留下的部分的中心（0–1）。"""
    a_clip, a_cell = clip_w / clip_h, cell_w / cell_h
    if a_clip >= a_cell:                       # 素材更宽：裁左右
        f = a_cell / a_clip
        x0 = min(max(focus - f / 2, 0.0), 1.0 - f)
        return x0, x0 + f, 0.0, 1.0
    f = a_clip / a_cell                        # 素材更高：裁上下
    y0 = min(max(focus - f / 2, 0.0), 1.0 - f)
    return 0.0, 1.0, y0, y0 + f


def place_in_cell(clip_w, clip_h, crop, cell, canvas_w, canvas_h):
    """裁好的素材摆进格子：返回剪映里的 (缩放, transform_x, transform_y)。剪映的缩放 1.0 = 素材等比放进画布；
    位置以画布中心为 0，左右 / 下上各是 -1 / +1。"""
    cx, cy, wf, _ = cell
    cw, ch = clip_w * (crop[1] - crop[0]), clip_h * (crop[3] - crop[2])
    fit = min(canvas_w / cw, canvas_h / ch)
    return wf * canvas_w / (cw * fit), cx * 2 - 1, 1 - cy * 2


def window_cell(clip_w, clip_h, corner, size, canvas_w, canvas_h):
    """小窗的格子：宽占画布的 size，长宽比跟素材，贴着 corner 那个角留一点边。"""
    hf = size * canvas_w / clip_w * clip_h / canvas_h
    cx = PIP_MARGIN + size / 2 if corner[1] == "l" else 1 - PIP_MARGIN - size / 2
    cy = PIP_MARGIN + hf / 2 if corner[0] == "t" else 1 - PIP_MARGIN - hf / 2
    return cx, cy, size, hf


def voice_of(plan):
    """编排用的是哪种声音。不写 voice 时：有旁白句就是 record，否则 live（旧文件不用改）。"""
    v = plan.get("voice")
    if v is not None:
        return v
    items = plan.get("items", [])
    return "record" if any(isinstance(it, dict) and it.get("type") == "line" for it in items) else "live"


def tts_message():
    ready = " / ".join(f"{k}（{VOICES[k]}）" for k in VOICES_READY)
    return f"AI 配音（voice: tts）还不支持：这个选项只是先留着。现在能选 {ready}"


# HDR 素材（iPhone 默认拍的是 10-bit HLG）：剪映打开含这种素材的草稿会一直卡住（2026-12-07 实测 11.9），要先转成 SDR 副本
HDR_TRANSFERS = {"arib-std-b67": "hlg", "smpte2084": "pq"}


def hdr_kind(transfer):
    """ffprobe 的 color_transfer（或 mediainfo 的 transfer_characteristics）→ "hlg" / "pq" / ""。"""
    t = str(transfer or "").strip().lower()
    return HDR_TRANSFERS.get(t) or ("hlg" if t == "hlg" else "pq" if t in ("pq", "smpte st 2084") else "")


def have(cmd):
    return shutil.which(cmd) is not None


def default_work(folder):
    """工作目录默认放在素材目录下，跟着素材走。"""
    return os.path.join(os.path.abspath(os.path.expanduser(folder)), "_autocut")


_MISSING = object()


def load_json(path, default=_MISSING, kind=None):
    """读 JSON 文件。文件不存在时返回 default（没给 default 就退出并说明）；JSON 写坏了、或顶层类型
    不是 kind（dict / list）时，退出并给出文件名和第几行第几列，免得一长串 traceback。"""
    if not os.path.exists(path):
        if default is not _MISSING:
            return default
        raise SystemExit(f"{path} 不存在")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} 不是合法的 JSON：第 {e.lineno} 行第 {e.colno} 列，{e.msg}。改好再跑。")
    if kind is not None and not isinstance(data, kind):
        want = {dict: "对象 {…}", list: "列表 […]"}.get(kind, kind.__name__)
        raise SystemExit(f"{path} 的最外层应该是{want}")
    return data


def write_csv(path, rows, fields):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def jianying_running():
    """剪映主进程（托盘助手 VideoFusion-macOSTrayHelper 不算）。"""
    r = subprocess.run(["pgrep", "-x", "VideoFusion-macOS"], capture_output=True, text=True)
    return bool(r.stdout.strip())


def detect_versions(drafts_dir=DRAFTS_DIR):
    """坑 1：从本机剪映自己写过的草稿里读真实版本号，不硬编码。

    剪映 11.6 打开后会把每个草稿的 draft_meta_info.json 加密，
    但草稿根目录的 root_meta_info.json 仍是明文，里面每条记录带 draft_new_version。
    取最近修改过、且版本号非空的那条。
    """
    root_meta = os.path.join(drafts_dir, "root_meta_info.json")
    with open(root_meta, encoding="utf-8") as f:
        store = json.load(f).get("all_draft_store", [])
    versioned = [d for d in store if d.get("draft_new_version")]
    if not versioned:
        raise RuntimeError(
            f"{root_meta} 里没有任何带 draft_new_version 的草稿。"
            "先在剪映里随便新建并保存一个草稿，再重跑。")
    latest = max(versioned, key=lambda d: d.get("tm_draft_modified", 0))
    with open(os.path.join(JIANYING_APP, "Contents/Info.plist"), "rb") as f:
        app_version = plistlib.load(f)["CFBundleShortVersionString"]
    return {"new_version": latest["draft_new_version"], "app_version": app_version,
            "from_draft": latest.get("draft_name", "")}


SUB_MAX = 16                 # 每条字幕最多这么多字（手机竖着看，一行放得下）
SUB_STOP = "。！？!?"         # 句末：两句不并进同一条
SUB_BREAK = "，、；：,;:." + SUB_STOP


def split_sub(text, start, dur, max_chars=SUB_MAX):
    """长句拆成每条不超过 max_chars 字的字幕，返回 [(起点, 时长, 文字)]，时长按字数分。
    先按句末拆；还长就在逗号处断开、往一条里凑到不超过 max_chars；一段话中间没有标点还超长，
    就均分成几截（不留一两个字的尾巴）。拼回去等于原文。start、dur 用整数（微秒）。"""
    sentences, cur = [], ""
    for ch in text:
        cur += ch
        if ch in SUB_STOP:
            sentences.append(cur)
            cur = ""
    if cur:
        sentences.append(cur)
    parts = []
    for s in sentences:
        pieces, cur = [], ""
        for ch in s:
            cur += ch
            if ch in SUB_BREAK:
                pieces.append(cur)
                cur = ""
        if cur:
            pieces.append(cur)
        line = ""
        for p in pieces:
            if line and len(line) + len(p) > max_chars:
                parts.append(line)
                line = p
            else:
                line += p
        if line:
            parts.append(line)
    even = []
    for p in parts:
        n = -(-len(p) // max_chars)
        size = -(-len(p) // n)
        even += [p[k:k + size] for k in range(0, len(p), size)]
    total = sum(len(p) for p in even) or 1
    out, t = [], start
    for k, p in enumerate(even):
        d = start + dur - t if k == len(even) - 1 else dur * len(p) // total
        out.append((t, d, p))
        t += d
    return out
