"""把地理标志产品并入湖北条目的 foods（与已有内容**并集**，不覆盖）。

两个登记表（均为全国性，山东一役缓存）：
  - 《中国地理标志产品保护列表》湖北省节（国家知识产权局认定）
  - 《中国农产品地理标志登记列表》湖北省节（农业部登记）
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PREFIX = "42"

SOURCES = {
    "_hb_gi_proposal.json": ("中国地理标志产品保护列表 — 维基百科",
                             "https://zh.wikipedia.org/wiki/中国地理标志产品保护列表"),
    "_hb_gi2_proposal.json": ("中国农产品地理标志登记列表 — 维基百科",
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
            if name in have:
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
        print(f"{ad} {d['name']:12} foods {len(cur):2} -> {len(d['foods']):2}  (+{len(new)})")
print(f"\n共并入 {added} 项地理标志产品")
