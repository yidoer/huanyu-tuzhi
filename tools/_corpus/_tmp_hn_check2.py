"""_tmp_hn_check2.py — 先落库前自检：映射覆盖率 + 与现有 sights 的重名碰撞（只读）。"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


audit = load("_tmp_hn_audit")
wmap = load("_hn_where_map")


def main() -> int:
    entries = {}
    for f in sorted(PLACES.glob("41*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        entries[j["name"]] = j
    names = set(entries)

    rows = audit.register()
    bucket = "河南省"
    by_ad: dict[str, list[dict]] = {}
    failures: list[tuple[str, str]] = []
    for r in rows:
        try:
            for nm in wmap.resolve(r["where"], names, bucket):
                by_ad.setdefault(entries[nm]["adcode"], []).append(r)
        except KeyError as e:
            failures.append((r["name"], str(e)))

    resolved_rows = sum(len(v) for v in by_ad.values())
    print(f"register rows: {len(rows)} → 落库条目数(含跨地重复计): {resolved_rows}")
    print(f"映射失败: {len(failures)}")
    for n, e in failures:
        print(f"  ! {n}: {e}")

    print(f"覆盖条目数: {len(by_ad)}")
    top = sorted(by_ad.items(), key=lambda kv: -len(kv[1]))[:8]
    for ad, rs in top:
        print(f"  {ad} {entries_of(entries, ad)}: {len(rs)} 项")

    # 与现有 sights 的重名碰撞（同名视为已落库，不重复添加）
    dup_total = 0
    dup_samples = []
    for ad, rs in by_ad.items():
        j = entries[entries_of(entries, ad)]
        have = {s.get("name", "") for s in j.get("sights", [])}
        for r in rs:
            base = r["name"].split("（")[0]
            if r["name"] in have or base in have:
                dup_total += 1
                if len(dup_samples) < 12:
                    dup_samples.append(f"{ad} {r['name']}")
    print(f"\n与现有 sights 同名（将被视为已落库）: {dup_total}")
    for s in dup_samples:
        print("   ", s)
    return 0


def entries_of(entries: dict, ad: str) -> str:
    for n, j in entries.items():
        if j["adcode"] == ad:
            return n
    return "?"


if __name__ == "__main__":
    raise SystemExit(main())
