"""_climate_from_template.py — 从维基 {{XX气候数据}} 模板机械提取气候数据。

背景：中文维基县级条目的气候表并不写在条目正文，而是 transclude 自
`Template:<地名>气候数据`（{{Weather box}}）。因此条目 raw wikitext 里只有
一句 `{{郑州市气候数据}}`，正文看不到任何数字——这正是 climate 覆盖率低的主因。
模板渲染出来就是条目页面上显示的气候表，故属该条目 S2 来源的一部分。

只提取**模板中直接写明的值**，不做任何推算以外的加工：
  - 一月均温 / 七月均温   ← Jan/Jul mean C（直接）
  - 极端最高气温 / 极端最低气温 ← 各月 record high 取最大 / record low 取最小
  - 年降水量             ← 各月 precipitation mm 求和（12 个数相加，纯算术）
  - 气候类型             ← 模板无此字段，故不写（正文有则另由 agent 补）

产出 `_climate_prop_{prefix}.json`，**只提案，不写 data/**。

用法：python -I _climate_from_template.py 32
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TMPL_RE = re.compile(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}")


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s


def num(s: str) -> float | None:
    s = s.replace("−", "-").replace("–", "-").strip()
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(m.group(0)) if m else None


def parse_box(raw: str) -> dict:
    """从 {{Weather box}} 取字段。

    月平均高/低温（high C / low C）与**极端**气温（record high C / record low C）
    必须分开存：前者是「最热月的平均最高」，后者才是真正的极值。混在一起会把
    无锡 7 月平均高温 32.4℃ 误标成「极端最高气温」。
    """
    out: dict = {"mean": {}, "precip": {}, "hi_avg": {}, "lo_avg": {},
                 "hi_rec": {}, "lo_rec": {}, "period": ""}
    m = re.search(r"\|\s*location\s*=\s*([^\n|]+)", raw)
    if m:
        out["period"] = m.group(1).strip()
    for line in raw.split("\n"):
        line = line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        k, _, v = line[1:].partition("=")
        k, v = k.strip(), v.strip()
        mm = re.match(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(.*)$", k)
        if not mm:
            continue
        mon, field = mm.group(1), mm.group(2).strip().lower()
        x = num(v)
        if x is None:
            continue
        if field == "mean c":
            out["mean"][mon] = x
        elif field == "high c":
            out["hi_avg"][mon] = x
        elif field == "low c":
            out["lo_avg"][mon] = x
        elif field == "record high c":
            out["hi_rec"][mon] = x
        elif field == "record low c":
            out["lo_rec"][mon] = x
        elif field == "precipitation mm":
            out["precip"][mon] = x
    return out


def build_climate(box: dict) -> dict:
    cl: dict = {}
    period = box["period"] or ""
    per = f"（{period}）" if period else ""
    if len(box["mean"]) == 12:
        cl["一月均温"] = f"{box['mean']['Jan']:g}℃{per}"
        cl["七月均温"] = f"{box['mean']['Jul']:g}℃{per}"
        cl["年平均气温"] = (f"{sum(box['mean'].values()) / 12:.1f}℃{per}"
                            "（各月均温算术平均）")
    if len(box["precip"]) == 12:
        cl["年降水量"] = f"{sum(box['precip'].values()):g} 毫米{per}（各月合计）"
    # 极值只在模板确实给了 record 字段时才写；没有就宁缺，不用月平均冒充
    if box["hi_rec"]:
        cl["极端最高气温"] = f"{max(box['hi_rec'].values()):g}℃{per}"
    if box["lo_rec"]:
        cl["极端最低气温"] = f"{min(box['lo_rec'].values()):g}℃{per}"
    return cl


async def main() -> int:
    prefix = sys.argv[1]
    # 收集 adcode -> 模板名
    jobs: dict[str, tuple[str, str]] = {}
    for f in sorted(WIKI.glob(f"{prefix}*.txt")):
        ad = f.name[:6]
        m = TMPL_RE.search(f.read_text(encoding="utf-8"))
        if m:
            jobs[ad] = (m.group(1).strip(), f.name)
    print(f"{prefix}: {len(jobs)} 条语料引用了气候数据模板")

    prop: dict = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i, (ad, (tmpl, fname)) in enumerate(sorted(jobs.items()), 1):
            title = tmpl if tmpl.startswith("Template:") else f"Template:{tmpl}"
            try:
                r = await c.arun(url=raw_api(title),
                                 config=CrawlerRunConfig(page_timeout=30000))
                raw = unfence(r.markdown.raw_markdown or "") if r.success else ""
            except Exception as e:
                print(f"  {ad} ERR {e}")
                continue
            if "Weather box" not in raw and "weather box" not in raw.lower():
                print(f"  {ad} 非气候模板 {title}")
                continue
            cl = build_climate(parse_box(raw))
            if cl:
                prop[ad] = {"name": fname[7:-4], "template": title,
                            "climate": cl}
            if i % 20 == 0:
                print(f"  {i}/{len(jobs)} 已得 {len(prop)}")
            await asyncio.sleep(0.3)

    dst = HERE / f"_climate_prop_{prefix}.json"
    dst.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"提案 {len(prop)} 条 → {dst.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
