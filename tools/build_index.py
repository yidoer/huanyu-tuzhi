"""build_index.py — 扫描 data/places/ 生成 data/index.json。

「是否有内容」的口径**直接复用 validate.py 的 has_content**：此前这里另写了
一份（只看 summary/history/layout/customs/sights），与 validate.py 那份
（还含 stats/climate 与 sights/people/heritage/foods/timeline）分叉，同一个条目
在索引里与校验器里能得出两种答案（如 632825）。两处定义必须只有一份，
否则「有内容」这句话在不同页面、不同脚本里含义不同。

用法：
    uv run python build_index.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# 与 validate.py 共用同一份 has_content。显式把 tools/ 放进 sys.path：用
# `python -I`（隔离模式，其中的 -P 会把脚本目录从 sys.path 去掉）运行时，
# 同级模块默认导不进来。
sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import has_content  # noqa: E402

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
            "has_content": has_content(o),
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
