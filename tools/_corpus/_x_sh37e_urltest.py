# -*- coding: utf-8 -*-
"""_x_sh37e_urltest.py — confirm every people URL added by the patch resolves
to a real article (not a 404 / redirect stub)."""
import asyncio
import json
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _x_sh37e_patch as patch  # noqa: E402

TITLES = []
for ad, rows in patch.PEOPLE.items():
    for r in rows:
        TITLES.append((ad, r["name"], r["source"]))

BAD = ("Not Found", "does not exist", "# Error")


async def fetch(c, title):
    u = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(title)
    r = await c.arun(url=u, config=CrawlerRunConfig(page_timeout=30000))
    return (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""


def classify(t):
    if any(b in t[:1500] for b in BAD):
        return "MISS"
    if len(t) < 200:
        return "MISS"
    if "可以指" in t[:1500] or "{{disambig" in t.lower():
        return "DISAMBIG"
    return "OK"


async def main():
    bad = []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, name, url in TITLES:
            title = url.rsplit("/", 1)[-1]
            try:
                t = await fetch(c, title)
                m = re.search(r"#(?:REDIRECT|重定向)\s*\[\[([^\]|]+)", t)
                if m:
                    t = await fetch(c, m.group(1).strip())
                v = classify(t)
            except Exception as e:
                v = "ERR:" + str(e)[:40]
            print(f"{ad} {name:12} {v:10} {len(t)}")
            if not v.startswith("OK"):
                bad.append((ad, name, url, v))
    print("\nBAD:", len(bad))
    for b in bad:
        print("   ", b)
    pathlib.Path("_x_urltest_out.json").write_text(
        json.dumps(bad, ensure_ascii=False, indent=1), encoding="utf-8")


asyncio.run(main())
