"""collect_image_candidates_14.py — 为山西全部市县条目批量收集 Commons 候选图。

只读：查询 Commons API（条目 center 地理检索 + 前 6 个名胜文本检索），
把自由授权候选汇总写入 _index/image_candidates_14.json 供人工/代理挑选。
不写入任何条目文件。

Run: uv run --project .. python -I collect_image_candidates_14.py
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import commons_candidates as cc  # noqa: E402

PLACES = HERE.parents[1] / "data" / "places"
OUT = HERE / "_index" / "image_candidates_14.json"


def main() -> int:
    files = sorted(PLACES.glob("14*.json"))
    report: dict[str, dict] = {}
    for i, f in enumerate(files, 1):
        o = json.loads(f.read_text(encoding="utf-8"))
        adcode = f.stem
        center = o.get("center") or []
        sights = [s.get("name") for s in (o.get("sights") or []) if s.get("name")]
        found: dict[str, dict] = {}
        if len(center) == 2:
            try:
                d = cc.api({
                    "generator": "geosearch",
                    "ggscoord": f"{center[1]}|{center[0]}",
                    "ggsradius": "15000",
                    "ggslimit": "40",
                    "ggsnamespace": "6",
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|size",
                })
                for c in cc.collect(d.get("query", {}).get("pages", [])):
                    found[c["title"]] = c
                time.sleep(0.4)
            except Exception as e:
                print(f"  {adcode} geosearch 失败: {e}", flush=True)
        for name in sights[:6]:
            try:
                d = cc.api({
                    "generator": "search",
                    "gsrsearch": name,
                    "gsrnamespace": "6",
                    "gsrlimit": "10",
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|size",
                })
                for c in cc.collect(d.get("query", {}).get("pages", [])):
                    found.setdefault(c["title"], c)
                time.sleep(0.4)
            except Exception:
                pass
        cands = list(found.values())
        report[adcode] = {"name": o.get("name"), "candidates": cands}
        print(f"[{i}/{len(files)}] {adcode} {o.get('name')}: {len(cands)} 候选", flush=True)
        # 每完成 20 个条目就落一次盘，防中途丢失
        if i % 20 == 0:
            OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(len(v["candidates"]) for v in report.values())
    print(f"完成：{len(report)} 条目，{total} 个候选 → {OUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
