"""opening.py：节拍表 → 时间线、越界检查、登记成素材（不依赖 ffmpeg）。"""
import pytest

import opening

INV = {
    "c001": {"clip_id": "c001", "path": "/v/a.mov", "duration_s": "2.265"},
    "c002": {"clip_id": "c002", "path": "/v/b.mp4", "duration_s": "20.0"},
    "c003": {"clip_id": "c003", "path": "/v/c.mp4", "duration_s": "12.0"},
    "c004": {"clip_id": "c004", "path": "/v/d.mp4", "duration_s": "15.7"},
}


def plan(**kw):
    p = {
        "bpm": 120,
        "shots": [
            {"clip": "c002", "in": 2.0, "beats": 2, "trans": "slideleft"},
            {"clip": "c003", "in": 3.0, "beats": 1},
            {"clip": "c002", "in": 9.0, "beats": 0.5, "fx": ["rot+"]},
            {"clip": "c003", "in": 6.0, "beats": 0.25, "fx": ["rot-", "hard"]},
        ],
        "black_beats": 1.5,
        "title": {"clip": "c002", "in": 12.0, "beats": 8, "text": "标题"},
    }
    p.update(kw)
    return p


def test_cuts_land_on_beats():
    tl = opening.build_timeline(plan())
    assert [s["f0"] for s in tl["shots"]] == [0, 30, 45, 53]
    assert [s["n"] for s in tl["shots"]] == [30, 15, 8, 3]   # 1/4 拍 = 3.75 帧，按绝对拍位取整，不累积漂移
    # 黑场从快切结束（3.75 拍 = 56 帧）到第 5.25 拍（79 帧），标题 8 拍 = 120 帧
    assert tl["black"] == {"f0": 56, "n": 23}
    assert (tl["title"]["f0"], tl["title"]["n"], tl["total_f"]) == (79, 120, 199)


def test_transition_splits_overlap_on_both_sides():
    s = opening.build_timeline(plan())["shots"]
    assert (s[0]["trans"], s[0]["post"], s[1]["pre"]) == (("slideleft", 8), 4, 4)
    assert s[1]["post"] == 0 and s[2]["pre"] == 0


def test_intro_shifts_everything_by_its_length():
    p = plan(intro={"clip": "c004", "in": 4.0, "out": 8.1, "subs": []})
    tl = opening.build_timeline(p)
    assert tl["t0f"] == 123
    assert tl["shots"][0]["f0"] == 123 and tl["black"]["f0"] == 123 + 56


@pytest.mark.parametrize("bad,msg", [
    ({"shots": [{"clip": "c002", "in": 2, "beats": 1}]}, "至少 3 个"),
    ({"shots": [{"clip": "c002", "in": 2, "beats": 0}, {"clip": "c002", "in": 4, "beats": 1},
                {"clip": "c002", "in": 6, "beats": 1}]}, "beats 要大于 0"),
    ({"shots": [{"clip": "c002", "in": 2, "beats": 1, "fx": ["slowmo"]}, {"clip": "c002", "in": 4, "beats": 1},
                {"clip": "c002", "in": 6, "beats": 1}]}, "不认识"),
    ({"shots": [{"clip": "c002", "in": 2, "beats": 0.125}, {"clip": "c002", "in": 4, "beats": 1},
                {"clip": "c002", "in": 6, "beats": 1}]}, "最短 3 帧"),
    ({"black_beats": 0.25}, "黑场至少"),
])
def test_bad_plans_explain_themselves(bad, msg):
    with pytest.raises(ValueError, match=msg):
        opening.build_timeline(plan(**bad))


@pytest.mark.parametrize("trans,msg", [("zoomin", "不认识"), (["slideleft", 7], "偶数"), (["slideleft", 20], "偶数")])
def test_bad_transitions(trans, msg):
    p = plan()
    p["shots"][0]["trans"] = trans
    with pytest.raises(ValueError, match=msg):
        opening.build_timeline(p)


def test_transition_longer_than_short_shot_rejected():
    p = plan()
    p["shots"][2]["trans"] = ["slideleft", 16]       # 后一镜只有 4 帧
    with pytest.raises(ValueError, match="放不下"):
        opening.build_timeline(p)


def test_check_flags_handle_past_clip_edges():
    p = plan()
    p["shots"][0] = {"clip": "c001", "in": 0.2, "beats": 2}      # 2.265s 的素材：余量从 -0.1s 取
    p["shots"][1] = {"clip": "c001", "in": 1.2, "beats": 2}      # 取到 1.2+1.0+0.3 = 2.5s
    _, errs = opening.check_plan(p, INV)
    assert any("入点太靠前" in e for e in errs)
    assert any("出点超出素材" in e for e in errs)


def test_check_flags_intro_past_max_out_and_subs_outside():
    p = plan(intro={"clip": "c004", "in": 4.0, "out": 8.9, "max_out": 8.6,
                    "subs": [{"text": "后面那句", "start": 9.0, "end": 10.0}]})
    _, errs = opening.check_plan(p, INV)
    assert any("max_out" in e for e in errs)
    assert any("后面那句" in e for e in errs)


def test_check_flags_unknown_clip():
    p = plan()
    p["title"]["clip"] = "c999"
    _, errs = opening.check_plan(p, INV)
    assert errs == ["标题镜头：素材 c999 不在 inventory.csv 里"]


def test_check_passes_good_plan():
    assert opening.check_plan(plan(), INV)[1] == []


def test_register_takes_next_free_id_and_is_idempotent(tmp_path):
    rows = [{"clip_id": "c001", "path": "/v/a.mov"}, {"clip_id": "c103", "path": "/v/z.mov"}]
    v = str(tmp_path / "x_快切开场_4K.mp4")
    row, cid = opening.register_rows(rows, v, 22.1, 3840, 2160)
    assert cid == "c104" and row["folder"] == "opening" and row["duration_s"] == "22.100"
    _, again = opening.register_rows(rows, v, 21.5, 3840, 2160)
    assert again == "c104" and len(rows) == 3 and rows[-1]["duration_s"] == "21.500"
