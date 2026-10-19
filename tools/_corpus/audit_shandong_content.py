"""Review aid: which content fields are filled vs what the corpus could support.

The Shandong content was written from the local Chinese-Wikipedia corpus
(tools/_corpus/_corpus/wiki/<name>.txt, fallbacks in wiki2/). This prints, per
entry, the fields that are filled and whether the corpus file has a section that
could plausibly back them, so a field filled with **no** candidate section stands
out for manual reading. It is a review aid, not a gate: a field may legitimately
rest on a cited non-corpus source (an official site the writer gives a URL for),
so a flag means "read this one", not "this is wrong".

Usage: uv run --project .. python -I audit_shandong_content.py [adcode-prefix]
"""
import json, pathlib, re, sys, collections

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"

prefix = sys.argv[1] if len(sys.argv) > 1 else "37"

# field -> regexes, any of which being present in the corpus counts as "could be backed"
SUPPORT = {
    "history":  [r"==\s*历史"],
    "timeline": [r"==\s*历史", r"==\s*沿革"],
    "climate":  [r"==\s*气候", r"气温", r"降水量"],
    "customs":  [r"==\s*(文化|方言|民俗|宗教)"],
    "foods":    [r"==\s*(特产|饮食|美食|小吃)", r"特产", r"名吃"],
    "people":   [r"==\s*(著名人物|名人|人物|历代名人)"],
    "layout":   [r"==\s*(地理|位置|地形|自然环境)"],
    "stats":    [r"==\s*(行政区划|人口)"],
    "alias":    [r"简称", r"别称", r"又名"],
}
FIELDS = ["alias", "summary", "stats", "climate", "layout", "history",
          "customs", "timeline", "people", "foods"]

nofile, unsupported = [], collections.defaultdict(list)
filled = collections.Counter()
entries = 0
for f in sorted(PLACES.glob(f"{prefix}*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    nm = d["name"]
    entries += 1
    src = WIKI / f"{nm}.txt"
    if not src.exists():
        src = WIKI2 / f"{nm}.md"
    text = src.read_text(encoding="utf-8") if src.exists() else ""
    if not text:
        nofile.append(f"{d['adcode']} {nm}")
    for fld in FIELDS:
        v = d.get(fld)
        if not v:
            continue
        filled[fld] += 1
        pats = SUPPORT.get(fld, [])
        if text and pats and not any(re.search(p, text) for p in pats):
            unsupported[fld].append(f"{d['adcode']} {nm}")

print(f"prefix={prefix}  条目 {entries}")
print("字段填充数：", {k: filled[k] for k in FIELDS})
if nofile:
    print(f"\n无语料文件（{len(nofile)}）:", nofile)
print("\n填了、但语料里找不到对应小节的条目（逐条读一遍再决定）:")
for fld in FIELDS:
    rows = unsupported.get(fld) or []
    if rows:
        print(f"\n  {fld}（{len(rows)}）:")
        for r in rows:
            print("     ", r)
if not any(unsupported.values()):
    print("  （无）")
