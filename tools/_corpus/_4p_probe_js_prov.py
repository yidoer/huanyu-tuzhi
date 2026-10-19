"""_4p_probe_js_prov.py — 探明江苏省级文物保护单位在维基的可解析列表页。

用搜索 API（intitle:）一次拿到所有标题含「江苏省文物保护单位」的页面，
避免逐个猜批次名。输出候选标题清单，供后续抓取。

用法：D:/crawl4ai/.venv/Scripts/python.exe -I _4p_probe_js_prov.py
"""
import asyncio, json, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig


def parse(t):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


async def main():
    hits = []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for cont in ("", None):
            p = {"action": "query", "list": "search", "srsearch": "intitle:江苏省文物保护单位",
                 "srlimit": "50", "srnamespace": "0", "format": "json", "formatversion": "2"}
            if cont:
                p["sroffset"] = str(cont)
            url = "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)
            for k in range(3):
                try:
                    r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=45000))
                    if r is not None and r.markdown is not None:
                        break
                except Exception as e:
                    print("retry", k, type(e).__name__)
                await asyncio.sleep(3)
                r = None
            j = parse((r.markdown.raw_markdown or "") if r is not None and r.markdown else "")
            if not j:
                print("搜索失败")
                return
            for s in j.get("query", {}).get("search", []):
                hits.append((s["title"], s.get("wordcount", 0)))
            info = j.get("continue", {}).get("sroffset")
            if not info:
                break
            cont = info
    for t, w in sorted(hits, key=lambda x: -x[1]):
        print(f"{w:6}  {t}")
    print("共", len(hits))


asyncio.run(main())
