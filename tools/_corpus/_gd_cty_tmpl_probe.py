"""探测：缺失 climate 的县级条目是否存在 Template:<县名>气候数据。"""
from __future__ import annotations
import asyncio, json, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
OUT = HERE / "_corpus" / "climate_44"
OUT.mkdir(parents=True, exist_ok=True)
MISS = "440103 440104 440105 440106 440111 440112 440113 440114 440115 440117 440118 440203 440204 440222 440229 440232 440303 440304 440305 440307 440308 440309 440310 440311 440402 440403 440404 440507 440511 440703 440704 440802 440804 440811 440902 440904 441203 441204 441223 441224 441302 441303 441322 441324 441403 441423 441424 441426 441502 441581 441621 441622 441623 441624 441702 441704 441721 441802 441803 441825 441826 445102 445103 445202 445203 445222 445302 445303 445321 445322 445381".split()

def raw_api(t):
    return "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(t)

async def main():
    hit = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad in MISS:
            o = json.loads((PLACES/f"{ad}.json").read_text(encoding="utf-8"))
            nm = o["name"]
            for cand in (f"{nm}气候数据", f"{nm.replace('区','')}气候数据"):
                try:
                    r = await c.arun(url=raw_api(f"Template:{cand}"),
                                     config=CrawlerRunConfig(page_timeout=25000))
                except Exception:
                    continue
                md = (r.markdown.raw_markdown or "") if r.success else ""
                if "Weather box" in md:
                    (OUT/f"{cand}.txt").write_text(md, encoding="utf-8")
                    hit[ad] = cand
                    print(f"  HIT {ad} {nm} -> {cand} ({len(md)}B)")
                    break
                await asyncio.sleep(0.15)
    print(json.dumps(hit, ensure_ascii=False))
    return 0

raise SystemExit(asyncio.run(main()))
