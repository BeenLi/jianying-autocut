"""路线轨迹叠层：读 GPX、镜头定位（只进不退）、逐帧序号、画图、build.py --route 摆放。"""
import datetime as dt
import json
import os
import sys

import pytest

import route
from common import US, write_csv

FALLBACK_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]


@pytest.fixture
def font():
    for p in [*route.FONTS, *FALLBACK_FONTS]:
        if os.path.exists(p):
            return p
    pytest.skip("没有可用的字体")


def _gpx(n=601, step_lat=0.00009, ele=lambda k: 100 + k * 0.5, start="2026-12-05T03:00:00Z"):
    """每秒一个点，一路向北（每秒约 10 米），海拔按 ele(k)。"""
    t0 = dt.datetime.strptime(start, "%Y-%m-%dT%H:%M:%SZ")
    pts = "".join(f'<trkpt lat="{30 + k * step_lat:.6f}" lon="120.000000"><ele>{ele(k):.1f}</ele>'
                  f'<time>{(t0 + dt.timedelta(seconds=k)).strftime("%Y-%m-%dT%H:%M:%SZ")}</time></trkpt>\n' for k in range(n))
    return f'<?xml version="1.0"?><gpx><trk><trkseg>\n{pts}</trkseg></trk></gpx>'


def _route(tmp_path, font=None, nodes=((0, "起点"), (3, "山顶")), **kw):
    p = tmp_path / "t.gpx"
    p.write_text(_gpx(**kw), encoding="utf-8")
    pts, times = route.load_gpx(str(p), 8)
    return route.Route(pts, times, nodes, font=font)


def _shot(cid, start, dur, in_s=0.0, kind="vis"):
    return {"source": f"/x/{cid}.mp4", "start_s": start, "dur_s": dur, "in_s": in_s, "kind": kind}


