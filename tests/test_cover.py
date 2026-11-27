"""cover.py：小红书封面的解析、比例、版式和合成（不依赖 ffmpeg，图都用生成的色块）。"""
import os
import shutil
import subprocess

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

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="没有 ffmpeg")
# 没有冬青黑体的机器（CI 是 Linux）退回这些：汉字画成方框，但尺寸、颜色、报错照样能测
FALLBACK_FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]


@pytest.fixture
def font():
    for p in [cover.DEFAULT_FONT, *FALLBACK_FONTS]:
        if os.path.exists(p):
            return p
    pytest.skip("这台机器上没有能用的字体")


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
    """长标题缩小字号后不画到主图框外：主图右侧的缝隙和小图区保持原样。"""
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
    args = ["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "4:3", "--thumb", f"{img}:福", "--font", font]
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
    cover.main(["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "3:4", "--out", str(out), "--font", font])
    assert Image.open(out).size == (1242, 1656)


def test_main_rejects_four_thumbs(tmp_path):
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
        cover.main(["--work", str(w), "--hero", str(bad), "--title", "标题", "--ratio", "4:3", "--font", font])


def test_load_image_applies_exif_rotation(tmp_path):
    """手机竖拍的照片靠 EXIF 标方向，拼之前要转正。"""
    p = tmp_path / "竖拍.jpg"
    im = Image.new("RGB", (400, 300), (1, 2, 3))
    exif = im.getexif()
    exif[0x0112] = 6
    im.save(p, exif=exif)
    assert cover.load_image({"path": str(p), "t": None, "clip_id": None}, {}).size == (300, 400)


# ---------- 放不下、裁太多：说出来，不悄悄出一张坏图 ----------

@pytest.mark.parametrize("kw", [
    {"title": "字" * 60},
    {"title": "标题", "sub": "字" * 60},
    {"title": "标题", "sub": "副标题", "tag": "W" * 40},
    {"title": "标题", "tag": "W" * 60},
])
def test_compose_refuses_text_that_cannot_fit(kw, font):
    """缩到最小字号还放不下就报错，不画到主图外面去。"""
    hero, thumb = Image.new("RGB", (1600, 900), (0, 120, 200)), Image.new("RGB", (400, 400), (200, 0, 0))
    with pytest.raises(SystemExit, match="太长"):
        cover.compose("4:3", hero, [(thumb, "")], kw["title"], kw.get("sub", ""), kw.get("tag", ""), font)


def test_crop_loss():
    assert cover.crop_loss((980, 1048), (980, 1048)) == 0
    assert round(cover.crop_loss((3840, 2160), (980, 1048)), 2) == 0.47     # 横屏主图进 4:3 的主图框：标准用法
    assert round(cover.crop_loss((1080, 1920), (980, 1048)), 2) == 0.40
    assert round(cover.crop_loss((3840, 2160), (412, 1048)), 2) == 0.78     # 横图塞进竖条


def test_main_warns_when_most_of_an_image_is_cropped(tmp_path, font, capsys):
    w, img = _work(tmp_path)                 # 1600×900 的横图
    base = ["--work", str(w), "--hero", str(img), "--title", "标题", "--ratio", "4:3", "--font", font]
    cover.main(base + ["--out", str(tmp_path / "a.png"), "--thumb", str(img), "--thumb", str(img), "--thumb", str(img)])
    assert "⚠" not in capsys.readouterr().out                               # 三张小图各 412×338，裁得不多
    cover.main(base + ["--out", str(tmp_path / "b.png"), "--thumb", str(img)])
    out = capsys.readouterr().out
    assert "⚠" in out and "a.jpg" in out and "78%" in out                   # 一张小图是 412×1048 的竖条


# ---------- 截帧 ----------

@pytest.mark.parametrize("stdout,want", [
    ("arib-std-b67\n", True), ("smpte2084\n", True), ("bt709\n", False), ("", False),
    ("arib-std-b67,\n", True),                 # 带旋转等附加数据时 ffprobe 多输出一个逗号
    ("arib-std-b67\n\nunknown\n", True),      # 或者多输出几行
    ("bt709,\n", False), ("unknown\n\nunknown\n", False),
])
def test_is_hdr_reads_ffprobe_output_with_side_data(stdout, want):
    assert cover.is_hdr(stdout) is want


def _clip(tmp_path, name="v.mp4"):
    """2 秒 320×240：左半红、右半蓝，上下不对称（顶上一条白），用来认方向。"""
    p = tmp_path / name
    vf = "drawbox=0:0:160:240:red:fill,drawbox=160:0:160:240:blue:fill,drawbox=0:0:320:40:white:fill"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=320x240:d=2:r=30", "-vf", vf,
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return str(p)


def _near(px, want):
    return all(abs(a - b) < 40 for a, b in zip(px, want))


@needs_ffmpeg
def test_grab_frame_full_size_and_rotation(tmp_path):
    p = _clip(tmp_path)
    img = cover.grab_frame(p, 1.0)
    assert img.size == (320, 240) and img.mode == "RGB"
    assert _near(img.getpixel((80, 20)), (255, 255, 255)) and _near(img.getpixel((80, 200)), (255, 0, 0))
    flipped = cover.grab_frame(p, 1.0, rotate=180)
    assert _near(flipped.getpixel((240, 220)), (255, 255, 255)) and _near(flipped.getpixel((240, 40)), (255, 0, 0))


@needs_ffmpeg
def test_grab_frame_failure_is_a_plain_error(tmp_path):
    bad = tmp_path / "坏.mp4"
    bad.write_bytes(b"x")
    with pytest.raises(SystemExit, match="坏.mp4"):
        cover.grab_frame(str(bad), 0.5)
    with pytest.raises(SystemExit, match="不存在"):
        cover.grab_frame(str(tmp_path / "没有.mp4"), 0.5)


@needs_ffmpeg
def test_main_grabs_clip_frames_and_follows_film_ratio(tmp_path, font):
    """素材@秒数 走完整条路：inventory 找文件、orientation 转 180°、shots.csv 定比例。"""
    w = tmp_path / "素材" / "_autocut"
    w.mkdir(parents=True)
    p = _clip(tmp_path)
    rows = [{"clip_id": c, "path": p, "duration_s": "2.0", "width": "320", "height": "240"} for c in ("c001",)]
    write_csv(str(w / "inventory.csv"), rows, list(rows[0]))
    write_csv(str(w / "shots.csv"), [{"source": p, "dur_us": "1000000"}], ["source", "dur_us"])
    (w / "orientation.json").write_text('{"clips": {"c001": {"rotate": 180, "bad": []}}}', encoding="utf-8")
    out = tmp_path / "c.png"
    cover.main(["--work", str(w), "--hero", "c001@1", "--title", "标题", "--font", font, "--out", str(out)])
    img = Image.open(out)
    assert img.size == (1440, 1080)                                    # 横屏片 → 4:3
    assert _near(img.getpixel((1000, 100)), (255, 0, 0))               # 转了 180°：红的那半到了右边
