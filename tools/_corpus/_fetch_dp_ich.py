import asyncio,pathlib,urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        u="https://zh.wikipedia.org/w/index.php?action=raw&title="+urllib.parse.quote("東平縣各級非物質文化遺產列表")
        r=await c.arun(url=u,config=CrawlerRunConfig(page_timeout=45000))
        raw=r.markdown.raw_markdown or ""
        pathlib.Path("_dp_ich.wiki").write_text(raw,encoding="utf-8")
        print("len",len(raw))
asyncio.run(main())
