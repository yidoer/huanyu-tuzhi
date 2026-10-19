"""对比 HEAD 与工作区：哪些条目的正文字段在 HEAD 有、工作区没了。

只读。HEAD 版本已由 `git archive HEAD data/places` 解到 /tmp/head_places。
"""
from __future__ import annotations

import json
import pathlib
import sys

HEAD = pathlib.Path("C:/Users/34748/AppData/Local/Temp/head_places/data/places")
WORK = pathlib.Path("C:/Users/34748/Documents/寰宇图志/data/places")
BODY = ("summary", "climate", "customs", "layout", "history", "timeline", "foods", "people")


def body(o: dict) -> set[str]:
    return {k for k in BODY if o.get(k)}


lost, gained, same, only_head = [], [], 0, []
for f in sorted(HEAD.glob("*.json")):
    w = WORK / f.name
    if not w.exists():
        only_head.append(f.stem)
        continue
    h = json.loads(f.read_text(encoding="utf-8"))
    wo = json.loads(w.read_text(encoding="utf-8"))
    hb, wb = body(h), body(wo)
    if hb - wb:
        lost.append((f.stem, h.get("name", ""), sorted(hb - wb), sorted(wb - hb)))
    elif wb - hb:
        gained.append((f.stem, sorted(wb - hb)))
    else:
        same += 1

print(f"HEAD 跟踪条目: {len(list(HEAD.glob('*.json')))}  工作区条目: {len(list(WORK.glob('*.json')))}")
print(f"仅在 HEAD: {len(only_head)}")
print(f"字段丢失的条目: {len(lost)}")
print(f"字段新增的条目: {len(gained)}")
print(f"正文字段集合相同: {same}")
print()
if lost:
    print("丢字段的条目（前 40）：")
    for ad, nm, l, g in lost[:40]:
        print(f"  {ad} {nm:<12} 丢 {','.join(l)}" + (f"  得 {','.join(g)}" if g else ""))
    print()
    import collections
    byp = collections.Counter(ad[:2] for ad, *_ in lost)
    print("按省统计:", dict(sorted(byp.items(), key=lambda x: -x[1])))
    byf = collections.Counter(f for *_, l, g in lost for f in l)
    print("按字段统计:", dict(byf.most_common()))
