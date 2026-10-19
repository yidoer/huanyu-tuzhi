"""Build: merge Shandong's national ICH (国家级非物质文化遗产) into entries' `heritage`.

Source (S1): tools/_corpus/_ih_shandong.json — the ihchina.cn official project
database, placed onto adcodes by build_index_shandong_ich.py (which also owns the
2014–2020 撤县设区/撤市 adcode aliasing; see its docstring). This script only
consumes _index/shandong_ich_by_county.json.

Mirrors the Anhui entries' shape: level "国家级（第N批，YYYY）", note = type +
project number + declaring unit. Idempotent — a project already recorded under the
same name is not duplicated, so re-running after a partial enrichment is safe.

The register is authoritative: an entry item that names the same project is
*refreshed* from it (its level/note/source replaced), which is how the province
entry's legacy hand-written items — several of which name projects a county
declared, and one of which (龙口粉丝传统手工生产技艺) is a wording the register
does not use — get corrected rather than left unsourced.

Usage: uv run --project .. python -I build_shandong_ich.py [--prefix 3701] [--dry-run]
"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "tools" / "_corpus" / "_index"
SRC_URL = "https://www.ihchina.cn/project.html"  # 中国非物质文化遗产网 · 国家级项目名录
TITLE = "国家级非物质文化遗产代表性项目名录（中国非物质文化遗产网）"

# 条目里出现过的旧名/异写 -> 名录的正式项目名。只收录确有依据的：龙口粉丝的申报地是
# 招远市，名录项目名为「龙口粉丝传统制作技艺」，条目写的「…传统手工生产技艺」是该项目
# 介绍文字里的习惯说法，不是名录项目名。
NAME_ALIAS = {"龙口粉丝传统手工生产技艺": "龙口粉丝传统制作技艺"}

args = sys.argv[1:]
DRY = "--dry-run" in args
PREFIX = args[args.index("--prefix") + 1] if "--prefix" in args else ""

reg = json.loads((INDEX / "shandong_ich_by_county.json").read_text(encoding="utf-8"))


def describe(x: dict) -> tuple[str, str]:
    """register record -> (level, note), same wording as the Anhui entries."""
    batch, year = x.get("batch", ""), x.get("year", "")
    lvl = "国家级" + (f"（{batch}，{year}）" if batch and year
                    else f"（{batch}）" if batch
                    else f"（{year}）" if year else "")
    bits = [f"{x['type']}类" if x.get("type") else "",
            f"项目编号 {x['num']}" if x.get("num") else "",
            x.get("cate", ""),
            f"申报地区{x['where']}" if x.get("where") else "",
            f"保护单位{x['unit']}" if x.get("unit") else ""]
    return lvl, "，".join(b for b in bits if b) + "。"


added = refreshed = touched = 0
for ad, items in sorted(reg.items()):
    if PREFIX and not ad.startswith(PREFIX):
        continue
    p = PLACES / f"{ad}.json"
    if not p.exists():
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    cur = d.setdefault("heritage", [])
    by_name = {x["name"]: x for x in items}
    changed = False

    # 1) refresh items already present (直名或异写）from the authoritative register
    have = set()
    for h in cur:
        official = NAME_ALIAS.get(h["name"], h["name"])
        x = by_name.get(official)
        if not x:
            have.add(h["name"])
            continue
        lvl, note = describe(x)
        if h["name"] != official:
            h["name"] = official
            changed = True
        if (h.get("level"), h.get("note"), h.get("source")) != (lvl, note, SRC_URL):
            h["level"], h["note"], h["source"] = lvl, note, SRC_URL
            refreshed += 1
            changed = True
        have.add(official)

    # 2) append the register items the entry does not yet record
    for x in items:
        if x["name"] in have:
            continue
        lvl, note = describe(x)
        cur.append({"name": x["name"], "level": lvl, "note": note, "source": SRC_URL})
        have.add(x["name"])
        added += 1
        changed = True

    if cur:
        srcs = d.setdefault("sources", [])
        if not any(s.get("url") == SRC_URL for s in srcs):
            srcs.append({"title": TITLE, "url": SRC_URL,
                         "publisher": "中国非物质文化遗产网（文化和旅游部）",
                         "accessed": "2026-10-13", "tier": "S1"})
            changed = True
        if d.get("updated") != "2026-10-13":
            d["updated"] = "2026-10-13"
            changed = True
    if changed:
        touched += 1
        if not DRY:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")

print(f"{'[DRY] ' if DRY else ''}{'prefix='+PREFIX if PREFIX else 'ALL'}: "
      f"新增 {added} 条，依名录订正 {refreshed} 条，涉及 {touched} 个条目")
