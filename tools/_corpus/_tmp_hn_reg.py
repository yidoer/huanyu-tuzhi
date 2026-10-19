"""_tmp_hn_reg.py — 补抓《河南省境内的全国重点文物保护单位列表》维基原文。

只写缓存（tools/_corpus/_corpus/wiki/），不碰 data/。
系统 python 访问维基被墙，必须用 crawl4ai 解释器：

  D:/crawl4ai/.venv/Scripts/python.exe -I _tmp_hn_reg.py

用法参考 _4p_crawl.py 的 fetch_raw：AsyncWebCrawler + CrawlerRunConfig
(page_timeout=30000)，取 markdown.raw_markdown（判空），失败重试 3 次。
"""
from __future__ import annotations

import asyncio
import pathlib
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"
TITLE = "河南省境内的全国重点文物保护单位列表"


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


async def fetch_raw(c, title: str, tries: int = 3) -> str:
    """抓取维基原文，markdown 可能为 None 要判空；失败重试，全败返回空串。"""
    last = ""
    for k in range(tries):
        try:
            r = await c.arun(url=raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            if r is not None and raw:
                return raw
            last = f"empty/None result (success={getattr(r, 'success', '?')})"
        except Exception as e:
            last = f"{type(e).__name__} {str(e)[:120]}"
        print(f"  [retry {k + 1}] {last}", flush=True)
        await asyncio.sleep(3)
    print(f"[FAILED] {title}: {last}")
    return ""


async def main() -> int:
    WIKI.mkdir(parents=True, exist_ok=True)
    dest = WIKI / f"{TITLE}.wiki"
    if dest.exists() and dest.stat().st_size > 2000:
        print(f"[SKIP] {dest} exists ({dest.stat().st_size} bytes)")
    else:
        async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
            raw = await fetch_raw(c, TITLE)
        if not raw:
            return 1
        dest.write_text(raw, encoding="utf-8")
        print(f"[OK] {dest.name} {len(raw)} chars")

    # 粗数表格分隔行（后续解析由 _tmp_hn_audit.py 精确做）
    s = dest.read_text(encoding="utf-8", errors="replace")
    print(f"lines: {len(s.splitlines())}, '|-' separators: "
          f"{sum(1 for ln in s.splitlines() if ln.startswith('|-'))}")
    print("--- head ---")
    print("\n".join(s.splitlines()[:25]))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
