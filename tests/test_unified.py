"""合并流程：声音四选一、快切开场、纯画面段（点名 / 自动）、BGM 从开场后铺起、没人声的段落卡点。"""
import json

import pytest

import narrate
from common import US, tts_message, voice_of, write_csv
from narrate import Opts, layout, main, validate
from plan import MIN_SHOT, Clip


def us(s):
    return round(s * US)


def _clip(cid, dur, score=0.8, bad=(), graphic=False, hour=0):
    row = {"clip_id": cid, "path": f"/x/{cid}.mp4", "name": f"{cid}.mp4",
           "shot_time": f"2026-10-05T{hour:02d}:00:00", "duration_s": dur}
    frames = [(t * US, score, int(t in bad)) for t in range(int(dur))]
    return Clip(row, frames, [], graphic)


def _clips(*specs):
    return {s[0]: _clip(*s[:2], hour=k, **(s[2] if len(s) > 2 else {})) for k, s in enumerate(specs)}


def _line(iid, start, end, **kw):
    return {"id": iid, "type": "line", "chapter": kw.pop("chapter", "ch1"), "file": "n1", "start": start, "end": end,
            "text": iid, "visuals": kw.pop("visuals", []), **kw}


def _live(iid, cid, start, end, **kw):
    return {"id": iid, "type": "live", "chapter": kw.pop("chapter", "ch1"), "clip_id": cid, "start": start, "end": end, **kw}


def _named(iid, dur, *cids, **kw):
    return {"id": iid, "type": "visual", "chapter": kw.pop("chapter", "ch1"), "dur": dur,
            "visuals": [{"clip_id": c} for c in cids], **kw}


def _auto(iid, *pool, **kw):
    return {"id": iid, "type": "visual", "chapter": kw.pop("chapter", "ch1"), "pool": list(pool), **kw}


def _plan(*items, chapters=("ch1",), **top):
    return {"files": {"n1": "/v/n1.m4a"}, "chapters": [{"id": c, "title": c} for c in chapters],
            "items": list(items), **top}


DURS = {"c1": 60, "c2": 60, "c3": 60, "c4": 60}


def _errs(plan, durs=DURS):
    return validate(plan, durs, {"n1": 60.0})[0]


def _lay(plan, clips, **kw):
    return layout(plan, clips, kw.pop("speech", {}), {}, {"n1": 60.0}, Opts(**kw.pop("opts", {})), **kw)


def _contiguous(rows, total):
    t = 0
    for r in rows:
        assert r["start_us"] == t and r["dur_us"] > 0
        t += r["dur_us"]
    assert t == total


# ---------- 声音 ----------

def test_voice_defaults_follow_items():
    assert voice_of(_plan(_line("L1", 1, 3))) == "record"
    assert voice_of(_plan(_live("V1", "c1", 1, 3))) == "live"
    assert voice_of(_plan(_auto("P1", "c1"), voice="none")) == "none"


def test_unknown_voice_is_an_error():
    assert any("voice 只能是" in e for e in _errs(_plan(_auto("P1", "c1"), voice="robot")))


def test_voice_none_rejects_live_and_says_what_to_pick():
    errs = _errs(_plan(_live("V1", "c1", 1, 3), voice="none"))
    assert any("V1" in e and "原声段" in e and "改成 live" in e for e in errs)


def test_voice_live_rejects_narration_lines():
    errs = _errs(_plan(_line("L1", 1, 3, visuals=[{"clip_id": "c1"}]), voice="live"))
    assert any("L1" in e and "旁白句" in e and "改成 record" in e for e in errs)


def test_skipped_item_of_wrong_type_is_tolerated():
    assert _errs(_plan(_auto("P1", "c1"), _live("V1", "c1", 1, 3, skip=True), voice="none")) == []


