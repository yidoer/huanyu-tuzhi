"""_refetch_admin_disambig.py — 治 `{{PRC admin/disambig}}` 形状的消歧义语料。

`_refetch_disambig.py` 靠**正文里列出的候选链接**选条目，形如
`* [[中原区 (郑州市)]]，…`。但有一类消歧义页**一个候选链接都不写**，只调用模板：

    '''新城区'''可以指：
    {{PRC admin/disambig|15/01/02/000/000|61/01/02/000/000}}

候选全在模板展开里（模板把 adcode 路径渲染成链接），raw wikitext 里看不到，
所以那个脚本对这类一律「候选不唯一/无法判定，跳过」。本 lane 撞到 5 条：

    150102 新城区 → 新城区 (呼和浩特市)
    520113 白云区 → 白云区 (贵阳市)
    511002 市中区 → 市中区 (内江市)
    511102 市中区 → 市中区 (乐山市)
    610102 新城区 → 新城区 (西安市)

好在模板参数就是**adcode 路径**（15/01/02/000/000 = 150102），所以候选不必猜：
按本仓库自己的规则，条目名的括号限定词就是**父市名**。于是标题 = `{名} ({父市名})`。
父市名从 `data/places/{ad[:4]}00.json` 取（省直辖县级行政区的父是省）。

**抓回来必须验**：正文要出现自己的 adcode 或父市名——只凭标题猜对了不算数。
抓不到就原样留着并报告，绝不拿一个「可能对」的条目覆盖已知是消歧义页的语料。
覆盖前先备份到 `_corpus/_replaced/`。

用法（要 crawl4ai 的解释器，需联网）：
    D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_admin_disambig.py --scan
    D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_admin_disambig.py 150102 520113 ...
"""
from __future__ import annotations

import asyncio
import glob
import json
import os
import pathlib
import re
import sys
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "_corpus" / "wiki_cn"
BACKUP = HERE / "_corpus" / "_replaced"
PLACES = ROOT / "data" / "places"

DISAMBIG = re.compile(r"\{\{\s*PRC\s*admin/disambig", re.I)


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def place_name(ad: str) -> str:
    f = PLACES / f"{ad}.json"
    if not f.exists():
        return ""
    return json.loads(f.read_text(encoding="utf-8")).get("name", "")


def titles_for(ad: str) -> list[str]:
    """候选标题，按可信度排序：先父市、再父市的上级（省/自治区）。"""
    name = place_name(ad)
    if not name:
        return []
    out = []
    city = place_name(ad[:4] + "00")
    prov = place_name(ad[:2] + "0000")
    for p in (city, prov):
        if p and p != name and f"{name} ({p})" not in out:
            out.append(f"{name} ({p})")
    return out


def is_disambig(text: str) -> bool:
    """只认**真消歧义页**。

    别把「消歧义」当判据：它出现在 {{Dablink}} 顶注、分类链接、甚至正文里，
    130100 石家庄市这种正经条目也含这两个字，一放进去就报出上百条假阳。
    真消歧义页的形状只有两个，且都在**开头**：

      * 首行就是「'''XX'''可以指：」；
      * 或调起 {{PRC admin/disambig|…}}（本脚本专治这一类）。

    两者都必须落在正文最前面 —— 消歧义页不会有信息框、历史沿革在前头。

    还有第三种形状**绝不能算**：正经条目顶上的同名消歧顶注
    `{{主條目消歧義|'''文安縣'''可以指…}}`（131026 文安县、621225 西和县）。
    它们后面紧跟着 {{Infobox China County}}，正文是完整的条目。判据加一条：
    前 1200 字里出现信息框就不算消歧义页。
    """
    head = text[:300]
    if "Infobox" in text[:1200]:
        return False
    return bool(DISAMBIG.search(head)) or re.search(r"'''[^']{1,30}'''\s*可以指", head) is not None


def looks_right(text: str, ad: str) -> bool:
    """正文里得出现自己的 adcode 或父市名 —— 光标题对不算数。"""
    if ad in text:
        return True
    city = place_name(ad[:4] + "00")
    prov = place_name(ad[:2] + "0000")
    return bool(city and city in text) or bool(prov and f"[[{prov}]]" in text)


def scan() -> list[str]:
    hits = []
    for f in sorted(glob.glob(str(OUT / "*.txt"))):
        t = pathlib.Path(f).read_text(encoding="utf-8")
        if is_disambig(t):
            hits.append(os.path.basename(f).split("_")[0])
    return hits


async def main() -> int:
    if "--scan" in sys.argv or len(sys.argv) < 2:
        for ad in scan():
            print(f"  {ad} {place_name(ad):<10} → {titles_for(ad)}")
        return 0

    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
    BACKUP.mkdir(parents=True, exist_ok=True)
    todo = [a for a in sys.argv[1:] if not a.startswith("-")]
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad in todo:
            hits = glob.glob(str(OUT / f"{ad}_*.txt"))
            if len(hits) != 1:
                print(f"  ? {ad} 语料文件不唯一，跳过")
                continue
            f = pathlib.Path(hits[0])
            if not is_disambig(f.read_text(encoding="utf-8")):
                print(f"  - {ad} 不是消歧义页，跳过（本脚本只换消歧义语料）")
                continue
            got = False
            for title in titles_for(ad):
                r = await c.arun(url=raw_api(title),
                                 config=CrawlerRunConfig(page_timeout=30000))
                raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
                s = raw.strip()
                if s.startswith("```") and s.endswith("```"):
                    raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
                if not r.success or len(raw) <= 300 or "{{" not in raw:
                    print(f"    MISS {ad} {title} len={len(raw)}")
                    continue
                if not looks_right(raw, ad):
                    print(f"    REJECT {ad} {title}：正文不含本 adcode 也不含父地名")
                    continue
                (BACKUP / f.name).write_text(f.read_text(encoding="utf-8"),
                                             encoding="utf-8")
                f.write_text(raw + "\n", encoding="utf-8")
                print(f"  OK {ad} {place_name(ad)} ← {title}：{len(raw)}B")
                ok += 1
                got = True
                break
            if not got:
                print(f"  FAIL {ad} {place_name(ad)}：候选标题均不可用，语料保持原样")
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(todo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
