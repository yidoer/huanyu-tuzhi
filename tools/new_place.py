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

# 湖北 12 地级市 + 1 自治州 + 4 省直辖县级行政区（与 geo/420000.json 一致）
HUBEI_CITIES = [
    "420100", "420200", "420300", "420500", "420600", "420700",
    "420800", "420900", "421000", "421100", "421200", "421300",
    "422800", "429004", "429005", "429006", "429021",
]

# 安徽 16 个地级市（与 geo/340000.json 一致；无省直辖县级行政区，
# 巢湖市 2011 年撤销并入合肥等市，故无 341400）
ANHUI_CITIES = [
    "340100", "340200", "340300", "340400", "340500", "340600",
    "340700", "340800", "341000", "341100", "341200", "341300",
    "341500", "341600", "341700", "341800",
]

SHANDONG_CITIES = [
    "370100", "370200", "370300", "370400", "370500", "370600",
    "370700", "370800", "370900", "371000", "371100", "371300",
    "371400", "371500", "371600", "371700",
]

# 山西 11 个地级市（与 geo/140000.json 一致；无省直辖县级行政区）
SHANXI_CITIES = [
    "140100", "140200", "140300", "140400", "140500", "140600",
    "140700", "140800", "140900", "141000", "141100",
]

# 全国 34 个省级行政区（与 fetch_geo.PROVINCES 保持一致）
PROVINCES = [
    "110000", "120000", "130000", "140000", "150000",
    "210000", "220000", "230000",
    "310000", "320000", "330000", "340000", "350000", "360000",
    "370000", "410000", "420000", "430000",
    "440000", "450000", "460000",
    "500000", "510000", "520000", "530000", "540000",
    "610000", "620000", "630000", "640000", "650000",
    "710000", "810000", "820000",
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


def is_province_direct(adcode: str) -> bool:
    """省直辖县级行政区：第 3–4 位为 90–99，如 419001 济源市、429004 仙桃市。

    它们与地级市同级（`level: city`），但直接隶属省，没有中间的「市」层。
    """
    return (len(adcode) == 6 and not adcode.endswith("0000")
            and not adcode.endswith("00") and adcode[2:4] >= "90")


# 直辖市与特别行政区：省之下直接就是区（县），中间没有地级市这一层。
# 北京 110101 东城区、上海 310101 黄浦区、澳门 820001 花地玛堂区……
# 它们在体系里占的是 `city` 层的位置（world→country→province→city→county），
# 否则下钻会在省这一层断掉——省界文件的每个 feature 都是 district。
# 台湾同理：省之下直接是 22 个县市（无地级市），由 build_taiwan.py 生成。
DIRECT_ADMIN = {"110000", "120000", "310000", "500000",
                "710000", "810000", "820000"}


def level_of(adcode: str) -> str:
    if adcode.endswith("0000"):
        return "province"
    if adcode.endswith("00") or is_province_direct(adcode):
        return "city"
    # 直辖市/特区的区县直接挂在省下，占 city 层（无中间地级市）。
    if adcode[:2] + "0000" in DIRECT_ADMIN:
        return "city"
    return "county"


def county_adcodes(cities: list[str]) -> list[str]:
    """从 geo/{city}.json 收集各市下辖的全部区县 adcode。"""
    codes: list[str] = []
    for city in cities:
        f = GEO / f"{city}.json"
        if not f.exists():
            continue
        try:
            obj = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for feat in obj.get("features", []):
            ad = str(feat.get("properties", {}).get("adcode", "")).strip()
            if ad:
                codes.append(ad)
    return codes


def province_cities(province: str) -> list[str]:
    """省级 adcode -> 该省下辖的市级 adcode（含省直辖县级行政区）。

    以 geo/{province}.json（省界文件，本身就是「省 + 全部下级」的
    FeatureCollection）为唯一依据，而不是为每个省再抄一份硬编码市列表：
    那些常量（HENAN_CITIES 等）会随区划调整腐坏，而 geo/ 本身就是抓取结果。

    关键是必须把省直辖县级行政区也算进来——海南的 469001–469030（五指山市、
    琼海市、儋州市、澄迈县…）与新疆的 659001–659010（石河子市…）在行政级别上
    与地级市同级、直接隶属省，但它们**没有自己的 geo/{adcode}.json**
    （DataV 对它们返回 404），所以不能靠扫 geo/ 文件名发现；漏掉它们会让
    海南省保名录里 17 条记录全部 unmatched，而条目其实本该存在。
    """
    f = GEO / f"{province}.json"
    if not f.exists():
        return []
    try:
        obj = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for feat in obj.get("features", []):
        ad = str((feat.get("properties") or {}).get("adcode") or "").strip()
        if len(ad) == 6 and ad.isdigit() and ad != province:
            # 直辖市/特区的下级区县同样直接挂在省下，须一并算作 city 层。
            if ad.endswith("00") or is_province_direct(ad) \
                    or province in DIRECT_ADMIN:
                out.append(ad)
    return sorted(out)


def parent_of(adcode: str) -> str:
    if adcode.endswith("0000"):
        return "100000"
    if adcode.endswith("00") or is_province_direct(adcode):
        return adcode[:2] + "0000"
    # 直辖市/特区的区县：父级是省本身，不是不存在的「市」。
    if adcode[:2] + "0000" in DIRECT_ADMIN:
        return adcode[:2] + "0000"
    return adcode[:4] + "00"


def direct_children(adcode: str) -> list[dict]:
    """从 geo/{adcode}.json 取直接下级，作为 districts。

    市/省的 districts 是它的直接下级（区县 / 地级市）。区县自己没有 geo 文件
    （DataV 对无下级者返回 404），返回空表。
    """
    f = GEO / f"{adcode}.json"
    if not f.exists():
        return []
    try:
        obj = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for feat in obj.get("features", []):
        p = feat.get("properties", {})
        ad = str(p.get("adcode", "")).strip()
        if ad:
            out.append({"adcode": ad, "name": p.get("name", ad)})
    # 不设下级的地级市（东莞、中山）：DataV 的 {adcode}.json 只有它自己一个
    # feature，_full.json 是 404。此时 districts 写空表而非把自身当自己的下级。
    if len(out) == 1 and out[0]["adcode"] == adcode:
        return []
    return out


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
        "districts": direct_children(adcode),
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
    ap.add_argument("--all-hubei", action="store_true", help="为湖北 17 市/州/省直辖县级行政区生成骨架")
    ap.add_argument("--all-anhui", action="store_true", help="为安徽 16 市生成骨架")
    ap.add_argument("--all-shandong", action="store_true", help="为山东 16 市生成骨架")
    ap.add_argument("--all-shanxi", action="store_true", help="为山西 11 市生成骨架")
    ap.add_argument("--all-provinces", action="store_true", help="为全国 34 个省级行政区生成骨架")
    ap.add_argument("--province", metavar="ADCODE",
                    help="任意省级 adcode：为该省及其下辖各市生成骨架")
    ap.add_argument("--province-counties", metavar="ADCODE",
                    help="任意省级 adcode：为该省下辖各市的全部区县生成骨架")
    ap.add_argument("--henan-counties", action="store_true", help="为河南 17 市下辖的全部区县生成骨架")
    ap.add_argument("--hubei-counties", action="store_true", help="为湖北 17 市/州下辖的全部区县生成骨架")
    ap.add_argument("--anhui-counties", action="store_true", help="为安徽 16 市下辖的全部区县生成骨架")
    ap.add_argument("--shandong-counties", action="store_true", help="为山东 16 市下辖的全部区县生成骨架")
    ap.add_argument("--shanxi-counties", action="store_true", help="为山西 11 市下辖的全部区县生成骨架")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.all_henan:
        targets = ["410000"] + HENAN_CITIES
    elif args.all_hubei:
        targets = ["420000"] + HUBEI_CITIES
    elif args.all_anhui:
        targets = ["340000"] + ANHUI_CITIES
    elif args.all_shandong:
        targets = ["370000"] + SHANDONG_CITIES
    elif args.all_shanxi:
        targets = ["140000"] + SHANXI_CITIES
    elif args.all_provinces:
        targets = PROVINCES
    elif args.province:
        targets = [args.province] + province_cities(args.province)
    elif args.province_counties:
        targets = county_adcodes(province_cities(args.province_counties))
    elif args.henan_counties:
        targets = county_adcodes(HENAN_CITIES)
    elif args.hubei_counties:
        targets = county_adcodes(HUBEI_CITIES)
    elif args.anhui_counties:
        targets = county_adcodes(ANHUI_CITIES)
    elif args.shandong_counties:
        targets = county_adcodes(SHANDONG_CITIES)
    elif args.shanxi_counties:
        targets = county_adcodes(SHANXI_CITIES)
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
