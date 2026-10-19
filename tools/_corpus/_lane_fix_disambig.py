"""_lane_fix_disambig.py — 把 25 省 lane 里仍是消歧义页的语料换成真正条目。

为什么不能直接用 _refetch_disambig.py：行政区划的消歧义页**不用 wikilink 列候选**，
而是用 `{{PRC admin/disambig|13/01/04/000/000|3=13/07/03/000/000}}` 这种数字编码
模板，raw wikitext 里一个 [[链接]] 都没有，于是按链接选候选的写法命中 0 条（实测）。

改用可验证的规则：中文维基对重名行政区划的条目名固定是「<名> (<上级名>)」，
上级取该条目的 parent（如 130104 桥西区的 parent 是 130100 石家庄市 →
`桥西区 (石家庄市)`）。**每一条都真的抓回来核对**：抓不到、或抓回来仍是消歧义页、
或正文短得不像条目，就不写、并报告——绝不瞎猜。

同时输出需要补进 build_province_city.py TITLES 的映射，否则条目的 sources 仍会
指向消歧义页。

用法：D:/crawl4ai/.venv/Scripts/python.exe -I _lane_fix_disambig.py [--apply]
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"

LANE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]
DIS = "可以指"


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def is_disambig(text: str) -> bool:
    return DIS in text[:300] and ("{{disambig" in text or "{{消歧义" in text)


def main_titles() -> list[tuple[str, str, str]]:
    """返回 [(adcode, 目标标题, 缓存文件名)]，只收仍是消歧义页的语料。"""
    names: dict[str, str] = {}
    for f in sorted(PLACES.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["adcode"]] = o["name"]
    jobs = []
    for p in LANE:
        for f in sorted(PLACES.glob(f"{p}*.json")):
            if len(f.stem) != 6 or not f.stem.isdigit():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            hits = list(OUT.glob(f"{f.stem}_*.txt"))
            if not hits:
                continue
            if not is_disambig(hits[0].read_text(encoding="utf-8", errors="ignore")):
                continue
            parent = names.get(o.get("parent", ""), "")
            if not parent:
                print(f"  ! {f.stem} {o['name']} 无 parent，跳过")
                continue
            jobs.append((f.stem, f"{o['name']} ({parent})", hits[0].name))
    return jobs


async def main() -> int:
    apply = "--apply" in sys.argv
    jobs = main_titles()
    print(f"仍是消歧义页且可构造标题的：{len(jobs)} 条")
    if not apply:
        for ad, t, fn in jobs:
            print(f"  {ad} -> {t}")
        return 0

    ok, miss = [], []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, title, fname in jobs:
            try:
                r = await c.arun(url=raw_api(title),
                                 config=CrawlerRunConfig(page_timeout=30000))
                raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            except Exception as e:
                print(f"  ERR {ad} {title}: {e}")
                miss.append((ad, title))
                continue
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
            # 抓回来必须**不是**消歧义页、且有正文，否则不写
            if (not r.success or len(raw) <= 500 or "{{" not in raw
                    or is_disambig(raw)):
                print(f"  MISS {ad} {title} len={len(raw)}")
                miss.append((ad, title))
                continue
            (OUT / fname).write_text(raw + "\n", encoding="utf-8")
            ok.append((ad, title))
            print(f"  OK {ad} {title} {len(raw)}B")
            await asyncio.sleep(0.5)
    print(f"\n成功 {len(ok)} / 失败 {len(miss)}")
    print("\n建议补进 build_province_city.py 的 TITLES：")
    print("TITLES.update({")
    for ad, title in sorted(ok):
        print(f'    "{ad}": "{title}",')
    print("})")
    if miss:
        print("\n未解决（保持消歧义语料，人工层应对这些条目留空）：")
        for ad, t in miss:
            print(f"  {ad} {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
