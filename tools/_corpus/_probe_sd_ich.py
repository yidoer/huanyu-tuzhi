import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def search(q):
    p={"action":"query","list":"search","srsearch":q,"srlimit":"12","format":"json"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for q in ["山东省非物质文化遗产","山东省非物质文化遗产代表性项目名录"]:
            r=await c.arun(url=search(q),config=CrawlerRunConfig(page_timeout=40000))
            t=(r.markdown.raw_markdown or "")
            try:
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                print(f"--- {q}")
                for s in j["query"]["search"][:12]:
                    print("   ",s["title"])
            except Exception as e:
                print(q,"parse fail",e,t[:200])
asyncio.run(main())
