"""_scan42_cl2.py — 精确扫描 42 缺气候条目语料里的气候线索。

分三类：
  A. infobox 的 |climate / |temperature_mean / |precipitation / |climate_type
  B. 正文含「气候/氣候」的整句
  C. 「气候」小节段落
只报告，不写数据。
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"

IB = re.compile(r"\|\s*(climate|climate_type|temperature_mean|precipitation|"
                r"mean_temperature|climate_type)\s*=\s*([^\n|}]*)")


def sent(t: str, rex: re.Pattern) -> list[str]:
    out = []
    for m in rex.finditer(t):
        a = max(0, m.start() - 60)
        b = min(len(t), m.end() + 120)
        s = t[a:b].replace("\n", " ")
        out.append(s)
    return out


def main() -> int:
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            continue
        cf = list(WIKI.glob(f"{f.stem}_*.txt"))
        if not cf:
            print(f"{f.stem} {o['name']}: NO CORPUS")
            continue
        t = cf[0].read_text(encoding="utf-8")
        ibx = IB.findall(t)
        ibx = [(k, v.strip()) for k, v in ibx if v.strip()]
        hits = sent(t, re.compile(r"气候|氣候"))
        hits = [h for h in hits if "== 气候" in h or "气候" in h or "氣候" in h]
        if ibx or hits:
            print(f"\n### {f.stem} {o['name']}")
            for k, v in ibx:
                print(f"   IB {k} = {v}")
            for h in hits[:3]:
                print(f"   TX ...{h.strip()[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
