"""补抓 _cat_list2.json 里 22 个尚未处理的 Category:XX人 及其成员条目。"""
import asyncio, json, urllib.parse, pathlib
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
NEW=json.loads(pathlib.Path("_cat_list2.json").read_text(encoding="utf-8"))
CM=json.loads(pathlib.Path("_cat_members.json").read_text(encoding="utf-8"))
P=json.loads(pathlib.Path("_cat_people.json").read_text(encoding="utf-8"))
def api(cat,cont=None):
    p={"action":"query","list":"categorymembers","cmtitle":f"Category:{cat}","cmlimit":"500",
       "format":"json","cmtype":"page","cmnamespace":"0"}
    if cont: p["cmcontinue"]=cont
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def exapi(batch):
    p={"action":"query","prop":"extracts|categories","exintro":"1","explaintext":"1","cllimit":"max",
       "titles":"|".join(batch),"format":"json","formatversion":"2","redirects":"1"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def parse(t):
    try: return json.loads(t[t.index("{"):t.rindex("}")+1])
    except Exception: return None
async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        names=[]
        for nm,(cat,ad) in NEW.items():
            mem=[]; cont=None
            for _ in range(6):
                r=await c.arun(url=api(cat,cont),config=CrawlerRunConfig(page_timeout=45000))
                j=parse(r.markdown.raw_markdown or "")
                if not j: break
                mem+=[m["title"] for m in j.get("query",{}).get("categorymembers",[])]
                cont=j.get("continue",{}).get("cmcontinue")
                if not cont: break
            CM[nm]={"adcode":ad,"cat":cat,"members":mem}
            names+=[m for m in mem if not m.startswith(("Category:","Template:","Wikipedia:")) and "列表" not in m]
            print(f"  {ad} {nm:8} {cat:10} {len(mem)}")
        todo=[n for n in dict.fromkeys(names) if n not in P]
        print("待抓人物条目",len(todo))
        for i in range(0,len(todo),20):
            r=await c.arun(url=exapi(todo[i:i+20]),config=CrawlerRunConfig(page_timeout=60000))
            j=parse(r.markdown.raw_markdown or "")
            if not j: continue
            for pg in j.get("query",{}).get("pages",[]):
                if pg.get("missing"): continue
                cats=[x["title"] for x in pg.get("categories",[]) if x["title"].startswith("Category:")]
                P[pg["title"]]={"extract":(pg.get("extract") or "").strip().replace("\n"," ")[:400],"cats":cats}
        pathlib.Path("_cat_members.json").write_text(json.dumps(CM,ensure_ascii=False,indent=1),encoding="utf-8")
        pathlib.Path("_cat_people.json").write_text(json.dumps(P,ensure_ascii=False,indent=1),encoding="utf-8")
        print("完成：分类",len(CM),"人物条目",len(P))
asyncio.run(main())
