# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""HDR 素材转 SDR 副本：剪映打开含 HDR 素材（iPhone 默认拍的 10-bit HLG）的草稿会一直卡在加载，build 的自检查不出来

用法:
  uv run --script sdr.py --work W            # 找出 inventory 里的 HDR 素材，转成 SDR 副本放在 W/derived/sdr/，写 W/sdr.json
  uv run --script sdr.py --work W --check    # 只列出哪些是 HDR、有没有现成的副本，不转
  uv run --script sdr.py --work W --all      # 不管成片用没用到，HDR 素材全部转

  · 转码慢（4K 素材约是素材时长的 4 倍）：W 里已经有 shots.csv 时默认只转成片用到的那几段，所以放在 narrate.py 之后、build.py 之前跑

  · 认 HDR：ffprobe 的 color_transfer 是 arib-std-b67（HLG）或 smpte2084（PQ）。inventory.csv 有 hdr 列就用它
    （probe.py 盘点时写的），没有（旧的盘点）就现查一遍
  · 副本：H.264 8-bit、bt709，色调映射 hable；分辨率、帧率、时长、音轨不变。已有副本且比原片新就跳过
  · build.py 会自动用副本代替原片（inventory 不改，编号不变）；封面、抽帧仍读原片（它们自己会压到 SDR）
  · 有 HDR 素材而没有副本时 build.py 拒绝生成草稿
"""
import argparse
import json
import os
import subprocess
import sys

from common import have, hdr_kind, load_json, read_csv

# 2026-12-07 标毅线实测可用的转法（转完的副本在剪映 11.9 里能正常打开）
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
DUR_TOL = 0.2             # 副本和原片时长差超过这么多秒就算转坏了


def probe_transfer(path):
    """这段素材的 HDR 类型："hlg" / "pq" / ""（普通素材，或查不出来）。"""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return hdr_kind(r.stdout.strip().split(",")[0].split("\n")[0])


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def find_hdr(rows, probe=probe_transfer):
    """inventory 行 → [(行, "hlg" / "pq")]。有 hdr 列用它；没有这一列（旧盘点）就逐个现查。"""
    out = []
    for r in rows:
        kind = r["hdr"] if "hdr" in r else (probe(r["path"]) if os.path.exists(r["path"]) else "")
        if kind:
            out.append((r, kind))
    return out


def copy_path(work, row):
    stem = os.path.splitext(row["name"])[0]
    return os.path.join(os.path.abspath(work), "derived", "sdr", f"{row['clip_id']}_{stem}_sdr.mp4")


def up_to_date(src, dst):
    return os.path.exists(dst) and os.path.getsize(dst) > 0 and os.path.getmtime(dst) >= os.path.getmtime(src)


def command(src, dst, has_audio=True):
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-map", "0:v:0"]
    if has_audio:
        cmd += ["-map", "0:a:0"]
    cmd += ["-vf", TONEMAP, "-c:v", "libx264", "-crf", "16", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-colorspace", "bt709"]
    if has_audio:
        cmd += ["-c:a", "aac"]
    return cmd + ["-map_metadata", "0", "-movflags", "+faststart", dst]


def convert(row, dst, run=subprocess.run, dur=duration):
    """转一段。成功返回 None，失败返回原因。先写到临时文件，转完、时长对得上再改名，中途失败不会留下半截副本。"""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part.mp4"
    r = run(command(row["path"], tmp, str(row.get("has_audio")) == "True"), capture_output=True, text=True)
    if r.returncode != 0:
        if os.path.exists(tmp):
            os.remove(tmp)
        why = next((l for l in reversed((r.stderr or "").splitlines()) if l.strip()), f"ffmpeg 退出码 {r.returncode}")
        return why.strip()
    got, want = dur(tmp), float(row["duration_s"])
    if got is None or abs(got - want) > DUR_TOL:
        os.remove(tmp)
        return f"副本时长 {got}s 和原片 {want}s 对不上"
    os.replace(tmp, dst)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true", help="只列出 HDR 素材和副本的情况，不转")
    ap.add_argument("--all", action="store_true", help="HDR 素材全部转（默认：有 shots.csv 时只转成片用到的）")
    args = ap.parse_args(argv)
    W = args.work
    inv = os.path.join(W, "inventory.csv")
    if not os.path.exists(inv):
        print(f"{inv} 不存在：先跑 probe.py", file=sys.stderr)
        return 1
    if not have("ffprobe") or not have("ffmpeg"):
        print("需要 ffmpeg / ffprobe（brew install ffmpeg）", file=sys.stderr)
        return 1
    hdr = find_hdr(read_csv(inv))
    path = os.path.join(W, "sdr.json")
    state = load_json(path, default={}, kind=dict)
    clips = dict(state.get("clips", {}))
    if not hdr:
        print("没有 HDR 素材，不用转。")
        return 0
    shots = os.path.join(W, "shots.csv")
    if os.path.exists(shots) and not args.all:
        used = {r["source"] for r in read_csv(shots)}
        track = load_json(os.path.join(W, "narration_track.json"), default={}, kind=dict)
        pip_ids = {p["clip_id"] for p in track.get("pip", [])}          # 同框的第二段也会进草稿
        used |= {r["path"] for r, _ in hdr if r["clip_id"] in pip_ids}
        skipped = [r["clip_id"] for r, _ in hdr if r["path"] not in used]
        hdr = [(r, k) for r, k in hdr if r["path"] in used]
        if skipped:
            print(f"成片没用到的 HDR 素材 {len(skipped)} 段先不转（{'、'.join(skipped[:10])}{'…' if len(skipped) > 10 else ''}）；要全转加 --all")
        if not hdr:
            print("成片用到的素材里没有 HDR，不用转。")
            return 0
    print(f"HDR 素材 {len(hdr)} 段（剪映打开含它们的草稿会卡住，要用 SDR 副本）：")
    failed = 0
    for row, kind in hdr:
        dst = copy_path(W, row)
        if up_to_date(row["path"], dst):
            print(f"  {row['clip_id']} {row['name']}（{kind.upper()}）：已有副本")
        elif args.check:
            print(f"  {row['clip_id']} {row['name']}（{kind.upper()}）：还没有副本")
            continue
        else:
            print(f"  {row['clip_id']} {row['name']}（{kind.upper()}，{float(row['duration_s']):.1f}s）：转码中…", flush=True)
            why = convert(row, dst)
            if why:
                failed += 1
                print(f"    ✗ 没转成：{why}")
                if "zscale" in why or "No such filter" in why:
                    print("      这个 ffmpeg 没有 zscale 滤镜（libzimg）：brew install ffmpeg 装完整版")
                continue
        clips[row["clip_id"]] = {"src": row["path"], "sdr": dst, "hdr": kind}
    if args.check:
        return 0
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"clips": clips}, f, ensure_ascii=False, indent=1)
    print(f"→ {path}（build.py 会自动用副本代替原片；副本在 {os.path.join(W, 'derived', 'sdr')}，生成草稿后不要删）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
