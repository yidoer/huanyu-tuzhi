"""Build the shared reference index for Shandong, from the S1/S2 sources in _corpus.

Same idea as build_index_anhui.py, but Shandong's source is a single Wikipedia list
article **山东省境内的全国重点文物保护单位列表**, a wikitable with columns
名称 | 分类 | 所在地 | 时代 | 图片. It is the transcription of the official
山东省全国重点文物保护单位名单 published by 山东省文化和旅游厅 (cited in the
article's 参考文献), which is not cached here.

Two things about this table shape the code below:

  * 所在地 is a bare concatenation of city and county, sometimes only one of the
    two, sometimes a list joined by 、 (`济南市历城区`, `曲阜市`, `济南市`,
    `济南市、章丘市、肥城市、…`), and once a cross-province marker (`跨省区市`,
    for 大运河). So a row can belong to **several** counties — 齐长城遗址 spans 13
    county-level units across 6 cities — and the site is placed in every bucket it
    demonstrably belongs to, not in just one.
  * 所在地 uses the 申报时的旧地名. Ten of them name units that have since been
    renamed, and one of them collides with a different county that still carries the
    old name (see ALIAS / CITY_OF below). Each is mapped by hand and the reason is
    written down; nothing is guessed.

The list article carries no batch column and the 第N批全国重点文物保护单位 articles
are not cached in _corpus/wiki, so `batch` is left as "" throughout — never guessed.

Outputs (into tools/_corpus/_index/):
    shandong_nhi_by_county.json   adcode -> [{name, batch, era, category, where}]
    shandong_nhi_by_name.json     name -> record, for de-duplication across entries

Run: python build_index_shandong.py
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

S2_NHI = WIKI / "山东省境内的全国重点文物保护单位列表.wiki"
PROVINCE = "370000"

CN = "一二三四五六七八九十"


def clean(x: str) -> str:
    """wikitext cell -> plain text."""
    x = re.sub(r"\[\[File:.*?\]\]", "", x, flags=re.S)
    x = re.sub(r"<ref.*?</ref>", "", x, flags=re.S)
    x = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", x)
    x = re.sub(r"\[\[([^\]]+)\]\]", r"\1", x)
    x = re.sub(r"\{\{[^}]*\}\}", "", x)
    # 行内 HTML 必须先折成文字，再统一去标签。表格里有一格写成
    # 「[[驼山石窟]]，含<small>」，子项却写在下一行的 `*[[云门山石窟]]及石刻`
    # （见 row_cells 的说明）。只去 `[[...]]` 而不管标签，名字会变成
    # 「驼山石窟，含<small>」——半截标签会直接落进条目 JSON 并渲染到页面上
    # （实际发生过，见 CHANGELOG 2026-11-26）。这里把标签整个去掉，再把因此
    # 悬空的「，含」收尾一并去掉，得到名录里的正式名称「驼山石窟」；
    # 子项「含云门山石窟及石刻」记在条目 sight 的 desc 里，不塞进名称。
    x = re.sub(r"<br\s*/?>", "", x)
    x = re.sub(r"<[^>]*>", "", x)               # 含半截的 `<small`、`</small>`
    x = re.sub(r"[，,]\s*含\s*$", "", x)
    return re.sub(r"\s+", "", x)


def row_cells(r: str) -> list[str]:
    """Cells of one wikitable row.

    As in Anhui, the table mixes two row syntaxes: the 前六批 section puts one cell
    per line (`| cell`), while the 第七批/第八批 tail collapses them onto a single
    line with `||` separators (`| cell || cell || ...`). Parsing only the first form
    silently drops the last 34 sites.

    Continuation lines starting with `*` are sub-item lists (大运河 has fifteen of
    them, 驼山石窟 one); they are annotations on the name, not extra cells, and are
    deliberately left out of the cell text — `clean()` copes with the half-open
    `<small>` they leave behind.
    """
    if "||" in r:
        line = next((l for l in r.split("\n") if l.startswith("|")), "")
        # the leading '|' of a '||'-style row is not a separator
        return [clean(c) for c in line.lstrip("|").split("||")]
    return [clean(c) for c in re.findall(r"^\|(.*)$", r, re.M)]


def table_rows(path: pathlib.Path) -> list[list[str]]:
    """Data rows of the list's wikitable, one list of cells per site."""
    s = path.read_text(encoding="utf-8", errors="replace")
    if "{|" not in s or "|}" not in s:
        return []
    body = s[s.index("{|"):s.index("|}")]
    out: list[list[str]] = []
    for r in re.split(r"^\|-.*$", body, flags=re.M):
        cells = row_cells(r)
        if len(cells) >= 4 and cells[0] and not cells[0].startswith("!"):
            out.append(cells[:4])
    return out


def batches() -> dict[str, str]:
    """name -> '第N批' from the per-batch articles, when they are cached.

    The list article carries no batch column, so the batch is only filled when the
    batch articles are present. For Shandong none of them are cached, so this stays
    empty and every record keeps batch "" — missing stays missing, never guessed.
    """
    got: dict[str, str] = {}
    for i, c in enumerate(CN[:8], start=1):
        f = WIKI / f"第{c}批全国重点文物保护单位.wiki"
        if not f.exists():
            continue
        s = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"^\|\s*(?:\[\[)?([^\]|\n]+?)(?:\]\]|\s*)\s*$", s, re.M):
            nm = clean(m.group(1))
            if 2 <= len(nm) <= 40:
                got.setdefault(nm, f"第{c}批")
    return got


