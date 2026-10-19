"""fetch_nhi_lists.py — 抓取「XX境内的全国重点文物保护单位列表」原始 wikitext。

9 个已建省的这类文章已在 _corpus/wiki/ 里；25 个空壳省还没有，而 build_index_nhi_cn
的整个名录层都依赖它们。所以先补语料，再建索引。

必须用 crawl4ai 的真浏览器：普通 urllib/WebFetch 对 zh.wikipedia.org 会 SSL EOF
（_fetch_jiangsu_lists.py 的注释里记着这个坑）。crawl4ai 的输出外面可能包一层
``` 围栏，要去掉——否则解析表格时 "{|" 找不到。

用法：
    D:\\crawl4ai\\.venv\\Scripts\\python.exe fetch_nhi_lists.py 36 43 51
    D:\\crawl4ai\\.venv\\Scripts\\python.exe fetch_nhi_lists.py --mine
"""
from __future__ import annotations

import asyncio
import pathlib
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"

# 省级全称：条目标题与文件名的基准。
PROV_NAMES = {
    "11": "北京市", "12": "天津市", "13": "河北省", "15": "内蒙古自治区",
    "21": "辽宁省", "22": "吉林省", "23": "黑龙江省", "31": "上海市",
    "36": "江西省", "43": "湖南省", "45": "广西壮族自治区", "46": "海南省",
    "50": "重庆市", "51": "四川省", "52": "贵州省", "53": "云南省",
    "54": "西藏自治区", "61": "陕西省", "62": "甘肃省", "63": "青海省",
    "64": "宁夏回族自治区", "65": "新疆维吾尔自治区", "71": "台湾省",
    "81": "香港特别行政区", "82": "澳门特别行政区",
}

# 直辖市与特别行政区的文保名录文章命名不同（无「境内的」说法），
# 逐个尝试候选题名，不猜中就是没有，如实报告。
EXTRA_TITLES = {
    "11": ["北京市全国重点文物保护单位列表", "北京市境内的全国重点文物保护单位列表"],
    "12": ["天津市全国重点文物保护单位列表", "天津市境内的全国重点文物保护单位列表"],
    "31": ["上海市全国重点文物保护单位列表", "上海市境内的全国重点文物保护单位列表"],
    "50": ["重庆市全国重点文物保护单位列表", "重庆市境内的全国重点文物保护单位列表"],
    "81": ["香港全国重点文物保护单位列表"],
    "82": ["澳门全国重点文物保护单位列表"],
    "71": ["台湾省全国重点文物保护单位列表"],
}


def strip_fence(s: str) -> str:
    """crawl4ai 有时把 raw wikitext 包在 ``` 围栏里，去掉。"""
    t = s.strip()
    if t.startswith("```"):
        lines = t.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        t = "\n".join(lines)
    return t


async def fetch(crawler: AsyncWebCrawler, title: str) -> str:
    url = ("https://zh.wikipedia.org/w/index.php?action=raw&title="
           + urllib.parse.quote(title))
    r = await crawler.arun(url=url, config=CrawlerRunConfig(page_timeout=30000))
    if not r.success:
        return ""
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    raw = strip_fence(raw)
    if raw and "does not exist" not in raw[:200] and len(raw) > 200 \
            and ("{{" in raw or "[[" in raw or "{|" in raw):
        return raw
    return ""


async def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    todo = list(PROV_NAMES) if "--mine" in sys.argv else args
    if not todo:
        raise SystemExit(__doc__)

    WIKI.mkdir(parents=True, exist_ok=True)
    ok = miss = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as crawler:
        for p in todo:
            prov = PROV_NAMES.get(p)
            if not prov:
                print(f"[SKIP] {p}: 非本 lane 的省")
                continue
            titles = EXTRA_TITLES.get(p) or [f"{prov}境内的全国重点文物保护单位列表"]
            got = False
            for t in titles:
                out = WIKI / f"{t.replace(' ', '_')}.wiki"
                if out.exists() and out.stat().st_size > 1000:
                    print(f"[HAVE] {t}", flush=True)
                    got = True
                    break
                body = await fetch(crawler, t)
                if body:
                    out.write_text(body, encoding="utf-8")
                    print(f"[OK]   {t} {len(body)}", flush=True)
                    got = True
                    break
                print(f"[MISS] {t}", flush=True)
                await asyncio.sleep(0.4)
            if got:
                ok += 1
            else:
                miss += 1
            await asyncio.sleep(0.4)
    print(f"\n完成 {ok} 个省有列表，{miss} 个省没有")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
