"""apply_name_fix.py — 把 build_europe.py 的 NAME_FIX 应用到**已有**条目上

`build_europe.py` 的 `write_place` 只刷新「还没有正文」的骨架：一个条目一旦被内容层
补上正文，重建时就会跳过它，于是后来加进 `NAME_FIX` 的中文名永远落不到条目上
（摩尔多瓦 13 个区就是这样：名字表写对了，索引里还是 `Chisinau`）。

本脚本只做一件事：把 `NAME_FIX` 里的名字写进条目与 `geo/` 要素，不动任何其他字段。
它顺带把原来的拉丁名挪进 `alias`（读者仍能按原名搜到），并把旧名记进
`nameFixedFrom`，便于回查。

用法：
    uv run python apply_name_fix.py --dry
    uv run python apply_name_fix.py
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_europe import NAME_FIX  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"


def main() -> int:
    ap = argparse.ArgumentParser(description="应用 NAME_FIX 到已有条目与 geo 要素")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    n_place = n_geo = 0
    for code, name in sorted(NAME_FIX.items()):
        f = PLACES / f"{code}.json"
        if f.exists():
            o = json.loads(f.read_text(encoding="utf-8"))
            if o.get("name") != name:
                old = o.get("name") or ""
                o["name"] = name
                # 原名留在 alias，搜索仍能命中
                if old and all(ord(c) < 128 for c in old):
                    o["alias"] = old
                o["nameFixedFrom"] = old
                o["updated"] = date.today().isoformat()
                n_place += 1
                if not args.dry:
                    f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
                print(f"  条目 {code}: {old!r} → {name}")

    # geo 要素里也带着 name，地图标注直接读它，必须一起改
    for g in GEO.glob("*.json"):
        try:
            gj = json.loads(g.read_text(encoding="utf-8"))
        except Exception:
            continue
        changed = False
        for feat in gj.get("features", []):
            p = feat.get("properties") or {}
            code = str(p.get("adcode") or "")
            want = NAME_FIX.get(code)
            if want and p.get("name") != want:
                p["name"] = want
                changed = True
        if changed:
            n_geo += 1
            if not args.dry:
                g.write_text(json.dumps(gj, ensure_ascii=False, separators=(",", ":")),
                             encoding="utf-8")

    print(f"{'（dry）' if args.dry else ''}改条目 {n_place} 个、geo 文件 {n_geo} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
