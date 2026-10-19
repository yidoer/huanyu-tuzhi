# -*- coding: utf-8 -*-
"""Temp: normalise the Shandong 3701-3704 corpus to simplified for reading."""
from __future__ import annotations
import json, pathlib, re
from zhconv import convert

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki"
W2 = ROOT / "tools" / "_corpus" / "wiki2"
OUT = ROOT / "tools" / "_corpus" / "_x3701"
OUT.mkdir(exist_ok=True)

for f in sorted((ROOT / "data" / "places").glob("370[1-4]*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    name = d["name"]
    src = WIKI / f"{name}.txt"
    tag = "wiki"
    if not src.exists():
        src = W2 / f"{name}.md"
        tag = "wiki2"
    if not src.exists():
        print(f"NO CORPUS {d['adcode']} {name}")
        continue
    t = convert(src.read_text(encoding="utf-8"), "zh-hans")
    (OUT / f"{d['adcode']}_{name}.txt").write_text(t, encoding="utf-8")
    print(f"{d['adcode']} {name} <- {tag} ({len(t)} chars)")
