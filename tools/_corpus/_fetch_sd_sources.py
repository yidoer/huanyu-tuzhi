import asyncio, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
WIKI = pathlib.Path("_corpus/wiki")
TITLES = ["山东省文物保护单位", "山东省境内的全国重点文物保护单位列表"]
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(t)
            r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=30000, exclude_external_links=True))
            raw = (r.markdown.raw_markdown or "") if getattr(r,"markdown",None) else ""
            if r.success and len(raw)>300 and "does not exist" not in raw[:200]:
                (WIKI/f"{t}.wiki").write_text(raw, encoding="utf-8")
                print(f"[OK] {t} {len(raw)}")
            else:
                print(f"[FAIL] {t}")
asyncio.run(main())
