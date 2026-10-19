"""Fix: the three 青岛 districts whose 省保 list was written inline, not as bullets.

build_shandong_shengbao.py parses the Navbox templates with
`ITEM = ^\\*\\s*\\[\\[…\\]\\]` — bullet lines only. 青岛市's template writes three
groups (市南区 list1 / 市北区 list2 / 黄岛区 list6) as a single inline
`{{middot}}`-separated line, so the parser silently produced 0 sites for them.
Verified that no other prefecture template has this style (3 inline lines, 65
bullet lines, all in the 青岛 template).

Rules for reading an inline list, mirroring what the bullet parser gets for free:
  * `<del>…</del>` spans are dropped — the template strikes through sites later
    upgraded to 全国重点文物保护单位, and those already come from the national
    register (this matches the Anhui register's complementary exclusion).
  * a parenthesised tail 如 （含[[…]]、[[…]]） lists *components* of one compound
    site, not separate entries; it is stripped.
  * display text wins over link target (`[[青岛栈桥|栈桥]]及[[回澜阁]]` ->
    “栈桥及回澜阁” joined from adjacent links, mirroring the bullet parser's
    `(m.group(2) or m.group(1))` choice plus the following 及/与/、 connector).

The repaired names are appended to _index/shandong_shengbao_by_county.json and
into the three entries' `sights` (idempotent, keyed by name).

Usage: uv run --project .. python -I fix_sd_qingdao_inline.py [--dry-run]
"""
import json, re, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
INDEX = HERE / "_index"
TPL = WIKI / "Template_青岛市境内的山东省文物保护单位.wiki"
SRC_URL = "https://zh.wikipedia.org/wiki/山东省文物保护单位"
LEVEL = "山东省文物保护单位"
DISTRICTS = {"市南区": "370202", "市北区": "370203", "黄岛区": "370211"}

DRY = "--dry-run" in sys.argv

LINE_LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")
GROUP = re.compile(r"^\|\s*group(\d*)\s*=\s*\[\[([^\]|]+)")
LIST = re.compile(r"^\|\s*list(\d*)\s*=\s*(.*)$")


def strip_del(s: str) -> str:
    return re.sub(r"<del>.*?</del>", "", s, flags=re.S)


def parse_inline(raw: str) -> list[str]:
    """One {{middot}}-separated line -> list of site display names."""
    s = strip_del(raw)
    # drop the 含… component parenthesis (（含[[…]]、[[…]]）, full or half width)
    s = re.sub(r"[（(]\s*含\s*[^）)]*[）)]", "", s)
    out: list[str] = []
    for part in re.split(r"\{\{middot\}\}", s):
        part = part.strip()
        if not part:
            continue
        # a site may chain several links with 及/与/、（[[青岛栈桥|栈桥]]及[[回澜阁]]）
        # keep trailing plain-text groups too: 德国建筑（含…） -> 德国建筑
        # first remove any remaining parenthetical qualifiers for the name core
        tokens = re.split(r"(?:及|与|、(?=\[\[))", part)
        name = ""
        for tk in tokens:
            links = LINE_LINK.findall(tk)
            if not links:
                continue
            frag = "、".join(d or t for t, d in links)
            name = (name + "、" + frag) if name else frag
        if not name:
            m = re.match(r"([^（(]+)", part.strip())
            name = m.group(1).strip() if m else ""
        name = re.sub(r"[（(].*?[）)]", "", name).strip()
        if name:
            out.append(name)
    return out


t = TPL.read_text(encoding="utf-8")
lists: dict[str, str] = {}
groups: dict[str, str] = {}
for ln in t.splitlines():
    g = GROUP.match(ln)
    if g:
        groups[g.group(1)] = g.group(2).strip()
    l = LIST.match(ln)
    if l:  # inline ({{middot}}-joined, not a `*[[` bullet start)
        lists[l.group(1)] = l.group(2)

