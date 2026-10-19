"""_tmp_hn_check.py — 为对账裁决补抓几个条目原文（只写缓存，不碰 data/）。

  D:/crawl4ai/.venv/Scripts/python.exe -I _tmp_hn_check.py
"""
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"

TITLES = [
    "嵩阳书院",
    "五岩寺石窟",
    "鹤山区各级文物保护单位列表",
    "千佛寺石窟",
    "汝宁石桥",
    "宏济桥",
]


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


async def fetch_raw(c, title: str, tries: int = 3) -> str:
    for k in range(tries):
        try:
            r = await c.arun(url=raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            if r is not None and raw:
                return raw
        except Exception as e:
            print(f"  [retry {k + 1}] {type(e).__name__} {str(e)[:100]}", flush=True)
        await asyncio.sleep(3)
    return ""


async def main() -> int:
    WIKI.mkdir(parents=True, exist_ok=True)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            dest = WIKI / f"{t}.wiki"
            if dest.exists() and dest.stat().st_size > 200:
                print(f"[SKIP] {t}")
                continue
            raw = await fetch_raw(c, t)
            if raw:
                dest.write_text(raw, encoding="utf-8")
                print(f"[OK] {t} {len(raw)}")
            else:
                print(f"[MISS] {t}")
            await asyncio.sleep(0.4)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
