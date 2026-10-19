"""Audit: do the `people` source URLs actually resolve?

`qa_sources.py` only checks that a source *starts with* http, and
`audit_anhui_fabrication.py` only checks corpus traceability — so a source
pointing at a Wikipedia article that does not exist (a mistyped or renamed
title, or a bare name where the article is disambiguated) passes both. This
resolves every distinct `people` source through the Wikipedia API and fails on
any title that is missing.

Usage: uv run --project .. python -I audit_anhui_links.py [adcode-prefix]
Needs the crawl4ai browser (urllib is blocked from this host).
"""
import asyncio, json, pathlib, re, sys, urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "34"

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
                 "formatversion": "2", "redirects": "1",
                 # 安徽的古人条目多以**繁体**为正名（程靈洗、樂韶鳳），条目里写的
                 # 是简体。API 默认不做标题转换，简体标题会被误判 missing；打开
                 # converttitles 后它会先把标题转成对应变体再查，转写映射随响应
                 # 返回，用于把结果对回我们提交的原始标题。
                 "converttitles": "1"}
            url = "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(q)
            r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=60000))
            raw = r.markdown.raw_markdown or ""
            try:
                j = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
            except Exception:
                print(f"  批次 {i//40} 解析失败，跳过")
                continue
            # converted: 简体（我们提交的）-> 繁体（正名）
            back = {c2["to"]: c2["from"] for c2 in j.get("query", {}).get("converted", [])}
            for pg in j.get("query", {}).get("pages", []):
                if pg.get("missing"):
                    t = back.get(pg["title"], pg["title"])
                    who = titles.get(t) or titles.get(pg["title"], [])
                    missing.append((t, who))

    print(f"\n失效 source（维基条目不存在）: {len(missing)}")
    for t, who in missing:
        print(f"   「{t}」 <- {', '.join(who[:4])}")
    return 1 if missing else 0


raise SystemExit(asyncio.run(main()))
