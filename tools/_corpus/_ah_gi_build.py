"""安徽地理标志产品 -> foods 提案。前缀直接匹配；未匹配者用本县/父市语料锚定。

两张登记表均为全国性，山东一役已缓存（_index/shandong_geoindication.wiki 实为
《中国地理标志产品保护列表》全表，shandong_agri_… 为农业部全表），此处取安徽节。
"""
import json, pathlib, re
from zhconv import convert

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREFIX = "34"


def section(path: pathlib.Path, prov: str) -> str:
    """取登记表中该省的一节正文。

      - 知识产权局表：`===[[安徽省]]（26项）===` 起，到下一个省级标题止
      - 农业部表：`*[[安徽省]]` 起，到下一个 `*[[省]]` 止（产品为 `**` 缩进）
    """
    t = path.read_text(encoding="utf-8")
    m = re.search(r"^===+\[\[" + re.escape(prov) + r"\]\][^=]*===+", t, re.M)
    if m:
        rest = t[m.end():]
        nxt = re.search(r"^===+\[\[[^\]]*(省|市|自治区|特别行政区)\]\]", rest, re.M)
        return rest[:nxt.start()] if nxt else rest
    m = re.search(r"^\*\[\[" + re.escape(prov) + r"\]\]\s*$", t, re.M)
    if not m:
        return ""
    rest = t[m.end():]
    nxt = re.search(r"^\*\[\[[^\]]*(省|市|自治区|特别行政区)\]\]\s*$", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def items_of(sec: str, prov: str):
    out = []
    for line in sec.splitlines():
        if not line.lstrip().startswith("*"):
            continue
        yr = re.search(r"（(\d{4})年", line)
        for nm in re.findall(r"\[\[([^\]|]+)\]\]", line):
            if nm != prov:
                out.append((nm, yr.group(1) if yr else ""))
    return out


E = {}
for f in (ROOT / "data/places").glob(f"{PREFIX}*.json"):
    d = json.loads(f.read_text(encoding="utf-8"))
    E[d["adcode"]] = d


def corpus(nm: str) -> str:
    for p in (HERE / "_corpus/wiki" / f"{nm}.txt", HERE / "wiki2" / f"{nm}.md"):
        if p.exists():
            return convert(p.read_text(encoding="utf-8"), "zh-hans")
    return ""


CACHE = {}


def ctx(ad: str) -> str:
    if ad in CACHE:
        return CACHE[ad]
    d = E[ad]
    txt = corpus(d["name"])
    if d.get("parent"):
        pf = ROOT / f"data/places/{d['parent']}.json"
        if pf.exists():
            txt += "\n" + corpus(json.loads(pf.read_text(encoding="utf-8"))["name"])
    CACHE[ad] = txt
    return txt


def build(reg_path: pathlib.Path, prov: str, out_name: str,
          nonfood: set[str] = frozenset(), manual: dict[str, str] | None = None) -> None:
    sec = section(reg_path, prov)
    items = items_of(sec, prov)
    prop, unmatched = {}, []
    for prod, yr in items:
        if prod in nonfood:
            continue
        ad = (manual or {}).get(prod)
        if not ad:
            for a, d in E.items():                   # 1) 前缀直接匹配
                stem = re.sub(r"(市|区|县|自治县)$", "", d["name"])
                if len(stem) < 2:
                    stem = d["name"]
                if prod.startswith(stem):
                    ad = a
                    break
        if not ad:                                   # 2) 语料锚定：仅当唯一一条提及
            hits = [a for a in E if prod in ctx(a)]
            if len(hits) == 1:
                ad = hits[0]
            else:
                unmatched.append((prod, yr, len(hits)))
        if ad:
            prop.setdefault(ad, []).append({"name": prod, "year": yr})
    (HERE / out_name).write_text(json.dumps(prop, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    print(f"=== {reg_path.name} 安徽节：{len(items)} 项产品 -> {len(prop)} 个条目 ===")
    for a, v in sorted(prop.items()):
        print(f"  {a} {E[a]['name']:12} {[x['name'] for x in v]}")
    print(f"  未匹配 {len(unmatched)}：")
    for p, y, n in unmatched:
        print(f"    {p} {y}  语料命中 {n}")


# 非饮食的地理标志产品：灵璧石是观赏石、霍邱柳编是编织工艺，均非「特色饮食」
NONFOOD = {"灵璧石", "霍邱柳编"}
# 语料锚定失败但依据明确的两条：
#   - 滁菊：滁州市条目语料自述「滁菊是中国地理标志产品」（多县经父市语料都命中，故唯一锚定失败）
#   - 天柱山瓜篓籽：登记表与语料均未指明产地，天柱山→潜山只是推断，宁缺毋滥，不收
MANUAL = {"滁菊": "341100"}
build(HERE / "_index/shandong_geoindication.wiki", "安徽省", "_ah_gi_proposal.json",
      NONFOOD, MANUAL)
build(HERE / "_index/shandong_agri_geoindication.wiki", "安徽省", "_ah_gi2_proposal.json",
      NONFOOD, MANUAL)
