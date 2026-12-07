"""草稿封面：有封面图用封面图，没有就取成片第一个不黑的画面；失败不影响草稿。"""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

import draft_cover
from common import write_csv

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def test_find_cover_image_prefers_matching_orientation_then_newest(tmp_path):
    d = tmp_path / "封面"
    d.mkdir()
    assert draft_cover.find_cover_image(str(tmp_path)) is None
    for k, n in enumerate(["a_小红书封面_3x4.png", "a_小红书封面_4x3.png", "b_小红书封面_4x3.png", "主图_合影.JPG"]):
        (d / n).write_bytes(b"0")
        os.utime(d / n, (time.time() + k, time.time() + k))
    assert os.path.basename(draft_cover.find_cover_image(str(tmp_path), landscape=True)) == "b_小红书封面_4x3.png"
    assert os.path.basename(draft_cover.find_cover_image(str(tmp_path), landscape=False)) == "a_小红书封面_3x4.png"


def test_first_bright_frame_skips_black_and_unreadable():
    seen = []

    def lum(path, t):
        seen.append((path, round(t, 1)))
        return {"/a": 16.0, "/b": None, "/c": 90.0}[path] if not (path == "/a" and t >= 2.0) else 120.0
    assert draft_cover.first_bright_frame([("/a", 0.0, 5.0)], lum) == ("/a", 2.0)       # 前 2 秒是黑的（渐显 / 黑场）
    assert seen[0] == ("/a", 0.5)                                                        # 从入点后 0.5 秒开始看
    assert draft_cover.first_bright_frame([("/b", 0.0, 3.0), ("/c", 10.0, 3.0)], lum) == ("/c", 10.5)
    assert draft_cover.first_bright_frame([("/b", 4.0, 2.0), ("/b", 0.0, 2.0)], lum) == ("/b", 5.0)   # 都截不出：退回第一个镜头中间


INV = ["clip_id", "path", "name", "folder", "duration_s", "width", "height", "fps", "has_audio", "rotation",
       "shot_time", "size_mb"]


def _work(tmp_path, media):
    W = tmp_path / "trip" / "_autocut"
    W.mkdir(parents=True)
    write_csv(str(W / "inventory.csv"), [{"clip_id": "c001", "path": media, "name": os.path.basename(media), "folder": "w",
                                         "duration_s": 4, "width": 640, "height": 360, "fps": 30, "has_audio": "False",
                                         "rotation": 0, "shot_time": "2026", "size_mb": 1}], INV)
    write_csv(str(W / "shots.csv"), [{"idx": 1, "source": media, "in_us": 0, "dur_us": 4_000_000, "start_us": 0}],
              ["idx", "source", "in_us", "dur_us", "start_us"])
    draft = tmp_path / "drafts" / "片"
    draft.mkdir(parents=True)
    return W, draft


def test_set_cover_degrades_quietly(tmp_path, monkeypatch):
    W, draft = _work(tmp_path, str(tmp_path / "broken.mp4"))
    (tmp_path / "broken.mp4").write_bytes(b"0")
    assert "没有这个草稿目录" in draft_cover.set_cover(str(tmp_path / "nope"), str(W))
    monkeypatch.setattr(draft_cover, "have", lambda c: True)      # CI 上没有 ffmpeg：这一条查的是图不存在
    assert "封面图不存在" in draft_cover.set_cover(str(draft), str(W), image=str(tmp_path / "x.png"))
    monkeypatch.setattr(draft_cover, "have", lambda c: False)
    assert "没有 ffmpeg" in draft_cover.set_cover(str(draft), str(W))
    assert not (draft / "draft_cover.jpg").exists()


