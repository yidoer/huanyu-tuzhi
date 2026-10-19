"""Category:安徽小吃/徽菜 菜品 -> foods 提案。仅收「菜名或首段明确点名某市县」者。"""
import json, pathlib, re
from zhconv import convert

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
F = json.loads((HERE / "_ah_food_articles.json").read_text(encoding="utf-8"))
E = {}
for f in (ROOT / "data/places").glob("34*.json"):  # 安徽前缀 34（原误写 42，是湖北残留）
    d = json.loads(f.read_text(encoding="utf-8"))
    E[d["adcode"]] = d


def stem(nm):
    s = re.sub(r"(市|区|县|自治县|自治州|林区|州)$", "", nm)
    return s if len(s) >= 2 else nm


# 概念条：徽菜是菜系（类比鲁菜），不能作为一道菜挂给任何市县
EXCLUDE = {"徽菜"}

# 人工剔除（宁可少收）：(adcode, 菜名) -> 理由
DROP = {
    ("341004", "徽州状元饭"): "首段说「来自徽州」，指历史徽州府（今黄山市+绩溪+婺源），不等于现代徽州区",
    ("341004", "頂市酥"):     "首段说「安徽省徽州府」，历史府域，挂给徽州区是张冠李戴",
    ("341702", "池州小粑"):   "贵池区已有同菜的另一名「贵池小粑」，再去重名条是重复",
    ("341003", "黃山綠牡丹"): "菜名里的「黄山」指黄山地区，实产歙县大谷运，歙县条目已有该茶，黄山区不得同名沾光",
    ("341003", "黄山毛峰"):   "「产于…黄山之中」是山岳泛指，未点名黄山区；歙县、徽州区条目已有该茶",
    ("341022", "黄山马蹄鳖"): "「模式产地为安徽休宁县」是物种新种描述的术语，不是菜品产地",
    ("341000", "黄山马蹄鳖"): "「分布于…安徽南部黄山地区」是黄山地域泛指（且是物种条目而非菜品），黄山地区不等于黄山市",
    ("341003", "黄山马蹄鳖"): "同上，「黄山地区」泛指不等于黄山区；菜名里的「黄山」只是山名前缀",
    ("341004", "蟹壳黄"):     "「选用徽州梅干菜」是配料提及，不是徽州区的吃食；黄山市（屯溪）蟹壳黄是浙沪皖共有品的当地变体",
    ("340100", "合肥四大名点"): "合肥市已有「麻饼、烘糕、寸金、白切片」即四大名点本体，再加同义条目是重复",
    ("340100", "烘糕"):       "首段自认「合肥四大名点当中的一员」，合并条目已覆盖，单独再加是重复",
}

# 机械规则够不到、但首段明确点名产地的补收：(adcode, 菜名) -> 首段依据
ADD = {
    ("340828", "神仙豆腐"): "首段列举「广西桂林、贵州石阡、安徽岳西、江西…的特产食品」，岳西县精确点名",
    ("341000", "蟹壳黄"):   "「安徽省黄山市（屯溪）的蟹壳黄烧饼属于徽州风味」——省/市级泛指只收精确市县",
    ("341002", "蟹壳黄"):   "同上，屯溪区被精确点名",
}

# 菜品名词，用于判断地名后是否紧接着说「这是当地什么吃食」
FOODNOUN = (r"(小吃|名吃|特产|特色食品|风味小吃|面食|点心|早点|饮食|食品"
            r"|菜|面|粉|糕|饼|饺|汤|酒|茶)")
ORIGIN = r"(产地为|产于|出产于|起源|发源|源自|出自|原产|来自|发展于)"
SUFFIX = "市区县"


def is_origin_of(names, base, ex) -> bool:
    """该地是否**产地**，而非仅仅被提及。names 是该条目的候选写法（全名+去后缀名）。

    三条正据，任一成立即可：
      1. 地名就在菜名里（无为板鸭 -> 无为市）
      2. 首段有产地动词：「产于…」「出产于…」「来自…」
      3. 地名后紧跟「的<吃食>」或极短的修饰再接吃食：「无为市的一道特色菜」
    关键是别让「提及」冒充「产地」：
      - 「荊州沙市的熱乾麵…」只是当地变体口味 -> 不该挂
      - 「祖籍…恩施的…姑娘于武汉发明」是祖籍+异地发明 -> 双方都不该挂
      - 「黄山市祁门县」里，黄山区不得因同名前缀沾光（写作「黄山市」就不是黄山区）
    """
    for s in names:
        if s in base:
            return True
    for s in names:
        # 产地动词
        for m in re.finditer(ORIGIN + r"[^。]{0,15}" + re.escape(s), ex):
            if _spell_ok(ex, m.end() - len(s), s):
                return True
        # 地名后紧跟**本菜自己的名字**，是在说当地变体，不是说产地
        if re.search(re.escape(s) + r"[^。]{0,6}" + re.escape(base), ex):
            continue
        for m in re.finditer(re.escape(s) + r"(的[^。]{0,10}|[^。]{0,10})" + FOODNOUN, ex):
            if not _spell_ok(ex, m.start(), s):
                continue
            # 祖籍/原籍他处的，即便后面接了吃食也不收
            if not re.search(r"(祖籍|原籍|籍贯|籍貫)[^。]{0,12}" + re.escape(s), ex[:m.start() + len(s)]):
                return True
    return False


def _spell_ok(ex: str, pos: int, s: str) -> bool:
    """s 在 ex 的 pos 处出现，其后若紧跟 市/区/县，须拼出该条目自己的全名。

    防止「黄山市」被黄山区、或「黄山区」被黄山市冒领（两者 stem 同为「黄山」）。
    """
    j = pos + len(s)
    if j >= len(ex):
        return True
    c = ex[j]
    if c in SUFFIX and j + 1 <= len(ex):
        return False  # 后文拼成了带后缀的地名，只能由全名候选去匹配
    return True


def candidates(d):
    nm = d["name"]
    st = stem(nm)
    # 单字 stem（萧县->萧、和县->和）太易误伤，只用全名
    return [nm, st] if len(st) >= 2 else [nm]


prop = {}
for dish, raw in sorted(F.items()):
    if dish in EXCLUDE:
        continue
    ex = convert(raw, "zh-hans")
    base = convert(re.sub(r"\s*[（(].*?[）)]", "", dish), "zh-hans")  # 菜名也归一成简体
    for ad, d in E.items():
        if d.get("level") == "province":
            continue
        key = (ad, dish)
        if key in DROP:
            continue
        if key in ADD:
            prop.setdefault(ad, []).append({"name": convert(dish, "zh-hans"), "ex": ex[:200]})
            continue
        if is_origin_of(candidates(d), base, ex):
            # 已有同款（或已有同菜别名）的不重复进提案
            have = {convert(x.get("name", ""), "zh-hans") for x in (d.get("foods") or [])}
            nm = convert(dish, "zh-hans")
            if nm in have:
                continue
            prop.setdefault(ad, []).append({"name": nm, "ex": ex[:200]})

(HERE / "_ah_food_proposal.json").write_text(
    json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
print("匹配条目", len(prop))
for ad, v in sorted(prop.items()):
    print(f"\n{ad} {E[ad]['name']}")
    for x in v:
        print(f"    {x['name']:12} | {x['ex'][:80]}")
