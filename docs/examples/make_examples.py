# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "markdown-it-py", "mdit-py-plugins"]
# ///
"""生成 README 里的示例：用一次虚构的徒步生成三份 Markdown 和截图用的 HTML。
用法：uv run --script docs/examples/make_examples.py "$PWD"（在仓库根目录跑），再用浏览器截图 *.preview.html。"""
import os, sys, random
from PIL import Image, ImageDraw, ImageFilter

REPO = sys.argv[1]
OUT = os.path.join(REPO, "docs", "examples")
sys.path.insert(0, os.path.join(REPO, "skills", "jianying-autocut", "scripts"))
import sync  # noqa: E402

os.makedirs(os.path.join(OUT, "thumbs"), exist_ok=True)

# ---------- 拍摄脚本 ----------
shoot = {
    "meta": {"title": "武功山两天一夜", "theme": "第一次背帐篷上山", "intent": "累到想放弃，最后看到云海",
             "place": "江西 武功山", "days": 2, "voice": "record", "opening": {"style": "fastcut"}},
    "chapters": [
        {"id": "ch1", "title": "出发", "function": "hook", "rhythm": "fast"},
        {"id": "ch2", "title": "爬升", "function": "turn", "rhythm": "normal"},
        {"id": "ch3", "title": "金顶日出", "function": "payoff", "rhythm": "slow"},
    ],
    "shots": [
        {"id": "S01", "chapter": "ch1", "size": "近景", "duration": 3, "desc": "装包：帐篷、睡袋塞进背包", "done": True,
         "narr_hint": "第一次背 15 斤上山", "note": "拍了两条，第二条好"},
        {"id": "S02", "chapter": "ch1", "kind": "talk", "duration": 8, "desc": "登山口对镜头说今天的目标", "done": True,
         "talk": "今天走 12 公里，天黑前到金顶"},
        {"id": "S03", "chapter": "ch2", "size": "全景", "duration": 4, "desc": "之字形台阶一直往上", "done": True,
         "tips": "从下往上仰拍，台阶显得更陡"},
        {"id": "S04", "chapter": "ch2", "size": "特写", "duration": 2, "desc": "喘气、汗滴、登山杖戳地", "done": False},
        {"id": "S05", "chapter": "ch3", "size": "远景", "duration": 6, "desc": "云海翻过山脊", "done": True,
         "narr_hint": "说一句为什么值得", "tips": "5:40 前架好三脚架"},
        {"id": "S06", "chapter": "ch3", "kind": "talk", "duration": 10, "desc": "日出时的第一反应", "done": False,
         "talk": "不要想台词，说真话"},
    ],
}

# ---------- 剪辑确认 / 旁白稿 ----------
names = {"c003": "IMG_5601.MOV", "c007": "IMG_5612.MOV", "c012": "IMG_5634.MOV", "c015": "IMG_5641.MOV",
         "c021": "IMG_5672.MOV", "c022": "IMG_5675.MOV", "c024": "IMG_5680.MOV", "c030": "IMG_5702.MOV"}
notes = {
    "c003": [{"start": 0, "end": 20, "description": "背包里塞帐篷和睡袋"}],
    "c007": [{"start": 0, "end": 40, "description": "登山口对镜头说话"}],
    "c012": [{"start": 0, "end": 30, "description": "之字形石阶向上"}],
    "c015": [{"start": 0, "end": 30, "description": "草甸上的登山杖特写"}],
    "c021": [{"start": 0, "end": 60, "description": "云海漫过山脊"}],
    "c022": [{"start": 0, "end": 30, "description": "金顶石碑和人群"}],
    "c024": [{"start": 0, "end": 30, "description": "太阳从云层里出来"}],
    "c030": [{"start": 0, "end": 30, "description": "帐篷营地的清晨"}],
}
plan = {
    "voice": "record", "opening": {"style": "fastcut"},
    "bgm": [{"path": "bgm/晨雾.mp3", "beatsync": True}],
    "chapters": shoot["chapters"],
    "items": [
        {"id": "L01", "chapter": "ch1", "type": "line", "text": "第一次背帐篷上山，包比我想的重多了。",
         "file": "旁白_ch1.m4a", "start": 1.2, "end": 4.6, "visuals": [{"clip_id": "c003", "at": 6}]},
        {"id": "L02", "chapter": "ch1", "type": "live", "clip_id": "c007", "start": 12, "end": 19.5,
         "reason": "立目标：天黑前到金顶"},
        {"id": "L03", "chapter": "ch2", "type": "visual", "text": "台阶一段接一段", "pool": ["c012", "c015"],
         "rhythm": "fast", "confirmed": False, "transition": {"type": "叠化", "reason": "台阶连成一段"}},
        {"id": "L04", "chapter": "ch2", "type": "line", "text": "走到第三个小时，我开始数台阶，数到一百就停下来喘口气。",
         "confirmed": False, "visuals": [{"clip_id": "c015", "at": 8}]},
        {"id": "L05", "chapter": "ch3", "type": "line", "text": "五点四十，云从山脊那边漫过来。",
         "file": "旁白_ch3.m4a", "start": 0.8, "end": 3.9, "visuals": [{"clip_id": "c021", "at": 22}],
         "pip": {"clip_id": "c030", "at": 5, "layout": "window", "corner": "br", "size": 0.3}},
        {"id": "L06", "chapter": "ch3", "type": "visual", "text": "太阳出来", "dur": 6,
         "visuals": [{"clip_id": "c024", "at": 3}], "bgm": "up"},
    ],
}
trial = {"total_s": 96.4, "shots": 23,
         "items": {"L03": {"dur_s": 5.2, "picked": [{"clip_id": "c012", "at": 4, "dur": 2.6}, {"clip_id": "c015", "at": 11, "dur": 2.6}]}},
         "dropped": [{"clip_id": "c022", "item": "ch3", "reason": "人太多，和云海的安静不搭"}]}

