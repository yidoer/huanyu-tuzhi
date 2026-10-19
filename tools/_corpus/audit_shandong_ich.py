"""Audit Shandong's 国家级非遗 both ways against the S1 register.

audit_heritage.py / audit_ich_coverage.py are hardcoded to Hubei's HTML register
(湖北省文化和旅游厅 page). Shandong's register is the ihchina.cn project JSON, so
this is their Shandong counterpart, and it checks both directions in one pass:

  register -> entry  (omissions)  every item the register attributes to a county
                                 must appear in that county's `heritage`.
  entry -> register  (fabrications) every 国家级 item an entry claims must exist
                                 in the register, with a matching batch + year.
                                 A wrong batch, or a provincial item mislabelled
                                 国家级, surfaces here.

A missing item looks exactly like a county that has none, which is why the first
direction matters as much as the second.

Usage: uv run --project .. python -I audit_shandong_ich.py [adcode-prefix]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
REG = HERE / "_index" / "shandong_ich_by_county.json"

PREFIX = sys.argv[1] if len(sys.argv) > 1 else "37"

reg = json.loads(REG.read_text(encoding="utf-8"))
# (name, batch, year) as the register states it, plus name -> batches seen.
reg_by_county = {ad: {x["name"]: x for x in items} for ad, items in reg.items()}
reg_batches: dict[str, set[tuple[str, str]]] = {}
for items in reg.values():
    for x in items:
        reg_batches.setdefault(x["name"], set()).add((x.get("batch", ""), x.get("year", "")))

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
    have = {h["name"]: h for h in d.get("heritage", [])}

    for name in reg_by_county.get(ad, {}):
        if name not in have:
            missing.append(f"{ad} {nm}: 名录有「{name}」，条目未收录")

    for h in d.get("heritage", []):
        lvl = h.get("level", "")
        if not h.get("source"):
            unsourced.append(f"{ad} {nm}: 「{h['name']}」（{lvl}）无 source")
        if not lvl.startswith("国家级"):
            continue
        hn = h["name"]
        if hn not in reg_batches:
            unknown.append(f"{ad} {nm}: 「{hn}」标为 {lvl}，名录中查无此项目")
            continue
        got = entry_batch(lvl)
        if got not in reg_batches[hn] and got != ("", ""):
            want = "／".join(f"{b}{y}" for b, y in sorted(reg_batches[hn]))
            wrong_batch.append(f"{ad} {nm}: 「{hn}」条目写 {got[0]}{got[1]}，名录为 {want}")

print(f"prefix={PREFIX}  条目 {entries}  有国家级非遗的区县 {len([a for a in reg if a.startswith(PREFIX)])}")
for label, rows in (("遗漏（名录有、条目不载）", missing),
                    ("无法回溯（条目有、名录无）", unknown),
                    ("批次不符", wrong_batch),
                    ("无来源", unsourced)):
    print(f"\n{label}: {len(rows)}")
    for r in rows[:40]:
        print("   ", r)
print(f"\n合计问题 {len(missing) + len(unknown) + len(wrong_batch) + len(unsourced)}")
raise SystemExit(1 if (missing or unknown or wrong_batch or unsourced) else 0)
