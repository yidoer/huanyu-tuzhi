import asyncio, pathlib, urllib.parse, sys
sys.path.insert(0, str(pathlib.Path(".").resolve()))
from _4p_crawl import fetch_raw
from crawl4ai import AsyncWebCrawler, BrowserConfig

WIKI = pathlib.Path("_corpus/wiki")
TITLES = ["第一批浙江省文物保护单位", "第二批浙江省文物保护单位",
          "浙江省文物保护单位 (第一批)", "浙江省文物保护单位 (第二批)"]

async def main():
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            dest = WIKI / f"{t}.wiki"
            if dest.exists() and dest.stat().st_size > 2000:
                print("[skip]", t); continue
            raw = await fetch_raw(c, t)
            if raw:
                dest.write_text(raw, encoding="utf-8")
                print("[OK]", t, len(raw))
            else:
                print("[MISS]", t)
asyncio.run(main())
