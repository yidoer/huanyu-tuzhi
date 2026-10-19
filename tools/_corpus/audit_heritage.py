"""Audit every 国家级 heritage claim in Hubei against the S1 national register.

The register page (湖北省文化和旅游厅) is split into sections:
    一、湖北省第一批国家级非物质文化遗产名录（2006…）
    二、…第二批…（2008…）
    …
    湖北省国家级非物质文化遗产扩展项目名录（<year>…）
Each section holds category tables. This derives name -> batch from those
sections and compares it with the `level` string each entry records, so a
wrong batch (or a provincial item mislabelled 国家级) surfaces.

Usage: python audit_heritage.py [adcode-prefix]
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PAGE = HERE / "_corpus" / "web" / "ich_hubei_guojia.html"

CN = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5"}
# 条目里写的是中文批次名，注册表解析出的是阿拉伯数字，比较时要换回去。
AR = {v: k for k, v in CN.items()}

# 节标题。扩展名录可能自带批次号（2008 年那份写作「第一批…扩展项目名录」，
# 它扩充的是第一批），也可能不带（2011、2014 两份，批次随同次公布的主名录）。
HEAD = re.compile(
    r"湖北省(?:第([一二三四五])批)?国家级非物质文化遗产(扩展项目)?名录"
    r"[^（]{0,20}（\s*(\d{4})\s*年"
)


def flatten(x: str) -> str:
    """Tags -> NUL, entities decoded, in one pass so offsets line up."""
    return html.unescape(re.sub(r"<[^>]+>", "\x00", x))


def sections(page: str) -> list[tuple[int, str, str, bool]]:
    """[(offset, batch, year, is_extension)] in document order."""
    flat = flatten(page)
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


def base(s: str) -> str:
    """项目名去掉括号里的具体子项：'木雕 （武汉木雕船模 ）' -> '木雕'."""
    return re.sub(r"[\s·]", "", re.split(r"[（(]", s or "")[0])


def norm(s: str) -> str:
    """Compare names ignoring whitespace and punctuation."""
    return re.sub(r"[\s（）()·、]", "", s or "")


def register() -> dict[str, list[dict]]:
    """name -> records. Indexed under both the full name and its base name.

    The register groups sub-items under one parenthetical, e.g.
    '薅草锣鼓（宜昌薅草锣鼓、五峰土家族薅草锣鼓、…）', while an entry names the
    sub-item alone ('薅草锣鼓（宜昌薅草锣鼓）'). Indexing by base name as well
    lets those match. An item can also appear in a main section *and* a later
    extension section, so keep every record rather than letting the last win.
    """
    s = PAGE.read_text(encoding="utf-8", errors="replace")
    flat = flatten(s)
    secs = sections(s)
    out: dict[str, list[dict]] = {}

    def section_at(pos: int) -> tuple[str, str, bool]:
        prev = [x for x in secs if x[0] < pos]
        if not prev:
            return "", "", False
        _, batch, year, ext = prev[-1]
        return batch, year, ext

    for t in re.findall(r"<table.*?</table>", s, re.I | re.S):
        # 批次逐行取：扩展项目名录的节标题落在表格**内部**，按表格起点取一次批次
        # 会把标题之后的行全算进上一批。
        tstart = len(flatten(s[:s.find(t)]))
        for rm in re.finditer(r"<tr.*?</tr>", t, re.I | re.S):
            rpos = tstart + len(flatten(t[:rm.start()]))
            batch, year, ext = section_at(rpos)
            c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x))).strip()
                 for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", rm.group(0), re.I | re.S)]
            if len(c) < 4 or not re.match(r"^[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", c[1]):
                continue
            rec = {"raw": c[2], "code": c[1], "where": c[3],
                   "batch": batch, "year": year, "ext": ext}
            for key in {norm(c[2]), norm(base(c[2]))}:
                if key:
                    out.setdefault(key, []).append(rec)
    return out


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "42"
    reg = register()
    print(f"national register items parsed: {len(reg)}\n")

    problems, conventions, checked = [], [], 0
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        for h in j.get("heritage", []):
            lvl = h.get("level", "")
            if "国家级" not in lvl:
                continue
            checked += 1
            recs = reg.get(norm(h["name"])) or reg.get(norm(base(h["name"])))
            if not recs:
                problems.append(f"NOT-IN-REGISTER  {j['adcode']} {j['name']}: {h['name']}  [{lvl}]")
                continue

            def detail(r: dict) -> str:
                return (f"第{AR.get(r['batch'], r['batch'])}批{r['year']}"
                        f"{'扩展' if r['ext'] else ''}")

            # 事实层：年份必须与注册表相符（批次序号另见 conventions）。
            years = {r["year"] for r in recs if r["year"]}
            mine = set(re.findall(r"(20\d\d)", lvl))
            if years and mine and not (years & mine):
                problems.append(
                    f"YEAR-MISMATCH    {j['adcode']} {j['name']}: {h['name']}\n"
                    f"                   entry=[{lvl}]  register={'; '.join(sorted(map(detail, recs)))}")
                continue

            # 表述层：批次序号与「扩展」标记的写法。
            # 注册表把扩展项目单列一节（如「第一批…扩展项目名录（2008）」），
            # 条目若只写「国家级（第二批，2008）」就丢掉了「扩展」这一信息，
            # 读起来像是第二批新增项目。年份一致，故只作提示，不算错误。
            def ok(r: dict) -> bool:
                b = f"第{AR.get(r['batch'], r['batch'])}批"
                if r["batch"] and b not in lvl:
                    return False
                if r["ext"] and "扩展" not in lvl:
                    return False
                return True

            if not any(ok(r) for r in recs):
                conventions.append(
                    f"{j['adcode']} {j['name']}: {h['name']}\n"
                    f"      entry=[{lvl}]  register={'; '.join(sorted(map(detail, recs)))}")

    print(f"国家级 heritage claims checked: {checked}")
    if problems:
        print(f"\nPROBLEMS ({len(problems)}):")
        for p in problems:
            print("  " + p)
    else:
        print("no factual problems: every claim is national and its year matches the register")
    if conventions:
        print(f"\nCONVENTION NOTES ({len(conventions)}) — year is right, only the batch "
              f"ordinal / 扩展 marker differs from the register's section:")
        for c in conventions:
            print("  " + c)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
