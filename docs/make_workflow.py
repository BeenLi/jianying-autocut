#!/usr/bin/env python3
"""Build the workflow diagram images.

docs/workflow.html (Chinese) is the only source. This script derives
docs/workflow.en.html from it by translating every piece of text, then renders
both pages to docs/workflow.png and docs/workflow.en.png with headless Chrome.

Edit the Chinese diagram, then run:  python3 docs/make_workflow.py
A Chinese string without an English entry below stops the build, so the English
image can never fall behind the Chinese one.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

DOCS = os.path.dirname(os.path.abspath(__file__))
ZH_HTML = os.path.join(DOCS, "workflow.html")
EN_HTML = os.path.join(DOCS, "workflow.en.html")

# Arrow labels (class="lbl"): English is mono capitals, like a tag on the line.
LABELS = {
    "旁白稿": "SCRIPT", "音轨": "AUDIO", "素材": "FOOTAGE", "改了重排": "REVISE",
    "转写": "SPEECH", "联系表": "CONTACT SHEETS", "编排项": "ITEMS",
    "段落": "ENERGY", "确认稿": "REVIEW", "确认": "APPROVE", "拍点": "BEATS", "剪映草稿": "DRAFT",
}
# Small captions (class="cap").
CAPS = {"时间": "TIME", "图例": "LEGEND"}
# Everything else, matched on the whole text of an element.
TEXT = {
    # timeline and lanes
    "拍摄前": "Before the shoot", "拍摄中": "During the shoot",
    "拍摄后 · 剪辑和发布": "After the shoot · edit and publish",
    "你": "You", "本地脚本": "Local scripts",
    # 你 lane
    "想拍什么": "What to film", "本期主题 · 背景": "Theme · background", "想讲的故事": "The story to tell",
    "定调": "Set the tone", "哪些瞬间好玩": "Which moments are fun",
    "剪辑思路 · 故事核心": "Edit ideas · story core", "补不补解说 · 开场 · BGM": "Narration · intro · BGM",
    "拍摄脚本（可选）": "Shooting script (optional)",
    "拍摄 · 重点": "Shoot · the key step", "拍得越多，故事越多": "Film more, tell more",
    "录旁白": "Record narration", "打磨": "Polish",
    "逐项确认": "Item by item", "画面 · 时长 · 效果": "Shots · length · effects", "勾选，或直接说": "Tick, or just say",
    "剪映里看成片": "Watch it in JianYing", "含快切开场": "Opening included", "提意见，改到满意": "Notes until you like it",
    "发布": "Publish", "剪映里再加自己的东西": "Add your own touches", "或直接导出成片": "or export as is", "小红书 · B 站": "RedNote · Bilibili",
    # Agent / scripts / Whisper lanes
    "写拍摄脚本": "Shooting script", "盘点 · 抽帧打分": "Inventory · scoring",
    "语音转写": "Transcribe speech", "看懂画面": "Read the frames", "写故事 · 选 BGM": "Story · pick BGM", "听歌 · 拍点": "Analyze songs",
    "快切开场": "Fast-cut opening", "试排 · 卡点": "Trial cut · beats", "生成草稿": "Build the draft",
    # legend
    "步骤": "Step", "核心环节": "Core step", "你在每一步的判断": "Your judgement",
    "数据 / 交接": "Data / handoff", "可选": "Optional", "改动反馈": "Revision loop",
    "原片和音频不离开本机；Agent 只看联系表缩略图":
        "Video and audio stay local; the agent sees only thumbnails",
    # page
    "jianying-autocut 工作流": "jianying-autocut workflow",
    "jianying-autocut 工作流 · Swimlane": "jianying-autocut workflow · Swimlane",
    "从素材文件夹到剪映草稿": "From a footage folder to a JianYing draft",
}
# Parts of a mixed line: "拍摄脚本.md · 可选" keeps the file name, translates the rest.
PARTS = {"可选": "optional"}
# Real file names stay Chinese in both images: they are what the user sees on disk.
KEEP = ["拍摄脚本.md", "旁白稿.md", "剪辑确认.md"]

DESC = (
    "Swimlane diagram. The whole You lane is highlighted: it is your judgement at every stage. "
    "A timeline runs along the top. Before the shoot you decide the theme, the background and the story, "
    "and can ask the agent for a shooting script (拍摄脚本.md). During the shoot, the key step, more footage "
    "means more stories; you come back with a footage folder (GPX tracks go in it too) and tick shots if you like. "
    "After the shoot you set the tone: from your own sense of the footage you tell the agent which moments are "
    "worth keeping, your editing ideas and the core of the story, and whether to add narration (your own or AI), "
    "an opening and BGM. Local scripts take inventory and score frames, the agent reads contact sheets and local "
    "Whisper transcribes speech, the agent writes the story; a local script analyzes the songs for energy sections "
    "and beats, and the agent looks up what each song is about and picks the BGM for each chapter by the story's "
    "pace and mood; optionally the agent writes a narration script (旁白稿.md) for you to record and makes a "
    "fast-cut opening. Local scripts do a trial cut with beat sync and write 剪辑确认.md, which you go through "
    "item by item (shots, lengths, effects); edits are read back and the trial re-run. Once you approve, the "
    "JianYing draft is built and you polish it by watching the cut and the opening in JianYing; notes go back "
    "to the review round until you are happy. Finally you publish: add your own touches in JianYing, or export "
    "as is to Xiaohongshu or Bilibili, with a cover and hashtags from the agent."
)

SANS = "'Geist', 'Noto Sans SC', 'PingFang SC', sans-serif"
MONO = "'Geist Mono', monospace"
CJK = re.compile(r"[　-〿一-鿿＀-￯]")


def text_width(t, size, mono=False, spacing=0.0):
    """Rough rendered width in px; good enough to size label masks and space the legend."""
    w = 0.0
    for ch in t:
        if CJK.match(ch):
            w += size
        elif mono:
            w += size * 0.6
        elif ch in " .,:;·'|il":
            w += size * 0.32
        elif ch.isupper():
            w += size * 0.68
        else:
            w += size * 0.56
    return w + spacing * size * len(t)


def tr(zh):
    """Whole-text match first; otherwise translate the parts of a mixed line ("opening.py · 可选")."""
    if zh in TEXT:
        return TEXT[zh]
    en = zh
    for a, b in PARTS.items():
        en = en.replace(" · " + a, " · " + b)
    rest = en
    for name in KEEP:
        rest = rest.replace(name, "")
    return None if CJK.search(rest) else en


def translate_svg(svg):
    missing = []

    # Arrow labels: mono capitals, mask resized around the new text.
    def lbl(m):
        rect, gap, text_open, zh = m.groups()
        en = LABELS.get(zh)
        if en is None:
            missing.append(zh)
            return m.group(0)
        tx = float(re.search(r'<text[^>]* x="([\d.]+)"', text_open).group(1))
        anchor = re.search(r'text-anchor="(\w+)"', text_open).group(1)
        w = round(text_width(en, 8, mono=True, spacing=0.12) + 10)
        left = {"middle": tx - w / 2, "start": tx - 5, "end": tx + 5 - w}[anchor]
        rect = re.sub(r' x="[\d.]+"', f' x="{round(left)}"', rect, count=1)
        rect = re.sub(r' width="[\d.]+"', f' width="{w}"', rect, count=1)
        text_open = (text_open.replace(f'font-family="{SANS}"', f'font-family="{MONO}" letter-spacing="0.12em"')
                     .replace('font-size="9"', 'font-size="8"'))
        return f"{rect}{gap}{text_open}{en}</text>"

    svg = re.sub(r'(<rect class="lbl"[^>]*/>)(\s*)(<text class="lbl"[^>]*>)([^<]*)</text>',
                 lbl, svg)

    def cap(m):
        en = CAPS.get(m.group(2))
        if en is None:
            missing.append(m.group(2))
            return m.group(0)
        tag = (m.group(1).replace(f'font-family="{SANS}"', f'font-family="{MONO}" letter-spacing="0.18em"')
               .replace('font-size="9"', 'font-size="8"'))
        return f"{tag}{en}</text>"

    svg = re.sub(r'(<text [^>]*class="cap"[^>]*>)([^<]*)</text>', cap, svg)

    def any_text(m):
        en = tr(m.group(2))
        if en is None:
            missing.append(m.group(2))
            return m.group(0)
        return f"{m.group(1)}{en}{m.group(3)}"

    svg = re.sub(r'(<(?:text|title)\b[^>]*>)([^<]*)(</(?:text|title)>)', any_text, svg)
    svg = re.sub(r'(<desc\b[^>]*>)[^<]*(</desc>)', lambda m: m.group(1) + DESC + m.group(2), svg)
    return svg, missing


def relayout_legend(svg):
    """English legend texts are longer: lay the legend row out again from the left."""
    start = svg.index("<!-- Legend -->")
    head, body = svg[:start], svg[start:]
    items, shapes = [], []
    for m in re.finditer(r'<(rect|line|text)\b[^>]*?(?:/>|>[^<]*</text>)', body):
        el = m.group(0)
        if m.group(1) == "text" and 'class="cap"' not in el and shapes:
            items.append((shapes, el))
            shapes = []
        elif m.group(1) != "text" and 'y1="640"' not in el:
            shapes.append(el)
        elif m.group(1) == "text" and not shapes and 'class="cap"' not in el:
            items.append(([], el))  # the closing note has no marker

    def left(el):
        return float(re.search(r' x1?="([\d.]+)"', el).group(1))

    def shift(el, dx):
        return re.sub(r' (x|x1|x2)="([\d.]+)"', lambda m: f' {m.group(1)}="{float(m.group(2)) + dx:g}"', el)

    x = 40.0
    for shapes, text in items:
        old = left(shapes[0] if shapes else text)
        dx = x - old
        for el in shapes + [text]:
            body = body.replace(el, shift(el, dx), 1)
        t = re.search(r">([^<]*)</text>", text).group(1)
        x = left(text) + dx + text_width(t, 12) + (22 if shapes else 0)
    return head + body


def build_en():
    html = open(ZH_HTML, encoding="utf-8").read()
    a, b = html.index("<svg"), html.index("</svg>")
    svg, missing = translate_svg(html[a:b])
    svg = relayout_legend(svg)
    svg = re.sub(r"\n?[ \t]*<!--.*?-->", "", svg, flags=re.S)  # the comments are notes in Chinese
    page, miss2 = translate_svg(html[:a])  # <title>, eyebrow, h1 outside the svg
    page = re.sub(r"(<(?:p|h1)\b[^>]*>)([^<]*)(</(?:p|h1)>)",
                  lambda m: m.group(1) + (tr(m.group(2)) or m.group(2)) + m.group(3), page)
    page = page.replace('lang="zh-CN"', 'lang="en"')
    out = page + svg + html[b:]
    missing += miss2
    left = [t for t in set(CJK.findall(re.sub("|".join(map(re.escape, KEEP)), "", out[out.index("<svg"):])))]
    if missing or left:
        sys.exit(f"no English for: {sorted(set(missing))} {''.join(sorted(left))}".strip())
    open(EN_HTML, "w", encoding="utf-8").write(out)


CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "", "/opt/pw-browsers/chromium",
]


def render(html_path, png_path):
    """Screenshot just the diagram: drop the page padding and pin the width to 1485px."""
    html = open(html_path, encoding="utf-8").read()
    html = (html.replace("padding: 3rem 2rem;", "padding: 0;")
            .replace("svg { width: 100%; min-width: 1440px; display: block; }",
                     "svg { width: 1485px; display: block; } html, body { margin: 0; width: 1485px; overflow: hidden; }")
            .replace("min-height: 100vh;", "").replace("display: flex;", ""))
    html = re.sub(r'<p class="eyebrow">.*?</h1>', "", html, flags=re.S)
    chrome = next((c for c in CHROME if c and os.path.exists(c)), None)
    if not chrome:
        sys.exit("Chrome not found; workflow.en.html is written, render the PNGs on a machine with Chrome")
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(d, "page.html")
        open(tmp, "w", encoding="utf-8").write(html)
        subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-sandbox",
                        "--force-device-scale-factor=2", "--window-size=1485,743", "--virtual-time-budget=8000",
                        f"--screenshot={png_path}", "file://" + tmp],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    build_en()
    if "--no-render" not in sys.argv:
        render(ZH_HTML, os.path.join(DOCS, "workflow.png"))
        render(EN_HTML, os.path.join(DOCS, "workflow.en.png"))
    print("ok")
