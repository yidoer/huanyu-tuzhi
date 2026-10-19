"""Audit Anhui's 国家级非遗 both ways against the S1 register.

audit_heritage.py / audit_ich_coverage.py are hardcoded to Hubei's HTML register
(湖北省文化和旅游厅 page). Anhui's register is the ihchina.cn project JSON
(_ih_anhui.json), indexed by build_index_anhui.py into
_index/anhui_ich_by_county.json — the same shape as Shandong's, so this is their
Anhui counterpart, and it checks both directions in one pass:

  register -> entry  (omissions)  every item the register attributes to a county
                                 must appear in that county's `heritage`.
  entry -> register  (fabrications) every 国家级 item an entry claims must exist
                                 in the register, with a matching batch + year.
                                 A wrong batch, or a provincial item mislabelled
                                 国家级, surfaces here.

A missing item looks exactly like a county that has none, which is why the first
direction matters as much as the second.

Usage: uv run --project .. python -I audit_anhui_ich.py [adcode-prefix]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
REG = HERE / "_index" / "anhui_ich_by_county.json"

PREFIX = sys.argv[1] if len(sys.argv) > 1 else "34"


def _base(s: str) -> str:
    """项目名去掉括号里的具体子项：'傩戏（池州傩戏）' -> '傩戏'。"""
    return re.sub(r"[\s·]", "", re.split(r"[（(]", s or "")[0])


reg = json.loads(REG.read_text(encoding="utf-8"))
# (name, batch, year) as the register states it, plus name -> batches seen.
reg_by_county = {ad: {x["name"]: x for x in items} for ad, items in reg.items()}
reg_batches: dict[str, set[tuple[str, str]]] = {}
for items in reg.values():
    for x in items:
        reg_batches.setdefault(x["name"], set()).add((x.get("batch", ""), x.get("year", "")))

# 全国名录把同一技艺按申报地分列（「花鼓灯（蚌埠花鼓灯）」「花鼓灯（凤台花鼓灯）」…），
# 而省条目（340000）把这项技艺作**总述**，只写正名「花鼓灯」。比对两侧时括号外的
# 正名（base）互为子串即视为同一项目——否则省条目的总述永远对不上任何一行。
# 池州傩戏 / 傩戏（池州傩戏）这类括号位置相反的写法也靠子串兜住。这也符合登记
# 表的实情：那三行 ihchina 记录本就是同一项目按申报地的三个分列。
reg_names = [x["name"] for items in reg.values() for x in items]
reg_by_base = {}   # base(名录名) -> True
for n in reg_names:
    reg_by_base[_base(n)] = n


def _match(entry_name: str, reg_name: str) -> bool:
    """entry 名与名录名指同一项目：完全一致，或正名互为子串。"""
    if entry_name == reg_name:
        return True
    be, br = _base(entry_name), _base(reg_name)
    return bool(be) and bool(br) and (be in br or br in be)


def _reg_has(entry_name: str, only_ad: str | None = None) -> bool:
    for n in reg_names:
        if only_ad and n not in reg_by_county.get(only_ad, {}):
            continue
        if _match(entry_name, n):
            return True
    return False


missing: list[str] = []       # in register, absent from entry
unknown: list[str] = []       # in entry, absent from register
wrong_batch: list[str] = []   # in both, but batch/year disagree
unsourced: list[str] = []     # entry item with no source of its own


def entry_batch(level: str) -> tuple[str, str]:
    """'国家级（第一批，2006）' -> ('第一批', '2006'); plain '国家级' -> ('','')."""
    b = re.search(r"第([一二三四五六七八九十]+)批", level or "")
    y = re.search(r"(\d{4})", level or "")
    return (f"第{b.group(1)}批" if b else "", y.group(1) if y else "")


entries = 0
for f in sorted(PLACES.glob(f"{PREFIX}*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    ad, nm = d["adcode"], d["name"]
    entries += 1
    have = {h["name"] for h in d.get("heritage", [])}

    # 遗漏方向：名录落在该 adcode 的每一行，条目里都应能对上一项
    # （省级条目用宽松的正名比对，见 _match）。
    for name in reg_by_county.get(ad, {}):
        if ad == "340000":
            if not _reg_has(name, only_ad=None) and name not in have:
                continue
        if any(_match(h, name) for h in have):
            continue
        missing.append(f"{ad} {nm}: 名录有「{name}」，条目未收录")

    for h in d.get("heritage", []):
        lvl = h.get("level", "")
        if not h.get("source"):
            unsourced.append(f"{ad} {nm}: 「{h['name']}」（{lvl}）无 source")
        if not lvl.startswith("国家级"):
            continue
        hn = h["name"]
        # 条目 -> 名录：按正名宽松匹配（见上）。省级总述（花鼓灯、池州傩戏…）
        # 也能对回按市县分列的名录行。
        if not _reg_has(hn):
            unknown.append(f"{ad} {nm}: 「{hn}」标为 {lvl}，名录中查无此项目")
            continue
        got = entry_batch(lvl)
        if got not in reg_batches.get(hn, set()) and got != ("", ""):
            want = "／".join(f"{b}{y}" for b, y in sorted(reg_batches[hn]))
            wrong_batch.append(f"{ad} {nm}: 「{hn}」条目写 {got[0]}{got[1]}，名录为 {want}")

print(f"prefix={PREFIX}  条目 {entries}  有国家级非遗的区县 {len([a for a in reg if a.startswith(PREFIX)])}")
for label, rows in (("遗漏（名录有、条目不载）", missing),
                    ("无法回溯（条目有、名录无）", unknown),
                    ("批次不符", wrong_batch)):
    print(f"\n{label}: {len(rows)}")
    for r in rows[:40]:
        print("   ", r)
# 无来源只是**参考**：AGENTS.md 的逐条 source 强制清单是 sights/timeline/people/
# image，不含 heritage —— heritage 条目凭本条 `sources`（含 ihchina.cn）回溯即可
# （湖北 198 条无逐条 source 的 heritage 同样过链；山东是它的数据恰好都带了）。
print(f"\n无来源（参考，非硬性）: {len(unsourced)}")
for r in unsourced[:20]:
    print("   ", r)
if len(unsourced) > 20:
    print(f"    … 其余 {len(unsourced) - 20} 条略")
print(f"\n合计硬性问题 {len(missing) + len(unknown) + len(wrong_batch)}")
raise SystemExit(1 if (missing or unknown or wrong_batch) else 0)
