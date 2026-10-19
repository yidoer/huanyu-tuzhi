# _c3233_climate_probe.py — 探测 32/33 缺气候条目的维基 {{Weather box}} 模板
#
# 背景：中文维基县级条目的气候表常不写在正文，而 transclude 自
# `Template:<地名>气候数据`。模板名与政区级别无关（东台市、天台县、温岭市
# 都有自己的模板），所以对**每个缺 climate 的条目**逐一探测模板是否存在，
# 比只扫语料正文里出现过的模板名更全 —— 正文没 transclude 的条目，模板
# 也可能存在（宿迁市就是这种）。
#
# 只抓取并原样缓存 raw wikitext，不做解析（解析交给 _c3233_climate_build.py，
# 便于离线复核与重跑）。
#
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _c3233_climate_probe.py [32 33]
from __future__ import annotations

import asyncio
import json
import pathlib
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
CACHE = HERE / "_corpus" / "climate_tmpl"

SUFFIXES = ["气候数据", "氣候數據"]


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def gap_entries(prefix: str) -> list[tuple[str, str]]:
    """缺 climate 的市/县级条目 (adcode, name)。省级 xx0000 跳过。"""
    out = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o["adcode"].endswith("0000"):
            continue
        if o.get("climate"):
            continue
        out.append((o["adcode"], o["name"]))
    return out


async def main() -> int:
    prefixes = [a for a in sys.argv[1:] if a in ("32", "33")] or ["32", "33"]
    CACHE.mkdir(parents=True, exist_ok=True)
    jobs: list[tuple[str, str, str]] = []
    for p in prefixes:
        for ad, name in gap_entries(p):
            for suf in SUFFIXES:
                jobs.append((ad, name, f"{name}{suf}"))

    found: dict[str, str] = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i, (ad, name, tmpl) in enumerate(jobs, 1):
            cache_file = CACHE / f"{tmpl}.txt"
            if cache_file.exists():
                raw = cache_file.read_text(encoding="utf-8")
            else:
                try:
                    r = await c.arun(url=raw_api("Template:" + tmpl),
                                     config=CrawlerRunConfig(page_timeout=30000))
                    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
                except Exception as e:            # noqa: BLE001
                    print(f"  {ad} ERR {tmpl}: {e}")
                    continue
                s = raw.strip()
                if s.startswith("```") and s.endswith("```"):
                    raw = s[s.index("\n") + 1:s.rindex("```")]
                cache_file.write_text(raw, encoding="utf-8")
                await asyncio.sleep(0.3)
            if "Weather box" not in raw and "weather box" not in raw.lower():
                continue
            # 一个条目拿到一个模板就够（简体优先，因为 SUFFIXES 简体在前）
            found.setdefault(ad, tmpl)
            if i % 25 == 0:
                print(f"  {i}/{len(jobs)} 已命中 {len(found)}")
    out = HERE / "_climate_tmpl_found.json"
    out.write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    for ad, t in sorted(found.items()):
        print(f"  {ad} -> {t}")
    print(f"命中 {len(found)} / 探测 {len(jobs)} 个模板名")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
