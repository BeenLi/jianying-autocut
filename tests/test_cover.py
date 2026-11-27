"""cover.py：小红书封面的解析、比例、版式和合成（不依赖 ffmpeg，图都用生成的色块）。"""
import os

import pytest
from PIL import Image

import cover
from common import write_csv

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


# ---------- 比例和输出路径 ----------

def test_main_aspect_weighted_by_duration():
    inv = {"/a": {"width": "1920", "height": "1080"}, "/b": {"width": "1080", "height": "1920"}}
    shots = [{"source": "/a", "dur_us": "3000000"}, {"source": "/b", "dur_us": "5000000"}]
    assert cover.main_aspect(shots, inv) == 0.56


@pytest.mark.parametrize("aspect,want", [(1.78, "4:3"), (0.56, "3:4"), (1.33, "4:3"), (0.75, "3:4"), (1.0, "3:4")])
def test_cover_ratio(aspect, want):
    assert cover.cover_ratio(aspect) == want


def test_resolve_ratio_needs_shots(tmp_path):
    with pytest.raises(SystemExit, match="--ratio"):
        cover.resolve_ratio("auto", str(tmp_path), {})
    assert cover.resolve_ratio("3:4", str(tmp_path), {}) == "3:4"


def test_resolve_ratio_reads_shots(tmp_path):
    inv = {"c001": {"clip_id": "c001", "path": "/b", "width": "1080", "height": "1920"}}
    write_csv(str(tmp_path / "shots.csv"), [{"source": "/b", "dur_us": "5000000"}], ["source", "dur_us"])
    assert cover.resolve_ratio("auto", str(tmp_path), inv) == "3:4"


def test_default_out_from_derived_dir():
    assert cover.default_out("/m/视频/_autocut/_build_lut", "枸杞岛骑行", "因祸得福", "4:3") == \
        "/m/视频/封面/枸杞岛骑行-因祸得福-小红书4x3.png"
    assert cover.default_out("/m/_autocut", "标题", "", "3:4") == "/m/封面/标题-小红书3x4.png"
    assert cover.default_out("/m/work/", "标题", "", "3:4") == "/m/封面/标题-小红书3x4.png"


def test_default_out_strips_path_separators():
    assert cover.default_out("/m/_autocut", "A/B", "", "4:3") == "/m/封面/A B-小红书4x3.png"


# ---------- 版式和合成 ----------

@pytest.fixture
def font():
    if not os.path.exists(cover.DEFAULT_FONT):
        pytest.skip("没有系统中文字体（不是 macOS）")
    return cover.DEFAULT_FONT


@pytest.mark.parametrize("ratio", ["4:3", "3:4"])
@pytest.mark.parametrize("n", [0, 1, 2, 3])
def test_layout_inside_canvas_no_overlap(ratio, n):
    W, H = cover.SIZES[ratio]
    hero, thumbs = cover.layout(ratio, n)
    boxes = [hero] + thumbs
    assert len(thumbs) == n
    for x, y, w, h in boxes:
        assert x >= 16 and y >= 16 and x + w <= W - 16 and y + h <= H - 16 and w > 0 and h > 0
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


def test_layout_hero_fills_without_thumbs():
    assert cover.layout("4:3", 0)[0] == (16, 16, 1408, 1048)
    assert cover.layout("3:4", 0)[0] == (16, 16, 1210, 1624)


def test_layout_thumbs_fill_the_strip():
    """小图把侧栏 / 底栏占满：1 张时是一整条，3 张时等分。"""
    hero, thumbs = cover.layout("4:3", 3)
    assert hero == (16, 16, 980, 1048)
    assert thumbs[0][1] == 16 and thumbs[-1][1] + thumbs[-1][3] == 1080 - 16
    hero, thumbs = cover.layout("3:4", 1)
    assert hero == (16, 16, 1210, 960) and thumbs == [(16, 992, 1210, 648)]


def test_fit_font_shrinks_long_title(font):
    assert cover.fit_font(font, "枸杞岛骑行", 164, 900).size == 164
    long = "一个特别特别特别长的标题十六个字"
    f = cover.fit_font(font, long, 164, 900)
    assert f.size < 164 and f.getlength(long) <= 900


