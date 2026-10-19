"""_probe42_tmpl.py — 探测 42 缺气候条目的维基气候模板是否存在。

对每个县级 adcode，尝试若干候选模板名，抓 action=raw，报告是否命中
{{Weather box}} 且含 12 个月份的 mean/high/low。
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
PLACES = HERE.parents[1] / "data" / "places"


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s


def cands(name: str) -> list[str]:
    out = [f"Template:{name}气候数据"]
    if name.endswith("土家族自治县"):
        out.append(f"Template:{name[: -len('土家族自治县')]}气候数据")
    for suf in ("市", "县", "区"):
        if name.endswith(suf) and len(name) > 1:
            pass
    return out


async def main() -> int:
    only = sys.argv[1:] or None
    gap = []
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            continue
        if only and not any(f.stem.startswith(a) for a in only):
            continue
        gap.append((f.stem, o["name"]))
    print(f"探测 {len(gap)} 条")

    hits: dict[str, dict] = {}
    miss: list[str] = []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i, (ad, name) in enumerate(gap, 1):
            got = None
            for t in cands(name):
                try:
                    r = await c.arun(url=raw_api(t),
                                     config=CrawlerRunConfig(page_timeout=30000))
                    raw = unfence(r.markdown.raw_markdown or "") if r.success else ""
                except Exception as e:
                    print(f"  {ad} ERR {e}")
                    raw = ""
                if "Weather box" in raw or "weather box" in raw.lower():
                    got = (t, raw)
                    break
                await asyncio.sleep(0.2)
            if got:
                t, raw = got
                nmean = len(re.findall(r"\|\s*\w{3}\s+mean C\s*=", raw, re.I))
                nprec = len(re.findall(r"\|\s*\w{3}\s+precipitation mm\s*=", raw, re.I))
                hits[ad] = {"name": name, "template": t, "nmean": nmean,
                            "nprec": nprec, "bytes": len(raw)}
                print(f"  ✓ {ad} {name} {t} mean={nmean} prec={nprec}")
            else:
                miss.append(f"{ad} {name}")
            if i % 15 == 0:
                print(f"  ...{i}/{len(gap)} 命中 {len(hits)}")
            await asyncio.sleep(0.2)

    print(f"\n命中 {len(hits)} / 未命中 {len(miss)}")
    for m in miss:
        print("  ✗", m)
    (HERE / "_probe42_tmpl.json").write_text(
        json.dumps(hits, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
