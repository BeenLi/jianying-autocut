"""从这一期的 _autocut/ 和旁白稿里取宣传片要显示的数据，写到 src/generated/data.json。全在本机做。

用法: python3 tools/prepare_data.py <素材目录>
"""
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent.parent
M = pathlib.Path(sys.argv[1])
W = M / "_autocut"


def peaks(path, n=160):
    """音频的响度包络（只取数据画波形，不放声音）"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "2000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    import array
    a = array.array("h", raw)
    step = max(1, len(a) // n)
    out = [max(abs(x) for x in a[i:i + step]) / 32768 for i in range(0, step * n, step) if a[i:i + step]]
    m = max(out) or 1
    return [round(x / m, 3) for x in out]


# 旁白稿：复用 make_narration.py 的句子和估算时长
spec = importlib.util.spec_from_file_location("nar", HERE / "make_narration.py")
src = (HERE / "make_narration.py").read_text(encoding="utf-8")
ns: dict = {}
exec(src.split("def est")[0], ns)  # 只取 S
exec("import re\ndef est" + src.split("def est")[1].split("out=")[0], ns)
sections = []
n = 0
for title, note, lines in ns["S"]:
    items = []
    for l in lines:
        if l.startswith("__PAUSE__"):
            items.append({"pause": 4.0, "note": l[9:]})
        else:
            n += 1
            items.append({"id": f"L{n:02d}", "text": l, "sec": round(ns["est"](l), 2)})
    sections.append({"title": title, "items": items})

notes = json.loads((W / "scene_notes.json").read_text(encoding="utf-8"))
# 看懂素材：挑不露脸的 12 段，缩略图不打码（public/footage/brief/，人工看过）
SHEET = ["c009", "c011", "c012", "c013", "c014", "c017", "c020", "c055", "c071", "c076", "c084", "c100"]
brief = [{"clip": c, "text": notes[c][0]["description"].split("（")[0]} for c in SHEET]
# Whisper 原样输出（带错字），记下是哪一段、第几秒
sp = json.loads((W / "speech.json").read_text(encoding="utf-8"))
def seg(c, i=0):
    v = sp[c]; v = v.get("segments", v) if isinstance(v, dict) else v
    return {"clip": c, "at": v[i]["start"], "text": v[i]["text"].rstrip("，, ")}
speech = [seg("c009"), seg("c013"), seg("c014"), seg("c071")]

plan = json.loads((W / "narration_plan.json").read_text(encoding="utf-8"))
chapters = [c["title"] for c in plan["chapters"]]
# 剪辑确认.md 里「2 出发」这一章，按文件里的顺序
items = [{"id": it["id"], "type": "旁白" if it["type"] == "line" else "原声", "text": it.get("text") or it.get("reason", ""),
          "clips": [v["clip_id"] for v in it.get("visuals", [])] or ([it["clip_id"]] if it.get("clip_id") else [])}
         for it in plan["items"] if it.get("chapter") == "ch2"]

ana = {a["path"]: a for a in json.loads((W / "bgm_analysis.json").read_text(encoding="utf-8"))}
bgm = []
for f in sorted((W / "bgm").glob("*.mp3")):
    a = next((v for k, v in ana.items() if pathlib.Path(k).stem.split(" - ")[-1].split(" (")[0] in f.stem), None)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                               capture_output=True, text=True, check=True).stdout)
    bgm.append({"name": re.sub(r"^\d+_", "", f.stem).replace("_", " · "), "peaks": peaks(f), "len": round(dur, 2),
                "tempo": a and round(a["tempo"]), "dur": a and a["dur_s"], "sections": a and a["sections"]})

voice = [{"name": f.stem, "peaks": peaks(f, 120)} for f in sorted((M / "旁白").glob("*.m4a"))]

# 成片里每章大概从第几秒开始（8:26 的成片），BGM 首尾相接铺满
chapter_starts = [0, 42, 75, 150, 190, 232, 300, 364.5, 426, 506]
out = {"chapter_starts": chapter_starts, "sections": sections, "brief": brief, "speech": speech, "chapters": chapters, "plan": items, "bgm": bgm, "voice": voice}
(HERE / "src" / "generated").mkdir(exist_ok=True)
(HERE / "src" / "generated" / "data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{n} 句旁白，{len(bgm)} 首 BGM，{len(voice)} 段录音 → src/generated/data.json")
