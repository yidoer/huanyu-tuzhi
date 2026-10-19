import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def search(q,lim=30):
    p={"action":"query","list":"search","srsearch":q,"srlimit":str(lim),"format":"json"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        r=await c.arun(url=search('intitle:"非物质文化遗产列表" 山东'),config=CrawlerRunConfig(page_timeout=45000))
        t=r.markdown.raw_markdown or ""
        j=json.loads(t[t.index("{"):t.rindex("}")+1])
        print("山东县级非遗列表:",j["query"]["searchinfo"].get("totalhits"))
        for s in j["query"]["search"]: print("   ",s["title"])
        r=await c.arun(url=search('intitle:"各级非物质文化遗产列表"'),config=CrawlerRunConfig(page_timeout=45000))
        t=r.markdown.raw_markdown or ""
        j=json.loads(t[t.index("{"):t.rindex("}")+1])
        print("\n全国「各级非遗列表」:",j["query"]["searchinfo"].get("totalhits"))
        for s in j["query"]["search"]: print("   ",s["title"])
asyncio.run(main())