def name_to_adcode(prefix: str = "37") -> tuple[dict[str, list[str]], dict[str, str]]:
    """(name -> [adcode], adcode -> parent adcode) from the generated place entries.

    市中区 exists twice (济南市 370103 and 枣庄市 370402), so a bare name maps to a
    **list**; the parent map is what disambiguates `济南市市中区` from `枣庄市市中区`
    below. Every other name maps to a single adcode.
    """
    variants: dict[str, list[str]] = {}
    parent: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        variants.setdefault(o["name"], []).append(o["adcode"])
        parent[o["adcode"]] = o.get("parent", "")
    return variants, parent


# 名录用的是申报/公布时的旧名，须映射到条目的现名。表中出现 10 个这类旧名，
# 逐条写下改制情况，而不是靠模糊匹配蒙混：
#   兖州市 -> 兖州区 370812   2013 撤市设区（济宁市）
#   定陶县 -> 定陶区 371703   2016 撤县设区（菏泽市）
#   文登市 -> 文登区 371003   2014 撤市设区（威海市）
#   沾化县 -> 沾化区 371603   2014 撤县设区（滨州市）
#   章丘市 -> 章丘区 370114   2016 撤市设区（济南市）
#   苍山县 -> 兰陵县 371324   2014 复名兰陵县
#   茌平县 -> 茌平区 371503   2019 撤县设区（聊城市）
#   蓬莱市 -> 蓬莱区 370614   2020 撤市设区（烟台市）
#   邹平县 -> 邹平市 371681   2018 撤县设市（滨州市）
#   长岛县 -> 蓬莱区 370614   2020 撤销，并入蓬莱区（烟台市）
ALIAS = {
    "兖州市": "兖州区",
    "定陶县": "定陶区",
    "文登市": "文登区",
    "沾化县": "沾化区",
    "章丘市": "章丘区",
    "苍山县": "兰陵县",
    "茌平县": "茌平区",
    "蓬莱市": "蓬莱区",
    "邹平县": "邹平市",
    "长岛县": "蓬莱区",
}

# 表中少数单元格把两个同名单位并列（`济南市市中区` / `枣庄市市中区`），
# 现名相同但分属两市，只能按前面的地市定夺。
CITY_OF = {
    "济南市": "370100",
    "青岛市": "370200",
    "淄博市": "370300",
    "枣庄市": "370400",
    "东营市": "370500",
    "烟台市": "370600",
    "潍坊市": "370700",
    "济宁市": "370800",
    "泰安市": "370900",
    "威海市": "371000",
    "日照市": "371100",
    "临沂市": "371300",
    "德州市": "371400",
    "聊城市": "371500",
    "滨州市": "371600",
    "菏泽市": "371700",
}

def resolve_part(t: str, variants: dict[str, list[str]], parent: dict[str, str],
                 city: str = "") -> list[str]:
    """One place token -> [adcode, ...] (usually one, two for a bare `市中区`).

    The `city` argument, when given, narrows a county name that exists in two cities.
    """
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
    # 前缀匹配兜底：单元格里混入了后面的字样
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
    """所在地 cell -> [adcode, ...], one per county/city the site demonstrably in.

    The cell is `、`-separated in the few cases where a site spans several units
    (齐长城遗址 spans 13 counties; 万字会旧址 is in 济南市 and 青岛市). A single-unit
    cell is one concatenation of city and county with no separator
    (`济南市历城区`), so the cell is handed to resolve_part whole, which strips the
    leading prefecture off a name if needed; the city is recovered from the part
    itself to disambiguate `市中区`. A site whose cell names only a prefecture
    (e.g. `烟台市`) lands on the city adcode — correct, because the site's county is
    not stated.
    """
    t = clean(token)
    if not t:
        return []
    t = re.sub(r"（.*?）", "", t)  # 千佛崖造像（包括龙虎塔、九顶塔）的括注不是地名
    out: list[str] = []
    for part in [p for p in re.split(r"[、,，]", t) if p]:
        matched = False
        # 城市与区县粘在一起时（`济南市市中区`），按哪个地市前缀切分它
        for cn in sorted(CITY_OF, key=len, reverse=True):
            if part.startswith(cn):
                rest = part[len(cn):]
                if not rest:
                    break  # 整格就是市名，落到市条目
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

    rows = table_rows(S2_NHI)
    print(f"rows: {len(rows)}")
    batch_of = batches()
    print(f"batch articles cached: {len(batch_of)} names")

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    nobatch = 0
    placements = 0

    for name, category, where, era in rows:
        b = batch_of.get(name, "")
        if not b:
            nobatch += 1
        rec = {"name": name, "batch": b, "era": era, "category": category}
        by_name[name] = rec
        # 跨省项目在省内子项不详（大运河），无法落到任何区县，归省条目。
        if "跨省" in where or not where:
            by_county.setdefault(PROVINCE, []).append({**rec, "where": "(跨省区市)"})
            placements += 1
            continue
        adcodes = resolve_place(where, variants, parent)
        if not adcodes:
            unresolved.append(f"{where}（{name}）")
            continue
        for adcode in adcodes:
            by_county.setdefault(adcode, []).append({**rec, "where": where})
            placements += 1

    (OUT / "shandong_nhi_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "shandong_nhi_by_name.json").write_text(
        json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"counties with national sites: {len(by_county)}")
    print(f"distinct sites: {len(by_name)}")
    print(f"placements (site x bucket): {placements}")
    print(f"sites without a batch (batch articles not cached): {nobatch}")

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

    if unresolved:
        print(f"UNRESOLVED locations ({len(unresolved)}) — each is a site that will be "
              f"missing from its county's index:")
        for u in sorted(unresolved):
            print("  ", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
