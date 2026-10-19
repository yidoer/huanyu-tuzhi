"""supplement_image_candidates.py — 对 headline 名胜做定向 Commons 文本检索补漏。

collect_image_candidates_14.py 的 per-sight 检索被间歇性网络错误静默跳过
（except: pass），导致云冈石窟/恒山等头牌名胜在候选池中缺席。这里对指定
(条目, 检索词) 重新查询并把自由授权候选合并进 image_candidates_14.json
（按 title 去重），供精选/应用使用。

用法：uv run --project .. python -I supplement_image_candidates.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import commons_candidates as cc  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
REPORT = HERE / "_index" / "image_candidates_14.json"

# (adcode, 检索词)——只补头牌缺口
TARGETS = [
    ("140200", "云冈石窟"),
    ("140200", "Yungang Grottoes"),
    ("140225", "恒山"),
    ("140225", "Mount Heng Shanxi"),
    ("140728", "平遥古城"),
    ("140728", "Pingyao"),
    ("140922", "五台山"),
    ("140922", "Mount Wutai"),
    ("141028", "壶口瀑布"),
    ("141028", "Hukou Waterfall"),
    ("141024", "广胜寺"),
    ("140600", "崇福寺"),
    ("140400", "太行山大峡谷"),
    ("140881", "鹳雀楼"),
    ("140881", "Guanque Tower"),
    ("140881", "普救寺"),
]


def main() -> int:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    for ad, term in TARGETS:
        try:
            d = cc.api({
                "generator": "search",
                "gsrsearch": term,
                "gsrnamespace": "6",
                "gsrlimit": "20",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
            })
        except Exception as e:
            print(f"✗ {ad} 「{term}」: {e}")
            continue
        cands = cc.collect(d.get("query", {}).get("pages", []))
        bucket = report.setdefault(ad, {"name": "", "candidates": []})
        have = {c["title"] for c in bucket["candidates"]}
        added = 0
        for c in cands:
            if c["title"] not in have:
                bucket["candidates"].append(c)
                have.add(c["title"])
                added += 1
        print(f"✓ {ad} 「{term}」: {len(cands)} 结果，新增 {added}")
        time.sleep(0.5)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v["candidates"]) for v in report.values())
    print(f"\n报告更新：共 {total} 候选")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
