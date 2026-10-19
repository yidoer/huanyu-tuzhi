"""Audit: does every 省保 listed for a county appear in that county's entry?

Reverse direction of build_shengbao.py — build adds, this checks. Parses the
==列表== section of tools/_corpus/_corpus/wiki/安徽省文物保护单位.wiki (grouped
===city=== / ====county==== / *[[site]]（batch-no）), strips HTML comments (they
hold sites later upgraded to 全国重点文物保护单位) and disambiguation suffixes,
then compares against each entry's `sights`.

Usage: uv run --project .. python -I audit_shengbao.py [adcode-prefix]
"""
import json, re, glob, pathlib, collections, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki" / "安徽省文物保护单位.wiki"
PLACES = ROOT / "data" / "places"

CITY = re.compile(r"^===\s*\[\[([^\]|]+)")
COUNTY = re.compile(r"^====\s*\[\[([^\]|]+)")
ITEM = re.compile(r"^\*\s*\[\[([^\]|]+)(?:\|([^\]]*))?\]\](?:<small>[（(]([^)）]*)</small>)?\s*[（(]([1-8](?:-[0-9]+)?)[）)]")
DISMAB = re.compile(r"\s*[（(][^)）]*[市縣县區区省州][^)）]*[）)]\s*$")

prefix = sys.argv[1] if len(sys.argv) > 1 else ""

text = re.sub(r"<!---.*?--->", "", WIKI.read_text(encoding="utf-8"), flags=re.S)
lines = text.splitlines()
start = next(i for i, l in enumerate(lines) if l.strip() == "==列表==")

reg = collections.defaultdict(lambda: collections.defaultdict(set))
city = county = None
for l in lines[start:]:
    m = COUNTY.match(l)
    if m:
        county = m.group(1).strip(); continue
    m = CITY.match(l)
    if m:
        city = m.group(1).strip(); county = None; continue
    m = ITEM.match(l)
    if m and county:
        reg[city][county].add(DISMAB.sub("", (m.group(2) or m.group(1)).strip()))

name2ad = {}
for f in glob.glob(str(PLACES / "34*.json")):
    d = json.load(open(f, encoding="utf-8"))
    name2ad[d["name"]] = d

missing, noentry = [], []
for city, counties in reg.items():
    for cty, sites in counties.items():
        d = name2ad.get(cty)
        if d is None:
            if not prefix or True:
                noentry.append(cty)
            continue
        if prefix and not d["adcode"].startswith(prefix):
            continue
        have = {s["name"] for s in d.get("sights", [])}
        miss = [x for x in sites if x not in have]
        if miss:
            missing.append((cty, d["adcode"], sorted(miss)))

print(f"名录中的区县数: {sum(len(c) for c in reg.values())}")
print(f"名录有、条目缺 的区县数: {len(missing)}")
for cty, ad, miss in missing:
    print(f"  {ad} {cty}: 缺 {len(miss)} — {miss}")
print(f"无对应条目（市辖区/开发区等）: {noentry}")
