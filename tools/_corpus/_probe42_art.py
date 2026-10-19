"""_probe42_art.py — 直抓 42 缺气候条目的**当前**维基条目 raw，找气候内容。

语料可能过期：模板探测已排除 `Template:<地名>气候数据`（0 命中），
这里再查条目正文本身是否已有 {{Weather box}} 或「气候」小节。
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"


def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s


async def main() -> int:
    gap = []
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if not o.get("climate"):
            gap.append((f.stem, o["name"]))

    found: dict[str, dict] = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i, (ad, name) in enumerate(gap, 1):
            u = ("https://zh.wikipedia.org/w/index.php?action=raw&title="
                 + urllib.parse.quote(name))
            try:
                r = await c.arun(url=u, config=CrawlerRunConfig(page_timeout=30000))
                raw = unfence(r.markdown.raw_markdown or "") if r.success else ""
            except Exception as e:
                print(f"  {ad} ERR {e}")
                continue
            wb = ("Weather box" in raw) or ("weather box" in raw.lower())
            has_cl = ("气候" in raw) or ("氣候" in raw)
            tmpl = re.findall(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}", raw)
            if wb or has_cl or tmpl:
                snips = []
                for m in list(re.finditer(r"气候|氣候", raw))[:2]:
                    a = max(0, m.start() - 60)
                    snips.append(raw[a:m.end() + 140].replace("\n", " "))
                found[ad] = {"name": name, "bytes": len(raw), "wb": wb,
                             "tmpl": tmpl, "snips": snips}
                print(f"  ✓ {ad} {name} {len(raw)}B wb={wb} tmpl={tmpl}")
            await asyncio.sleep(0.2)
            if i % 20 == 0:
                print(f"  ...{i}/{len(gap)} 有气候线索 {len(found)}")

    print(f"\n{len(found)}/{len(gap)} 条当前条目含气候线索")
    (HERE / "_probe42_art.json").write_text(
        json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
