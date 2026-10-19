import asyncio, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
WIKI = pathlib.Path("_corpus/wiki")
CITIES = ["济南市","青岛市","淄博市","枣庄市","东营市","烟台市","潍坊市","济宁市",
          "泰安市","威海市","日照市","临沂市","德州市","聊城市","滨州市","菏泽市"]
async def main():
    ok=0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ct in CITIES:
            t = f"{ct}境内的山东省文物保护单位"
            url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote("Template:"+t)
            try:
                r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=30000, exclude_external_links=True))
                raw = (r.markdown.raw_markdown or "") if getattr(r,"markdown",None) else ""
            except Exception as e:
                print(f"[ERR] {t} {type(e).__name__}"); continue
            if r.success and len(raw)>200 and "does not exist" not in raw[:200] and "Not Found" not in raw[:60]:
                (WIKI/f"Template_{t}.wiki").write_text(raw, encoding="utf-8")
                print(f"[OK] {ct} {len(raw)}"); ok+=1
            else:
                print(f"[FAIL] {ct} len={len(raw)}")
    print(f"完成 {ok}/{len(CITIES)}")
asyncio.run(main())
