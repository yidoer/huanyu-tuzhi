# -*- coding: utf-8 -*-
"""抓福建遗漏的气候数据模板（仅漳州市气候数据），输出到 _corpus/climate_35/。
用法：D:/crawl4ai/.venv/Scripts/python.exe -I _clim_fetch_tpl_35.py
"""
from __future__ import annotations
import asyncio, pathlib, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "climate_35"
TITLES = ["Template:漳州市气候数据"]


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


async def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for t in TITLES:
            r = await c.arun(url=raw_api(t), config=CrawlerRunConfig(page_timeout=40000))
            raw = ""
            md = getattr(r, "markdown", None)
            if md:
                raw = md.raw_markdown or ""
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                s = s[s.index("\n") + 1:s.rindex("```")]
            name = t.split(":", 1)[1]
            if not r.success or "Weather box" not in s:
                print(f"MISS {t} success={r.success} len={len(s)} head={s[:120]!r}")
                continue
            (OUT / f"{name}.txt").write_text(s + "\n", encoding="utf-8")
            print(f"OK {t} {len(s)} bytes")
            ok += 1
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(TITLES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
