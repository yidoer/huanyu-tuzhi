"""缺 customs 的条目：看语料里有哪些民俗/方言/饮食线索。"""
from __future__ import annotations
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"
MISS = "440106 440111 440112 440204 440304 440804 440811 440902 441200 441202 441203 441223 441284 441704 445302 445303".split()
KW = re.compile(r"民俗|风俗|風俗|方言|话|話|饮食|飲食|菜|茶|节|節|祭|庙|廟|歌|舞|戏|戲|曲艺|曲藝|习|習|婚|丧|喪|传|傳|手艺|手藝|工艺|工藝|非物质|非物質|客家|潮汕|广府|廣府|疍|瑶|壯|壮|畲|侨|僑|市井|传统|傳統")
def clean(t):
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"^\s*[|}!].*$", "", t, flags=re.M)
    return t
for ad in MISS:
    fs = list(WIKI.glob(f"{ad}_*.txt"))
    o = json.loads((PLACES/f"{ad}.json").read_text(encoding="utf-8"))
    print(f"\n{'='*70}\n{ad} {o['name']}  parent={o.get('parent')}  size={sum(len(f.read_text(encoding='utf-8')) for f in fs)}")
    if not fs:
        print("  NO CORPUS"); continue
    t = clean(fs[0].read_text(encoding="utf-8"))
    # 句子级：含关键词且够长
    for s in re.split(r"[。\n]", t):
        s = s.strip()
        if len(s) < 12: continue
        if KW.search(s):
            print("  ·", s[:190])
