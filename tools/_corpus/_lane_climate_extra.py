"""_lane_climate_extra.py — 抓「不叫 XX气候数据」的气候模板。

`_climate_from_template.py` 只认 `TMPL_RE = {{…(气候数据|氣候數據)}}` 这一种调用。
全 lane 扫一遍，只有天津不合这个命名：它的条目里写的是

    {{天津气候表}}

于是 `_climate_prop_12.json` 是空的，_lane_gen_content.py 对天津 17 条全部
判成「无气候来源」，报表里 climate 只有 5%（= 只有省级条目那一条）。

本脚本按「adcode=模板名」显式给一次性模板补抓，并入同一份 `_climate_prop_{前缀}.json`，
供 _lane_gen_content.py 原样消费。解析复用 _climate_from_template 的
`parse_box` / `build_climate`（口径不另起一份）。

用法（要 crawl4ai 的解释器，需联网）：
    D:/crawl4ai/.venv/Scripts/python.exe -I _lane_climate_extra.py 12 120000=天津气候表
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"


def load_parser():
    spec = importlib.util.spec_from_file_location(
        "_cft", HERE / "_climate_from_template.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


async def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    prefix, jobs = sys.argv[1], sys.argv[2:]
    cft = load_parser()
    pp = HERE / f"_climate_prop_{prefix}.json"
    prop = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {}

    # 语料文件名（带地名）供 name 字段用
    name_of = {}
    for f in WIKI.glob(f"{prefix}*.txt"):
        name_of[f.name[:6]] = f.name[7:-4]

    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for job in jobs:
            ad, tmpl = job.split("=", 1)
            title = tmpl if tmpl.startswith("Template:") else f"Template:{tmpl}"
            r = await c.arun(url=cft.raw_api(title),
                             config=CrawlerRunConfig(page_timeout=30000))
            raw = cft.unfence(r.markdown.raw_markdown or "") if r.success else ""
            if "weather box" not in raw.lower():
                print(f"  {ad} 非 {{Weather box}} 模板 {title}：抓到 {len(raw)}B，未采用")
                continue
            cl = cft.build_climate(cft.parse_box(raw))
            if not cl:
                print(f"  {ad} 解析不出气候字段 {title}")
                continue
            prop[ad] = {"name": name_of.get(ad, ad), "template": title, "climate": cl}
            print(f"  {ad} {name_of.get(ad, ad)} ← {title}：{len(cl)} 个字段 {list(cl)}")
            await asyncio.sleep(0.3)

    pp.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"提案合计 {len(prop)} 条 → {pp.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