@pytest.mark.skipif(not HAS_FFMPEG, reason="没有 ffmpeg")
def test_cover_is_first_non_black_frame_then_replaced_by_cover_image(tmp_path):
    media = str(tmp_path / "fade.mp4")      # 前 2 秒纯黑，之后是亮的：像开头渐显 / 黑场
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=black:s=640x360:d=2:r=10",
                    "-f", "lavfi", "-i", "color=0x30a0e0:s=640x360:d=2:r=10", "-filter_complex", "[0][1]concat=n=2",
                    "-pix_fmt", "yuv420p", media], check=True)
    W, draft = _work(tmp_path, media)
    msg = draft_cover.set_cover(str(draft), str(W))
    cover = draft / "draft_cover.jpg"
    assert msg.startswith("草稿封面：成片第一个不黑的画面") and "@ 2.0s" in msg
    assert cover.exists() and draft_cover.luma(str(cover), 0) > draft_cover.MIN_LUMA      # 不是黑的
    # 封面图做好以后：用「封面」文件夹里的图
    d = tmp_path / "trip" / "封面"
    d.mkdir()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1440x1080:d=1",
                    "-frames:v", "1", str(d / "标毅线_小红书封面_4x3.png")], check=True)
    msg = draft_cover.set_cover(str(draft), str(W))
    assert "小红书封面_4x3.png" in msg and draft_cover.luma(str(cover), 0) > 200


def test_main_refuses_while_jianying_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(draft_cover, "jianying_running", lambda: True)
    assert draft_cover.main(["--work", str(tmp_path), "--name", "片", "--drafts-dir", str(tmp_path)]) == 1
    assert "先 ⌘Q" in capsys.readouterr().err


def test_cover_script_updates_the_last_built_draft(tmp_path, monkeypatch):
    import common
    import cover
    W, draft = _work(tmp_path, str(tmp_path / "m.mp4"))
    assert "还没生成过草稿" in cover.update_draft_cover(str(W), "/x.png")
    (W / "last_draft.json").write_text(json.dumps({"name": "片", "dir": str(draft)}))
    monkeypatch.setattr(common, "jianying_running", lambda: True)
    assert "剪映正在运行" in cover.update_draft_cover(str(W), "/x.png") and "draft_cover.py" in cover.update_draft_cover(str(W), "/x.png")
    monkeypatch.setattr(common, "jianying_running", lambda: False)
    called = []
    monkeypatch.setattr(draft_cover, "set_cover", lambda d, w, image=None: called.append((d, image)) or "草稿封面：ok")
    assert cover.update_draft_cover(str(W), "/x.png") == "草稿封面：ok" and called == [(str(draft), "/x.png")]


def test_build_records_last_draft_and_writes_cover_note(tmp_path, monkeypatch, capsys):
    import build
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    (drafts / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "x", "draft_new_version": "164.0.0", "tm_draft_modified": 1}]}))
    media = tmp_path / "a.mp4"
    media.write_bytes(b"0")
    W = tmp_path / "work"
    W.mkdir()
    write_csv(str(W / "inventory.csv"), [{"clip_id": "c001", "path": str(media), "name": "a.mp4", "folder": "w", "duration_s": 20,
                                         "width": 1920, "height": 1080, "fps": 30, "has_audio": "True", "rotation": 0,
                                         "shot_time": "2026", "size_mb": 1}], INV)
    cols = ["idx", "chapter", "chapter_title", "chapter_function", "kind", "name", "source", "in_s", "dur_s", "start_s",
            "in_us", "dur_us", "start_us", "score"]
    write_csv(str(W / "shots.csv"), [{"idx": 1, "chapter": 1, "chapter_title": "a", "chapter_function": "", "kind": "long",
                                     "name": "a.mp4", "source": str(media), "in_s": 1, "dur_s": 5, "start_s": 0,
                                     "in_us": 1_000_000, "dur_us": 5_000_000, "start_us": 0, "score": 0.5}], cols)
    seen = []
    monkeypatch.setattr(draft_cover, "set_cover", lambda d, w, image=None: seen.append(d) or "草稿封面：成片第一个不黑的画面")
    monkeypatch.setattr(build, "jianying_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["build.py", "--work", str(W), "--name", "片", "--drafts-dir", str(drafts)])
    build.main()
    assert seen == [str(drafts / "片")] and "草稿封面：成片第一个不黑的画面" in capsys.readouterr().out
    assert json.loads((W / "last_draft.json").read_text()) == {"name": "片", "dir": str(drafts / "片")}
