"""HDR 素材转 SDR 副本：认 HDR、只转该转的、失败不留半截文件；build.py 用副本代替原片，没有副本就拒绝。"""
import json
import os
import sys
import types

import pytest

import sdr
from common import hdr_kind, write_csv

INV = ["clip_id", "path", "name", "folder", "duration_s", "width", "height", "fps", "has_audio", "rotation",
       "shot_time", "size_mb", "hdr"]


def test_hdr_kind():
    assert hdr_kind("arib-std-b67") == "hlg" and hdr_kind("smpte2084") == "pq"
    assert hdr_kind("bt709") == "" and hdr_kind("") == "" and hdr_kind(None) == ""
    assert hdr_kind("HLG") == "hlg" and hdr_kind("PQ") == "pq"          # pymediainfo 的写法


def test_probe_ffprobe_reports_hdr(monkeypatch):
    import probe
    j = {"format": {"duration": "4.7", "tags": {"creation_time": "2026-12-05T03:00:00Z"}},
         "streams": [{"codec_type": "audio"},
                     {"codec_type": "video", "width": 3840, "height": 2160, "avg_frame_rate": "30/1",
                      "color_transfer": "arib-std-b67", "side_data_list": [{"rotation": -90}]}]}
    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=json.dumps(j)))
    meta = probe.probe_ffprobe("/x/IMG.MOV")
    assert meta["hdr"] == "hlg" and (meta["width"], meta["height"]) == (2160, 3840)
    j["streams"][1]["color_transfer"] = "bt709"
    assert probe.probe_ffprobe("/x/IMG.MOV")["hdr"] == ""
    assert "hdr" in probe.FIELDS


def test_find_hdr_uses_column_or_probes_old_inventories(tmp_path):
    f = tmp_path / "a.mov"
    f.write_bytes(b"0")
    rows = [{"clip_id": "c001", "path": str(f), "hdr": "hlg"}, {"clip_id": "c002", "path": str(f), "hdr": ""}]
    assert [(r["clip_id"], k) for r, k in sdr.find_hdr(rows, probe=lambda p: "pq")] == [("c001", "hlg")]
    old = [{"clip_id": "c001", "path": str(f)}, {"clip_id": "c002", "path": "/nope.mov"}]       # 旧盘点没有 hdr 列：现查
    assert [(r["clip_id"], k) for r, k in sdr.find_hdr(old, probe=lambda p: "pq")] == [("c001", "pq")]


def test_command_is_the_verified_recipe():
    cmd = sdr.command("/in.mov", "/out.mp4")
    assert cmd[cmd.index("-vf") + 1] == sdr.TONEMAP and "tonemap=tonemap=hable" in sdr.TONEMAP
    assert ["-c:v", "libx264", "-crf", "16"] == cmd[cmd.index("-c:v"):cmd.index("-c:v") + 4]
    assert "-map" in cmd and "0:a:0" in cmd and cmd[-1] == "/out.mp4"
    silent = sdr.command("/in.mov", "/out.mp4", has_audio=False)
    assert "0:a:0" not in silent and "-c:a" not in silent


def _row(tmp_path, cid="c001", dur=4.0):
    src = tmp_path / f"{cid}.MOV"
    src.write_bytes(b"0")
    return {"clip_id": cid, "path": str(src), "name": src.name, "duration_s": dur, "has_audio": "True"}


def test_convert_writes_via_temp_file_and_checks_duration(tmp_path):
    row = _row(tmp_path)
    dst = sdr.copy_path(str(tmp_path / "W"), row)
    assert dst.endswith(os.path.join("W", "derived", "sdr", "c001_c001_sdr.mp4"))

    def ok(cmd, **k):
        open(cmd[-1], "wb").write(b"video")
        return types.SimpleNamespace(returncode=0, stderr="")
    assert sdr.convert(row, dst, run=ok, dur=lambda p: 4.05) is None
    assert os.path.exists(dst) and not os.path.exists(dst + ".part.mp4")
    assert sdr.up_to_date(row["path"], dst)


