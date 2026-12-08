"""把 docs/workflow.html 里的工作流图抽成 public/workflow.svg（宣传片的底图）。

用法：python3 tools/extract_workflow.py（在 docs/promo-v2/ 下跑）。工作流图改了就重跑一次。
"""
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent.parent
html = (HERE.parent / "workflow.html").read_text(encoding="utf-8")
svg = re.search(r"<svg.*?</svg>", html, re.S).group(0)
svg = svg.replace("<svg viewBox", '<svg width="1280" height="720" viewBox', 1)
(HERE / "public" / "workflow.svg").write_text(svg, encoding="utf-8")
print(f"{len(svg)} 字节 → public/workflow.svg")