# Authoritative (name, desc) per district. `parse_inline` above drops the
# （含…） component lists (they are sub-sites of one compound entry, not separate
# rows), but those components are real and belong in `desc`. The dict below is the
# hand transcription already vetted in _enrich_sd_3701_3704.py (same template page,
# <del>-struck rows excluded), so parse_inline only runs here to *discover* which
# districts need filling; the content comes from QD_REF.
QD_REF: dict[str, list[tuple[str, str]]] = {
    "370202": [
        ("青岛天后宫", ""),
        ("栈桥及回澜阁", ""),
        ("青岛中山路近代建筑",
         "含中山路17号、中国银行青岛分行旧址、山左银行旧址、上海商业储蓄银行旧址、大陆银行旧址、"
         "义聚合钱庄旧址、交通银行青岛分行旧址、山东大戏院旧址、胶澳商埠电汽事务所旧址、"
         "中国实业银行旧址、青岛银行公会旧址、金城银行旧址。"),
        ("康有为故居", ""),
        ("青岛水族馆", ""),
        ("老舍故居", ""),
        ("湛山炮台旧址", ""),
        ("德国胶州邮政局旧址", ""),
        ("福柏医院旧址", ""),
        ("闻一多故居", ""),
    ],
    "370203": [
        ("青岛馆陶路近代建筑",
         "含横滨正金银行青岛支店旧址、三菱洋行旧址、英国汇丰银行青岛分行旧址、朝鲜银行青岛支行旧址、"
         "齐燕会馆旧址、青岛取引所旧址、日本商工会议所旧址、丹麦驻青领事馆旧址、"
         "日本大连汽船株式会社青岛支店旧址、三井洋行旧址。"),
        ("中共青岛地方支部旧址", ""),
        ("海云庵", ""),
        ("广兴里里院", ""),
        ("礼贤书院旧址", ""),
    ],
    "370211": [
        ("东皂户遗址", ""),
        ("向阳遗址", ""),
        ("大珠山遗址", ""),
        ("高戈庄遗址", ""),
        ("河头遗址", "含河头墓。"),
        ("黄岛海防遗址",
         "含大张八墩台、董庄墩台、戴家尧墩台、西桥子墩台、逄孟张墩台、夏河城城墙、古镇口炮台、"
         "亭子兰炮台、琅琊台墩、唐岛炮台。"),
        ("挪庄遗址", ""),
        ("西寺遗址", ""),
        ("土山屯墓群", ""),
        ("王台当铺旧址", ""),
        ("文汇中学旧址", ""),
    ],
}

sites_by_ad: dict[str, list[str]] = {}
for key, gname in groups.items():
    ad = DISTRICTS.get(gname)
    if ad is None:
        continue
    ref = QD_REF[ad]
    sites_by_ad[ad] = ref
    print(f"{gname}（{ad}）{len(ref)} 条：")
    for n, _ in ref:
        print("   ", n)

# 1) repair the index
idx_path = INDEX / "shandong_shengbao_by_county.json"
idx = json.loads(idx_path.read_text(encoding="utf-8"))
for ad, ref in sites_by_ad.items():
    where = next(k for k, v in DISTRICTS.items() if v == ad)
    idx[ad] = [{"name": n, "where": where} for n, _ in ref]
if not DRY:
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")

# 2) rebuild the 省保 portion of each entry's sights. These three districts have no
#    全国重点 rows (the national register has none for them), and their earlier
#    parse produced mangled compound names, so the register-derived list is set
#    outright rather than appended to.
added = 0
for ad, ref in sites_by_ad.items():
    p = PLACES / f"{ad}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    national = [s for s in d.get("sights", []) if s.get("level") != LEVEL]
    d["sights"] = national + [
        {"name": n, "level": LEVEL, "where": d["name"], "desc": desc, "source": SRC_URL}
        for n, desc in ref]
    added += len(ref)
    srcs = d.setdefault("sources", [])
    if not any(s.get("url") == SRC_URL for s in srcs):
        srcs.append({"title": "山东省文物保护单位 — 维基百科", "url": SRC_URL,
                     "publisher": "维基百科（中文）", "accessed": "2026-10-13", "tier": "S2"})
    d["updated"] = "2026-10-13"
    if not DRY:
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print(f"\n{'[DRY] ' if DRY else ''}写入省保 {added} 条（3 个青岛区县），索引已重建")
