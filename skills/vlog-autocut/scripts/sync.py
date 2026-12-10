# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""本地文件是唯一的准：JSON ↔ 给人看和改的 Markdown

  _autocut/shoot_plan.json     ↔ <素材目录>/拍摄脚本.md    拍摄前和拍摄时：章节、镜头清单、旁白提示；想勾就勾
  _autocut/narration_plan.json ↔ <素材目录>/剪辑确认.md    拍完以后：成片的每一项，逐项勾确认、改时长、换画面、确认效果
  _autocut/narration_plan.json → <素材目录>/旁白稿.md      自己录旁白时：照着念的稿子（只读，改字去剪辑确认.md）

用法:
  uv run --script sync.py --work W            # 先把 Markdown 里的改动读回 JSON，再按 JSON 重新生成 Markdown
  uv run --script sync.py --work W --check    # 只看 Markdown 里改了什么，不写任何文件
  可选：--md-dir 目录（Markdown 放哪，默认素材目录最外层；会记住）  --no-thumbs（剪辑确认里不带缩略图）

剪辑确认.md 里每个素材写成 c012@0:31〔IMG_5672.MOV · 山顶合影〕：编号@分:秒，〔〕里是文件名和那一刻的画面描述（只读），
有 W/thumbs 时下面再放一排缩略图。Markdown 放在素材目录以外（比如 Obsidian 库）时，用到的缩略图会复制到它旁边
（库里设了 ./00_assets 这种相对附件目录就放那里），不然 Obsidian 显示不出来。用户改的时候可以写编号，也可以写文件名（IMG_5672.MOV@0:31）。

规矩（Agent）：改 JSON 之前先跑一次（把用户的改动收进来），改完再跑一次（让 Markdown 跟上）。
读回靠每一条前面的编号（**S03**、**L12**），编号不要改。看不懂的行会列出来：那一次什么都不写，改好再跑，
不会悄悄丢掉用户写的东西。每次生成时记下 Markdown 的指纹（W/sync_state.json），指纹没变就是用户没改过。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

from common import OPENING_STYLES, PIP_CORNERS, PIP_SIDES, VOICES, caption_of, load_json, read_csv, voice_of

SHOOT_MD, EDIT_MD, SCRIPT_MD = "拍摄脚本.md", "剪辑确认.md", "旁白稿.md"
CPS = 4                       # 旁白估时：约 4 字 / 秒
FUNC = {"hook": "钩子", "setup": "铺垫", "turn": "转折", "escalation": "推进", "payoff": "高潮"}
RHY = {"slow": "慢", "normal": "中", "fast": "快", "montage": "快切"}
RHY_BACK = {v: k for k, v in RHY.items()}
SIZES = ["远景", "全景", "中景", "近景", "特写", "空镜"]
SHOT_SUBS = {"旁白提示": "narr_hint", "口播要点": "talk", "贴士": "tips", "备注": "note"}
FX_LABEL = {"transition": "转场", "effect": "特效", "filter": "滤镜"}
FX_BACK = {v: k for k, v in FX_LABEL.items()}
TOP_FX = {"intro": "片头", "outro": "片尾"}
BGM_LABEL = {"drop": "淡出", "up": "不压低"}
BGM_BACK = {v: k for k, v in BGM_LABEL.items()}
AUTO_DUR = "由镜头决定"

# 手机上的 Markdown 应用勾选后可能写成 * [X]、多几个空格：都认
TASK = re.compile(r"^[-*+] \[( |x|X)\]\s+(?:\*\*([A-Za-z]+[\w-]*)\*\*\s*)?(.*)$")
SUB = re.compile(r"^\s+[-*+] (?:\[( |x|X)\]\s+)?([^：:]+?)[：:]\s*(.*)$")
HEAD = re.compile(r"^## (?:\d+\s+)?(.*?)\s*(?:\{#([\w-]+)\})?\s*$")
# 素材的写法：编号或文件名，后面可跟 @分:秒（c012@0:31、IMG_5672.MOV@1:05）；〔…〕里是给人看的说明，读回时忽略
VIS = re.compile(r"^([^\s@（〔]+)(?:@([\d.:]+))?((?:（[^）]*）)*)(?:\s+.*)?$")
LABEL = re.compile(r"〔[^〕]*〕")


def _unlabel(s):
    """去掉〔文件名 · 画面描述〕这类只读说明。"""
    return LABEL.sub("", s)


