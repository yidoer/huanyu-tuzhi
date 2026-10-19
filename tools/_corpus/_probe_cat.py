import asyncio, json, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def api(cat, cont=None):
    p = {"action":"query","list":"categorymembers","cmtitle":f"Category:{cat}",
         "cmlimit":"500","format":"json","cmtype":"page"}
    if cont: p["cmcontinue"]=cont
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        r = await c.arun(url=api("济南人"), config=CrawlerRunConfig(page_timeout=40000))
        txt = (r.markdown.raw_markdown or "") if getattr(r,"markdown",None) else ""
        print("success", r.success, "len", len(txt))
        print(txt[:900])
asyncio.run(main())
