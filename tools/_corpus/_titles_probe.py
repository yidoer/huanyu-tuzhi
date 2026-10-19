# _titles_probe.py — 为重名条目找出正确的维基条目名（消歧义括号形式）。
#
# 问题：重名条目（鼓楼区、城区、普陀区…）的裸名在维基是消歧义页，引擎按条目名
# 拼出的 source URL 因此指向消歧义页，属错误来源。正确条目名形如
# 「鼓楼区 (徐州市)」。
#
# 做法：从本地语料 Infobox 的 Belong/state 字段取父市，拼出候选标题，再用
# crawl4ai 逐个验证该标题确实存在且不是消歧义页。验证通过的才输出。
#
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _titles_probe.py <adcode>...
from __future__ import annotations

import asyncio
import glob
import os
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
CORPUS = HERE / "_corpus" / "wiki_cn"
WIKI = "https://zh.wikipedia.org/wiki/"


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def guess_city(text: str) -> list[str]:
    """从 Infobox 的 Belong / state 里取可能的父市名，返回候选（含省名）。"""
    out: list[str] = []
    for key in ("Belong", "belong", "state", "subdivision_name2",
                "subdivision_name1"):
        for m in re.finditer(rf"\|\s*{key}\s*=\s*([^\n|]+)", text):
            for link in re.findall(r"\[\[([^\]|]+)", m.group(1)):
                t = link.strip()
                if t.endswith(("市", "省", "区", "县", "自治州")) and t not in out:
                    out.append(t)
    return out


def candidates(ad: str) -> list[str]:
    g = glob.glob(str(CORPUS / f"{ad}_*.txt"))
    if not g:
        return []
    text = pathlib.Path(g[0]).read_text(encoding="utf-8")
    base = os.path.basename(g[0])[len(ad) + 1:-4]
    out: list[str] = []
    for c in guess_city(text):
        if c == base:
            continue
        for paren in (f"{base} ({c})", f"{base}（{c}）"):
            if paren not in out:
                out.append(paren)
    return out


async def main() -> int:
    ads = [a for a in sys.argv[1:] if a.isdigit()]
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad in ads:
            cands = candidates(ad)
            if not cands:
                print(f"  ? {ad} 无法从 Infobox 推定父市")
                continue
            hit = None
            for t in cands:
                r = await c.arun(url=raw_api(t),
                                 config=CrawlerRunConfig(page_timeout=30000))
                raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
                if not r.success or len(raw) < 300:
                    continue
                head = raw[:600]
                if "消歧义" in head or "可以指" in head or "可指" in head:
                    continue
                if "Infobox" not in raw:
                    continue
                hit = t
                break
                await asyncio.sleep(0.3)
            print(f'    "{ad}": "{hit}",' if hit
                  else f"  ? {ad} 候选均未通过: {cands}")
            await asyncio.sleep(0.4)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
