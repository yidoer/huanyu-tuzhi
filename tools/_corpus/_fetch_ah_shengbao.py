"""Fetch the 安徽省文物保护单位 per-batch list pages (S1 source from AGENT_BRIEF_ANHUI.md)
into the wiki cache, so `sights` can be enriched with provincial-level sites.

Wikipedia is reachable only through a real browser here; reuse crawl4ai like
fetch_wiki_c4a.py does.

Usage:
    D:\\crawl4ai\\.venv\\Scripts\\python.exe _fetch_ah_shengbao.py [--limit N]
"""
from __future__ import annotations

import asyncio
import pathlib
import sys
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki"

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

TITLES = [f"第{n}批安徽省文物保护单位" for n in
          ["一", "二", "三", "四", "五", "六", "七", "八"]]
TITLES += ["安徽省文物保护单位"]


async def fetch(crawler, title: str) -> str:
    url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(title)
    r = await crawler.arun(url=url, config=CrawlerRunConfig(
        page_timeout=30000, exclude_external_links=True))
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if r.success and raw and "does not exist" not in raw[:200] and len(raw) > 300:
        return raw
    return ""


async def main() -> int:
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    titles = TITLES[:limit] if limit else TITLES
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        for t in titles:
            raw = await fetch(crawler, t)
            if raw:
                (WIKI / f"{t}.wiki").write_text(raw, encoding="utf-8")
                print(f"[OK] {t} {len(raw)}")
                ok += 1
            else:
                print(f"[MISS] {t}")
    print(f"完成：{ok}/{len(titles)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
