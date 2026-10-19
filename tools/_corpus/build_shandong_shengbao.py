"""Build: add 山东省文物保护单位 (provincial protected sites) to Shandong entries.

Source (S2): the 16 templates tools/_corpus/_corpus/wiki/Template_<市>境内的山东省
文物保护单位.wiki, which the article 山东省文物保护单位 transcludes. Each is a Navbox
laid out as `|groupN = [[区县]]` followed by `|listN = *[[景点]]…`, so the county is
the group and its sites the list. Individually the templates are S2, but their
content is a transcription of the official provincial list.

The templates carry no batch numbers, so `batch` is left empty rather than guessed
(unlike Anhui, whose register states them).

Idempotent: a site already present in an entry is not duplicated.

Usage: uv run --project .. python -I build_shandong_shengbao.py [--prefix 3701] [--dry-run]
"""
import json, re, glob, pathlib, collections, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
WIKI = ROOT / "tools" / "_corpus" / "_corpus" / "wiki"
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "tools" / "_corpus" / "_index"
SRC_URL = "https://zh.wikipedia.org/wiki/山东省文物保护单位"
LEVEL = "山东省文物保护单位"

args = sys.argv[1:]
DRY = "--dry-run" in args
PREFIX = args[args.index("--prefix") + 1] if "--prefix" in args else ""

GROUP = re.compile(r"^\|\s*group\d*\s*=\s*(.*)$")
ITEM = re.compile(r"^\*\s*\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")
DISMAB = re.compile(r"\s*[（(]([^)）]*)[）)]\s*$")


def parse_group(raw: str) -> tuple[str, str]:
    """`[[市中区 (济南市)|市中区]]` -> ('市中区', '济南市'); `[[历下区]]` -> ('历下区','')."""
    m = re.match(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]", raw.strip())
    if not m:
        return "", ""
    target = m.group(1).strip()
    display = (m.group(2) or target).strip()
    dm = DISMAB.search(target)
    return display, (dm.group(1) if dm else "")


def parse_template(path: pathlib.Path) -> dict[str, list[str]]:
    """county display name -> [site names], keyed with the disambiguation city."""
    out: dict[tuple, list[str]] = {}
    cur = None
    for ln in path.read_text(encoding="utf-8").splitlines():
        g = GROUP.match(ln)
        if g:
            name, hint = parse_group(g.group(1))
            cur = (name, hint)
            out.setdefault(cur, [])
            continue
        if cur:
            it = ITEM.match(ln)
            if it:
                out[cur].append((it.group(2) or it.group(1)).strip())
    return out


# name -> [(adcode, parent-name)] built from the generated entries
entries = {}
for f in glob.glob(str(PLACES / "37*.json")):
    d = json.load(open(f, encoding="utf-8"))
    entries[d["adcode"]] = d
name2ad = collections.defaultdict(list)
for ad, d in entries.items():
    name2ad[d["name"]].append(ad)
cityname = {ad: d["name"] for ad, d in entries.items() if d.get("level") == "city"}


def resolve(display: str, hint: str) -> str | None:
    cands = name2ad.get(display, [])
    if len(cands) == 1:
        return cands[0]
    if len(cands) > 1 and hint:
        for ad in cands:
            parent = cityname.get(ad[:4] + "00", "")
            if parent and (hint in parent or parent in hint):
                return ad
    return cands[0] if cands else None


reg = collections.defaultdict(list)   # adcode -> [(name, where)]
unresolved = []
for tpl in sorted(WIKI.glob("Template_*境内的山东省文物保护单位.wiki")):
    for (display, hint), sites in parse_template(tpl).items():
        ad = resolve(display, hint)
        if ad is None:
            unresolved.append(f"{display}（{hint}）")
            continue
        for s in sites:
            reg[ad].append((s, display))

# write the index
INDEX.mkdir(parents=True, exist_ok=True)
(INDEX / "shandong_shengbao_by_county.json").write_text(
    json.dumps({k: [{"name": n, "where": w} for n, w in v] for k, v in reg.items()},
               ensure_ascii=False, indent=1), encoding="utf-8")

added = touched = 0
for ad, sites in sorted(reg.items()):
    if PREFIX and not ad.startswith(PREFIX):
        continue
    p = PLACES / f"{ad}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    have = {s["name"] for s in d.get("sights", [])}
    new = []
    for name, where in sites:
        if name in have:
            continue
        new.append({"name": name, "level": LEVEL, "where": where,
                    "desc": "", "source": SRC_URL})
        have.add(name)
    if new:
        d.setdefault("sights", []).extend(new)
        added += len(new); touched += 1
    # ensure the register is cited whenever the entry carries provincial sites
    if any(s.get("level") == LEVEL for s in d.get("sights", [])):
        changed = bool(new)
        srcs = d.setdefault("sources", [])
        if not any(s.get("url") == SRC_URL for s in srcs):
            srcs.append({"title": "山东省文物保护单位 — 维基百科",
                         "url": SRC_URL,
                         "publisher": "维基百科（中文）",
                         "accessed": "2026-10-13", "tier": "S2"})
            changed = True
        if d.get("status") != "草稿":
            d["status"] = "草稿"; changed = True
        d["updated"] = "2026-10-13"
        if changed and not DRY:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not DRY:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(f"{'[DRY] ' if DRY else ''}{'prefix='+PREFIX if PREFIX else 'ALL'}: "
      f"新增省保 {added} 条，涉及 {touched} 个区县；索引覆盖 {len(reg)} 个 adcode")
if unresolved:
    print(f"未解析的组名（{len(unresolved)}）:", unresolved)
