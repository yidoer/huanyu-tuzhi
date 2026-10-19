"""Audit: does every 文物保护单位 in the S1/S2 registers appear in its entry's `sights`?

Reverse direction of build_shandong_shengbao.py / build_shandong_nhi.py — they add,
this checks. Both Shandong registers were reduced to per-adcode indexes when they
were built, so this compares those indexes against the entries directly:

  _index/shandong_shengbao_by_county.json   山东省文物保护单位 (16 Navbox 模板)
  _index/shandong_nhi_by_county.json        全国重点文物保护单位 (官方名录的维基转录)

Deliberately one-directional: the national index is placed on adcodes from a
free-text 所在地, so it can attribute a site to a county the provincial template
does not list, and the two registers are complementary in places. A site present
in an entry but absent from an index is not necessarily wrong; a site the register
gives to a county and the entry omits is the failure that looks like "this county
has few sites".

Usage: uv run --project .. python -I audit_shandong_sights.py [adcode-prefix]
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
REGISTERS = [
    ("山东省文物保护单位", HERE / "_index" / "shandong_shengbao_by_county.json"),
    ("全国重点文物保护单位", HERE / "_index" / "shandong_nhi_by_county.json"),
]

prefix = sys.argv[1] if len(sys.argv) > 1 else "37"

total_missing = 0
for label, path in REGISTERS:
    reg = json.loads(path.read_text(encoding="utf-8"))
    missing, noentry, checked = [], [], 0
    for ad, sites in sorted(reg.items()):
        if not ad.startswith(prefix):
            continue
        p = PLACES / f"{ad}.json"
        if not p.exists():
            noentry.append(ad)
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        have = {s["name"] for s in d.get("sights", [])}
        miss = [s["name"] for s in sites if s["name"] not in have]
        checked += 1
        if miss:
            missing.append((ad, d["name"], miss))
    n = sum(len(v) for a, v in reg.items() if a.startswith(prefix))
    print(f"\n=== {label}：前缀 {prefix} 共 {n} 条，涉及 {checked} 个区县 ===")
    print(f"名录有、条目缺 的区县数: {len(missing)}")
    for ad, nm, miss in missing:
        print(f"  {ad} {nm}: 缺 {len(miss)} — {miss}")
    if noentry:
        print(f"  无对应条目: {noentry}")
    total_missing += len(missing)

print(f"\n合计缺漏区县 {total_missing}")
raise SystemExit(1 if total_missing else 0)
