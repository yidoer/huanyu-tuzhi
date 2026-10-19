"""为每个分类成员抓取其本人条目的首段与分类，用于提取籍贯/朝代/简介。"""
import asyncio, json, urllib.parse, pathlib
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
CM=json.loads(pathlib.Path("_cat_members.json").read_text(encoding="utf-8"))
allnames=[]
for v in CM.values():
    for m in v["members"]:
        if m not in allnames and not m.startswith(("Category:","Template:","Wikipedia:")) and "列表" not in m:
            allnames.append(m)
print("去重后待查人物条目",len(allnames))
def api(batch):
    p={"action":"query","prop":"extracts|categories","exintro":"1","explaintext":"1",
       "cllimit":"max","titles":"|".join(batch),"format":"json","formatversion":"2",
       "redirects":"1"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
def parse(t):
    try: return json.loads(t[t.index("{"):t.rindex("}")+1])
    except Exception: return None
async def main():
    out={}; batches=[allnames[i:i+20] for i in range(0,len(allnames),20)]
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i,b in enumerate(batches):
            r=await c.arun(url=api(b),config=CrawlerRunConfig(page_timeout=60000))
            j=parse(r.markdown.raw_markdown or "")
            if not j: print("batch",i,"fail"); continue
            for pg in j.get("query",{}).get("pages",[]):
                if pg.get("missing"): continue
                cats=[x["title"] for x in pg.get("categories",[]) if x["title"].startswith("Category:")]
                ex=(pg.get("extract") or "").strip().replace("\n"," ")
                out[pg["title"]]={"extract":ex[:400],"cats":cats}
            if i%5==0: print(f"  {i}/{len(batches)} 累计 {len(out)}")
    pathlib.Path("_cat_people.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
    print("抓到",len(out),"人")
asyncio.run(main())
