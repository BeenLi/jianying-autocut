# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""第 4 步 故事脚本 → story_plan.json（第 5 步唯一认的格式）

用法:
  uv run --script story.py --work W --check               # 校验 Claude 写的 story_plan.json 并打印
  uv run --script story.py --work W --default --chapters 5  # 没写故事：按拍摄时间间隔切章（兜底）
"""
import argparse
import json
import os
import sys
from datetime import datetime

from common import load_json, read_csv
from plan import RHYTHMS

EDGE_S = 0.5


def _ts(row):
    try:
        return datetime.fromisoformat(row["shot_time"].replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def default_chapters(inv_rows, n):
    """按拍摄时间间隔最大的 n-1 处断开，得到 n 章。"""
    rows = sorted(inv_rows, key=lambda r: (r["shot_time"], r["clip_id"]))
    n = max(1, min(n, len(rows)))
    gaps = sorted(range(1, len(rows)), key=lambda i: _ts(rows[i]) - _ts(rows[i - 1]), reverse=True)[: n - 1]
    bounds = [0] + sorted(gaps) + [len(rows)]
    out = []
    for i, (a, b) in enumerate(zip(bounds, bounds[1:]), 1):
        cs = rows[a:b]
        out.append({"id": f"ch{i}", "title": f"第{i}章 {cs[0]['shot_time'][5:16].replace('T', ' ')}",
                    "function": "setup", "clip_ids": [r["clip_id"] for r in cs], "pool": "own", "pins": []})
    return out


def usable_seconds(work):
    """每段素材的可用秒数：去掉首尾各 0.5s，再按坏帧比例打折（与第 5 步的估算一致）。"""
    inv = read_csv(os.path.join(work, "inventory.csv"))
    bad = {}
    fp = os.path.join(work, "frames.csv")
    if os.path.exists(fp):
        for f in read_csv(fp):
            bad.setdefault(f["clip_id"], []).append(int(f["bad"]))
    out = {}
    for r in inv:
        b = bad.get(r["clip_id"], [])
        ratio = sum(b) / len(b) if b else 0.0
        out[r["clip_id"]] = max(0.0, float(r["duration_s"]) - 2 * EDGE_S) * (1 - ratio)
    return inv, out


def validate(plan, inv_ids):
    errs = []
    homes = {}      # 素材 → 放进了哪些 pool=own 的章节
    for ch in plan.get("chapters", []):
        for c in ch.get("clip_ids", []):
            if c not in inv_ids:
                errs.append(f"章节 {ch.get('id')} 引用了不存在的素材 {c}")
            if ch.get("pool") != "all":
                homes.setdefault(c, []).append(ch)
    # 一段素材可以进多章（match.py 会这样生成），但每章都得 pin 住它，否则章节间会抢同一段素材
    for c, chs in homes.items():
        if len(chs) > 1 and any(c not in {p.get("clip_id") for p in ch.get("pins", [])} for ch in chs):
            errs.append(f"素材 {c} 出现在多个章节，每一章都要给它 pin")
    for ch in plan.get("chapters", []):
        for p in ch.get("pins", []):
            if p.get("clip_id") not in inv_ids:
                errs.append(f"章节 {ch.get('id')} 的 pin 引用了不存在的素材 {p.get('clip_id')}")
        if ch.get("intercut"):
            errs.append(f"章节 {ch.get('id')} 写了 intercut：平行蒙太奇（两条线交替剪）已经去掉了，把这个字段删掉；"
                        "想交替剪，就在 narration_plan.json 里按想要的顺序把画面一项一项写出来")
        if ch.get("rhythm") and ch["rhythm"] not in RHYTHMS:
            errs.append(f"章节 {ch.get('id')} 的 rhythm 只能是 {'/'.join(RHYTHMS)}")
        if ch.get("share") is not None and not 0 < float(ch["share"]) < 1:
            errs.append(f"章节 {ch.get('id')} 的 share 必须在 0~1 之间")
    if sum(float(ch.get("share") or 0) for ch in plan.get("chapters", [])) > 1:
        errs.append("各章 share 之和超过 1")
    return errs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--default", action="store_true")
    mode.add_argument("--check", action="store_true")
    ap.add_argument("--chapters", type=int, default=5)
    args = ap.parse_args()

    inv, usable = usable_seconds(args.work)
    out_path = os.path.join(args.work, "story_plan.json")
    if args.default:
        plan = {"theme": "", "director_intent": "", "chapters": default_chapters(inv, args.chapters)}
    else:
        plan = load_json(out_path, kind=dict)

    errs = validate(plan, {r["clip_id"] for r in inv})
    if errs:
        sys.exit("story_plan 有问题：\n  " + "\n  ".join(errs))
    if not args.check:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(plan, f, ensure_ascii=False, indent=1)

    if plan.get("theme"):
        print(f"本期主题：{plan['theme']}")
    else:
        print("⚠ 没写本期主题（theme）：每期 vlog 定一个主题，取舍素材和起标题都靠它")
    if plan.get("director_intent"):
        print(f"导演意图：{plan['director_intent']}")
    print(f"{'章节':<16} {'功能':<10} {'素材':>4} {'可用':>7}  pins")
    for ch in plan["chapters"]:
        s = sum(usable.get(c, 0) for c in ch["clip_ids"])
        print(f"{ch['title'][:16]:<16} {ch.get('function', ''):<10} {len(ch['clip_ids']):>4} {s:>6.0f}s  "
              f"{len(ch.get('pins', []))}" + (f"  share={ch['share']}" if ch.get("share") else ""))
    print(f"→ {out_path}")


if __name__ == "__main__":
    main()
