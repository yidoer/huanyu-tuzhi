"""_probe42_live.py — 直抓维基条目当前 raw，看是否有语料没有的气候内容。

用法：python -I _probe42_live.py 江岸区 茅箭区 曾都区 ...
"""
from __future__ import annotations

import asyncio
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent


def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s


async def main() -> int:
    names = sys.argv[1:]
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for n in names:
            u = ("https://zh.wikipedia.org/w/index.php?action=raw&title="
                 + urllib.parse.quote(n))
            r = await c.arun(url=u, config=CrawlerRunConfig(page_timeout=30000))
            raw = unfence(r.markdown.raw_markdown or "") if r.success else ""
            print(f"=== {n} {len(raw)}B weatherbox={'Weather box' in raw} "
                  f"气候={'气候' in raw or '氣候' in raw} ===")
            for m in re.finditer(r"气候|氣候", raw):
                a = max(0, m.start() - 50)
                print("   ...", raw[a:m.end() + 120].replace("\n", " ")[:190])
            tm = re.findall(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}", raw)
            if tm:
                print("   TMPL:", tm)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
