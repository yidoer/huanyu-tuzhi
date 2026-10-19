"""Audit every 国家级 heritage claim in Shanxi (14*) entries against the S1 register.

Direction: 错 — an entry claims an item that the register does not have, or the
year on the claim does not match the register. The register is the ihchina.cn
project database dump (tools/_corpus/_ih_shanxi.json, S1 文化和旅游部), the
same source build_index_shanxi_ich.py indexes.

Usage: uv run --project .. python -I audit_shanxi_heritage.py [prefix=14]
Exit 1 on factual problems; convention mismatches (batch ordinal / 扩展 marker
phrasing) are printed as notes only.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
S1_ICH = HERE / "_ih_shanxi.json"


def norm(s: str) -> str:
    """Compare names ignoring whitespace and punctuation."""
    return re.sub(r"[\s（）()·、]", "", s or "")


def base(s: str) -> str:
    """项目名去掉括号里的具体子项：'木雕（武汉木雕船模）' -> '木雕'."""
    return re.sub(r"[\s·]", "", re.split(r"[（(]", s or "")[0])


def register() -> dict[str, list[dict]]:
    """norm(full name) and norm(base name) -> [records]. Keeps every record so a
    main listing and later extension both stay visible."""
    items = json.loads(S1_ICH.read_text(encoding="utf-8"))
    out: dict[str, list[dict]] = {}
    seen: set[tuple[str, str, str]] = set()
    for x in items:
        title = (x.get("title") or "").strip()
        key = (title, (x.get("project_num") or "").strip(), (x.get("province") or "").strip())
        if key in seen:
            continue
        seen.add(key)
        rx = re.sub(r"</?br\s*/?>", " ", x.get("rx_time") or "")
        m = re.search(r"(\d{4})", rx)
        batch = re.search(r"第([一二三四五六七八九十]+)批", rx)
        rec = {
            "raw": title,
            "year": m.group(1) if m else "",
            "batch": batch.group(1) if batch else "",
            "cate": x.get("cate") or "",
        }
        for k in {norm(title), norm(base(title))}:
            if k:
                out.setdefault(k, []).append(rec)
    return out


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "14"
    reg = register()
    print(f"national register items parsed: {len(reg)}\n")

    problems, notes, checked = [], [], 0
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

            years = {r["year"] for r in recs if r["year"]}
            mine = set(re.findall(r"(20\d\d)", lvl))
            if years and mine and not (years & mine):
                problems.append(
                    f"YEAR-MISMATCH    {j['adcode']} {j['name']}: {h['name']}\n"
                    f"                   entry=[{lvl}]  register={sorted(years)}")
                continue

            def ok(r: dict) -> bool:
                # 原始名录解析出的 batch 只有数字部分（「二」），补全成「第二批」再查；
                # 条目 level 按仓库惯例写「（第二批，2008）」
                if r["batch"] and f"第{r['batch']}批" not in lvl:
                    return False
                if r["cate"] == "扩展项目" and "扩展" not in lvl:
                    return False
                return True

            if not any(ok(r) for r in recs):
                detail = "; ".join(f"第{r['batch']}批{r['year']}{'扩展' if r['cate'] == '扩展项目' else ''}"
                                   for r in recs)
                notes.append(f"{j['adcode']} {j['name']}: {h['name']}\n"
                             f"      entry=[{lvl}]  register={detail}")

    print(f"国家级 heritage claims checked: {checked}")
    if problems:
        print(f"\nPROBLEMS ({len(problems)}):")
        for p in problems:
            print("  " + p)
    else:
        print("no factual problems: every claim is national and its year matches the register")
    if notes:
        print(f"\nCONVENTION NOTES ({len(notes)}) — year is right, only the batch "
              f"ordinal / 扩展 marker differs from the register:")
        for c in notes:
            print("  " + c)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
