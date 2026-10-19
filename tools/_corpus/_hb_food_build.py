"""Category:湖北小吃/鄂菜 菜品 -> foods 提案。仅收「菜名或首段明确点名某市县」者。"""
import json, pathlib, re
from zhconv import convert

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
F = json.loads((HERE / "_hb_food_articles.json").read_text(encoding="utf-8"))
E = {}
for f in (ROOT / "data/places").glob("42*.json"):
    d = json.loads(f.read_text(encoding="utf-8"))
    E[d["adcode"]] = d


def stem(nm):
    s = re.sub(r"(市|区|县|自治县|自治州|林区|州)$", "", nm)
    return s if len(s) >= 2 else nm


# 非菜品条目：襄阳小吃是「街头饮食文化」概念条（类比鲁菜）；四季美是汤包铺字号而非菜名
EXCLUDE = {"襄阳小吃", "四季美"}

# 菜品名词，用于判断地名后是否紧接着说「这是当地什么吃食」
FOODNOUN = (r"(小吃|名吃|特产|特色食品|风味小吃|面食|点心|早点|饮食|食品"
            r"|菜|面|粉|糕|饼|饺|汤|酒|茶)")
ORIGIN = r"(产于|起源|发源|源自|出自|原产|来自)"


def is_origin_of(s: str, base: str, ex: str) -> bool:
    """该地是否**产地**，而非仅仅被提及。

    三条正据，任一成立即可：
      1. 地名就在菜名里（牛肉炒豆丝 -> 黄陂）
      2. 首段有产地动词：「起源于中国湖北省恩施州」「产于…」
      3. 地名后紧跟「的<吃食>」或极短的修饰再接吃食：「武汉的特色早点」「武汉地方性小吃」
    关键是别让「提及」冒充「产地」：
      - 热干面条目「荊州沙市的熱乾麵芝麻醬會…」只是说当地变体口味 -> 不该挂到荆州
      - 面窝条目「武汉人称它为面窝，而沙市则称"油香"」只是提到沙市的叫法 -> 不该挂到沙市
      - 掉渣饼条目「祖籍…恩施的…姑娘于武汉发明」是祖籍+异地发明 -> 恩施、武汉都不该挂
    """
    if s in base:
        return True
    if re.search(ORIGIN + r"[^。]{0,15}" + re.escape(s), ex):
        return True
    # 地名后紧跟**本菜自己的名字**，是在说当地变体，不是说产地：
    #   热干面条目「荊州沙市的熱乾麵芝麻醬會…」-> 沙市只是变体口味，不该挂热干面
    if re.search(re.escape(s) + r"[^。]{0,6}" + re.escape(base), ex):
        return False
    for m in re.finditer(re.escape(s) + r"(的[^。]{0,8}|[^。]{0,4})" + FOODNOUN, ex):
        # 祖籍/原籍他处的，即便后面接了吃食也不收
        if not re.search(r"(祖籍|原籍|籍贯|籍貫)[^。]{0,12}" + re.escape(s), ex[:m.start() + len(s)]):
            return True
    return False


prop = {}
for dish, raw in sorted(F.items()):
    if dish in EXCLUDE:
        continue
    ex = convert(raw, "zh-hans")
    base = re.sub(r"\s*[（(].*?[）)]", "", dish)
    for ad, d in E.items():
        if d.get("level") == "province":
            continue
        if is_origin_of(stem(d["name"]), base, ex):
            prop.setdefault(ad, []).append({"name": dish, "ex": ex[:200]})

(HERE / "_hb_food_proposal.json").write_text(
    json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
print("匹配条目", len(prop))
for ad, v in sorted(prop.items()):
    print(f"\n{ad} {E[ad]['name']}")
    for x in v:
        print(f"    {x['name']:14} | {x['ex'][:100]}")
