# -*- coding: utf-8 -*-
import os, re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from zhconv import convert
BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_corpus", "wiki")
W2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wiki2")
PLACES = [("370800","济宁市"),("370811","任城区"),("370812","兖州区"),("370826","微山县"),
 ("370827","鱼台县"),("370828","金乡县"),("370829","嘉祥县"),("370830","汶上县"),
 ("370831","泗水县"),("370832","梁山县"),("370881","曲阜市"),("370883","邹城市"),
 ("370900","泰安市"),("370902","泰山区"),("370911","岱岳区"),("370921","宁阳县"),
 ("370923","东平县"),("370982","新泰市"),("370983","肥城市"),("371000","威海市"),
 ("371002","环翠区"),("371003","文登区"),("371082","荣成市"),("371083","乳山市"),
 ("371100","日照市"),("371102","东港区"),("371103","岚山区"),("371121","五莲县"),
 ("371122","莒县")]
KW = sys.argv[1].split(",") if len(sys.argv) > 1 else ["特产","小吃","名吃","别称","又称","古称","俗名","名人","名士","乡贤","籍贯","由来","得名","俗称","美誉","之称"]
def load(name):
    for p, t in [(os.path.join(BASE, name + ".txt"), "wiki"), (os.path.join(W2, name + ".md"), "wiki2")]:
        if os.path.exists(p):
            return convert(open(p, encoding="utf-8").read(), "zh-hans"), t
    return "", "none"
for ad, name in PLACES:
    t, src = load(name)
    lines = t.split("\n")
    hits = []
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s or s.startswith("|") or s.startswith("{{") or s.startswith("![") or s.startswith("[!["):
            continue
        if any(k in s for k in KW):
            hits.append((i, s[:400]))
    if hits:
        print("=" * 70)
        print(f"### {ad} {name}")
        for i, s in hits:
            print(f"  L{i}: {s}")
