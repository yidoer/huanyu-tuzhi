from __future__ import annotations
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"
MISS = "440103 440104 440105 440106 440111 440112 440113 440114 440115 440117 440118 440203 440204 440222 440229 440232 440303 440304 440305 440307 440308 440309 440310 440311 440402 440403 440404 440507 440511 440703 440704 440802 440804 440811 440902 440904 441203 441204 441223 441224 441302 441303 441322 441324 441403 441423 441424 441426 441502 441581 441621 441622 441623 441624 441702 441704 441721 441802 441803 441825 441826 445102 445103 445202 445203 445222 445302 445303 445321 445322 445381".split()
def strip(t):
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S); t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[File:[^\]]*\]\]", "", t)
    t = re.sub(r"^\s*[|!].*$", "", t, flags=re.M)
    return t
def secs(t):
    out = []
    for m in re.finditer(r"^(=+)\s*([^=\n]+?)\s*=+\s*$", t, flags=re.M):
        lvl = len(m.group(1)); name = m.group(2).strip()
        nx = re.search(r"^={1,%d}[^=]" % lvl, t[m.end():], flags=re.M)
        body = t[m.end(): m.end() + (nx.start() if nx else len(t))]
        out.append((name, body))
    return out
for ad in MISS:
    fs = list(WIKI.glob(f"{ad}_*.txt"))
    o = json.loads((PLACES/f"{ad}.json").read_text(encoding="utf-8"))
    print(f"\n{'='*74}\n{ad} {o['name']}  parent={o.get('parent')}")
    if not fs: print("  NO CORPUS"); continue
    t = strip(fs[0].read_text(encoding="utf-8"))
    found = False
    for nm, body in secs(t):
        if re.search(r"气候|氣候|气象|氣象", nm):
            print(f"  [节 {nm}] {body.strip()[:900]}")
            found = True
    if not found:
        # 没有气候小节：找含数字的温/雨句
        for s in re.split(r"[。\n]", t):
            s = s.strip()
            if len(s) > 12 and re.search(r"(均温|均溫|平均气温|平均氣溫|降水量|降雨量|极端|極端|无霜|無霜|日照)", s):
                print("  ·", s[:200])
