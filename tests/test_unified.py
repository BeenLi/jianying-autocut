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


def test_intro_animation_is_skipped_when_opening_leads():
    import fx
    cat = {"intro": {"渐显": {"member": "x", "resource_id": "1", "vip": False, "dur": 0.5}},
           "outro": {"渐隐": {"member": "x", "resource_id": "2", "vip": False, "dur": 0.5}}}
    clips = _clips(("c1", 60), ("c9", 12, {"graphic": True}))
    plan = _plan(_named("P1", 6, "c1"), opening={"style": "fastcut"}, intro={"type": "渐显"}, outro={"type": "渐隐"})
    rows, _, report = _lay(plan, clips, opening=clips["c9"])
    fxd, warns, _ = fx.compute_fx(plan, rows, report["srcs"], report["slots"], cat)
    assert "intro" not in fxd and fxd["outro"]["shot"] == 2
    assert any("快切开场" in w for w in warns)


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


def test_song_changes_inside_one_recording():
    """一个录音文件连着念两章：第二章的那一句接在同一块旁白里，也要在它开口前换歌。"""
    plan = _plan(_line("L1", 1, 3, visuals=[{"clip_id": "c1"}]),
                 _line("L2", 3.5, 6, chapter="ch2", visuals=[{"clip_id": "c2"}]), chapters=("ch1", "ch2"),
                 bgm=[{"path": "/m/a.mp3"}, {"path": "/m/b.mp3", "from": "ch2"}])
    _, track, report = _lay(plan, _clips(("c1", 60), ("c2", 60)))
    a, b = track["bgm_spans"]
    mouth2 = track["speech"][1][0]
    assert a["end_us"] == b["start_us"] == mouth2 - us(0.3) and b["end_us"] == track["total_us"]
    assert not any("没用上" in w for w in report["warns"])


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


# ---------- build.py ----------

def test_span_segments_loops_from_entry_point_and_fixes_short_tail():
    import build
    assert build.span_segments(us(100), {"start_us": us(12), "end_us": us(40), "src_us": us(5)}) == \
        [(us(12), us(5), us(28))]
    # 歌只剩 10s：放完回到进歌的位置循环；最后 0.5s 的尾巴向前借成 1s
    segs = build.span_segments(us(15), {"start_us": 0, "end_us": us(20.5), "src_us": us(5)})
    assert segs == [(0, us(5), us(10)), (us(10), us(5), us(9.5)), (us(19.5), us(5), us(1))]
    assert sum(d for _, _, d in segs) == us(20.5)


def test_default_spans_start_after_opening():
    import build

    class M:
        def __init__(self, d):
            self.duration = d
    bgms = [{"path": "/m/a.mp3", "gain": 0.2, "fade": 1.5}, {"path": "/m/b.mp3", "gain": 0.1, "fade": 2}]
    spans = build.default_spans(bgms, [M(us(100)), M(us(300))], us(12), us(52))
    assert [(s["start_us"], s["end_us"]) for s in spans] == [(us(12), us(22)), (us(22), us(52))]
    assert spans[1]["gain"] == 0.1 and spans[0]["src_us"] == 0


def _build_work(tmp_path, kinds, track_extra):
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    (drafts / "root_meta_info.json").write_text(json.dumps(
        {"all_draft_store": [{"draft_name": "x", "draft_new_version": "164.0.0", "tm_draft_modified": 1}]}))
    work = tmp_path / "work"
    work.mkdir()
    inv, rows, t = [], [], 0
    for k, kind in enumerate(kinds, 1):
        media = tmp_path / f"m{k}.mp4"
        media.write_bytes(b"0")
        inv.append({"clip_id": f"c{k:03d}", "path": str(media), "name": media.name, "folder": "w", "duration_s": 30,
                    "width": 1920, "height": 1080, "fps": 30, "has_audio": "True", "rotation": 0,
                    "shot_time": "2026", "size_mb": 1, "speech_score": 0})
        rows.append({"idx": k, "chapter": 1, "chapter_title": "出发", "chapter_function": "", "kind": kind,
                     "name": media.name, "source": str(media), "in_s": 1, "dur_s": 5, "start_s": t / US,
                     "in_us": us(1), "dur_us": us(5), "start_us": t, "score": 0.5, "mute": ""})
        t += us(5)
    write_csv(str(work / "inventory.csv"), inv, INV)
    write_csv(str(work / "shots.csv"), rows, list(rows[0]))
    track = {"audio": [], "subs": [], "speech": [], "live": [], "bgm": [], "total_us": t, **track_extra}
    (work / "narration_track.json").write_text(json.dumps(track))
    return drafts, work


