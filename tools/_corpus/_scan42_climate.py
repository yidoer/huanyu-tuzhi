"""_scan42_climate.py — 只读扫描：42 省缺 climate 的条目，语料里有什么。

输出每条的：语料字节数、是否消歧义页、是否含气候小节/关键字、
是否 transclude 气候模板、父市 adcode 与父市 climate 键。
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"

TMPL = re.compile(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}")
CLIM = re.compile(r"气候|氣候|氣温|气温|降水|无霜|無霜|季风|季風|毫米|℃|°C")


def load(ad: str) -> dict:
    return json.loads((PLACES / f"{ad}.json").read_text(encoding="utf-8"))


def main() -> int:
    parent_cl: dict[str, list[str]] = {}
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            parent_cl[f.stem] = list(o["climate"].keys())

    rows = []
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            continue
        ad = f.stem
        cf = list(WIKI.glob(f"{ad}_*.txt"))
        info = {"ad": ad, "name": o["name"], "parent": o.get("parent", ""),
                "size": 0, "disambig": False, "tmpl": "", "clim_hits": 0,
                "parent_has_cl": bool(parent_cl.get(o.get("parent", ""))),
                "corpus": cf[0].name if cf else None}
        if cf:
            t = cf[0].read_text(encoding="utf-8")
            info["size"] = len(t.encode("utf-8"))
            head = t[:600]
            info["disambig"] = ("消歧义" in head or "可以指" in head or "可指" in head)
            m = TMPL.search(t)
            info["tmpl"] = m.group(1).strip() if m else ""
            info["clim_hits"] = len(CLIM.findall(t))
        rows.append(info)

    print(f"{len(rows)} 条缺 climate")
    print("has_parent_clim:", sum(1 for r in rows if r["parent_has_cl"]))
    print("disambig:", sum(1 for r in rows if r["disambig"]))
    print("has_tmpl:", sum(1 for r in rows if r["tmpl"]))
    print("clim_hits>0:", sum(1 for r in rows if r["clim_hits"]))
    print()
    for r in rows:
        print(f"{r['ad']} {r['name']:<12} p={r['parent']} sz={r['size']:>6} "
              f"d={'D' if r['disambig'] else ' '} cl={r['clim_hits']:>3} "
              f"P={'P' if r['parent_has_cl'] else ' '} {r['tmpl']} {r['corpus']}")
    (HERE / "_scan42_climate.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
