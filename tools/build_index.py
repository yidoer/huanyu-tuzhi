"""build_index.py — 扫描 data/places/ 生成 data/index.json。

用法：
    uv run python build_index.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
OUT = ROOT / "data" / "index.json"

ORDER = {"country": 0, "province": 1, "city": 2, "county": 3}


def main() -> int:
    entries = []
    for f in sorted(PLACES.glob("*.json")):
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  ✗ {f.name}: {e}")
            continue
        entries.append({
            "adcode": str(o.get("adcode", f.stem)),
            "name": o.get("name", f.stem),
            "level": o.get("level", ""),
            "parent": o.get("parent", ""),
            "status": o.get("status", "待补充"),
            "has_content": bool(
                o.get("summary") or o.get("history") or o.get("layout")
                or o.get("customs") or o.get("sights")
            ),
        })

    entries.sort(key=lambda e: (ORDER.get(e["level"], 9), e["adcode"]))
    OUT.write_text(
        json.dumps({"count": len(entries), "places": entries}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with_content = sum(1 for e in entries if e["has_content"])
    print(f"✓ {len(entries)} 个条目（其中 {with_content} 个有内容）→ {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
