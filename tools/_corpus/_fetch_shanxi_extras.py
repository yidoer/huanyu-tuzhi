"""Fetch a few extra wikitext articles needed to source specific claims in the
Shanxi province entry: the 晋阳起兵 date (the 山西省 article's 619年 is a known
transcription error) and the origin notes for people (武则天/徐向前/傅作义).

Run: D:\\crawl4ai\\.venv\\Scripts\\python.exe _fetch_shanxi_extras.py
"""
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"

TITLES = [
    "晋阳起兵",
    "武则天",
    "徐向前",
    "傅作义",
    "关羽",
    "北武当山",
    "碛口镇",
    "五老峰 (永济市)",
    "雁门关",
    "上党区 (长治市)",
    "柳林县",
]


async def fetch(crawler: AsyncWebCrawler, title: str) -> str:
    url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(title)
    r = await crawler.arun(url=url, config=CrawlerRunConfig(page_timeout=30000))
    if not r.success:
        return ""
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if raw and "does not exist" not in raw[:200] and len(raw) > 500:
        return raw
    return ""


async def main() -> int:
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        for t in TITLES:
            out = WIKI / f"{t}.txt"
            if out.exists():
                print(f"[SKIP] {t} (cached)")
                ok += 1
                continue
            body = await fetch(crawler, t)
            if body:
                out.write_text(body, encoding="utf-8")
                print(f"[OK] {t} {len(body)}", flush=True)
                ok += 1
            else:
                print(f"[MISS] {t}", flush=True)
            await asyncio.sleep(0.5)
    print(f"完成 {ok}/{len(TITLES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
