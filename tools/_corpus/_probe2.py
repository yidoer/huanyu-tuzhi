import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def search(q,lim=20):
    p={"action":"query","list":"search","srsearch":q,"srlimit":str(lim),"format":"json"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for q in ['insource:"各级非物质文化遗产列表"','山东 非物质文化遗产 名录 省级']:
            r=await c.arun(url=search(q),config=CrawlerRunConfig(page_timeout=40000))
            t=(r.markdown.raw_markdown or "")
            try:
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                print(f"--- {q}  ({j['query']['searchinfo'].get('totalhits')} hits)")
                for s in j["query"]["search"][:20]: print("   ",s["title"])
            except Exception as e: print(q,"fail",t[:200])
asyncio.run(main())
