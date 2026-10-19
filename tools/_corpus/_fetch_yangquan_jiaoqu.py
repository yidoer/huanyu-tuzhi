"""Fetch 郊区 (阳泉市) wikitext — the plain 郊区 article is Anhui Tongling's.

Run: D:\\crawl4ai\\.venv\\Scripts\\python.exe _fetch_yangquan_jiaoqu.py
"""
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"

TITLE = "郊区 (阳泉市)"
OUT = WIKI / "郊区_(阳泉市).wiki"


async def main() -> int:
    cfg = BrowserConfig(headless=True, viewport_width=1280, viewport_height=900)
    async with AsyncWebCrawler(config=cfg) as crawler:
        url = ("https://zh.wikipedia.org/w/index.php?action=raw&title="
               + urllib.parse.quote(TITLE))
        r = await crawler.arun(url=url, config=CrawlerRunConfig(page_timeout=30000))
        if not r.success:
            print("FETCH FAIL", r.error_message)
            return 1
        raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
        if not raw or len(raw) <= 500 or "does not exist" in raw[:200]:
            print("EMPTY/MISS", len(raw))
            return 1
        OUT.write_text(raw, encoding="utf-8")
        print(f"OK {OUT.name} {len(raw.encode('utf-8'))} bytes")
        return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
