"""Build the shared reference index for Anhui, from the S1/S2 sources in _corpus.

Same idea as build_index.py (which is Hubei-specific), but Anhui's sources differ:
the province's own 全国重点文物保护单位 page is served from a government host that
now returns 403 to non-browser clients, and the 安徽省文化和旅游厅 list it cites is
a dead link. So the S1 register here is reconstructed from the Wikipedia list article
**安徽省境内的全国重点文物保护单位列表**, which is itself a transcription of that
official list and cites it. Batch numbers come from the 第N批全国重点文物保护单位
articles; where those are unavailable the batch is left blank rather than guessed.

Outputs (into tools/_corpus/_index/):
    anhui_nhi_by_county.json   adcode -> [{name, batch, era, category, where}]
    anhui_nhi_by_name.json     name -> record, for de-duplication across entries

Run: python build_index_anhui.py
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

S2_NHI = WIKI / "安徽省境内的全国重点文物保护单位列表.wiki"
PROVINCE = "340000"

CN = "一二三四五六七八九十"


def clean(x: str) -> str:
    """wikitext cell -> plain text."""
    x = re.sub(r"\[\[File:.*?\]\]", "", x, flags=re.S)
    x = re.sub(r"<ref.*?</ref>", "", x, flags=re.S)
    x = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", x)
    x = re.sub(r"\[\[([^\]]+)\]\]", r"\1", x)
    x = re.sub(r"\{\{[^}]*\}\}", "", x)
    return re.sub(r"\s+", "", x)


def row_cells(r: str) -> list[str]:
    """Cells of one wikitable row.

    The table mixes two row syntaxes: most rows put one cell per line
    (`| cell`), but a tail of rows after the 大运河 entry collapse them onto a
    single line with `||` separators (`| cell || cell || ...`). Parsing only the
    first form silently drops 45 of the 174 sites — including 滁州无梁殿,
    池河太平桥 and 小岗村旧址 — so both are handled here.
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
    batch articles are present. Missing batch stays missing — never guessed.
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


def name_to_adcode(prefix: str = "34") -> dict[str, str]:
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
    return names


# 名录用的是公布时的旧名，须映射到条目的现名。
# 广德、潜山先后撤县设市（2019、2018），繁昌 2020 年撤县设区。
ALIAS = {
    "广德县": "广德市",
    "潜山县": "潜山市",
    "繁昌區": "繁昌区",
    "繁昌县": "繁昌区",
}


def resolve_place(token: str, names: dict[str, str]) -> str | None:
    """'宣城市泾县' / '合肥市庐阳区' / '歙县' -> adcode, by longest suffix match.

    The list writes the location as a bare concatenation of city and county with no
    separator, so matching the entry names against the **end** of the token is what
    separates '合肥市庐阳区' into '庐阳区' rather than a non-existent '市庐阳区'.
    """
    t = clean(token)
    if not t:
        return None
    if t in names:
        return names[t]
    t = ALIAS.get(t, t)
    if t in names:
        return names[t]
    for name in sorted(names, key=len, reverse=True):
        if t.endswith(name):
            return names[name]
    return None


# 国家级非遗（文化和旅游部 ihchina.cn，S1）抓取结果落在这里。
S1_ICH = HERE / "_ih_anhui.json"

# 名录用的是申报时的旧 adcode；撤县设市/设区、跨市划转都会变。
#   340225 无为县 -> 无为市 340281（2019 撤县设市）
#   340824 潜山县 -> 潜山市 340882（2018 撤县设市）
#   341521 寿县   -> 寿县 340422（2016 由六安市划归淮南市）
#   341822 广德县 -> 广德市 341882（2019 撤县设市）
ADCODE_ALIAS = {
    "340225": "340281",
    "340824": "340882",
    "341521": "340422",
    "341822": "341882",
}


def build_ich(names: dict[str, str]) -> tuple[dict, dict, list]:
    """国家级非遗 -> {adcode: [rec]}，来自 ihchina.cn 的官方项目库。

    每条记录的 `area` 是区县 adcode、`city` 是地市 adcode。省级单位申报（如
    「安徽省黄梅戏剧院」）两者都空或只到市，落到市一级；落不下的记入 unresolved。
    """
    if not S1_ICH.exists():
        return {}, {}, []
    adcodes = set(names.values())
    items = json.loads(S1_ICH.read_text(encoding="utf-8"))
    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unresolved: list[str] = []
    for x in items:
        title = (x.get("title") or "").strip()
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
        area = (x.get("area") or "").strip()
        area = ADCODE_ALIAS.get(area, area)
        if area in adcodes:
            by_county.setdefault(area, []).append(rec)
            continue
        city = (x.get("city") or "").strip()
        if city in adcodes:
            by_county.setdefault(city, []).append(rec)
            continue
        # 省属单位申报（安徽省黄梅戏剧院、徽剧、徽菜烹饪技艺）没有市/县代码，
        # 归到省条目，而不是丢掉——它们是这一级真实存在的项目。
        if PROVINCE in adcodes:
            by_county.setdefault(PROVINCE, []).append(rec)
            continue
        unresolved.append(f"{title}（{x.get('province')}）")
    return by_county, by_name, unresolved


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    names = name_to_adcode()

    rows = table_rows(S2_NHI)
    print(f"rows: {len(rows)}")
    batch_of = batches()
    print(f"batch articles cached: {len(batch_of)} names")

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unmatched: set[str] = set()
    nobatch = 0

    for name, category, where, era in rows:
        b = batch_of.get(name, "")
        if not b:
            nobatch += 1
        rec = {"name": name, "batch": b, "era": era, "category": category}
        by_name[name] = rec
        adcode = resolve_place(where, names)
        if not adcode:
            unmatched.add(f"{where}（{name}）")
            continue
        by_county.setdefault(adcode, []).append({**rec, "where": where})

    (OUT / "anhui_nhi_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "anhui_nhi_by_name.json").write_text(
        json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"counties with national sites: {len(by_county)}")
    print(f"distinct sites: {len(by_name)}")
    print(f"sites without a batch (batch articles not cached): {nobatch}")
    if unmatched:
        print(f"UNMATCHED locations ({len(unmatched)}) — each is a site that will be "
              f"missing from its county's index:")
        for u in sorted(unmatched):
            print("  ", u)

    # ---- 国家级非物质文化遗产（ihchina.cn，S1）----
    ich_by_county, ich_by_name, ich_unresolved = build_ich(names)
    (OUT / "anhui_ich_by_county.json").write_text(
        json.dumps(ich_by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "anhui_ich_by_name.json").write_text(
        json.dumps(ich_by_name, ensure_ascii=False, indent=1), encoding="utf-8")
    n_items = sum(len(v) for v in ich_by_county.values())
    print(f"\nICH counties: {len(ich_by_county)}, placements: {n_items}, "
          f"distinct items: {len(ich_by_name)}")
    if ich_unresolved:
        print(f"UNRESOLVED ICH declaring units ({len(ich_unresolved)}):")
        for u in ich_unresolved:
            print("  ", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
