"""_dump42_ich.py — 打印 42 缺 customs 条目在 S1 国家级非遗名录里的登记项。

_ich_by_county.json 由 build_index.py 从湖北省文旅厅名录（ich_hubei_guojia.html，S1）
解析而来；条目里的 heritage 字段就是它。这里看哪些条目有、哪些无。
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
P = ROOT / "data" / "places"

ich = json.loads((HERE / "_index" / "ich_by_county.json").read_text(encoding="utf-8"))
nhi = json.loads((HERE / "_index" / "nhi_by_county.json").read_text(encoding="utf-8"))

gaps = []
for f in sorted(P.glob("42*.json")):
    o = json.loads(f.read_text(encoding="utf-8"))
    if not o.get("customs"):
        gaps.append((f.stem, o["name"], o))

print(f"缺 customs {len(gaps)} 条\n")
for ad, name, o in gaps:
    it = ich.get(ad, [])
    nt = nhi.get(ad, [])
    oi = [x["name"] for x in (o.get("heritage") or [])]
    print(f"### {ad} {name}  ICH={len(it)} NHI={len(nt)} heritage字段={len(oi)}")
    for x in it:
        print(f"    ICH  {x['name']}  [{x.get('code')}] {x.get('level')}")
    for x in nt:
        print(f"    NHI  {x.get('name')}  {x.get('level')}")
    print()
