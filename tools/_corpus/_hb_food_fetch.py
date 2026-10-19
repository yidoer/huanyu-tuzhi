"""抓 Category:湖北小吃 / 鄂菜 的菜品条目及其首段，供 _hb_food_build.py 提案。

用法（crawl4ai 解释器）：
  D:/crawl4ai/.venv/Scripts/python.exe -I _hb_food_fetch.py
"""
import asyncio, json, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
CATS = ["湖北小吃", "鄂菜", "楚菜", "湖北饮食"]


def cat_api(cat, cont=None):
    p = {"action": "query", "list": "categorymembers", "cmtitle": f"Category:{cat}",
         "cmlimit": "500", "format": "json", "cmtype": "page", "cmnamespace": "0"}
    if cont:
        p["cmcontinue"] = cont
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def ex_api(batch):
    p = {"action": "query", "prop": "extracts", "exintro": "1", "explaintext": "1",
         "titles": "|".join(batch), "format": "json", "formatversion": "2", "redirects": "1"}
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def parse(t):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


async def main() -> None:
    out: dict[str, str] = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        names: list[str] = []
        for cat in CATS:
            mem, cont = [], None
            for _ in range(8):
                r = await c.arun(url=cat_api(cat, cont),
                                 config=CrawlerRunConfig(page_timeout=45000))
                j = parse(r.markdown.raw_markdown or "")
                if not j:
                    break
                mem += [m["title"] for m in j.get("query", {}).get("categorymembers", [])]
                cont = j.get("continue", {}).get("cmcontinue")
                if not cont:
                    break
            print(f"  Category:{cat:10} {len(mem):3}")
            names += [m for m in mem
                      if not m.startswith(("Category:", "Template:", "Wikipedia:", "Portal:"))
                      and "列表" not in m]
        names = list(dict.fromkeys(names))
        print("待抓菜品条目", len(names))
        for i in range(0, len(names), 20):
            r = await c.arun(url=ex_api(names[i:i + 20]),
                             config=CrawlerRunConfig(page_timeout=60000))
            j = parse(r.markdown.raw_markdown or "")
            if not j:
                continue
            for pg in j.get("query", {}).get("pages", []):
                if pg.get("missing"):
                    continue
                out[pg["title"]] = (pg.get("extract") or "").strip().replace("\n", " ")[:400]
    (HERE / "_hb_food_articles.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("完成：菜品条目", len(out))


asyncio.run(main())