def test_convert_failures_leave_no_partial_copy(tmp_path):
    row = _row(tmp_path)
    dst = sdr.copy_path(str(tmp_path / "W"), row)

    def boom(cmd, **k):
        open(cmd[-1], "wb").write(b"half")
        return types.SimpleNamespace(returncode=1, stderr="x\nNo such filter: 'zscale'\n")
    assert "zscale" in sdr.convert(row, dst, run=boom)
    assert not os.path.exists(dst) and not os.path.exists(dst + ".part.mp4")

    def short(cmd, **k):
        open(cmd[-1], "wb").write(b"v")
        return types.SimpleNamespace(returncode=0, stderr="")
    assert "对不上" in sdr.convert(row, dst, run=short, dur=lambda p: 1.0)
    assert not os.path.exists(dst)


def _work(tmp_path, hdr=("hlg", "", "pq"), shots=None):
    W = tmp_path / "_autocut"
    W.mkdir()
    rows = []
    for k, kind in enumerate(hdr, 1):
        src = tmp_path / f"m{k}.mov"
        src.write_bytes(b"0")
        rows.append({"clip_id": f"c{k:03d}", "path": str(src), "name": src.name, "folder": "w", "duration_s": 4,
                     "width": 3840, "height": 2160, "fps": 30, "has_audio": "True", "rotation": 0, "shot_time": "2026",
                     "size_mb": 1, "hdr": kind})
    write_csv(str(W / "inventory.csv"), rows, INV)
    if shots is not None:
        write_csv(str(W / "shots.csv"), [{"idx": i, "source": rows[k]["path"]} for i, k in enumerate(shots, 1)], ["idx", "source"])
    return W, rows


def _fake_tools(monkeypatch, fail=()):
    made = []
    monkeypatch.setattr(sdr, "have", lambda c: True)

    def conv(row, dst, **k):
        if row["clip_id"] in fail:
            return "ffmpeg 出错了"
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(b"v")
        made.append(row["clip_id"])
        return None
    monkeypatch.setattr(sdr, "convert", conv)
    return made


def test_main_converts_hdr_clips_and_skips_existing(tmp_path, monkeypatch, capsys):
    W, _ = _work(tmp_path)
    made = _fake_tools(monkeypatch)
    assert sdr.main(["--work", str(W), "--check"]) == 0
    assert "还没有副本" in capsys.readouterr().out and not (W / "sdr.json").exists() and made == []
    assert sdr.main(["--work", str(W)]) == 0
    assert made == ["c001", "c003"]
    clips = json.loads((W / "sdr.json").read_text())["clips"]
    assert set(clips) == {"c001", "c003"} and clips["c003"]["hdr"] == "pq" and os.path.exists(clips["c001"]["sdr"])
    assert sdr.main(["--work", str(W)]) == 0 and made == ["c001", "c003"]          # 已有副本：不重转
    assert "已有副本" in capsys.readouterr().out


def test_main_only_converts_clips_used_in_the_cut(tmp_path, monkeypatch, capsys):
    W, _ = _work(tmp_path, shots=[2, 1])                     # 成片用了 c003（HDR）和 c002（普通），没用 c001
    made = _fake_tools(monkeypatch)
    assert sdr.main(["--work", str(W)]) == 0 and made == ["c003"]
    assert "成片没用到的 HDR 素材 1 段先不转（c001）" in capsys.readouterr().out
    assert sdr.main(["--work", str(W), "--all"]) == 0 and made == ["c003", "c001"]


def test_main_reports_failures_and_no_hdr(tmp_path, monkeypatch, capsys):
    W, _ = _work(tmp_path)
    _fake_tools(monkeypatch, fail={"c003"})
    assert sdr.main(["--work", str(W)]) == 1
    assert "✗ 没转成：ffmpeg 出错了" in capsys.readouterr().out
    assert set(json.loads((W / "sdr.json").read_text())["clips"]) == {"c001"}
    W2, _ = _work(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, hdr=("", ""))
    assert sdr.main(["--work", str(W2)]) == 0 and "没有 HDR 素材" in capsys.readouterr().out


# ---------- build.py ----------

