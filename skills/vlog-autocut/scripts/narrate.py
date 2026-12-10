# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""编排：narration_plan.json → shots.csv + narration_track.json（所有片子都走这一步，文件名沿用旁白片时期的叫法）

用法:
  uv run --script narrate.py --work W --draft [--script W/narration_script.json]   # 自己录旁白时：由转写生成初稿
  uv run --script narrate.py --work W --dry-run                                    # 试排：每一项多长、配了哪些画面
  uv run --script narrate.py --work W                                              # 落地
  可调：--lead 0.3 --head 1.0 --tail 1.5 --pause-ratio 0.6 --pause-min 0.3 --pause-max 1.2 --file-gap 1.2
        --seed 7 --min-score 0.2（只影响自动挑镜头的纯画面段）

编排里的三种项（voice 决定能写哪几种：record 全部 / live 没有旁白句 / none 只有纯画面段 / tts 还没实现）：
  line    旁白句：用户录的一句话，画面按 visuals 配，时长就是这句话
  live    原声段：画面和声音都取素材的 [start, end]
  visual  纯画面段：没有人声。visuals + dur（点名），或 pool [+ pins / dur / rhythm]（自动挑镜头）
顶层可选：opening {style: fastcut | none}（快切开场整段放最前，BGM 从它之后起）、
          bgm [{path, beatsync, from, anchor, gain, fade}]（beatsync 的歌：纯画面段的切点吸附拍点、段尾吸附小节线）

时间线：
  同一文件里相邻的保留句合成一段连续音频（停顿里留着真实底噪）；停顿按比例压缩、夹在上下限之间，
  要缩短时从停顿中间剪掉一截。块的首尾向外扩到最近的静音（最多 0.3s），永不内缩，免得吃字。
  live 段、纯画面段插在旁白之间、前后无间隔；跨文件留 file-gap；片头 head、片尾 tail 只加在旁白句和原声段上。
  卡点是排时间线时做的：纯画面段变长变短，后面的旁白、字幕一起顺延，不会错位。