@pytest.mark.parametrize("ratio", ["4:3", "3:4"])
def test_compose_size_and_regions(ratio, font):
    hero = Image.new("RGB", (3840, 2160), (0, 120, 200))
    thumbs = [(Image.new("RGB", (720, 1280), (200, 0, 0)), "祸"), (Image.new("RGB", (800, 600), (0, 200, 0)), "")]
    img = cover.compose(ratio, hero, thumbs, "枸杞岛骑行", "因祸得福", "Vlog", font)
    assert img.size == cover.SIZES[ratio] and img.mode == "RGB"
    assert img.getpixel((2, 2)) == (246, 240, 225)                           # 纸色边
    hb, tb = cover.layout(ratio, 2)
    assert img.getpixel((hb[0] + hb[2] // 2, hb[1] + 40)) == (0, 120, 200)   # 主图顶部没被压暗
    assert img.getpixel((tb[1][0] + 30, tb[1][1] + 30)) == (0, 200, 0)       # 第二张小图


def test_compose_draws_text_and_badge(font):
    """标题区有白字、副标题区有黄字、带角标的小图右下角有印章；没给的就不画。"""
    blue, red = (0, 120, 200), (200, 0, 0)
    args = ("4:3", Image.new("RGB", (1600, 900), blue), [(Image.new("RGB", (400, 400), red), "福")])
    full = cover.compose(*args, "枸杞岛骑行", "因祸得福", "Vlog", font)
    bare = cover.compose("4:3", args[1], [(args[2][0][0], "")], "枸杞岛骑行", "", "", font)
    hb, (tb,) = cover.layout("4:3", 1)
    lower = (hb[0], hb[1] + hb[3] // 2, hb[0] + hb[2], hb[1] + hb[3])
    colors = lambda im, box: {c for _, c in im.crop(box).getcolors(1 << 24)}
    assert (255, 255, 255) in colors(full, lower) and (255, 210, 63) in colors(full, lower)
    assert (255, 210, 63) not in colors(bare, lower)
    corner = (tb[0] + tb[2] - 150, tb[1] + tb[3] - 150, tb[0] + tb[2] - 20, tb[1] + tb[3] - 20)   # 避开圆角
    assert len(colors(full, corner)) > 1 and colors(bare, corner) == {red}


def test_compose_long_title_stays_inside_hero(font):
    """标题再长也不画到主图框外：主图右侧的缝隙和小图区保持原样。"""
    img = cover.compose("4:3", Image.new("RGB", (1600, 900), (0, 120, 200)),
                        [(Image.new("RGB", (400, 400), (200, 0, 0)), "")],
                        "一个特别特别特别长的标题十六个字", "副标题也特别特别特别长十四字", "", font)
    hb, (tb,) = cover.layout("4:3", 1)
    assert {c for _, c in img.crop((hb[0] + hb[2], 0, tb[0], 1080)).getcolors()} == {(246, 240, 225)}
    assert {c for _, c in img.crop((tb[0] + 20, tb[1] + 20, tb[0] + tb[2] - 20, tb[1] + tb[3] - 20)).getcolors()} == {(200, 0, 0)}


# ---------- 命令行（全用图片文件，不碰 ffmpeg） ----------

def _work(tmp_path):
    w = tmp_path / "素材" / "_autocut"
    w.mkdir(parents=True)
    write_csv(str(w / "inventory.csv"), [], ["clip_id", "path", "duration_s", "width", "height"])
    img = tmp_path / "a.jpg"
    Image.new("RGB", (1600, 900), (10, 20, 30)).save(img)
    return w, img


def test_main_writes_png_and_refuses_overwrite(tmp_path, font, capsys):
    w, img = _work(tmp_path)
    args = ["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "4:3", "--thumb", f"{img}:福"]
    cover.main(args)
    out = tmp_path / "素材" / "封面" / "标题-小红书4x3.png"
    assert Image.open(out).size == (1440, 1080)
    assert str(out) in capsys.readouterr().out
    with pytest.raises(SystemExit, match="--replace"):
        cover.main(args)
    cover.main(args + ["--replace"])


def test_main_out_overrides_default(tmp_path, font):
    w, img = _work(tmp_path)
    out = tmp_path / "x" / "c.png"
    cover.main(["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "3:4", "--out", str(out)])
    assert Image.open(out).size == (1242, 1656)


def test_main_rejects_four_thumbs(tmp_path, font):
    w, img = _work(tmp_path)
    with pytest.raises(SystemExit, match="3 张"):
        cover.main(["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "4:3"] + ["--thumb", str(img)] * 4)


def test_main_missing_font_points_to_flag(tmp_path):
    w, img = _work(tmp_path)
    with pytest.raises(SystemExit, match="--font"):
        cover.main(["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "4:3",
                    "--font", str(tmp_path / "没有.ttf")])


def test_main_unreadable_image_is_a_plain_error(tmp_path, font):
    w, _ = _work(tmp_path)
    bad = tmp_path / "坏.jpg"
    bad.write_bytes(b"not an image")
    with pytest.raises(SystemExit, match="坏.jpg"):
        cover.main(["--work", str(w), "--hero", str(bad), "--title", "标题", "--ratio", "4:3"])


def test_load_image_applies_exif_rotation(tmp_path):
    """手机竖拍的照片靠 EXIF 标方向，拼之前要转正。"""
    p = tmp_path / "竖拍.jpg"
    im = Image.new("RGB", (400, 300), (1, 2, 3))
    exif = im.getexif()
    exif[0x0112] = 6
    im.save(p, exif=exif)
    assert cover.load_image({"path": str(p), "t": None, "clip_id": None}, {}).size == (300, 400)
