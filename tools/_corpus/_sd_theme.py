# -*- coding: utf-8 -*-
"""Dump selected themed sections (intro / food / customs / history / layout) from the corpus."""
import json, os, re, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
P = os.path.join(REPO, "data", "places")
W = os.path.join(os.path.dirname(__file__), "_corpus", "wiki")
W2 = os.path.join(os.path.dirname(__file__), "wiki2")

GROUPS = sys.argv[1] if len(sys.argv) > 1 else "food"
PREFIX = tuple(sys.argv[2:]) or ("3705", "3706", "3707", "3708", "3709")

THEME = {
    "food": ("饮食|美食|小吃|特产|物产|名吃|火烧|咸菜|煎饼|菜|吃|食"),
    "custom": ("文化|方言|民俗|节庆|宗教|习俗|风土|戏曲|曲艺|节日|传说|民间故事|文艺|武术|舞蹈|语言|人民生活"),
    "layout": ("地理|地形|水文|水系|交通|位置|河流|湖泊|城市|城建|地貌|范围|自然地理"),
}


def clean(t):
    t = re.sub(r"<ref[^>]*?/>", "", t)
    t = re.sub(r"<ref.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[Cc]ite[^{}]*\}\}", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r"\1", t)
    t = re.sub(r"'{2,}", "", t)
    lines = [ln for ln in t.split("\n") if not re.match(r"^\s*[|!]", ln)]
    t = "\n".join(lines)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def sections(text):
    parts = []
    idx = [(m.start(), m.end(), m.group(2)) for m in re.finditer(r"^(={2,4})\s*([^=\n]+?)\s*\1\s*$", text, re.M)]
    for i, (s, e, name) in enumerate(idx):
        end = idx[i + 1][0] if i + 1 < len(idx) else len(text)
        parts.append((name, text[e:end]))
    return parts


ids = sorted(f[:-5] for f in os.listdir(P) if f.endswith(".json") and f.startswith(PREFIX))
pat = re.compile(THEME[GROUPS]) if GROUPS in THEME else None

for ad in ids:
    d = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(W, n + ".txt")
    tag = "wiki"
    if not os.path.exists(p):
        p = os.path.join(W2, n + ".md")
        tag = "wiki2"
    if not os.path.exists(p):
        print("####", ad, n, "NO CORPUS")
        continue
    raw = open(p, encoding="utf-8").read()
    print("=" * 72)
    print("####", ad, n, f"[{tag}]")
    if tag == "wiki2":
        print(clean(raw)[:6000])
        continue
    secs = sections(raw)
    intro = raw[:3000]
    if secs:
        intro = raw[: raw.index("==" + secs[0][0] + "==") if False else 0]
    # intro = text before first heading
    m0 = re.search(r"^={2,4}", raw, re.M)
    intro = raw[: m0.start()] if m0 else raw
    print("--- INTRO")
    print(clean(intro)[:1600])
    for name, body in secs:
        if pat and pat.search(name):
            body = clean(body)
            if not body:
                continue
            print(f"--- [{name}]")
            print(body[: 2200])