def _build(monkeypatch, drafts, work, *extra):
    import sys

    import build
    monkeypatch.setattr(build, "jianying_running", lambda: False)
    monkeypatch.setattr(sys, "argv", ["build.py", "--work", str(work), "--name", "片", "--drafts-dir", str(drafts),
                                      "--narration", str(work / "narration_track.json"), *extra])
    build.main()
    return json.load(open(drafts / "片" / "draft_info.json"))


def test_build_without_any_narration_files(tmp_path, monkeypatch, capsys):
    """不配人声的片子：没有 narration_speech.json 也能生成；开场 1.0，纯画面段没有 BGM 时原声 1.0。"""
    drafts, work = _build_work(tmp_path, ["opening", "vis", "vis"],
                               {"voice": "none", "opening": {"clip_id": "c001", "dur_us": us(5)}})
    d = _build(monkeypatch, drafts, work)
    video = [t for t in d["tracks"] if t["type"] == "video"][0]["segments"]
    assert [s["volume"] for s in video] == [1.0, 1.0, 1.0]
    assert [t for t in d["tracks"] if t.get("name") == "旁白"][0]["segments"] == []
    assert "✓" in capsys.readouterr().out


def test_build_refuses_tts_track(tmp_path, monkeypatch):
    drafts, work = _build_work(tmp_path, ["vis"], {"voice": "tts"})
    with pytest.raises(SystemExit, match="还不支持"):
        _build(monkeypatch, drafts, work)


def test_build_rejects_bgm_flag_when_plan_already_has_bgm(tmp_path, monkeypatch):
    song = tmp_path / "a.mp3"
    song.write_bytes(b"0")
    drafts, work = _build_work(tmp_path, ["vis"], {"bgm_spans": [
        {"path": str(song), "start_us": 0, "end_us": us(5), "src_us": 0, "gain": 0.2, "fade": 1.5}]})
    with pytest.raises(SystemExit, match="二选一"):
        _build(monkeypatch, drafts, work, "--bgm", str(song))


def test_verify_flags_bgm_over_the_opening(tmp_path, monkeypatch):
    import build
    drafts, work = _build_work(tmp_path, ["opening", "vis"], {"opening": {"clip_id": "c001", "dur_us": us(5)}})
    _build(monkeypatch, drafts, work)
    path = drafts / "片" / "draft_info.json"
    d = json.load(open(path))
    d["tracks"].append({"type": "audio", "name": "BGM", "segments": [
        {"target_timerange": {"start": us(2), "duration": us(8)}, "extra_material_refs": []}]})
    json.dump(d, open(path, "w"))
    from common import read_csv
    shots = read_csv(str(work / "shots.csv"))
    errs, _ = build.verify(str(drafts / "片"), shots, {"new_version": "164.0.0"}, 1, 0, bgm_from=us(5))
    assert any("压在快切开场上" in e for e in errs)
    errs, _ = build.verify(str(drafts / "片"), shots, {"new_version": "164.0.0"}, 1, 0, bgm_from=us(2))
    assert not any("快切开场" in e for e in errs)


# ---------- 本地文件为准：确认状态、环境声、试排结果、录音对上旁白稿 ----------

def test_ambient_live_is_not_treated_as_speech():
    clips = _clips(("c1", 60), ("c2", 60))
    plan = _plan(_live("V1", "c1", 10, 14, ambient=True), _live("V2", "c2", 5, 9))
    rows, track, _ = _lay(plan, clips, speech={"c1": [{"start": 11, "end": 12, "text": "零星的话"}],
                                                "c2": [{"start": 6, "end": 8, "text": "到了"}]})
    assert [r["kind"] for r in rows] == ["amb", "live"]
    assert [l["clip_id"] for l in track["live"]] == ["c2"]            # 环境声不测人声响度
    assert len(track["speech"]) == 1 and track["speech"][0][0] >= rows[1]["start_us"]


