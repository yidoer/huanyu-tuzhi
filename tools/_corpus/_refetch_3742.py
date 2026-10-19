# _refetch_3742.py — 补抓 37/42 两省仍是消歧义页的 7 篇语料
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_3742.py
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"

# adcode -> (正确条目名, 缓存文件名)；消歧义页里逐条核对出来的，拿不准的不写
JOBS = {
    "370103": ("市中区 (济南市)", "370103_市中区.txt"),
    "370402": ("市中区 (枣庄市)", "370402_市中区.txt"),
    "370902": ("泰山区 (泰安市)", "370902_泰山区.txt"),
    "371312": ("河东区 (临沂市)", "371312_河东区.txt"),
    "420107": ("青山区 (武汉市)", "420107_青山区.txt"),
    "420303": ("张湾区", "420303_张湾区.txt"),
    "422802": ("利川市 (湖北省)", "422802_利川市.txt"),
}


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


async def main() -> int:
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, (title, fname) in JOBS.items():
            r = await c.arun(url=raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            if not r.success or len(raw) <= 300 or "{{" not in raw:
                print(f"{ad} MISS {title} len={len(raw)}")
                continue
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
            (OUT / fname).write_text(raw + "\n", encoding="utf-8")
            print(f"{ad} OK {title} {len(raw)} bytes")
            ok += 1
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(JOBS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