def test_tts_passes_validation_but_main_refuses(tmp_path, capsys):
    plan = _plan(_named("P1", 4, "c1"), voice="tts")
    assert _errs(plan) == []
    W = _work(tmp_path, plan)
    assert main(["--work", W, "--dry-run"]) == 2
    err = capsys.readouterr().err
    assert "还不支持" in err and "record" in err and "live" in err and "none" in err
    assert err.strip() == tts_message()


# ---------- 校验：开场、BGM、纯画面段 ----------

def test_opening_style_must_be_known():
    errs = _errs(_plan(_auto("P1", "c1"), opening={"style": "zoom"}))
    assert any("fastcut" in e and "none" in e and "zoom" in e for e in errs)
    assert _errs(_plan(_auto("P1", "c1"), opening={"style": "none"})) == []


def test_bgm_checks():
    errs = _errs(_plan(_auto("P1", "c1"), chapters=("ch1", "ch2"),
                       bgm=[{"path": "/m/a.mp3", "volume": 1}, {"path": "/m/b.ncm"}, {"path": "/m/c.mp3", "from": "ch9"}]))
    text = "\n".join(errs)
    assert "不认识的键 volume" in text and "网易云" in text and "要写 from" in text and "ch9" in text
    assert _errs(_plan(_auto("P1", "c1"), chapters=("ch1", "ch2"),
                       bgm=[{"path": "/m/a.mp3", "beatsync": True}, {"path": "/m/b.mp3", "from": "ch2"}])) == []


def test_visual_item_needs_exactly_one_form():
    both = dict(_named("P1", 4, "c1"), pool=["c2"])
    neither = {"id": "P2", "type": "visual", "chapter": "ch1", "dur": 4}
    errs = _errs(_plan(both, neither))
    assert sum("二选一" in e for e in errs) == 2


def test_visual_item_field_errors():
    errs = _errs(_plan({"id": "P1", "type": "visual", "chapter": "ch1", "visuals": [{"clip_id": "c1"}]},
                       _auto("P2", "c1", pins=[{"clip_id": "c2", "at": 3}]),
                       _auto("P3", "c9"), _named("P4", 1, "c1"), _auto("P5", "c1", rhythm="zzz")))
    text = "\n".join(errs)
    assert "P1：点名写法要写 dur" in text and "P2：pin 的素材 c2 不在这一段的 pool 里" in text
    assert "P3：素材 c9 不在 inventory 里" in text and "P4：dur 要是不小于 2" in text and "P5：rhythm" in text


# ---------- 纯画面段：点名 ----------

def test_named_visual_fills_exact_duration():
    rows, track, report = _lay(_plan(_named("P1", 10, "c1", "c2")), _clips(("c1", 30), ("c2", 30)))
    assert [r["kind"] for r in rows] == ["vis", "vis"] and [r["dur_us"] for r in rows] == [us(5), us(5)]
    assert track["total_us"] == us(10)          # 纯画面段开头、结尾都不加片头片尾的空白
    assert track["audio"] == [] and track["speech"] == [] and track["subs"] == []
    _contiguous(rows, us(10))


def test_named_visual_short_of_footage_errors_instead_of_borrowing():
    clips = _clips(("c1", 5), ("c2", 60))       # c2 在本章别的项里出现过，但点名的段不借
    plan = _plan(_live("V1", "c2", 10, 14), _named("P1", 20, "c1"))
    with pytest.raises(ValueError, match="P1.*20s.*慢放"):
        _lay(plan, clips)


def test_line_after_visual_starts_when_visual_ends():
    plan = _plan(_named("P1", 6, "c1"), _line("L1", 1, 3, visuals=[{"clip_id": "c2"}]))
    rows, track, _ = _lay(plan, _clips(("c1", 30), ("c2", 30)))
    assert rows[0]["kind"] == "vis" and rows[0]["dur_us"] == us(6)
    assert rows[1]["kind"] == "narr" and rows[1]["start_us"] == us(6)
    assert track["audio"][0]["start_us"] >= us(6)
    _contiguous(rows, track["total_us"])


