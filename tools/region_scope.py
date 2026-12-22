"""region_scope.py — 按区域口径统计条目与来源数。

背景：`data/places/` 现在同时装着两批条目——中国区（6 位数字 adcode）与
海外区（如 AT-1、PL-SK-014 这类国家码前缀）。`tools/xianyu_check.py`、
`qa_sources.py` 等历史脚本都是**全库**口径，混入海外区之后，
宣发文案里的「N 条来源」会对不上（实测 14,200 → 19,187）。

本脚本给出分区域的实际数字，供文案与验收引用；不修改任何数据。

用法：
    uv run python region_scope.py
"""
from __future__ import annotations

import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"

CN_PROV = {"11", "12", "13", "14", "15", "21", "22", "23", "31", "32", "33",
           "34", "35", "36", "37", "41", "42", "43", "44", "45", "46", "50",
           "51", "52", "53", "54", "61", "62", "63", "64", "65", "71", "81", "82"}


def region_of(adcode: str) -> str:
    a = str(adcode or "")
    if len(a) == 6 and a.isdigit():
        return "cn" if a[:2] in CN_PROV else "other"
    return "other"


def main() -> int:
    tot = {"cn": {}, "other": {}}
    for f in sorted(glob.glob(str(PLACES / "*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        reg = region_of(d.get("adcode"))
        bucket = tot[reg]
        bucket["places"] = bucket.get("places", 0) + 1
        for k in ("sources", "sights", "heritage", "images", "people", "foods"):
            bucket[k] = bucket.get(k, 0) + len(d.get(k) or [])
        lv = d.get("level") or "?"
        bucket["level_" + lv] = bucket.get("level_" + lv, 0) + 1

    for reg, name in (("cn", "中国区"), ("other", "海外区")):
        b = tot[reg]
        print(f"== {name} ==")
        for k in sorted(b):
            print(f"  {k:<14}{b[k]:>7}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())