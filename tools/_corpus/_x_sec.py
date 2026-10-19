"""Scratch: print the section(s) of a corpus wiki file, normalised to simplified.

Usage: uv run --with zhconv --project .. python -I _x_sec.py <地名> [section-regex ...]
       (no section args -> print the whole file)
"""
from __future__ import annotations

import pathlib
import re
import sys

import zhconv

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"


def load(name: str) -> str:
    for d, ext in ((WIKI, ".txt"), (WIKI2, ".md")):
        p = d / f"{name}{ext}"
        if p.exists():
            return zhconv.convert(p.read_text(encoding="utf-8", errors="replace"), "zh-hans")
    return ""


def sections(text: str) -> list[tuple[str, str]]:
    out = []
    marks = list(re.finditer(r"^(==+)\s*(.*?)\s*\1\s*$", text, re.M))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(2), text[m.end():end]))
    return out


def main() -> int:
    name = sys.argv[1]
    pats = sys.argv[2:]
    t = load(name)
    if not t:
        print(f"!! no corpus for {name}")
        return 1
    if not pats:
        print(t)
        return 0
    for title, body in sections(t):
        if any(re.search(p, title) for p in pats):
            print(f"\n===== [{title}] =====")
            print(body.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
