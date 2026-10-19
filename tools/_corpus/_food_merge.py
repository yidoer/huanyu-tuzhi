"""把「山东小吃 / 鲁菜」分类里的菜品并入条目的 foods（并集，不覆盖）。

来源：中文维基 Category:山东小吃 / Category:鲁菜 成员，取其本人条目首段自述的产地。
只收首段明确点名某市/县者；饭庄（九华楼）、菜系本身（鲁菜）与仅因厨师籍贯而误配的
（葱烧海参←福山）不收。
"""
import json, pathlib, re



HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
SRC_TITLE = "Category:山东小吃、Category:鲁菜 — 维基百科"
SRC_URL = "https://zh.wikipedia.org/wiki/Category:山东小吃"
EXCLUDE = {"鲁菜", "九华楼", "葱烧海参"}

prop = json.loads((HERE / "_food_proposal.json").read_text(encoding="utf-8"))
added = 0
for ad, items in sorted(prop.items()):
    f = PLACES / f"{ad}.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    cur = d.get("foods") or []
    have = {x.get("name") for x in cur}
    new = []
    for it in items:
        name = it["name"]
        if name in EXCLUDE or name in have:
            continue
        note = re.sub(r"\s+", " ", it["ex"]).strip()
        note = note.split("。")[0][:70]
        if note and not note.endswith("。"):
            note += "。"
        new.append({"name": name, "note": note})
        have.add(name)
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
    print(f"{ad} {d['name']:8} foods {len(cur):2} -> {len(d['foods']):2}  (+{len(new)})")
print(f"\n共并入 {added} 道菜，涉及 {len(prop)} 条")
