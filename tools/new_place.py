"""new_place.py — 从 geo/ 边界数据生成地点条目骨架。

用法：
    uv run python new_place.py --adcode 410300
    uv run python new_place.py --all-henan        # 为河南 18 市全部生成骨架
    uv run python new_place.py --adcode 410300 --force   # 覆盖已有
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "geo"
PLACES = ROOT / "data" / "places"

HENAN_CITIES = [
    "410100", "410200", "410300", "410400", "410500", "410600",
    "410700", "410800", "410900", "411000", "411100", "411200",
    "411300", "411400", "411500", "411600", "411700", "419001",
]


def find_feature(adcode: str):
    """在 geo/ 中查找该 adcode 的 feature（可能出现在父级文件里）。"""
    # 直接文件
    direct = GEO / f"{adcode}.json"
    if direct.exists():
        obj = json.loads(direct.read_text(encoding="utf-8"))
        # 该文件本身就是它的下级集合；它的自身信息需从父级找
    # 在所有 geo 文件中找该 adcode 作为 feature
    for f in GEO.glob("*.json"):
        try:
            obj = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        feats = obj.get("features")
        if not feats:
            continue
        for feat in feats:
            p = feat.get("properties", {})
            if str(p.get("adcode")) == adcode:
                return p
    return None


def level_of(adcode: str) -> str:
    if adcode.endswith("0000"):
        return "province"
    if adcode.endswith("00"):
        return "city"
    return "county"


def parent_of(adcode: str) -> str:
    if adcode.endswith("0000"):
        return "100000"
    if adcode.endswith("00"):
        return adcode[:2] + "0000"
    return adcode[:4] + "00"


def make_skeleton(adcode: str, force: bool) -> bool:
    out = PLACES / f"{adcode}.json"
    if out.exists() and not force:
        print(f"  跳过 {adcode}（已存在，用 --force 覆盖）")
        return False
    p = find_feature(adcode)
    if not p:
        print(f"  ✗ {adcode} 在 geo/ 中找不到，请先 fetch_geo")
        return False
    obj = {
        "adcode": adcode,
        "name": p.get("name", adcode),
        "alias": "",
        "level": level_of(adcode),
        "parent": parent_of(adcode),
        "center": p.get("center") or p.get("centroid"),
        "status": "待补充",
        "summary": "",
        "stats": {},
        "climate": {},
        "admin": "",
        "history": "",
        "timeline": [],
        "layout": "",
        "customs": "",
        "sights": [],
        "people": [],
        "heritage": [],
        "foods": [],
        "districts": [],
        "images": [],
        "sources": [],
        "updated": date.today().isoformat(),
    }
    PLACES.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  ✓ {adcode} {obj['name']}")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="生成地点条目骨架")
    ap.add_argument("--adcode")
    ap.add_argument("--all-henan", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.all_henan:
        targets = ["410000"] + HENAN_CITIES
    elif args.adcode:
        targets = [args.adcode]
    else:
        ap.print_help()
        return 1

    print(f"生成 {len(targets)} 个骨架")
    ok = sum(make_skeleton(a, args.force) for a in targets)
    print(f"完成：{ok} 个新建")
    return 0


if __name__ == "__main__":
    sys.exit(main())