def test_bgm_up_and_drop_marks_on_visual():
    plan = _plan(_named("P1", 6, "c1", bgm="drop"), _named("P2", 6, "c2", bgm="up"))
    _, track, _ = _lay(plan, _clips(("c1", 30), ("c2", 30)))
    assert [(b["start_us"], b["mode"]) for b in track["bgm"]] == [(0, "drop"), (us(6), "up")]


# ---------- 纯画面段：自动挑 ----------

def test_auto_with_dur_is_exact_and_all_vis():
    rows, track, _ = _lay(_plan(_auto("P1", "c1", "c2", "c3", dur=30)), _clips(("c1", 60), ("c2", 60), ("c3", 60)))
    assert {r["kind"] for r in rows} == {"vis"} and len(rows) >= 2
    _contiguous(rows, us(30))
    assert track["total_us"] == us(30)


def test_auto_with_dur_short_of_footage_errors():
    with pytest.raises(ValueError, match=r"P1.*还差.*不会用慢放、定格"):
        _lay(_plan(_auto("P1", "c1", dur=40)), _clips(("c1", 10)))


def test_auto_without_dur_keeps_best_and_reports_dropped():
    clips = _clips(("c1", 60), ("c2", 60, {"score": 0.05}), ("c3", 1))
    rows, track, report = _lay(_plan(_auto("P1", "c1", "c2", "c3")), clips)
    assert {r["name"] for r in rows} == {"c1.mp4"}
    why = {cid: w for _, cid, w in report["dropped"]}
    assert "得分低" in why["c2"] and "太短" in why["c3"]
    _contiguous(rows, track["total_us"])


def test_auto_pin_is_inside_a_shot():
    rows, _, _ = _lay(_plan(_auto("P1", "c1", "c2", pins=[{"clip_id": "c2", "at": 31}])), _clips(("c1", 60), ("c2", 60)))
    hit = [r for r in rows if r["name"] == "c2.mp4" and r["in_us"] <= us(31) < r["in_us"] + r["dur_us"]]
    assert len(hit) == 1


def test_auto_nothing_usable_errors():
    with pytest.raises(ValueError, match="P1.*没有一段素材留得下来"):
        _lay(_plan(_auto("P1", "c1")), _clips(("c1", 60, {"score": 0.01})))


def test_auto_leaves_named_moments_for_later_items():
    """后面旁白句点名要 c1@30s：自动挑的镜头不能把这一刻占走。"""
    clips = _clips(("c1", 60), ("c2", 60))
    plan = _plan(_auto("P1", "c1", dur=24), _live("V1", "c2", 10, 13),
                 _line("L1", 1, 4, visuals=[{"clip_id": "c1", "at": 30}]))
    rows, _, report = _lay(plan, clips)
    narr = [r for r in rows if r["kind"] == "narr"]
    assert narr and all(r["name"] == "c1.mp4" for r in narr) and report["fallback"] == []
    assert any(r["in_us"] <= us(30) < r["in_us"] + r["dur_us"] for r in narr)
    for r in rows:
        if r["kind"] == "vis":
            assert not (r["in_us"] < us(33) and us(27) < r["in_us"] + r["dur_us"])


def test_auto_is_deterministic_and_seed_changes_it():
    def run(seed):
        return [(r["name"], r["in_us"], r["dur_us"])
                for r in _lay(_plan(_auto("P1", "c1", "c2", dur=30)), _clips(("c1", 60), ("c2", 60)), seed=seed)[0]]
    assert run(7) == run(7)
    assert any(run(7) != run(s) for s in (8, 9, 10))


# ---------- 快切开场 ----------

