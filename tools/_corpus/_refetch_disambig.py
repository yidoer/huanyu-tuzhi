# _refetch_disambig.py — 把仍是消歧义页的语料换成真正的条目语料。
#
# 消歧义页本身给出了候选条目，形如：
#     * [[中原区 (郑州市)]]，[[河南省]][[郑州市]]下辖的[[市辖区]]。
# 因此不必人工判断：解析出候选链接，选**括号限定词命中本条目父市省名**的那一个。
# 命中唯一才抓；不唯一或没有候选就跳过并报告，绝不瞎猜。
#
# 用法：D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_disambig.py [--apply]
from __future__ import annotations

import asyncio
import glob
import json
import os
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"

LINK_RE = re.compile(r"\[\[([^\]|]+?)(?:\|[^\]]*)?\]\]")


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def parents() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """返回 (adcode→name, adcode→parent, adcode→省级名)。"""
    name: dict[str, str] = {}
    par: dict[str, str] = {}
    for f in sorted(PLACES.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        name[o["adcode"]] = o["name"]
        if o.get("parent"):
            par[o["adcode"]] = o["parent"]
    prov = {k: name.get(k[:2] + "0000", "") for k in name}
    return name, par, prov


def candidates(text: str) -> list[str]:
    """消歧义页里出现的候选条目名（去掉 File:/Category: 之类）。"""
    out: list[str] = []
    for m in LINK_RE.finditer(text):
        t = m.group(1).strip()
        if not t or t.startswith(("File:", "Image:", "Category:", "Template:")):
            continue
        if t not in out:
            out.append(t)
    return out


def pick(ad: str, text: str, name: dict, par: dict, prov: dict) -> str | None:
    """选括号限定词与本条目父市/省一致的候选；命中唯一才返回。"""
    qual = name.get(ad, "")
    city = name.get(par.get(ad, ""), "")
    pv = prov.get(ad, "")
    hits = []
    for t in candidates(text):
        m = re.match(r"^(.*?)\s*[（(]([^）)]+)[）)]$", t)
        if not m:
            continue
        base, parenthetical = m.group(1), m.group(2)
        if base != qual:
            continue                     # 主名不符，是别的同名事物
        if city and city in parenthetical:
            hits.append(t)
        elif pv and pv in parenthetical:
            hits.append(t)
    return hits[0] if len(hits) == 1 else None


async def main() -> int:
    apply = "--apply" in sys.argv
    name, par, prov = parents()

    jobs: list[tuple[str, str, str]] = []          # (adcode, 条目名, 缓存文件名)
    for f in sorted(glob.glob(str(OUT / "*.txt"))):
        text = pathlib.Path(f).read_text(encoding="utf-8")
        head = text[:400]
        if "消歧义" not in head and "可以指" not in head:
            continue
        ad = os.path.basename(f).split("_")[0]
        t = pick(ad, text, name, par, prov)
        if t:
            jobs.append((ad, t, os.path.basename(f)))
        else:
            print(f"  ? {ad} {name.get(ad,'')} 候选不唯一/无法判定，跳过")

    print(f"\n可自动解析 {len(jobs)} 条；{'开始抓取' if apply else '--dry-run 预览'}")
    if not apply:
        for ad, t, fn in jobs:
            print(f"  {ad} {name.get(ad,'')} -> {t}")
        return 0

    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, title, fname in jobs:
            r = await c.arun(url=raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            if not r.success or len(raw) <= 300 or "{{" not in raw:
                print(f"  MISS {ad} {title} len={len(raw)}")
                continue
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
            if len(raw) <= 300:
                print(f"  MISS(清壳后) {ad} {title}")
                continue
            (OUT / fname).write_text(raw + "\n", encoding="utf-8")
            print(f"  OK {ad} {title} {len(raw)}B")
            ok += 1
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(jobs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
