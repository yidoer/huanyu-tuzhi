"""Build: add/repair 安徽省文物保护单位 (provincial protected sites) in Anhui entries.

Source (S1): tools/_corpus/_corpus/wiki/安徽省文物保护单位.wiki — the ==列表==
section, grouped as ===city=== / ====county==== / *[[site]]（batch-no）.
That section explicitly excludes sites later upgraded to 全国重点文物保护单位,
so it is complementary to the existing national-register `sights`.

Idempotent: a site already present is *updated* (level/desc) rather than
duplicated, so re-running repairs entries written before the batch-year mapping
was fixed. HTML comments (<!--- ... --->), which carry upgraded/withdrawn sites,
are stripped.

Usage:
    uv run --project .. python -I build_shengbao.py [--prefix 3402] [--dry-run]
"""
import json, re, glob, pathlib, collections, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki" / "安徽省文物保护单位.wiki"
PLACES = ROOT / "data" / "places"
SRC_URL = "https://zh.wikipedia.org/wiki/安徽省文物保护单位"

args = sys.argv[1:]
DRY = "--dry-run" in args
PREFIX = args[args.index("--prefix") + 1] if "--prefix" in args else ""

text = re.sub(r"<!---.*?--->", "", WIKI.read_text(encoding="utf-8"), flags=re.S)

BATCH_YEAR = {}
for m in re.finditer(r"第([一二三四五六七八])批[^\n]*?((?:19|20)\d{2})年", text):
    cn, y = m.group(1), m.group(2)
    BATCH_YEAR.setdefault(cn, y)
CN_NUM = "一二三四五六七八"

lines = text.splitlines()
start = next(i for i, l in enumerate(lines) if l.strip() == "==列表==")
CITY = re.compile(r"^===\s*\[\[([^\]|]+)")
COUNTY = re.compile(r"^====\s*\[\[([^\]|]+)")
ITEM = re.compile(
    r"^\*\s*\[\[([^\]|]+)(?:\|([^\]]*))?\]\]"           # target | display
    r"(?:<small>[（(]([^)）]*)</small>)?"                # optional note
    r"\s*[（(]([1-8](?:-[0-9]+)?)[）)]")                 # batch code
DISMAB = re.compile(r"\s*[（(][^)）]*[市縣县區区省州][^)）]*[）)]\s*$")

reg = collections.defaultdict(lambda: collections.defaultdict(list))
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
        reg[city][county].append(((m.group(2) or m.group(1)).strip(),
                                  m.group(4), (m.group(3) or "").strip()))

name2file = {}
for f in glob.glob(str(PLACES / "34*.json")):
    d = json.load(open(f, encoding="utf-8"))
    name2file[d["name"]] = pathlib.Path(f)

def level_desc(code, note):
    d_ = code.split("-")[0]
    n = int(d_) if d_.isdigit() else None
    cn = CN_NUM[n - 1] if n else None
    level = (f"安徽省文物保护单位（第{cn}批（{BATCH_YEAR.get(cn,'')}））"
             if n else "安徽省文物保护单位")
    desc = f"省保编号 {code}。"
    if note:
        desc += note if note.endswith("。") else note + "。"
    return level, desc

added = repaired = touched = 0
report = []
for city, counties in reg.items():
    for cty, items in counties.items():
        p = name2file.get(cty)
        if p is None:
            report.append((cty, "NO-ENTRY", [], 0)); continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if PREFIX and not d["adcode"].startswith(PREFIX):
            continue
        by_name = {s["name"]: s for s in d.get("sights", [])}
        new, fix = [], 0
        for name, code, note in items:
            clean = DISMAB.sub("", name)
            level, desc = level_desc(code, note)
            ex = by_name.get(clean)
            if ex is not None:
                # Repair any provincial-level sight whose name the register
                # confirms — regardless of how the entry was originally
                # sourced (hand-written entries often cite the county article).
                if (ex.get("level", "").startswith("安徽省文物保护单位")
                        and (ex.get("level") != level or ex.get("desc") != desc)):
                    ex["level"], ex["desc"] = level, desc
                    ex["source"] = SRC_URL
                    fix += 1
                continue
            new.append({"name": clean, "level": level, "where": d["name"],
                        "desc": desc, "source": SRC_URL})
        if new or fix:
            d.setdefault("sights", []).extend(new)
            added += len(new); repaired += fix; touched += 1
            if not DRY:
                p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
            report.append((cty, d["adcode"], [x["name"] for x in new], fix))

tag = "[DRY] " if DRY else ""
print(f"{tag}{'prefix='+PREFIX if PREFIX else 'ALL'}: 新增 {added}，修正 {repaired}，涉及 {touched} 个区县")
for cty, ad, names, fix in report:
    print(f"  {ad} {cty}: +{len(names)} ~{fix}  {names[:4]}{'…' if len(names)>4 else ''}")
