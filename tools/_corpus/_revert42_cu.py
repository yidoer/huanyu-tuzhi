"""_revert42_cu.py — 把上一轮写的「市域民俗」customs 还原为备份里的空值，
以便用逐字引用父市原文的新版重跑（幂等，可重复运行）。
"""
from __future__ import annotations

import json
import pathlib

PLACES = (pathlib.Path(__file__).resolve().parents[2] / "data" / "places")
BAK = pathlib.Path("C:/Users/34748/AppData/Local/Temp/hubei_bak")


def main() -> int:
    n = 0
    for f in sorted(PLACES.glob("42*.json")):
        b = json.loads((BAK / f.name).read_text(encoding="utf-8"))
        c = json.loads(f.read_text(encoding="utf-8"))
        txt = (c.get("customs") or "")
        if not txt.startswith("〔"):
            continue
        c["customs"] = b.get("customs", "")
        # 去掉上一轮加的父市来源条目
        c["sources"] = [s for s in c.get("sources", [])
                        if "民俗为市域" not in (s.get("title") or "")]
        f.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        n += 1
    print(f"还原 {n} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
