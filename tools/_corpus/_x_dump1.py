"""Scratch: print a corpus wiki file, refs/infobox stripped, simplified.

Usage: uv run --with zhconv --project .. python -I _x_dump1.py <地名> [skip] [take]
"""
from __future__ import annotations

import pathlib
import re
import sys

import zhconv

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"


def main() -> int:
    name = sys.argv[1]
    p = WIKI / f"{name}.txt"
    if not p.exists():
        p = WIKI2 / f"{name}.md"
    t = zhconv.convert(p.read_text(encoding="utf-8", errors="replace"), "zh-hans")
    t = re.sub(r"<ref[^>]*?/>", "", t)
    t = re.sub(r"<ref[^>]*?>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[Cc]ite[^{}]*?\}\}", "", t, flags=re.S)
    t = re.sub(r"\{\{[Ff]lagicon[^{}]*?\}\}", "", t)
    t = re.sub(r"^\[\[(File|文件|Category|分类)[^\]]*\]\]\s*$", "", t, flags=re.M)
    t = re.sub(r"\n{3,}", "\n\n", t)
    lines = t.splitlines()
    skip = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    take = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    print("\n".join(lines[skip:skip + take]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
