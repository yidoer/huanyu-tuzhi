# -*- coding: utf-8 -*-
"""Dump named sections verbatim (cleaned) for given entry/section pairs."""
import json, os, re, sys

REPO = r"C:\Users\34748\Documents\寰宇图志"
P = os.path.join(REPO, "data", "places")
W = os.path.join(REPO, "tools", "_corpus", "_corpus", "wiki")
W2 = os.path.join(REPO, "tools", "_corpus", "wiki2")


def clean(t):
    t = re.sub(r"<ref[^>]*?/>", "", t)
    t = re.sub(r"<ref.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[Cc]ite[^{}]*\}\}", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    t = re.sub(r"'{2,}", "", t)
    t = re.sub(r"\[\[File:[^\]]*", "", t)
    lines = [ln for ln in t.split("\n") if not re.match(r"^\s*[|!]", ln)]
    t = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def sections(raw):
    idx = [(m.start(), m.end(), m.group(2).strip())
           for m in re.finditer(r"^(={2,4})\s*([^=\n]+?)\s*\1\s*$", raw, re.M)]
    out = {}
    for i, (s, e, name) in enumerate(idx):
        end = idx[i + 1][0] if i + 1 < len(idx) else len(raw)
        out.setdefault(name, raw[e:end])
    return out


# pairs of (adcode, section-name-regex)
PAIRS = sys.argv[1:]
for spec in PAIRS:
    ad, pat = spec.split(":", 1)
    d = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(W, n + ".txt")
    if not os.path.exists(p):
        p = os.path.join(W2, n + ".md")
    raw = open(p, encoding="utf-8").read()
    secs = sections(raw)
    print("=" * 60)
    print("####", ad, n, "|", pat)
    hit = False
    for name, body in secs.items():
        if re.search(pat, name):
            hit = True
            print(f"--- [{name}]")
            print(clean(body)[:2400])
    if not hit:
        print("(no such section)")
