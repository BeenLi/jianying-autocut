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
brief = [{"clip": c, "text": notes[c][0]["description"]} for c in ["c012", "c017", "c055", "c063", "c029", "c095"]]
speech = ["每次感觉都要在这个长安服务区醒一下", "然后让大家下来上个厕所啊什么的", "我本来是来标毅拉练的", "结果发现在这儿遛弯，全是人"]

plan = json.loads((W / "narration_plan.json").read_text(encoding="utf-8"))
chapters = [c["title"] for c in plan["chapters"]]
items = [{"id": it["id"], "type": "旁白" if it["type"] == "line" else "原声", "text": it.get("text", ""),
          "clips": [v["clip_id"] for v in it.get("visuals", [])]}
         for it in plan["items"] if it["id"] in ("L02", "L03", "L52", "L53", "L07") and it.get("text")]

ana = {a["path"]: a for a in json.loads((W / "bgm_analysis.json").read_text(encoding="utf-8"))}
bgm = []
for f in sorted((W / "bgm").glob("*.mp3")):
    a = next((v for k, v in ana.items() if pathlib.Path(k).stem.split(" - ")[-1].split(" (")[0] in f.stem), None)
    bgm.append({"name": re.sub(r"^\d+_", "", f.stem).replace("_", " · "), "peaks": peaks(f),
                "tempo": a and round(a["tempo"]), "dur": a and a["dur_s"], "sections": a and a["sections"]})

voice = [{"name": f.stem, "peaks": peaks(f, 120)} for f in sorted((M / "旁白").glob("*.m4a"))]

out = {"sections": sections, "brief": brief, "speech": speech, "chapters": chapters, "plan": items, "bgm": bgm, "voice": voice}
(HERE / "src" / "generated").mkdir(exist_ok=True)
(HERE / "src" / "generated" / "data.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{n} 句旁白，{len(bgm)} 首 BGM，{len(voice)} 段录音 → src/generated/data.json")
