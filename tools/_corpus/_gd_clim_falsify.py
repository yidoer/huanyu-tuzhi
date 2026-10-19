"""反查：这 71 条里，有没有哪条自己的语料其实写了气温/降水数字，却被我填了市域值。"""
from __future__ import annotations
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"
FILLED = []
for f in sorted(PLACES.glob("44*.json")):
    o = json.loads(f.read_text(encoding="utf-8"))
    cl = o.get("climate") or {}
    if any("市域值" in str(v) for v in cl.values()):
        FILLED.append(o["adcode"])
print(f"用了市域值的条目 {len(FILLED)}")
NUM = re.compile(r"(\d+(?:\.\d+)?)\s*(?:℃|°C|毫米|mm|米\b)")
for ad in FILLED:
    fs = list(WIKI.glob(f"{ad}_*.txt"))
    if not fs: print(f"  {ad} NO CORPUS"); continue
    t = fs[0].read_text(encoding="utf-8")
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    hits = []
    for s in re.split(r"[。\n]", t):
        s = s.strip()
        if len(s) < 8: continue
        if re.search(r"气温|氣溫|均温|均溫|降水|降雨|雨量|无霜|無霜|日照|气候|氣候", s) and NUM.search(s):
            hits.append(s[:150])
    if hits:
        print(f"\n!! {ad} {fs[0].name[7:-4]}")
        for h in hits[:5]: print("    ", h)