"""
import argparse
import difflib
import json
import os
import random
import re
import sys
from contextlib import nullcontext
from dataclasses import dataclass, fields

import fx
from common import (CAPTION_KEYS, CAPTION_MAX, ITEM_LABEL, caption_of, OPENING_ITEM, OPENING_STYLES, PIP_CORNERS, PIP_KEYS, PIP_SIDES, US, VOICE_ITEMS, VOICES,
                    load_json, split_sub, tts_message, voice_of)
from plan import (GAP, MIN_KEEP_SCORE, MIN_SHOT, NO_LIMIT, RHYTHMS, _keep_best, _sort, fill, fmt, load_clips, pick_one,
                  place_pin, place_pins, rhythm_reorder, shots_for_clip, write_shots)

RESTART_WORDS = ("重来", "不对", "再来一遍")
RETAKE_RATIO = 0.8       # 两句相似到这个程度，就当作同一句录了两遍
RETAKE_WINDOW = 3        # 只和后面这么多句比（重录总是紧挨着）
RESTART_MAX_CHARS = 8    # 「重来」类关键词出现在不超过这么多字的短句里才算口头标记
HALF_MIN_CHARS = 4       # 「重来」前一句至少这么多字，才可能是说了一半的句子（太短的什么都像）
HALF_RATIO = 0.8         # 前一句和重说那句的开头相似到这个程度，就当作说了一半
SCRIPT_RATIO = 0.6       # 转写句和稿子句相似到这个程度才算对上
SPLIT_GAIN = 0.05        # 和前一段拼起来比单独更像稿子这么多，就当作同一句被 Whisper 拆成了两段
OVERLAP_TOL = 0.3        # 相邻两句在源文件里重叠不超过这么多秒（Whisper 边界误差）仍算连续
BGM_MODES = ("up", "drop")
TALK_PENALTY = 0.5       # 素材里对镜说话的区间，挑画面时得分乘这个系数（免得画面张嘴、声音是旁白）
NUDGE_MAX = int(0.1 * US)  # 一槽末尾剩下不到这么长、下一槽是旁白句时，分界线提前挤给下一句


@dataclass
class Opts:
    lead: float = 0.3
    head: float = 1.0
    tail: float = 1.5
    pause_ratio: float = 0.6
    pause_min: float = 0.3
    pause_max: float = 1.2
    file_gap: float = 1.2
    edge_max: float = 0.3
    fade: float = 0.015


def _us(s):
    return round(float(s) * US)


def _norm(text):
    return re.sub(r"[\s，。！？、；：,.!?;:…“”\"'（）()]", "", text)


def _ratio(a, b):
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


# ---------- 校验 ----------

def _isnum(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _check_visuals(iid, visuals, clip_durs):
    """一项里 visuals 列表的错误（旁白句和点名写法的纯画面段共用）。"""
    errs = []
    for v in visuals:
        cid = v.get("clip_id") if isinstance(v, dict) else None
        for f in ("reuse", "mute"):
            if isinstance(v, dict) and f in v and not isinstance(v[f], bool):
                errs.append(f"{iid}：visuals 的 {f} 要写 true / false，现在是 {v[f]!r}")
        if cid not in clip_durs:
            errs.append(f"{iid}：素材 {cid} 不在 inventory 里")
        elif v.get("at") is not None and not isinstance(v["at"], (int, float)):
            errs.append(f"{iid}：素材 {cid} 的 at 要是秒数，现在是 {v['at']!r}")
        elif v.get("at") is not None and not 0 <= float(v["at"]) <= clip_durs[cid]:
            errs.append(f"{iid}：素材 {cid} 的 at={v['at']}s 超出素材长度 {clip_durs[cid]}s")
    return errs


def _check_visual_item(iid, it, clip_durs):
    """纯画面段：点名（visuals + dur）或自动（pool，可带 pins / dur / rhythm）。"""
    errs = []
    vis, pool, dur = it.get("visuals"), it.get("pool"), it.get("dur")
    if dur is not None and (not _isnum(dur) or dur * US < MIN_SHOT):
        errs.append(f"{iid}：dur 要是不小于 {MIN_SHOT / US:g} 的秒数，现在是 {dur!r}")
    if it.get("rhythm") is not None and it["rhythm"] not in RHYTHMS:
        errs.append(f"{iid}：rhythm 只能是 {' / '.join(RHYTHMS)}，不是 {it['rhythm']!r}")
    if bool(vis) == bool(pool):
        errs.append(f"{iid}：纯画面段要么写 visuals + dur（点名画面），要么写 pool（自动挑镜头），二选一")
    elif vis:
        if not isinstance(vis, list):
            return errs + [f"{iid}：visuals 应该是列表"]
        if dur is None:
            errs.append(f"{iid}：点名写法要写 dur（这一段多长，秒）")
        if "pins" in it:
            errs.append(f"{iid}：pins 只用于 pool 写法；点名写法在 visuals 里写 at")
        errs += _check_visuals(iid, vis, clip_durs)
    else:
        if not isinstance(pool, list) or not all(isinstance(c, str) for c in pool):
            return errs + [f"{iid}：pool 应该是素材编号的列表"]
        for cid in pool:
            if cid not in clip_durs:
                errs.append(f"{iid}：素材 {cid} 不在 inventory 里")
        pins = it.get("pins", [])
        if not isinstance(pins, list):
            return errs + [f"{iid}：pins 应该是列表"]
        for p_ in pins:
            cid = p_.get("clip_id") if isinstance(p_, dict) else None
            if cid not in pool:
                errs.append(f"{iid}：pin 的素材 {cid} 不在这一段的 pool 里")
            elif cid in clip_durs and (not _isnum(p_.get("at")) or not 0 <= p_["at"] <= clip_durs[cid]):
                errs.append(f"{iid}：pin {cid} 的 at 要是素材内的秒数（0–{clip_durs[cid]}），现在是 {p_.get('at')!r}")
    return errs


def _check_pip(iid, pip, clip_durs):
    """一项上的同框（画中画）：分屏或小窗。"""
    if not isinstance(pip, dict):
        return [f"{iid}：pip 要写成 {{\"layout\": \"split\" 或 \"window\", \"clip_id\": …, \"at\": 秒}}"]
    errs = []
    extra = sorted(set(pip) - PIP_KEYS)
    if extra:
        errs.append(f"{iid}：pip 有不认识的键 {'、'.join(extra)}（只能写 {'、'.join(sorted(PIP_KEYS))}）")
    cid = pip.get("clip_id")
    if cid not in clip_durs:
        errs.append(f"{iid}：同框的素材 {cid} 不在 inventory 里")
    elif not _isnum(pip.get("at", 0)) or not 0 <= pip.get("at", 0) < clip_durs[cid]:
        errs.append(f"{iid}：同框的 at 要是素材 {cid} 内的秒数（0–{clip_durs[cid]}），现在是 {pip.get('at')!r}")
    if pip.get("layout") == "split":
        if pip.get("side") not in PIP_SIDES:
            errs.append(f"{iid}：分屏要写 side（第二段画面放哪边）：{' / '.join(PIP_SIDES)}")
        for k in ("focus", "main_focus"):
            if k in pip and (not _isnum(pip[k]) or not 0 <= pip[k] <= 1):
                errs.append(f"{iid}：pip 的 {k} 要在 0–1 之间（取画面的哪一部分，0.5 是正中）")
    elif pip.get("layout") == "window":
        if pip.get("corner") not in PIP_CORNERS:
            errs.append(f"{iid}：小窗要写 corner（放哪个角）：{' / '.join(PIP_CORNERS)}")
        if not _isnum(pip.get("size", 0.3)) or not 0.1 <= pip.get("size", 0.3) <= 0.6:
            errs.append(f"{iid}：小窗的 size 是它占画面宽度的比例，要在 0.1–0.6 之间")
    else:
        errs.append(f"{iid}：pip 的 layout 只能是 split（分屏）或 window（小窗）")
    if "audio" in pip and not isinstance(pip["audio"], bool):
        errs.append(f"{iid}：pip 的 audio 要写 true / false")
    return errs


def _check_caption(iid, cap):
    """说明文字：字符串，或 {text, at?, dur?}（at / dur 是这一项内的秒数）。返回 (errs, warns)。"""
    if isinstance(cap, str):
        cap = {"text": cap}
    if not isinstance(cap, dict):
        return [f"{iid}：caption 要写成一句话，或 {{\"text\": …, \"at\": 秒, \"dur\": 秒}}"], []
    errs, warns = [], []
    extra = sorted(set(cap) - CAPTION_KEYS)
    if extra:
        errs.append(f"{iid}：caption 有不认识的键 {'、'.join(extra)}（只能写 {'、'.join(sorted(CAPTION_KEYS))}）")
    text = cap.get("text")
    if not isinstance(text, str) or not text.strip():
        errs.append(f"{iid}：caption 缺 text（画面上要显示的那句话）")
    elif len(text) > 24:
        warns.append(f"{iid}：说明文字 {len(text)} 个字，一眼读不完；拆成两项，或缩到 24 字以内")
    if "at" in cap and (not _isnum(cap["at"]) or cap["at"] < 0):
        errs.append(f"{iid}：caption 的 at 要是不小于 0 的秒数（从这一项开始算）")
    if "dur" in cap and (not _isnum(cap["dur"]) or cap["dur"] < 1):
        errs.append(f"{iid}：caption 的 dur 至少 1 秒")
    return errs, warns


BGM_KEYS = {"path", "gain", "fade", "beatsync", "from", "anchor"}


def _check_top(plan, chapters):
    """顶层的 voice / opening / bgm。"""
    errs = []
    voice = plan.get("voice")
    if voice is not None and voice not in VOICES:
        errs.append(f"voice 只能是 {' / '.join(VOICES)}，不是 {voice!r}")
    op = plan.get("opening")
    if op is not None and (not isinstance(op, dict) or op.get("style") not in OPENING_STYLES):
        got = op.get("style") if isinstance(op, dict) else op
        errs.append(f"opening 要写成 {{\"style\": …}}，现在支持的风格：{' / '.join(OPENING_STYLES)}；不是 {got!r}")
    bgm = plan.get("bgm")
    if bgm is None:
        return errs
    if not isinstance(bgm, list) or not all(isinstance(b, dict) for b in bgm):
        return errs + ["bgm 应该是列表，每首歌写成 {\"path\": …}"]
    order = {c: k for k, c in enumerate(chapters)}
    last = -1
    for k, b in enumerate(bgm, 1):
        w = f"bgm 第 {k} 首"
        extra = sorted(set(b) - BGM_KEYS)
        if extra:
            errs.append(f"{w} 有不认识的键 {'、'.join(extra)}（只能写 {'、'.join(sorted(BGM_KEYS))}）")
        if not isinstance(b.get("path"), str) or not b["path"]:
            errs.append(f"{w} 缺 path")
        elif b["path"].lower().endswith(".ncm"):
            errs.append(f"{w} {b['path']} 是网易云加密格式，剪映放不了；换 mp3 / flac / m4a")
        for f, lo in (("gain", 0), ("fade", 0), ("anchor", 0)):
            if f in b and (not _isnum(b[f]) or b[f] < lo):
                errs.append(f"{w} 的 {f} 要是不小于 {lo} 的数，现在是 {b[f]!r}")
        if "beatsync" in b and not isinstance(b["beatsync"], bool):
            errs.append(f"{w} 的 beatsync 要写 true / false")
        if k > 1 and "from" not in b:
            errs.append(f"{w} 要写 from（从哪一章开始换成这首）")
        if "from" in b:
            if b["from"] not in order:
                errs.append(f"{w} 的 from={b['from']!r} 不是 chapters 里的章节 id")
            elif order[b["from"]] <= last:
                errs.append(f"{w} 的 from 要在前一首歌的章节之后")
            else:
                last = order[b["from"]]
    return errs


def validate(plan, clip_durs, file_durs, catalog=None):
    """返回 (errs, warns)。clip_durs：{clip_id: 秒}；file_durs：{fid: 秒}（只含磁盘上存在的文件）。
    有效果字段时才读效果目录（catalog 不给就读 assets/fx_catalog.json）。"""
    errs, warns = [], []
    files = plan.get("files", {})
    items, chs = plan.get("items", []), plan.get("chapters", [])
    if not isinstance(items, list) or not isinstance(chs, list) or not isinstance(files, dict):
        return ["narration_plan.json 的 items / chapters 应该是列表，files 应该是对象"], warns
    for k, c in enumerate(chs, 1):
        if not isinstance(c, dict) or not c.get("id"):
            errs.append(f"chapters 第 {k} 项缺 id")
        elif c.get("rhythm") is not None and c["rhythm"] not in RHYTHMS:
            errs.append(f"章节 {c['id']} 的 rhythm 只能是 {' / '.join(RHYTHMS)}，不是 {c['rhythm']!r}")
    chapters = {c["id"] for c in chs if isinstance(c, dict) and c.get("id")}
    errs += _check_top(plan, [c["id"] for c in chs if isinstance(c, dict) and c.get("id")])
    voice = voice_of(plan)
    allowed = VOICE_ITEMS.get(voice, tuple(ITEM_LABEL))
    seen = set()
    for k, it in enumerate(items, 1):
        if not isinstance(it, dict) or not it.get("id"):
            errs.append(f"items 第 {k} 项缺 id")
            continue
        iid = it["id"]
        if iid in seen:
            errs.append(f"{iid}：id 重复")
        seen.add(iid)
        if it.get("chapter") not in chapters:
            errs.append(f"{iid}：章节 {it.get('chapter')} 没有在 chapters 里定义")
        if it.get("bgm") is not None and it["bgm"] not in BGM_MODES:
            errs.append(f"{iid}：bgm 只能是 up 或 drop，不是 {it['bgm']}")
        if it.get("pip") is not None:
            errs += _check_pip(iid, it["pip"], clip_durs)
        if it.get("caption") is not None:
            e2, w2 = _check_caption(iid, it["caption"])
            errs += e2
            warns += w2
        if "ambient" in it and (it.get("type") != "live" or not isinstance(it["ambient"], bool)):
            errs.append(f"{iid}：ambient（环境声）只能写在原声段上，值是 true / false")
        if it.get("type") in ITEM_LABEL and it["type"] not in allowed and not it.get("skip") \
                and not (it["type"] == "live" and it.get("ambient") is True):      # 环境声的原声段没有人声，哪种声音都能用
            want = next(v for v in ("live", "record") if it["type"] in VOICE_ITEMS[v])
            errs.append(f"{iid}：voice 是 {voice}（{VOICES[voice]}），不能有{ITEM_LABEL[it['type']]}；"
                        f"要用它就把 voice 改成 {want}")
        try:
            start, end = float(it.get("start", 0)), float(it.get("end", 0))
        except (TypeError, ValueError):
            errs.append(f"{iid}：start / end 要是秒数，现在是 {it.get('start')!r} / {it.get('end')!r}")
            continue
        if it.get("type") == "line" and not it.get("skip") and not (isinstance(it.get("text"), str) and it["text"].strip()):
            errs.append(f"{iid}：旁白句缺 text（字幕要用）")
        if it.get("type") == "line" and not it.get("file") and not it.get("skip"):
            errs.append(f"{iid}：这句旁白还没录（没有 file）。录完跑 transcribe.py --narration 和 narrate.py --draft；不要这句就标 skip")
        elif it.get("type") == "line" and not it.get("file"):
            pass                      # 没录、也标了跳过：不进成片
        elif it.get("type") == "line":
            fid = it.get("file")
            if fid not in files:
                errs.append(f"{iid}：旁白文件 {fid} 不在 files 里")
            elif fid not in file_durs:
                errs.append(f"{iid}：旁白文件 {files[fid]} 不存在")
            elif start >= end:
                errs.append(f"{iid}：start {start} 不早于 end {end}")
            elif end > file_durs[fid] + 0.05:
                errs.append(f"{iid}：end {end}s 超出旁白文件长度 {file_durs[fid]}s")
            errs += _check_visuals(iid, it.get("visuals", []), clip_durs)
            if it.get("bgm") == "up":
                warns.append(f"{iid}：旁白句上标 bgm: up 会盖住人声，已忽略")
        elif it.get("type") == "live":
            cid = it.get("clip_id")
            if cid not in clip_durs:
                errs.append(f"{iid}：素材 {cid} 不在 inventory 里")
            elif not 0 <= start < end <= clip_durs[cid] + 0.05:
                errs.append(f"{iid}：原声段 {start}–{end}s 超出素材 {cid}（{clip_durs[cid]}s）")
        elif it.get("type") == "visual":
            errs += _check_visual_item(iid, it, clip_durs)
        else:
            errs.append(f"{iid}：type 只能是 line、live 或 visual")
    if fx.has_fx(plan):
        try:
            e2, w2 = fx.validate_fx(plan, catalog or fx.load_catalog())
            errs += e2
            warns += w2
        except ValueError as e:
            errs.append(str(e))
    return errs, warns


# ---------- 重录与稿子对齐 ----------

def mark_retakes(lines):
    """没有旁白稿时找重录：返回新列表，被认定为废弃的句子加 skip / skip_reason，不改入参。"""
    out = [dict(l) for l in lines]

    def neighbour(k, step):
        j = k + step
        while 0 <= j < len(out):
            if out[j].get("file") == out[k].get("file") and not out[j].get("skip"):
                return j
            j += step
        return None

    def drop_half(k, retold):
        """「重来」前面那句如果是重说那句的开头（说了一半），也跳过。"""
        j = neighbour(k, -1)
        if j is None:
            return
        a = _norm(out[j]["text"])
        if len(a) >= HALF_MIN_CHARS and len(retold) > len(a) and _ratio(a, retold[:len(a)]) >= HALF_RATIO:
            out[j].update(skip=True, skip_reason="说了一半，后面重说了")

    for k, l in enumerate(out):
        t = _norm(l["text"])
        w = next((w for w in RESTART_WORDS if w in t), None)
        if w and t.startswith(w) and len(t) > RESTART_MAX_CHARS:
            # Whisper 把「重来，〈重说的整句〉」合成了一句：去掉开头的口头标记，保留后面的话
            rest = re.sub(rf"^[\s，。！？、,.!?]*{w}[\s，。！？、,.!?]*", "", l["text"])
            drop_half(k, _norm(rest))
            nxt = next((x for x in l.get("words") or [] if _norm(x["word"]) and _norm(x["word"]) not in w
                        and x["start"] >= l["start"]), None)
            if nxt is not None:
                l.update(start=nxt["start"], text=rest)
            else:
                l["note"] = f"开头有口头「{w}」，没有逐字时间去掉它：在 剪辑确认.md 里把 start 往后改一点"
            continue
        # 「重来」类口头标记：只认短句或出现在句尾，免得「不对劲」这种正常句子被误删
        if w and (len(t) <= RESTART_MAX_CHARS or t.endswith(w)):
            l.update(skip=True, skip_reason="口头重来")
            j = neighbour(k, 1)
            if j is not None:
                drop_half(k, _norm(out[j]["text"]))
            continue
        later = [m for m in out[k + 1:k + 1 + RETAKE_WINDOW] if m.get("file") == l.get("file")]
        if any(_ratio(l["text"], m["text"]) >= RETAKE_RATIO for m in later):
            l.update(skip=True, skip_reason="重录，取后一遍")
    return out


def align_to_script(lines, script):
    """有旁白稿时：每句转写对到最像的稿子句。同一稿子句录了几遍只留最后一遍；对不上的是口误或闲聊。
    返回 (lines, 没录到的稿子 id)。"""
    out = [dict(l) for l in lines]
    text = {s["id"]: s["text"] for s in script}
    last = {}            # 稿子 id → 最近一遍录音的句子下标（Whisper 拆开的一句有几段就有几个）
    prev = None
    for k, l in enumerate(out):
        if prev is not None and l.get("file") == out[prev].get("file"):
            sid = out[prev]["script_id"]
            group = "".join(out[j]["text"] for j in last[sid])
            if _ratio(group + l["text"], text[sid]) > _ratio(group, text[sid]) + SPLIT_GAIN \
                    and _ratio(out[prev]["text"], l["text"]) < RETAKE_RATIO:
                l["script_id"] = sid
                last[sid].append(k)
                prev = k
                continue
        best = max(script, key=lambda s: _ratio(l["text"], s["text"]), default=None)
        if best is None or _ratio(l["text"], best["text"]) < SCRIPT_RATIO:
            l.update(skip=True, skip_reason="稿外：口误或闲聊")
            continue
        l["script_id"] = best["id"]
        for j in last.get(best["id"], []):
            out[j].update(skip=True, skip_reason="重录")
        last[best["id"]] = [k]
        prev = k
    return out, [s["id"] for s in script if s["id"] not in last]


MULTI_GAIN = 0.15        # 一段转写对上连续几句稿子，比对上最像的单句至少好这么多，才按稿子切开
MULTI_MAX = 8            # 一段转写最多按几句稿子切
SAME_TEXT = 0.9          # 念的和稿子相似度低于它，在 note 里留下实际念的内容


def _split_by_script(lines, script):
    """流畅朗读时 Whisper 会把一个文件转成一整段：这段如果对上连续几句稿子，就按各句字数比例
    在逐字时间里切开，切点吸附到附近（±2 个字）停顿最长的地方。没有逐字时间的不切。"""
    out = []
    for l in lines:
        ws = l.get("words") or []
        lens = [len(_norm(w["word"])) for w in ws]
        best1 = max((_ratio(l["text"], x["text"]) for x in script), default=0)
        run = None
        if sum(lens) >= 4:
            for i in range(len(script)):
                for j in range(i + 2, min(len(script), i + MULTI_MAX) + 1):
                    r = _ratio(l["text"], "".join(x["text"] for x in script[i:j]))
                    if r >= SCRIPT_RATIO and r > best1 + MULTI_GAIN and (run is None or r > run[0]):
                        run = (r, i, j)
        if run is None:
            out.append(l)
            continue
        parts = script[run[1]:run[2]]
        if len(ws) < len(parts):              # 逐字时间太粗（一个词就是半句），切不开
            out.append(dict(l, split_fail=[x["id"] for x in parts]))
            continue
        slen = [max(1, len(_norm(x["text"]))) for x in parts]
        cum = [sum(lens[:k + 1]) for k in range(len(ws))]
        cuts, acc = [], 0
        for n in slen[:-1]:
            acc += n
            target = acc / sum(slen) * cum[-1]
            k0 = min(range(len(ws) - 1), key=lambda k: abs(cum[k] - target))
            near = [k for k in range(max(0, k0 - 2), min(len(ws) - 1, k0 + 3)) if not cuts or k > cuts[-1]]
            if not near:
                break
            cuts.append(max(near, key=lambda k: (ws[k + 1]["start"] - ws[k]["end"]) - 0.02 * abs(cum[k] - target)))
        if len(cuts) < len(parts) - 1:        # 切不出每一句：整段保留，别把两句并成一段再对到其中一句
            out.append(dict(l, split_fail=[x["id"] for x in parts]))
            continue
        a = 0
        for c in cuts + [len(ws) - 1]:
            piece = ws[a:c + 1]
            out.append(dict(l, start=piece[0]["start"], end=piece[-1]["end"],
                            text="".join(w["word"] for w in piece), words=piece))
            a = c + 1
    return out


def _apply_script(lines, script):
    """对上稿子的句子：id、文字、章节都用稿子的（和编排里的旁白稿一一对应）；稿外的句子沿用前一句的章节，
    另编 X 开头的 id。返回 (lines, chapters)。"""
    meta = {x["id"]: x for x in script}
    first_ch = next((x["chapter"] for x in script if x.get("chapter")), None)
    cur, titles, order, extra, takes, out = first_ch or "ch1", {}, [], 0, {}, []
    for l in lines:
        sid = l.pop("script_id", None)
        fail = l.pop("split_fail", None)
        prev = out[-1] if out else None
        if (sid is not None and not l.get("skip") and prev is not None and prev["id"] == sid
                and prev.get("file") == l.get("file")):
            prev["end"] = l["end"]            # Whisper 把一句拆成了两段：并回一句（和稿子一一对应）
            continue
        if sid is not None:
            x = meta[sid]
            cur = x.get("chapter") or cur
            if x.get("chapter_title") and cur not in titles:
                titles[cur] = x["chapter_title"]
            if l.get("skip"):                     # 被替掉的那几遍：留着可恢复，id 加后缀
                takes[sid] = takes.get(sid, 0) + 1
                l["id"] = f"{sid}-{takes[sid]}"
            else:
                l["id"] = sid
                if _ratio(l["text"], x["text"]) < SAME_TEXT:
                    l["note"] = f"转写和稿子差得较多（可能是同音字，也可能念得不一样）：{l['text']}。字幕用稿子，念的不一样就改 text"
                l["text"] = x["text"]
        else:
            extra += 1
            l["id"] = f"X{extra:02d}"
        if fail:
            l["note"] = (f"这段连着念了稿子 {'、'.join(fail)} 几句，逐字时间太粗没切开，时间按整段算；"
                         "需要的话手动拆成几句。" + (" " + l["note"] if l.get("note") else ""))
        l["chapter"] = cur
        if cur not in order:
            order.append(cur)
        out.append(l)
    default = "旁白" if first_ch is None else None
    return out, [{"id": c, "title": titles.get(c, default or c)} for c in order]


def draft_plan(speech, script=None):
    """narration_speech.json → narration_plan.json 初稿（visuals 留空，等 Claude 配画面）。"""
    lines = []
    for fid in sorted(speech["files"], key=lambda f: int(f[1:])):
        for l in speech["lines"].get(fid, []):
            lines.append({"type": "line", "chapter": "ch1", "file": fid, "start": l["start"], "end": l["end"],
                          "text": l["text"], "visuals": [], "words": l.get("words", [])})
    missing, chapters = [], [{"id": "ch1", "title": "旁白"}]
    if script:
        lines, missing = align_to_script(_split_by_script(lines, script), script)
        lines, chapters = _apply_script(lines, script)
    else:
        lines = mark_retakes(lines)
        for k, l in enumerate(lines, 1):
            l["id"] = f"L{k:02d}"
    for l in lines:
        l.pop("words", None)            # 逐字时间只给找重录用，不进 plan
    plan = {"files": dict(speech["files"]), "chapters": chapters,
            "items": [{"id": l.pop("id"), **l} for l in lines]}
    if missing:
        plan["missing_script"] = missing
    return plan


def merge_draft(plan, speech):
    """旁白稿已经写在编排里（旁白句只有文字、还没有 file）：录完以后把转写对上去。
    对上的句子填 file / start / end（文字、画面、确认状态都不动）；同一句的前几遍、稿外的话作为跳过的句子插在它旁边；
    没录到的句子保持待录。返回 (新 plan, 还没录到的句子 id)。不改入参。"""
    todo = [it for it in plan["items"] if it.get("type") == "line" and not it.get("file") and not it.get("skip")]
    titles = {c["id"]: c.get("title", c["id"]) for c in plan.get("chapters", [])}
    script = [{"id": it["id"], "text": it["text"], "chapter": it["chapter"], "chapter_title": titles.get(it["chapter"], "")}
              for it in todo]
    # 录音文件的编号（n1、n2…）是按文件名排的：后来又加了录音文件，编号可能挪位。先按路径把编排里的旧编号换成新的
    new_fid = {p: f for f, p in speech.get("files", {}).items()}
    old_path = plan.get("files", {})
    plan = dict(plan, files={new_fid.get(p, f): p for f, p in old_path.items()},
                items=[dict(it, file=new_fid.get(old_path.get(it["file"]), it["file"]))
                       if it.get("type") == "line" and it.get("file") else it for it in plan["items"]])
    # 已经对上过的录音（包括上次标成跳过的那几遍）不再拿来对：分几批录、重跑 --draft 时不会重复插进来
    path_of = plan.get("files", {})
    used = [(path_of.get(it.get("file")), float(it["start"]), float(it["end"])) for it in plan["items"]
            if it.get("type") == "line" and it.get("file")]
    speech = dict(speech, lines={
        fid: [l for l in ls if not any(p == speech["files"].get(fid) and l["start"] < e and l["end"] > s for p, s, e in used)]
        for fid, ls in speech.get("lines", {}).items()})
    draft = draft_plan(speech, script)
    got, extra, last = {}, {}, None                 # 稿子句 id → 对上的那一遍；稿子句 id → 排在它后面的跳过句
    taken = {it["id"] for it in plan["items"]}
    for d in draft["items"]:
        if d["id"] in {x["id"] for x in script} and not d.get("skip"):
            got[d["id"]] = d
            last = d["id"]
        else:
            d = dict(d, skip=True, skip_reason=d.get("skip_reason") or "稿子里没有这句")
            while d["id"] in taken:
                d["id"] += "x"
            taken.add(d["id"])
            extra.setdefault(last, []).append(d)
    items = [dict(x, chapter=plan["items"][0]["chapter"]) for x in extra.get(None, [])] if plan["items"] else []
    for it in plan["items"]:
        d = got.get(it["id"])
        if d is not None:
            it = dict(it, file=d["file"], start=d["start"], end=d["end"])
            if d.get("note"):
                it["note"] = d["note"]
        items.append(it)
        items += [dict(x, chapter=it["chapter"]) for x in extra.get(it["id"], [])]
    out = dict(plan, items=items, files={**plan.get("files", {}), **draft["files"]})
    return out, [it["id"] for it in todo if it["id"] not in got]


# ---------- 时间线 ----------

def _expand_start(s, sil, o):
    ends = [b for _, b in sil if b <= s]
    return max(s - o, max(ends, default=0), 0)


def _expand_end(e, sil, o, dur):
    starts = [a for a, _ in sil if a >= e]
    return min(e + o, min(starts, default=dur), dur)


def timeline(plan, silences, file_durs, opts, origin=0, visual=None, on_item=None):
    """排旁白在成片里的位置。返回 {"audio": [...], "marks": [...], "total_us"}，全部整数微秒。
    marks：line → {item, mouth_us, close_us}；live → {item, live: True, start_us, end_us}；
    纯画面段 → {item, visual: True, start_us, end_us}。
    origin：正片从成片的哪一刻开始（前面是快切开场）；visual(it, t0) → 这段纯画面从 t0 开始时有多长（微秒）；
    on_item(it, t)：每个保留项开始排之前调用（BGM 换歌用）。"""
    o = opts
    kept = [it for it in plan["items"] if not it.get("skip")]
    # 片头 / 片尾的空白只给旁白和原声：纯画面段自己就是画面，开场后面的原声段也不用再往前借
    head = _us(o.head) if kept and (kept[0]["type"] == "line" or (kept[0]["type"] == "live" and not origin)) else 0
    tail = _us(o.tail) if kept and kept[-1]["type"] != "visual" else 0
    sil = {f: [(_us(a), _us(b)) for a, b in v] for f, v in silences.items()}
    durs = {f: _us(d) for f, d in file_durs.items()}
    fade, edge = _us(o.fade), _us(o.edge_max)
    audio, marks = [], []
    cursor = origin + head
    seg = None            # 当前音频段：{fid, src_us, start_us}，结束于 prev 之后
    prev = None           # 上一个保留的 line（同块判断用）
    skipped_since = []    # prev 之后被 skip 的同文件句子
    last_kind = None

    def close_block():
        nonlocal seg
        if seg is None:
            return
        fid = seg["fid"]
        end = _expand_end(_us(prev["end"]), sil.get(fid, []), edge, durs[fid])
        _emit(end)
        seg = None

    def _emit(src_end):
        nonlocal cursor
        d = src_end - seg["src_us"]
        if d <= 0:
            raise ValueError(f"旁白时间线算出了 {d / US:.2f}s 的音频段（{seg['fid']} @ {seg['src_us'] / US:.2f}s），"
                             "检查 narration_plan.json 里这附近句子的 start / end 和顺序")
        audio.append({"fid": seg["fid"], "src_us": seg["src_us"], "start_us": seg["start_us"], "dur_us": d,
                      "fade_in_us": fade, "fade_out_us": fade})
        cursor = seg["start_us"] + d

    for it in plan["items"]:
        if it.get("skip"):
            # 只有源时间夹在上一句之后的跳过句才需要剪掉；挪到别处的跳过句与这一段音频无关
            if it.get("type") == "line" and prev is not None and it.get("file") == prev["file"] \
                    and _us(it["start"]) >= _us(prev["end"]):
                skipped_since.append(it)
            continue
        if it["type"] in ("live", "visual"):
            close_block()
            prev, skipped_since = None, []
            if on_item:
                on_item(it, cursor)
            d = _us(it["end"]) - _us(it["start"]) if it["type"] == "live" else visual(it, cursor)
            marks.append({"item": it["id"], it["type"]: True, "start_us": cursor, "end_us": cursor + d})
            cursor += d
            last_kind = "live"
            continue
        fid, s, e = it["file"], _us(it["start"]), _us(it["end"])
        same = prev is not None and fid == prev["file"] and s >= _us(prev["end"]) - _us(OVERLAP_TOL)
        if same:
            skipped_since = [k for k in skipped_since if _us(k["end"]) <= s]
            pe = _us(prev["end"])
            p = max(0, s - pe)
            if skipped_since:
                p = max(0, min(_us(skipped_since[0]["start"]) - pe, s - _us(skipped_since[-1]["end"])))
            if prev.get("pause_after") is not None:
                pp = _us(prev["pause_after"])
            else:
                pp = min(p, min(max(round(p * o.pause_ratio), _us(o.pause_min)), _us(o.pause_max)))
            if pp != p or skipped_since:
                q = min(pp, p)              # 只能剪短停顿；pause_after 要求更长时，补的是空白
                _emit(pe + q // 2)
                cursor += pp - q
                seg = {"fid": fid, "src_us": s - (q - q // 2), "start_us": cursor}
        else:
            close_block()
            if last_kind == "line":
                cursor += _us(o.file_gap)
            src = _expand_start(s, sil.get(fid, []), edge)
            seg = {"fid": fid, "src_us": src, "start_us": cursor}
        mouth = seg["start_us"] + (s - seg["src_us"])
        if on_item:      # 每一句都报：同一个录音文件里连着念的句子也可能跨章（换歌）
            on_item(it, max(origin, mouth - _us(o.lead)))
        marks.append({"item": it["id"], "mouth_us": mouth, "close_us": mouth + (e - s)})
        prev, skipped_since, last_kind = it, [], "line"
    close_block()
    return {"audio": audio, "marks": marks, "total_us": cursor + tail}


# ---------- 画面槽 ----------

def slots(tl, plan, opts, origin=0):
    """每个保留项一个槽，首尾相接覆盖 [origin, total_us)。line 的槽从「开口 − lead」开始（J-cut），
    但不早于前一个 live / 纯画面段的结束；live 和纯画面段的槽就是它自己。第一个槽从 origin 开始，最后一个到 total_us。
    槽的 kind：line / live / visual。"""
    marks = tl["marks"]

    def fixed(m):
        return m.get("live") or m.get("visual")
    starts = []
    for k, m in enumerate(marks):
        if k == 0:
            starts.append(origin)
        elif fixed(m):
            starts.append(m["start_us"])
        elif fixed(marks[k - 1]):
            starts.append(marks[k - 1]["end_us"])
        else:
            starts.append(max(m["mouth_us"] - round(opts.lead * US), starts[-1]))
    ends = starts[1:] + [tl["total_us"]]
    return [{"item": m["item"], "start_us": a, "end_us": b, "live": bool(m.get("live")),
             "kind": "live" if m.get("live") else "visual" if m.get("visual") else "line"}
            for m, a, b in zip(marks, starts, ends)]


# ---------- 铺画面 ----------

class _Penalty:
    """临时给素材里对镜说话的帧降权，退出时恢复。"""

    def __init__(self, clip, speech):
        self.clip, self.spans = clip, [(round(l["start"] * US), round(l["end"] * US)) for l in speech or []]

    def __enter__(self):
        self.orig = self.clip.frames
        if self.spans:
            self.clip.frames = [(t, s * TALK_PENALTY if any(a <= t <= b for a, b in self.spans) else s, bad)
                                for t, s, bad in self.orig]

    def __exit__(self, *exc):
        self.clip.frames = self.orig


def _try_place(c, at, d, speech, reuse=False):
    """在素材 c 里放一个长 d 的镜头：有 at 以它为中心，没有就取得分最高的窗口。成功则占用并返回 (a, score)。
    reuse=True 时调用方已在 c.unconstrained() 里，占用记进 reuse_used。"""
    with _Penalty(c, speech.get(c.clip_id)):
        if at is not None:
            w = place_pin(c, round(float(at) * US), d)
            if not w or w[1] != d:
                return None
            a = w[0]
        else:
            w = c.best_window(d)
            if not w:
                return None
            a = w[0]
        score = c.window_score(a, d)
    (c.reuse_used if reuse else c.used).append((a, a + d))
    return a, round(score or 0, 3)


def _place_in_free_segment(c, d, reuse=False):
    """把长 d 的镜头放进素材 c 最长的空闲段（居中）。空闲段起点常不在 STEP 网格上，best_window 会错过它。"""
    occ = c.reuse_used if reuse else c.used
    segs, cur = [], c.edge
    for u0, u1 in sorted(occ):
        segs.append((cur, u0 - c.gap - cur))
        cur = u1 + c.gap
    segs.append((cur, c.dur - c.edge - cur))
    a, length = max(segs, key=lambda x: x[1])
    if length < d:
        return None
    a += (length - d) // 2
    score = c.window_score(a, d)
    if score is None or not c.free(a, d):
        return None
    occ.append((a, a + d))
    return a, round(score, 3)


def _place_any(cands, clips, avoid, remaining, speech, partial, last=False, soft=frozenset(), can_nudge=False):
    """按顺序在候选画面里放一个镜头。partial=False 要整块盖住 remaining；partial=True 取素材里最长的空闲段
    （至少 MIN_SHOT）。last=True（本槽最后一块）时不留不足 MIN_SHOT 的零头：零头没有下一块可挪。
    返回镜头 dict（"v" 是选中的那个候选 dict 本身，layout 用它反查画面下标），放不下返回 None。
    v["reuse"] 的画面不管素材已被占用的区间（只和别的 reuse 镜头避让），avoid 里属于 soft 的素材
    （紧跟的原声段用的素材）对它不算数；前一个镜头的同素材仍然避开。"""
    for v in cands:
        c = clips.get(v["clip_id"])
        reuse = bool(v.get("reuse"))
        if c is None or c.clip_id in (avoid - soft if reuse else avoid):
            continue
        with c.unconstrained() if reuse else nullcontext():
            d = remaining
            if partial:
                d = min(c.longest_free(), remaining)
                # 不足 NUDGE_MAX 的零头、且下一槽是旁白句（can_nudge）：留给 layout 挤进下一句，不为它缩短这块
                if last and 0 < remaining - d < MIN_SHOT and not (can_nudge and remaining - d < NUDGE_MAX):
                    d = remaining - MIN_SHOT
                if d < MIN_SHOT:
                    continue
            w = _try_place(c, v.get("at"), d, speech, reuse)
            if not w and partial:
                w = _place_in_free_segment(c, d, reuse)   # 以 at 为中心 / 网格上都放不下：直接放进最长的空闲段
        if w:
            shot = {"kind": "narr", "clip": c, "in_us": w[0], "dur_us": d, "score": w[1], "v": v}   # v：选中的候选本身
            if reuse:
                shot["reuse"] = True
            if v.get("mute"):
                shot["mute"] = True
            return shot
    return None


def _extend(shot, extra, head=False):
    """把镜头延长 extra（head=True 时入点往前挪，出点不动）；素材不够长、碰到坏帧或别的占用就返回 False。
    extra 为负就是剪短（总是可行，只要剩下的不短于 0）。"""
    c, a, d = shot["clip"], shot["in_us"], shot["dur_us"]
    na, nd = (a - extra if head else a), d + extra
    reuse = bool(shot.get("reuse"))
    occ = c.reuse_used if reuse else c.used
    occ.remove((a, a + d))
    with c.unconstrained() if reuse else nullcontext():
        ok = nd > 0 and c.edge <= na and na + nd <= c.dur - c.edge and c.free(na, nd) and c.window_score(na, nd) is not None
    occ.append((na, na + nd) if ok else (a, a + d))
    if ok:
        shot["in_us"], shot["dur_us"] = na, nd
    return ok


# ---------- 纯画面段：自动挑镜头、卡点 ----------

AT_RESERVE = 3 * US       # 自动挑镜头时，给后面点名要用的那一刻（at）前后各留这么多（够一个 6s 的镜头）
BAR = 4                   # 每小节拍数（和 beatsync.py 一致）
SNAP_MIN = int(1.5 * US)  # 卡点后镜头至少这么长


def _pick_auto(it, clips, rhythm, seed, min_score):
    """自动写法的纯画面段：pin 先放；写了 dur 就按节奏凑满（凑不满报错），没写就每段素材只留最好的几个镜头。
    返回 (成片顺序的镜头, 没用上的素材 [(clip_id, 原因)])。会占用 clips 的 used。"""
    iid = it["id"]
    rng = random.Random(f"{seed}:{iid}")
    ids = list(dict.fromkeys(it["pool"]))
    pool = {cid: clips[cid] for cid in ids if clips[cid].usable >= MIN_SHOT}
    fixed = it.get("dur") is not None
    quota = _us(it["dur"]) if fixed else NO_LIMIT
    shots, left, k = place_pins(pool, quota, rng, it.get("pins", []), rhythm)
    reasons = {}
    if fixed:
        more, left = fill(pool, left, rng, k, rhythm)
        shots += more
        if left > 0:
            raise ValueError(f"{iid}：这段纯画面要 {it['dur']:g}s，pool 里的素材只凑得出 {(quota - left) / US:.1f}s，"
                             f"还差 {left / US:.1f}s：往 pool 里加素材、把 dur 调短，或去掉 dur 让时长由留下的镜头决定"
                             "（不会用慢放、定格或重复画面来凑）")
    else:
        pinned = {s["clip"].clip_id for s in shots}
        for c in sorted(pool.values(), key=lambda c: (c.shot_time, c.name)):
            if c.clip_id not in pinned:
                got, k = _keep_best(c, shots_for_clip(c), min_score, rhythm, rng, k, reasons)
                shots += got
                if not got and c.used and "坏帧" in reasons.get(c.clip_id, ""):
                    reasons[c.clip_id] = "别的项已经用了这段素材，剩下的地方放不下一个镜头"
        if not shots:
            why = "；".join(f"{c} {r}" for c, r in reasons.items()) or "素材都太短"
            raise ValueError(f"{iid}：pool 里没有一段素材留得下来（{why}）：换素材，或给想要的瞬间加 pin")
    used = {s["clip"].clip_id for s in shots}
    dropped = [(cid, f"太短（可用不足 {MIN_SHOT // US}s）" if cid not in pool else
                reasons.get(cid, "这一段的时长已经凑够" if fixed else "没有合适的窗口"))
               for cid in ids if cid not in used]
    shots = rhythm_reorder(_sort(shots))
    for s in shots:
        s["kind"] = "vis"
    return shots, dropped


def _pick_auto_all(plan, clips, seed, min_score):
    """给所有自动写法的纯画面段挑镜头。用户明确指定的先占位（原声段的范围、带 at 的画面前后），
    免得自动挑的镜头把后面点名要用的那一刻占走；挑完把占位撤掉。返回 ({item_id: 镜头}, 没用上的素材)。"""
    kept = [it for it in plan["items"] if not it.get("skip")]
    hold = []
    for it in kept:
        if it["type"] == "live" and it["clip_id"] in clips:
            hold.append((clips[it["clip_id"]], (_us(it["start"]), _us(it["end"]))))
        for v in it.get("visuals") or []:
            if v.get("at") is not None and v["clip_id"] in clips:
                at = _us(v["at"])
                hold.append((clips[v["clip_id"]], (at - AT_RESERVE, at + AT_RESERVE)))
    for c, span in hold:
        c.used.append(span)
    rhythm_of = {c["id"]: c.get("rhythm") for c in plan["chapters"]}
    picks, dropped = {}, []
    try:
        for it in kept:
            if it["type"] == "visual" and it.get("pool"):
                rhythm = RHYTHMS[it.get("rhythm") or rhythm_of.get(it["chapter"]) or "normal"]
                picks[it["id"]], d = _pick_auto(it, clips, rhythm, seed, min_score)
                dropped += [(it["id"], cid, why) for cid, why in d]
    finally:
        for c, span in hold:
            c.used.remove(span)
        for c in clips.values():
            c.gap = GAP             # _keep_best 为了把镜头隔开放大过间隔；后面卡点、配旁白句用回默认值
    return picks, dropped


def _snap_point(target, prev, grid, reach):
    """grid 里离 target 最近、又不早于 prev + SNAP_MIN 的点；偏离超过 reach（歌放完了、拍点不够）就不吸附。"""
    c = [g for g in grid if g >= prev + SNAP_MIN]
    g = min(c, key=lambda x: abs(x - target)) if c else None
    return g if g is not None and abs(g - target) <= reach else None


def _beat_len(beats):
    d = sorted(b - a for a, b in zip(beats, beats[1:]))
    return d[len(d) // 2] if d else US // 2


def _snap_durs(durs, t0, beats, bars):
    """一段从 t0 开始、各镜头长 durs 的画面：内部切点吸附到拍点，段尾吸附到小节线。返回新的时长列表。
    每个切点最多挪半拍（段尾最多半个小节）；吸附不上的保持原长。"""
    beat = _beat_len(beats)
    out, prev, target = [], t0, t0
    for i, d in enumerate(durs):
        target += d
        last = i == len(durs) - 1
        g = _snap_point(target, prev, bars if last else beats, beat * (BAR // 2 + 0.5) if last else beat)
        out.append(g - prev if g is not None else d)
        prev += out[-1]
    return out


def _snap_shots(shots, t0, beats, bars):
    """自动挑的镜头卡点：逐个把出点挪到拍点上（镜头变长时先往后延，不行就入点往前挪）。返回没卡上的镜头数。"""
    beat = _beat_len(beats)
    prev, target, missed = t0, t0, 0
    for i, sh in enumerate(shots):
        target += sh["dur_us"]
        last = i == len(shots) - 1
        g = _snap_point(target, prev, bars if last else beats, beat * (BAR // 2 + 0.5) if last else beat)
        delta = g - prev - sh["dur_us"] if g is not None else 0
        if delta and not (_extend(sh, delta) or _extend(sh, delta, head=True)):
            missed += 1               # 拍点用完（歌放完了）不算在这里：_Bgm.finish 会单独提醒歌不够长
        prev += sh["dur_us"]
    return missed


class _Bgm:
    """BGM 在成片里怎么铺：第一首从正片开头（快切开场之后）起，写了 from 的从那一章的第一项起；
    beatsync 的歌从第一拍（或 anchor 最近的小节线）进，给纯画面段提供成片时间上的拍点。"""

    def __init__(self, specs, songs, chapters, origin):
        self.specs, self.songs, self.origin = specs or [], songs or {}, origin
        self.order = {c["id"]: k for k, c in enumerate(chapters)}
        self.spans, self.cur, self.nxt = [], None, 0

    def enter(self, it, t):
        while self.nxt < len(self.specs):
            b = self.specs[self.nxt]
            if b.get("from") is not None and self.order[it["chapter"]] < self.order[b["from"]]:
                break
            self._start(b, t if self.spans or b.get("from") is not None else self.origin)
            self.nxt += 1

    def _start(self, b, t):
        if self.cur is not None:
            self.cur["end_us"] = t
        song = self.songs.get(b["path"]) if b.get("beatsync") else None
        src, beats = _us(b.get("anchor", 0)), None
        if song and song["beats"]:
            bs = song["beats"]
            src = min(bs[::BAR], key=lambda x: abs(x - src)) if "anchor" in b else bs[0]
            beats = [x for x in bs if x >= src]
        self.cur = {"path": os.path.expanduser(b["path"]), "start_us": t, "end_us": None, "src_us": src, "gain": b.get("gain", 0.2),
                    "fade": b.get("fade", 1.5), "_beats": beats, "_dur": song["dur"] if song else None}
        self.spans.append(self.cur)

    def grid(self, t0):
        """当前这首歌在成片时间上的 (拍点, 小节线)；这首歌不卡点（或还没开始放）返回 None。"""
        c = self.cur
        if c is None or not c["_beats"]:
            return None
        off = c["start_us"] - c["src_us"]
        beats = [b + off for b in c["_beats"]]
        return beats, beats[::BAR]

    def song_time(self, t):
        """成片 t 时刻放到了哪首歌的第几秒：(歌名, 歌内微秒)；没有 BGM 返回 None。"""
        for c in reversed(self.spans):
            if c["start_us"] <= t:
                return os.path.basename(c["path"]), c["src_us"] + t - c["start_us"]
        return None

    def finish(self, total):
        """(spans, warns)。spans：[{path, start_us, end_us, src_us, gain, fade}]，首尾相接铺到片尾。"""
        if self.cur is not None:
            self.cur["end_us"] = total
        out, warns = [], []
        for c in self.spans:
            if c["end_us"] <= c["start_us"]:
                continue
            if c["_dur"] is not None and c["end_us"] - c["start_us"] > c["_dur"] - c["src_us"]:
                t = c["start_us"] + c["_dur"] - c["src_us"]
                warns.append(f"{os.path.basename(c['path'])} 不够长：{fmt(t)} 就放完了，之后是从头循环、切点不再卡拍。"
                             "多给一首歌（bgm 里加一首并写 from），或少留些镜头")
            out.append({k: v for k, v in c.items() if not k.startswith("_")})
        for b in self.specs[self.nxt:]:
            warns.append(f"{os.path.basename(b['path'])} 没用上：from={b.get('from')!r} 这一章没有保留的项")
        return out, warns


def layout(plan, clips, speech, silences, file_durs, opts, opening=None, songs=None, seed=7,
           min_score=MIN_KEEP_SCORE):
    """narration_plan → (shots 行, narration_track, 报告)。不读写文件；会占用 clips 的 used。
    opening：快切开场那段素材（Clip），整段放在最前面；songs：{歌曲路径: {beats: [微秒], dur}}（卡点用）；
    seed / min_score 只影响自动写法的纯画面段。"""
    origin = opening.dur if opening is not None else 0
    bgm = _Bgm(plan.get("bgm"), songs, plan["chapters"], origin)
    picks, auto_dropped = _pick_auto_all(plan, clips, seed, min_score)
    pieces_of, off_beat = {}, []

    def visual(it, t0):
        """排到这段纯画面时它有多长：有拍点就先卡点（自动挑的镜头直接改时长，点名的先定每块多长）。"""
        grid = bgm.grid(t0)
        if it.get("pool"):
            if grid and _snap_shots(picks[it["id"]], t0, *grid):
                off_beat.append(it["id"])
            return sum(s["dur_us"] for s in picks[it["id"]])
        L = _us(it["dur"])
        n = max(1, min(len(it["visuals"]), L // MIN_SHOT))
        ps = [L // n] * (n - 1) + [L - L // n * (n - 1)]
        pieces_of[it["id"]] = _snap_durs(ps, t0, *grid) if grid else ps
        return sum(pieces_of[it["id"]])

    tl = timeline(plan, silences, file_durs, opts, origin, visual, bgm.enter)
    sl = slots(tl, plan, opts, origin)
    bgm_spans, bgm_warns = bgm.finish(tl["total_us"])
    items = {it["id"]: it for it in plan["items"]}
    marks = {m["item"]: m for m in tl["marks"]}
    chapters = plan["chapters"]
    ch_no = {c["id"]: k for k, c in enumerate(chapters, 1)}
    ch_title = {c["id"]: c.get("title", c["id"]) for c in chapters}
    report = {"fallback": [], "unpaired": [], "skipped": [], "warns": list(bgm_warns), "items": [],
              "dropped": auto_dropped, "bgm": bgm_spans, "chapter_marks": []}
    if off_beat:
        report["warns"].append(f"{'、'.join(off_beat)}：有镜头没卡上拍（素材不够长，延不到拍点）")
    for it in plan["items"]:
        if it.get("skip"):
            report["skipped"].append((it["id"], it.get("skip_reason", "")))
    for c in clips.values():
        c.silences = []                       # 旁白下的原声只是垫底，静音吸附没意义
    pool = {}                                 # 章节 → 本章出现过的素材
    for it in plan["items"]:
        if it.get("skip"):
            continue
        ids = [it["clip_id"]] if it["type"] == "live" else \
            [v["clip_id"] for v in it.get("visuals") or []] + list(it.get("pool") or [])
        pool.setdefault(it["chapter"], [])
        pool[it["chapter"]] += [c for c in ids if c in clips and c not in pool[it["chapter"]]]

    shots = {}                                # 槽序号 → [shot]
    # 1. 先放 live：画面严格取 [start, end]，片头 / 片尾的槽向外延伸
    for k, s in enumerate(sl):
        if not s["live"]:
            continue
        it, m = items[s["item"]], marks[s["item"]]
        c = clips[it["clip_id"]]
        a = round(it["start"] * US) - (m["start_us"] - s["start_us"])
        d = s["end_us"] - s["start_us"]
        if a < 0:
            raise ValueError(f"{it['id']}：原声段在片头，素材 {c.clip_id} 在 {it['start']}s 之前不够放片头："
                             f"把 --head 调到 {max(0.0, it['start'] - (m['start_us'] - s['start_us'] - opts.head * US) / US):.1f} 以下（或 --head 0）")
        if a + d > c.dur:
            raise ValueError(f"{it['id']}：原声段在片尾，素材 {c.clip_id} 在 {it['end']}s 之后不够放片尾："
                             f"把 --tail 调到 {max(0.0, (c.dur - round(it['end'] * US)) / US):.1f} 以下")
        c.used.append((a, a + d))
        if c.window_score(a, d) is None:
            report["warns"].append(f"{it['id']}：原声段 {c.clip_id} 里有坏帧（按你给的范围保留）")
        shots[k] = [{"kind": "amb" if it.get("ambient") else "live", "clip": c, "in_us": a, "dur_us": d,
                     "score": round(c.window_score(a, d) or 0, 3),
                     "item": it["id"], "vis": None}]

    # 2. 再按成片顺序给 line 铺画面
    line_slots = [k for k, s in enumerate(sl) if s["kind"] == "line"]
    prev_shot = None

    def is_line(j):
        """第 j 个槽是旁白句：它和前一个槽的分界可以挪一点（旁白的声音不动）。"""
        return j < len(sl) and sl[j]["kind"] == "line"
    for k, s in enumerate(sl):
        if s["live"]:
            prev_shot = shots[k][-1]
            continue
        it = items[s["item"]]
        if s["kind"] == "visual" and it.get("pool"):      # 自动挑好的镜头，时长在排时间线时已经定了
            shots[k] = [dict(sh, item=it["id"], vis=None) for sh in picks[it["id"]]]
            prev_shot = shots[k][-1]
            continue
        is_vis = s["kind"] == "visual"
        L = s["end_us"] - s["start_us"]
        vis = it.get("visuals", [])

        def own_src(sh, it=it, vis=vis):
            """新建的镜头记来源：属于哪一项、实际选中的是第几个画面（按对象认；借来的、pick_one 的是 None）。
            被 _extend 延长的镜头不经过这里，保持原来的来源。"""
            v = sh.pop("v", None)
            sh["item"], sh["vis"] = it["id"], next((j for j, x in enumerate(vis) if x is v), None)
            return sh
        # 紧跟着的原声段用的素材：这一槽的最后一个镜头不能是它，否则同一素材前后相邻
        next_live = items[sl[k + 1]["item"]]["clip_id"] if k + 1 < len(sl) and sl[k + 1]["live"] else None
        if prev_shot is not None and not is_vis and (L < MIN_SHOT or not vis):
            if not vis:
                report["unpaired"].append(it["id"])
            # 原声段的画面就是用户给的那段声音，不能延长（会把范围外的原声以人声音量带进旁白）；纯画面段的镜头同理
            if prev_shot["kind"] == "narr" and prev_shot["clip"].clip_id != next_live:
                if _extend(prev_shot, L):
                    continue
                # 素材只差不到 NUDGE_MAX 就到头（21.0s 的地图延续到 21.031s）：延长到头，零头挤给下一句
                c = prev_shot["clip"]
                short = prev_shot["in_us"] + prev_shot["dur_us"] + L - (c.dur - c.edge)
                if 0 < short < NUDGE_MAX and is_line(k + 1) and _extend(prev_shot, L - short):
                    s["end_us"] -= short
                    sl[k + 1]["start_us"] -= short
                    continue
        # 借来的画面不带原句的 at：那一刻是原句自己要用的，借用只取素材里还空着的地方。
        # 点名写法的纯画面段不借画面：凑不够就报错，由用户决定加素材还是调短
        j = None if is_vis else line_slots.index(k)
        neighbours = [] if is_vis else [
            {"clip_id": v["clip_id"]} for jj in (j - 1, j + 1) if 0 <= jj < len(line_slots)
            for v in items[sl[line_slots[jj]]["item"]].get("visuals", [])]
        if is_vis:
            pieces = list(pieces_of[it["id"]])
        else:
            n = max(1, min(len(vis), L // MIN_SHOT)) if vis else 1
            pieces = [L // n] * (n - 1) + [L - L // n * (n - 1)]
        got = []
        for i, d in enumerate(pieces):
            remaining = d
            while remaining > 0:
                last = (got[-1] if got else prev_shot)
                avoid = {last["clip"].clip_id} if last else set()
                if i == len(pieces) - 1 and next_live:
                    avoid.add(next_live)
                # reuse 画面可以紧挨着用同素材的原声段（但仍不和前一个镜头同素材）
                soft = frozenset({next_live} - {last["clip"].clip_id if last else None}) if next_live else frozenset()
                own = ([vis[i]] if i < len(vis) else []) + [v for v in vis if v is not (vis[i] if i < len(vis) else None)]
                others = [] if is_vis else [clips[c] for c in pool.get(it["chapter"], []) if c not in avoid]
                # 先找能整块盖住的；素材都比这块短时，放得下多少放多少，剩下的交给下一个候选。
                # 本块指定的画面最优先，其次本句别的画面，最后才是借来的（相邻句的画面、本章出现过的素材）
                tail = i == len(pieces) - 1
                nudge_ok = tail and is_line(k + 1)

                def place(rem, avoid=avoid, own=own, others=others, tail=tail, soft=soft, nudge_ok=nudge_ok):
                    p_ = (_place_any(own[:1], clips, avoid, rem, speech, False, soft=soft)
                          or _place_any(own[:1], clips, avoid, rem, speech, True, tail, soft, nudge_ok)
                          or _place_any(own[1:], clips, avoid, rem, speech, False, soft=soft)
                          or _place_any(own[1:], clips, avoid, rem, speech, True, tail, soft, nudge_ok)
                          or _place_any(neighbours, clips, avoid, rem, speech, False))
                    pool_ = [c for c in others if c.clip_id not in avoid]
                    if p_ is None:
                        with _Penalties(pool_, speech):
                            p_ = pick_one(pool_, rem, "narr")
                        if p_ is not None:
                            p_["kind"] = "narr"
                    return p_ or _place_any(neighbours + [{"clip_id": c.clip_id} for c in pool_],
                                            clips, avoid, rem, speech, True, tail, soft, nudge_ok)
                placed = place(remaining)
                if placed is None and is_vis:      # 点名的画面只有这一段素材：和前一个镜头同素材也照用（用户点的）
                    placed = place(remaining, avoid=set())
                if placed is not None:
                    own_src(placed)
                if placed is None and is_vis:
                    raise ValueError(f"{it['id']}：这段纯画面要 {L / US:g}s，点名的画面只凑得出 {(L - sum(pieces[i:]) + d - remaining) / US:.1f}s"
                                     "（素材不够长、有坏帧，或已经被别处用了）：多点几个画面、把 dur 调短，"
                                     "或改成 pool 写法自动挑（不会用慢放、定格或重复画面来凑）")
                if placed is None:
                    raise ValueError(f"章节 {it['chapter']}（{it['id']}）没有可用的素材来铺这句旁白："
                                     f"本句和相邻句的画面都被占用或不够 {MIN_SHOT / US:g}s，给这句多配一两个画面")
                if placed["clip"].clip_id not in {v["clip_id"] for v in own}:
                    report["fallback"].append((it["id"], placed["clip"].clip_id))
                got.append(placed)
                remaining -= placed["dur_us"]
                if 0 < remaining < MIN_SHOT:
                    # 零头不单独成镜头：并进本槽里能延长的镜头（往后延长，或入点往前挪），
                    # 并不进去就挪给下一块；最后一块就把刚放的镜头剪短，凑出一个够 MIN_SHOT 的镜头
                    if any(_extend(g, remaining) for g in reversed(got)) or \
                            any(_extend(g, remaining, head=True) for g in reversed(got)):
                        remaining = 0
                    elif i + 1 < len(pieces):
                        pieces[i + 1] += remaining
                        remaining = 0
                    elif remaining < NUDGE_MAX and is_line(k + 1):
                        # 微小零头（如 21.0s 的地图配 21.031s 的槽）：分界线提前，挤给下一句，不为它切一刀
                        s["end_us"] -= remaining
                        sl[k + 1]["start_us"] -= remaining
                        remaining = 0
                    else:
                        cut = MIN_SHOT - remaining
                        if placed["dur_us"] - cut >= MIN_SHOT and _extend(placed, -cut):
                            nxt = place(MIN_SHOT, avoid={placed["clip"].clip_id} | ({next_live} if next_live else set()))
                            if nxt is not None:
                                own_src(nxt)
                                if nxt["clip"].clip_id not in {v["clip_id"] for v in own}:
                                    report["fallback"].append((it["id"], nxt["clip"].clip_id))
                                got.append(nxt)
                                remaining = 0
                            else:
                                _extend(placed, cut)       # 放不进去：恢复原样，留给下一轮
        if any(g["dur_us"] < MIN_SHOT for g in got):
            report["warns"].append(f"{it['id']}：有个镜头不到 {MIN_SHOT / US:g}s（本句和相邻句的素材都凑不出更长的），"
                                   "给这句多配一个画面，或在剪映里手动调")
        if is_vis:
            for g in got:
                g["kind"] = "vis"
        shots[k] = got
        prev_shot = got[-1]

    # 3. 输出（srcs 与 rows 一一对应；slots 是零头挤过之后的最终槽，fx 按它们算）
    rows, t = [], 0
    report["srcs"], report["slots"] = [], [dict(s) for s in sl]
    if opening is not None:      # 快切开场：整段素材放在最前面，不属于任何一项
        rows.append({"idx": 1, "chapter": 0, "chapter_title": "开场", "chapter_function": "opening", "kind": "opening",
                     "name": opening.name, "source": opening.path, "in_s": 0.0, "dur_s": round(origin / US, 3),
                     "start_s": 0.0, "in_us": 0, "dur_us": origin, "start_us": 0, "score": 0, "mute": ""})
        report["srcs"].append({"item": OPENING_ITEM, "vis": None, "clip_id": opening.clip_id})
        t = origin
    seen_ch = set()
    for k, s in enumerate(sl):
        it = items[s["item"]]
        if it["chapter"] not in seen_ch:
            seen_ch.add(it["chapter"])
            report["chapter_marks"].append((ch_title[it["chapter"]], s["start_us"], bgm.song_time(s["start_us"])))
        report["items"].append({"item": it["id"], "start_us": s["start_us"], "end_us": s["end_us"],
                                "text": it.get("text", it.get("reason", "")), "live": s["live"], "kind": s["kind"],
                                "shots": [(sh["clip"].clip_id, sh["in_us"], sh["dur_us"],
                                           {f: True for f in ("reuse", "mute") if sh.get(f)})
                                          for sh in shots.get(k, [])]})
        for sh in shots.get(k, []):
            c = sh["clip"]
            rows.append({"idx": len(rows) + 1, "chapter": ch_no[it["chapter"]], "chapter_title": ch_title[it["chapter"]],
                         "chapter_function": "", "kind": sh["kind"], "name": c.name, "source": c.path,
                         "in_s": round(sh["in_us"] / US, 3), "dur_s": round(sh["dur_us"] / US, 3),
                         "start_s": round(t / US, 3), "in_us": sh["in_us"], "dur_us": sh["dur_us"],
                         "start_us": t, "score": sh["score"], "mute": "1" if sh.get("mute") else ""})
            report["srcs"].append({"item": sh["item"], "vis": sh["vis"], "clip_id": c.clip_id})
            t += sh["dur_us"]
    track = {"audio": [dict(a, file=plan["files"][a["fid"]]) for a in tl["audio"]],
             "subs": [], "speech": [], "live": [], "bgm": [], "total_us": tl["total_us"]}
    pips = []
    for s in sl:                  # 同框：第二段画面从 at 起，陪这一项放完；素材不够长就报错（不慢放、不定格）
        it = items[s["item"]]
        pip = it.get("pip")
        if not pip:
            continue
        c, d = clips[pip["clip_id"]], s["end_us"] - s["start_us"]
        src = _us(pip.get("at", 0))
        if src + d > c.dur:
            raise ValueError(f"{it['id']}：同框的素材 {c.clip_id} 从 {pip.get('at', 0):g}s 起只剩 {(c.dur - src) / US:.1f}s，"
                             f"这一项要 {d / US:.1f}s：把 at 提前、换一段更长的素材，或把这一项拆短")
        pips.append({"item": it["id"], "start_us": s["start_us"], "dur_us": d, "src_us": src,
                     **{k: v for k, v in pip.items() if k != "at"}})
    if pips:
        track["pip"] = pips
    caps = []
    for s in sl:                  # 说明文字：从项首 + at 起，默认显示到项尾、最多 CAPTION_MAX 秒；用卡点之后的最终时间
        it = items[s["item"]]
        cap = caption_of(it)
        if not cap:
            continue
        t0 = s["start_us"] + _us(cap["at"])
        left = s["end_us"] - t0
        if left < US:
            raise ValueError(f"{it['id']}：说明文字从第 {cap['at']:g}s 起，这一项只剩 {max(left, 0) / US:.1f}s；把 at 提前或删掉")
        d = min(left, _us(cap["dur"]) if cap.get("dur") else _us(CAPTION_MAX))
        caps.append({"item": it["id"], "start_us": t0, "dur_us": d, "text": cap["text"].strip()})
    if caps:
        track["captions"] = caps
    if plan.get("voice") is not None:
        track["voice"] = plan["voice"]
    if opening is not None:
        track["opening"] = {"clip_id": opening.clip_id, "dur_us": origin}
    if plan.get("bgm"):
        track["bgm_spans"] = bgm_spans
    for s in sl:
        it, m = items[s["item"]], marks[s["item"]]
        if s["kind"] == "visual":
            pass                      # 没有人声，也没有字幕
        elif s["live"] and it.get("ambient"):
            pass                      # 环境声：不算人声（BGM 不压低、不测人声响度、不配字幕），build 给它固定的环境声音量
        elif s["live"]:
            src0 = round(it["start"] * US) - (m["start_us"] - s["start_us"])
            track["live"].append({"start_us": s["start_us"], "dur_us": s["end_us"] - s["start_us"],
                                  "clip_id": it["clip_id"], "src_us": src0})
            for l in speech.get(it["clip_id"], []):
                a, b = max(round(l["start"] * US), src0), min(round(l["end"] * US), src0 + s["end_us"] - s["start_us"])
                if b > a:
                    track["speech"].append([s["start_us"] + a - src0, b - a])
        else:
            dur = m["close_us"] - m["mouth_us"]
            track["speech"].append([m["mouth_us"], dur])
            track["subs"] += [{"start_us": a, "dur_us": d, "text": x} for a, d, x in split_sub(it["text"], m["mouth_us"], dur)]
        mode = it.get("bgm")
        if mode == "up" and s["live"] and any(a + d > s["start_us"] and a < s["end_us"] for a, d in track["speech"]):
            report["warns"].append(f"{it['id']}：原声段里有人说话，标 bgm: up 会把人声盖住，已忽略")
            mode = None
        if mode == "drop" or (mode == "up" and s["kind"] != "line"):
            track["bgm"].append({"start_us": s["start_us"], "dur_us": s["end_us"] - s["start_us"], "mode": mode})
    return rows, track, report


class _Penalties:
    def __init__(self, clips, speech):
        self.ps = [_Penalty(c, speech.get(c.clip_id)) for c in clips]

    def __enter__(self):
        for p in self.ps:
            p.__enter__()

    def __exit__(self, *exc):
        for p in self.ps:
            p.__exit__()


# ---------- CLI ----------

def _load(path, default=None):
    return load_json(path, default=default)


def note_at(notes, cid, t_s):
    """scene_notes.json 里素材 cid 在 t_s 秒处的画面描述。"""
    for n in notes.get(cid, []):
        if n.get("start", 0) <= t_s <= n.get("end", 0):
            return n.get("description", "")
    return ""


def _print_report(plan, rows, track, report, notes, fx_notes=None):
    items = {it["id"]: it for it in plan["items"]}
    n_vis = sum(e.get("kind") == "visual" for e in report["items"])
    print(f"成片 {fmt(track['total_us'])}，{len(rows)} 个镜头，旁白 {len(track['audio'])} 段，原声段 {len(track['live'])} 个"
          + (f"，纯画面段 {n_vis} 个" if n_vis else ""))
    if track.get("opening"):
        print(f"  {fmt(0)}–{fmt(track['opening']['dur_us'])} 快切开场 {track['opening']['clip_id']}（自带音乐，BGM 从它结束后起）")
    for e in report["items"]:
        tag = "原声" if e["live"] else "画面" if e.get("kind") == "visual" else "旁白"
        if e.get("kind") == "visual":
            it = items[e["item"]]
            how = "自动挑" if it.get("pool") else "点名"
            want = f"，要 {it['dur']:g}s" if it.get("dur") is not None else ""
            e = dict(e, text=f"{how}，实际 {(e['end_us'] - e['start_us']) / US:.1f}s{want}")
        print(f"  {fmt(e['start_us'])}–{fmt(e['end_us'])} {e['item']} {tag}「{e['text'][:24]}」")
        if not e["live"] and not e["shots"]:
            print("      （延续上一镜头）")
        for cid, a, d, flags in e["shots"]:
            tag = ("（重复用）" if flags.get("reuse") else "") + ("（消音）" if flags.get("mute") else "")
            print(f"      {cid}@{a / US:.1f}s +{d / US:.1f}s{tag}  {note_at(notes, cid, (a + d / 2) / US)[:30]}")
        for x in (fx_notes or {}).get(e["item"], []):
            print(f"      ⤷ {x}")
        for c in track.get("captions", []):
            if c["item"] == e["item"]:
                print(f"      ⤷ 文字「{c['text']}」{fmt(c['start_us'])} 起 {c['dur_us'] / US:.1f}s")
    for iid, why in report["skipped"]:
        print(f"  跳过 {iid}「{items[iid].get('text', '')[:20]}」：{why}")
    for iid, cid, why in report.get("dropped", []):
        print(f"  没用上 {cid}（{iid}）：{why}  {note_at(notes, cid, 0)[:30]}")
    for b in report.get("bgm", []):
        print(f"  BGM {fmt(b['start_us'])}–{fmt(b['end_us'])} {os.path.basename(b['path'])}（从歌内 {b['src_us'] / US:.1f}s 进）")
    if report.get("bgm"):
        for title, t, st in report.get("chapter_marks", []):
            if st:
                print(f"    {fmt(t)} 进入「{title}」时，{st[0]} 放到 {st[1] / US:.1f}s")
    for iid, cid in report["fallback"]:
        print(f"  ⚠ {iid} 没配到你指定的画面，用了 {cid}")
    if report["unpaired"]:
        print(f"  ⚠ 没配画面、延续上一个镜头的句子：{'、'.join(report['unpaired'])}")
    for w in report["warns"]:
        print(f"  ⚠ {w}")
    vip = fx.vip_list(track["fx"]) if track.get("fx") else []
    if vip:
        print(f"  会员：{'、'.join(vip)}")


def _needs_narration(plan_path):
    """这份编排要不要旁白转写：还没有编排、读不了、或里面有旁白句时要。"""
    try:
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
        return any(it.get("type") == "line" for it in plan["items"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


def effective_plan(plan):
    """排片用的编排：去掉用户不要的效果（值是 null）和还没确认的效果（confirmed: false），效果对象里的 confirmed 不往下传。
    返回 (新 plan, 没生效的效果说明)。不改入参。"""
    notes = []

    def keep(o, where):
        if o is None:
            return None
        if isinstance(o, dict) and o.get("confirmed") is False:
            notes.append(f"{where} {o.get('type', '')} 还没确认，这次不加")
            return None
        return {k: v for k, v in o.items() if k != "confirmed"} if isinstance(o, dict) else o
    out = {k: v for k, v in plan.items() if k not in ("intro", "outro")}
    for k in ("intro", "outro"):
        if k in plan and (o := keep(plan[k], fx.LABEL[k])) is not None:
            out[k] = o
    items = []
    for it in plan.get("items", []):
        if not isinstance(it, dict):
            items.append(it)
            continue
        it = dict(it)
        for k in ("transition", "effect"):
            if k in it:
                o = keep(it.pop(k), f"{it.get('id')}：{fx.LABEL[k]}")
                if o is not None:
                    it[k] = o
        if isinstance(it.get("visuals"), list):
            vs = []
            for v in it["visuals"]:
                if isinstance(v, dict) and "filter" in v:
                    v = dict(v)
                    o = keep(v.pop("filter"), f"{it.get('id')}：滤镜")
                    if o is not None:
                        v["filter"] = o
                vs.append(v)
            it["visuals"] = vs
        items.append(it)
    out["items"] = items
    return out, notes


def trial_summary(rows, track, report):
    """试排结果，给 sync.py 写进「剪辑确认.md」的只读行：每项实际多长、自动挑中了哪些镜头、哪些素材没用上。"""
    items = {}
    for e in report["items"]:
        x = {"dur_s": round((e["end_us"] - e["start_us"]) / US, 3)}
        if e.get("kind") == "visual":
            x["picked"] = [{"clip_id": cid, "at": round(a / US, 2), "dur": round(d / US, 2)} for cid, a, d, _ in e["shots"]]
        items[e["item"]] = x
    return {"total_s": round(track["total_us"] / US, 3), "shots": len(rows), "items": items,
            "dropped": [{"item": i, "clip_id": c, "reason": w} for i, c, w in report.get("dropped", [])]}


def find_opening(work, plan, clips):
    """编排选了快切开场时，找到 opening.py --register 登记的那段素材（orientation.json 里标着 opening）。
    没选返回 None；选了但找不到抛 ValueError。opening 里写了 clip 就用它。"""
    op = plan.get("opening") or {}
    if op.get("style", "none") == "none":
        return None
    cid = op.get("clip")
    if cid is None:
        orient = load_json(os.path.join(work, "orientation.json"), default={}, kind=dict).get("clips", {})
        marked = [c for c, d in orient.items() if isinstance(d, dict) and d.get("opening")]
        cid = marked[-1] if marked else None
    if cid is None or cid not in clips:
        raise ValueError("opening 选了 fastcut，但还没有登记好的快切开场：先按 references/opening.md 跑 "
                         "opening.py --work W --res 2160 --register（不想要开场就把 style 改成 none）")
    return clips[cid]


def load_songs(work, plan):
    """编排里要卡点的歌 → {路径: {beats: [微秒], dur: 微秒}}，读自 beatsync.py --analyze 写的 bgm_analysis.json。
    歌曲文件不存在、或要卡点的歌还没分析过，抛 ValueError。"""
    songs = {}
    known = {s["path"]: s for s in load_json(os.path.join(work, "bgm_analysis.json"), default=[], kind=list)
             if isinstance(s, dict) and s.get("beats_s")}
    for b in plan.get("bgm") or []:
        path = os.path.expanduser(b["path"])
        if not os.path.exists(path):
            raise ValueError(f"找不到 BGM 文件 {b['path']}")
        if not b.get("beatsync"):
            continue
        s = known.get(b["path"]) or known.get(path)
        if s is None:
            need = " ".join(f"--song '{x['path']}'" for x in plan["bgm"] if x.get("beatsync"))
            raise ValueError(f"{os.path.basename(path)} 要卡点，但还没分析过拍点：先跑 "
                             f"beatsync.py --work {work} {need} --analyze")
        songs[b["path"]] = {"beats": [_us(x) for x in s["beats_s"]], "dur": _us(s["dur_s"])}
    return songs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--draft", action="store_true", help="由 narration_speech.json 生成 narration_plan.json 初稿")
    ap.add_argument("--script", help="旁白稿 [{id, text}]（--draft 时用来对齐、挑重录）")
    ap.add_argument("--force", action="store_true", help="--draft 时覆盖已有的 narration_plan.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-unconfirmed", action="store_true", help="还有没确认的项也照样落地（默认会停下来）")
    ap.add_argument("--seed", type=int, default=7, help="自动挑镜头的纯画面段：换个数能换一版镜头时长")
    ap.add_argument("--min-score", type=float, default=MIN_KEEP_SCORE,
                    help="自动挑镜头的纯画面段：没写 dur 时，低于此分的素材整段不要")
    for f in fields(Opts):
        if f.name not in ("edge_max", "fade"):
            ap.add_argument("--" + f.name.replace("_", "-"), type=float, default=f.default)
    args = ap.parse_args(argv)
    W = args.work
    plan_path = os.path.join(W, "narration_plan.json")
    speech_vo = _load(os.path.join(W, "narration_speech.json"))
    if speech_vo is None and not args.draft and not os.path.exists(plan_path):
        print(f"{plan_path} 不存在：先写编排（格式见 references/narration.md）；自己录旁白的片子先跑 "
              "transcribe.py --narration 和 narrate.py --draft", file=sys.stderr)
        return 1
    if speech_vo is None and (args.draft or _needs_narration(plan_path)):
        print(f"{W}/narration_speech.json 不存在：先跑 transcribe.py --narration", file=sys.stderr)
        return 1
    speech_vo = speech_vo or {}        # 只用原声 / 不配人声的片子没有旁白文件
    if args.draft and os.path.exists(plan_path) and not args.force and not args.script:
        old = load_json(plan_path, kind=dict)
        if any(it.get("type") == "line" and not it.get("file") and not it.get("skip") for it in old.get("items", [])):
            merged, missing = merge_draft(old, speech_vo)     # 旁白稿已经在编排里：把录音对上去
            with open(plan_path, "w", encoding="utf-8") as f:
                json.dump(merged, f, ensure_ascii=False, indent=1)
            n = sum(1 for it in merged["items"] if it.get("type") == "line" and it.get("file") and not it.get("skip"))
            print(f"录音对上了：已录 {n} 句" + (f"，还没录到 {len(missing)} 句：{'、'.join(missing)}" if missing else "，全部录到") + f" → {plan_path}")
            return 0
    if args.draft:
        if os.path.exists(plan_path) and not args.force:
            print(f"{plan_path} 已存在；要重新生成加 --force", file=sys.stderr)
            return 1
        draft = draft_plan(speech_vo, _load(args.script) if args.script else None)
        with open(plan_path, "w", encoding="utf-8") as f:
            json.dump(draft, f, ensure_ascii=False, indent=1)
        skipped = sum(bool(i.get("skip")) for i in draft["items"])
        print(f"初稿 {len(draft['items'])} 句，其中 {skipped} 句默认跳过 → {plan_path}")
        return 0
    plan = _load(plan_path)
    if plan is None:
        print(f"{plan_path} 不存在：先跑 --draft", file=sys.stderr)
        return 1
    clips, _ = load_clips(W)
    if not isinstance(plan, dict):
        print(f"{plan_path} 的最外层应该是对象 {{…}}", file=sys.stderr)
        return 1
    file_durs = {fid: speech_vo["durations"][fid] for fid, p in (plan.get("files") or {}).items()
                 if os.path.exists(p) and fid in speech_vo.get("durations", {})}
    catalog = None
    if fx.has_fx(plan):    # 只读一次，校验和计算共用；读坏了交给 validate 报错
        try:
            catalog = fx.load_catalog()
        except ValueError:
            pass
    plan, fx_skipped = effective_plan(plan)
    errs, warns = validate(plan, {cid: c.dur / US for cid, c in clips.items()}, file_durs, catalog)
    warns += fx_skipped
    if errs:
        print("narration_plan.json 有问题：\n  " + "\n  ".join(errs), file=sys.stderr)
        return 1
    if voice_of(plan) == "tts":
        print(tts_message(), file=sys.stderr)
        return 2
    opts = Opts(**{f.name: getattr(args, f.name) for f in fields(Opts) if hasattr(args, f.name)})
    speech = _load(os.path.join(W, "speech.json"), {})
    try:
        opening = find_opening(W, plan, clips)
        songs = load_songs(W, plan)
        rows, track, report = layout(plan, clips, speech, speech_vo.get("silences", {}), file_durs, opts,
                                     opening, songs, args.seed, args.min_score)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    report["warns"] = warns + report["warns"]
    fx_notes = {}
    if fx.has_fx(plan):    # 校验通过说明目录能读；第一次没读成、校验时才读成的，这里补读
        catalog = catalog or fx.load_catalog()
        fxd, fx_warns, fx_notes = fx.compute_fx(plan, rows, report["srcs"], report["slots"], catalog)
        report["warns"] += fx_warns
        if fxd is not None:
            track["fx"] = fxd
    notes = _load(os.path.join(W, "scene_notes.json"), {}) or {}
    _print_report(plan, rows, track, report, notes, fx_notes)
    with open(os.path.join(W, "narration_trial.json"), "w", encoding="utf-8") as f:     # 给 sync.py 的只读结果
        json.dump(trial_summary(rows, track, report), f, ensure_ascii=False, indent=1)
    todo = [it["id"] for it in plan["items"] if not it.get("skip") and it.get("confirmed") is False]
    if args.dry_run:
        if todo:
            print(f"  待确认 {len(todo)} 项：{'、'.join(todo[:12])}{'…' if len(todo) > 12 else ''}")
        print("（dry-run：只写了试排结果 narration_trial.json，跑 sync.py 更新剪辑确认.md）")
        return 0
    if todo and not args.allow_unconfirmed:
        print(f"还有 {len(todo)} 项没确认：{'、'.join(todo[:20])}{'…' if len(todo) > 20 else ''}。"
              "请用户在 剪辑确认.md 里勾上再跑 sync.py；确实要先出一版就加 --allow-unconfirmed", file=sys.stderr)
        return 1
    out = write_shots(W, rows)
    with open(os.path.join(W, "narration_track.json"), "w", encoding="utf-8") as f:
        json.dump(track, f, ensure_ascii=False, indent=1)
    print(f"→ {out}\n→ {os.path.join(W, 'narration_track.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
