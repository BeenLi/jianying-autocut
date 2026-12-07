from story import default_chapters


def test_default_chapters_split_on_gaps():
    rows = [{"clip_id": "c001", "shot_time": "2026-10-05T01:00:00", "folder": "a"},
            {"clip_id": "c002", "shot_time": "2026-10-05T01:01:00", "folder": "a"},
            {"clip_id": "c003", "shot_time": "2026-10-06T09:00:00", "folder": "a"}]
    ch = default_chapters(rows, 2)
    assert [c["clip_ids"] for c in ch] == [["c001", "c002"], ["c003"]]


def test_validate_rejects_removed_intercut():
    from story import validate
    plan = {"chapters": [{"id": "x", "clip_ids": ["c001", "c002"],
                          "intercut": {"a": ["c001"], "b": ["c002"], "end_on": "a"}}]}
    errs = validate(plan, {"c001", "c002"})
    assert any("intercut" in e and "已经去掉" in e for e in errs)


def test_exclude_flag_is_gone(tmp_path, monkeypatch):
    import sys

    import pytest

    import story
    monkeypatch.setattr(sys, "argv", ["story.py", "--work", str(tmp_path), "--check", "--exclude", "c001"])
    with pytest.raises(SystemExit):
        story.main()


def test_validate_rejects_unknown_rhythm():
    from story import validate
    errs = validate({"chapters": [{"id": "a", "clip_ids": [], "rhythm": "turbo"}]}, set())
    assert any("rhythm" in e for e in errs)


def test_validate_shared_clip_ok_when_pinned_in_every_chapter():
    from story import validate
    plan = {"chapters": [
        {"id": "a", "clip_ids": ["c001"], "pins": [{"clip_id": "c001", "at": 5}]},
        {"id": "b", "clip_ids": ["c001"], "pins": [{"clip_id": "c001", "at": 60}]}]}
    assert validate(plan, {"c001"}) == []


def test_validate_shared_clip_needs_pin_in_each_chapter():
    from story import validate
    plan = {"chapters": [
        {"id": "a", "clip_ids": ["c001"], "pins": [{"clip_id": "c001", "at": 5}]},
        {"id": "b", "clip_ids": ["c001"], "pins": []}]}
    assert any("c001" in e and "pin" in e for e in validate(plan, {"c001"}))
