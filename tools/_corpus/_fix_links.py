import asyncio,json,urllib.parse
from crawl4ai import AsyncWebCrawler,BrowserConfig,CrawlerRunConfig
Q=["郑道昭","洪振海","叔孙通","乐正子春","颜含","王鼎钧","马本斋","张勤","张衍熙","张衍鲁","伯乐","氾胜之","蒋少游"]
def srch(q):
    p={"action":"query","list":"search","srsearch":q,"srlimit":"4","format":"json"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for q in Q:
            r=await c.arun(url=srch(q),config=CrawlerRunConfig(page_timeout=45000))
            t=r.markdown.raw_markdown or ""
            try:
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                hits=[s["title"] for s in j["query"]["search"]]
                print(f"  {q:8} -> {hits}")
            except Exception: print(f"  {q:8} -> 查询失败")
asyncio.run(main())
