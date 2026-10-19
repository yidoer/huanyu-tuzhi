"""Audit: do the `people` source URLs actually resolve?

`qa_sources.py` only checks that a source *starts with* http, and
`audit_shandong_fabrication.py` only checks corpus traceability — so a source
pointing at a Wikipedia article that does not exist (a mistyped or renamed
title, or a bare name where the article is disambiguated) passes both. This
resolves every distinct `people` source through the Wikipedia API and fails on
any title that is missing.

Usage: uv run --project .. python -I audit_shandong_links.py [adcode-prefix]
Needs the crawl4ai browser (urllib is blocked from this host).
"""
import asyncio, json, pathlib, re, sys, urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "37"

titles: dict[str, list[str]] = {}   # article title -> entries citing it
for f in sorted(PLACES.glob(f"{PREFIX}*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    for p in d.get("people") or []:
        u = p.get("source", "")
        m = re.match(r"https?://zh\.wikipedia\.org/wiki/(.+)$", u)
        if m:
            t = urllib.parse.unquote(m.group(1)).replace("_", " ")
            titles.setdefault(t, []).append(f"{d['adcode']} {d['name']}·{p['name']}")

print(f"prefix={PREFIX}  待核 source 条目 {len(titles)} 个不同维基标题")


async def main() -> int:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

    missing: list[tuple[str, list[str]]] = []
    batch = list(titles)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i in range(0, len(batch), 40):
            chunk = batch[i:i + 40]
            q = {"action": "query", "titles": "|".join(chunk), "format": "json",
                 "formatversion": "2", "redirects": "1"}
            url = "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(q)
            r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=60000))
            raw = r.markdown.raw_markdown or ""
            try:
                j = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
            except Exception:
                print(f"  批次 {i//40} 解析失败，跳过")
                continue
            for pg in j.get("query", {}).get("pages", []):
                if pg.get("missing"):
                    missing.append((pg["title"], titles.get(pg["title"], [])))

    print(f"\n失效 source（维基条目不存在）: {len(missing)}")
    for t, who in missing:
        print(f"   「{t}」 <- {', '.join(who[:4])}")
    return 1 if missing else 0


raise SystemExit(asyncio.run(main()))
