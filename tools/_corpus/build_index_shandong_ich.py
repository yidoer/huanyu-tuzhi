"""Build the shared reference index for Shandong's national ICH, from _corpus/_ih_shandong.json.

Parallel to build_index_anhui.py's build_ich(): the same record schema, the same
area -> city -> province placement ladder, the same output shape. The only Shandong
addition is a second alias dimension, because ihchina.cn stores the *declaring* unit's
code as it stood at inscription time. Shandong has been reorganised much more than
Anhui — 章丘市/济阳市/即墨市/文登市/蓬莱市/沾化县/定陶县 all became 区, 长岛县 was
absorbed into 蓬莱区, and 莱芜市 was abolished outright in 2019 — so a code that is
not a row in data/places/37*.json is the norm, not an error.

Outputs (into tools/_corpus/_index/):
    shandong_ich_by_county.json   adcode -> [{name, num, type, cate, batch, year, where, unit}]
    shandong_ich_by_name.json     name -> record, for de-duplication across entries

Run: python build_index_shandong_ich.py
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
OUT = HERE / "_index"

PROVINCE = "370000"
S1_ICH = HERE / "_ih_shandong.json"


def all_adcodes(prefix: str = "37") -> set[str]:
    """Every adcode under the prefix.

    Kept separate from name_to_adcode because names repeat (济南市市中区 370103 and
    枣庄市市中区 370402 share 市中区), so a name->adcode dict silently drops one.
    Placement must still be able to land on the shadowed code.
    """
    codes: set[str] = set()
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        codes.add(json.loads(f.read_text(encoding="utf-8"))["adcode"])
    return codes


def name_to_adcode(prefix: str = "37") -> dict[str, str]:
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
    return names


# 申报地区代码停在公布时的行政区划。以下逐条核对过省民政厅撤并记录与 data/places 现状，
# 只映射确实换码的，未列出的即为现行代码。
ADCODE_ALIAS = {
    "370125": "370115",  # 济阳县    2018 撤县设区 -> 济阳区
    "370181": "370114",  # 章丘市    2016 撤市设区 -> 章丘区
    "370282": "370215",  # 即墨市    2017 撤市设区 -> 即墨区
    "370634": "370614",  # 长岛县    2020 撤县设区并入蓬莱区（原 370634 撤销）
    "370684": "370614",  # 蓬莱市    2020 撤市设区 -> 蓬莱区
    "371081": "371003",  # 文登市    2014 撤市设区 -> 文登区
    "371202": "370116",  # 莱城区    2019 随莱芜市并入济南 -> 莱芜区
    "371624": "371603",  # 沾化县    2014 撤县设区 -> 沾化区
    "371727": "371703",  # 定陶县    2016 撤县设区 -> 定陶区
}

# 地级市一级：莱芜市 2019 撤销，辖区分入济南市（莱芜区、钢城区）。
# 落回济南市而不是丢掉——它是这一级真实存在、由省直辖过的项目。
CITY_ADCODE_ALIAS = {
    "371200": "370100",  # 莱芜市 -> 济南市
}


def alias(code: str) -> str:
    return ADCODE_ALIAS.get(code, code)


def resolve_locality(text: str, names: dict[str, str]) -> str | None:
    """申报地区文字里出现的最长的条目名 -> adcode。

    仅作最后手段。ihchina 对个别记录不填 area/city，只把地名写进 province
    （如「山东省济南市莱芜区」配一个非行政区代码 990439 西海岸新区），
    这里按「最长的条目名」把它拉回来，而不是丢掉。
    """
    best: str | None = None
    for name in names:
        if name in text and (best is None or len(name) > len(best)):
            best = name
    return names[best] if best else None


def build_ich(names: dict[str, str], adcodes: set[str]) -> tuple[dict, dict, list, list, int]:
    """国家级非遗 -> {adcode: [rec]}，来自 ihchina.cn 的官方项目库。

    每条记录的 `area` 是区县 adcode、`city` 是地市 adcode。省级单位申报（如
    「山东省」「京剧」）两者都空或只到市，落到市一级；落不下的记入 unresolved。
    返回 (by_county, by_name, unresolved, 省属落点, 去掉的重复条数)。
    """
    items = json.loads(S1_ICH.read_text(encoding="utf-8"))

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    provincial: list[str] = []
    dupes = 0
    seen: set[tuple[str, str, str]] = set()

    for x in items:
        title = (x.get("title") or "").strip()
        # 项目库里同一「扩展项目」偶有两条完全相同的登记（不同 id）。它们不是两个
        # 项目，按 (名称, 项目编号, 申报地) 去重，只留一条。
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

        area = alias((x.get("area") or "").strip())
        if area in adcodes:
            by_county.setdefault(area, []).append(rec)
            continue
        city = CITY_ADCODE_ALIAS.get((x.get("city") or "").strip(),
                                     (x.get("city") or "").strip())
        if city in adcodes:
            by_county.setdefault(city, []).append(rec)
            continue
        # 省属单位申报（「山东省」的京剧、柳子戏、山东大鼓、鲁绣等）：province 恰好就是
        # 「山东省」，没有市/县代码，归到省条目而不是丢掉。这一条必须排在文字兜底之前，
        # 否则「山东省济南市莱芜区」这类文字会被模糊匹配到某个县，反而更不准。
        if (x.get("province") or "").strip() == "山东省":
            if PROVINCE in adcodes:
                by_county.setdefault(PROVINCE, []).append(rec)
                provincial.append(f"{title}（{x.get('province')}）")
                continue
        # 个别记录 area 填了非行政区代码（西海岸新区 990439）、province 却是完整地名，
        # 用文字里最长的条目名兜底把它拉回来，而不是丢掉。
        loc = resolve_locality((x.get("province") or "").strip(), names)
        if loc in adcodes:
            by_county.setdefault(loc, []).append(rec)
            continue
        # 到这一步既非省属、也无任何市/县代码可认——如实记下，绝不猜一个落点。
        unresolved.append(f"{title}（{x.get('province')}）")
    return by_county, by_name, unresolved, provincial, dupes


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    names = name_to_adcode()
    adcodes = all_adcodes()
    print(f"Shandong place entries: {len(names)} names / {len(adcodes)} adcodes")

    by_county, by_name, unresolved, provincial, dupes = build_ich(names, adcodes)

    (OUT / "shandong_ich_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "shandong_ich_by_name.json").write_text(
        json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    raw = json.loads(S1_ICH.read_text(encoding="utf-8"))
    placements = sum(len(v) for v in by_county.values())
    print(f"\nraw records in source: {len(raw)}")
    print(f"duplicate rows dropped: {dupes}")
    print(f"counties/cities with national ICH: {len(by_county)}")
    print(f"placements: {placements}")
    print(f"distinct items: {len(by_name)}")
    print(f"provincial-level placements (no city/county code): {len(provincial)}")
    for p in provincial:
        print("   ", p)
    if unresolved:
        print(f"UNRESOLVED declaring units ({len(unresolved)}):")
        for u in unresolved:
            print("   ", u)
    else:
        print("UNRESOLVED declaring units: none")

    # 逐条回报来源代码里对不上 data/places 的那些，供人工复核。
    print("\nsource codes not present in data/places (before aliasing):")
    seen: set[tuple[str, str]] = set()
    for x in raw:
        for fld, mp in (("area", ADCODE_ALIAS), ("city", CITY_ADCODE_ALIAS)):
            c = (x.get(fld) or "").strip()
            if c and c not in adcodes:
                pair = (fld, c)
                if pair in seen:
                    continue
                seen.add(pair)
                print(f"    {fld}={c} -> {mp.get(c, 'UNMAPPED')}   "
                      f"e.g. {x.get('province')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