def test_opening_is_first_row_and_story_starts_after_it():
    clips = _clips(("c1", 60), ("c9", 12, {"graphic": True}))
    plan = _plan(_live("V1", "c1", 10, 14), _named("P1", 6, "c1"), opening={"style": "fastcut"})
    rows, track, report = _lay(plan, clips, opening=clips["c9"])
    assert rows[0]["kind"] == "opening" and rows[0]["in_us"] == 0 and rows[0]["dur_us"] == us(12)
    assert track["opening"] == {"clip_id": "c9", "dur_us": us(12)}
    live = rows[1]
    assert live["kind"] == "live" and live["start_us"] == us(12) and live["in_us"] == us(10)   # 开场后的原声段不往前借片头
    assert report["srcs"][0]["item"] == narrate.OPENING_ITEM and len(report["srcs"]) == len(rows)
    assert all(s["start_us"] >= us(12) for s in report["slots"])
    _contiguous(rows, track["total_us"])


def test_opening_then_line_keeps_head_pause_after_opening():
    clips = _clips(("c1", 60), ("c9", 12, {"graphic": True}))
    plan = _plan(_line("L1", 1, 4, visuals=[{"clip_id": "c1"}]), opening={"style": "fastcut"})
    rows, track, _ = _lay(plan, clips, opening=clips["c9"])
    assert rows[1]["start_us"] == us(12) and track["speech"][0][0] >= us(13)       # 开场后先出 1 秒画面再开口


def test_find_opening_needs_registration(tmp_path):
    clips = _clips(("c1", 60), ("c9", 12))
    plan = _plan(_named("P1", 4, "c1"), opening={"style": "fastcut"})
    with pytest.raises(ValueError, match="opening.py"):
        narrate.find_opening(str(tmp_path), plan, clips)
    (tmp_path / "orientation.json").write_text(json.dumps({"clips": {"c9": {"graphic": True, "opening": True}}}))
    assert narrate.find_opening(str(tmp_path), plan, clips) is clips["c9"]
    assert narrate.find_opening(str(tmp_path), _plan(_named("P1", 4, "c1")), clips) is None
    assert narrate.find_opening(str(tmp_path), _plan(_named("P1", 4, "c1"), opening={"style": "none"}), clips) is None


def test_first_item_may_have_transition_after_opening():
    import fx
    cat = {"transition": {"叠化": {"member": "x", "resource_id": "1", "vip": False, "dur": 0.5}}}
    plan = _plan(dict(_named("P1", 4, "c1"), transition={"type": "叠化"}))
    assert any("第一项" in e for e in fx.validate_fx(plan, cat)[0])
    plan["opening"] = {"style": "fastcut"}
    assert fx.validate_fx(plan, cat)[0] == []


# ---------- BGM ----------

def _song(n=400, beat=0.5, first=0.3):
    return {"beats": [us(first + k * beat) for k in range(n)], "dur": us(first + n * beat)}


def test_bgm_starts_after_opening_and_runs_to_the_end():
    clips = _clips(("c1", 60), ("c9", 12, {"graphic": True}))
    plan = _plan(_named("P1", 10, "c1"), opening={"style": "fastcut"}, bgm=[{"path": "/m/a.mp3"}])
    _, track, _ = _lay(plan, clips, opening=clips["c9"])
    assert track["bgm_spans"] == [{"path": "/m/a.mp3", "start_us": us(12), "end_us": us(22), "src_us": 0,
                                   "gain": 0.2, "fade": 1.5}]


def test_bgm_changes_song_at_chapter():
    plan = _plan(_named("P1", 10, "c1"), _named("P2", 8, "c2", chapter="ch2"), chapters=("ch1", "ch2"),
                 bgm=[{"path": "/m/a.mp3", "gain": 0.3}, {"path": "/m/b.mp3", "from": "ch2", "anchor": 20}])
    _, track, report = _lay(plan, _clips(("c1", 60), ("c2", 60)))
    a, b = track["bgm_spans"]
    assert (a["start_us"], a["end_us"], a["gain"]) == (0, us(10), 0.3)
    assert (b["start_us"], b["end_us"], b["src_us"]) == (us(10), us(18), us(20))
    assert report["chapter_marks"][1][1:] == (us(10), ("b.mp3", us(20)))


def test_no_bgm_key_when_plan_has_no_bgm():
    _, track, _ = _lay(_plan(_named("P1", 10, "c1")), _clips(("c1", 60)))
    assert "bgm_spans" not in track and "opening" not in track and "voice" not in track


