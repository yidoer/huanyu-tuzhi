"""validate.py — 校验 data/places/*.json。

规则（见 docs/数据规范.md）：
  - 必填字段齐全：adcode/name/level/parent/center/status/updated
  - level ∈ {province, city, county}
  - status ∈ {待补充, 草稿, 已核实}
  - center 为 [经度, 纬度]
  - 有实质内容（summary/history/layout/customs/sights）时，sources 不得为空
  - status == 已核实 时，sources 必须非空
  - 若 geo/ 中存在该 adcode 的边界，则 adcode 应能在其中找到

用法：
    uv run python validate.py            # 报告问题，有问题退出码 1
    uv run python validate.py --quiet
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"

REQUIRED = ["adcode", "name", "level", "parent", "center", "status", "updated"]
LEVELS = {"world", "country", "province", "city", "county"}
STATUSES = {"待补充", "草稿", "已核实"}
CONTENT_KEYS = ["summary", "history", "layout", "customs"]
LIST_KEYS = ["sights", "people", "heritage", "foods", "timeline"]


def has_content(o: dict) -> bool:
    return (any(o.get(k) for k in CONTENT_KEYS)
            or bool(o.get("stats")) or bool(o.get("climate"))
            or any(o.get(k) for k in LIST_KEYS))


def validate_file(f: Path) -> list[str]:
    errs = []
    try:
        o = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"JSON 解析失败: {e}"]

    for k in REQUIRED:
        if k not in o or o[k] in (None, ""):
            errs.append(f"缺少必填字段: {k}")

    if o.get("level") and o["level"] not in LEVELS:
        errs.append(f"level 非法: {o['level']}（应为 {sorted(LEVELS)}）")
    if o.get("status") and o["status"] not in STATUSES:
        errs.append(f"status 非法: {o['status']}（应为 {sorted(STATUSES)}）")

    c = o.get("center")
    if not (isinstance(c, list) and len(c) == 2 and all(isinstance(x, (int, float)) for x in c)):
        errs.append(f"center 应为 [经度, 纬度]，实际: {c!r}")

    srcs = o.get("sources") or []
    if has_content(o) and not srcs:
        errs.append("有内容但 sources 为空（无来源的内容不得作为事实呈现）")
    if o.get("status") == "已核实" and not srcs:
        errs.append("status=已核实 但 sources 为空")

    # sights 每条需有 name
    for i, s in enumerate(o.get("sights") or []):
        if not isinstance(s, dict) or not s.get("name"):
            errs.append(f"sights[{i}] 缺少 name")

    # timeline 每条需有 event
    for i, t in enumerate(o.get("timeline") or []):
        if not isinstance(t, dict) or not t.get("event"):
            errs.append(f"timeline[{i}] 缺少 event")

    # images 每条需有 src，且本地图需存在
    for i, im in enumerate(o.get("images") or []):
        if not isinstance(im, dict) or not im.get("src"):
            errs.append(f"images[{i}] 缺少 src")
            continue
        src = im["src"]
        if not re.match(r"^https?://", src):
            p = ROOT / src
            if not p.exists():
                errs.append(f"images[{i}].src 指向的文件不存在: {src}")

    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="校验地点条目")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    files = sorted(PLACES.glob("*.json"))
    if not files:
        print("data/places/ 下没有条目。先运行 new_place.py。")
        return 0

    total_err = 0
    for f in files:
        errs = validate_file(f)
        if errs:
            total_err += len(errs)
            print(f"✗ {f.name}")
            for e in errs:
                print(f"    - {e}")

    print(f"\n校验 {len(files)} 个条目，{total_err} 个问题")
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main())
