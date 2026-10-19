# _refetch_stubs.py — 补抓仍是消歧义页/缺失的 7 篇语料（33/35/44 三省）
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_stubs.py
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"

# adcode -> (正确条目名, 缓存文件名)；拿不准条目名的绝不写进这里
JOBS = {
    "330205": ("江北区 (宁波市)", "330205_江北区.txt"),
    "330211": ("镇海区 (宁波市)", "330211_镇海区.txt"),
    "330903": ("普陀区 (舟山市)", "330903_普陀区.txt"),
    "350803": ("永定区 (龙岩市)", "350803_永定区.txt"),
    "440111": ("白云区 (广州市)", "440111_白云区.txt"),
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
            # 去围栏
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
