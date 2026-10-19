# _refetch_14.py — 补抓山西 15 条完全缺语料的条目 + 安徽 340711 郊区
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_14.py
from __future__ import annotations

import asyncio
import pathlib
import re
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"

# adcode -> (条目名, 缓存文件名)；阳泉三区与铜陵郊区是重名区，须带市名消歧义
JOBS = {
    "140223": ("广灵县", "140223_广灵县.txt"),
    "140302": ("城区 (阳泉市)", "140302_城区.txt"),
    "140303": ("矿区 (阳泉市)", "140303_矿区.txt"),
    "140311": ("郊区 (阳泉市)", "140311_郊区.txt"),
    "140581": ("高平市", "140581_高平市.txt"),
    "140600": ("朔州市", "140600_朔州市.txt"),
    "140602": ("朔城区", "140602_朔城区.txt"),
    "140827": ("垣曲县", "140827_垣曲县.txt"),
    "140829": ("平陆县", "140829_平陆县.txt"),
    "140928": ("五寨县", "140928_五寨县.txt"),
    "141021": ("曲沃县", "141021_曲沃县.txt"),
    "141022": ("翼城县", "141022_翼城县.txt"),
    "141029": ("乡宁县", "141029_乡宁县.txt"),
    "141030": ("大宁县", "141030_大宁县.txt"),
    "141032": ("永和县", "141032_永和县.txt"),
    "340711": ("郊区 (铜陵市)", "340711_郊区.txt"),
}

# 消歧义页特征：以「可以指」「可以指：」开头且正文很短
DISAMBIG = re.compile(r"^'''[^']+'''\s*(可以指|可以指：|可能指|是以下|可以指代)")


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
            # 消歧义页要挡掉，否则又会污染语料
            if DISAMBIG.match(raw.strip()) and len(raw) < 1200:
                print(f"{ad} DISAMBIG {title} len={len(raw)} — 跳过")
                continue
            (OUT / fname).write_text(raw + "\n", encoding="utf-8")
            print(f"{ad} OK {title} {len(raw)} bytes")
            ok += 1
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(JOBS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
