import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def cat(c,lim=60):
    p={"action":"query","list":"categorymembers","cmtitle":f"Category:{c}","cmlimit":str(lim),
       "format":"json","cmtype":"page","cmnamespace":"0"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for name in ["山东小吃","鲁菜","山东饮食","济南小吃","山东特产","山东面食"]:
            r=await c.arun(url=cat(name),config=CrawlerRunConfig(page_timeout=40000))
            t=r.markdown.raw_markdown or ""
            try:
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                mem=[m["title"] for m in j.get("query",{}).get("categorymembers",[])]
                print(f"Category:{name}: {len(mem)}  {mem[:12]}")
            except Exception as e: print(f"Category:{name}: 不存在/空")
asyncio.run(main())