def test_ambient_is_allowed_without_voice_and_validated():
    assert _errs(_plan(_live("V1", "c1", 1, 3, ambient=True), voice="none")) == []
    assert any("ambient" in e for e in _errs(_plan(dict(_named("P1", 4, "c1"), ambient=True))))
    assert any("ambient" in e for e in _errs(_plan(_live("V1", "c1", 1, 3, ambient="yes"))))


def test_unrecorded_line_is_an_error_until_recorded():
    line = {"id": "L1", "type": "line", "chapter": "ch1", "text": "还没录", "visuals": []}
    assert any("L1：这句旁白还没录" in e for e in _errs(_plan(line)))
    assert _errs(_plan(dict(line, skip=True), _named("P1", 4, "c1"))) == []


def test_effective_plan_drops_null_and_unconfirmed_effects():
    plan = _plan(dict(_named("P1", 4, "c1"), transition=None, effect={"type": "光", "confirmed": False}),
                 dict(_line("L1", 1, 3, visuals=[{"clip_id": "c1", "filter": {"type": "复古", "confirmed": True}},
                                                 {"clip_id": "c2", "filter": None}]),
                      transition={"type": "叠化", "dur": 0.5}),
                 intro={"type": "渐显", "confirmed": False}, outro={"type": "渐隐", "confirmed": True})
    out, notes = narrate.effective_plan(plan)
    p1, l1 = out["items"]
    assert "transition" not in p1 and "effect" not in p1
    assert l1["transition"] == {"type": "叠化", "dur": 0.5}
    assert l1["visuals"] == [{"clip_id": "c1", "filter": {"type": "复古"}}, {"clip_id": "c2"}]
    assert "intro" not in out and out["outro"] == {"type": "渐隐"}
    assert len(notes) == 2 and any("P1：特效 光 还没确认" in n for n in notes) and any("片头 渐显 还没确认" in n for n in notes)
    assert plan["items"][0]["effect"]["confirmed"] is False           # 入参不被改


