"""把菜品提案并入湖北条目的 foods（并集，不覆盖）。"""
import json, pathlib
from zhconv import convert

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
SRC_TITLE = "Category:湖北小吃 / 鄂菜 — 维基百科"
SRC_URL = "https://zh.wikipedia.org/wiki/Category:湖北小吃"

prop = json.loads((HERE / "_hb_food_proposal.json").read_text(encoding="utf-8"))
added = 0
for ad, items in sorted(prop.items()):
    f = PLACES / f"{ad}.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    cur = d.get("foods") or []
    have = {convert(x.get("name", ""), "zh-hans") for x in cur}
    new = []
    for it in items:
        nm = convert(it["name"], "zh-hans")
        if nm in have:
            continue
        new.append({"name": nm, "note": "地方小吃。"})
        have.add(nm)
    if not new:
        continue
    d["foods"] = cur + new
    srcs = d.get("sources") or []
    if not any(s.get("url") == SRC_URL for s in srcs):
        srcs.append({"title": SRC_TITLE, "url": SRC_URL, "publisher": "维基百科（中文）",
                     "accessed": "2026-10-13", "tier": "S2"})
        d["sources"] = srcs
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    added += len(new)
    print(f"{ad} {d['name']:12} foods {len(cur):2} -> {len(d['foods']):2}  (+{len(new)})")
print(f"\n共并入 {added} 项菜品")
