import asyncio, urllib.parse, sys
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
TITLES = ["安徽省非物质文化遗产", "安徽省非物质文化遗产名录", "安徽省省级非物质文化遗产名录",
          "安徽省文物保护单位"]
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(t)
            r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=30000, exclude_external_links=True))
            raw = (r.markdown.raw_markdown or "") if getattr(r,"markdown",None) else ""
            ok = r.success and raw and "does not exist" not in raw[:200] and "Not Found" not in raw[:60]
            print(f"{'OK ' if ok else 'NO '} {t}  len={len(raw)}")
            print("     ", (raw[:150].replace(chr(10),' ') if ok else ''))
asyncio.run(main())
