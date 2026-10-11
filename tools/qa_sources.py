"""qa_sources.py — 补全质量抽检（比 validate.py 更严）

检查：
  - JSON 合法
  - 有实质内容时 sources 非空
  - sights / people / timeline 每条都有 source（协议要求）
  - 段落字段非空时，sources 至少有一条
  - 统计各字段的覆盖率

用法：
    uv run python qa_sources.py            # 全量
    uv run python qa_sources.py 4106       # 只看某市（adcode 前缀）
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"

PER_ITEM_SOURCE = ["sights", "people", "timeline"]
FIELDS = ["alias", "climate", "customs", "layout", "history",
          "timeline", "sights", "people", "heritage", "foods", "images"]


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else ""
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    meta = {str(p["adcode"]): p for p in idx["places"]}

    problems = []
    cover = Counter()
    n = 0

    for f in sorted(PLACES.glob("*.json")):
        adcode = f.stem
        if prefix and not adcode.startswith(prefix):
            continue
        m = meta.get(adcode, {})
        if m.get("level") not in ("city", "county"):
            continue
        n += 1
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            problems.append(f"{adcode} JSON 非法: {e}")
            continue

        for k in FIELDS:
            if o.get(k):
                cover[k] += 1

        # 有内容须有来源
        has = any(o.get(k) for k in ("summary", "history", "layout", "customs")) \
            or bool(o.get("stats")) or bool(o.get("climate")) \
            or any(o.get(k) for k in ("sights", "people", "heritage", "foods", "timeline"))
        if has and not (o.get("sources") or []):
            problems.append(f"{adcode} 有内容但无 sources")

        # 逐条来源
        for key in PER_ITEM_SOURCE:
            for i, it in enumerate(o.get(key) or []):
                if isinstance(it, dict) and not it.get("source"):
                    problems.append(f"{adcode} {key}[{i}] 缺 source（{it.get('name') or it.get('event','')[:20]}）")

    print(f"检查 {n} 个市/县条目")
    print("\n字段覆盖：")
    for k in FIELDS:
        print(f"  {k:10s} {cover[k]:3d}/{n}  ({100*cover[k]//max(n,1)}%)")
    print(f"\n问题 {len(problems)} 项")
    for p in problems[:60]:
        print("  -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