def test_unused_song_is_reported():
    plan = _plan(_named("P1", 10, "c1"), chapters=("ch1", "ch2"),
                 bgm=[{"path": "/m/a.mp3"}, {"path": "/m/b.mp3", "from": "ch2"}])
    _, _, report = _lay(plan, _clips(("c1", 60)))
    assert any("b.mp3 没用上" in w for w in report["warns"])


# ---------- 卡点 ----------

def _on(grid, t):
    return any(abs(t - g) <= 1 for g in grid)


def test_auto_visual_cuts_land_on_beats_and_end_on_a_bar():
    song = _song()
    plan = _plan(_auto("P1", "c1", "c2", "c3", dur=40), bgm=[{"path": "/m/a.mp3", "beatsync": True}])
    rows, track, report = _lay(plan, _clips(("c1", 90), ("c2", 90), ("c3", 90)), songs={"/m/a.mp3": song})
    span = track["bgm_spans"][0]
    assert span["src_us"] == us(0.3)                       # 从第一拍进
    beats = [b - span["src_us"] for b in song["beats"]]
    cuts = [r["start_us"] + r["dur_us"] for r in rows]
    assert all(_on(beats, c) for c in cuts)
    assert _on(beats[::4], cuts[-1]) and abs(cuts[-1] - us(40)) <= us(1.25)
    assert all(r["dur_us"] >= us(1.5) for r in rows)
    assert not any("没卡上" in w for w in report["warns"])
    _contiguous(rows, track["total_us"])


def test_named_visual_pieces_snap_to_beats():
    song = _song()
    plan = _plan(_named("P1", 9.3, "c1", "c2", "c3"), bgm=[{"path": "/m/a.mp3", "beatsync": True}])
    rows, track, _ = _lay(plan, _clips(("c1", 60), ("c2", 60), ("c3", 60)), songs={"/m/a.mp3": song})
    beats = [b - us(0.3) for b in song["beats"]]
    assert all(_on(beats, r["start_us"] + r["dur_us"]) for r in rows)
    assert track["total_us"] in (us(8), us(10))            # 段尾落在小节线（2s 一小节）上


def test_narration_after_snapped_visual_stays_in_sync():
    """卡点改了纯画面段的长度：后面的旁白、字幕、画面一起顺延，不会错位。"""
    song = _song()
    items = [_auto("P1", "c1", "c2", dur=21.3), _line("L1", 1, 4, visuals=[{"clip_id": "c3"}])]
    clips = lambda: _clips(("c1", 90), ("c2", 90), ("c3", 60))
    rows, track, _ = _lay(_plan(*items, bgm=[{"path": "/m/a.mp3", "beatsync": True}]), clips(),
                          songs={"/m/a.mp3": song})
    end = max(r["start_us"] + r["dur_us"] for r in rows if r["kind"] == "vis")
    assert end != us(21.3) and end % us(2) == 0
    narr = next(r for r in rows if r["kind"] == "narr")
    assert narr["start_us"] == end
    assert track["audio"][0]["start_us"] >= end and track["speech"][0][0] >= end
    assert track["subs"][0]["start_us"] == track["speech"][0][0]
    _contiguous(rows, track["total_us"])


def test_song_without_beatsync_does_not_snap():
    plan = _plan(_named("P1", 9.3, "c1", "c2", "c3"), bgm=[{"path": "/m/a.mp3"}])
    _, track, _ = _lay(plan, _clips(("c1", 60), ("c2", 60), ("c3", 60)), songs={})
    assert track["total_us"] == us(9.3)


def test_song_too_short_warns_and_stops_snapping():
    song = _song(n=20)                                     # 10 秒的歌
    plan = _plan(_named("P1", 8, "c1"), _named("P2", 9.3, "c2"), bgm=[{"path": "/m/a.mp3", "beatsync": True}])
    rows, track, report = _lay(plan, _clips(("c1", 60), ("c2", 60)), songs={"/m/a.mp3": song})
    assert any("a.mp3 不够长" in w for w in report["warns"])
    assert rows[-1]["dur_us"] == us(9.3)                   # 拍点用完了：保持原长