def _draft(tmp_path, monkeypatch, W, rows):
    import build
    drafts = tmp_path / "drafts"
    drafts.mkdir(exist_ok=True)
    (drafts / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "x", "draft_new_version": "164.0.0", "tm_draft_modified": 1}]}))
    cols = ["idx", "chapter", "chapter_title", "chapter_function", "kind", "name", "source", "in_s", "dur_s", "start_s",
            "in_us", "dur_us", "start_us", "score"]
    write_csv(str(W / "shots.csv"), [
        {"idx": k, "chapter": 1, "chapter_title": "a", "chapter_function": "", "kind": "long", "name": r["name"],
         "source": r["path"], "in_s": 0, "dur_s": 2, "start_s": (k - 1) * 2, "in_us": 0, "dur_us": 2_000_000,
         "start_us": (k - 1) * 2_000_000, "score": 0.5} for k, r in enumerate(rows, 1)], cols)
    monkeypatch.setattr(build, "jianying_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["build.py", "--work", str(W), "--name", "片", "--drafts-dir", str(drafts)])
    build.main()
    return json.load(open(drafts / "片" / "draft_info.json"))


def test_build_refuses_hdr_footage_without_a_copy(tmp_path, monkeypatch):
    W, rows = _work(tmp_path)
    with pytest.raises(SystemExit, match=r"HDR 素材 c001、c003.*sdr\.py"):
        _draft(tmp_path, monkeypatch, W, rows)
    assert not (tmp_path / "drafts" / "片").exists()


def test_build_uses_sdr_copies_in_place_of_hdr_originals(tmp_path, monkeypatch, capsys):
    W, rows = _work(tmp_path)
    _fake_tools(monkeypatch)
    sdr.main(["--work", str(W)])
    d = _draft(tmp_path, monkeypatch, W, rows)
    paths = [m["path"] for m in d["materials"]["videos"]]
    assert paths[0].endswith("c001_m1_sdr.mp4") and paths[1] == rows[1]["path"] and paths[2].endswith("c003_m3_sdr.mp4")
    assert len([t for t in d["tracks"] if t["type"] == "video"][0]["segments"]) == 3
    assert "HDR 素材 2 段已换成 SDR 副本" in capsys.readouterr().out


def test_pip_clips_count_as_used_for_hdr(tmp_path, monkeypatch, capsys):
    W, rows = _work(tmp_path, shots=[1])                    # 成片只用了 c002（普通）；同框用了 c003（HDR）
    (W / "narration_track.json").write_text(json.dumps({"pip": [{"clip_id": "c003"}]}))
    made = _fake_tools(monkeypatch)
    assert sdr.main(["--work", str(W)]) == 0 and made == ["c003"]


def test_build_refuses_hdr_pip_clip_without_copy(tmp_path, monkeypatch):
    import build
    W, rows = _work(tmp_path, hdr=("", "", "hlg"))
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    (drafts / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "x", "draft_new_version": "164.0.0", "tm_draft_modified": 1}]}))
    cols = ["idx", "chapter", "chapter_title", "chapter_function", "kind", "name", "source", "in_s", "dur_s", "start_s",
            "in_us", "dur_us", "start_us", "score"]
    write_csv(str(W / "shots.csv"), [{"idx": 1, "chapter": 1, "chapter_title": "a", "chapter_function": "", "kind": "vis",
                                     "name": rows[0]["name"], "source": rows[0]["path"], "in_s": 0, "dur_s": 2, "start_s": 0,
                                     "in_us": 0, "dur_us": 2_000_000, "start_us": 0, "score": 0.5}], cols)
    (W / "narration_track.json").write_text(json.dumps(
        {"audio": [], "subs": [], "speech": [], "live": [], "bgm": [], "total_us": 2_000_000,
         "pip": [{"item": "P1", "start_us": 0, "dur_us": 2_000_000, "src_us": 0, "layout": "window", "corner": "br", "clip_id": "c003"}]}))
    monkeypatch.setattr(build, "jianying_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["build.py", "--work", str(W), "--name", "片", "--drafts-dir", str(drafts),
                                      "--narration", str(W / "narration_track.json")])
    with pytest.raises(SystemExit, match="同框用到了 HDR 素材 c003"):
        build.main()
