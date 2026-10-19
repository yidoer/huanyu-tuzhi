import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def search(q):
    p={"action":"query","list":"search","srsearch":q,"srlimit":"15","format":"json"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for q in ["中国地理标志产品","山东省 地理标志产品 列表","国家地理标志产品 山东"]:
            r=await c.arun(url=search(q),config=CrawlerRunConfig(page_timeout=45000))
            t=r.markdown.raw_markdown or ""
            try:
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                print(f"--- {q} ({j['query']['searchinfo'].get('totalhits')})")
                for s in j["query"]["search"][:15]: print("   ",s["title"])
            except Exception as e: print(q,"fail")
asyncio.run(main())
