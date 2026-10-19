# _audit_wiki_src.py — 查「条目自己的维基来源指向了别处」。
#
# 判据：条目 sources 里第一条 zh.wikipedia 链接的标题恰好等于条目名（即引擎按
# 裸名拼出来的），但该裸名在维基是**消歧义页**或**属于别的市县**。两者都是错的
# 来源——读者点进去看到的不是这个条目。
#
# 需要联网核对，故用 crawl4ai。只报告，不改 data/。
#
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _audit_wiki_src.py 32 33 35 44
from __future__ import annotations

import asyncio
import glob
import json
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PLACES = ROOT / "data" / "places"


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def own_name_src(o: dict) -> str | None:
    """返回条目 sources 里标题 == 条目名的那个维基标题（引擎按裸名拼的）。"""
    for s in o.get("sources") or []:
        u = s.get("url", "")
        m = re.match(r"https://zh\.wikipedia\.org/wiki/(.+)$", u)
        if not m:
            continue
        t = urllib.parse.unquote(m.group(1))
        if t == o["name"]:
            return t
    return None


async def main() -> int:
    prefixes = [a for a in sys.argv[1:] if a.isdigit()]
    files: list[pathlib.Path] = []
    for p in prefixes:
        files += sorted(PLACES.glob(f"{p}*.json"))

    # 先收集需要核对的（标题 == 条目名）且在语料里确实是消歧义/别的条目
    todo = []
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        t = own_name_src(o)
        if t and t == o["name"]:
            todo.append((f, o, t))
    print(f"{len(todo)} 个条目的来源标题等于条目名，逐个核对该裸名指向何处…\n")

    bad = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for f, o, t in todo:
            r = await c.arun(url=raw_api(t),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            head = raw[:600]
            dis = ("消歧义" in head or "可以指" in head or "可指" in head) \
                and "Infobox" not in raw
            # 从 Infobox 或正文首句取归属地，看是否含本条目父市
            owner = ""
            par = o.get("parent") or ""
            if par:
                pf = PLACES / f"{par}.json"
                if pf.exists():
                    owner = json.loads(pf.read_text(encoding="utf-8"))["name"]
            wrong = False
            if not dis and owner and owner not in raw[:4000]:
                wrong = True
            # 裸名是主题条目但归属别的市：正文里出现的是别的市名
            if dis or wrong:
                bad += 1
                why = "消歧义页" if dis else f"正文未出现父市「{owner}」"
                print(f"  ✗ {o['adcode']} {o['name']}  ({why})")
            await asyncio.sleep(0.3)
    print(f"\n{bad}/{len(todo)} 条来源可疑")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
