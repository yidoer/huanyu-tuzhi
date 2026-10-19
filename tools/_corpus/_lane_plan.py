"""_lane_plan.py — 打印一个省里「每轮 city」及其条目、语料大小，用于派活。

用法：python -I _lane_plan.py 64
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"
DISAMBIG = ("消歧义", "可以指", "可指")


def main() -> int:
    prefix = sys.argv[1]
    ents = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        if len(f.stem) == 6 and f.stem.isdigit():
            o = json.loads(f.read_text(encoding="utf-8"))
            ents[o["adcode"]] = o
    # 每轮的 city 与它的条目。轮次口径直接取引擎的 cities_of，不按 adcode 形状猜：
    # 省直辖县级行政区（469001 五指山市、659001 石河子市…）自成一市轮。
    import importlib.util
    spec = importlib.util.spec_from_file_location("_bpc", HERE / "build_province_city.py")
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    cities = set(engine.cities_of(prefix))
    groups: dict[str, list[str]] = {}
    for ad in ents:
        key = ad if (ad.endswith("0000") or ad in cities) else ad[:4] + "00"
        groups.setdefault(key, []).append(ad)
    for city in sorted(groups):
        kids = sorted(groups[city])
        cname = ents[city]["name"]
        print(f"\n### 轮 {city} {cname}  （{len(kids)} 条）  输出文件 content_{city}.py")
        for ad in kids:
            o = ents[ad]
            # 语料文件名可能带括号消歧义后缀，按 adcode 前缀找
            hits = list(WIKI.glob(f"{ad}_*.txt"))
            if hits:
                txt = hits[0].read_text(encoding="utf-8", errors="ignore")
                size = len(txt.encode("utf-8"))
                flag = "  <-- 疑似消歧义页" if (size < 3000 and any(d in txt[:400] for d in DISAMBIG)) else ""
                print(f"    {ad} {o['name']:<10} {o['level']:<7} 语料 {size:>6}B  {hits[0].name}{flag}")
            else:
                print(f"    {ad} {o['name']:<10} {o['level']:<7} 语料 **缺失**")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
