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
import os
import re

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
