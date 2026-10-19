"""_probe42_cu.py — 抓 27 条缺 customs 条目的**当前**维基正文，抽取文化段落。

语料可能过期；这里以当前版本为准，打印任何与民俗/文化/饮食/戏曲/宗教/
民族/方言/物产相关的句子，供人工判断可否入库。
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"

KEY = re.compile(r"民俗|习俗|習俗|风情|節慶|节庆|庙会|廟會|戏曲|戲曲|戏剧|戲劇|"
                 r"曲艺|曲藝|民歌|非遗|非遺|皮影|花鼓|说唱|说鼓|布贴|刺绣|"
                 r"特产|特產|名产|物产|物產|小吃|美食|饮食|飲食|茶|酒|"
                 r"宗教|寺|庙|廟|观|觀|教堂|清真|民族|方言|传说|傳說|"
                 r"文化之乡|之鄉|民间艺术|燈會|灯会|花朝|龙灯|龍燈")


def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s


def clean(t: str) -> str:
    t = re.sub(r"<ref[^>/]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[([^]|]*)\|([^]]*)\]\]", r"\2", t)
    t = re.sub(r"\[\[([^]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return t


async def main() -> int:
    gaps = []
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if not o.get("customs"):
            gaps.append((f.stem, o["name"]))

    out: dict[str, list[str]] = {}
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, name in gaps:
            u = ("https://zh.wikipedia.org/w/index.php?action=raw&title="
                 + urllib.parse.quote(name))
            try:
                r = await c.arun(url=u, config=CrawlerRunConfig(page_timeout=30000))
                raw = unfence(r.markdown.raw_markdown or "") if r.success else ""
            except Exception as e:
                print(f"{ad} ERR {e}")
                continue
            t = clean(raw)
            hits = []
            for m in KEY.finditer(t):
                a = max(0, m.start() - 70)
                s = re.sub(r"\s+", " ", t[a:m.end() + 110]).strip()
                if len(s) > 30:
                    hits.append(s)
            out[ad] = hits
            print(f"\n######## {ad} {name} ({len(raw)}B) hits={len(hits)}")
            for h in hits[:8]:
                print("   ·", h[:220])
            await asyncio.sleep(0.2)
    (HERE / "_probe42_cu.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
