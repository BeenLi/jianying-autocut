"""docs/workflow.en.html must always be the mirror of docs/workflow.html."""
import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location("make_workflow", os.path.join(ROOT, "docs", "make_workflow.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_english_diagram_mirrors_chinese(tmp_path, monkeypatch):
    mod = _load()
    out = tmp_path / "workflow.en.html"
    monkeypatch.setattr(mod, "EN_HTML", str(out))
    mod.build_en()  # stops with the missing strings if a Chinese text has no English entry
    committed = open(os.path.join(ROOT, "docs", "workflow.en.html"), encoding="utf-8").read()
    assert out.read_text(encoding="utf-8") == committed, "run: python3 docs/make_workflow.py"


def test_arrow_labels_are_chinese():
    html = open(os.path.join(ROOT, "docs", "workflow.html"), encoding="utf-8").read()
    mod = _load()
    for zh in mod.LABELS:
        assert f">{zh}</text>" in html
    for en in mod.LABELS.values():
        assert f">{en}</text>" not in html
