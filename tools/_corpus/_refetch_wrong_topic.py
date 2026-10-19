"""_refetch_wrong_topic.py — 重抓「抓错了主题」的语料。

`_refetch_disambig.py` 只治**消歧义页**（正文首行「XX可以指」）。另有一类同样
致命、却躲过它的语料：**条目真实存在，但讲的是同名不同物**。

内蒙古一次就撞上两条：

  * `152528 镶黄旗` —— 语料是清代**八旗旗份**的「镶黄旗」，开头
    `{{About|八旗旗份|…|察哈爾鑲黃旗和内蒙古自治区的行政區|镶黄旗 (内蒙古)}}`
    把行政旗指向别处。6101B，比 3000B 的消歧义判据大，抓不住。
  * `152530 正蓝旗` —— 同为八旗「正蓝旗」，2380B。**元上都遗址**就在这个旗，
    这轮内容因此整条落空。

判据不是「大小」而是**话题**：`{{About}}` / `{{Other uses}}` 的顶注若指向
`{本条目名} ({父市或省名})`，说明当前这篇不是我们要的那篇。

本脚本按「adcode=条目名」显式重抓（跟 `_lane_climate_extra.py` 一样，判人做的
判断，工具只负责取回与落盘），并**先留备份**再覆盖，以免取错也回不去。

用法（要 crawl4ai 的解释器，需联网）：
    D:/crawl4ai/.venv/Scripts/python.exe -I _refetch_wrong_topic.py \
        152528="镶黄旗 (内蒙古)" 152530="正蓝旗 (内蒙古)"
"""
from __future__ import annotations

import asyncio
import glob
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"
BACKUP = HERE / "_corpus" / "_replaced"


def raw_api(title: str) -> str:
    import urllib.parse
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def file_of(ad: str) -> pathlib.Path | None:
    hits = glob.glob(str(OUT / f"{ad}_*.txt"))
    return pathlib.Path(hits[0]) if len(hits) == 1 else None


def paren_of(s: str) -> str:
    """取首对括号里的限定词：'正蓝旗 (内蒙古)' → '内蒙古'；没有则空串。"""
    m = re.search(r"[（(]([^）)]+)[）)]", s)
    return m.group(1) if m else ""


def looks_like_our_topic(text: str, qualifier: str) -> bool:
    """抓回来的这篇，到底是不是我们要的行政区域？

    双保险，任一命中即接受：
      1. 顶部 {{About}}/{{Other uses}} 不再把本名指去别处；
      2. 正文出现「（<限定词>）」的行政区表述，如「正蓝旗（蒙古语：…）是
         [[内蒙古自治区]][[锡林郭勒盟]]下辖的一个旗」。
    反过来，若顶注把我们指走，直接否决——八旗那两篇正是这个形状。
    """
    head = text[:600]
    m = re.search(r"\{\{(?:About|Other uses|Otheruses|Dablink)[^}]*\}\}", head)
    if m and re.search(r"[（(]\s*" + re.escape(qualifier) + r"\s*[）)]", m.group(0)):
        return False
    return bool(re.search(r"下辖|位于|是.*(?:旗|县|区|市)", text[:2500]))


async def main() -> int:
    jobs = [a for a in sys.argv[1:] if "=" in a]
    if not jobs:
        print(__doc__)
        return 2

    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
    BACKUP.mkdir(parents=True, exist_ok=True)
    ok = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for job in jobs:
            ad, title = job.split("=", 1)
            f = file_of(ad)
            if not f:
                print(f"  ? {ad} 找不到唯一语料文件，跳过")
                continue
            name = f.name[7:-4]
            r = await c.arun(url=raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
            s = raw.strip()
            if s.startswith("```") and s.endswith("```"):
                raw = s[s.index("\n") + 1:s.rindex("```")].rstrip("\n")
            if not r.success or len(raw) <= 300 or "{{" not in raw:
                print(f"  MISS {ad} {title} len={len(raw)}")
                continue
            # 限定词取自目标条目标题的括号：'正蓝旗 (内蒙古)' → '内蒙古'。
            q = paren_of(title)
            if q and not looks_like_our_topic(raw, q):
                print(f"  REJECT {ad} {title}：抓回来的不像行政区域（顶注仍指他处）")
                continue
            (BACKUP / f.name).write_text(f.read_text(encoding="utf-8"),
                                         encoding="utf-8")
            f.write_text(raw + "\n", encoding="utf-8")
            print(f"  OK {ad} {name} ← {title}：{len(raw)}B（原 "
                  f"{os.path.getsize(BACKUP / f.name)}B 已备份）")
            ok += 1
            await asyncio.sleep(0.5)
    print(f"done {ok}/{len(jobs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
