# -*- coding: utf-8 -*-
"""Audit 14 (山西) / 34 (安徽): classify each gap entry as fill / crawl / skip.

Field semantics follow docs/数据规范.md:
  layout  = 城市布局：地形、水系、城区结构、交通枢纽   (地理/地形/水文/交通/城市建设)
  customs = 风土人情：方言、民俗、节庆、饮食
  climate = 气候对象
  people  = 历史名人数组 ; foods = 特色饮食数组 ; timeline = 历史变迁

Corpus layout differs by province:
  - Anhui  : tools/_corpus/_corpus/wiki_cn/{adcode}_{name}.txt
  - Shanxi : tools/_corpus/_corpus/wiki/{name}.txt  (+ "{name} (地级市)" disambiguations)
Resolution order matters: several Shanxi exact-name files are disambiguation pages
(城区.txt = 城乡规划概念, 矿区.txt = 列表, 郊区.txt = 铜陵市郊区), so an adcode reference
inside an article outranks a bare name match.

The 41 (河南) baseline sources district-level climate from the parent prefecture article
(管城/金水/上街/惠济 share identical 郑州市 climate values), so a parent-article climate
tier is applied and flagged in `climate_from`.
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PLACES = ROOT / "data" / "places"
CORPUS = ROOT / "tools" / "_corpus" / "_corpus"
WIKI = CORPUS / "wiki"
WIKI_CN = CORPUS / "wiki_cn"

# ---------------------------------------------------------------- section maps
# Heading set + in-body keyword set per field.  Calibrated against the 41 (河南)
# baseline corpus: precision ~99%, recall 42-99% (recall is capped by what the
# corpus actually holds — the 41 baseline itself drew district customs/people/foods
# partly from topic articles that are not in this corpus).
FIELD_PATS = {
    "climate": (
        r"^(地理|自然地理|地理环境|气候|地形|自然资源|位置境域|水文)$",
        r"气温|降水|气候|无霜期|日照|季风|℃",
    ),
    # 城市布局：地形、水系、城区结构、交通枢纽 (NOT a 名胜古迹 list)
    "layout": (
        r"^(地理|自然地理|地理环境|地形|水文|城市建设|城市布局|社会事业|交通|位置境域)$",
        r"地势|地形|海拔|河流|水系|平原|丘陵|盆地|水库|山脉|公里|千米|米|铁路|公路|机场|地铁|枢纽|城区|街道|街区|建成区",
    ),
    # 风土人情：方言、民俗、节庆、饮食。  人口/民族 sections count only when the body
    # itself carries folk markers (回族聚居、习俗…), not for a bare 常住人口 paragraph.
    "customs": (
        r"^(民俗|风俗|风俗民情|文化|方言|艺术|社會|社会|宗教|非物质文化遗产|风土人情|人口|人口民族|民族)$",
        r"民俗|方言|庙会|曲艺|非物质文化遗产|风俗|信仰|晋剧|黄梅戏|庐剧|回族|伊斯兰|清真|节庆|习俗|宗教|剪纸|秧歌|梆子",
    ),
    "people": (
        r"^(名人|著名人物|人物|著名人士|名人录|历代名人|历史人物|知名人物)$",
        r"出生于|籍贯|人）|人，|著名[^。]{0,4}家|将军|进士|革命|烈士",
    ),
    "foods": (
        r"^(小吃|风味小吃|特产|名产|美食|名吃|饮食|名优特产|地方特产|特色小吃)$",
        r"名吃|风味小吃|传统小吃|著名特产|地方特产|特色美食|中国地理标志|小吃|特产|菜肴|美食",
    ),
    "timeline": (
        r"^(历史|歷史|历史沿革|建置沿革|隶属变迁|县域变迁|行政区划沿革|建置区划)$",
        r"[元明清唐宋秦汉]|置|设|改|废|升|隶属|辖|年",
    ),
}
CLIMATE_TYPES = r"(温带|亚热带|暖温带|中温带|北亚热带|季风气候|大陆性气候)"


def is_place_article(p: pathlib.Path) -> bool:
    """A real place article carries an infobox or a PRC-admin reference.  A pure
    disambiguation page carries neither (城区.txt = 城乡规划概念, 矿区.txt = 列表,
    410102_中原区.txt = 三字区名消歧义).  A {{Dablink}}/{{Redirect}} hatnote on a real
    article (高平市, 朔州市) must NOT be mistaken for one."""
    head = p.read_text(encoding="utf-8", errors="ignore")[:3000]
    return bool(re.search(r"\{\{\s*Infobox", head) or re.search(r"PRC admin/(ref sgc|children)", head))


# ---------------------------------------------------------------- corpus index
def build_index():
    by_ad: dict[str, list[pathlib.Path]] = {}
    by_stem: dict[str, list[pathlib.Path]] = {}
    files: list[pathlib.Path] = []
    for d in (WIKI, WIKI_CN):
        if not d.exists():
            continue
        for p in list(d.glob("*.txt")) + list(d.glob("*.wiki")):
            if p.name.startswith("Template"):
                continue
            files.append(p)
            by_stem.setdefault(p.stem, []).append(p)
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(r"PRC admin/ref sgc\|(\d\d/\d\d/\d\d)", txt):
                by_ad.setdefault(m.group(1).replace("/", ""), []).append(p)
    return by_ad, by_stem, files


def has_adcode_ref(p: pathlib.Path, adcode: str) -> bool:
    txt = p.read_text(encoding="utf-8", errors="ignore")
    return bool(re.search(r"PRC admin/(ref sgc|children)\|" +
                          adcode[:2] + "/" + adcode[2:4] + "/" + adcode[4:6], txt))


def resolve(adcode: str, name: str, by_ad, by_stem, files):
    """Pick the best corpus file for a place.

    Rank: (1) real place article carrying this adcode's PRC-admin reference — this
    disambiguates same-name districts (140311 郊区 = 阳泉, not 铜陵); (2) real place
    article; (3) anything else.  Ties break on file size (a parallel crawl may add an
    adcode-prefixed copy of the same stub)."""
    cands: list[pathlib.Path] = []
    cands += sorted(WIKI_CN.glob(f"{adcode}_*.txt"))
    cands += by_ad.get(adcode, [])
    cands += by_stem.get(name, [])
    cands += [q for q in files if q.stem.startswith(name + " (")]
    if not cands:
        return None

    def rank(p: pathlib.Path):
        real = is_place_article(p)
        exact = real and has_adcode_ref(p, adcode)
        return (exact, real, p.stat().st_size)

    return max(cands, key=rank)


# ------------------------------------------------------------- section parsing
def strip_tables(txt: str) -> str:
    keep, in_table = [], False
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("{|"):
            in_table = True
            continue
        if in_table:
            if s.startswith("|}"):
                in_table = False
            continue
        keep.append(line)
    return "\n".join(keep)


def section_bodies(txt: str) -> dict[str, str]:
    out: dict[str, str] = {}
    parts = re.split(r"^(=+)\s*([^=]+?)\s*=+\s*$", txt, flags=re.M)
    order: list[str] = []
    i = 1
    while i + 2 <= len(parts):
        eq, title, body = parts[i], parts[i + 1], parts[i + 2]
        lvl = len(eq)
        if lvl == 2:
            out[title.strip()] = out.get(title.strip(), "") + body
            order.append(title.strip())
        elif lvl >= 3 and order:
            out[order[-1]] = out.get(order[-1], "") + body
        i += 3
    return out


def classify(missing, txt, secmap) -> set:
    body = strip_tables(txt)
    fillable: set = set()
    for f in missing:
        if f == "summary":
            if len(body.split("==")[0].strip()) > 200:
                fillable.add("summary")
            continue
        if f == "stats":
            if re.search(r"\|\s*(area|pop|GDP|population_total|面积|人口|常住人口|人口_total)\s*=", txt) \
               or re.search(r"常住人口为?\s*[\d,]", body) \
               or re.search(r"总面积[为达]?\s*[\d,]", body):
                fillable.add("stats")
            continue
        hp, ip = FIELD_PATS[f]
        for t, b in secmap.items():
            if re.search(hp, t) and len(b.strip()) > 120 and re.search(ip, b):
                fillable.add(f)
                break
        if f not in fillable and re.search(ip, body):
            fillable.add(f)
        if f not in fillable and f == "climate":
            if re.search(r"\|\s*climate\s*=\s*[^\s|}\n]", txt):
                fillable.add("climate")
    return fillable


def parent_has(pref_path, field: str) -> bool:
    if not pref_path or not pref_path.exists():
        return False
    txt = pref_path.read_text(encoding="utf-8", errors="ignore")
    if field == "climate":
        return bool(re.search(CLIMATE_TYPES, txt)) and "气候" in txt
    return field in classify([field], txt, section_bodies(txt))


# ------------------------------------------------------------------- baseline
def baseline(prov: str) -> dict:
    files = sorted(PLACES.glob(f"{prov}*.json"))
    n = len(files)
    acc = {k: 0 for k in ["summary", "timeline", "layout", "customs", "climate", "people", "foods"]}
    stats = 0
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        for k in acc:
            if o.get(k):
                acc[k] += 1
        stats += len(o.get("stats") or {})
    out = {k: round(100.0 * v / n, 1) for k, v in acc.items()}
    out["stats"] = round(stats / n, 2)
    out["stats_avg_keys"] = round(stats / n, 2)
    return out


# ------------------------------------------------------------ self-test vs 41
def self_test(by_ad, by_stem, files) -> None:
    """Recall check: for 41 entries whose field IS present, does the classifier find
    it in that entry's own corpus?  Low recall => classifier too strict."""
    hits = Counter()
    tot = Counter()
    for p in sorted(PLACES.glob("41*.json")):
        o = json.loads(p.read_text(encoding="utf-8"))
        art = resolve(o["adcode"], o["name"], by_ad, by_stem, files)
        if art is None:
            continue
        txt = art.read_text(encoding="utf-8", errors="ignore")
        sec = section_bodies(txt)
        for f in ["climate", "layout", "customs", "timeline", "people", "foods"]:
            if not o.get(f):
                continue
            tot[f] += 1
            if f in classify([f], txt, sec):
                hits[f] += 1
    print("self-test recall on 41 (own corpus only):")
    for f in ["climate", "layout", "customs", "timeline", "people", "foods"]:
        if tot[f]:
            print(f"   {f:9} {hits[f]}/{tot[f]} = {100*hits[f]//tot[f]}%")