def test_load_songs_needs_analysis(tmp_path):
    song = tmp_path / "a.mp3"
    song.write_bytes(b"0")
    plan = _plan(_named("P1", 4, "c1"), bgm=[{"path": str(song), "beatsync": True}])
    with pytest.raises(ValueError, match="--analyze"):
        narrate.load_songs(str(tmp_path), plan)
    (tmp_path / "bgm_analysis.json").write_text(json.dumps([{"path": str(song), "dur_s": 10.0, "beats_s": [0.5, 1.0]}]))
    assert narrate.load_songs(str(tmp_path), plan) == {str(song): {"beats": [us(0.5), us(1.0)], "dur": us(10)}}
    with pytest.raises(ValueError, match="找不到 BGM"):
        narrate.load_songs(str(tmp_path), _plan(_named("P1", 4, "c1"), bgm=[{"path": "/nope.mp3"}]))


# ---------- 命令行 ----------

INV = ["clip_id", "path", "name", "folder", "duration_s", "width", "height", "fps", "has_audio", "rotation",
       "shot_time", "size_mb", "speech_score"]


def _work(tmp_path, plan, clips=(("c1", 60), ("c2", 60))):
    rows = [{"clip_id": c, "path": f"/x/{c}.mp4", "name": f"{c}.mp4", "folder": "x", "duration_s": d,
             "width": 1920, "height": 1080, "fps": 30, "has_audio": "True", "rotation": 0,
             "shot_time": f"2026-10-05T0{i}:00:00", "size_mb": 1, "speech_score": 0} for i, (c, d) in enumerate(clips)]
    write_csv(str(tmp_path / "inventory.csv"), rows, INV)
    (tmp_path / "narration_plan.json").write_text(json.dumps(plan, ensure_ascii=False))
    return str(tmp_path)


def test_main_without_narration_files(tmp_path, capsys):
    """只用原声的片子：没有旁白录音，也没有 narration_speech.json。"""
    plan = _plan(_live("V1", "c1", 10, 14), _auto("P1", "c2", dur=12), voice="live")
    W = _work(tmp_path, plan)
    assert main(["--work", W]) == 0
    out = capsys.readouterr().out
    assert "纯画面段 1 个" in out and "自动挑" in out
    track = json.loads((tmp_path / "narration_track.json").read_text())
    assert track["voice"] == "live" and track["audio"] == [] and len(track["live"]) == 1
    assert (tmp_path / "shots.csv").exists()


def test_main_still_needs_transcript_when_plan_has_lines(tmp_path, capsys):
    W = _work(tmp_path, _plan(_line("L1", 1, 3, visuals=[{"clip_id": "c1"}])))
    assert main(["--work", W, "--dry-run"]) == 1
    assert "narration_speech.json 不存在" in capsys.readouterr().err


def test_main_opening_from_orientation(tmp_path, capsys):
    plan = _plan(_named("P1", 6, "c1"), opening={"style": "fastcut"})
    W = _work(tmp_path, plan, clips=(("c1", 60), ("c9", 12)))
    assert main(["--work", W, "--dry-run"]) == 1
    assert "opening.py" in capsys.readouterr().err
    (tmp_path / "orientation.json").write_text(json.dumps({"clips": {"c9": {"graphic": True, "opening": True}}}))
    assert main(["--work", W, "--dry-run"]) == 0
    assert "快切开场 c9" in capsys.readouterr().out


def test_shots_never_shorter_than_min_shot_in_visual_segments():
    rows, _, _ = _lay(_plan(_auto("P1", "c1", "c2", dur=33), _named("P2", 7, "c1", "c2", "c1")),
                      _clips(("c1", 90), ("c2", 90)))
    assert all(r["dur_us"] >= MIN_SHOT for r in rows)
