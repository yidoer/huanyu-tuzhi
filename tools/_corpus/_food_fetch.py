import asyncio, json, urllib.parse, pathlib
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
def cat(c,lim=100):
    p={"action":"query","list":"categorymembers","cmtitle":f"Category:{c}","cmlimit":str(lim),
       "format":"json","cmtype":"page","cmnamespace":"0"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def ex(titles):
    p={"action":"query","prop":"extracts","exintro":"1","explaintext":"1","titles":"|".join(titles),
       "format":"json","formatversion":"2","redirects":"1"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def parse(t):
    try: return json.loads(t[t.index("{"):t.rindex("}")+1])
    except Exception: return None
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        titles=[]
        for name in ["山东小吃","鲁菜","山东饮食"]:
            r=await c.arun(url=cat(name),config=CrawlerRunConfig(page_timeout=40000))
            j=parse(r.markdown.raw_markdown or "")
            titles+=[m["title"] for m in j.get("query",{}).get("categorymembers",[])]
        titles=sorted(set(titles)); print("菜名",len(titles))
        out={}
        for i in range(0,len(titles),15):
            b=titles[i:i+15]
            r=await c.arun(url=ex(b),config=CrawlerRunConfig(page_timeout=60000))
            j=parse(r.markdown.raw_markdown or "")
            if not j: continue
            for pg in j.get("query",{}).get("pages",[]):
                if pg.get("missing"): continue
                out[pg["title"]]=(pg.get("extract") or "").strip().replace("\n"," ")[:300]
        pathlib.Path("_food_articles.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
        print("抓到",len(out),"道菜")
asyncio.run(main())
