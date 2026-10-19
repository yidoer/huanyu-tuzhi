"""逐条：本县语料里的气候散文句 + 父市 climate 是否可用。"""
from __future__ import annotations
import json, pathlib, re, sys
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"

SENT = re.compile(r"[^。；\n]*(?:气候|气温|降水|降雨|季风|无霜期|日照|雨量|台风)[^。；\n]*。")
# 过滤掉纯链接行 / 模板行 / 表格
def clean(t):
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    return t

miss = "440103 440104 440105 440106 440111 440112 440113 440114 440115 440117 440118 440203 440204 440222 440229 440232 440303 440304 440305 440307 440308 440309 440310 440311 440402 440403 440404 440507 440511 440703 440704 440802 440804 440811 440902 440904 441203 441204 441223 441224 441302 441303 441322 441324 441403 441423 441424 441426 441502 441581 441621 441622 441623 441624 441702 441704 441721 441802 441803 441825 441826 445102 445103 445202 445203 445222 445302 445303 445321 445322 445381".split()
for ad in miss:
    fs = list(WIKI.glob(f"{ad}_*.txt"))
    o = json.loads((PLACES/f"{ad}.json").read_text(encoding="utf-8"))
    par = o.get("parent","")
    pf = PLACES/f"{par}.json"
    pcl = json.loads(pf.read_text(encoding="utf-8")).get("climate",{}) if pf.exists() else {}
    print(f"\n=== {ad} {o['name']}  parent={par} {len(pcl)}键 ===")
    if not fs:
        print("   NO CORPUS"); continue
    t = clean(fs[0].read_text(encoding="utf-8"))
    hits = [s.strip() for s in SENT.findall(t) if len(s.strip())>8]
    for h in hits[:6]:
        print("   ·", h[:160])
    if not hits:
        print("   （无气候散文）")
