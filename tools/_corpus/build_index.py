"""Build the shared reference index for Hubei, from the S1/S2 sources in _corpus.

Outputs (into tools/_corpus/_index/):
    nhi_by_county.json    adcode -> [{name, batch, era, category, where}]
                          national protected sites, from the 湖北省文化和旅游厅
                          1-8 批次名录 (S1) — authoritative and county-level.
    nhi_by_name.json      name -> record, for de-duplication across entries.

Run: python build_index.py
"""
from __future__ import annotations

import html
import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WEB = HERE / "_corpus" / "web"
OUT = HERE / "_index"

S1_NHI = WEB / "http_wlt.hubei.gov.cn_bsfw_bmcxfw_wwbhdwml_202309_t20230928_4871978.shtml.html"
S1_ICH = WEB / "ich_hubei_guojia.html"


def table_rows(path: pathlib.Path) -> list[list[str]]:
    """Pull the data rows out of the province's protected-sites HTML table."""
    s = path.read_text(encoding="utf-8", errors="replace")
    tables = re.findall(r"<table.*?</table>", s, re.I | re.S)
    if not tables:
        return []
    # the data table is the longest one
    t = max(tables, key=len)
    rows = re.findall(r"<tr.*?</tr>", t, re.I | re.S)
    out = []
    for r in rows:
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.I | re.S)
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip() for c in cells]
        if cells:
            out.append(cells)
    return out


def norm_batch(s: str) -> str:
    """'第一批1961.03.04' -> '第一批（1961）'."""
    m = re.match(r"(第[一二三四五六七八九十]+批)\s*(\d{4})", s)
    if m:
        return f"{m.group(1)}（{m.group(2)}）"
    return s


def split_counties(cell: str) -> list[str]:
    """A cell may list several counties: '1．洪湖市2．监利县' or '武昌区、汉阳区'."""
    parts = re.split(r"\d+[．.、]\s*", cell)
    out: list[str] = []
    for p in parts:
        out.extend(x.strip() for x in p.split("、") if x.strip())
    return out


# 名录用的是公布时的旧名；这里映射到条目的现名。
ALIAS = {
    "京山县": "京山市",
    "郧县": "郧阳区",
    "襄阳区": "襄州区",
    "长阳县": "长阳土家族自治县",
    "监利县": "监利市",
    "东湖高新区": "",          # 非行政区，忽略
    "武当山旅游经济特区": "丹江口市",
}

# 非遗名录页里的申报单位写法很随意，需先归一化才能落到 adcode 上：
#   '武汉市武昌区' -> '武昌区'、'宜昌市夷陵区' -> '夷陵区'、'湖北省武汉市' -> '武汉市'
#   '长阳土地家族自治县' 是源页面的错字（应为「土家族」）
#   非行政区的申报单位（院团、中心）不参与映射
TYPO = {"长阳土地家族自治县": "长阳土家族自治县"}
NOT_A_PLACE = re.compile(r"(剧院|剧团|中心|公司|协会|研究院|学校|学院|医院)$")


def resolve_place(token: str, names: dict[str, str]) -> str | None:
    """把一个申报单位/所在地字符串解析成条目 adcode，解析不出返回 None。

    名录页的写法很随意：'武汉市武昌区'、'宜昌市夷陵区'、'湖北省武汉市'。
    做法是拿条目名去和 token 的**结尾**比，优先取最长的匹配，
    这样 '武汉市武昌区' 落到 '武昌区' 而不是 '汉市武昌区'。
    """
    t = token.strip()
    if not t or NOT_A_PLACE.search(t):
        return None
    t = TYPO.get(t, t)
    if t in names:
        return names[t]
    t = ALIAS.get(t, t)
    if t in names:
        return names[t]
    # 去掉「湖北省」前缀后再试一次整名
    for pre in ("湖北省", "湖北"):
        if t.startswith(pre):
            rest = ALIAS.get(t[len(pre):], t[len(pre):])
            if rest in names:
                return names[rest]
    # 按名称长度从长到短，找 token 的结尾是不是某个条目名
    for name in sorted(names, key=len, reverse=True):
        if t.endswith(name):
            return names[name]
    return None


