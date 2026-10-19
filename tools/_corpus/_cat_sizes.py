import asyncio, json, urllib.parse, pathlib, re
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
from zhconv import convert
WIKI=pathlib.Path("_corpus/wiki"); WIKI2=pathlib.Path("wiki2")
cats={}
for f in sorted(pathlib.Path("../data/places").glob("37*.json")):
    d=json.loads(f.read_text(encoding="utf-8")); nm=d["name"]
    if d.get("people"): continue
    for p in (WIKI/f"{nm}.txt", WIKI2/f"{nm}.md"):
        if p.exists():
            t=convert(p.read_text(encoding="utf-8"),"zh-hans")
            m=re.findall(r"\[\[:\s*Category:\s*([^\]|]+)",t)+re.findall(r"Category see also\s*\|\s*([^}\|]+)",t)
            if m: cats[nm]=m[0].strip(); break
def api(cat):
    p={"action":"query","list":"categorymembers","cmtitle":f"Category:{cat}","cmlimit":"500",
       "format":"json","cmtype":"page","cmnamespace":"0"}
    return "https://zh.wikipedia.org/w/api.php?"+urllib.parse.urlencode(p)
async def main():
    out={}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for nm,cat in cats.items():
            try:
                r=await c.arun(url=api(cat),config=CrawlerRunConfig(page_timeout=40000))
                t=r.markdown.raw_markdown or ""
                j=json.loads(t[t.index("{"):t.rindex("}")+1])
                mem=[m["title"] for m in j["query"]["categorymembers"]]
                out[nm]={"cat":cat,"members":mem}
                print(f"{nm:8} {cat:12} {len(mem):3} 人  {mem[:4]}")
            except Exception as e:
                print(f"{nm:8} {cat:12} FAIL {e}")
    pathlib.Path("_cat_members.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
    print("\n合计分类成员",sum(len(v["members"]) for v in out.values()))
asyncio.run(main())
