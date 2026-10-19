"""把地理标志产品并入条目的 foods（与子代理的语料成果**并集**，不覆盖）。

两个登记表，均按产品名称锚定到县/市条目：
  - 《中国地理标志产品保护列表》山东省节（国家知识产权局认定，2002–2010）
  - 《中国农产品地理标志登记列表》山东省节（农业部登记）
药用品（马山栝楼、沂源全蝎）不收。
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
EXCLUDE = {"马山栝楼", "沂源全蝎"}

SOURCES = {
    "_gi_proposal.json": ("中国地理标志产品保护列表 — 维基百科",
                          "https://zh.wikipedia.org/wiki/中国地理标志产品保护列表"),
    "_gi2_proposal.json": ("中国农产品地理标志登记列表 — 维基百科",
                           "https://zh.wikipedia.org/wiki/中国农产品地理标志登记列表"),
}

added = 0
for fname, (title, url) in SOURCES.items():
    prop = json.loads((HERE / fname).read_text(encoding="utf-8"))
    for ad, items in sorted(prop.items()):
        f = PLACES / f"{ad}.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        cur = d.get("foods") or []
        have = {x.get("name") for x in cur}
        new = []
        for it in items:
            name = it["name"] if isinstance(it, dict) else it
            year = it.get("year", "") if isinstance(it, dict) else ""
            if name in EXCLUDE or name in have:
                continue
            note = f"地理标志产品（{year}年认定）。" if year else "地理标志产品。"
            new.append({"name": name, "note": note})
            have.add(name)
        if not new:
            continue
        d["foods"] = cur + new
        srcs = d.get("sources") or []
        if not any(s.get("url") == url for s in srcs):
            srcs.append({"title": title, "url": url, "publisher": "维基百科（中文）",
                         "accessed": "2026-10-13", "tier": "S2"})
            d["sources"] = srcs
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        added += len(new)
        print(f"{ad} {d['name']:8} foods {len(cur):2} -> {len(d['foods']):2}  (+{len(new)})")
print(f"\n共并入 {added} 项地理标志产品")
