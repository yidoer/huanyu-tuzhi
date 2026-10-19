"""Fix: the 山东省 province entry's `heritage` mixes in county-declared items.

370000 carried 8 hand-written `heritage` items with no `source` and only a bare
level "国家级". Six of them are genuinely province-declared (京剧, 柳子戏,
山东大鼓, 山东琴书, 山东快书, 鲁绣 — the register's province-level rows). The other
seven name projects the register attributes to a *county or city*:

    螳螂拳            莱阳/栖霞/崂山/市南
    孙膑拳            市北/安丘
    查拳              冠县
    祭孔大典          曲阜
    鲁西南鼓吹乐      牡丹区/嘉祥/巨野/单县
    德州扒鸡制作技艺  德城区
    龙口粉丝传统手工生产技艺 (register name 龙口粉丝传统制作技艺) 招远

So the province entry both presented unsourced facts and claimed, as its own,
projects its counties declare. The register merge (build_shandong_ich.py) already
places each of them on the real county, so dropping them here loses no coverage.

This removes a heritage item from an entry only when BOTH hold:
  1. the register has no item of that name (directly or via NAME_ALIAS) for this
     adcode, and
  2. some *other* adcode in the register does have it — i.e. it is genuinely
     declared elsewhere, not merely unverifiable.
Anything the register does not know at all is left alone and reported, so this
never quietly deletes a fact that simply lacks a register entry.

Usage: uv run --project .. python -I fix_sd_province_heritage.py [--dry-run]
"""
import json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
INDEX = HERE / "_index"
ADCODE = "370000"
NAME_ALIAS = {"龙口粉丝传统手工生产技艺": "龙口粉丝传统制作技艺"}

DRY = "--dry-run" in sys.argv

reg = json.loads((INDEX / "shandong_ich_by_county.json").read_text(encoding="utf-8"))
here = {x["name"] for x in reg.get(ADCODE, [])}
elsewhere: dict[str, list[str]] = {}
for ad, items in reg.items():
    if ad == ADCODE:
        continue
    for x in items:
        elsewhere.setdefault(x["name"], []).append(ad)

p = PLACES / f"{ADCODE}.json"
d = json.loads(p.read_text(encoding="utf-8"))
keep, dropped, untouched = [], [], []
for h in d.get("heritage", []):
    official = NAME_ALIAS.get(h["name"], h["name"])
    if official in here:
        keep.append(h)
    elif official in elsewhere:
        dropped.append((h["name"], sorted(set(elsewhere[official]))))
    else:
        untouched.append(h["name"])
        keep.append(h)

print(f"{'[DRY] ' if DRY else ''}370000 山东省 heritage: {len(d.get('heritage', []))} -> {len(keep)}")
print(f"  保留（名录省级）: {[h['name'] for h in keep]}")
print("  删除（名录归属它地）:")
for nm, ads in dropped:
    print(f"     {nm} -> {ads}")
if untouched:
    print(f"  名录中查无、保留待查: {untouched}")

if not DRY:
    d["heritage"] = keep
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("已写入")
