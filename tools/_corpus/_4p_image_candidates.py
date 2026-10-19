"""_4p_image_candidates.py — 为 32/33/35/44 收集 Commons 自由授权图片候选池。

复用 tools/commons_candidates.py 的检索与过滤（geosearch 围绕条目 center +
条目 sights 前 6 个名称做文本检索，只留 CC0/PD/CC BY/CC BY-SA 且宽 ≥800），
输出与山西 image_candidates_14.json 同构的省域候选池：

    _index/image_candidates_{p}.json   {adcode: {name, candidates: [...]}}

只写缓存、不写 data/。幂等可续跑：已有的 adcode 键直接跳过。

用法（Commons 直连可用，普通 python 即可）：
    D:/crawl4ai/.venv/Scripts/python.exe _4p_image_candidates.py
    # 或系统 python：uv run --project .. python _4p_image_candidates.py 32
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import commons_candidates as cc  # noqa: E402

PLACES = ROOT / "data" / "places"
OUT = HERE / "_index"
PREFIXES = [a for a in sys.argv[1:] if len(a) == 2] or ["32", "33", "35", "44"]
RADIUS = 15000
SLEEP = 0.25


def collect_for(adcode: str) -> dict | None:
    f = PLACES / f"{adcode}.json"
    o = json.loads(f.read_text(encoding="utf-8"))
    center = o.get("center") or []
    sights = [s.get("name") for s in (o.get("sights") or []) if s.get("name")]
    found: dict[str, dict] = {}
    if len(center) == 2:
        try:
            d = cc.api({
                "generator": "geosearch",
                "ggscoord": f"{center[1]}|{center[0]}",
                "ggsradius": str(RADIUS),
                "ggslimit": "40",
                "ggsnamespace": "6",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
            })
            for cand in cc.collect(d.get("query", {}).get("pages", [])):
                found[cand["title"]] = cand
        except Exception as e:
            print(f"  {adcode} geosearch ERR {e}", flush=True)
        time.sleep(SLEEP)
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
            for cand in cc.collect(d.get("query", {}).get("pages", [])):
                found.setdefault(cand["title"], cand)
        except Exception:
            pass
        time.sleep(SLEEP)
    if not found:
        return None
    return {"name": o.get("name"), "candidates": list(found.values())}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for pfx in PREFIXES:
        out_f = OUT / f"image_candidates_{pfx}.json"
        pool: dict = {}
        if out_f.exists():
            pool = json.loads(out_f.read_text(encoding="utf-8"))
        entries = []
        for f in sorted(PLACES.glob(f"{pfx}*.json")):
            entries.append(f.stem)
        todo = [a for a in entries if a not in pool]
        print(f"== {pfx}: {len(entries)} 条目，待抓 {len(todo)}", flush=True)
        done = 0
        for ad in todo:
            r = collect_for(ad)
            if r:
                pool[ad] = r
                done += 1
            if done % 10 == 0 and done:
                out_f.write_text(json.dumps(pool, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
                print(f"  进度 {done}/{len(todo)}（{ad}）", flush=True)
        out_f.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
        total = sum(len(v["candidates"]) for v in pool.values())
        print(f"== {pfx} 完成：{len(pool)} 条目 / {total} 张候选 → {out_f.name}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
