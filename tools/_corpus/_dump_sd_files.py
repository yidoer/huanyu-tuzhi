"""_dump_sd_files.py — write cleaned corpus digests to _corpus/_dump/<adcode>.txt

Usage: uv run python _dump_sd_files.py 3701 3702 3703 3704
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
OUT = HERE / "_dump"


def clean(s: str) -> str:
    s = re.sub(r"<ref[^>/]*/>", "", s)
    s = re.sub(r"<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"\{\{[^|{}]*\|([^|{}]*)\}\}", r"\1", s)
    s = re.sub(r"\{\{(?:langx|lang-zh|zh|linktext|zy)\|([^}|]*)(\|[^}]*)?\}\}", r"\1", s)
    s = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", s)
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", s)
    s = re.sub(r"'''?", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ")
    return s


def main(prefixes: list[str]) -> None:
    OUT.mkdir(exist_ok=True)
    for pre in prefixes:
        for f in sorted(PLACES.glob(f"{pre}*.json")):
            o = json.loads(f.read_text(encoding="utf-8"))
            name = o["name"]
            p = WIKI / f"{name}.txt"
            src = "wiki"
            if not p.exists():
                p = WIKI2 / f"{name}.md"
                src = "wiki2"
            if not p.exists():
                p = WIKI / "市中区.txt"
                src = "wiki(disambig)"
            txt = clean(p.read_text(encoding="utf-8", errors="replace"))
            lines = [ln.rstrip() for ln in txt.splitlines()]
            lines = [re.sub(r"^\{\{[A-Za-z].*", "", ln) for ln in lines]
            out, blank = [], 0
            for ln in lines:
                if ln.strip() == "":
                    blank += 1
                    if blank > 1:
                        continue
                else:
                    blank = 0
                out.append(ln)
            dest = OUT / f"{f.stem}_{name}.txt"
            dest.write_text(f"[src={src} file={p.name}]\n" + "\n".join(out) + "\n",
                            encoding="utf-8")
            print(f"{f.stem} {name} -> {dest.name} ({dest.stat().st_size} bytes)")


if __name__ == "__main__":
    main(sys.argv[1:])
