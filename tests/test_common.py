import pytest

from common import load_json, split_sub


def test_load_json_reports_file_and_position(tmp_path):
    p = tmp_path / "matches.json"
    p.write_text('{\n  "a": 1,\n  "b": \n}', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        load_json(str(p))
    msg = str(e.value)
    assert "matches.json" in msg and "第 4 行" in msg


def test_load_json_missing_file_default(tmp_path):
    assert load_json(str(tmp_path / "nope.json"), default={}) == {}
    with pytest.raises(SystemExit, match="不存在"):
        load_json(str(tmp_path / "nope.json"))


def test_load_json_wrong_top_level_type(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("[1, 2]")
    with pytest.raises(SystemExit, match="x.json"):
        load_json(str(p), kind=dict)


def test_split_sub_short_line_untouched():
    assert split_sub("欢迎大家出镜", 0, 1000) == [(0, 1000, "欢迎大家出镜")]


def test_split_sub_keeps_sentences_apart():
    parts = split_sub("走走走！最后两百米！", 0, 1000)                  # 两句都很短，也不并成一条
    assert [t for _, _, t in parts] == ["走走走！", "最后两百米！"]
    assert parts[0][1] + parts[1][1] == 1000 and parts[1][0] == parts[0][1]


def test_split_sub_packs_commas_up_to_max():
    text = "天还没有亮，路上只有头灯，还有星星，我们慢慢往上走。"
    parts = [t for _, _, t in split_sub(text, 0, 10_000)]
    assert parts == ["天还没有亮，路上只有头灯，", "还有星星，我们慢慢往上走。"]


def test_split_sub_no_punctuation_splits_evenly():
    parts = [t for _, _, t in split_sub("一" * 17, 0, 1700)]      # 17 字：9 + 8，不是 16 + 1
    assert [len(p) for p in parts] == [9, 8]
