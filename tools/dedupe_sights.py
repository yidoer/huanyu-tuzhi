"""dedupe_sights.py — 去掉条目内同名重复的名胜记录。

背景：验收发现 610681 子长市 把同一处国保登记了两遍（where 一次写「子长县」、
一次写「子长市」，来源一次是省国保名录、一次是子长市维基页）。这类重复来自
「撤县设市」前后两份登记同时落库，页面上会把同一处名胜显示两次。

规则：同一条目内 `name` **与 `level` 都相同**的 sights 只保留第一条（先出现的
通常是名录层、来源更硬），其余丢弃；丢弃前打印出来，便于人工复核。

不能只按 name 去重：云冈石窟在 140200 大同市 里有两条，一条是「全国重点文物
保护单位（第一批，1961）」的名录登记，一条是「世界文化遗产」的叙述，级别不同、
信息互补，按 name 去重会把世界遗产那条删掉（2026-11-26 实测）。

用法：
    uv run python dedupe_sights.py            # 只报告
    uv run python dedupe_sights.py --apply
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    total = 0
    for f in sorted(glob.glob(str(PLACES / "*.json"))):
        p = Path(f)
        d = json.loads(p.read_text(encoding="utf-8"))
        sights = d.get("sights") or []
        seen: set[str] = set()
        keep = []
        dropped = []
        for s in sights:
            n = (s.get("name") or "").strip()
            lv = (s.get("level") or "").strip()
            key = (n, lv)
            if n and key in seen:
                dropped.append(s)
                continue
            seen.add(key)
            keep.append(s)
        if not dropped:
            continue
        total += len(dropped)
        print(f"{p.stem} {d.get('name')}: 去掉 {len(dropped)} 条重复")
        for s in dropped:
            print(f"    - {s.get('name')} | {s.get('where')} | {s.get('source')}")
        if apply:
            d["sights"] = keep
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(("[APPLY] " if apply else "[DRY] ") + f"重复记录 {total} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())