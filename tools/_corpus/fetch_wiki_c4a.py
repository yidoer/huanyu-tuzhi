"""Fetch Anhui place articles with crawl4ai's real browser (Wikipedia is reachable
again, but only through a browser — urllib gets SSL EOF). Wikipedia raw wikitext is
the preferred corpus (clean, matches build_index_anhui.py's parser, small); 快懂百科
(baike.com) is the fallback for titles Wikipedia lacks.

Outputs:
    _corpus/_corpus/wiki/<name>.txt     Wikipedia raw wikitext (preferred)
    _corpus/wiki2/<name>.md             baike.com markdown (fallback only)

Usage:
    D:\crawl4ai\.venv\Scripts\python.exe fetch_wiki_c4a.py 34 [--limit N]
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import sys
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
# This script lives in tools/_corpus/, so the real corpus dir is two levels down.
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki"   # Wikipedia raw wikitext cache
WIKI2 = ROOT / "tools" / "_corpus" / "wiki2"             # baike.com fallback
BAIKE = "https://www.baike.com/wiki/"

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

UA = "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"


async def fetch_wikitext(crawler, name: str) -> str:
    url = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(name)
    r = await crawler.arun(url=url, config=CrawlerRunConfig(
        page_timeout=30000, exclude_external_links=True))
    if not r.success:
        return ""
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if raw and "does not exist" not in raw[:200] and len(raw) > 200 and "{{" in raw:
        return raw
    return ""


async def fetch_baike(crawler, name: str) -> str:
    url = BAIKE + urllib.parse.quote(name)
    r = await crawler.arun(url=url, config=CrawlerRunConfig(
        wait_for_images=False, page_timeout=45000))
    if not r.success:
        return ""
    md = getattr(r, "markdown", None)
    text = (md.fit_markdown if md and md.fit_markdown else (md.raw_markdown if md else "")) or ""
    return text if name in text[:4000] and len(text) > 800 else ""


async def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "34"
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    # --cities 3701,3702: only fetch entries whose adcode starts with one of
    # these four-digit city prefixes, so several fetchers can run in parallel.
    cities: tuple[str, ...] = ()
    if "--cities" in sys.argv:
        cities = tuple(sys.argv[sys.argv.index("--cities") + 1].split(","))
    WIKI.mkdir(parents=True, exist_ok=True)
    WIKI2.mkdir(parents=True, exist_ok=True)
    names: list[str] = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        nm = o["name"]
        if cities and not any(str(o["adcode"]).startswith(c) for c in cities):
            continue
        if (WIKI / f"{nm}.txt").exists() or (WIKI2 / f"{nm}.md").exists():
            continue
        names.append(nm)
    if limit:
        names = names[:limit]
    print(f"待抓 {len(names)} 个条目", flush=True)
    ok = miss = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        for i, nm in enumerate(names, 1):
            body = await fetch_wikitext(crawler, nm)
            if body:
                (WIKI / f"{nm}.txt").write_text(body, encoding="utf-8")
                ok += 1
                print(f"[{i}/{len(names)}] wiki  {nm} {len(body)}", flush=True)
            else:
                bk = await fetch_baike(crawler, nm)
                if bk:
                    (WIKI2 / f"{nm}.md").write_text(bk, encoding="utf-8")
                    ok += 1
                    print(f"[{i}/{len(names)}] baike {nm} {len(bk)}", flush=True)
                else:
                    miss += 1
                    print(f"[{i}/{len(names)}] MISS {nm}", flush=True)
            await asyncio.sleep(0.6)
    print(f"\n完成：{ok} 个抓到，{miss} 个失败", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
