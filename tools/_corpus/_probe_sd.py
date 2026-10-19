import asyncio, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
TITLES = ["山东省文物保护单位", "山东省境内的全国重点文物保护单位列表", "山东省非物质文化遗产",
          "山东省", "济南市", "青岛市", "临沂市"]
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(t)
            try:
                r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=30000, exclude_external_links=True))
                raw = (r.markdown.raw_markdown or "") if getattr(r,"markdown",None) else ""
            except Exception as e:
                print(f"ERR {t} {type(e).__name__}"); continue
            ok = r.success and len(raw)>300 and "does not exist" not in raw[:200] and "Not Found" not in raw[:60]
            print(f"{'OK ' if ok else 'NO '} {t}  len={len(raw)}")
asyncio.run(main())
