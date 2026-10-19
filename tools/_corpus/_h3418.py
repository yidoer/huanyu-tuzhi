"""Dump readable text from the 3418 corpus HTML files."""
from __future__ import annotations

import html
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "_corpus" / "web_3418"


def text_of(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<!--.*?-->", " ", raw)
    raw = re.sub(r"(?i)</(p|div|tr|li|h\d|br)>", "\n", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = html.unescape(raw)
    lines = [re.sub(r"[ \t　]+", " ", ln).strip() for ln in raw.split("\n")]
    out, prev = [], None
    for ln in lines:
        if not ln:
            if prev is not None:
                out.append("")
            prev = None
            continue
        if ln == prev:
            continue
        out.append(ln)
        prev = ln
    return "\n".join(out).strip()


for name in sys.argv[1:]:
    p = SRC / (name + ".html")
    if not p.exists():
        print("MISSING", p)
        continue
    try:
        raw = p.read_text(encoding="utf-8", errors="ignore")
    except Exception as exc:  # noqa: BLE001
        print("ERR", p, exc)
        continue
    print("=" * 20, name, len(raw))
    print(text_of(raw)[:9000])
