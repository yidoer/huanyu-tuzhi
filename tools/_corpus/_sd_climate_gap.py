# -*- coding: utf-8 -*-
"""_sd_climate_gap.py — 山东 13 个无气候数据的条目，补父市气候并标「（X市域值）」。

这 13 条语料里确无任何气候节/气候模板（已逐文件核过），属真缺。父市条目有气候
数据，按本仓库既有惯例（37 省已有 89 条用「（X市域值）」标注父市值；见
_enrich_c.py）拷贝父市 climate 字典，每个值后追加「（X市域值）」，明示是全市的
数值、不是本区县自测值。这是标注来源，不是把父市值冒充本县值。

用法： uv run --project .. python -I _sd_climate_gap.py [--dry]
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLACES = os.path.normpath(os.path.join(HERE, "..", "..", "data", "places"))
UPDATED = "2026-10-14"

# 13 个缺口条目 -> 其父市
GAP = {
    "371002": "371000",  # 环翠区 <- 威海市
    "371102": "371100",  # 东港区 <- 日照市
    "371103": "371100",  # 岚山区 <- 日照市
    "371121": "371100",  # 五莲县 <- 日照市
    "371122": "371100",  # 莒县   <- 日照市
    "371311": "371300",  # 罗庄区 <- 临沂市
    "371321": "371300",  # 沂南县 <- 临沂市
    "371323": "371300",  # 沂水县 <- 临沂市
    "371325": "371300",  # 费县   <- 临沂市
    "371326": "371300",  # 平邑县 <- 临沂市
    "371327": "371300",  # 莒南县 <- 临沂市
    "371328": "371300",  # 蒙阴县 <- 临沂市
    "371329": "371300",  # 临沭县 <- 临沂市
}
CITYNAME = {"371000": "威海市", "371100": "日照市", "371300": "临沂市"}


def load(ad):
    with open(os.path.join(PLACES, ad + ".json"), encoding="utf-8") as f:
        return json.load(f)


def save(d):
    with open(os.path.join(PLACES, d["adcode"] + ".json"), "w",
              encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")


def mark(v: str, city: str) -> str:
    """给父市值追加「（X市域值）」；已有标记的不重复加。"""
    tag = f"（{city}域值）"
    if "市域值" in v:
        return v
    return v + tag


def main():
    dry = "--dry" in sys.argv
    n = 0
    for ad, city in sorted(GAP.items()):
        d = load(ad)
        assert d["level"] == "county", (ad, d["level"])
        if d.get("climate"):
            print(f"  - {ad} {d['name']} 已有气候，跳过")
            continue
        pc = load(city)["climate"]
        d["climate"] = {k: mark(v, CITYNAME[city]) for k, v in pc.items()}
        d["status"] = "草稿"
        d["updated"] = UPDATED
        if dry:
            print(f"  {ad} {d['name']:6s} <- {CITYNAME[city]}  {len(d['climate'])} 键")
        else:
            save(d)
        n += 1
    print(f"{'(dry) ' if dry else ''}处理 {n} 条")


if __name__ == "__main__":
    main()
