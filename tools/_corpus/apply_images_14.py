"""apply_images_14.py — 把精选结果写入山西条目的 images 数组。

精选文件（curated_14XXX.json，由精选代理产出）形如：
    {"140200": [{"title": "File:Yungang Grottoes ....jpg",
                 "caption": "云冈石窟第 20 窟大佛"}], ...}

本脚本从 _index/image_candidates_14.json 取该 title 的完整元数据
（url/author/license/descriptionurl），写入条目 images：
    {src: <原图URL>, caption, credit, license, source: <文件页>}
src 保留为 http(s) 原始 URL，随后由 fetch_images.py --prefix 14 下载本地化。
已本地化（src 非 http）的条目跳过，可重复运行。

用法：uv run --project .. python -I apply_images_14.py curated_140200.py 的 json 文件…
（可一次传多个精选文件）
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"
REPORT = HERE / "_index" / "image_candidates_14.json"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    pool: dict[str, dict] = {}
    for ad, v in report.items():
        for c in v.get("candidates", []):
            pool[c["title"]] = c

    applied = 0
    for arg in sys.argv[1:]:
        cur = json.loads(pathlib.Path(arg).read_text(encoding="utf-8"))
        for ad, picks in cur.items():
            f = PLACES / f"{ad}.json"
            if not f.exists():
                print(f"✗ {ad}: 条目不存在")
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            imgs = []
            for p in picks:
                c = pool.get(p["title"])
                if not c:
                    print(f"✗ {ad}: 候选缺失 {p['title']}")
                    continue
                imgs.append({
                    "src": c["url"],
                    "caption": p.get("caption") or c.get("desc") or "",
                    "credit": c.get("artist") or "",
                    "license": c.get("license") or "",
                    "source": c.get("page") or "",
                })
            if not imgs:
                print(f"- {ad}: 无可应用图片")
                continue
            o["images"] = imgs
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            applied += len(imgs)
            print(f"✓ {ad} {o.get('name')}: {len(imgs)} 张已写入")
    print(f"\n共写入 {applied} 张")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
