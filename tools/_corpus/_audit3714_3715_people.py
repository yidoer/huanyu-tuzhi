# -*- coding: utf-8 -*-
"""逐条核对 3714/3715 条目里的 people：名字是否真的出现在该条目（或母市）语料正文里。"""
import json, pathlib, re, sys

PLACES = pathlib.Path(__file__).resolve().parents[2] / "data" / "places"
WIKI = pathlib.Path(__file__).resolve().parent / "_corpus" / "wiki"
PARENT = {"3714": "德州市", "3715": "聊城市"}

def body(name):
    p = WIKI / f"{name}.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""

def plain(t):
    """去掉 [[链接|显示]] -> 显示、[[目标]] -> 目标，保留正文。"""
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    return t

bad = 0
for f in sorted(PLACES.glob("371[45]*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if not d.get("people"):
        continue
    own = body(d["name"])
    par = body(PARENT.get(d["adcode"][:4], ""))
    print(f"\n### {d['adcode']} {d['name']}")
    for it in d["people"]:
        n = it["name"]
        where = []
        if n in plain(own): where.append("本条目")
        if n in plain(par): where.append("母市")
        ctx = ""
        if where:
            t = plain(own if "本条目" in where else par)
            i = t.find(n)
            ctx = re.sub(r"\s+", " ", t[max(0, i-70):i+70])
        else:
            bad += 1
        print(f"   {n:6s} {'/'.join(where) if where else '★未找到★':10s} {ctx}")
print(f"\n未在语料正文出现的 people 条目：{bad}")
sys.exit(1 if bad else 0)
