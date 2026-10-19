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
def load(name):
    p = os.path.join(BASE, name + ".txt")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8").read(), "zh-hans")
    p = os.path.join(W2, name + ".md")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8").read(), "zh-hans")
    return ""
for ad, name in PLACES:
    t = load(name)
    hs = [re.sub(r"\[\[|\]\]", "", m.group(2)) for m in re.finditer(r"^(={2,4})\s*(.+?)\s*\1\s*$", t, re.M)]
    print(f"{ad} {name} [{len(t)}] :: " + " | ".join(hs))
