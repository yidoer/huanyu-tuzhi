"""_14_fetch_all.py — 抓取山西 129 个条目的中文维基 raw wikitext 语料。

条目名 = data/places/14*.json 的 name；维基标题可能与 name 不同（消歧义），
用 TITLES 覆盖（与 build_shanxi_city.py 一致）。抓不到的逐条报告，不猜。

用法：D:/crawl4ai/.venv/Scripts/python.exe -I _14_fetch_all.py [--only-missing]
"""
from __future__ import annotations
import asyncio, glob, json, pathlib, sys, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
OUT = HERE / "_corpus" / "wiki_cn"

TITLES = {
    "140302": "城区_(阳泉市)", "140303": "矿区_(阳泉市)", "140311": "郊区_(阳泉市)",
    "140502": "城区_(晋城市)", "140404": "上党区_(长治市)",
}

def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))

async def main() -> int:
    only_missing = "--only-missing" in sys.argv
    jobs = []
    for f in sorted(glob.glob(str(PLACES / "14*.json"))):
        o = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
        ad, name = o["adcode"], o["name"]
        if ad.endswith("0000"):
            continue
        fn = OUT / f"{ad}_{name}.txt"
        if only_missing and fn.exists() and fn.stat().st_size > 3000:
            continue
        jobs.append((ad, name, TITLES.get(ad, name), fn))
    print(f"待抓 {len(jobs)} 条")
    ok = miss = 0
    fails = []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, name, title, fn in jobs:
            try:
                r = await c.arun(url=raw_api(title),
                                 config=CrawlerRunConfig(page_timeout=30000))
                raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            except Exception as e:
                fails.append((ad, title, f"ERR {e}")); miss += 1; continue
            if not r.success or len(raw) <= 200 or "{{" not in raw:
                fails.append((ad, title, f"len={len(raw)}")); miss += 1
                await asyncio.sleep(0.4); continue
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
            fn.write_text(raw + "\n", encoding="utf-8")
            ok += 1
            if ok % 20 == 0:
                print(f"  {ok} done, last {ad} {name} {len(raw)}B")
            await asyncio.sleep(0.35)
    print(f"\n完成 {ok}, 失败 {miss}")
    for ad, t, why in fails:
        print(f"  MISS {ad} {t} ({why})")
    return 0

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
