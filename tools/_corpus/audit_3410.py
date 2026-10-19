"""audit_3410.py — 3410（黄山市）补全的收敛检查。

validate.py / qa_sources.py 只查「有没有」，这里查「对不对」与「动没动」：
  A 不改动的字段（adcode/name/level/parent/center/districts）与 S0 边界
    （geo/340000.json、geo/341000.json，DataV）逐条一致
  B S1 文保名录里归到该 adcode 的每一项，都在条目的 sights 里
  C 条目里标了 ct.ah.gov.cn（S1）的每一项，都确实在名录里
  D 国家级非遗名录与条目 heritage 双向一致
  E sights/timeline/people 逐条引用的 URL，都出现在 sources 里（反之不查）
  F JSON 格式：2 空格缩进、非 ASCII 不转义、末尾换行
"""
from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"
IDX = ROOT / "tools" / "_corpus" / "_index"
ADCS = ["341000", "341002", "341003", "341004",
        "341021", "341022", "341023", "341024"]
NHI_S1 = "https://ct.ah.gov.cn/gzhd/wdzsk/8450772.html"
ESC = re.compile(r"\\u[0-9a-fA-F]{4}")


def features(path: pathlib.Path) -> dict[str, dict]:
    g = json.loads(path.read_text(encoding="utf-8"))
    return {str(f["properties"]["adcode"]): f["properties"] for f in g["features"]}


def main() -> int:
    nhi = json.loads((IDX / "anhui_nhi_by_county.json").read_text(encoding="utf-8"))
    ich = json.loads((IDX / "anhui_ich_by_county.json").read_text(encoding="utf-8"))
    reg_all = {r["name"] for v in nhi.values() for r in v}
    fail: list[str] = []

    city = features(GEO / "340000.json")["341000"]
    kids = features(GEO / "341000.json")

    for a in ADCS:
        o = json.loads((PLACES / f"{a}.json").read_text(encoding="utf-8"))
        s0 = kids[a] if a in kids else city
        if o["adcode"] != a:
            fail.append(f"{a}: adcode 被改动 -> {o['adcode']}")
        if o["name"] != s0["name"]:
            fail.append(f"{a}: name 与 S0 不一致 {s0['name']} -> {o['name']}")
        if o["center"] != s0["center"]:
            fail.append(f"{a}: center 与 S0 不一致 {s0['center']} -> {o['center']}")
        if a == "341000":
            want = [(str(k["adcode"]), k["name"]) for k in
                    sorted(kids.values(), key=lambda x: str(x["adcode"]))]
            got = [(d["adcode"], d["name"]) for d in o["districts"]]
            if want != got:
                fail.append(f"{a}: districts 被改动 {want} -> {got}")
            if o["parent"] != "340000" or o["level"] != "city":
                fail.append(f"{a}: parent/level 被改动")
        elif o["parent"] != "341000" or o["level"] != "county":
            fail.append(f"{a}: parent/level 被改动 {o['parent']}/{o['level']}")

        listed = {s["url"] for s in o["sources"]}
        for k in ("sights", "timeline", "people"):
            for it in o.get(k, []):
                if it["source"] not in listed:
                    fail.append(f"{a}: {k} 引用的 {it['source']} 不在 sources 里")

        have = {s["name"] for s in o["sights"]}
        for r in nhi.get(a, []):
            if r["name"] not in have:
                fail.append(f"{a}: S1 名录项未落到 sights: {r['name']}")

        for s in o["sights"]:
            if s["source"] == NHI_S1 and s["name"] not in reg_all:
                fail.append(f"{a}: 标为 S1 的名胜不在名录里: {s['name']}")

        hreg = {h["name"] for h in ich.get(a, [])}
        hhave = {h["name"] for h in o["heritage"]}
        for x in sorted(hhave - hreg):
            fail.append(f"{a}: heritage 不在国家名录里: {x}")
        for x in sorted(hreg - hhave):
            fail.append(f"{a}: 国家名录里的非遗未落到 heritage: {x}")

        txt = (PLACES / f"{a}.json").read_text(encoding="utf-8")
        if not txt.endswith("}\n"):
            fail.append(f"{a}: 末尾缺换行")
        if ESC.search(txt):
            fail.append(f"{a}: 存在 \\uXXXX 转义")
        if json.dumps(o, ensure_ascii=False, indent=2) + "\n" != txt:
            fail.append(f"{a}: 不是 indent=2 / ensure_ascii=False 的标准格式")

    print(f"检查 {len(ADCS)} 个条目，问题 {len(fail)} 项")
    for x in fail:
        print("  -", x)
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
