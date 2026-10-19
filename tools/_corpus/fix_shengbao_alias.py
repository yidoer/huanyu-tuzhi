"""Repair the residue of provincial sights whose entry name differs from the
register's name (异名), using an explicit alias map plus a global name lookup.

Run after build_shengbao.py. Idempotent.
Usage: uv run --project .. python -I fix_shengbao_alias.py [--dry-run]
"""
import json, re, glob, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki" / "安徽省文物保护单位.wiki"
PLACES = ROOT / "data" / "places"
SRC_URL = "https://zh.wikipedia.org/wiki/安徽省文物保护单位"
DRY = "--dry-run" in sys.argv

# entry name -> register name (verified against the register wiki)
ALIAS = {
    "天静宫": "天静宫遗址",
    "汤王陵": "汤王墓",
    "伍奢冢": "“伍奢冢”遗址",
    "禅阳寺": "禅阳寺遗址",
    "南方村关闸": "南方村官闸",
    "陶公祠": "陶公祠、靖节祠",
    "金鸡碑及五猖神庙碑": "金鸡碑",
}

text = re.sub(r"<!---.*?--->", "", WIKI.read_text(encoding="utf-8"), flags=re.S)
BATCH_YEAR = {}
for m in re.finditer(r"第([一二三四五六七八])批[^\n]*?((?:19|20)\d{2})年", text):
    BATCH_YEAR.setdefault(m.group(1), m.group(2))
CN_NUM = "一二三四五六七八"
# global register: name -> code
reg = {}
for m in re.finditer(r"^\*\s*\[\[([^\]|]+)(?:\|([^\]]*))?\]\]\s*[（(]([1-8](?:-[0-9]+)?)[）)]",
                     text, flags=re.M):
    name = re.sub(r"\s*[（(][^)）]*[市縣县區区省州][^)）]*[）)]\s*$", "", (m.group(2) or m.group(1)).strip())
    reg.setdefault(name, m.group(3))

def level_desc(code):
    n = int(code.split("-")[0]); cn = CN_NUM[n - 1]
    return (f"安徽省文物保护单位（第{cn}批（{BATCH_YEAR.get(cn,'')}））", f"省保编号 {code}。")

# Register writes some entries as two links ("[[金鸡碑]]及[[五猖神庙碑]]（2-9）"),
# which the generic parser cannot attach a code to; supply those explicitly.
MANUAL_CODE = {"金鸡碑": "2-9"}

fixed = 0
for f in sorted(glob.glob(str(PLACES / "34*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    ch = False
    for s in d.get("sights", []):
        if not s.get("level", "").startswith("安徽省文物保护单位"):
            continue
        if re.search(r"第[一二三四五六七八]批", s["level"]):
            continue
        key = ALIAS.get(s["name"], s["name"])
        code = reg.get(key) or MANUAL_CODE.get(key)
        if not code:
            continue
        level, desc = level_desc(code)
        s["level"], s["desc"], s["source"] = level, desc, SRC_URL
        ch = True; fixed += 1
    if ch and not DRY:
        pathlib.Path(f).write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(f"{'[DRY] ' if DRY else ''}修正 {fixed} 条异名省保")
