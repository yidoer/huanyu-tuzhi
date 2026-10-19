# -*- coding: utf-8 -*-
"""_x_sh37e_grep.py — grep normalized corpus for keywords."""
import os, re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from zhconv import convert

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "_corpus", "wiki")
W2 = os.path.join(HERE, "wiki2")


def load(name):
    p = os.path.join(BASE, name + ".txt")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8", errors="replace").read(), "zh-hans"), "wiki"
    p = os.path.join(W2, name + ".md")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8", errors="replace").read(), "zh-hans"), "wiki2"
    return "", "none"


name = sys.argv[1]
kws = sys.argv[2].split(",")
win = int(sys.argv[3]) if len(sys.argv) > 3 else 200
t, src = load(name)
print(f"## {name} [{src}] {len(t)}")
for kw in kws:
    hits = list(re.finditer(re.escape(kw), t))
    print(f"\n=== {kw} ({len(hits)}) ===")
    for m in hits[:12]:
        st = max(0, m.start() - win // 2)
        print("   ...", t[st:m.start() + win].replace("\n", " "), "...")
