# -*- coding: utf-8 -*-
"""Scan corpus for people/foods/alias/customs candidates in adcode 3708-3711."""
import os, re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from zhconv import convert

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_corpus", "wiki")
W2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wiki2")

PLACES = [
    ("370800", "济宁市"), ("370811", "任城区"), ("370812", "兖州区"),
    ("370826", "微山县"), ("370827", "鱼台县"), ("370828", "金乡县"),
    ("370829", "嘉祥县"), ("370830", "汶上县"), ("370831", "泗水县"),
    ("370832", "梁山县"), ("370881", "曲阜市"), ("370883", "邹城市"),
    ("370900", "泰安市"), ("370902", "泰山区"), ("370911", "岱岳区"),
    ("370921", "宁阳县"), ("370923", "东平县"), ("370982", "新泰市"),
    ("370983", "肥城市"),
    ("371000", "威海市"), ("371002", "环翠区"), ("371003", "文登区"),
    ("371082", "荣成市"), ("371083", "乳山市"),
    ("371100", "日照市"), ("371102", "东港区"), ("371103", "岚山区"),
    ("371121", "五莲县"), ("371122", "莒县"),
]

KEYS = ["名人", "人物", "名士", "乡贤", "籍贯", "特产", "小吃", "饮食", "美食",
        "别称", "名称由来", "地名由来", "风俗", "民俗", "文化", "节庆", "祭祀", "庙会"]

def load(name):
    p = os.path.join(BASE, name + ".txt")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return convert(f.read(), "zh-hans"), "wiki"
    p = os.path.join(W2, name + ".md")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return convert(f.read(), "zh-hans"), "wiki2"
    return None, None

def sections(text):
    """Return list of (heading, body) for == headings ==."""
    lines = text.split("\n")
    out, cur_h, buf = [], None, []
    for ln in lines:
        m = re.match(r"^(={2,4})\s*(.+?)\s*\1\s*$", ln)
        if m:
            if cur_h is not None:
                out.append((cur_h, "\n".join(buf)))
            cur_h, buf = m.group(2), []
        else:
            buf.append(ln)
    if cur_h is not None:
        out.append((cur_h, "\n".join(buf)))
    return out

for ad, name in PLACES:
    text, src = load(name)
    if text is None:
        print("=" * 70)
        print(f"### {ad} {name}  -- NO CORPUS")
        continue
    print("=" * 70)
    print(f"### {ad} {name}  [{src}]  {len(text)} chars")
    for h, body in sections(text):
        hh = re.sub(r"\[\[|\]\]", "", h)
        if any(k in hh for k in KEYS):
            body = body.strip()
            if len(body) > 3000:
                body = body[:3000] + "\n...[TRUNC]"
            print(f"--- SECTION: {hh} ---")
            print(body)
            print()
