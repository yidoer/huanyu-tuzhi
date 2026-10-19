"""Fetch the Shanxi list articles as raw wikitext, the way the Shandong corpus
did (crawl4ai real browser; plain urllib gets SSL EOF on wikipedia).

Titles (saved into _corpus/wiki/):
    山西省境内的全国重点文物保护单位列表   -> 山西省境内的全国重点文物保护单位列表.wiki
        the S2 transcription of the official 山西省 national-protected-sites
        register, same role as the Shandong/Anhui list articles.

Run: D:\\crawl4ai\\.venv\\Scripts\\python.exe _fetch_shanxi_lists.py
"""
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"

TITLES = [
    "山西省境内的全国重点文物保护单位列表",
]

# 同名歧义标题：阳泉市/晋城市的「城区」「矿区」在维基上是消歧义页下的条目，
# 批量抓取脚本拿到的是通用条目，这里按确切标题补抓。
EXTRA = [
    "城区 (阳泉市)",
    "矿区 (阳泉市)",
    "城区 (晋城市)",
]


async def fetch(crawler: AsyncWebCrawler, title: str) -> str:
    url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(title)
    r = await crawler.arun(url=url, config=CrawlerRunConfig(page_timeout=30000))
    if not r.success:
        return ""
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if raw and "does not exist" not in raw[:200] and len(raw) > 200 and ("{{" in raw or "[[" in raw):
        return raw
    return ""


async def main() -> int:
    ok = 0
    WIKI.mkdir(parents=True, exist_ok=True)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        for t in TITLES + EXTRA:
            body = await fetch(crawler, t)
            if body:
                out = WIKI / f"{t.replace(' ', '_')}.wiki"
                out.write_text(body, encoding="utf-8")
                print(f"[OK] {t} {len(body)}", flush=True)
                ok += 1
            else:
                print(f"[MISS] {t}", flush=True)
            await asyncio.sleep(0.5)
    print(f"完成 {ok}/{len(TITLES) + len(EXTRA)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
