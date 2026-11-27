"""cover.py：小红书封面的解析、比例、版式和合成（不依赖 ffmpeg，图都用生成的色块）。"""
import pytest

import cover

INV = {"c018": {"clip_id": "c018", "path": "/v/a.mov", "duration_s": "8.5", "width": "3840", "height": "2160"}}


# ---------- 图的写法 ----------

def test_parse_clip_at_time():
    assert cover.parse_image("c018@4.2", INV, False) == {"path": "/v/a.mov", "t": 4.2, "clip_id": "c018", "badge": ""}


def test_parse_thumb_badge():
    assert cover.parse_image("c018@3:祸", INV, True)["badge"] == "祸"


def test_parse_file_with_badge(tmp_path):
    p = tmp_path / "日落@2x.jpg"
    p.write_bytes(b"x")
    r = cover.parse_image(f"{p}:福", INV, True)
    assert (r["path"], r["t"], r["badge"]) == (str(p), None, "福")


def test_parse_existing_file_wins_over_badge_split(tmp_path):
    """文件名本身以「:一个字」结尾时，整个路径存在就按文件算，不拆角标。"""
    p = tmp_path / "a:b"
    p.write_bytes(b"x")
    r = cover.parse_image(str(p), INV, True)
    assert (r["path"], r["badge"]) == (str(p), "")


@pytest.mark.parametrize("spec,msg", [
    ("c999@3", "inventory.csv 里没有素材 c999"),
    ("c018@99", "8.5"),
    ("c018@-1", "素材@秒数"),
    ("c018", "素材@秒数"),
    ("c018@abc", "素材@秒数"),
    ("c018@3:祸福", "一个字"),
])
def test_parse_errors(spec, msg):
    with pytest.raises(SystemExit, match=msg):
        cover.parse_image(spec, INV, True)


def test_parse_hero_takes_no_badge():
    with pytest.raises(SystemExit, match="素材@秒数"):
        cover.parse_image("c018@3:祸", INV, False)
