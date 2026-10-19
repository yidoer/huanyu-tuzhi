import asyncio, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
URLS=[("省文旅厅非遗","http://whhly.shandong.gov.cn/col/col107561/index.html"),
      ("百度百科 山东省非物质文化遗产","https://baike.baidu.com/item/"+urllib.parse.quote("山东省非物质文化遗产")),
      ("东平县各级非遗列表","https://zh.wikipedia.org/w/index.php?action=raw&title="+urllib.parse.quote("東平縣各級非物質文化遺產列表"))]
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for nm,u in URLS:
            try:
                r=await c.arun(url=u,config=CrawlerRunConfig(page_timeout=45000))
                t=(r.markdown.raw_markdown or "")
                print(f"--- {nm}: success={r.success} len={len(t)}")
                print(t[:400].replace("\n"," ")[:400])
            except Exception as e: print(nm,"ERR",e)
asyncio.run(main())
