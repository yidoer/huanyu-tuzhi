"""build_index_nhi_cn.py — 通用全国重点文物保护单位索引构建器（4 省推广）。

来源：各省《XX省境内的全国重点文物保护单位列表》维基文章（S2，转抄自官方
名录），缓存在 _corpus/wiki/。两代表格布局并存：

  - 广东省版：按批次分节（! colspan="5" |第N批（YYYY年…公布）），每行带真实
    批次+年份，同山西版；
  - 江苏/浙江/福建版：单张 sortable 大表、无批次列——批次只在个别行注脚里
    出现。batch 留空，绝不猜（与安徽版同一纪律）。

所在地列的写法：[[南京市]][[玄武区]] / [[晋江市]] / [[丹阳市]]、[[句容市]]，
按「条目名对 token 的后缀匹配，取最长」解析（安徽版 resolve_place 推广）。
歧义城区（阳泉/晋城）在江苏/浙江/福建/广东没有；解析不出的行如实报告，
绝不猜测。

Outputs (into tools/_corpus/_index/):
    {p}_nhi_by_county.json   adcode -> [{name, batch, year, era, category, where}]
    {p}_nhi_by_name.json     name -> record

Run:
    uv run --project .. python -I build_index_nhi_cn.py 32        # 构建
    uv run --project .. python -I build_index_nhi_cn.py 32 --all  # 32 33 35 44
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
OUT = HERE / "_index"

PROVS = {
    "32": "江苏省",
    "33": "浙江省",
    "35": "福建省",
    "44": "广东省",
    # 25 个空壳省（deepseek harness lane）：文保名录文章已由
    # fetch_nhi_lists.py 补抓进 _corpus/wiki/。台港澳无国保名录（条目不在
    # 全国重点文物保护单位体系内），故不在此表——它们不是漏抓。
    "11": "北京市", "12": "天津市", "13": "河北省", "15": "内蒙古自治区",
    "21": "辽宁省", "22": "吉林省", "23": "黑龙江省", "31": "上海市",
    "36": "江西省", "43": "湖南省", "45": "广西壮族自治区", "46": "海南省",
    "50": "重庆市", "51": "四川省", "52": "贵州省", "53": "云南省",
    "54": "西藏自治区", "61": "陕西省", "62": "甘肃省", "63": "青海省",
    "64": "宁夏回族自治区", "65": "新疆维吾尔自治区",
}

# 本 lane 负责的省份，--mine 时批量构建。
MINE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]

# 名录用的是公布时的旧名，须映射到条目的现名（逐条核对改制记录后追加）。
ALIAS: dict[str, dict[str, str]] = {
    "32": {
        # 2012–2015 撤县设区 / 区合并（逐条核对民政部区划批复）：
        "海安县": "海安市",     # 2018 撤县设市
        "姜堰市": "姜堰区",     # 2012 撤市设区（泰州市）
        "金坛市": "金坛区",     # 2015 撤市设区（常州市）
        "无锡市新区": "新吴区",  # 2015 更名（原新区管委会辖区）
        # 2012 苏州三区合并：沧浪、平江并入姑苏区；2015 无锡三区合并：崇安、
        # 北塘并入梁溪区；2013 南通 撤市设区并崇川/港闸；2016 淮安 清河、清浦
        # 合并为清江浦区；2015 连云港 新浦区并入海州区。
        "苏州市沧浪区": "姑苏区",
        "苏州市平江区": "姑苏区",
        "沧浪区": "姑苏区",
        "平江区": "姑苏区",
        "无锡市崇安区": "梁溪区",
        "无锡市北塘区": "梁溪区",
        "崇安区": "梁溪区",
        "北塘区": "梁溪区",
        "连云港市新浦区": "海州区",
        "新浦区": "海州区",
        "淮安市清浦区": "清江浦区",
        "清浦区": "清江浦区",
    },
    "33": {},
    "35": {
        "建阳市": "建阳区",     # 2014 撤市设区（南平市）
        "永定县": "永定区",     # 2014 撤县设区（龙岩市）
        "龙海市": "龙海区",     # 2021 撤市设区（漳州市）
        "沙县": "沙县区",       # 2021 撤县设区（三明市）
    },
    "44": {
        "梅县": "梅县区",       # 2013 撤县设区（梅州市）
        "从化市": "从化区",     # 2014 撤市设区（广州市）
        "潮安县": "潮安区",     # 2013 撤县设区（潮州市）
    },
    # 25 个空壳省（deepseek harness lane）。名录记的是公布当时的行政区划名，
    # 撤县设市/设区之后条目用的是现名——逐条核对改制记录后追加，不猜。
    "11": {
        "延庆县": "延庆区",     # 2015 撤县设区
        "密云县": "密云区",     # 2015 撤县设区
    },
    "21": {
        "新宾县": "新宾满族自治县",       # 名录简写，条目用全称
        "阜新县": "阜新蒙古族自治县",
        "喀喇沁左翼县": "喀喇沁左翼蒙古族自治县",
        "普兰店市": "普兰店区",           # 2015 撤市设区
        "大洼县": "大洼区",               # 2016 撤县设区
    },
    "50": {
        "大足县": "大足区",     # 2011 撤县设区
        "酉阳县": "酉阳土家族苗族自治县",
        "潼南县": "潼南区",     # 2015 撤县设区
        "梁平县": "梁平区",     # 2016 撤县设区
        "开县": "开州区",       # 2016 撤县设区
    },
    "51": {
        "马尔康县": "马尔康市",  # 2015 撤县设市
        "隆昌县": "隆昌市",     # 2017 撤县设市
        "新津县": "新津区",     # 2020 撤县设区
        "罗江县": "罗江区",     # 2017 撤县设区
        "射洪县": "射洪市",     # 2019 撤县设市
    },
    "36": {
        "星子县": "庐山市",     # 2016 撤县设市并更名（星子→庐山）
        "赣县": "赣县区",       # 2016 撤县设区
        "广丰县": "广丰区",     # 2015 撤县设区
        "上饶县": "广信区",     # 2019 撤县设区（条目现名广信区）
        "新建县": "新建区",     # 2015 撤县设区
    },
    "43": {
        "宁乡县": "宁乡市",     # 2017 撤县设市
        "祁阳县": "祁阳市",     # 2021 撤县设市
        "望城县": "望城区",     # 2011 撤县设区
        "江华县": "江华瑶族自治县",
        "邵东县": "邵东市",     # 2019 撤县设市
    },
    "45": {
        "邕宁县": "邕宁区",     # 2005 撤县设区
        "临桂县": "临桂区",     # 2013 撤县设区
        "宜州市": "宜州区",     # 2016 撤市设区
        "融水县": "融水苗族自治县",
        "恭城县": "恭城瑶族自治县",
        "三江县": "三江侗族自治县",
        "富川县": "富川瑶族自治县",
        "田阳县": "田阳区",     # 2019 撤县设区
        "横县": "横州市",       # 2021 撤县设市
    },
    "61": {
        "子长县": "子长市",     # 2019 撤县设市
        "彬县": "彬州市",       # 2018 撤县设市
        "凤翔县": "凤翔区",     # 2021 撤县设区
        "华县": "华州区",       # 2015 撤县设区
        "高陵县": "高陵区",     # 2014 撤县设区
        "户县": "鄠邑区",       # 2016 撤县设区并更名（户县→鄠邑）
        "南郑县": "南郑区",     # 2017 撤县设区
        "神木县": "神木市",     # 2017 撤县设市
        "横山县": "横山区",     # 2015 撤县设区
    },
    "63": {
        "乐都县": "乐都区",     # 2013 撤县设区
        "民和县": "民和回族土族自治县",
        "同仁县": "同仁市",     # 2020 撤县设市
        "玉树县": "玉树市",     # 2013 撤县设市
        "互助县": "互助土族自治县",
        "循化县": "循化撒拉族自治县",
        "平安县": "平安区",     # 2015 撤县设区
    },
    "12": {
        "蓟县": "蓟州区",       # 2016 撤县设区
        "宁河县": "宁河区",     # 2015 撤县设区
    },
    "15": {
        "鄂伦春旗": "鄂伦春自治旗",
        "达尔罕茂明安旗": "达尔罕茂明安联合旗",
    },
    "22": {
        "扶余县": "扶余市",     # 2013 撤县设市
        "前郭尔罗斯县": "前郭尔罗斯蒙古族自治县",
        "长白县": "长白朝鲜族自治县",
    },
    "23": {
        "阿城市": "阿城区",     # 2006 撤市设区
        "双城市": "双城区",     # 2014 撤市设区
        "东宁县": "东宁市",     # 2015 撤县设市
        "抚远县": "抚远市",     # 2016 撤县设市
    },
    "62": {
        "肃南县": "肃南裕固族自治县",
        "华亭县": "华亭市",     # 2018 撤县设市
    },
}

BATCH_HEAD = re.compile(r"! colspan=\"5\"\s*\|'*第([一二三四五六七八九十]+)批（(\d{4})年")

# 名录所在地列的繁体字（福建列表通篇繁体县名）。只收地名用到的、与简体
# 一一对应的字，不做全表转换。
T2S_COMMON = {
    "縣": "县", "區": "区", "門": "门", "馬": "马", "龍": "龙", "長": "长",
    "樂": "乐", "羅": "罗", "閩": "闽", "晉": "晋", "廈": "厦", "寧": "宁",
    "雲": "云", "詔": "诏", "興": "兴", "慶": "庆", "壽": "寿", "嵐": "岚",
    "鎮": "镇", "滄": "沧", "灣": "湾", "臺": "台", "連": "连", "貢": "贡",
    "曆": "历", "廣": "广", "豐": "丰", "澤": "泽", "巖": "岩", "嶺": "岭",
    "萬": "万", "華": "华", "倉": "仓", "甌": "瓯",
}


def clean(x: str) -> str:
    """wikitext cell -> plain text."""
    x = re.sub(r"\[\[File:.*?\]\]", "", x, flags=re.S)
    x = re.sub(r"<ref[^>]*>.*?</ref>", "", x, flags=re.S)
    x = re.sub(r"<ref[^>]*/>", "", x)
    x = re.sub(r"<ref[^>]*>", "", x)
    x = re.sub(r"<ref[^>]*group=\"注\">.*?</ref>", "", x, flags=re.S)
    x = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", x)
    x = re.sub(r"\[\[([^\]]+)\]\]", r"\1", x)
    x = re.sub(r"\{\{[^{}]*\}\}", "", x)
    x = re.sub(r"\{\{[^{}]*\}\}", "", x)   # second pass for nested templates
    x = re.sub(r"'''?", "", x)
    x = re.sub(r"<small>|</small>", "", x)
    x = re.sub(r"<br\s*/?>", "", x)
    x = re.sub(r"<span[^>]*>|</span>", "", x)
    return x.strip()


def table_chunks(s: str):
    """Yield (chunk, batch, year) for every row chunk, in document order."""
    body = s[s.index("{|"):s.index("|}")]
    batch, year = "", ""
    for chunk in re.split(r"^\|-.*$", body, flags=re.M):
        m = BATCH_HEAD.search(chunk)
        if m:
            batch, year = f"第{m.group(1)}批", m.group(2)
            continue
        if chunk.strip():
            yield chunk, batch, year


def row_cells(r: str) -> list[str]:
    """Cells of one wikitable row. 三种混用的行式都要认：

      1. 一格一行：        |甲
                          |乙
      2. 一格一行 + || 连排：|甲 ||乙 ||丙
      3. 混合（江西）：    |甲（甲自身还可能带多条 `* ` 子弹行）
                          ||乙 ||丙

    所以不能整行二选一，而要按行扫：遇到 `|` 或 `||` 开头的行就切分并顺次累加。
    `* ` 子弹行是首格名称的子项说明，归到当前格。
    """
    cells: list[str] = []
    for line in r.split("\n"):
        st = line.strip()
        if not st:
            continue
        if st.startswith("|"):
            parts = st.lstrip("|").split("||")
            cells.extend(clean(c) for c in parts)
        elif cells:
            # 子弹行 / 续行：并入上一格
            cells[-1] = (cells[-1] + " " + clean(st)).strip()
    return cells


# 表头列名 -> 语义。各省列表的表头用词与列序都不一致，硬编码 cells[2]=where
# 会让整个省 0 placement（河北把「时代」排在「所在地」前，于是把「1942年」
# 当地名去匹配；重庆、四川、贵州、云南、西藏、宁夏同一病）。所以先解析表头，
# 再按语义取列——列序一变不错。
HEADER_MAP = [
    ("name", ("名称", "名稱", "姓名")),
    ("category", ("分类", "分類", "类型", "類型")),
    ("where", ("所在地", "所在", "地点", "地點", "地址")),
    ("era", ("时代", "時代", "时期", "時期")),
    ("batch", ("批次",)),
    ("serial", ("编号", "編號")),
    ("coord", ("坐标", "坐標")),
    ("image", ("图片", "圖片")),
]


def header_index(s: str) -> dict[str, int]:
    """第一张表的表头 -> {语义: 列序号}。

    表头单元格可能带 width/rowspan/style 之类的属性前缀，先剥掉；同一列名
    在表里出现多次（如「编号」既有批次序号又有总序号）时取最先出现的那列。

    注意 `{|` 后面紧跟的是行分隔符 `|-`，再往后才是 `!` 表头行，最后才是数据行，
    所以判据是「先跳过 |- 与空行，收 `!` 行，遇到第一条数据行 `|xxx` 即止」。
    """
    try:
        start = s.index("{|")
    except ValueError:
        return {}
    cells: list[str] = []
    seen_header = False
    for line in s[start:].split("\n")[1:]:
        st = line.strip()
        if not st or st.startswith("|-") or st.startswith("{|"):
            continue
        if st.startswith("!"):
            seen_header = True
            for c in re.split(r"!!", st.lstrip("!")):
                # 剥掉 `width="20%" | 名称` 这类单元格属性前缀。
                c = c.rsplit("|", 1)[-1] if "|" in c else c
                cells.append(re.sub(r"[\s'\"=]", "", clean(c)))
            continue
        if st.startswith("|"):
            # 第一条数据行：表头结束。没收到任何 `!` 行说明这张表没有表头。
            break
    if not seen_header:
        return {}
    out: dict[str, int] = {}
    for i, c in enumerate(cells):
        for key, words in HEADER_MAP:
            if key in out:
                continue
            if any(c == w or c.endswith(w) for w in words):
                out[key] = i
                break
    return out


_CITY_NAME: dict[str, str] = {}
# 同名区县的**全部** adcode。裸名映射 names 对重名只能留一个（后写覆盖前写），
# 「鼓楼区」在江苏有南京 320106 与徐州 320302，裸名里只剩 320302——南京那个
# 永远解析不到。消歧必须查这张表。
_NAME_MULTI: dict[str, list[str]] = {}


def name_to_adcode(prefix: str) -> dict[str, str]:
    names: dict[str, str] = {}
    _CITY_NAME.clear()
    _NAME_MULTI.clear()
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names[o["name"]] = o["adcode"]
        _NAME_MULTI.setdefault(o["name"], []).append(o["adcode"])
        if o.get("level") == "city":
            _CITY_NAME[o["adcode"]] = o["name"]
    return names


def resolve_place(token: str, names: dict[str, str], prefix: str) -> str | None:
    """'南京市玄武区' / '晋江市' / '丹阳市、句容市' -> adcode.

    城市级 token 落到市条目本身；区县级按最长后缀匹配。多县并列（、分隔）
    返回第一个能解析的——引擎落 sights 时把 where 原文带上，读者能看到全貌。

    同名区县按 token 里带的市名限定（见 _resolve_one_plain 的 qual 参数）。
    """
    t = re.sub(r"\s", "", token)
    t = re.sub(r"（.*?）", "", t)   # 去括注
    alias_map = ALIAS.get(prefix, {})
    # 取 token 里的市名作为限定词：「南京市鼓楼区」→ 「南京市」。
    # 必须取**最短**匹配且落在 _CITY_NAME 里，否则「济南市市中区」会贪心取成
    # 「济南市市」，后面就对不上任何父市。
    qual = ""
    for n in range(2, 5):
        cand = t[:n] + "市"
        if cand in set(_CITY_NAME.values()) and t.startswith(cand):
            qual = cand
            break
    # 多地并列：逐个试
    for part in re.split(r"[、，]", t):
        p = part.strip()
        if not p:
            continue
        got = _resolve_one(p, names, alias_map, qual)
        if got:
            return got
    return _resolve_one(t, names, alias_map, qual)


def _resolve_one(t: str, names: dict[str, str], alias_map: dict[str, str],
                   qual: str = "") -> str | None:
    if not t:
        return None
    if t in names:
        return names[t]
    t = alias_map.get(t, t)
    if t in names:
        return names[t]
    # 繁体县名（閩侯縣/羅源縣/馬尾區…）：名录混用繁体与条目简体——常见繁简
    # 字归一后缀再试一次（保守一对一映射，同 build_shanxi_city.py 的做法）
    t1 = t
    for o, s in T2S_COMMON.items():
        t1 = t1.replace(o, s)
    if t1 != t:
        got = _resolve_one_plain(t1, names, alias_map, qual)
        if got:
            return got
    return _resolve_one_plain(t, names, alias_map, qual)


def _resolve_one_plain(t: str, names: dict[str, str], alias_map: dict[str, str],
                       qual: str = "") -> str | None:
    if not t:
        return None
    if t in names:
        return names[t]
    # 同名区县消歧（关键）：name->adcode 是裸名映射，「鼓楼区」在江苏有南京与
    # 徐州两个，裸名映射只能留一个，于是「南京市鼓楼区」会被解析成徐州那个，
    # 把南京的 6 处国保挂到徐州鼓楼区条目下（320302 曾整条错挂）。
    # where 原文里带了市名，故先用「市名+区县名」限定后再匹配。
    if qual:
        # 同名区县消歧：token 尾部对齐的条目名，取其父市名 == qual 的那一个。
        # 必须查 _NAME_MULTI：names 里重名只剩一个，直接查会漏掉另一个市的同名区。
        for name in sorted(names, key=len, reverse=True):
            if not t.endswith(name):
                continue
            for cand in _NAME_MULTI.get(name, []):
                if cand.endswith("00"):      # 市本级，留给下面兜底
                    continue
                if _CITY_NAME.get(cand[:4] + "00") == qual:
                    return cand
        for name in sorted(names, key=len, reverse=True):
            if name == qual:                 # qual 就是市名本身
                return names[name]
    # 前缀形式（南通市海安县 / 福州市閩侯縣…）：对每个条目名做「尾部对齐」——
    # 名字经 alias 归一后若与 token 尾部对齐则命中。
    for name in sorted(names, key=len, reverse=True):
        if t.endswith(name):
            return names[name]
        # token 尾部是旧名：先把尾巴换成现名再试
        for old, new in alias_map.items():
            if t.endswith(old):
                fixed = t[: -len(old)] + new
                if fixed.endswith(name) and name == new:
                    return names[name]
    # 「南京市玄武区中山陵园内」这类带门牌/地标的尾部：取 token 里最后一个
    # 能命中条目名的子串（滑动后缀）。
    for name in sorted(names, key=len, reverse=True):
        pos = t.find(name)
        if pos >= 0 and pos + len(name) >= len(t) - 6:   # 尾部残端 ≤6 字（陵园内/292号…）
            return names[name]
        # 「雨花街道东向花村」/「淮海南路」：地名+地标与区名隔开，按前缀
        # 命中区名（pos==0 或紧跟市名之后）
        if pos == 0 or (pos > 0 and t[pos - 1] == "市"):
            return names[name]
    # 「扬州市<!--comment-->（个园）」：clean 后仍有 HTML 注释与括注残留，
    # 去掉后重试一次。
    t3 = re.sub(r"<!--.*?-->", "", t)
    t3 = re.sub(r"（.*?）", "", t3).strip()
    if t3 != t and t3:
        return _resolve_one(t3, names, alias_map)
    return None


def build(prefix: str):
    prov = PROVS[prefix]
    src = WIKI / f"{prov}境内的全国重点文物保护单位列表.wiki"
    s = src.read_text(encoding="utf-8", errors="replace")
    names = name_to_adcode(prefix)

    by_county: dict[str, list[dict]] = {}
    by_name: dict[str, dict] = {}
    unmatched: list[str] = []
    nobatch = 0

    hidx = header_index(s)
    if "where" not in hidx:
        # 表头解析失败：退回老的位置式（江苏/浙江/福建/广东/山西/安徽的布局），
        # 但把这件事说出来，别让它悄悄按错列取。
        print(f"  ! {prov}: 表头未能解析，退回位置式（名称/分类/地点/时代）")
    i_name = hidx.get("name", 0)
    i_cat = hidx.get("category", 1)
    i_where = hidx.get("where", 2)
    i_era = hidx.get("era", 3)
    need = max(i_name, i_cat, i_where, i_era) + 1

    for chunk, batch, year in table_chunks(s):
        cells = row_cells(chunk)
        if len(cells) < need or not cells[i_name] or cells[i_name].startswith("!"):
            continue
        name = cells[i_name]
        category = cells[i_cat] if i_cat < len(cells) else ""
        where = cells[i_where] if i_where < len(cells) else ""
        era = cells[i_era] if i_era < len(cells) else ""
        # 名称行可能带「，含…」子项说明：截到逗号前，子项不单列（名录口径）
        name_main = re.split(r"[，,]", name)[0].strip()
        if not name_main:
            continue
        rec = {"name": name_main, "batch": batch, "year": year,
               "era": era, "category": category}
        if not batch:
            nobatch += 1
        by_name.setdefault(name_main, rec)
        adcode = resolve_place(where, names, prefix)
        if not adcode:
            # 跨省项目（大运河）落省条目——山东先例：where 原文保留，读者自见。
            if "跨省" in where:
                adcode = f"{prefix}0000"
            else:
                unmatched.append(f"{where}（{name_main}）")
                continue
        lst = by_county.setdefault(adcode, [])
        if not any(r["name"] == rec["name"] and r["batch"] == batch for r in lst):
            lst.append({**rec, "where": where})

    return by_county, by_name, unmatched, nobatch


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    todo = list(PROVS) if "--all" in sys.argv else args
    if not todo:
        raise SystemExit("usage: build_index_nhi_cn.py <32|33|35|44> [--all]")

    OUT.mkdir(parents=True, exist_ok=True)
    for prefix in todo:
        prov = PROVS[prefix]
        by_county, by_name, unmatched, nobatch = build(prefix)
        (OUT / f"{prefix}_nhi_by_county.json").write_text(
            json.dumps(by_county, ensure_ascii=False, indent=1), encoding="utf-8")
        (OUT / f"{prefix}_nhi_by_name.json").write_text(
            json.dumps(by_name, ensure_ascii=False, indent=1), encoding="utf-8")
        placements = sum(len(v) for v in by_county.values())
        print(f"== {prov} ({prefix}): rows parsed {len(by_name)}, "
              f"counties {len(by_county)}, placements {placements}, "
              f"nobatch {nobatch}, UNMATCHED {len(unmatched)}")
        for u in unmatched:
            print("   ", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
