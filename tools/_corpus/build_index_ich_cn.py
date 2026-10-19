"""build_index_ich_cn.py — 通用国家级非遗索引构建器（山西流程的多省推广）。

与 build_index_shanxi_ich.py 同一逻辑、同一 ihchina.cn 记录模式、同一落桶
规则，只是把省份参数化：--province 32 33 35 44 任一。

申报地代码停在公布时的行政区划。改制的码先跑一遍 --report 看哪些对不上，
逐条核对改制记录后填进下面对应省的 ADCODE_ALIAS——只映射确实换码的
（各带改制年份），绝不猜测。

Outputs (into tools/_corpus/_index/):
    {prov}_ich_by_county.json   adcode -> [{name, num, type, cate, batch, year, where, unit}]
    {prov}_ich_by_name.json     name -> record

Run:
    uv run --project .. python -I build_index_ich_cn.py 33            # 构建
    uv run --project .. python -I build_index_ich_cn.py 33 --report   # 只看不写
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
OUT = HERE / "_index"

PROV_NAME = {
    "32": ("320000", "江苏省"),
    "33": ("330000", "浙江省"),
    "35": ("350000", "福建省"),
    "44": ("440000", "广东省"),
    # 25 个空壳省（deepseek harness lane）：_ih_*.json 已由 fetch_ih.py 抓齐。
    "11": ("110000", "北京市"), "12": ("120000", "天津市"),
    "13": ("130000", "河北省"), "15": ("150000", "内蒙古自治区"),
    "21": ("210000", "辽宁省"), "22": ("220000", "吉林省"),
    "23": ("230000", "黑龙江省"), "31": ("310000", "上海市"),
    "36": ("360000", "江西省"), "43": ("430000", "湖南省"),
    "45": ("450000", "广西壮族自治区"), "46": ("460000", "海南省"),
    "50": ("500000", "重庆市"), "51": ("510000", "四川省"),
    "52": ("520000", "贵州省"), "53": ("530000", "云南省"),
    "54": ("540000", "西藏自治区"), "61": ("610000", "陕西省"),
    "62": ("620000", "甘肃省"), "63": ("630000", "青海省"),
    "64": ("640000", "宁夏回族自治区"), "65": ("650000", "新疆维吾尔自治区"),
}

# 申报地代码 -> 现行代码（只收确实换码的，注释带改制年份）。
# 江苏省入'
ADCODE_ALIAS: dict[str, dict[str, str]] = {
    "32": {},
    "33": {},
    "35": {},
    "44": {},
}

CITY_ADCODE_ALIAS: dict[str, dict[str, str]] = {
    "32": {}, "33": {}, "35": {}, "44": {},
}

# ihchina 的自编特殊代码（不在民政部体系）按名录原文折算，见山西 990434 先例。
SPECIAL_ALIAS: dict[str, dict[str, str]] = {
    "32": {}, "33": {}, "35": {}, "44": {},
}


def all_adcodes(prefix: str) -> set[str]:
    codes: set[str] = set()
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        codes.add(json.loads(f.read_text(encoding="utf-8"))["adcode"])
    return codes


def name_to_adcode(prefix: str) -> dict[str, str]:
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
    return names


def resolve_locality(text: str, names: dict[str, str]) -> str | None:
    """申报地区文字里出现的最长的条目名 -> adcode。同长取位置靠后（见山西版注释）。"""
    best: str | None = None
    best_pos = -1
    for name in names:
        pos = text.find(name)
        if pos < 0:
            continue
        if best is None or len(name) > len(best) or (len(name) == len(best) and pos > best_pos):
            best, best_pos = name, pos
    return names[best] if best else None


def build_ich(prefix: str, names: dict[str, str], adcodes: set[str]):
    prov_ad, prov_cn = PROV_NAME[prefix]
    alias_map = {**ADCODE_ALIAS.get(prefix, {}), **SPECIAL_ALIAS.get(prefix, {})}
    items = json.loads((HERE / f"_ih_{PROV_FILE[prefix]}.json").read_text(encoding="utf-8"))

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    provincial: list[str] = []
    dupes = 0
    seen: set[tuple[str, str, str]] = set()

    for x in items:
        title = (x.get("title") or "").strip()
        key = (title, (x.get("project_num") or "").strip(), (x.get("province") or "").strip())
        if key in seen:
            dupes += 1
            continue
        seen.add(key)

        rx = re.sub(r"</?br\s*/?>", " ", x.get("rx_time") or "")
        m = re.search(r"(\d{4})", rx)
        batch = re.search(r"第([一二三四五六七八九十]+)批", rx)
        rec = {
            "name": title,
            "num": x.get("num") or "",
            "type": x.get("type") or "",
            "cate": x.get("cate") or "",
            "batch": f"第{batch.group(1)}批" if batch else "",
            "year": m.group(1) if m else "",
            "where": (x.get("province") or "").strip(),
            "unit": (x.get("protect_unit") or "").strip(),
        }
        by_name.setdefault(title, rec)

        area = alias_map.get((x.get("area") or "").strip(), (x.get("area") or "").strip())
        if area in adcodes:
            bucket_add(by_county, area, rec)
            continue
        city = CITY_ADCODE_ALIAS.get(prefix, {}).get((x.get("city") or "").strip(),
                                                      (x.get("city") or "").strip())
        if city in adcodes:
            bucket_add(by_county, city, rec)
            continue
        if (x.get("province") or "").strip() == prov_cn:
            if prov_ad in adcodes:
                bucket_add(by_county, prov_ad, rec)
                provincial.append(f"{title}（{x.get('province')}）")
                continue
        loc = resolve_locality((x.get("province") or "").strip(), names)
        if loc in adcodes:
            bucket_add(by_county, loc, rec)
            continue
        unresolved.append(f"{title}\tarea={x.get('area')}\tcity={x.get('city')}\tprov={x.get('province')}")
    return by_county, by_name, unresolved, provincial, dupes


def bucket_add(by_county: dict[str, list[dict]], adcode: str, rec: dict) -> None:
    lst = by_county.setdefault(adcode, [])
    key = (rec["name"], rec["batch"], rec["year"])
    if any((r["name"], r["batch"], r["year"]) == key for r in lst):
        return
    lst.append(rec)


PROV_FILE = {
    "32": "jiangsu", "33": "zhejiang", "35": "fujian", "44": "guangdong",
    "11": "beijing", "12": "tianjin", "13": "hebei", "15": "neimenggu",
    "21": "liaoning", "22": "jilin", "23": "heilongjiang", "31": "shanghai",
    "36": "jiangxi", "43": "hunan", "45": "guangxi", "46": "hainan",
    "50": "chongqing", "51": "sichuan", "52": "guizhou", "53": "yunnan",
    "54": "xizang", "61": "shaanxi", "62": "gansu", "63": "qinghai",
    "64": "ningxia", "65": "xinjiang",
}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    report = "--report" in sys.argv
    if not args or args[0] not in PROV_NAME:
        raise SystemExit("usage: build_index_ich_cn.py <32|33|35|44> [--report]")
    prefix = args[0]
    names = name_to_adcode(prefix)
    adcodes = all_adcodes(prefix)
    print(f"{PROV_NAME[prefix][1]} place entries: {len(names)} names / {len(adcodes)} adcodes")

    by_county, by_name, unresolved, provincial, dupes = build_ich(prefix, names, adcodes)

    if not report:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{prefix}_ich_by_county.json").write_text(
            json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / f"{prefix}_ich_by_name.json").write_text(
            json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    raw = json.loads((HERE / f"_ih_{PROV_FILE[prefix]}.json").read_text(encoding="utf-8"))
    placements = sum(len(v) for v in by_county.values())
    print(f"raw records: {len(raw)}; dupes dropped: {dupes}")
    print(f"counties/cities with ICH: {len(by_county)}; placements: {placements}; items: {len(by_name)}")
    print(f"provincial-level: {len(provincial)}")
    for p in provincial:
        print("   ", p)
    if unresolved:
        print(f"UNRESOLVED ({len(unresolved)}):")
        for u in unresolved:
            print("   ", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
