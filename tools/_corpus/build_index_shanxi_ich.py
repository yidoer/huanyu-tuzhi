"""Build the shared reference index for Shanxi's national ICH, from _corpus/_ih_shanxi.json.

Parallel to build_index_shandong_ich.py: the same ihchina.cn record schema, the
same area -> city -> province placement ladder, the same output shape. Shanxi
has seen fewer reorganizations than Shandong, but the declaring unit's code is
still the one at inscription time, so the aliases below are only the codes that
really changed (each with the reorganization year), never a guess.

Outputs (into tools/_corpus/_index/):
    shanxi_ich_by_county.json   adcode -> [{name, num, type, cate, batch, year, where, unit}]
    shanxi_ich_by_name.json     name -> record, for de-duplication across entries

Run: uv run --project .. python -I build_index_shanxi_ich.py
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
OUT = HERE / "_index"

PROVINCE = "140000"
S1_ICH = HERE / "_ih_shanxi.json"


def all_adcodes(prefix: str = "14") -> set[str]:
    """Every adcode under the prefix (names repeat: 阳泉城区/晋城城区 share 城区)."""
    codes: set[str] = set()
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        codes.add(json.loads(f.read_text(encoding="utf-8"))["adcode"])
    return codes


def name_to_adcode(prefix: str = "14") -> dict[str, str]:
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
    return names


# 申报地区代码停在公布时的行政区划。逐条核对改制记录，只映射确实换码的：
#   140202 城区（大同）   -> 平城区 140213   2018 撤城区设平城区
#   140203 矿区（大同）   -> 云冈区 140214   2018 撤矿区设云冈区
#   140227 大同县         -> 云州区 140215   2018 撤县设区
#   140402 城区（长治）   -> 潞州区 140403   2018 城区、郊区合并为潞州区
#   140411 郊区（长治）   -> 潞州区 140403   同上
#   140421 长治县         -> 上党区 140404   2018 撤县设区
#   140424 屯留县         -> 屯留区 140405   2018 撤县设区
#   140481 潞城市         -> 潞城区 140406   2018 撤市设区
#   140624 怀仁县         -> 怀仁市 140681   2013 撤县设市（朔州市）
#   140726 太谷县         -> 太谷区 140703   2019 撤县设区（晋中市）
ADCODE_ALIAS = {
    "140202": "140213",
    "140203": "140214",
    "140227": "140215",
    "140402": "140403",
    "140411": "140403",
    "140421": "140404",
    "140424": "140405",
    "140481": "140406",
    "140624": "140681",
    "140726": "140703",
    # ihchina 给八义窑红绿彩瓷烧制技艺（第五批 2021）的申报地代码是自编的
    # 990434（山西省长治市上党区）——不在民政部 adcode 体系里，按名录原文
    # 折算到上党区。
    "990434": "140404",
}

CITY_ADCODE_ALIAS: dict[str, str] = {}


def alias(code: str) -> str:
    return ADCODE_ALIAS.get(code, code)


def resolve_locality(text: str, names: dict[str, str]) -> str | None:
    """申报地区文字里出现的最长的条目名 -> adcode。仅作最后手段。

    同长时取文中位置更靠后的名字：申报单位一栏常把单位名整段填进
    province（如「山西省长治市堆锦研究所」），更具体的地名在省份后缀
    之后，按位置取舍才不会把「山西省」错当成最长匹配。
    """
    best: str | None = None
    best_pos = -1
    for name in names:
        pos = text.find(name)
        if pos < 0:
            continue
        if best is None or len(name) > len(best) or (len(name) == len(best) and pos > best_pos):
            best, best_pos = name, pos
    return names[best] if best else None


def build_ich(names: dict[str, str], adcodes: set[str]):
    """国家级非遗 -> {adcode: [rec]}，来自 ihchina.cn 的官方项目库 (S1)."""
    items = json.loads(S1_ICH.read_text(encoding="utf-8"))

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    provincial: list[str] = []
    dupes = 0
    seen: set[tuple[str, str, str]] = set()

    for x in items:
        title = (x.get("title") or "").strip()
        # 项目库里同一「扩展项目」偶有两条完全相同的登记（不同 id）。按
        # (名称, 项目编号, 申报地) 去重，只留一条。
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
            bucket_add(by_county, area, rec)
            continue
        city = CITY_ADCODE_ALIAS.get((x.get("city") or "").strip(),
                                     (x.get("city") or "").strip())
        if city in adcodes:
            bucket_add(by_county, city, rec)
            continue
        # 省属单位申报（province 就是「山西省」，没有市/县代码）：归省条目而不是丢掉。
        if (x.get("province") or "").strip() == "山西省":
            if PROVINCE in adcodes:
                bucket_add(by_county, PROVINCE, rec)
                provincial.append(f"{title}（{x.get('province')}）")
                continue
        # 个别记录只有文字地名，用最长的条目名兜底。
        loc = resolve_locality((x.get("province") or "").strip(), names)
        if loc in adcodes:
            bucket_add(by_county, loc, rec)
            continue
        unresolved.append(f"{title}（{x.get('province')}）")
    return by_county, by_name, unresolved, provincial, dupes


def bucket_add(by_county: dict[str, list[dict]], adcode: str, rec: dict) -> None:
    """落桶，桶内按（名称, 批次, 年份）去重。

    同一项目在同一批次可由同一市/县的多家单位联合申报（如上党堆锦的
    堆锦研究所与群众艺术馆，project_num 尾缀 a/b 区分），落桶后就是同
    一条记录，保留两条只会让条目 heritage 重复。跨批次（主名录+扩展）的
    同名项目年份不同，仍会各留一条。
    """
    lst = by_county.setdefault(adcode, [])
    key = (rec["name"], rec["batch"], rec["year"])
    if any((r["name"], r["batch"], r["year"]) == key for r in lst):
        return
    lst.append(rec)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    names = name_to_adcode()
    adcodes = all_adcodes()
    print(f"Shanxi place entries: {len(names)} names / {len(adcodes)} adcodes")

    by_county, by_name, unresolved, provincial, dupes = build_ich(names, adcodes)

    (OUT / "shanxi_ich_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "shanxi_ich_by_name.json").write_text(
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
        for fld in ("area", "city"):
            c = (x.get(fld) or "").strip()
            if c and c not in adcodes:
                pair = (fld, c)
                if pair in seen:
                    continue
                seen.add(pair)
                mp = ADCODE_ALIAS if fld == "area" else CITY_ADCODE_ALIAS
                print(f"    {fld}={c} -> {mp.get(c, 'UNMAPPED')}   e.g. {x.get('province')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
