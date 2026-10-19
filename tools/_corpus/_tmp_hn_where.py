"""_tmp_hn_where.py — 列出名录中 where 列无法直接对到条目名的行（只读）。

用途：河南修复开工前的机械勘察。把 register 的 where 值与 data/places/41*.json
的真实条目名对齐，凡对不上的（旧县名/带市名前缀/多地名合写/跨省）逐行打印，
供人工裁定映射，绝不猜测。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

spec = importlib.util.spec_from_file_location("hn_audit", HERE / "_tmp_hn_audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def main() -> int:
    names = {}
    for f in sorted(PLACES.glob("41*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        names[j["name"]] = j["adcode"]
    rows = audit.register()

    unresolved = [r for r in rows if r["where"] not in names]
    print(f"register rows: {len(rows)}; unresolved rows: {len(unresolved)}")
    by_where: dict[str, list[dict]] = {}
    for r in unresolved:
        by_where.setdefault(r["where"], []).append(r)
    for w in sorted(by_where, key=lambda x: -len(by_where[x])):
        print(f"\n=== {w!r}  ({len(by_where[w])} 行) ===")
        for r in by_where[w]:
            print(f"  {r['name']} | 第{r['batch']}批 | {r['category']} | {r['era']}")

    # 候选 adcode 查表：供人工裁定旧县名/区名映射时核对
    print("\n\n######## 候选条目（按关键词）########")
    for kw in ("偃师", "淮阳", "许昌", "建安", "陕州", "陕县", "淇滨", "鹤壁",
               "龙亭", "安阳", "孟津", "尉氏", "范县", "清丰", "睢阳", "二七",
               "洛龙", "魏都", "祥符", "禹王台", "中原"):
        hits = [(f["adcode"], f["name"], f["level"], f["parent"])
                for f in (json.loads(p.read_text(encoding="utf-8"))
                          for p in sorted(PLACES.glob("41*.json")))
                if kw in f["name"]]
        print(f"[{kw}] " + " | ".join(f"{a} {n}({lv}/父{p})" for a, n, lv, p in hits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
