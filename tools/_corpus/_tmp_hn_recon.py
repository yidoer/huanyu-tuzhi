"""_tmp_hn_recon.py — 落库前对照：名录每行的处置（新增/补level/已落库/未匹配）。

把 _tmp_hn_audit 的对账口径与 build_henan_nhi 的实际输入对齐，逐行说明它将
如何被处理，重点看「已落库」里 level 未标国保的行（对账 A 档）有没有漏。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
LIST_URL = "https://zh.wikipedia.org/wiki/河南省境内的全国重点文物保护单位列表"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


audit = load("_tmp_hn_audit")
wmap = load("_hn_where_map")
bn = load("build_henan_nhi")


def base(s: str) -> str:
    return re.split(r"[（(]", s or "")[0].strip()


def main() -> int:
    entries = {}
    for f in sorted(PLACES.glob("41*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        entries[j["adcode"]] = j
    names = {j["name"]: ad for ad, j in entries.items()}

    rows = audit.register()
    buckets = {"NEW": [], "UPGRADE": [], "PRESENT": [], "UNMATCHED": []}
    for r in rows:
        for nm in wmap.resolve(r["where"], set(names), "河南省"):
            ad = names[nm]
            j = entries[ad]
            idx = {}
            for s in j.get("sights", []):
                idx.setdefault(s.get("name", ""), s)
                idx.setdefault(base(s.get("name", "")), s)
            hit = idx.get(r["name"]) or idx.get(base(r["name"]))
            if hit is None:
                buckets["UNMATCHED"].append((ad, j["name"], r))
            elif "全国重点文物保护单位" not in (hit.get("level") or ""):
                buckets["UPGRADE"].append((ad, j["name"], r, hit))
            else:
                buckets["PRESENT"].append((ad, j["name"], r, hit))

    print(f"NEW(将新增)={len(buckets['NEW'])} UNMATCHED={len(buckets['UNMATCHED'])}")
    print(f"UPGRADE(同名补level)={len(buckets['UPGRADE'])} PRESENT(已标国保)={len(buckets['PRESENT'])}")

    print("\n== UPGRADE 明细（同名 sight 未标国保）==")
    for ad, pl, r, hit in buckets["UPGRADE"]:
        print(f"  {ad} {pl}: 名录「{r['name']}」第{r['batch']}批 → 现有 "
              f"name={hit.get('name')!r} level={hit.get('level')!r}")

    # 已标国保但不是名录正式名的：可能是异名/子项，打印出来抽查
    print("\n== PRESENT 中名称与名录不一致的（异名对应，抽查）==")
    n = 0
    for ad, pl, r, hit in buckets["PRESENT"]:
        if hit.get("name") != r["name"]:
            n += 1
            if n <= 25:
                print(f"  {ad} {pl}: 名录「{r['name']}」↔ 条目「{hit.get('name')}」")
    print(f"  共 {n} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
