"""Build: merge the 全国重点文物保护单位 index into Shandong entries' `sights`,
alongside the 山东省文物保护单位 already added by build_shandong_shengbao.py.

Source (S1): tools/_corpus/_index/shandong_nhi_by_county.json, built by
build_index_shandong.py from the Wikipedia transcription of the official list.
That list has no batch column and the 第N批 articles are not cached, so `batch`
stays "" rather than being guessed.

Mirrors the Anhui entry shape: level "全国重点文物保护单位", where = the register's
所在地, desc = era/category, source = the register's article.

Idempotent. Usage:
    uv run --project .. python -I build_shandong_nhi.py [--prefix 3701] [--dry-run]
"""
import json, glob, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "tools" / "_corpus" / "_index"
SRC_URL = "https://zh.wikipedia.org/wiki/山东省境内的全国重点文物保护单位列表"
LEVEL = "全国重点文物保护单位"

args = sys.argv[1:]
DRY = "--dry-run" in args
PREFIX = args[args.index("--prefix") + 1] if "--prefix" in args else ""

reg = json.loads((INDEX / "shandong_nhi_by_county.json").read_text(encoding="utf-8"))

added = touched = 0
for ad, sites in sorted(reg.items()):
    if PREFIX and not ad.startswith(PREFIX):
        continue
    p = PLACES / f"{ad}.json"
    if not p.exists():
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    have = {s["name"] for s in d.get("sights", [])}
    new = []
    for s in sites:
        nm = s["name"]
        if nm in have:
            continue
        parts = [x for x in (s.get("era", ""), s.get("category", "")) if x]
        new.append({"name": nm, "level": LEVEL, "where": s.get("where", ""),
                    "desc": "；".join(parts) + "。" if parts else "",
                    "source": SRC_URL})
        have.add(nm)
    if new:
        d.setdefault("sights", []).extend(new)
        added += len(new); touched += 1
    if any(x.get("level") == LEVEL for x in d.get("sights", [])):
        srcs = d.setdefault("sources", [])
        changed = bool(new)
        if not any(x.get("url") == SRC_URL for x in srcs):
            srcs.append({"title": "山东省境内的全国重点文物保护单位列表 — 维基百科",
                         "url": SRC_URL, "publisher": "维基百科（中文）",
                         "accessed": "2026-10-13", "tier": "S2"})
            changed = True
        if d.get("status") != "草稿":
            d["status"] = "草稿"; changed = True
        d["updated"] = "2026-10-13"
        if changed and not DRY:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(f"{'[DRY] ' if DRY else ''}{'prefix='+PREFIX if PREFIX else 'ALL'}: "
      f"新增国保 {added} 条，涉及 {touched} 个区县")
