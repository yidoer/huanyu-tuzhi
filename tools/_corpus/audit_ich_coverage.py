"""Coverage audit: every national ICH item in the S1 register should appear in
the entry of the county it is declared by.

audit_heritage.py checks the other direction (each entry's claim is real). This
checks for *omissions* — an item the register attributes to a county that the
county's entry never lists. Those are the ones that go unnoticed: a missing item
looks exactly like a county that has none.

The register page is the same 湖北省文化和旅游厅 page build_index.py parses, so
the section/extension logic is shared with it.

Usage: python audit_ich_coverage.py [adcode-prefix]
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

import build_index as bi

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PAGE = HERE / "_corpus" / "web" / "ich_hubei_guojia.html"

CN = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5"}

# 主名录与扩展项目名录的节标题。扩展名录可能自带批次号（2008 年的那份写作
# 「第一批国家级非物质文化遗产扩展项目名录」），也可能不带（2011、2014 两份）。
HEAD = re.compile(
    r"湖北省(?:第([一二三四五])批)?国家级非物质文化遗产(扩展项目)?名录"
    r"[^（]{0,20}（\s*(\d{4})\s*年"
)


def norm(s: str) -> str:
    """Compare names ignoring whitespace and punctuation."""
    return re.sub(r"[\s（）()·、]", "", s or "")


def base(s: str) -> str:
    """'锣鼓艺术(鄂州牌子锣)' -> '锣鼓艺术'."""
    return re.sub(r"[\s·]", "", re.split(r"[（(]", s or "")[0])


def sections(page: str) -> list[tuple[int, str, str, bool]]:
    """[(offset, batch, year, is_extension)] in document order.

    2011/2014 的扩展项目名录标题不带批次号；它们与同一次公布的批次名录配套，
    所以批次回退到前面最近的主名录批次（2011 扩展 -> 第三批，2014 扩展 -> 第四批）。
    """
    flat = html.unescape(re.sub(r"<[^>]+>", "\x00", page))
    out: list[tuple[int, str, str, bool]] = []
    last_main = ""
    for m in HEAD.finditer(flat):
        ext = m.group(2) is not None
        batch = CN.get(m.group(1), "") if m.group(1) else ""
        if ext and not batch:
            batch = last_main
        if not ext:
            last_main = batch
        out.append((m.start(), batch, m.group(3), ext))
    return out


def section_at(secs: list[tuple[int, str, str, bool]], pos: int):
    prev = [s for s in secs if s[0] < pos]
    return prev[-1] if prev else (0, "", "", False)


def level_of(batch: str, year: str, ext: bool) -> str:
    """The level string an entry should carry for this record.

    Matches the repo's dominant convention: 国家级扩展（第N批，YYYY） for an
    item added to an earlier batch by a later extension listing, and
    国家级（第N批，YYYY） for a main-listing item.
    """
    if ext:
        # 扩展名录标题不带「第N批」；它扩充的是被它列出的那一批。
        return f"国家级扩展（第{batch}批，{year}）"
    return f"国家级（第{batch}批，{year}）"


def register() -> list[dict]:
    """Every national ICH row: {name, code, where, level, adcodes}."""
    page = PAGE.read_text(encoding="utf-8", errors="replace")
    secs = sections(page)
    name_to_adcode = bi.main_name_to_adcode()
    rows: list[dict] = []

    for m in re.finditer(r"<table.*?</table>", page, re.I | re.S):
        t = m.group(0)
        # 批次必须逐行取：扩展项目名录的节标题落在某个表格**内部**，
        # 若按表格起点取一次批次，标题之后的行会全部算进上一批。
        tstart = len(html.unescape(re.sub(r"<[^>]+>", "\x00", page[:m.start()])))
        for rm in re.finditer(r"<tr.*?</tr>", t, re.I | re.S):
            rpos = tstart + len(html.unescape(re.sub(r"<[^>]+>", "\x00", t[:rm.start()])))
            _, batch, year, ext = section_at(secs, rpos)
            if not batch:
                continue
            c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
                 for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", rm.group(0), re.I | re.S)]
            if len(c) < 4 or not re.match(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", c[1]):
                continue
            adcodes = []
            for tok in re.split(r"[、,，]", c[3]):
                ad = bi.resolve_place(tok, name_to_adcode)
                if ad:
                    adcodes.append(ad)
            rows.append({"name": c[2], "code": c[1], "where": c[3],
                         "level": level_of(batch, year, ext), "adcodes": adcodes})
    return rows


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "42"
    rows = register()
    print(f"register rows with a batch: {len(rows)}")

    missing: list[str] = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j["adcode"] not in {a for r in rows for a in r["adcodes"]}:
            continue
        have = {norm(h["name"]) for h in j.get("heritage", [])}
        have |= {norm(base(h["name"])) for h in j.get("heritage", [])}
        for r in rows:
            if j["adcode"] not in r["adcodes"]:
                continue
            if norm(r["name"]) in have or norm(base(r["name"])) in have:
                continue
            missing.append(
                f"{j['adcode']} {j['name']:10s} | {r['name']:28s} | "
                f"{r['level']:24s} | {r['code']:8s} | where={r['where']}")

    if missing:
        print(f"\nMISSING from entries ({len(missing)}):")
        for x in missing:
            print("  " + x)
    else:
        print("\nevery register item is present in its county's entry")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
