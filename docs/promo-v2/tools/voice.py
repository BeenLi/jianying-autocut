"""把你录的旁白切成一句一个文件，响度统一，写出每句的时长。全在本机做。

用法: python3 tools/voice.py <录音文件夹>
输出: public/voice/Lxx.wav（不进仓库）、src/generated/voice.json（每句秒数）
切点来自本机 Whisper 的逐字时间戳，按句子之间的停顿切，前后留一点气口。
"""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
SRC = pathlib.Path(sys.argv[1])
OUT = HERE / "public" / "voice"
OUT.mkdir(parents=True, exist_ok=True)

# 句号: (文件, 起, 止)
SEGS = {
    "L01": ("0 开场.m4a", 0.6, 10.2),
    "L02": ("1 拍摄前.m4a", 0.0, 5.9),
    "L03": ("1.1 拍摄前.m4a", 1.4, 12.2),
    "L04": ("2.1 拍摄.m4a", 0.0, 3.4),
    "L05": ("2.1 拍摄 2.m4a", 2.05, 12.9),
    "L06": ("3 定调.m4a", 0.0, 11.4),
    "L07": ("3 定调.m4a", 11.85, 20.1),
    "L08": ("4 agent看懂素材.m4a", 0.3, 7.55),
    "L09": ("5 agent写故事选BGM.m4a", 0.7, 7.98),
    "L10": ("5 agent写故事选BGM.m4a", 8.0, 13.7),
    "L11": ("6 录旁白.m4a", 2.45, 7.6),
    "L12": ("7 试排.m4a", 1.65, 9.4),
    "L13": ("8 打磨.m4a", 2.2, 11.2),
    "L14": ("8 打磨.m4a", 11.22, 17.85),
    "L15": ("9 封面发布.m4a", 0.45, 7.4),
    "L16": ("10 总结.m4a", 1.55, 7.8),
    "L17": ("10 总结.m4a", 7.85, 13.79),
    "L18": ("10 总结.m4a", 13.8, 23.4),
    "L19": ("11 片尾.m4a", 1.7, 8.45),
}

durs = {}
for lid, (name, a, b) in SEGS.items():
    dst = OUT / f"{lid}.wav"
    d = b - a
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a), "-t", str(d), "-i", str(SRC / name),
                    "-af", f"loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:d=0.03,afade=t=out:st={d - 0.06:.3f}:d=0.06",
                    "-ar", "48000", "-ac", "1", str(dst)], check=True)
    durs[lid] = round(d, 3)
(HERE / "src" / "generated" / "voice.json").write_text(json.dumps(durs, indent=1), encoding="utf-8")
print(f"{len(durs)} 句，共 {sum(durs.values()):.1f} 秒 → public/voice/")
