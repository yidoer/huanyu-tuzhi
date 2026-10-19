import asyncio, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
T=["中国地理标志产品保护列表","中国农产品地理标志登记列表"]
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in T:
            u="https://zh.wikipedia.org/w/index.php?action=raw&title="+urllib.parse.quote(t)
            r=await c.arun(url=u,config=CrawlerRunConfig(page_timeout=60000))
            raw=(r.markdown.raw_markdown or "")
            if r.success and len(raw)>500:
                pathlib.Path(f"_gi_{t}.wiki").write_text(raw,encoding="utf-8")
                print(f"[OK] {t} {len(raw)}")
            else: print(f"[FAIL] {t} {len(raw)}")
asyncio.run(main())
