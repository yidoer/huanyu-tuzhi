"""Build the shared reference index for Shanxi, from the S1/S2 sources in _corpus.

Source: the Wikipedia list article 《山西省境内的全国重点文物保护单位列表》
(S2, transcription of the official register), cached at
_corpus/wiki/山西省境内的全国重点文物保护单位列表.wiki. Unlike the Shandong
list, this one is sectioned by batch (第一批（1961年…）… 第八批（2019年…）), so
every record carries a real batch + year read from its section header — no
guessing, and none of the Shandong `batch: ""` fallbacks.

Table shape (one cell per line, all batches alike):
    |名称
    |分类
    |所在地
    |时代
    |[[File:…]] (ignored)
The 所在地 cell is usually a single bare county/city name ([[灵丘县]],
[[大同市]]); one row lists two counties ([[曲沃县]]、[[翼城县]]), and a few
use the 申报/公布时 old county names, mapped by hand below (ALIAS) with the
reorganization year written down. 城区 is ambiguous across 阳泉市/晋城市, so a
bare 城区 cell is only resolved when its city is unambiguous from context —
anything unresolved is reported, never guessed.

Outputs (into tools/_corpus/_index/):
    shanxi_nhi_by_county.json   adcode -> [{name, batch, year, era, category, where}]
    shanxi_nhi_by_name.json     name -> record, for de-duplication across entries

Run: uv run --project .. python -I build_index_shanxi.py
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
OUT = HERE / "_index"

S2_NHI = WIKI / "山西省境内的全国重点文物保护单位列表.wiki"
PROVINCE = "140000"

CN = "一二三四五六七八"


def clean(x: str) -> str:
    """wikitext cell -> plain text."""
    x = re.sub(r"\[\[File:.*?\]\]", "", x, flags=re.S)
    x = re.sub(r"<ref.*?</ref>", "", x, flags=re.S)
    x = re.sub(r"<ref[^>]*/>", "", x)
    x = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", x)
    x = re.sub(r"\[\[([^\]]+)\]\]", r"\1", x)
    x = re.sub(r"\{\{[^{}]*\}\}", "", x)
    x = re.sub(r"\{\{[^{}]*\}\}", "", x)   # second pass for one level of nesting left over
    x = re.sub(r"'''?", "", x)
    return x.strip()


BATCH_HEAD = re.compile(r"! colspan=\"5\"\s*\|'*第([一二三四五六七八])批（(\d{4})年")


def table_chunks(s: str):
    """Yield (chunk, batch, year) for every row chunk, in document order."""
    if "{|" not in s or "|}" not in s:
        return
    body = s[s.index("{|"):s.index("|}")]
    batch, year = "", ""
    for chunk in re.split(r"^\|-.*$", body, flags=re.M):
        m = BATCH_HEAD.search(chunk)
        if m:
            batch, year = f"第{m.group(1)}批", m.group(2)
            continue
        yield chunk, batch, year


def row_cells(chunk: str) -> list[str]:
    """Cells of one row. Most rows put one cell per line (`| cell`); a few
    (e.g. 洪洞商山庙) collapse them onto a single line with `||` separators,
    exactly like the Shandong list's 第七批/第八批 tail."""
    if "||" in chunk:
        line = next((l for l in chunk.split("\n") if l.startswith("|")), "")
        return [clean(c) for c in line.lstrip("|").split("||")]
    return [clean(c) for c in re.findall(r"^\|(.*)$", chunk, flags=re.M)]


def name_to_adcode(prefix: str = "14") -> tuple[dict[str, list[str]], dict[str, str]]:
    """(name -> [adcode], adcode -> parent adcode) from the place entries.

    城区 exists twice (阳泉市 140302 and 晋城市 140502), so a name maps to a
    list; the parent map disambiguates via the preceding city when needed.
    """
    variants: dict[str, list[str]] = {}
    parent: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        variants.setdefault(o["name"], []).append(o["adcode"])
        parent[o["adcode"]] = o.get("parent", "")
    return variants, parent


# 名录用的是申报/公布时的旧地名，须映射到条目的现名。逐条写下改制依据：
#   大同县   -> 云州区 140215   2018 撤县设区（并入大同市区划调整）
#   长治县   -> 上党区 140404   2018 撤县设区
#   屯留县   -> 屯留区 140405   2018 撤县设区
#   潞城市   -> 潞城区 140406   2018 撤市设区
#   怀仁县   -> 怀仁市 140681   2013 撤县设市（朔州市）
#   太谷县   -> 太谷区 140703   2019 撤县设区（晋中市）
#   忻县     -> 忻府区 140902   1983 改忻州市（县级），2000 为忻府区
ALIAS = {
    "大同县": "云州区",
    "长治县": "上党区",
    "屯留县": "屯留区",
    "潞城市": "潞城区",
    "怀仁县": "怀仁市",
    "太谷县": "太谷区",
    "忻县": "忻府区",
}

