"""Coverage audit: every national ICH item in the Shanxi S1 register should appear
in the heritage of the entry whose bucket it landed in.

Direction: 漏 — an item the register attributes to a county/city that the entry
never lists. A missing item looks exactly like a county that has none, which is
why this direction cannot be skipped (see AGENTS.md on the two-sided audit).

Bucket source: tools/_corpus/_index/shanxi_ich_by_county.json, built by
build_index_shanxi_ich.py from _ih_shanxi.json (S1, ihchina.cn).

Usage: uv run --project .. python -I audit_shanxi_ich_coverage.py [prefix=14]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
INDEX = HERE / "_index" / "shanxi_ich_by_county.json"


def norm(s: str) -> str:
    return re.sub(r"[\s（）()·、]", "", s or "")


def base(s: str) -> str:
    return re.sub(r"[\s·]", "", re.split(r"[（(]", s or "")[0])


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "14"
    by_county = json.loads(INDEX.read_text(encoding="utf-8"))
    print(f"buckets in index: {len(by_county)}")

    missing: list[str] = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        rows = by_county.get(j["adcode"], [])
        if not rows:
            continue
        have = {norm(h["name"]) for h in j.get("heritage", [])}
        have |= {norm(base(h["name"])) for h in j.get("heritage", [])}
        for r in rows:
            if norm(r["name"]) in have or norm(base(r["name"])) in have:
                continue
            missing.append(
                f"{j['adcode']} {j['name']:10s} | {r['name']:34s} | "
                f"{r['batch']} {r['year']} | where={r['where']}")

    if missing:
        print(f"\nMISSING from entries ({len(missing)}):")
        for x in missing:
            print("  " + x)
        return 1
    print("\nevery register item is present in its bucket entry's heritage")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
