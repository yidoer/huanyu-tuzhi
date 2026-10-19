# -*- coding: utf-8 -*-
"""_x_sh37e_verify.py — check candidate people have zh.wikipedia articles.

Handles: Wikimedia "Not Found" error pages, simplified→traditional redirects
(#REDIRECT), and disambiguation pages.
"""
import asyncio, json, pathlib, re, urllib.parse, sys
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

NAMES = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
BAD = ("Not Found", "does not exist", "# Error")


def classify(text: str) -> str:
    head = text[:1500]
    if any(b in head for b in BAD):
        return "MISS"
    if len(text) < 200:
        return "MISS"
    if "可以指" in head or "{{disambig" in text.lower():
        return "DISAMBIG"
    return "OK"


async def fetch(c, title):
    u = "https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(title)
    r = await c.arun(url=u, config=CrawlerRunConfig(page_timeout=30000))
    return (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""


async def main():
    out = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for n in NAMES:
            try:
                t = await fetch(c, n)
                m = re.search(r"#(?:REDIRECT|重定向)\s*\[\[([^\]|]+)", t)
                if m:
                    tgt = m.group(1).strip()
                    t2 = await fetch(c, tgt)
                    v = classify(t2)
                    if v == "OK":
                        v = "OK(→%s)" % tgt
                    out[n] = {"v": v, "len": len(t2)}
                    print(f"{n:20} {v:22} {len(t2)}")
                    continue
                v = classify(t)
                out[n] = {"v": v, "len": len(t)}
                print(f"{n:20} {v:22} {len(t)}")
            except Exception as e:
                out[n] = {"v": "ERR", "len": 0, "err": str(e)[:60]}
                print(f"{n:20} ERR {str(e)[:60]}")
    pathlib.Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("OK:", sum(1 for v in out.values() if v["v"].startswith("OK")), "/", len(out))

asyncio.run(main())
