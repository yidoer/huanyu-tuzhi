# -*- coding: utf-8 -*-
"""_x_sh37e_scan.py — survey corpus sections for adcode 3713-3717."""
import os, re, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
from zhconv import convert

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "_corpus", "wiki")
W2 = os.path.join(HERE, "wiki2")

PLACES = [
    ("371300", "临沂市"), ("371302", "兰山区"), ("371311", "罗庄区"), ("371312", "河东区"),
    ("371321", "沂南县"), ("371322", "郯城县"), ("371323", "沂水县"), ("371324", "兰陵县"),
    ("371325", "费县"), ("371326", "平邑县"), ("371327", "莒南县"), ("371328", "蒙阴县"),
    ("371329", "临沭县"),
    ("371400", "德州市"), ("371402", "德城区"), ("371403", "陵城区"), ("371422", "宁津县"),
    ("371423", "庆云县"), ("371424", "临邑县"), ("371425", "齐河县"), ("371426", "平原县"),
    ("371427", "夏津县"), ("371428", "武城县"), ("371481", "乐陵市"), ("371482", "禹城市"),
    ("371500", "聊城市"), ("371502", "东昌府区"), ("371503", "茌平区"), ("371521", "阳谷县"),
    ("371522", "莘县"), ("371524", "东阿县"), ("371525", "冠县"), ("371526", "高唐县"),
    ("371581", "临清市"),
    ("371600", "滨州市"), ("371602", "滨城区"), ("371603", "沾化区"), ("371621", "惠民县"),
    ("371622", "阳信县"), ("371623", "无棣县"), ("371625", "博兴县"), ("371681", "邹平市"),
    ("371700", "菏泽市"), ("371702", "牡丹区"), ("371703", "定陶区"), ("371721", "曹县"),
    ("371722", "单县"), ("371723", "成武县"), ("371724", "巨野县"), ("371725", "郓城县"),
    ("371726", "鄄城县"), ("371728", "东明县"),
]


def load(name):
    p = os.path.join(BASE, name + ".txt")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8", errors="replace").read(), "zh-hans"), "wiki"
    p = os.path.join(W2, name + ".md")
    if os.path.exists(p):
        return convert(open(p, encoding="utf-8", errors="replace").read(), "zh-hans"), "wiki2"
    return "", "none"


def secs(text):
    lines = text.split("\n")
    out, cur, buf = [], None, []
    for ln in lines:
        m = re.match(r"^(={1,4})\s*(.+?)\s*\1\s*$", ln)
        if m:
            if cur is not None:
                out.append((cur, "\n".join(buf).strip()))
            cur, buf = re.sub(r"\[\[|\]\]", "", m.group(2)), []
        else:
            buf.append(ln)
    if cur is not None:
        out.append((cur, "\n".join(buf).strip()))
    return out


KEY = ["名人", "人物", "名士", "乡贤", "特产", "小吃", "饮食", "美食", "别称", "名称",
       "由来", "风俗", "民俗", "节庆", "祭祀", "庙会", "戏曲", "民间", "物产", "文化"]

for ad, name in PLACES:
    t, src = load(name)
    print("=" * 72)
    print(f"### {ad} {name} [{src}] {len(t)} chars")
    if not t:
        continue
    for h, b in secs(t):
        hh = h.split("<ref")[0].strip()
        if any(k in hh for k in KEY):
            body = b[:400].replace("\n", " / ")
            print(f"  [{hh}] ({len(b)}) {body}")