# ---------------------------------------------------------------------- main
def main() -> None:
    by_ad, by_stem, files = build_index()
    base = baseline("41")
    if "--selftest" in sys.argv:
        self_test(by_ad, by_stem, files)
        return

    report = {}
    for prov, fname in [("14", "_audit_14.json"), ("34", "_audit_34.json")]:
        entries = []
        for p in sorted(PLACES.glob(f"{prov}*.json")):
            o = json.loads(p.read_text(encoding="utf-8"))
            ad = o["adcode"]
            miss = []
            if not (o.get("summary") or "").strip():
                miss.append("summary")
            if len(o.get("stats") or {}) < 5:
                miss.append("stats")
            for f, key in [("climate", "climate"), ("layout", "layout"), ("customs", "customs")]:
                if not o.get(key):
                    miss.append(f)
            for f, key in [("timeline", "timeline"), ("people", "people"), ("foods", "foods")]:
                if not o.get(key):
                    miss.append(f)
            if not miss:
                continue

            art = resolve(ad, o["name"], by_ad, by_stem, files)
            txt = art.read_text(encoding="utf-8", errors="ignore") if art else ""
            cb = art.stat().st_size if art else 0
            g = {"adcode": ad, "name": o["name"], "missing": miss,
                 "stats_keys": len(o.get("stats") or {}), "corpus_bytes": cb,
                 "images": len(o.get("images") or [])}

            pref = resolve(o.get("parent", ""), "", by_ad, by_stem, files) if o.get("parent") else None

            if cb < 1500:
                g["action"] = "crawl"
                if art is None:
                    note = "语料缺失，需重抓；需探测正确维基条目名"
                else:
                    stem = re.sub(r"^\d{6}_", "", art.stem)  # strip a parallel-crawl adcode prefix
                    if not is_place_article(art):
                        note = "语料为消歧义/非本条目页，需重抓"
                        note += f"；正确条目名：{stem}" if stem != o["name"] \
                                else f"；需探测「{o['name']}」的正确条目名"
                    else:
                        note = "语料为存根（<1.5KB），需重抓补齐"
                        if stem != o["name"]:
                            note += f"；正确条目名：{stem}"
                g["note"] = note
                entries.append(g)
                continue

            fillable = classify(miss, txt, section_bodies(txt))
            # Parent-prefecture tier.  The 41 (河南) baseline sourced district-level
            # climate/customs/foods from the prefecture article (e.g. 410202 龙亭区
            # customs cites 开封市).  These are region-level properties, so borrowing
            # them is safe; each borrowed field is flagged in `parent_sourced`.
            # `people` is deliberately NOT borrowed — attributing a prefecture's 名人
            # to one district risks 寄籍 (see project memory); it is surfaced as a hint
            # in the note instead, for a human to verify the person's actual 籍贯.
            parent_sourced = []
            for f in ("climate", "customs", "foods"):
                if f in miss and f not in fillable and parent_has(pref, f):
                    fillable.add(f)
                    parent_sourced.append(f)
            if parent_sourced:
                g["parent_sourced"] = parent_sourced
            if "people" in miss and "people" not in fillable and parent_has(pref, "people"):
                g["people_hint"] = "上级市条目有名人段，归属需核籍贯（防寄籍）"

            unfilled = [f for f in miss if f not in fillable]
            if not unfilled:
                g["action"] = "fill"
                g["note"] = "语料有据，字典可补"
            elif not fillable:
                g["action"] = "skip"
                g["note"] = "语料虽在，但确无对应内容，如实跳过"
            else:
                g["action"] = "fill"
                g["note"] = "部分可补: " + ",".join(sorted(fillable)) + "；语料无据: " + ",".join(unfilled)
            entries.append(g)

        report[prov] = entries
        out = {"41基准": base, "基准": base, "entries": entries}
        (ROOT / "tools" / "_corpus" / fname).write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- summary
    for prov, entries in report.items():
        c = Counter(e["action"] for e in entries)
        fm, ff, own, psrc = Counter(), Counter(), Counter(), Counter()
        for e in entries:
            if e["action"] != "fill":
                for f in e["missing"]:
                    fm[f] += 1
                continue
            note = e["note"]
            if note.startswith("部分可补"):
                own_fields = note.split("部分可补: ")[1].split("；")[0].split(",")
            else:
                own_fields = [f for f in e["missing"] if f not in ("summary", "stats")]
            for f in e["missing"]:
                fm[f] += 1
                if f in ("summary", "stats"):
                    continue
                if f in own_fields:
                    ff[f] += 1
                    own[f] += 1
                else:
                    psrc[f] += 1
        print(f"== {prov}  {len(entries)} 缺口条目  fill={c['fill']} crawl={c['crawl']} skip={c['skip']}")
        print(f"   缺字段合计: {dict(fm)}")
        print(f"   fill 本条目语料可补: {dict(own)}")
        print(f"   fill 上级市条目可补: {dict(psrc)}")
    print("\n基准(41):", json.dumps(base, ensure_ascii=False))


if __name__ == "__main__":
    main()
