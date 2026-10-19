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
WANT = ["名人","著名人物","历史名人","特产","物产","特色小吃","小吃","饮食","文化",
        "传统文化","文娱活动","节日","节庆","地名","名称","名胜古迹","著名典故",
        "蟋蟀","民间故事","戏曲","方言","人民生活","旅游","资源","经济","历史沿革","历史"]

def load(name):
    p = os.path.join(BASE, name + ".txt")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8").read(), "zh-hans"), "wiki"
    p = os.path.join(W2, name + ".md")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8").read(), "zh-hans"), "wiki2"
    return "", "none"

def secs(text):
    lines = text.split("\n")
    out, cur, buf = [], None, []
    for ln in lines:
        m = re.match(r"^(={2,4})\s*(.+?)\s*\1\s*$", ln)
        if m:
            if cur is not None:
                out.append((cur, "\n".join(buf).strip()))
            cur, buf = re.sub(r"\[\[|\]\]", "", m.group(2)), []
        else:
            buf.append(ln)
    if cur is not None:
        out.append((cur, "\n".join(buf).strip()))
    return out

target = sys.argv[1] if len(sys.argv) > 1 else None
for ad, name in PLACES:
    if target and target != ad and target != name:
        continue
    t, src = load(name)
    print("#" * 72)
    print(f"## {ad} {name} [{src}]")
    for h, b in secs(t):
        hh = h.split("<ref")[0].strip()
        if hh in WANT:
            if len(b) > 4000:
                b = b[:4000] + "\n...[TRUNC]"
            print(f"\n--- [{hh}] ---\n{b}")