def test_main_stops_on_unconfirmed_items_and_writes_trial(tmp_path, capsys):
    plan = _plan(dict(_live("V1", "c1", 10, 14), confirmed=True), dict(_auto("P1", "c2", dur=12), confirmed=False), voice="live")
    W = _work(tmp_path, plan)
    assert main(["--work", W, "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "待确认 1 项：P1" in out and not (tmp_path / "shots.csv").exists()
    trial = json.loads((tmp_path / "narration_trial.json").read_text())
    assert trial["shots"] >= 2 and trial["items"]["P1"]["dur_s"] == 12 and trial["items"]["P1"]["picked"][0]["clip_id"] == "c2"
    assert "picked" not in trial["items"]["V1"]
    assert main(["--work", W]) == 1
    assert "还有 1 项没确认：P1" in capsys.readouterr().err and not (tmp_path / "shots.csv").exists()
    assert main(["--work", W, "--allow-unconfirmed"]) == 0 and (tmp_path / "shots.csv").exists()


def test_merge_draft_fills_recordings_into_the_written_script():
    plan = {"files": {}, "chapters": [{"id": "ch1", "title": "出发"}],
            "items": [{"id": "V1", "type": "live", "chapter": "ch1", "clip_id": "c1", "start": 1, "end": 3},
                      {"id": "L1", "type": "line", "chapter": "ch1", "text": "凌晨四点我们从山脚出发", "confirmed": True,
                       "visuals": [{"clip_id": "c2"}]},
                      {"id": "L2", "type": "line", "chapter": "ch1", "text": "一路往上爬到了山顶", "visuals": []},
                      {"id": "L3", "type": "line", "chapter": "ch1", "text": "这一句最后没有录", "visuals": []}]}
    speech = {"files": {"n1": "/v/1.m4a"}, "durations": {"n1": 30},
              "lines": {"n1": [{"start": 1.0, "end": 4.0, "text": "凌晨四点我们从山脚出发"},
                               {"start": 5.0, "end": 6.0, "text": "今天天气不错啊"},
                               {"start": 7.0, "end": 10.0, "text": "一路往上爬到了山顶"}]}}
    new, missing = narrate.merge_draft(plan, speech)
    by = {it["id"]: it for it in new["items"]}
    assert missing == ["L3"] and new["files"] == {"n1": "/v/1.m4a"}
    assert (by["L1"]["file"], by["L1"]["start"], by["L1"]["end"]) == ("n1", 1.0, 4.0)
    assert by["L1"]["visuals"] == [{"clip_id": "c2"}] and by["L1"]["confirmed"] is True      # 画面和确认状态不动
    assert by["L2"]["file"] == "n1" and "file" not in by["L3"]
    ids = [it["id"] for it in new["items"]]
    assert ids[:2] == ["V1", "L1"] and ids.index("X01") == ids.index("L1") + 1 and by["X01"]["skip"] is True
    assert "file" not in plan["items"][1]


def test_merge_draft_second_run_is_a_noop_and_follows_renumbered_files():
    plan = {"files": {}, "chapters": [{"id": "ch1", "title": "出发"}],
            "items": [{"id": "L1", "type": "line", "chapter": "ch1", "text": "凌晨四点我们从山脚出发", "visuals": []},
                      {"id": "L2", "type": "line", "chapter": "ch1", "text": "天黑以后我们走到了终点", "visuals": []}]}
    first = {"files": {"n1": "/v/2 出发.m4a"}, "durations": {"n1": 30},
             "lines": {"n1": [{"start": 1.0, "end": 4.0, "text": "凌晨四点我们从山脚出发"},
                              {"start": 5.0, "end": 6.0, "text": "今天天气不错啊"}]}}
    once, missing = narrate.merge_draft(plan, first)
    assert missing == ["L2"] and [it["id"] for it in once["items"]] == ["L1", "X01", "L2"]
    again, missing = narrate.merge_draft(once, first)
    assert again == once and missing == ["L2"]                 # 再跑一遍：不会把对上过的、跳过的再插一次
    # 第二批录音到了，文件名排在前面，编号挪位：n1 变成新文件，原来的变成 n2
    second = {"files": {"n1": "/v/1 终点.m4a", "n2": "/v/2 出发.m4a"}, "durations": {"n1": 20, "n2": 30},
              "lines": {"n1": [{"start": 0.5, "end": 3.5, "text": "天黑以后我们走到了终点"}], "n2": first["lines"]["n1"]}}
    done, missing = narrate.merge_draft(once, second)
    by = {it["id"]: it for it in done["items"]}
    assert missing == [] and [it["id"] for it in done["items"]] == ["L1", "X01", "L2"]
    assert done["files"] == second["files"]
    assert (by["L1"]["file"], by["L1"]["start"]) == ("n2", 1.0) and by["X01"]["file"] == "n2"
    assert (by["L2"]["file"], by["L2"]["start"], by["L2"]["end"]) == ("n1", 0.5, 3.5)


def test_build_gives_ambient_live_the_ambient_volume_not_voice_gain(tmp_path, monkeypatch):
    """环境声的原声段：有 BGM 时 0.6，不按人声去测、去提响度（原来会被放大好几倍）。"""
    import wave

    import build
    import loudness
    song = tmp_path / "bgm.wav"
    with wave.open(str(song), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000 * 12)
    drafts, work = _build_work(tmp_path, ["amb", "vis", "live"], {"bgm_spans": [
        {"path": str(song), "start_us": 0, "end_us": us(15), "src_us": 0, "gain": 0.2, "fade": 1.0}]})
    track = json.loads((work / "narration_track.json").read_text())
    track.update(live=[{"start_us": us(10), "dur_us": us(5), "clip_id": "c003", "src_us": us(1)}], speech=[[us(11), us(2)]])
    (work / "narration_track.json").write_text(json.dumps(track))
    measured = []

    def fake(path, start=None, end=None):
        measured.append(path)
        return {"i": -30.0, "tp": -12.0, "short": [(t / 10, -30.0) for t in range(0, 300)]}
    monkeypatch.setattr(loudness, "measure", fake)
    d = _build(monkeypatch, drafts, work)
    video = [t for t in d["tracks"] if t["type"] == "video"][0]["segments"]
    assert video[0]["volume"] == build.AMBIENT == 0.6 and video[1]["volume"] == 0.6
    assert video[2]["volume"] > 1.0                              # 真正有人说话的原声段才按人声提
    assert not any(p.endswith("m1.mp4") for p in measured)       # 环境声那段素材没有被拿去测人声


# ---------- 同框（画中画）：分屏、小窗 ----------

def test_pip_geometry_split_and_window():
    from common import crop_to_cell, place_in_cell, split_cells, window_cell
    main, second = split_cells("right")                     # 第二段在右，主画面在左
    assert main == (0.25, 0.5, 0.5, 1.0) and second == (0.75, 0.5, 0.5, 1.0)
    assert split_cells("left") == (second, main)
    assert split_cells("bottom") == ((0.5, 0.25, 1.0, 0.5), (0.5, 0.75, 1.0, 0.5))
    # 横屏素材进左右分屏的半格：裁左右，留中间一半；取景 0.3 时往左偏，贴边时夹回画面里
    assert crop_to_cell(3840, 2160, 1920, 2160) == (0.25, 0.75, 0.0, 1.0)
    x0, x1, _, _ = crop_to_cell(3840, 2160, 1920, 2160, 0.3)
    assert abs(x0 - 0.05) < 1e-9 and abs(x1 - 0.55) < 1e-9
    assert crop_to_cell(3840, 2160, 1920, 2160, 0.0) == (0.0, 0.5, 0.0, 1.0)
    # 竖拍素材（9:16）进半格（8:9）：裁上下
    x0, x1, y0, y1 = crop_to_cell(2160, 3840, 1920, 2160)
    assert (x0, x1) == (0.0, 1.0) and abs((y1 - y0) - 0.6328125) < 1e-6 and abs((y0 + y1) / 2 - 0.5) < 1e-9
    # 摆放：半幅素材缩放 1.0 正好占半个画面；位置 ±0.5（和剪映里实测对的那一版一致）
    assert place_in_cell(3840, 2160, (0.25, 0.75, 0.0, 1.0), second, 3840, 2160) == (1.0, 0.5, 0.0)
    assert place_in_cell(3840, 2160, (0.25, 0.75, 0.0, 1.0), main, 3840, 2160) == (1.0, -0.5, 0.0)
    cell = window_cell(3840, 2160, "br", 0.3, 3840, 2160)
    sc, tx, ty = place_in_cell(3840, 2160, (0.0, 1.0, 0.0, 1.0), cell, 3840, 2160)
    assert abs(sc - 0.3) < 1e-9 and abs(tx - 0.64) < 1e-9 and abs(ty + 0.64) < 1e-9
    assert window_cell(3840, 2160, "tl", 0.3, 3840, 2160)[:2] == (0.18, 0.18)


def test_pip_validation():
    ok = dict(_named("P1", 4, "c1"), pip={"layout": "split", "side": "right", "clip_id": "c2", "at": 3, "focus": 0.3})
    assert _errs(_plan(ok)) == []
    assert _errs(_plan(dict(_named("P1", 4, "c1"), pip={"layout": "window", "corner": "br", "clip_id": "c2"}))) == []
    bad = [({"layout": "split", "clip_id": "c2"}, "分屏要写 side"), ({"layout": "window", "corner": "mid", "clip_id": "c2"}, "小窗要写 corner"),
           ({"layout": "split", "side": "right", "clip_id": "c9"}, "同框的素材 c9 不在"), ({"layout": "grid", "clip_id": "c2"}, "layout 只能是"),
           ({"layout": "split", "side": "right", "clip_id": "c2", "at": 999}, "at 要是素材 c2 内的秒数"),
           ({"layout": "split", "side": "right", "clip_id": "c2", "focus": 2}, "focus 要在 0–1"),
           ({"layout": "window", "corner": "br", "clip_id": "c2", "size": 0.9}, "0.1–0.6"),
           ({"layout": "split", "side": "right", "clip_id": "c2", "speed": 0.5}, "不认识的键 speed")]
    for pip, why in bad:
        assert any(why in e for e in _errs(_plan(dict(_named("P1", 4, "c1"), pip=pip)))), why


def test_pip_lands_in_track_for_the_whole_item():
    clips = _clips(("c1", 60), ("c2", 60), ("c3", 60))
    plan = _plan(_named("P0", 4, "c3"),
                 dict(_named("P1", 6, "c1"), pip={"layout": "split", "side": "right", "clip_id": "c2", "at": 12, "focus": 0.3}),
                 dict(_live("V1", "c3", 20, 25), pip={"layout": "window", "corner": "br", "size": 0.25, "clip_id": "c2", "at": 30, "audio": True}))
    rows, track, _ = _lay(plan, clips)
    a, b = track["pip"]
    assert a == {"item": "P1", "start_us": us(4), "dur_us": us(6), "src_us": us(12), "layout": "split", "side": "right",
                 "clip_id": "c2", "focus": 0.3}
    assert (b["item"], b["start_us"], b["src_us"], b["corner"], b["audio"]) == ("V1", us(10), us(30), "br", True)
    assert b["dur_us"] == track["total_us"] - us(10)
    assert "pip" not in _lay(_plan(_named("P0", 4, "c3")), _clips(("c3", 60)))[1]


def test_pip_clip_too_short_is_an_error_not_a_freeze():
    clips = _clips(("c1", 60), ("c2", 10))
    plan = _plan(dict(_named("P1", 8, "c1"), pip={"layout": "split", "side": "left", "clip_id": "c2", "at": 5}))
    with pytest.raises(ValueError, match="P1：同框的素材 c2 从 5s 起只剩 5.0s"):
        _lay(plan, clips)


def test_caption_validation():
    assert _errs(_plan(dict(_named("P1", 4, "c1"), caption="热身 · 动态拉伸"))) == []
    assert _errs(_plan(dict(_live("V1", "c1", 2, 6), caption={"text": "第 9 公里", "at": 1, "dur": 2}))) == []
    for cap, why in [({"at": 1}, "caption 缺 text"), ({"text": "x", "at": -1}, "at 要是不小于 0"),
                     ({"text": "x", "dur": 0.5}, "dur 至少 1 秒"), ({"text": "x", "pos": "top"}, "不认识的键 pos"),
                     (3, "caption 要写成一句话")]:
        assert any(why in e for e in _errs(_plan(dict(_named("P1", 4, "c1"), caption=cap)))), why


def test_caption_lands_in_track_after_layout():
    clips = _clips(("c1", 60), ("c2", 60), ("c3", 60))
    plan = _plan(_named("P0", 4, "c3"),
                 dict(_named("P1", 10, "c1"), caption="慢跑 9 公里"),
                 dict(_live("V1", "c2", 20, 25), caption={"text": "最后 1 公里", "at": 1, "dur": 2}))
    _, track, _ = _lay(plan, clips)
    a, b = track["captions"]
    assert a == {"item": "P1", "start_us": us(4), "dur_us": us(6), "text": "慢跑 9 公里"}     # 不写 dur：最多 6 秒
    assert b == {"item": "V1", "start_us": us(15), "dur_us": us(2), "text": "最后 1 公里"}
    with pytest.raises(ValueError, match="P1：说明文字从第 9.5s 起"):
        _lay(_plan(dict(_named("P1", 10, "c1"), caption={"text": "x", "at": 9.5})), clips)
    assert "captions" not in _lay(_plan(_named("P0", 4, "c3")), _clips(("c3", 60)))[1]


def test_build_caption_gets_its_own_text_track(tmp_path, monkeypatch):
    drafts, work = _build_work(tmp_path, ["vis", "vis", "vis"], {})
    track = json.loads((work / "narration_track.json").read_text())
    track["captions"] = [{"item": "P1", "start_us": us(1), "dur_us": us(3), "text": "热身 · 动态拉伸"}]
    (work / "narration_track.json").write_text(json.dumps(track, ensure_ascii=False))
    d = _build(monkeypatch, drafts, work)
    caps = [t for t in d["tracks"] if t.get("name") == "说明文字"]
    assert len(caps) == 1 and caps[0]["type"] == "text"
    seg = caps[0]["segments"][0]
    assert seg["target_timerange"] == {"start": us(1), "duration": us(3)}
    assert seg["clip"]["transform"]["y"] > 0.5                  # 画面上方，不和底部字幕抢位置
    assert "热身 · 动态拉伸" in json.dumps(d["materials"]["texts"], ensure_ascii=False)


def test_build_split_screen_crops_both_halves_and_adds_a_track(tmp_path, monkeypatch):
    drafts, work = _build_work(tmp_path, ["vis", "vis", "vis"], {})
    track = json.loads((work / "narration_track.json").read_text())
    track["pip"] = [{"item": "P1", "start_us": us(5), "dur_us": us(5), "src_us": us(2), "layout": "split", "side": "right",
                     "clip_id": "c003", "focus": 0.3},
                    {"item": "P2", "start_us": us(10), "dur_us": us(5), "src_us": us(4), "layout": "window", "corner": "br",
                     "size": 0.3, "clip_id": "c001", "audio": True}]
    (work / "narration_track.json").write_text(json.dumps(track))
    d = _build(monkeypatch, drafts, work)
    video = [t for t in d["tracks"] if t["type"] == "video"]
    assert [t["name"] for t in video] == ["主轨", "同框"]
    main, pip = video[0]["segments"], video[1]["segments"]
    mats = {m["id"]: m for m in d["materials"]["videos"]}
    # 第 2 个镜头在分屏里：主画面裁成中间一半，放左边；第 1、3 个镜头不动
    assert mats[main[1]["material_id"]]["crop"]["upper_left_x"] == 0.25 and mats[main[1]["material_id"]]["crop"]["upper_right_x"] == 0.75
    assert main[1]["clip"]["transform"]["x"] == -0.5 and main[1]["clip"]["scale"]["x"] == 1.0
    assert mats[main[0]["material_id"]]["crop"]["upper_right_x"] == 1.0 and main[0]["clip"]["transform"]["x"] == 0.0
    assert main[2]["clip"]["transform"]["x"] == 0.0 and main[2]["clip"]["scale"]["x"] == 1.0
    # 第二段：取景 0.3 → 裁 0.05–0.55，放右边，没有声音
    c = mats[pip[0]["material_id"]]["crop"]
    assert abs(c["upper_left_x"] - 0.05) < 1e-6 and abs(c["upper_right_x"] - 0.55) < 1e-6 and c["lower_left_y"] == 1.0
    assert pip[0]["clip"]["transform"]["x"] == 0.5 and pip[0]["volume"] == 0.0
    assert pip[0]["target_timerange"] == {"start": us(5), "duration": us(5)} and pip[0]["source_timerange"]["start"] == us(2)
    # 小窗：不裁，缩到 30% 放右下角，带声音
    assert abs(pip[1]["clip"]["scale"]["x"] - 0.3) < 1e-9 and abs(pip[1]["clip"]["transform"]["x"] - 0.64) < 1e-9
    assert abs(pip[1]["clip"]["transform"]["y"] + 0.64) < 1e-9 and pip[1]["volume"] == 1.0
    assert mats[pip[1]["material_id"]]["crop"]["upper_right_x"] == 1.0
    assert mats[pip[1]["material_id"]]["path"] == mats[main[0]["material_id"]]["path"]      # 同一段素材，两种裁法各一个素材对象


def test_build_refuses_pip_clip_missing_from_inventory(tmp_path, monkeypatch):
    drafts, work = _build_work(tmp_path, ["vis"], {"pip": [{"item": "P1", "start_us": 0, "dur_us": us(5), "src_us": 0,
                                                            "layout": "window", "corner": "br", "clip_id": "c099"}]})
    with pytest.raises(SystemExit, match="同框用到的素材不在 inventory.csv 里：c099"):
        _build(monkeypatch, drafts, work)
