# -*- coding: utf-8 -*-
"""Dump history / geography / climate / culture / people sections for assigned entries."""
import json, os, re, sys

REPO = r"C:\Users\34748\Documents\寰宇图志"
P = os.path.join(REPO, "data", "places")
W = os.path.join(REPO, "tools", "_corpus", "_corpus", "wiki")
W2 = os.path.join(REPO, "tools", "_corpus", "wiki2")

PREFIX = tuple(sys.argv[1:]) or ("3705",)
CAP = 2600

PAT = re.compile(r"历史|沿革|地理|地形|地貌|气候|水文|位置|面积|水系|河流|文化|方言|民俗|节庆|宗教|传说|语言|特产|物产|饮食|小吃|名人|人物|著名|旅游资源|景点|经济|人口|民族|檔案|名称由来|地名|植物|资源")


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


ids = sorted(f[:-5] for f in os.listdir(P)
             if f.endswith(".json") and f.startswith(PREFIX))
for ad in ids:
    d = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(W, n + ".txt")
    tag = "wiki"
    if not os.path.exists(p):
        p = os.path.join(W2, n + ".md")
        tag = "wiki2"
    if not os.path.exists(p):
        continue
    raw = open(p, encoding="utf-8").read()
    print("=" * 70)
    print("####", ad, n, f"[{tag}]")
    if tag == "wiki2":
        print(clean(raw)[:4000])
        continue
    m0 = re.search(r"^={2,4}", raw, re.M)
    print("--- INTRO")
    print(clean(raw[: m0.start()])[:1200])
    idx = [(m.start(), m.end(), m.group(2).strip())
           for m in re.finditer(r"^(={2,4})\s*([^=\n]+?)\s*\1\s*$", raw, re.M)]
    for i, (s, e, name) in enumerate(idx):
        end = idx[i + 1][0] if i + 1 < len(idx) else len(raw)
        if not PAT.search(name):
            continue
        body = clean(raw[e:end])
        if not body:
            continue
        print(f"--- [{name}]")
        print(body[:CAP])
