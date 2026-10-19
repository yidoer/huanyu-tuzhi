import asyncio, json, urllib.parse, pathlib
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
cats=json.loads(pathlib.Path("_cat_list.json").read_text(encoding="utf-8"))
def api(cat,cont=None):
    p={"action":"query","list":"categorymembers","cmtitle":f"Category:{cat}","cmlimit":"500",
       "format":"json","cmtype":"page","cmnamespace":"0"}
    if cont: p["cmcontinue"]=cont
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def parse(t):
    try: return json.loads(t[t.index("{"):t.rindex("}")+1])
    except Exception: return None
async def main():
    out={}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for nm,(cat,ad) in cats.items():
            mem=[]; cont=None
            for _ in range(6):
                r=await c.arun(url=api(cat,cont),config=CrawlerRunConfig(page_timeout=45000))
                j=parse(r.markdown.raw_markdown or "")
                if not j: break
                mem+= [m["title"] for m in j.get("query",{}).get("categorymembers",[])]
                cont=j.get("continue",{}).get("cmcontinue")
                if not cont: break
            out[nm]={"adcode":ad,"cat":cat,"members":mem}
            print(f"{ad} {nm:8} {cat:12} {len(mem):3}")
    pathlib.Path("_cat_members.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
    print("合计",sum(len(v['members']) for v in out.values()))
asyncio.run(main())
