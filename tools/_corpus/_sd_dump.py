# -*- coding: utf-8 -*-
"""Dump condensed corpus text for the 3705-3709 entries, for reading."""
import json, os, re, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLACES = os.path.join(REPO, "data", "places")
CORP = os.path.join(os.path.dirname(__file__), "_corpus", "wiki")
CORP2 = os.path.join(os.path.dirname(__file__), "wiki2")

PREFIXES = tuple(sys.argv[1:] or ["3705", "3706", "3707", "3708", "3709"])


def clean(t):
    t = re.sub(r"<ref[^>]*?/>", "", t)
    t = re.sub(r"<ref.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[Cc]ite[^{}]*\}\}", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    t = re.sub(r"'{2,}", "", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    # drop pure-URL lines
    lines = [ln for ln in t.split("\n") if not re.match(r"^\s*\|", ln)]
    t = "\n".join(lines)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


ids = sorted(f[:-5] for f in os.listdir(PLACES)
             if f.endswith(".json") and f.startswith(PREFIXES))
for ad in ids:
    d = json.load(open(os.path.join(PLACES, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(CORP, n + ".txt")
    tag = "wiki"
    if not os.path.exists(p):
        p = os.path.join(CORP2, n + ".md")
        tag = "wiki2"
    print("=" * 70)
    print(f"### {ad} {n}  [{tag}]")
    print("=" * 70)
    if os.path.exists(p):
        txt = open(p, encoding="utf-8").read()
        print(clean(txt))
    else:
        print("(NO CORPUS)")
    print()
