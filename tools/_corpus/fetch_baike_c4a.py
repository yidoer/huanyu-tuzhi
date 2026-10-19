"""Fetch place articles from 快懂百科 (baike.com) via crawl4ai into _corpus/wiki2/.

Wikipedia is blocked from this network, so baike.com is the fallback corpus for the
Anhui places whose Wikipedia extract never landed. 快懂百科 is user-editable ⇒ **S2 at
best** — entries resting on it stay 草稿, never 已核实. Prefer the S1 registers
(anhui_nhi_by_county.json, anhui_ich_by_county.json) for facts they cover.

crawl4ai runs a real browser, so it survives the anti-bot / rate-limit pages that
urllib alone trips on.

Usage: python fetch_baike_c4a.py <adcode-prefix> [--limit N]
Run with the crawl4ai venv:  D:\crawl4ai\.venv\Scripts\python.exe fetch_baike_c4a.py 34
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "_corpus" / "wiki"   # cached Wikipedia plaintext
WIKI2 = HERE / "_corpus" / "wiki2"             # baike.com fallback, this script
PAGE = "https://www.baike.com/wiki/"

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig


async def fetch_one(crawler, name: str) -> str:
    url = PAGE + __import__("urllib.parse").quote(name)
    res = await crawler.arun(url=url, config=CrawlerRunConfig(
        wait_for_images=False, page_timeout=45000))
    if not res.success:
        # try the search fallback
        return ""
    md = getattr(res, "markdown", None)
    if md is None:
        return ""
    text = md.fit_markdown if hasattr(md, "fit_markdown") and md.fit_markdown else md.raw_markdown
    text = text or ""
    # a wrong title lands on a generic page; the article carries the name itself
    if name in text[:4000] and len(text) > 800:
        return text
    return ""


async def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "34"
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    WIKI2.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        nm = o["name"]
        if (WIKI2 / f"{nm}.md").exists():
            continue
        if (WIKI / f"{nm}.txt").exists():
            continue
        names.append(nm)
    if limit:
        names = names[:limit]
    print(f"待抓 {len(names)} 个条目", flush=True)
    ok = miss = 0
    bcfg = BrowserConfig(headless=True, browser_type="chromium")
    async with AsyncWebCrawler(config=bcfg) as crawler:
        for i, nm in enumerate(names, 1):
            body = await fetch_one(crawler, nm)
            if body:
                (WIKI2 / f"{nm}.md").write_text(body, encoding="utf-8")
                ok += 1
                print(f"[{i}/{len(names)}] ok   {nm} {len(body)}", flush=True)
            else:
                miss += 1
                print(f"[{i}/{len(names)}] MISS {nm}", flush=True)
            await asyncio.sleep(0.6)
    print(f"\n完成：{ok} 个抓到，{miss} 个失败", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
