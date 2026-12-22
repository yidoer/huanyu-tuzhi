"""build_europe_stats.py — 从 summary 里抽面积/人口写进 stats（生成层第二步）

中国区的 `stats` 是结构化键值（面积、人口、区划…）。欧洲二级政区刚补的 summary
里已经带着这些数字（「总面积294.28平方公里，总人口37,882人（2011年）」），
再从维基抓一遍是浪费——直接从 summary 里按正则抽，抽不到就不写。

只抽两类，因为这两类在导语里有稳定的表述形态，误抽风险最低：
  * 面积：「总面积 294.28 平方公里」「面积 61 平方公里」「辖区 11.59 km²」
  * 人口：「总人口 37,882 人（2011年）」「2009年人口 31,013 人」「人口为 21,191」
值里带上年份（如果原文给了），因为同一地区不同年份的人口不是一个数。

抽不到就不写——宁可 stats 空着，也不要塞一个猜的数字。

用法：
    uv run python build_europe_stats.py --dry
    uv run python build_europe_stats.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"

EUROPE = {
    "020", "040", "056", "070", "100", "112", "191", "196", "203", "208", "233",
    "246", "250", "276", "300", "336", "348", "352", "372", "380", "428", "438",
    "440", "442", "470", "492", "498", "499", "528", "578", "616", "620", "642",
    "643", "674", "688", "703", "705", "724", "752", "756", "804", "807", "826",
}

NUM = r"(\d[\d,\.]*)"
# 面积：数字 + 面积单位，允许「总面积／面积／辖区面积」等前缀
AREA_RE = re.compile(
    r"(?:总面积|面积|辖区|全区|全县|全市)[^。；，]{0,12}?" + NUM
    + r"\s*(平方公里|平方千米|km²|km2|平方公尺)")
# 人口：只认「总人口 N」，**不能**让中间跨到「人口密度」。
# 这一条是踩出来的：奥地利各县的导语是「总面积453.1平方公里，总人口39601，
# 人口密度87人/平方公里」，宽松的写法会把密度 87 当成人口写进去——把 3.9 万人
# 的县标成 87 人，比空着还糟。所以：
#   * 「总人口」后面必须紧跟数字（不跨逗号）；
#   * 「人口」后面若出现「密度」则丢弃；
#   * 数字后面必须是「人」，不能是「人/平方公里」。
POP_RE = re.compile(
    r"(?:(\d{4})\s*年[^。；，]{0,8}?)?(?:总人口|人口(?:数量)?(?:为|是)?)"
    r"\s*[:：]?\s*" + NUM + r"\s*(?:人(?![／/每])|(?=[，,。；]))")
# 后者是「总人口39601，人口密度87人/平方公里」这种形态：数字后面直接跟逗号，
# 单位在下一句。此时要求前面必须是「总人口」，避免把别的数字当人口。


def clean_num(s: str) -> str:
    s = s.replace(",", "").rstrip(".")
    try:
        v = float(s)
    except ValueError:
        return ""
    return f"{v:,.0f}" if v >= 1000 else f"{v:g}"


def main() -> int:
    ap = argparse.ArgumentParser(description="从 summary 抽 stats")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    by = {str(p["adcode"]): p for p in idx["places"]}
    eu_prov = {a for a, p in by.items()
               if p.get("level") == "province" and str(p.get("parent")) in EUROPE}

    n_area = n_pop = n_entry = 0
    for a, p in sorted(by.items()):
        lvl = p.get("level")
        in_eu = (lvl == "province" and str(p.get("parent")) in EUROPE) or \
                (lvl == "city" and str(p.get("parent")) in eu_prov)
        if not in_eu:
            continue
        f = PLACES / f"{a}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        summ = o.get("summary") or ""
        if not summ:
            continue
        stats = o.get("stats") or {}
        if stats:                       # 已有结构化统计就不动（人工层写的更全）
            continue
        added: dict[str, str] = {}
        m = AREA_RE.search(summ)
        if m:
            v = clean_num(m.group(1))
            unit = m.group(2)
            unit = "平方千米" if unit in ("平方公里", "km²", "km2") else unit
            if v:
                added["面积"] = f"{v} {unit}"
                n_area += 1
        m = POP_RE.search(summ)
        if m:
            year, v = m.group(1), clean_num(m.group(2))
            if v:
                added["人口"] = f"{v} 人" + (f"（{year}年）" if year else "")
                n_pop += 1
        if not added:
            continue
        o["stats"] = added
        n_entry += 1
        if not args.dry:
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")

    print(f"{'（dry）' if args.dry else ''}写 stats 的条目 {n_entry}"
          f"（面积 {n_area} · 人口 {n_pop}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