def main_name_to_adcode(prefix: str = "42") -> dict[str, str]:
    """name -> adcode, from the entries themselves (authoritative for this repo).

    Shared with audit_ich_coverage.py so both resolve declaring units the same way.
    """
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
    return names


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    name_to_adcode = main_name_to_adcode()

    rows = table_rows(S1_NHI)
    print(f"S1 rows: {len(rows)}")

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unmatched: set[str] = set()

    for r in rows:
        if len(r) < 6 or r[0] in ("名称", ""):
            continue
        name, batch, city, county, era, category = r[0], r[1], r[2], r[3], r[4], r[5]
        rec = {
            "name": name,
            "batch": norm_batch(batch),
            "era": era,
            "category": category,
            "city": city,
        }
        by_name[name] = rec
        # 省直辖县级行政区（天门、潜江、仙桃、神农架）的「县（市、区）」列为空，
        # 市（州）列即其本身。
        counties = split_counties(county) or split_counties(city)
        for c in counties:
            c = ALIAS.get(c, c)
            if not c:
                continue
            adcode = name_to_adcode.get(c)
            if not adcode:
                unmatched.add(f"{c}（{name}）")
                continue
            by_county.setdefault(adcode, []).append({**rec, "where": c})

    (OUT / "nhi_by_county.json").write_text(
        json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "nhi_by_name.json").write_text(
        json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"counties with national sites: {len(by_county)}")
    print(f"distinct sites: {len(by_name)}")
    if unmatched:
        print(f"unmatched county cells ({len(unmatched)}):")
        for u in sorted(unmatched):
            print("  ", u)

    # ---- 国家级非物质文化遗产（湖北省文化和旅游厅，S1） ----
    # 页面按「一、湖北省第一批国家级非物质文化遗产名录（2006年5月20日…）」分节，
    # 批次从节标题取；每节下是若干分类表。
    s = S1_ICH.read_text(encoding="utf-8", errors="replace")

    def flatten(x: str) -> str:
        """Tags -> NUL, entities decoded. Applied in one order so offsets line up."""
        return html.unescape(re.sub(r"<[^>]+>", "\x00", x))

    flat = flatten(s)
    ich_by_county: dict[str, list[dict]] = {}
    ich_names: set[str] = set()
    unresolved: dict[str, list[str]] = {}

    def batch_at(pos: int) -> str:
        head = flat[:pos]
        ms = re.findall(r"第([一二三四五])批国家级非物质文化遗产名录", head)
        if not ms:
            return ""
        n = ms[-1]
        tail = head[head.rfind(f"第{n}批国家级非物质文化遗产名录"):]
        ext = "扩展" if "扩展" in tail else ""
        ym = re.search(r"（\s*(\d{4})\s*年", tail)
        yr = ym.group(1) if ym else ""
        return f"国家级（第{n}批，{yr}）{ext}".replace("，）", "）")

    for m in re.finditer(r"<table.*?</table>", s, re.I | re.S):
        t = m.group(0)
        pos = len(flatten(s[:m.start()]))
        for r in re.findall(r"<tr.*?</tr>", t, re.I | re.S):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.I | re.S)
            cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                     for c in cells]
            if len(cells) < 4 or not re.match(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", cells[1]):
                continue
            code, name, where = cells[1], cells[2], cells[3]
            ich_names.add(name)
            rec = {"name": name, "code": code, "where": where, "level": batch_at(pos)}
            for c in re.split(r"[、,，]", where):
                adcode = resolve_place(c, name_to_adcode)
                if adcode:
                    ich_by_county.setdefault(adcode, []).append(rec)
                elif c.strip():
                    unresolved.setdefault(c.strip(), []).append(name)
    (OUT / "ich_by_county.json").write_text(
        json.dumps(ich_by_county, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nICH counties: {len(ich_by_county)}, distinct items: {len(ich_names)}")
    if unresolved:
        print(f"UNRESOLVED declaring units ({len(unresolved)}) — "
              f"each is a national item that will be missing from the index:")
        for k, v in sorted(unresolved.items()):
            print(f"   {k!r:30s} <- {v[:2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