def _inv(**times):
    """clip_id → 拍摄时间（UTC，相对 03:00:00 的秒数；None = 没有拍摄时间）。"""
    base = dt.datetime(2026, 12, 5, 3, 0, 0)
    return {f"/x/{c}.mp4": {"clip_id": c, "width": 3840, "height": 2160,
                            "shot_time": "" if s is None else (base + dt.timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%S.000000Z")}
            for c, s in times.items()}


# ---------- 读轨迹 ----------

def test_load_gpx_distance_time_and_gain(tmp_path):
    r = _route(tmp_path)
    assert len(r.pts) == 601 and r.times[0] == dt.datetime(2026, 12, 5, 11, 0, 0)      # UTC+8
    assert 5.9 < r.total < 6.1                                                          # 600 秒 × 约 10 米
    assert 295 <= r.gain[-1] <= 300 and r.gain == sorted(r.gain)                        # 一路上坡 300 米


def test_gain_ignores_gps_jitter(tmp_path):
    r = _route(tmp_path, ele=lambda k: 100 + (k % 2))      # 上下抖 1 米：不算爬升
    assert r.gain[-1] == 0


def test_gain_total_rescales(tmp_path):
    p = tmp_path / "t.gpx"
    p.write_text(_gpx(), encoding="utf-8")
    r = route.Route(*route.load_gpx(str(p)), gain_total=1000)
    assert abs(r.gain[-1] - 1000) < 1e-6


def test_idx_at_clamps_and_holds(tmp_path):
    r = _route(tmp_path)
    assert r.idx_at(r.times[0] - dt.timedelta(hours=1)) == 0
    assert r.idx_at(r.times[0] + dt.timedelta(seconds=120.4)) == 120
    assert r.idx_at(r.times[-1] + dt.timedelta(hours=1)) == 600


def test_too_few_points_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="不到两个"):
        route.Route([(120, 30, 1)], [dt.datetime(2026, 1, 1)])


# ---------- 配置 ----------

def test_config_finds_single_gpx_next_to_work(tmp_path):
    W = tmp_path / "_autocut"
    W.mkdir()
    with pytest.raises(ValueError, match="没有 .gpx"):
        route.load_config(str(W))
    (tmp_path / "a.gpx").write_text(_gpx(n=3))
    assert route.load_config(str(W)) == ({}, str(tmp_path / "a.gpx"))
    (tmp_path / "b.gpx").write_text(_gpx(n=3))
    with pytest.raises(ValueError, match="2 个 .gpx"):
        route.load_config(str(W))
    (W / "route.json").write_text(json.dumps({"gpx": str(tmp_path / "b.gpx"), "nodes": [[0, "起点"]]}))
    assert route.load_config(str(W))[1] == str(tmp_path / "b.gpx")


def test_config_rejects_unknown_keys_and_bad_nodes(tmp_path):
    W = tmp_path / "_autocut"
    W.mkdir()
    (tmp_path / "a.gpx").write_text(_gpx(n=3))
    (W / "route.json").write_text(json.dumps({"node": []}))
    with pytest.raises(ValueError, match="不认识的键 node"):
        route.load_config(str(W))
    (W / "route.json").write_text(json.dumps({"nodes": [["起点", 0]]}))
    with pytest.raises(ValueError, match="nodes 每一项"):
        route.load_config(str(W))


# ---------- 镜头定位 ----------

def test_keys_follow_capture_time(tmp_path):
    r = _route(tmp_path)
    shots = [_shot("c1", 0, 5), _shot("c2", 5, 10, in_s=20), _shot("c3", 15, 4)]
    t_on, keys = route.plan_keys(r, shots, _inv(c1=-600, c2=100, c3=400), {})
    assert t_on == 5                                   # c1 拍在开表之前：叠层从第一个落在轨迹里的镜头开始
    assert [(k["clip_id"], k["a"], k["b"]) for k in keys] == [("c2", 120, 130), ("c3", 400, 404)]


def test_position_never_goes_back(tmp_path):
    r = _route(tmp_path)
    shots = [_shot("c1", 0, 5), _shot("c2", 5, 5), _shot("c3", 10, 5)]
    _, keys = route.plan_keys(r, shots, _inv(c1=300, c2=100, c3=500), {})
    flash = keys[1]
    assert (flash["a"], flash["b"], flash["true"]) == (305, 305, 100)     # 闪回：停在当前位置，true 记下真实位置
    assert keys[2]["a"] == 500


def test_start_clip_manual_final_and_untimed(tmp_path):
    r = _route(tmp_path)
    shots = [_shot("c0", 0, 3), _shot("c1", 3, 5), _shot("c2", 8, 5), _shot("c3", 13, 5), _shot("c4", 18, 5),
             _shot("c5", 23, 5), _shot("c6", 28, 2)]
    inv = _inv(c0=50, c1=100, c2=None, c3=9999, c4=200, c5=90000, c6=10)
    cfg = {"start_clip": "c1", "manual": {"c3": "11:05:00"}, "final": ["c4"]}
    t_on, keys = route.plan_keys(r, shots, inv, cfg)
    assert t_on == 3 and keys[0]["clip_id"] == "c1"
    by = {k["clip_id"]: (k["a"], k["b"]) for k in keys}
    assert by["c2"] == (105, 105)                      # 没有拍摄时间：停在当前位置
    assert by["c3"] == (300, 305)                      # 手工指定 11:05:00 = 开表后 300 秒
    assert by["c4"] == (600, 600)                      # final：定在终点
    assert by["c5"] == (600, 600) and by["c6"] == (600, 600)


def test_opening_shot_is_skipped_and_missing_start_errors(tmp_path):
    r = _route(tmp_path)
    shots = [_shot("op", 0, 20, kind="opening"), _shot("c1", 20, 5)]
    t_on, keys = route.plan_keys(r, shots, _inv(op=100, c1=200), {})
    assert t_on == 20 and [k["clip_id"] for k in keys] == ["c1"]
    with pytest.raises(ValueError, match="start_clip=c9"):
        route.plan_keys(r, shots, _inv(op=100, c1=200), {"start_clip": "c9"})
    with pytest.raises(ValueError, match="tz_hours"):
        route.plan_keys(r, [_shot("c1", 0, 5)], _inv(c1=99999), {})


def test_frame_seq_walks_and_rolls(tmp_path):
    keys = [{"start": 0, "dur": 2, "a": 0, "b": 30}, {"start": 2, "dur": 2, "a": 300, "b": 300}]
    seq = route.frame_seq(keys, 0, 4, fps=15, roll=0.8)
    assert len(seq) == 60 and seq[0] == 0 and seq[15] == 15           # 镜头内匀速
    assert seq[30] == 30 and 30 < seq[33] < 300 and seq[42] == 300    # 切镜头后 0.8 秒滚到新位置
    assert seq == sorted(seq)
    assert route._runs([5, 5, 6, 6, 6, 7]) == [[5, 2], [6, 3], [7, 1]]


# ---------- 画图 ----------

def test_card_and_bar_draw_progress(tmp_path, font):
    r = _route(tmp_path, font)
    a, b = r.draw_card(0), r.draw_card(400)
    assert a.size == route.CARD == (860, 824) and a.mode == "RGBA"
    assert a.getpixel((2, 2))[3] == 0 and a.getpixel((430, 780))[3] > 0          # 圆角外透明，卡片内不透明
    assert a.tobytes() != b.tobytes()
    bar0, bar1 = r.draw_bar(0), r.draw_bar(400)
    assert bar0.size == route.BAR == (3840, 340)
    orange = lambda im: sum(1 for px in im.resize((384, 34)).getdata() if px[0] > 200 and 90 < px[1] < 180 and px[2] < 90)
    assert orange(bar1) > orange(bar0) + 50                                       # 走过的部分涂成橙色
    assert r.preview(3.0).size == (1920, 1080)


def test_no_font_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(route, "FONTS", [])
    r = _route(tmp_path)
    with pytest.raises(ValueError, match="--font"):
        r.draw_card(0)


# ---------- 命令行 ----------

INV = ["clip_id", "path", "name", "folder", "duration_s", "width", "height", "fps", "has_audio", "rotation",
       "shot_time", "size_mb", "speech_score"]
SHOT = ["idx", "chapter", "chapter_title", "chapter_function", "kind", "name", "source", "in_s", "dur_s", "start_s",
        "in_us", "dur_us", "start_us", "score", "mute"]


def _work(tmp_path, portrait=False):
    W = tmp_path / "_autocut"
    W.mkdir()
    (tmp_path / "t.gpx").write_text(_gpx(), encoding="utf-8")
    inv, shots, t = [], [], 0
    for k, sec in enumerate((100, 300), 1):
        media = tmp_path / f"m{k}.mp4"
        media.write_bytes(b"0")
        inv.append({"clip_id": f"c{k:03d}", "path": str(media), "name": media.name, "folder": "w", "duration_s": 30,
                    "width": 2160 if portrait else 3840, "height": 3840 if portrait else 2160, "fps": 30,
                    "has_audio": "True", "rotation": 0, "shot_time": f"2026-12-05T03:0{sec // 60}:{sec % 60:02d}.000000Z",
                    "size_mb": 1, "speech_score": 0})
        shots.append({"idx": k, "chapter": 1, "chapter_title": "上山", "chapter_function": "", "kind": "vis",
                      "name": media.name, "source": str(media), "in_s": 1, "dur_s": 5, "start_s": t / US,
                      "in_us": US, "dur_us": 5 * US, "start_us": t, "score": 0.5, "mute": ""})
        t += 5 * US
    write_csv(str(W / "inventory.csv"), inv, INV)
    write_csv(str(W / "shots.csv"), shots, SHOT)
    return W


def test_main_check_lists_shots_without_rendering(tmp_path, capsys):
    W = _work(tmp_path)
    (W / "route.json").write_text(json.dumps({"nodes": [[0, "起点"], [99, "太远"]]}))
    assert route.main(["--work", str(W), "--check"]) == 0
    out = capsys.readouterr().out
    assert "601 个点" in out and "路标 2 个" in out and "路标「太远」写的是 99 km" in out
    assert "c001" in out and "c002" in out and "没渲染" in out
    assert not (W / "route_overlay.json").exists() and not (W / "derived").exists()


def test_main_reports_missing_inputs(tmp_path, capsys):
    W = tmp_path / "_autocut"
    W.mkdir()
    assert route.main(["--work", str(W), "--check"]) == 1 and "没有 .gpx" in capsys.readouterr().err
    (tmp_path / "t.gpx").write_text(_gpx(), encoding="utf-8")
    assert route.main(["--work", str(W), "--check"]) == 1 and "shots.csv 不存在" in capsys.readouterr().err


def test_main_refuses_portrait(tmp_path, capsys):
    W = _work(tmp_path, portrait=True)
    assert route.main(["--work", str(W), "--check"]) == 1
    assert "只支持横屏" in capsys.readouterr().err


def test_main_preview_writes_png(tmp_path, font, capsys):
    W = _work(tmp_path)
    assert route.main(["--work", str(W), "--preview", "2.5", "--font", font]) == 0
    assert (W / "route_preview.png").stat().st_size > 1000


# ---------- build.py --route ----------

def _draft(tmp_path, monkeypatch, W, overlay, *extra):
    import build
    drafts = tmp_path / "drafts"
    drafts.mkdir(exist_ok=True)
    (drafts / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "x", "draft_new_version": "164.0.0", "tm_draft_modified": 1}]}))
    track = {"audio": [], "subs": [{"start_us": US, "dur_us": 2 * US, "text": "到了"}], "speech": [[US, 2 * US]],
             "live": [], "bgm": [], "total_us": 10 * US}
    (W / "narration_track.json").write_text(json.dumps(track, ensure_ascii=False))
    (W / "route_overlay.json").write_text(json.dumps(overlay))
    monkeypatch.setattr(build, "jianying_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["build.py", "--work", str(W), "--name", "片", "--drafts-dir", str(drafts),
                                      "--narration", str(W / "narration_track.json"), *extra])
    build.main()
    return json.load(open(drafts / "片" / "draft_info.json"))