def _clock(x):
    """秒 → 分:秒（0:12、1:05.25），读回用 to_seconds，精度到毫秒。"""
    x = float(x)
    m, s = int(x // 60), x - 60 * int(x // 60)
    ss = _num(round(s, 3))
    return f"{m}:{'0' if s < 10 else ''}{ss}"


class Clips:
    """给人看的素材说明：编号 → 文件名，和这段素材在某一秒的画面描述（scene_notes.json）；还能按文件名反查编号。"""

    def __init__(self, names=None, notes=None):
        self.names, self.notes = names or {}, notes or {}
        by = {}
        for cid, n in self.names.items():
            by.setdefault(n, []).append(cid)
            by.setdefault(os.path.splitext(n)[0], []).append(cid)
        self.by_name = by

    def desc(self, cid, at=None, n=18):
        for x in self.notes.get(cid, []):
            if at is None or x.get("start", 0) <= at <= x.get("end", 0):
                return re.sub(r"[；;｜|\n〔〕]", "，", str(x.get("description", "")))[:n]
        return ""

    def label(self, cid, at=None, n=18):
        parts = [p for p in (self.names.get(cid, ""), self.desc(cid, at, n)) if p]
        return f"〔{' · '.join(parts)}〕" if parts else ""

    def ref(self, cid, at=None, n=18):
        """c012@0:31〔IMG_5672.MOV · 山顶合影〕"""
        return f"{cid}{'@' + _clock(at) if at is not None else ''}{self.label(cid, at, n)}"

    def resolve(self, tok, bad):
        """用户写的编号或文件名 → 编号；找不到 / 有重名返回 None 并报出来。"""
        if re.fullmatch(r"c\d+", tok):
            return tok
        hits = sorted(set(self.by_name.get(tok, [])))
        if len(hits) == 1:
            return hits[0]
        bad(f"素材「{tok}」" + (f"有重名（{'、'.join(hits)}），请写编号" if hits else "找不到：写编号（如 c012）或文件名（如 IMG_5672.MOV）"))
        return None


def _split(s, seps="｜|"):
    return [p.strip() for p in re.split(f"[{re.escape(seps)}]", s)]


def _num(x):
    """秒数写成最短的样子，保留到毫秒（:g 只留 6 位有效数字，1234.567 会变成 1234.57）。"""
    return f"{float(x):.3f}".rstrip("0").rstrip(".")


def to_seconds(v):
    """'15' / '1:05' / '1:05:00' → 秒；写得不对返回 None。"""
    parts = str(v).strip().rstrip("s秒").split(":")
    if not 1 <= len(parts) <= 3 or any(not p.strip() for p in parts):
        return None
    try:
        t = 0.0
        for p in parts:
            t = t * 60 + float(p)
    except ValueError:
        return None
    return round(t, 3)


def _strip_paren(s):
    """'开场（钩子，快）' → ('开场', '钩子，快')。"""
    m = re.match(r"^(.*?)\s*（([^（）]*)）\s*$", s)
    return (m.group(1), m.group(2)) if m else (s, "")


def _next_id(prefix, taken, width=2):
    n = max([int(m.group(1)) for i in taken if (m := re.fullmatch(prefix + r"(\d+)", i))] + [0]) + 1
    return f"{prefix}{n:0{width}d}"


def _strip_tags(title):
    """章节标题后面脚本自己加的（钩子，快）去掉；用户写在标题里的括号留着。"""
    name, tags = _strip_paren(title)
    known = set(FUNC.values()) | set(RHY.values())
    return name if tags and all(t in known for t in re.split(r"[，,]", tags)) else title


class Conflict(Exception):
    """上次生成 Markdown 之后，JSON 和 Markdown 两边都改了同一处：[说明]。"""

    def __init__(self, where):
        super().__init__("、".join(where))
        self.where = where


def merge3(base, md, cur, list_keys):
    """三方合并。base：上次生成 Markdown 时的 JSON；md：把 Markdown 读回 base 得到的结果；cur：现在的 JSON
    （Agent 在这期间可能改过）。只把用户在 Markdown 里动过的地方（md 和 base 不同的）落到 cur 上：
    Agent 新加的项不会因为 Markdown 里没有而被删掉，Agent 改过而用户没碰的地方保持 Agent 的版本。
    同一处两边都改了且改得不一样：抛 Conflict。list_keys：按 id 逐条合并的列表（shots / items / chapters）。"""
    if cur == base:
        return md
    out, clash = dict(cur), []
    for k in sorted(set(base) | set(md) | set(cur)):
        if k in list_keys:
            continue
        b, m, c = base.get(k), md.get(k), cur.get(k)
        if m == b:
            continue
        if c != b and c != m:
            clash.append(k)
        elif k in md:
            out[k] = m
        else:
            out.pop(k, None)
    for key in list_keys:
        b = {x["id"]: x for x in base.get(key, [])}
        m = {x["id"]: x for x in md.get(key, [])}
        c = {x["id"]: x for x in cur.get(key, [])}
        res = {}
        for i in list(c) + [i for i in m if i not in c]:
            if i not in b:                                   # 上次生成之后才有的：Agent 加的留着，用户加的收进来
                res[i] = c.get(i, m.get(i))
            elif m.get(i) == b[i]:
                if i in c:
                    res[i] = c[i]                            # 用户没碰：用现在的
            elif c.get(i) == b[i] or c.get(i) == m.get(i):
                if i in m:
                    res[i] = m[i]                            # 只有用户改了（m 里没有 = 用户删的）
            else:
                clash.append(f"{i}")
        b_order = [x["id"] for x in base.get(key, [])]
        m_order = [x["id"] for x in md.get(key, [])]
        user_moved = [i for i in m_order if i in b] != [i for i in b_order if i in m]
        first, second = (m_order, [x["id"] for x in cur.get(key, [])]) if user_moved else \
            ([x["id"] for x in cur.get(key, [])], m_order)
        order = [i for i in first if i in res]
        prev = None
        for i in second:                                     # 另一边新加的：插在它原来的前一条后面
            if i in res and i not in order:
                order.insert(order.index(prev) + 1 if prev in order else 0 if prev is None else len(order), i)
            if i in res:
                prev = i
        out[key] = [res[i] for i in order]
    if clash:
        raise Conflict(clash)
    return out


class Unparsed(Exception):
    """Markdown 里有看不懂的行：[(行号, 原文, 原因)]。"""

    def __init__(self, problems):
        super().__init__(f"{len(problems)} 行看不懂")
        self.problems = problems


# ====================== 拍摄脚本 ======================

def shoot_to_md(plan):
    meta = plan.get("meta", {})
    out = [f"# {meta.get('title') or '拍摄脚本'}", ""]
    for label, key in (("本期主题", "theme"), ("意图", "intent")):
        if meta.get(key) not in (None, ""):
            out.append(f"- {label}：{meta[key]}")
    # 声音（原声 / 后期旁白）和开场拍完再定，这里不列
    out += ["", "> 想勾就勾，只是你自己的清单，剪的时候以素材为准；「备注」后面随便写；画面描述、旁白提示、贴士可以直接改；编号（**S01**）不要改。"
                "旁白提示是这个画面下大概可以说什么、联想到什么，现场想说就说，拍完补旁白也从它出发。"
                "计划赶不上变化：脚本外临时发生的事、突然冒出来的想法，照拍、当场说出来，回来不用补进脚本。"
                "加镜头照样子写一条、不用写编号；删镜头就删掉那一条。改完告诉 Agent 同步。", ""]
    shots = plan.get("shots", [])
    for k, ch in enumerate(plan.get("chapters", []), 1):
        tags = "，".join(x for x in (FUNC.get(ch.get("function"), ""), RHY.get(ch.get("rhythm"), "")) if x)
        out.append(f"## {k} {ch.get('title', ch['id'])}{f'（{tags}）' if tags else ''} {{#{ch['id']}}}")
        out.append("")
        for s in (s for s in shots if s.get("chapter") == ch["id"]):
            attrs = ["口播" if s.get("kind") == "talk" else s.get("size") or ""]
            if s.get("duration") not in (None, ""):
                attrs.append(f"{_num(s['duration'])}s")
            head = " · ".join(a for a in attrs if a)
            out.append(f"- [{'x' if s.get('done') else ' '}] **{s['id']}** {head + '｜' if head else ''}{s.get('desc', '')}")
            for label, key in SHOT_SUBS.items():
                if key == "note" or s.get(key):
                    out.append(f"  - {label}：{s.get(key) or ''}".rstrip())
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def md_to_shoot(md, plan):
    """把 拍摄脚本.md 的改动合进 plan。返回 (新 plan, 改动清单)。看不懂的行抛 Unparsed。"""
    old_shots = {s["id"]: s for s in plan.get("shots", [])}
    old_ch = {c["id"]: c for c in plan.get("chapters", [])}
    meta = dict(plan.get("meta", {}))
    chapters, shots, changes, bad = [], [], [], []
    cur_ch = cur = None
    top = {"本期主题": "theme", "意图": "intent"}
    for n, raw in enumerate(md.splitlines(), 1):
        line = raw.rstrip()
        if not line.strip() or line.startswith(">"):
            continue
        if line.startswith("# "):
            title = line[2:].strip()
            if title != (meta.get("title") or "拍摄脚本"):
                changes.append(f"标题改成「{title}」")
                meta["title"] = title
            continue
        if line.startswith("## "):
            m = HEAD.match(line)
            title = _strip_tags(m.group(1))
            cid = m.group(2)
            if cid and cid in old_ch:
                ch = dict(old_ch[cid])
                if ch.get("title", cid) != title:
                    changes.append(f"章节 {cid} 改名：{ch.get('title', cid)} → {title}")
                    ch["title"] = title
            elif cid:
                bad.append((n, raw, f"没有 {cid} 这一章：新加的章节不要写 {{#…}}"))
                continue
            else:
                cid = _next_id("ch", list(old_ch) + [c["id"] for c in chapters], 1)
                ch = {"id": cid, "title": title, "function": "setup", "rhythm": ""}
                changes.append(f"新加章节 {cid}「{title}」")
            if any(c["id"] == cid for c in chapters):
                bad.append((n, raw, f"章节 {cid} 出现了两次"))
                continue
            chapters.append(ch)
            cur_ch, cur = ch, None
            continue
        m = TASK.match(line)
        if m and cur_ch is not None:
            done, sid, rest = m.group(1) != " ", m.group(2), m.group(3)
            parts = _split(rest)
            attrs, desc = (parts[0], "｜".join(parts[1:])) if len(parts) > 1 else ("", rest.strip())
            if sid and sid not in old_shots:
                bad.append((n, raw, f"没有 {sid} 这个镜头：新加的镜头不要写编号"))
                cur = None
                continue
            if sid and any(s["id"] == sid for s in shots):
                bad.append((n, raw, f"镜头 {sid} 出现了两次"))
                cur = None
                continue
            s = dict(old_shots[sid]) if sid else {"id": _next_id("S", list(old_shots) + [x["id"] for x in shots]),
                                                    "kind": "visual", "done": False, "note": ""}
            new = {"chapter": cur_ch["id"], "done": done, "desc": desc}
            for tok in (t.strip() for t in attrs.split("·") if t.strip()):
                if tok == "口播":
                    new["kind"] = "talk"
                elif tok in SIZES:
                    new.update(size=tok, kind="visual")
                elif to_seconds(tok) is not None:
                    new["duration"] = to_seconds(tok)
                else:
                    bad.append((n, raw, f"「{tok}」不是景别（{'/'.join(SIZES)}）、口播或秒数"))
            for key in ("narr_hint", "talk", "tips"):        # 这几条子行被删掉 = 清空
                new.setdefault(key, None)
            new["note"] = ""
            s["_new"], s["_was"] = new, None if sid is None else old_shots[sid]
            shots.append(s)
            cur = s
            continue
        m = SUB.match(line)
        if m and cur is not None and m.group(2).strip() in SHOT_SUBS:
            cur["_new"][SHOT_SUBS[m.group(2).strip()]] = m.group(3).strip()
            continue
        m2 = re.match(r"^- ([^：:]+)[：:]\s*(.*)$", line)
        if m2 and cur_ch is None and m2.group(1).strip() in top:
            key, val = top[m2.group(1).strip()], m2.group(2).strip()
            if val != meta.get(key):
                changes.append(f"{m2.group(1).strip()}改成「{val}」")
                meta[key] = val
            continue
        if m2 and cur_ch is None and m2.group(1).strip() in ("声音", "开场"):
            continue                                        # 旧文件里的：声音和开场拍完再定，在对话里说
        if m2 and cur_ch is None and m2.group(1).strip() in ("地点", "天数"):
            continue                                        # 旧文件里的：已经包含在主题、背景和故事里，不再读
        bad.append((n, raw, "不是章节标题、镜头，也不是镜头下面的 旁白提示 / 口播要点 / 贴士 / 备注"))
    if bad:
        raise Unparsed(bad)
    out_shots = []
    for s in shots:
        new, was = s.pop("_new"), s.pop("_was")
        for k, v in new.items():
            if v is None:
                if s.get(k):
                    changes.append(f"{s['id']}：去掉了{next(l for l, kk in SHOT_SUBS.items() if kk == k)}")
                    s[k] = ""
                continue
            if was is not None and (was.get(k) or (False if k == "done" else "")) != v:
                label = {"done": "已拍" if v else "取消已拍", "note": f"备注「{v}」", "chapter": f"挪到 {v}"}.get(
                    k, f"{k} 改成「{v}」")
                changes.append(f"{s['id']}：{label}")
                if k in ("desc", "size", "duration", "kind", "talk", "tips", "narr_hint"):
                    s["edited_by_user"] = sorted(set(s.get("edited_by_user", [])) | {k})
            s[k] = v
        if was is None:
            changes.append(f"新加镜头 {s['id']}（{s['chapter']}）：{s.get('desc', '')}")
            s["edited_by_user"] = ["desc"]
        out_shots.append(s)
    kept = {s["id"] for s in out_shots}
    for sid, s in old_shots.items():
        if sid not in kept:
            changes.append(f"删掉镜头 {sid}：{s.get('desc', '')}")
    for cid, c in old_ch.items():
        if cid not in {c["id"] for c in chapters}:
            changes.append(f"删掉章节 {cid}「{c.get('title', cid)}」")
    return dict(plan, meta=meta, chapters=chapters, shots=out_shots), changes


# ====================== 剪辑确认 ======================

def _vis_text(v, clips):
    flags = "".join(f"（{l}）" for l, k in (("消音", "mute"), ("重复用", "reuse")) if v.get(k))
    at = v.get("at")
    return f"{v['clip_id']}{'@' + _clock(at) if at is not None else ''}{flags}{clips.label(v['clip_id'], at)}"


def _pip_text(p, clips):
    """同框（画中画）写成一行：「分屏 右 c020@0:12〔…〕 取景 0.3 带声音」/「小窗 右下 30% c020@0:12〔…〕」。"""
    clip = clips.ref(p["clip_id"], p.get("at", 0))
    if p.get("layout") == "window":
        out = f"小窗 {PIP_CORNERS.get(p.get('corner'), p.get('corner'))} {_num(round(p.get('size', 0.3) * 100, 1))}% {clip}"
    else:
        out = f"分屏 {PIP_SIDES.get(p.get('side'), p.get('side'))} {clip}"
        if p.get("focus", 0.5) != 0.5:
            out += f" 取景 {_num(p['focus'])}"
        if p.get("main_focus", 0.5) != 0.5:
            out += f" 主取景 {_num(p['main_focus'])}"
    return out + (" 带声音" if p.get("audio") else "")


PIP_HOW = "「同框：分屏 左|右|上|下 c020@12」或「同框：小窗 左上|右上|左下|右下 30% c020@12」，后面可加 取景 0.3、主取景 0.6、带声音"


def _parse_pip(val, bad, clips):
    """「分屏 右 c020@12 [取景 x] [主取景 y] [带声音]」或「小窗 右下 30% c020@12 [带声音]」→ pip 对象。"""
    toks = val.split()
    if len(toks) < 3 or toks[0] not in ("分屏", "小窗"):
        bad(f"同框写成{PIP_HOW}")
        return None
    p = {"layout": "split" if toks[0] == "分屏" else "window"}
    names = PIP_SIDES if p["layout"] == "split" else PIP_CORNERS
    key = next((k for k, v in names.items() if v == toks[1]), None)
    if key is None:
        bad(f"同框的位置「{toks[1]}」不认识：{' / '.join(names.values())}")
        return None
    p["side" if p["layout"] == "split" else "corner"] = key
    rest = toks[2:]
    if p["layout"] == "window" and rest and rest[0].endswith("%"):
        try:
            p["size"] = round(float(rest[0][:-1]) / 100, 4)
        except ValueError:
            bad(f"小窗的大小「{rest[0]}」写成 30% 这样")
            return None
        rest = rest[1:]
    m = VIS.match(rest[0]) if rest else None
    at = to_seconds(m.group(2)) if m and m.group(2) else 0.0
    if not m or at is None:
        bad("同框的素材写成 c020@0:12（素材@从第几秒起，素材可以写编号或文件名）")
        return None
    cid = clips.resolve(m.group(1), bad)
    if cid is None:
        return None
    p.update(clip_id=cid, at=at)
    rest = rest[1:]
    while rest:
        t = rest.pop(0)
        if t == "带声音":
            p["audio"] = True
        elif t in ("取景", "主取景") and rest and p["layout"] == "split":
            x = to_seconds(rest.pop(0))
            if x is None or not 0 <= x <= 1:
                bad(f"{t}后面写 0–1 之间的数（0.5 是正中）")
                return None
            p["focus" if t == "取景" else "main_focus"] = x
        else:
            bad(f"同框里的「{t}」不认识：{PIP_HOW}")
            return None
    return p


def _cap_text(cap):
    """说明文字 → 「文字：」后面那一段：只有一句话就只写它；有 at / dur 时加「｜第 2s 起 4s」。"""
    c = caption_of({"caption": cap})
    tail = []
    if c.get("at"):
        tail.append(f"第 {_num(c['at'])}s 起")
    if c.get("dur"):
        tail.append(f"{_num(c['dur'])}s")
    return c["text"] + ("｜" + " ".join(tail) if tail else "")


def _parse_caption(val, bad):
    """「热身｜第 2s 起 4s」→ caption；只有一句话就是字符串。"""
    parts = _split(val)
    text = parts[0].strip()
    if not text:
        bad("文字写成「文字：画面上要显示的话」，可以加「｜第 2s 起 4s」")
        return None
    if len(parts) == 1:
        return text
    cap = {"text": text}
    rest = " ".join(parts[1:])
    m_at = re.search(r"第\s*([\d.]+)\s*s?\s*起", rest)
    m_dur = re.search(r"(?:^|起|\s)\s*([\d.]+)\s*s\s*$", rest)
    if m_at:
        cap["at"] = float(m_at.group(1))
    if m_dur and not (m_at and m_dur.start(1) == m_at.start(1)):
        cap["dur"] = float(m_dur.group(1))
    if not m_at and not m_dur:
        bad("文字后面的时间写成「｜第 2s 起 4s」（这一项内第几秒起、显示几秒），不要就去掉竖线后面的部分")
        return None
    return cap


def _same_pip(a, b):
    """Markdown 里省略的默认值（取景 0.5、不带声音、小窗 30%）读回来就没有这些键：只差这些算没改。"""
    full = lambda p: {**{"focus": 0.5, "main_focus": 0.5, "audio": False, "size": 0.3, "at": 0}, **p}
    return full(a) == full(b)


def _fx_line(label, o, indent="  "):
    detail = f" {_num(o['dur'])}s" if "dur" in o else f" 强度 {_num(o['intensity'])}" if "intensity" in o else ""
    reason = f"｜{o['reason']}" if o.get("reason") else ""
    return f"{indent}- [{' ' if o.get('confirmed') is False else 'x'}] {label}：{o['type']}{detail}{reason}"


def assets_dir(work, md_dir):
    """缩略图放哪：Markdown 在素材目录里时直接引用 W/thumbs，返回 None；放到别处（比如 Obsidian 库）时，
    库外的图片 Obsidian 显示不了，要复制到 Markdown 旁边：库里设了「./xxx」这种相对附件目录就用它（如 ./00_assets），否则用 thumbs。"""
    thumbs = os.path.realpath(os.path.join(work, "thumbs"))
    md = os.path.realpath(md_dir)
    if thumbs.startswith(md + os.sep):
        return None
    sub = "thumbs"
    d = md
    while True:
        app = os.path.join(d, ".obsidian", "app.json")
        if os.path.exists(app):
            path = str(load_json(app, default={}, kind=dict).get("attachmentFolderPath", ""))
            if path.startswith("./") and len(path) > 2:
                sub = path[2:].strip("/")
            break
        up = os.path.dirname(d)
        if up == d:
            break
        d = up
    return os.path.join(md_dir, sub)


def _thumb(work, md_dir, cid, at, copy_to=None):
    """离 at 最近的那张缩略图（W/thumbs/<编号>_<秒>.jpg，frames.py 抽的），相对 Markdown 的路径；没有返回 None。
    copy_to：把图复制到这个目录再引用（Markdown 不在素材目录里时，见 assets_dir）。"""
    d = os.path.join(work, "thumbs")
    if not os.path.isdir(d):
        return None
    best = None
    for f in os.listdir(d):
        m = re.fullmatch(re.escape(cid) + r"_([\d.]+)\.jpg", f)
        if m and (best is None or abs(float(m.group(1)) - (at or 0)) < best[0]):
            best = (abs(float(m.group(1)) - (at or 0)), f)
    if not best:
        return None
    src = os.path.join(d, best[1])
    if copy_to:
        dst = os.path.join(copy_to, best[1])
        if not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(src):
            os.makedirs(copy_to, exist_ok=True)
            shutil.copy2(src, dst)
        src = dst
    return os.path.relpath(src, md_dir).replace(" ", "%20")


def edit_to_md(plan, notes=None, trial=None, title="", thumbs=None, names=None):
    """narration_plan → 剪辑确认.md。notes：scene_notes.json（给画面配一句描述）；trial：narrate.py --dry-run 留下的
    narration_trial.json（每项的试排时长、自动挑中的镜头、没用上的素材）；thumbs(cid, at) → 缩略图相对路径或 None；
    names：编号 → 文件名（inventory.csv）。每个素材写成 c012@0:31〔文件名 · 画面描述〕。"""
    notes, trial = notes or {}, trial or {}
    clips = Clips(names, notes)
    t_items = trial.get("items", {})
    items = plan.get("items", [])
    voice = voice_of(plan)
    todo = sum(1 for it in items if not it.get("skip") and it.get("confirmed") is False)
    unrec = sum(1 for it in items if it.get("type") == "line" and not it.get("skip") and not it.get("file"))
    out = [f"# {title + ' — ' if title else ''}剪辑确认", "",
           f"- 声音：{VOICES.get(voice, voice)} · 开场：{OPENING_STYLES.get((plan.get('opening') or {}).get('style', 'none'), '').split('（')[0]}"]
    if plan.get("bgm"):
        out.append("- BGM：" + "、".join(
            os.path.splitext(os.path.basename(b["path"]))[0] + ("（卡点）" if b.get("beatsync") else "")
            + (f"（从 {b['from']} 起）" if b.get("from") else "") for b in plan["bgm"]))
    if trial.get("total_s") is not None:
        out.append(f"- 试排：成片 {int(trial['total_s'] // 60)}:{trial['total_s'] % 60:04.1f}，{trial.get('shots', 0)} 个镜头")
    out.append(f"- 待确认 {todo} 项" + (f" · 待录 {unrec} 句" if voice == "record" else ""))
    out += ["", "> 勾 [x] = 确认这一项；下面的小勾是效果，单独确认，删掉那一行 = 不要这个效果。能改：旁白的文字、原声的起止时间、"
                "时长、素材、必选、画面、同框。素材写成「c012@0:31」或「IMG_5672.MOV@0:31」（文件名@分:秒）；〔〕里是给你看的文件名和画面描述，"
                "改了不算，新写的可以不带。不要某一项：类型后面加「（跳过）」或删掉那一条。「挑中」「试排」是算出来的，改了不算。"
                "每一项的编号（**L03**）不要改。改完告诉 Agent 同步。", ""]
    tops = [(k, plan[k]) for k in TOP_FX if isinstance(plan.get(k), dict)]
    if tops:
        out += ["## 片头片尾", ""] + [_fx_line(TOP_FX[k], o, indent="") for k, o in tops] + [""]
    for k, ch in enumerate(plan.get("chapters", []), 1):
        mine = [it for it in items if it.get("chapter") == ch["id"]]
        if not mine:
            continue
        out += [f"## {k} {ch.get('title', ch['id'])} {{#{ch['id']}}}", ""]
        for it in mine:
            box = " " if it.get("confirmed") is False else "x"
            skip = "（跳过）" if it.get("skip") else ""
            tr = t_items.get(it["id"], {})
            subs = []
            if it["type"] == "line":
                head = f"旁白{skip}｜{it.get('text', '')}"
                if it.get("file"):
                    subs.append(f"录音：{it['file']} {_num(it['start'])}–{_num(it['end'])}")
                else:
                    subs.append("录音：待录")
                if it.get("visuals"):
                    subs.append("画面：" + "；".join(_vis_text(v, clips) for v in it["visuals"]))
            elif it["type"] == "live":
                tag = "原声（环境声）" if it.get("ambient") else "原声"
                mid = (it["start"] + it["end"]) / 2
                head = (f"{tag}{skip}｜{it['clip_id']} {_clock(it['start'])}–{_clock(it['end'])}{clips.label(it['clip_id'], mid)}"
                        + (f"｜{it['reason']}" if it.get("reason") else ""))
            else:
                auto = bool(it.get("pool"))
                head = f"画面（{'自动挑' if auto else '点名'}）{skip}｜{it.get('text', '')}"
                dur = f"{_num(it['dur'])}s" if it.get("dur") is not None else AUTO_DUR
                subs.append(f"时长：{dur}" + (f"（试排 {_num(round(tr['dur_s'], 1))}s）" if tr.get("dur_s") is not None else ""))
                if auto:
                    subs.append("素材：" + "；".join(clips.ref(c, None, 12) for c in it["pool"]))
                    if it.get("pins"):
                        subs.append("必选：" + "；".join(clips.ref(p["clip_id"], p["at"]) for p in it["pins"]))
                    if it.get("rhythm"):
                        subs.append(f"节奏：{RHY[it['rhythm']]}")
                    if tr.get("picked"):
                        subs.append("挑中：" + "；".join(f"{clips.ref(p['clip_id'], p['at'], 12)} +{_num(p['dur'])}s" for p in tr["picked"]))
                else:
                    subs.append("画面：" + "；".join(_vis_text(v, clips) for v in it.get("visuals", [])))
            if it["type"] != "live" and it.get("reason"):
                subs.append(f"理由：{it['reason']}")
            if it.get("bgm"):
                subs.append(f"BGM：{BGM_LABEL[it['bgm']]}")
            if it.get("pip"):
                subs.append(f"同框：{_pip_text(it['pip'], clips)}")
            if it.get("caption"):
                subs.append(f"文字：{_cap_text(it['caption'])}")
            out.append(f"- [{box}] **{it['id']}** {head}".rstrip())
            out += [f"  - {s}" for s in subs]
            if thumbs:       # 缩略图：这一项的画面、原声段、自动挑中的镜头、同框的第二段
                vs = [(v["clip_id"], v.get("at")) for v in it.get("visuals") or []]
                if it["type"] == "live":
                    vs.append((it["clip_id"], (it["start"] + it["end"]) / 2))
                vs += [(p["clip_id"], p["at"]) for p in tr.get("picked", [])]
                if it.get("pip"):
                    vs.append((it["pip"]["clip_id"], it["pip"].get("at", 0)))
                pics = [(c, a, thumbs(c, a)) for c, a in vs]
                pics = [f"![{c}{' ' + _clock(a) if a is not None else ''}]({p})" for c, a, p in pics if p]
                if pics:
                    out.append("  - 缩略图：" + " ".join(pics))
            for kind in ("transition", "effect"):
                if isinstance(it.get(kind), dict):
                    out.append(_fx_line(FX_LABEL[kind], it[kind]))
            for i, v in enumerate(it.get("visuals") or [], 1):
                if isinstance(v.get("filter"), dict):
                    out.append(_fx_line(f"滤镜 {i}", v["filter"]))
        out.append("")
    if trial.get("dropped"):
        out += ["## 没用上的素材", ""] + [
            f"- {d['clip_id']}{clips.label(d['clip_id'])}（{d.get('item', '')}）{d.get('reason', '')}"
            for d in trial["dropped"]] + [""]
    return "\n".join(out).rstrip("\n") + "\n"


def _parse_fx(kind, val, checked, where, bad):
    """'叠化 0.6s｜理由' → 效果对象。"""
    parts = _split(val)
    toks = parts[0].split()
    if not toks:
        bad(f"{where}后面要写效果的名字")
        return None
    o = {"type": toks[0]}
    rest = toks[1:]
    if kind == "transition" and rest:
        d = to_seconds(rest[0])
        if d is None or d <= 0:
            bad(f"转场的时长「{rest[0]}」要写成 0.6s 这样")
        else:
            o["dur"] = d
    elif kind == "filter" and rest:
        x = to_seconds(rest[-1])
        if rest[0] != "强度" or x is None or not 0 <= x <= 100:
            bad("滤镜的强度写成「强度 80」（0–100）")
        else:
            o["intensity"] = x
    elif rest:
        o["type"] = parts[0]
    if len(parts) > 1 and parts[1]:
        o["reason"] = "｜".join(parts[1:])
    o["confirmed"] = checked
    return o


def _parse_visuals(val, bad, clips):
    out = []
    for tok in (t.strip() for t in re.split(r"[；;]", _unlabel(val)) if t.strip()):
        m = VIS.match(tok)
        at = to_seconds(m.group(2)) if m and m.group(2) else None
        if not m or (m.group(2) and at is None):
            bad(f"画面「{tok}」要写成 c012@0:31 或 IMG_5672.MOV@0:31（@ 后面的时间可以不写）")
            continue
        cid = clips.resolve(m.group(1), bad)
        if cid is None:
            continue
        v = {"clip_id": cid}
        if at is not None:
            v["at"] = at
        for flag in re.findall(r"（([^）]*)）", m.group(3) or ""):
            if flag == "消音":
                v["mute"] = True
            elif flag == "重复用":
                v["reuse"] = True
            else:
                bad(f"画面后面的（{flag}）不认识：只有（消音）（重复用）")
        out.append(v)
    return out


RETRIAL = ("dur", "pool", "pins", "visuals", "rhythm", "start", "end", "clip_id", "file")
TYPE_OF = {"旁白": "line", "原声": "live", "画面": "visual"}
ID_PREFIX = {"line": "L", "live": "V", "visual": "P"}


def md_to_edit(md, plan, names=None):
    """把 剪辑确认.md 的改动合进 plan。返回 (新 plan, 改动清单)。看不懂的行抛 Unparsed。
    names：编号 → 文件名（让用户能用文件名写素材）。"""
    clips = Clips(names)
    old = {it["id"]: it for it in plan.get("items", [])}
    ch_ids = [c["id"] for c in plan.get("chapters", [])]
    new_items, changes, bad_rows, top_fx = [], [], [], {}
    cur_ch = cur = None
    section = None                    # "fx"：片头片尾；"skip"：没用上的素材（只读）
    for n, raw in enumerate(md.splitlines(), 1):
        line = raw.rstrip()

        def bad(why, n=n, raw=raw):
            bad_rows.append((n, raw, why))
        if not line.strip() or line.startswith((">", "# ")) or line.lstrip().startswith("!["):
            continue
        if line.startswith("## "):
            m = HEAD.match(line)
            title, cid = m.group(1), m.group(2)
            cur = None
            if title == "片头片尾":
                section = "fx"
            elif title == "没用上的素材":
                section = "skip"
            elif cid in ch_ids:
                section, cur_ch = None, cid
            else:
                bad("这一章没有对上（标题后面的 {#ch…} 不要改）；要加章节请跟 Agent 说")
                section = "skip"
            continue
        if section == "skip":
            continue
        m = TASK.match(line)
        if section == "fx":
            mm = re.match(r"^[-*+] \[( |x|X)\]\s+(片头|片尾)[：:]\s*(.*)$", line)
            if not mm:
                bad("这里只能写「- [x] 片头：渐显」或「- [x] 片尾：渐隐」")
                continue
            kind = next(k for k, l in TOP_FX.items() if l == mm.group(2))
            top_fx[kind] = _parse_fx(kind, mm.group(3), mm.group(1) != " ", mm.group(2), bad)
            continue
        if m and cur_ch is None:
            if re.match(r"^- [^\[]", line):
                continue
            bad("这一条不在任何章节下面")
            continue
        if m:
            checked, iid, rest = m.group(1) != " ", m.group(2), m.group(3)
            parts = _split(rest)
            kind_txt, tags = _strip_paren(parts[0])
            flags = set()
            while tags:                                   # 「原声（环境声）（跳过）」：一层一层剥
                flags |= set(re.split(r"[，,]", tags))
                kind_txt, tags = _strip_paren(kind_txt)
            typ = TYPE_OF.get(kind_txt)
            cur = None
            if typ is None:
                bad("编号后面要写类型：旁白 / 原声 / 画面")
                continue
            if iid and iid not in old:
                bad(f"没有 {iid} 这一项：新加的项不要写编号")
                continue
            if iid and old[iid]["type"] != typ:
                bad(f"{iid} 原来是{next(k for k, v in TYPE_OF.items() if v == old[iid]['type'])}，类型不能在这里改")
                continue
            if iid and any(x["id"] == iid for x in new_items):
                bad(f"{iid} 出现了两次")
                continue
            it = dict(old[iid]) if iid else {"type": typ}
            if not iid:
                it["id"] = _next_id(ID_PREFIX[typ], list(old) + [x["id"] for x in new_items])
                it["_added"] = True
            unknown = flags - {"跳过", "环境声", "自动挑", "点名"}
            if unknown:
                bad(f"（{'，'.join(sorted(unknown))}）不认识：只有（跳过）（环境声）")
                continue
            it.update(chapter=cur_ch, confirmed=checked)
            it["skip"] = "跳过" in flags
            body = "｜".join(parts[1:])
            if typ == "line":
                it["text"] = body
                it.setdefault("visuals", [])
            elif typ == "live":
                it["ambient"] = "环境声" in flags
                mm = re.match(r"^(\S+)\s+([\d.:]+)\s*[–\-~—]\s*([\d.:]+)$", _unlabel(parts[1]).strip() if len(parts) > 1 else "")
                a, b = (to_seconds(mm.group(2)), to_seconds(mm.group(3))) if mm else (None, None)
                if not mm or a is None or b is None or b <= a:
                    bad("原声写成「原声｜c007 0:30.6–0:36.8｜说明」（素材可以写编号或文件名），结束要晚于开始")
                    continue
                cid = clips.resolve(mm.group(1), bad)
                if cid is None:
                    continue
                it.update(clip_id=cid, start=a, end=b)
                if len(parts) > 2:
                    it["reason"] = "｜".join(parts[2:])
                else:
                    it.pop("reason", None)
            else:
                it["text"] = body
                if not iid:
                    it["_mode"] = "pool" if "自动挑" in flags else "visuals"
            for k in ("transition", "effect", "bgm", "reason", "pip", "caption"):
                if not (k == "reason" and typ == "live"):
                    it[f"_had_{k}"] = it.pop(k, None)
            it["_filters"] = {}
            it["_seen"] = set()
            new_items.append(it)
            cur = it
            continue
        m = SUB.match(line)
        if m and cur is not None:
            box, label, val = m.group(1), m.group(2).strip(), m.group(3).strip()
            typ = cur["type"]
            cur["_seen"].add(label)
            fl = re.fullmatch(r"滤镜\s*(\d+)", label)
            if box is not None and (label in FX_BACK or fl):
                kind = "filter" if fl else FX_BACK[label]
                o = _parse_fx(kind, val, box != " ", label, bad)
                if o is None:
                    continue
                if fl:
                    cur["_filters"][int(fl.group(1)) - 1] = o
                elif kind == "filter":
                    bad("滤镜要写是第几个画面的：「滤镜 1：…」")
                else:
                    cur[kind] = o
            elif label == "理由" and typ != "live":
                cur["reason"] = val
            elif label == "同框":
                p = _parse_pip(_unlabel(val), bad, clips)
                if p is not None:
                    cur["pip"] = p
            elif label == "文字":
                cap = _parse_caption(val, bad)
                if cap is not None:
                    cur["caption"] = cap
            elif label == "BGM":
                if val not in BGM_BACK:
                    bad(f"BGM 只能写 {' / '.join(BGM_BACK)}")
                else:
                    cur["bgm"] = BGM_BACK[val]
            elif label == "录音" and typ == "line":
                if val == "待录":
                    continue
                mm = re.match(r"^(\S+)\s+([\d.:]+)\s*[–\-~—]\s*([\d.:]+)$", val)
                a, b = (to_seconds(mm.group(2)), to_seconds(mm.group(3))) if mm else (None, None)
                if not mm or a is None or b is None or b <= a:
                    bad("录音写成「录音：n1 0.4–5.2」（录音编号 起–止 秒）")
                else:
                    cur.update(file=mm.group(1), start=a, end=b)
            elif label == "画面" and (typ == "line" or (typ == "visual" and not cur.get("pool"))):
                cur["_visuals"] = _parse_visuals(val, bad, clips)
            elif label == "时长" and typ == "visual":
                v = re.sub(r"（[^）]*）$", "", val).strip()
                d = None if v == AUTO_DUR else to_seconds(v)
                if v != AUTO_DUR and (d is None or d < 2):
                    bad(f"时长写秒数（至少 2s），或写「{AUTO_DUR}」")
                else:
                    cur["_dur"] = d
            elif label == "素材" and typ == "visual":
                toks = [c for c in re.split(r"[\s，,、；;]+", _unlabel(val)) if c]
                pool = [clips.resolve(t, bad) for t in toks]
                if None not in pool:
                    cur["_pool"] = pool
            elif label == "必选" and typ == "visual":
                pins = _parse_visuals(val, bad, clips)
                if any("at" not in p for p in pins):
                    bad("必选要写到秒：c012@0:31")
                else:
                    cur["_pins"] = [{"clip_id": p["clip_id"], "at": p["at"]} for p in pins]
            elif label == "节奏" and typ == "visual":
                if val not in RHY_BACK:
                    bad(f"节奏只能写 {' / '.join(RHY_BACK)}")
                else:
                    cur["rhythm"] = RHY_BACK[val]
            elif label in ("挑中", "试排", "内容", "缩略图"):   # 只读（「内容」是旧版写的）
                pass                                      # 只读
            else:
                bad(f"「{label}」不是这一项能写的内容")
            continue
        if re.match(r"^- [^\[]", line) and cur_ch is None:
            continue                                      # 顶部的摘要行：只读
        bad("不是章节标题、一项，也不是一项下面的内容")
    if bad_rows:
        raise Unparsed(bad_rows)
    return _finish_edit(plan, old, new_items, top_fx, changes)


def _same_fx(new, was):
    """读回的效果和原来的是不是同一个（只看内容，不看确认状态）。"""
    strip = lambda o: {k: v for k, v in o.items() if k != "confirmed"}
    return isinstance(new, dict) and isinstance(was, dict) and strip(new) == strip(was)


def _settle_fx(new, was, who, label, changes):
    """读回的效果对象定稿：旧文件里没有 confirmed 字段（当作已确认）而用户也没动，就不平白多写一个键；有变化记进清单。"""
    if not isinstance(new, dict):
        return new
    if _same_fx(new, was):
        was_ok = was.get("confirmed") is not False
        if new["confirmed"] != was_ok:
            changes.append(f"{who}{'确认' if new['confirmed'] else '取消确认'}{label} {new['type']}")
        elif "confirmed" not in was:
            return dict(was)
    else:
        changes.append(f"{who}{label}{'改成' if isinstance(was, dict) else '加了'} {new['type']}")
    return new


def _finish_edit(plan, old, new_items, top_fx, changes):
    out = []
    for it in new_items:
        iid, typ = it["id"], it["type"]
        was = old.get(iid)
        seen = it.pop("_seen")
        filters = it.pop("_filters")
        added = it.pop("_added", False)
        mode = it.pop("_mode", None)
        had = {k: it.pop(f"_had_{k}", None) for k in ("transition", "effect", "bgm", "reason", "pip", "caption")}
        if it.get("caption") is not None and had["caption"] is not None \
                and caption_of(it) == caption_of({"caption": had["caption"]}):
            it["caption"] = had["caption"]               # 没改：保留原来的写法（字符串或对象）
        if "pip" not in it and had["pip"]:
            changes.append(f"{iid}：去掉了同框")
        elif it.get("pip") and had["pip"] and _same_pip(it["pip"], had["pip"]):
            it["pip"] = had["pip"]
        for k in ("transition", "effect"):                # 效果那一行被删掉 = 用户不要（记成 null，Agent 不再建议）
            if k not in it and had[k] is not None:
                it[k] = None
                changes.append(f"{iid}：去掉了{FX_LABEL[k]} {had[k].get('type', '')}")
            elif k not in it and was is not None and k in was:
                it[k] = None
            elif k in it:
                it[k] = _settle_fx(it[k], had[k], f"{iid}：", FX_LABEL[k], changes)
        if "bgm" not in it and had["bgm"]:
            changes.append(f"{iid}：去掉了 BGM {BGM_LABEL.get(had['bgm'], had['bgm'])}")
        if typ != "live" and "reason" not in it and had["reason"] and "理由" not in seen and was is not None:
            pass                                          # 理由那行删了：就不留了
        if "_visuals" in it or typ == "line" or (typ == "visual" and not it.get("pool") and mode != "pool"):
            vs = it.pop("_visuals", [] if "画面" not in seen else None)
            prev = (was or {}).get("visuals", [])
            if vs is None:
                vs = prev
            merged = []
            for i, v in enumerate(vs):
                p = prev[i] if i < len(prev) and prev[i].get("clip_id") == v["clip_id"] else None
                if p and "filter" in p and i not in filters:
                    v["filter"] = None if isinstance(p["filter"], dict) else p["filter"]
                    if isinstance(p["filter"], dict):
                        changes.append(f"{iid}：去掉了滤镜 {p['filter'].get('type', '')}")
                if i in filters:
                    v["filter"] = _settle_fx(filters[i], (p or {}).get("filter"), f"{iid}：", f"滤镜 {i + 1}", changes)
                merged.append(v)
            if typ == "line" or merged or mode == "visuals":
                it["visuals"] = merged
        if typ == "visual":
            if "_pool" in it:
                it["pool"] = it.pop("_pool")
                it.pop("visuals", None)
            if it.get("pool"):
                it["pins"] = it.pop("_pins", [] if was is not None and "必选" not in seen else it.get("pins", []))
                if not it["pins"]:
                    it.pop("pins")
            if "_dur" in it or "时长" in seen:
                d = it.pop("_dur", None)
                if d is None:
                    it.pop("dur", None)
                else:
                    it["dur"] = d
            if "节奏" not in seen:
                it.pop("rhythm", None)
        for k in [k for k in it if k.startswith("_")]:
            it.pop(k)
        for k in ("skip", "ambient"):
            if not it.get(k) and not (was or {}).get(k):
                it.pop(k, None)
        if was is None:
            changes.append(f"新加 {iid}（{it['chapter']}）：{it.get('text') or it.get('reason') or it.get('clip_id', '')}")
        else:
            diff = [k for k in sorted(set(it) | set(was)) if it.get(k) != was.get(k) and k != "confirmed"
                    and not (it.get(k) in (None, False, [], "") and was.get(k) in (None, False, [], ""))]
            if any(k in RETRIAL for k in diff) and it.get("confirmed"):
                it["confirmed"] = False                   # 改了要重新试排的内容：变回待确认
                changes.append(f"{iid}：改了 {'、'.join(k for k in diff if k in RETRIAL)}，变回待确认，重新试排后再勾")
            elif (it.get("confirmed") is not False) != (was.get("confirmed") is not False):
                changes.append(f"{iid}：{'确认' if it['confirmed'] else '取消确认'}")
            for k in diff:
                if k in RETRIAL or k in ("transition", "effect"):
                    continue
                label = {"skip": "跳过" if it.get(k) else "恢复", "ambient": "标成环境声" if it.get(k) else "取消环境声",
                         "chapter": f"挪到 {it.get(k)}", "text": f"文字改成「{it.get(k)}」",
                         "caption": f"说明文字改成「{caption_of(it)['text']}」" if it.get("caption") else "去掉了说明文字"}.get(k, f"{k} 改了")
                changes.append(f"{iid}：{label}")
            if "confirmed" not in was and it.get("confirmed") is True:
                it.pop("confirmed")                       # 旧文件没有这个字段、用户也没动：不平白多写一个键
        out.append(it)
    kept = {it["id"] for it in out}
    for pos, it in enumerate(plan.get("items", [])):      # 被删掉的：旁白句标成跳过留着，其余删除
        if it["id"] in kept:
            continue
        if it["type"] == "line":
            if not it.get("skip"):
                changes.append(f"{it['id']}：删掉了，标成跳过（录音还在，可以恢复）")
            keep = dict(it, skip=True, skip_reason=it.get("skip_reason") or "你在剪辑确认里删掉的")
            prev = next((p["id"] for p in reversed(plan["items"][:pos]) if p["id"] in {x["id"] for x in out}), None)
            at = next((i + 1 for i, x in enumerate(out) if x["id"] == prev), 0)
            out.insert(at, keep)
        else:
            changes.append(f"删掉 {it['id']}：{it.get('text') or it.get('reason') or it.get('clip_id', '')}")
    new = dict(plan, items=out)
    for k in TOP_FX:
        if k in top_fx and top_fx[k] is not None:
            new[k] = _settle_fx(top_fx[k], plan.get(k), "", TOP_FX[k], changes)
        elif isinstance(plan.get(k), dict):
            changes.append(f"去掉了{TOP_FX[k]} {plan[k].get('type', '')}")
            new[k] = None
    return new, changes


# ====================== 旁白稿（录音用，只读） ======================

def script_to_md(plan, title=""):
    """自己录旁白时给用户照着念的稿子：按章节列出要录的旁白句，原声和纯画面段只写一行提示。
    只读：改字在 剪辑确认.md 里改，这份每次同步都重新生成。没有旁白句返回 None。"""
    items = [it for it in plan.get("items", []) if not it.get("skip")]
    lines = [it for it in items if it.get("type") == "line"]
    if not lines:
        return None
    done = sum(1 for it in lines if it.get("file"))
    est = sum(len(re.sub(r"[\s，。！？、；：,.!?;:…“”\"'（）()]", "", it.get("text", ""))) for it in lines) / CPS
    out = [f"# {title + ' — ' if title else ''}旁白稿", "",
           f"- 共 {len(lines)} 句，约 {int(est // 60)} 分 {int(est % 60)} 秒；已录 {done} 句，待录 {len(lines) - done} 句", "",
           "> 照着念的稿子（只读）。要改字去「剪辑确认.md」里改，同步后这里跟着变。一章录一个文件最省事；"
           "念错了停一下重说整句，剪的时候自动取最后一遍。录完把录音交给 Agent。", ""]
    for k, ch in enumerate(plan.get("chapters", []), 1):
        mine = [it for it in items if it.get("chapter") == ch["id"]]
        if not any(it.get("type") == "line" for it in mine):
            continue
        out += [f"## {k} {ch.get('title', ch['id'])}", ""]
        for it in mine:
            if it["type"] == "line":
                n = len(re.sub(r"[\s，。！？、；：,.!?;:…“”\"'（）()]", "", it.get("text", "")))
                mark = "✓ " if it.get("file") else "待录 · "
                out.append(f"**{it['id']}** {it.get('text', '')}  ")
                out.append(f"<small>{mark}约 {max(1, round(n / CPS))} 秒</small>")
            elif it["type"] == "live":
                out.append(f"*（这里停一下，放原声{'：' + it['reason'] if it.get('reason') else ''}）*")
            else:
                out.append(f"*（这里停一下，只放画面{'：' + it['text'] if it.get('text') else ''}）*")
            out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


# ====================== 命令行 ======================

def _sha(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


LIST_KEYS = {"shoot": ("chapters", "shots"), "edit": ("items",)}


def sync_one(name, md_path, json_path, state, to_md, from_md, check):
    """同步一对文件。返回 (状态码, 说明行)。状态码 0 正常、1 有看不懂的行或两边改了同一处。
    Markdown 是对着「上次生成时的 JSON」（base，存在 W/sync_base_<name>.json）读回的，再把用户动过的地方合到现在的 JSON 上。"""
    plan = load_json(json_path, kind=dict)
    base_path = os.path.join(os.path.dirname(json_path), f"sync_base_{name}.json")
    base = load_json(base_path, default=None) if state.get(name) else None
    if not isinstance(base, dict):
        base = plan
    lines = []
    if os.path.exists(md_path):
        with open(md_path, encoding="utf-8") as f:
            md = f.read()
        if _sha(md) != state.get(name):
            try:
                from_user, changes = from_md(md, base)
                plan = merge3(base, from_user, plan, LIST_KEYS[name])
            except Unparsed as e:
                lines.append(f"{os.path.basename(md_path)} 有 {len(e.problems)} 行看不懂，这次什么都没写。改好再同步：")
                lines += [f"  第 {n} 行：{raw.strip()}\n    → {why}" for n, raw, why in e.problems]
                return 1, lines
            except Conflict as e:
                lines.append(f"{os.path.basename(md_path)} 和 {os.path.basename(json_path)} 在上次同步之后都改了同一处"
                             f"（{'、'.join(e.where)}），这次什么都没写。先确认以哪边为准："
                             "以 Markdown 为准就把 JSON 里这几处改回去再同步；以 JSON 为准就请用户撤掉 Markdown 里这几处的改动。")
                return 1, lines
            if changes:
                lines.append(f"{os.path.basename(md_path)} 里的改动（{len(changes)} 处）：")
                lines += [f"  · {c}" for c in changes]
                if not check:
                    _write_json(json_path, plan)
            else:
                lines.append(f"{os.path.basename(md_path)} 有改动，但没有需要读回的内容")
    if check:
        return 0, lines or [f"{os.path.basename(md_path)} 没有改动"]
    md = to_md(plan)
    os.makedirs(os.path.dirname(os.path.abspath(md_path)), exist_ok=True)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    state[name] = _sha(md)
    _write_json(base_path, plan)
    lines.append(f"→ {md_path}")
    return 0, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true", help="只看 Markdown 里改了什么，不写文件")
    ap.add_argument("--md-dir", help="Markdown 放哪（默认素材目录最外层；给一次就会记住）")
    ap.add_argument("--no-thumbs", action="store_true", help="剪辑确认里不带缩略图（默认有 W/thumbs 就带）")
    ap.add_argument("--thumbs", action="store_true", help=argparse.SUPPRESS)        # 旧写法：现在默认就带
    args = ap.parse_args(argv)
    W = os.path.abspath(args.work)
    sp = os.path.join(W, "sync_state.json")
    state = load_json(sp, default={}, kind=dict)
    md_dir = os.path.abspath(os.path.expanduser(args.md_dir)) if args.md_dir else state.get("md_dir") or os.path.dirname(W)
    state["md_dir"] = md_dir
    shoot_json, edit_json = os.path.join(W, "shoot_plan.json"), os.path.join(W, "narration_plan.json")
    if not os.path.exists(shoot_json) and not os.path.exists(edit_json):
        print(f"{W} 里既没有 shoot_plan.json 也没有 narration_plan.json：先写拍摄脚本或编排", file=sys.stderr)
        return 1
    code = 0
    title = ""
    if os.path.exists(shoot_json):
        title = (load_json(shoot_json, kind=dict).get("meta") or {}).get("title", "")
        c, lines = sync_one("shoot", os.path.join(md_dir, SHOOT_MD), shoot_json, state, shoot_to_md, md_to_shoot, args.check)
        code |= c
        print("\n".join(lines))
    if os.path.exists(edit_json):
        notes = load_json(os.path.join(W, "scene_notes.json"), default={}, kind=dict)
        trial = load_json(os.path.join(W, "narration_trial.json"), default={}, kind=dict)
        inv = os.path.join(W, "inventory.csv")
        names = {r["clip_id"]: r["name"] for r in read_csv(inv)} if os.path.exists(inv) else {}

        copy_to = None if args.no_thumbs or args.check else assets_dir(W, md_dir)

        def to_md(plan):
            th = None if args.no_thumbs else (lambda cid, at: _thumb(W, md_dir, cid, at, copy_to))
            return edit_to_md(plan, notes, trial, title, th, names)

        def from_md(md, plan):
            return md_to_edit(md, plan, names)
        c, lines = sync_one("edit", os.path.join(md_dir, EDIT_MD), edit_json, state, to_md, from_md, args.check)
        code |= c
        print("\n".join(lines))
        if c == 0 and not args.check:       # 自己录旁白时：另出一份照着念的旁白稿（只读）
            plan = load_json(edit_json, kind=dict)
            sp_md = os.path.join(md_dir, SCRIPT_MD)
            text = script_to_md(plan, title) if voice_of(plan) == "record" else None
            if text:
                with open(sp_md, "w", encoding="utf-8") as f:
                    f.write(text)
                print(f"→ {sp_md}")
    if not args.check and code == 0:
        _write_json(sp, state)
    return code


if __name__ == "__main__":
    sys.exit(main())
