# _audit_regression.py — 查「相对 HEAD 有没有字段从非空变成空」。
#
# 这套流水线最大的风险不是漏字段，而是**静默抹掉已有的、有据可查的内容**：
# 某市的 builder 从脚本内的字面量表重建条目，而那张表不含早前几轮补进去的
# 省保、气候、民俗，于是重建 = 用更差的版本覆盖更好的版本。
#
# 判据：对每个条目、每个字段，比较 HEAD 与工作区：
#   HEAD 非空 且 工作区为空  → 回归（内容被抹）
# 列表字段（sights/people/timeline/foods/heritage/sources/images）另比**条数**，
# 条数减少就是删条，也要报出来。
#
# 用法：python -I _audit_regression.py [前缀...]
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PLACES = ROOT / "data" / "places"

SCALAR = ["alias", "summary", "climate", "layout", "customs", "history",
          "admin", "stats"]
LISTS = ["sights", "people", "timeline", "foods", "heritage", "sources",
         "images", "districts"]


def head_json(rel: str) -> dict | None:
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], capture_output=True,
                       cwd=str(ROOT))
    if r.returncode:
        return None
    try:
        return json.loads(r.stdout.decode("utf-8"))
    except Exception:
        return None


def nonempty(v) -> bool:
    return v not in (None, "", [], {})


def main() -> int:
    prefixes = [a for a in sys.argv[1:] if a.isdigit()] or [
        "14", "32", "33", "34", "35", "37", "41", "42", "44"]
    grand = 0
    for p in prefixes:
        lost_fields = 0
        lost_items = 0
        reports: list[str] = []
        for f in sorted(PLACES.glob(f"{p}*.json")):
            o = json.loads(f.read_text(encoding="utf-8"))
            h = head_json(f"data/places/{f.name}")
            if h is None:
                continue
            for k in SCALAR:
                if nonempty(h.get(k)) and not nonempty(o.get(k)):
                    lost_fields += 1
                    reports.append(f"    {o['adcode']} {o['name']}: {k} 被清空")
            for k in LISTS:
                a, b = h.get(k) or [], o.get(k) or []
                na = len(a) if isinstance(a, list) else (1 if nonempty(a) else 0)
                nb = len(b) if isinstance(b, list) else (1 if nonempty(b) else 0)
                if nb < na:
                    lost_items += na - nb
                    reports.append(
                        f"    {o['adcode']} {o['name']}: {k} {na}→{nb} "
                        f"（少 {na-nb}）")
        flag = "  ✗ 有回归" if (lost_fields or lost_items) else "  ✓"
        print(f"{p}: 清空字段 {lost_fields}, 减少列表项 {lost_items}{flag}")
        for r in reports[:12]:
            print(r)
        if len(reports) > 12:
            print(f"    …另有 {len(reports)-12} 条")
        grand += lost_fields + lost_items
    print(f"\n合计回归项：{grand}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
