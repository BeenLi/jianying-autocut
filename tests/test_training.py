import os

import pytest

from training import check_config, cut_track, load_track, pace_s, plan_km, project, seg_bounds, seg_text, timeline

GPX = """<?xml version="1.0"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" xmlns:g="http://www.cluetrust.com/XML/GPXDATA/1/0"><trk><trkseg>
{pts}
</trkseg></trk></gpx>"""


def _gpx(tmp_path, n=12, step=1000, with_dist=True):
    """一条往东的假轨迹（不是谁的真实坐标）：每点隔 step 米，逐点写 distance 或不写。"""
    pts = []
    for i in range(n):
        ext = f"<extensions><g:distance>{i * step:.2f}</g:distance></extensions>" if with_dist else ""
        pts.append(f'<trkpt lat="0.0" lon="{i * step / 111195:.7f}"><ele>5</ele>{ext}</trkpt>')
    p = tmp_path / "t.gpx"
    p.write_text(GPX.format(pts="\n".join(pts)))
    return str(p)


CFG = {"title": "10KM 慢跑", "plan": [{"label": "慢跑", "km": 9, "pace": "6:30"}, {"label": "提速", "km": 1, "pace": "4'30"}]}


def test_pace_forms():
    assert pace_s("6:30") == pace_s("6'30") == pace_s("6'30\"") == pace_s(390) == 390
    with pytest.raises(ValueError, match="6'30"):
        pace_s("快")


def test_config_ok_and_errors():
    assert check_config(CFG) == []
    assert check_config({"title": "腿日", "sport": "strength", "plan": [{"label": "深蹲", "detail": "5×5 · 80kg"}]}) == []
    errs = check_config({"sport": "swim", "plan": [{"label": "慢跑", "pace": "快"}, {"km": 1}, {"label": "x"}], "where": 1})
    for why in ("不认识的键 where", "sport 只能是", "缺 title", "第 1 段：配速", "第 2 段缺 label", "第 3 段至少写"):
        assert any(why in e for e in errs), why


def test_seg_text_for_run_ride_and_strength():
    assert seg_text({"label": "慢跑", "km": 9, "pace": "6:30"}) == "9 km · 6'30\"/km"
    assert seg_text({"label": "巡航", "km": 40, "speed": 28}) == "40 km · 28 km/h"
    assert seg_text({"label": "深蹲", "detail": "5×5 · 80kg"}) == "5×5 · 80kg"


def test_gpx_cut_at_plan_distance(tmp_path):
    full = load_track(_gpx(tmp_path))                 # 11 km，跑完忘了停表
    assert plan_km(CFG) == 10
    cut = cut_track(full, plan_km(CFG))
    assert cut[-1][2] == 10000 and len(cut) == 11
    assert cut_track(full, None) is full and cut_track(full, 20) is full
    assert seg_bounds(CFG) == [(0.0, 9000.0), (9000.0, 10000.0)]
    assert seg_bounds({"plan": [{"label": "深蹲", "detail": "5×5"}]}) is None


def test_gpx_without_distance_uses_haversine(tmp_path):
    tr = load_track(_gpx(tmp_path, n=3, with_dist=False))
    assert abs(tr[-1][2] - 2000) < 5


def test_projection_keeps_aspect_and_fits_box():
    pts = project([(0, 0, 0), (0, 0.01, 0), (0.005, 0.01, 0)], (0, 0, 200, 200))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert min(xs) >= 0 and max(xs) <= 200 and abs((max(xs) - min(xs)) / (max(ys) - min(ys)) - 2) < 0.01


def test_timeline_plan_before_route_and_holds_at_end():
    tl = timeline(CFG)
    assert tl["rows"][-1] < tl["route"][0] < tl["route"][1] <= tl["dur"] - 1.5


def _font():
    for p in ["/System/Library/Fonts/Hiragino Sans GB.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if os.path.exists(p):
            return p
    pytest.skip("没有可用的字体")


@pytest.mark.parametrize("ratio,size", [("4:3", (1440, 1080)), ("3:4", (1242, 1656))])
def test_training_cover_has_date_venue_and_plan(tmp_path, ratio, size):
    from PIL import Image
    from training import make_cover
    cfg = dict(CFG, date="2026.12.07", venue="Park")
    img = make_cover(cfg, cut_track(load_track(_gpx(tmp_path)), 10), Image.new("RGB", (1920, 1080), (90, 120, 160)), ratio, _font())
    assert img.size == size
    x0, y0, x1 = __import__("training").cover_layout(ratio)["text"]
    assert img.getpixel((x0 + 5, y0 + 5)) != (90, 120, 160)          # 类别标签画在文字区左上
    with pytest.raises(SystemExit, match="太长"):
        make_cover(dict(cfg, title="很" * 40), None, Image.new("RGB", (1920, 1080)), ratio, _font())
