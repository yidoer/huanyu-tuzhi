"""_tmp_hn_fields.py — 临时审计：河南省(41*)条目字段覆盖度（严格只读，不改任何数据）

扫描 data/places/41*.json，输出：
  1. 按 level（province/city/county）分组的字段覆盖表
  2. sights/heritage/people/timeline 总条目数与缺自带 source 的条目数
  3. 缺失字段最多的 20 个县级条目
  4. sources 数组为空或缺失的条目

用法： uv run --project .. python _tmp_hn_fields.py   （在 tools/_corpus 下）
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"


def ne_str(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def ne_dict(v) -> bool:
    return isinstance(v, dict) and len(v) > 0


def ne_list(v) -> bool:
    return isinstance(v, list) and len(v) > 0


# 任务指定的 14 个字段及其"非空"判定
FIELDS: list[tuple[str, object]] = [
    ("summary", ne_str),
    ("stats", ne_dict),
    ("climate", ne_dict),
    ("admin", ne_str),
    ("history", ne_str),
    ("timeline", ne_list),
    ("layout", ne_str),
    ("customs", ne_str),
    ("sights", ne_list),
    ("heritage", ne_list),
    ("people", ne_list),
    ("foods", ne_list),
    ("images", ne_list),
    ("sources", ne_list),
]

ITEM_KEYS = ["sights", "heritage", "people", "timeline"]


def main() -> int:
    files = sorted(PLACES.glob("41*.json"))
    entries = []
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        o["_file"] = f.name
        entries.append(o)

    levels = ["province", "city", "county"]
    groups = {lv: [e for e in entries if e.get("level") == lv] for lv in levels}
    other = [e for e in entries if e.get("level") not in levels]
    print(f"文件总数: {len(entries)}  province={len(groups['province'])} "
          f"city={len(groups['city'])} county={len(groups['county'])} other={len(other)}")

    # ---- 1) 覆盖表 ----
    for lv in levels:
        g = groups[lv]
        n = len(g)
        if n == 0:
            continue
        print(f"\n== {lv} (n={n}) ==")
        for name, pred in FIELDS:
            cnt = sum(1 for e in g if pred(e.get(name)))
            print(f"  {name:9s} {cnt:3d}/{n}  ({cnt * 100 // n}%)")

    # ---- 2) 子条目总数 & 缺自带 source ----
    print("\n== 子条目统计（总条目数 / 缺 source 的条目数） ==")
    for key in ITEM_KEYS:
        total = missing = 0
        for e in entries:
            for it in e.get(key) or []:
                total += 1
                if not (isinstance(it, dict) and it.get("source")):
                    missing += 1
        print(f"  {key:9s} {total:4d} 条 / 缺 source {missing:4d} 条")

    # ---- 3) 县级缺失字段最多的 20 个 ----
    county_rows = []
    for e in groups["county"]:
        missing = [name for name, pred in FIELDS if not pred(e.get(name))]
        county_rows.append((len(missing), str(e.get("adcode", "?")),
                            str(e.get("name", "?")), missing))
    county_rows.sort(key=lambda t: (-t[0], t[1]))
    print("\n== 县级缺失字段最多的 20 个 ==")
    for cnt, ad, nm, missing in county_rows[:20]:
        print(f"  {ad} {nm}: 缺{cnt}项 [{','.join(missing) if missing else '-'}]")
    dist = Counter(c for c, *_ in county_rows)
    print("  全体县级缺失数分布:", dict(sorted(dist.items(), reverse=True)))

    # ---- 4) sources 为空或缺失 ----
    print("\n== sources 为空或缺失的条目 ==")
    bad = [(str(e.get("adcode", "?")), str(e.get("name", "?")),
            str(e.get("level", "?"))) for e in entries if not ne_list(e.get("sources"))]
    print(f"  共 {len(bad)} 条")
    for ad, nm, lv in bad:
        print(f"    {ad} {nm} ({lv})")

    # ---- 5) 自检：与 qa_sources.py 口径交叉核对（city+county 非空计数应一致）----
    print("\n== 自检 ==")
    cc = groups["city"] + groups["county"]
    print(f"  city+county = {len(cc)}（qa_sources 检查 174 个）")
    for name, pred in FIELDS:
        cnt = sum(1 for e in cc if pred(e.get(name)))
        print(f"  {name:9s} {cnt}/174")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