# 示意缩略图：按画面描述画一张简单的风景色块（不是真实素材）
PALETTE = {"c003": ((88, 96, 110), (170, 150, 120)), "c007": ((120, 160, 200), (90, 120, 80)),
           "c012": ((150, 180, 210), (110, 105, 95)), "c015": ((170, 200, 230), (120, 150, 80)),
           "c021": ((240, 190, 150), (235, 235, 240)), "c022": ((150, 185, 220), (120, 120, 120)),
           "c024": ((250, 170, 90), (240, 220, 200)), "c030": ((190, 205, 220), (80, 110, 90))}
rnd = random.Random(7)
def thumb(cid, at):
    f = f"{cid}_{int(at)}.jpg"
    p = os.path.join(OUT, "thumbs", f)
    sky, ground = PALETTE[cid]
    im = Image.new("RGB", (320, 180))
    d = ImageDraw.Draw(im)
    for y in range(180):
        t = y / 180
        d.line([(0, y), (320, y)], fill=tuple(int(sky[i] * (1 - t) + ground[i] * t) for i in range(3)))
    pts, x = [(0, 180)], 0
    while x <= 320:
        pts.append((x, 90 + rnd.randint(-30, 30)))
        x += 40
    pts += [(320, 180)]
    d.polygon(pts, fill=tuple(int(c * 0.6) for c in ground))
    im.filter(ImageFilter.GaussianBlur(1.2)).save(p, quality=82)
    return "thumbs/" + f

files = {
    "拍摄脚本.md": sync.shoot_to_md(shoot),
    "剪辑确认.md": sync.edit_to_md(plan, notes, trial, title="武功山两天一夜", thumbs=thumb, names=names),
    "旁白稿.md": sync.script_to_md(plan, title="武功山两天一夜"),
}
for n, t in files.items():
    open(os.path.join(OUT, n), "w", encoding="utf-8").write(t)

# ---------- 预览 HTML（截图用，不进仓库） ----------
from markdown_it import MarkdownIt
from mdit_py_plugins.tasklists import tasklists_plugin
md = MarkdownIt("commonmark", {"html": True}).use(tasklists_plugin)
CSS = """body{margin:0;background:#fff;font:15px/1.65 -apple-system,'PingFang SC','Noto Sans SC',sans-serif;color:#1f2328}
.page{width:620px;padding:28px 34px}
h1{font-size:24px;margin:0 0 12px;border-bottom:1px solid #d1d9e0;padding-bottom:8px}
h2{font-size:18px;margin:22px 0 8px;border-bottom:1px solid #eef0f2;padding-bottom:4px}
ul{padding-left:22px;margin:6px 0}li{margin:3px 0}
.contains-task-list{padding-left:4px;list-style:none}.task-list-item input{accent-color:#1f6feb;margin:0 6px 0 0;vertical-align:middle}
.task-list-item ul{list-style:disc;padding-left:26px;color:#4f5d75;font-size:14px}
blockquote{margin:10px 0;padding:6px 12px;color:#59636e;border-left:3px solid #d1d9e0;font-size:13.5px}
img{width:120px;border-radius:4px;vertical-align:top;margin:2px 4px 0 0}
small{color:#59636e}em{color:#59636e}p{margin:6px 0}"""
for n in files:
    body = md.render(files[n]).replace(' disabled="disabled"', '')
    html = f'<!doctype html><meta charset="utf-8"><style>{CSS}</style><div class="page">{body}</div>'
    open(os.path.join(OUT, n.replace(".md", ".preview.html")), "w", encoding="utf-8").write(html)
print("ok")
