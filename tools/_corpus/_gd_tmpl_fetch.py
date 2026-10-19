"""抓 44 省语料里引用的全部气候模板 raw，存到 _corpus/climate_44/。"""
from __future__ import annotations
import asyncio, pathlib, re, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"
OUT = HERE / "_corpus" / "climate_44"
OUT.mkdir(parents=True, exist_ok=True)
TMPL = re.compile(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}")

def raw_api(t):
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(t))

async def main():
    names = set()
    for f in sorted(WIKI.glob("44*.txt")):
        m = TMPL.search(f.read_text(encoding="utf-8"))
        if m:
            names.add(m.group(1).strip())
    print(f"模板 {len(names)}: {sorted(names)}")
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i, n in enumerate(sorted(names), 1):
            title = n if n.startswith("Template:") else f"Template:{n}"
            try:
                r = await c.arun(url=raw_api(title), config=CrawlerRunConfig(page_timeout=30000))
                raw = (r.markdown.raw_markdown or "") if r.success else ""
            except Exception as e:
                print(f"  {n} ERR {e}"); continue
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n")+1:s.rindex("```")]
            (OUT / f"{n}.txt").write_text(raw, encoding="utf-8")
            print(f"  {i}/{len(names)} {n} {len(raw)}B")
            await asyncio.sleep(0.4)
    return 0

raise SystemExit(asyncio.run(main()))
