# -*- coding: utf-8 -*-
"""_x_sh37e_check.py — dry-run the fabrication rule against the planned patch.

Imports DATA from _x_sh37e_patch.py and, without writing anything, reports for
every planned `people` name whether it is traceable (own corpus / parent corpus /
the Category:<地名>人 register) and for every planned `foods` name whether it
appears in any corpus file.
"""
import io
import json
import pathlib
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
from zhconv import convert as _zh

import _x_sh37e_patch as patch

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"


def simp(s):
    return _zh(s, "zh-hans")


_cache = {}


def corpus(name):
    if name in _cache:
        return _cache[name]
    t = ""
    for d in (WIKI, WIKI2):
        for ext in (".txt", ".md"):
            p = d / f"{name}{ext}"
            if p.exists():
                t = simp(p.read_text(encoding="utf-8", errors="replace"))
                break
        if t:
            break
    _cache[name] = t
    return t


_blob = ""
for p in sorted(WIKI.glob("*.txt")) + sorted(WIKI2.glob("*.md")):
    _blob += simp(p.read_text(encoding="utf-8", errors="ignore"))

_cat = {}
_catreg = HERE / "_index" / "shandong_people_by_category.json"
if _catreg.exists():
    for ad, v in json.loads(_catreg.read_text(encoding="utf-8")).items():
        _cat[ad] = {simp(x["name"]) for x in v.get("people", [])}


def bare(s):
    return re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", s)


entries = {}
for f in sorted(PLACES.glob("37*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    entries[d["adcode"]] = d

bad_people, bad_foods, ok_people = [], [], 0
for ad, p in sorted(patch.DATA.items()):
    d = entries.get(ad, {})
    own = corpus(d.get("name", ""))
    parent = entries.get(d.get("parent", ""), {})
    ptext = corpus(parent.get("name", "")) if parent else ""
    for x in p.get("people", []):
        nm = simp(x["name"])
        if own and nm in own:
            ok_people += 1
            continue
        if nm in ptext:
            ok_people += 1
            continue
        if any(bare(x2) == bare(nm) for x2 in _cat.get(ad, ())):
            ok_people += 1
            continue
        bad_people.append(f"{ad} {d.get('name','?')}: 「{nm}」 own={bool(own)} parent={bool(ptext)}")
    for x in p.get("foods", []):
        core = re.sub(r"[（(].*?[)）]", "", x.get("name", ""))
        if core and core not in _blob:
            bad_foods.append(f"{ad} {d.get('name','?')}: 「{x['name']}」")

print(f"people 可回溯 {ok_people}，不可回溯 {len(bad_people)}")
for r in bad_people:
    print("   BAD", r)
print(f"\nfoods 未见于任何语料 {len(bad_foods)}")
for r in bad_foods:
    print("   FLAG", r)

# alias / customs: show corpus length and a crude containment ratio of the
# 4-char shingles of each planned string against own+parent corpus
print("\n--- alias / customs 语料贴合度（低分需人工读）---")
for ad, p in sorted(patch.DATA.items()):
    d = entries.get(ad, {})
    own = corpus(d.get("name", ""))
    parent = entries.get(d.get("parent", ""), {})
    ptext = corpus(parent.get("name", "")) if parent else ""
    hay = own + "\n" + ptext
    for fld in ("alias", "customs"):
        s = p.get(fld) or ""
        if not s or s == "":
            continue
        # strip punctuation for shingling
        s2 = re.sub(r"[，。；：、「」（）()《》·\s]", "", s)
        if len(s2) < 4:
            print(f"  {ad} {d.get('name','?')} {fld}: (短) {s}")
            continue
        sh = {s2[i:i + 4] for i in range(len(s2) - 3)}
        hit = sum(1 for x in sh if x in hay)
        ratio = hit / max(1, len(sh))
        if ratio < 0.6:
            print(f"  {ad} {d.get('name','?')} {fld}: ratio={ratio:.2f} len={len(s)} :: {s[:90]}")