def _overlay(tmp_path, W, start=2.0, dur=8.0, sig=True):
    import fx
    from common import read_csv
    out = {"start": start, "dur": dur}
    for name, (w, h) in (("card", (860, 824)), ("bar", (1920, 170))):
        p = tmp_path / f"ov_{name}.mov"
        p.write_bytes(b"0")
        out[name] = {"path": str(p), "w": w, "h": h}
    shots = read_csv(str(W / "shots.csv"))
    out["shots_sig"] = fx.shots_sig(shots, ["c001", "c002"]) if sig else "v2:sha1:stale"
    return out


def test_build_places_two_overlay_tracks_above_main(tmp_path, monkeypatch, capsys):
    W = _work(tmp_path)
    d = _draft(tmp_path, monkeypatch, W, _overlay(tmp_path, W), "--route", str(W / "route_overlay.json"))
    video = [t for t in d["tracks"] if t["type"] == "video"]
    assert [t["name"] for t in video] == ["主轨", "路标进度条", "轨迹小窗"]
    bar, card = video[1]["segments"][0], video[2]["segments"][0]
    for s in (bar, card):
        assert s["target_timerange"] == {"start": 2 * US, "duration": 8 * US - US // 20} and s["volume"] == 0.0
    # 4K 画布：进度条铺满宽度贴底；小窗宽 430/1920，右、上各留 36/1920、36/1080
    assert abs(bar["clip"]["scale"]["x"] - 1.0) < 1e-6 and abs(bar["clip"]["transform"]["x"]) < 1e-6
    assert abs(bar["clip"]["transform"]["y"] - (1 - (1080 - 85) / 1080 * 2)) < 1e-6
    fit = min(3840 / 860, 2160 / 824)
    assert abs(card["clip"]["scale"]["x"] - (430 / 1920 * 3840) / (860 * fit)) < 1e-6
    assert abs(card["clip"]["transform"]["x"] - ((1920 - 36 - 215) / 1920 * 2 - 1)) < 1e-6
    assert abs(card["clip"]["transform"]["y"] - (1 - (36 + 206) / 1080 * 2)) < 1e-6
    sub = [t for t in d["tracks"] if t.get("name") == "字幕"][0]["segments"][0]
    assert abs(sub["clip"]["transform"]["y"] - (-0.62)) < 1e-6           # 字幕抬到进度条上方
    out = capsys.readouterr().out
    assert "轨迹叠层" in out and "✓" in out


def test_build_without_route_keeps_subtitle_position(tmp_path, monkeypatch):
    W = _work(tmp_path)
    d = _draft(tmp_path, monkeypatch, W, {})
    assert [t["name"] for t in d["tracks"] if t["type"] == "video"] == ["主轨"]
    sub = [t for t in d["tracks"] if t.get("name") == "字幕"][0]["segments"][0]
    assert abs(sub["clip"]["transform"]["y"] - (-0.85)) < 1e-6


def test_build_refuses_stale_or_missing_overlay(tmp_path, monkeypatch):
    W = _work(tmp_path)
    with pytest.raises(SystemExit, match="重跑 route.py"):
        _draft(tmp_path, monkeypatch, W, _overlay(tmp_path, W, sig=False), "--route", str(W / "route_overlay.json"))
    ov = _overlay(tmp_path, W)
    os.remove(ov["card"]["path"])
    with pytest.raises(SystemExit, match="视频不存在"):
        _draft(tmp_path, monkeypatch, W, ov, "--route", str(W / "route_overlay.json"))


def test_tag_gives_each_draft_its_own_overlay_files(tmp_path, monkeypatch, capsys):
    W = _work(tmp_path)
    made = []

    def fake_render(r, seq, work, fps=route.FPS, tag=""):
        made.append(tag)
        return {k: {"path": os.path.join(work, "derived", f"ov_{k}{'_' + tag if tag else ''}.mov"), "w": 1, "h": 1}
                for k in ("card", "bar")}
    monkeypatch.setattr(route, "render", fake_render)
    monkeypatch.setattr(route.os.path, "getsize", lambda p: 0)
    assert route.main(["--work", str(W)]) == 0 and route.main(["--work", str(W), "--tag", "v2"]) == 0
    assert made == ["", "v2"]
    a = json.loads((W / "route_overlay.json").read_text())
    b = json.loads((W / "route_overlay_v2.json").read_text())
    assert a["card"]["path"].endswith("ov_card.mov") and b["card"]["path"].endswith("ov_card_v2.mov")
    assert route.main(["--work", str(W), "--tag", "a/b"]) == 1 and "--tag 只能用" in capsys.readouterr().err
