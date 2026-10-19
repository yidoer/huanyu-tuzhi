import asyncio,json,urllib.parse
from crawl4ai import AsyncWebCrawler,BrowserConfig,CrawlerRunConfig
T=["鄭道昭","叔孫通","顏含","王鼎鈞","馬本齋","馬本斋","張勤","張衍熙","張衍魯","伯樂","氾勝之","蔣少游",
   "樂正子春","樂正克","洪振海","鐵道游擊隊","铁道游击队"]
def ex(ts):
    p={"action":"query","prop":"extracts","exintro":"1","explaintext":"1","titles":"|".join(ts),
       "format":"json","formatversion":"2","redirects":"1"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        r=await c.arun(url=ex(T),config=CrawlerRunConfig(page_timeout=45000))
        t=r.markdown.raw_markdown or ""
        j=json.loads(t[t.index("{"):t.rindex("}")+1])
        for pg in j["query"]["pages"]:
            if pg.get("missing"): print(f"  ✗ {pg['title']}")
            else: print(f"  ✓ {pg['title']}: {(pg.get('extract') or '')[:70]}")
asyncio.run(main())
