# -*- coding: utf-8 -*-
"""List section headings for each assigned entry's corpus file."""
import json, os, re

REPO = r"C:\Users\34748\Documents\寰宇图志"
P = os.path.join(REPO, "data", "places")
W = os.path.join(REPO, "tools", "_corpus", "_corpus", "wiki")
W2 = os.path.join(REPO, "tools", "_corpus", "wiki2")

ids = sorted(f[:-5] for f in os.listdir(P)
             if f.endswith(".json") and f.startswith(("3705", "3706", "3707", "3708", "3709")))
print(len(ids), "entries")
for ad in ids:
    d = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(W, n + ".txt")
    tag = "wiki"
    if not os.path.exists(p):
        p = os.path.join(W2, n + ".md")
        tag = "wiki2"
    if not os.path.exists(p):
        print(ad, n, "NOCORPUS")
        continue
    t = open(p, encoding="utf-8").read()
    if tag == "wiki2":
        print(ad, n, "[wiki2]", len(t), "chars")
        continue
    hs = [m.group(2).strip() for m in re.finditer(r"^(={2,4})\s*([^=\n]+?)\s*\1\s*$", t, re.M)]
    print(ad, n, "[wiki]", len(t), "chars |", " / ".join(hs))