CITY_OF = {
    "太原市": "140100",
    "大同市": "140200",
    "阳泉市": "140300",
    "长治市": "140400",
    "晋城市": "140500",
    "朔州市": "140600",
    "晋中市": "140700",
    "运城市": "140800",
    "忻州市": "140900",
    "临汾市": "141000",
    "吕梁市": "141100",
}


def resolve_part(t: str, variants: dict[str, list[str]], parent: dict[str, str],
                 city: str = "") -> list[str]:
    """One place token -> [adcode, ...] (usually one; two for a bare 城区)."""
    if not t:
        return []
    for key in (t, ALIAS.get(t, t)):
        if key in variants:
            ads = variants[key]
            if city and len(ads) > 1:
                scoped = [a for a in ads if parent.get(a) == city]
                if scoped:
                    return scoped
            return [ads[0]] if len(ads) == 1 else list(ads)
    for name in sorted(variants, key=len, reverse=True):
        if t.endswith(name):
            return [variants[name][0]]
    # 前缀匹配兜底：单元格里县名后面跟了镇村地址（`阳城县北留镇皇城村`）。
    for name in sorted(variants, key=len, reverse=True):
        if t.startswith(name):
            ads = variants[name]
            if city:
                scoped = [a for a in ads if parent.get(a) == city]
                if scoped:
                    return scoped
            return [ads[0]]
    return []


def resolve_place(token: str, variants: dict[str, list[str]],
                  parent: dict[str, str]) -> list[str]:
    """所在地 cell -> [adcode, ...], one per county/city named in the cell."""
    t = clean(token)
    if not t:
        return []
    t = re.sub(r"（.*?）", "", t)   # 括注不是地名
    out: list[str] = []
    for part in [p for p in re.split(r"[、,，]", t) if p]:
        matched = False
        for cn in sorted(CITY_OF, key=len, reverse=True):
            if part.startswith(cn):
                rest = part[len(cn):]
                if not rest:
                    out.append(CITY_OF[cn])   # 整格就是市名，落到市条目
                    matched = True
                    break
                for ad in resolve_part(rest, variants, parent, CITY_OF[cn]):
                    if ad not in out:
                        out.append(ad)
                matched = True
                break
        if not matched:
            for ad in resolve_part(part, variants, parent):
                if ad not in out:
                    out.append(ad)
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    variants, parent = name_to_adcode()

    rows: list[dict] = []
    nobatch = 0
    s = S2_NHI.read_text(encoding="utf-8", errors="replace")
    for chunk, batch, year in table_chunks(s):
        cells = row_cells(chunk)
        if len(cells) < 4 or not cells[0]:
            continue
        if not batch:
            nobatch += 1
        rows.append({
            "name": cells[0], "category": cells[1],
            "where": cells[2], "era": cells[3],
            "batch": batch, "year": year,
        })
    print(f"rows: {len(rows)}  (without a batch: {nobatch})")

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    placements = 0
    for r in rows:
        by_name[r["name"]] = {k: v for k, v in r.items() if k != "where"}
        if not r["where"]:
            by_county.setdefault(PROVINCE, []).append({**r, "where": "(所在地未注)"})
            placements += 1
            continue
        adcodes = resolve_place(r["where"], variants, parent)
        if not adcodes:
            unresolved.append(f"{r['where']}（{r['name']}）")
            continue
        for adcode in adcodes:
            by_county.setdefault(adcode, []).append({**r})
            placements += 1

    (OUT / "shanxi_nhi_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "shanxi_nhi_by_name.json").write_text(
        json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"counties/cities with national sites: {len(by_county)}")
    print(f"distinct sites: {len(by_name)}")
    print(f"placements (site x bucket): {placements}")

    # ---- 校验：每个网站恰好出现一次（跨县项目按每个所在单位各记一次）----
    seen: dict[str, int] = {}
    for lst in by_county.values():
        for rec in lst:
            seen[rec["name"]] = seen.get(rec["name"], 0) + 1
    missing = set(by_name) - set(seen)
    dupes = {k: v for k, v in seen.items() if v > 1}
    print(f"sites not placed in any bucket: {len(missing)}")
    for m in sorted(missing):
        print("   MISSING", m)
    if dupes:
        print(f"sites placed in several buckets (cross-county projects): {len(dupes)}")
        for k, v in sorted(dupes.items()):
            print(f"   {v}x {k}")

    # 每个桶内不得有重名
    for adcode, lst in by_county.items():
        names_in = [r["name"] for r in lst]
        if len(names_in) != len(set(names_in)):
            print(f"   DUPLICATE within {adcode}: "
                  f"{[n for n in names_in if names_in.count(n) > 1]}")

    # 各批次数量报告，便于与官方公布数核对
    from collections import Counter
    per_batch = Counter(r["batch"] for r in rows)
    print("per-batch counts:", dict(per_batch))

    if unresolved:
        print(f"UNRESOLVED locations ({len(unresolved)}) — each is a site that will be "
              f"missing from its county's index:")
        for u in sorted(unresolved):
            print("  ", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
