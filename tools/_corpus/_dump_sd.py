"""_dump_sd.py — print a readable digest of the Shandong corpus files for a prefix.

Usage: uv run python _dump_sd.py 3701 [3702 ...]
Reads tools/_corpus/_corpus/wiki/<name>.txt (raw wikitext) and prints cleaned prose.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"


def clean(s: str) -> str:
    s = re.sub(r"<ref[^>/]*/>", "", s)
    s = re.sub(r"<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{lang\|[^|]*\|([^}|]*)\}\}", r"\1", s)
    s = re.sub(r"\{\{(?:langx|lang-zh|zh)\|([^}|]*)(\|[^}]*)?\}\}", r"\1", s)
    s = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"'''?", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"&nbsp;", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def dump(adcode: str) -> None:
    o = json.loads((PLACES / f"{adcode}.json").read_text(encoding="utf-8"))
    name = o["name"]
    p = WIKI / f"{name}.txt"
    if not p.exists():
        p = WIKI2 / f"{name}.md"
    print("=" * 90)
    print(f"### {adcode} {name} ({o['level']})  corpus={p.name}")
    print("=" * 90)
    if not p.exists():
        print("(NO CORPUS FILE)")
        return
    txt = clean(p.read_text(encoding="utf-8", errors="replace"))
    # collapse long blank runs
    lines = [ln.rstrip() for ln in txt.splitlines()]
    out = []
    blank = 0
    for ln in lines:
        if ln.strip() == "":
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        out.append(ln)
    print("\n".join(out))


if __name__ == "__main__":
    for a in sys.argv[1:]:
        for f in sorted(PLACES.glob(f"{a}*.json")):
            dump(f.stem)
