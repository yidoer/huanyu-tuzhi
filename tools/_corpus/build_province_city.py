"""build_province_city.py — 通用机械引擎：名录索引 + 内容字典合并进条目。

build_shanxi_city.py 的多省推广，机械层逻辑一字不易：

  - 从 _index/{p}_nhi_by_county.json 把全国重点文保逐项落进对应条目的
    sights（batch/year 有则带，无则只写 era/category——名录没有的绝不猜）；
  - 从 _index/{p}_ich_by_county.json 把国家级非遗逐项落进对应条目的
    heritage（扩展项目标注「国家级扩展」），note 含类别/编号/申报/保护单位；
  - 统一组装 sources：该条目维基文章（S2）、DataV 边界（S0：市条目引用
    本市 geo/{adcode}.json 对应的 {adcode}_full.json，区县条目引用父市
    {parent}_full.json——叶子条目自身没有 _full.json）、文保列表文章（S2，
    有 sights 时）、ihchina（S1，有 heritage 时）；
  - 写 status 草稿 与 updated。

内容层（content_{city}.py，文件名为该市 6 位 adcode）同山西：每市一个可选
文件，CONTENT 键为 adcode。
timeline / people / sights_extra 的 source 由本引擎按该条目的维基 URL 自动补上。

幂等：重复运行输出一致。只处理指定前缀条目。

用法：
    uv run --project .. python -I build_province_city.py 33 330100  # 浙江全省
    uv run --project .. python -I build_province_city.py --all 32 33 35 44
"""
from __future__ import annotations

import importlib.util
import ast
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

PROV = {
    "32": ("江苏省", "江苏省境内的全国重点文物保护单位列表"),
    "33": ("浙江省", "浙江省境内的全国重点文物保护单位列表"),
    "35": ("福建省", "福建省境内的全国重点文物保护单位列表"),
    "44": ("广东省", "广东省境内的全国重点文物保护单位列表"),
    # 25 个空壳省（deepseek harness lane）
    "11": ("北京市", "北京市境内的全国重点文物保护单位列表"),
    "12": ("天津市", "天津市境内的全国重点文物保护单位列表"),
    "13": ("河北省", "河北省境内的全国重点文物保护单位列表"),
    "15": ("内蒙古自治区", "内蒙古自治区境内的全国重点文物保护单位列表"),
    "21": ("辽宁省", "辽宁省境内的全国重点文物保护单位列表"),
    "22": ("吉林省", "吉林省境内的全国重点文物保护单位列表"),
    "23": ("黑龙江省", "黑龙江省境内的全国重点文物保护单位列表"),
    "31": ("上海市", "上海市境内的全国重点文物保护单位列表"),
    "36": ("江西省", "江西省境内的全国重点文物保护单位列表"),
    "43": ("湖南省", "湖南省境内的全国重点文物保护单位列表"),
    "45": ("广西壮族自治区", "广西壮族自治区境内的全国重点文物保护单位列表"),
    "46": ("海南省", "海南省境内的全国重点文物保护单位列表"),
    "50": ("重庆市", "重庆市境内的全国重点文物保护单位列表"),
    "51": ("四川省", "四川省境内的全国重点文物保护单位列表"),
    "52": ("贵州省", "贵州省境内的全国重点文物保护单位列表"),
    "53": ("云南省", "云南省境内的全国重点文物保护单位列表"),
    "54": ("西藏自治区", "西藏自治区境内的全国重点文物保护单位列表"),
    "61": ("陕西省", "陕西省境内的全国重点文物保护单位列表"),
    "62": ("甘肃省", "甘肃省境内的全国重点文物保护单位列表"),
    "63": ("青海省", "青海省境内的全国重点文物保护单位列表"),
    "64": ("宁夏回族自治区", "宁夏回族自治区境内的全国重点文物保护单位列表"),
    "65": ("新疆维吾尔自治区", "新疆维吾尔自治区境内的全国重点文物保护单位列表"),
    # 港澳无全国重点文保名录：第二元素留空串 = 不落名录 sights，也不挂列表来源
    # （否则会捏造一条不存在的维基列表页 URL）；sights 只来自 content 的
    # sights_extra；索引文件由 _index/81_*.json / 82_*.json 空表提供。
    "81": ("香港特别行政区", ""),
    "82": ("澳门特别行政区", ""),
}

# 直辖市与特别行政区：省下直接是区县，没有地级市层。
DIRECT_ADMIN = {"11", "12", "31", "50", "81", "82"}

ACCESSED = "2026-10-14"
# 由 `--simplify` 打开：把内容字典里的繁体字归一为简体。默认关闭，见 t2s()。
SIMPLIFY = False
WIKI = "https://zh.wikipedia.org/wiki/"
IHCHINA = "https://www.ihchina.cn/project.html"
IHCHINA_PUB = "中国非物质文化遗产网·中国非物质文化遗产数字博物馆（文化和旅游部）"

# 条目名与维基文章标题不同的消歧义条目（维基 URL 用下划线代空格）。
# 逐条核对维基条目名后追加；拿不准的不写，默认用条目名。
#
# 为什么必须有这张表：重名区县的**裸名在维基是消歧义页**（如「鼓楼区」143 字节，
# 只有一句「可以指」），引擎按条目名拼出的 source URL 就指向消歧义页——那是错的
# 来源。以下是逐个抓取验证过、确认存在且带 Infobox 的正确标题
# （验证脚本：_titles_probe.py）。
# 南山区/西湖区/南沙区/通州区 的裸名本身就是**主题条目**（各自是 primary topic，
# 页首用 {{otheruses}} 指向消歧义页），故不在此表——照旧用裸名才是对的。
TITLES = {
    "320106": "鼓楼区 (南京市)",
    "320302": "鼓楼区 (徐州市)",
    "350102": "鼓楼区 (福州市)",
    "320706": "海州区 (连云港市)",
    "330205": "江北区 (宁波市)",
    "330903": "普陀区 (舟山市)",
    "440111": "白云区 (广州市)",
    "350803": "永定区 (龙岩市)",
    "441502": "城区 (汕尾市)",
    "440309": "龙华区 (深圳市)",
    # 裸名「新北区」是重定向到台湾新北市的「新北區」，不是常州新北区。
    "320411": "新北区 (常州市)",
    # --- 25 省 lane：重名区县的裸名是消歧义页，逐条抓取核对后补上 ---
    # 这些页的消歧义体用的是 `{{PRC admin/disambig|<数字编码>}}`，raw wikitext 里
    # 没有任何 [[链接]]，所以按链接选候选的 _refetch_disambig.py 对它们命中 0 条。
    # 改用「<名> (<上级名>)」规则构造标题并逐条抓回核对（脚本 _lane_fix_disambig.py）：
    # 抓回来必须不是消歧义页、且正文 >500B 才采用，23/23 通过。
    "120101": "和平区 (天津市)",
    "120102": "河东区 (天津市)",
    "130102": "长安区 (石家庄市)",
    "130104": "桥西区 (石家庄市)",
    "130105": "新华区 (石家庄市)",
    "130703": "桥西区 (张家口市)",
    "130902": "新华区 (沧州市)",
    "150204": "青山区 (包头市)",
    "210102": "和平区 (沈阳市)",
    "210106": "铁西区 (沈阳市)",
    "210302": "铁东区 (鞍山市)",
    "210303": "铁西区 (鞍山市)",
    "210902": "海州区 (阜新市)",
    "220302": "铁西区 (四平市)",
    "220303": "铁东区 (四平市)",
    "220403": "西安区 (辽源市)",
    "230402": "向阳区 (鹤岗市)",
    "230803": "向阳区 (佳木斯市)",
    "231005": "西安区 (牡丹江市)",
    "310107": "普陀区 (上海市)",
    "450202": "城中区 (柳州市)",
    "610116": "长安区 (西安市)",
    "630103": "城中区 (西宁市)",
    # --- 港澳：裸名是消歧义页或他国同名，维基正名带括号 ---
    "810001": "中西区 (香港)",
    "810003": "东区 (香港)",
    "810004": "南区 (香港)",
    "810013": "北区 (香港)",
    "810018": "离岛区 (香港)",
    "820007": "路氹城",
    # 港澳省级条目：维基正名是简称
    "810000": "香港",
    "820000": "澳门",
}

# 中文维基语料是**繁体**、条目是简体（本仓库记录在案：zhconv 归一后再逐字比对）。
# 内容字典若直录语料原文就会混进繁体字。这里按 build_shanxi_city.py 的保守映射
# 归一——只收一一对应、无「乾/干」「後/后」类歧义的字，故不会改错语义。
# 不用 zhconv 是为了不给引擎引入未声明的依赖（pyproject 的 dependencies 是空的）。
T2S = str.maketrans({
    "師": "师", "曠": "旷", "衛": "卫", "晉": "晋", "縣": "县", "鎮": "镇",
    "東": "东", "陽": "阳", "長": "长", "廣": "广", "車": "车", "馬": "马",
    "龍": "龙", "鳳": "凤", "觀": "观", "廟": "庙", "樓": "楼", "橋": "桥",
    "門": "门", "關": "关", "場": "场", "臺": "台", "灣": "湾", "歲": "岁",
    "齊": "齐", "魯": "鲁", "趙": "赵", "韓": "韩", "馮": "冯", "楊": "杨",
    "劉": "刘", "陳": "陈", "諸": "诸", "呂": "吕", "孫": "孙", "許": "许",
    "賀": "贺", "鄭": "郑", "錢": "钱", "舊": "旧", "鐘": "钟", "頭": "头",
    "豐": "丰", "嶽": "岳", "涼": "凉", "淨": "净", "無": "无", "為": "为",
    "於": "于", "發": "发", "雲": "云", "電": "电", "環": "环", "寶": "宝",
    "廳": "厅", "運": "运", "蘆": "芦", "蘭": "兰", "嵐": "岚", "龐": "庞",
    "灘": "滩", "濕": "湿", "隨": "随", "階": "阶", "國": "国", "圖": "图",
    "書": "书", "學": "学", "條": "条", "絳": "绛", "壽": "寿", "靈": "灵",
    "崗": "岗", "澗": "涧", "藝": "艺", "術": "术", "戲": "戏", "劇": "剧",
    "團": "团", "鄉": "乡", "區": "区", "廠": "厂", "鐵": "铁", "銅": "铜",
    "錫": "锡", "慶": "庆", "達": "达", "邊": "边", "遼": "辽", "遺": "遗",
    "蹟": "迹", "嶺": "岭", "澤": "泽", "淵": "渊", "瀋": "沈",
    "遷": "迁", "選": "选", "舉": "举", "義": "义", "禮": "礼", "樂": "乐",
    "廢": "废", "爐": "炉", "礦": "矿", "鹽": "盐", "鹼": "碱", "鹹": "咸",
    "臨": "临", "應": "应", "懸": "悬", "築": "筑", "牆": "墙", "磚": "砖",
    "窯": "窑", "黃": "黄", "園": "园", "閣": "阁", "萬": "万", "億": "亿",
    "動": "动", "後": "后", "數": "数", "據": "据", "歷": "历", "溫": "温",
    "熱": "热", "將": "将", "領": "领", "帥": "帅", "營": "营", "陣": "阵",
    "輸": "输", "飛": "飞", "際": "际", "統": "统", "種": "种", "屬": "属",
    "幾": "几", "農": "农", "漁": "渔", "號": "号", "鄰": "邻", "裏": "里",
    "還": "还", "這": "这", "潤": "润", "饒": "饶", "壺": "壶", "繪": "绘",
    "縫": "缝", "織": "织", "絲": "丝", "綢": "绸", "緞": "缎", "燭": "烛",
    "燈": "灯", "爺": "爷",
})


def t2s(v):
    """递归把内容字典里的字符串归一为简体。

    优先用 zhconv（覆盖面完整：連/评/優 这类保守表漏掉的常用字也能转）；
    zhconv 不在时退回内置保守表，输出仍然确定，只是覆盖面窄一些。

    **只在 `--simplify` 下调用**：默认不做归一，好让已经用本引擎建好的省份
    （32/33/35/44 等）逐字节保持原样，改动不越 lane 边界。
    """
    if isinstance(v, str):
        return _zhconv(v)
    if isinstance(v, list):
        return [t2s(x) for x in v]
    if isinstance(v, dict):
        return {k: t2s(x) for k, x in v.items()}
    return v


def _zhconv(s: str) -> str:
    try:
        from zhconv import convert
    except ImportError:
        return s.translate(T2S)
    return convert(s, "zh-cn")


# 城市列表：从 geo/ 收集，不硬编码
def cities_of(prefix: str) -> list[str]:
    """该省下辖的全部「市」级 adcode。

    两条来源缺一不可：

      - geo/{p}xx00.json —— 地级市；但 **Path.glob 的字符类不可靠**
        （"[0-9][0-9][0-9][0-9]" 在本仓库历史上漏过文件），故用文件名正则筛。
      - 省直辖县级行政区（469001 五指山市、659001 石河子市…）与直辖市/特区的
        区县（110101 东城区、310104 徐汇区）**没有自己的 geo/{adcode}.json**
        （DataV 返回 404），只能从省界文件 geo/{p}0000.json 的 features 里取。
        漏掉它们会让海南、新疆、京津沪渝下的条目整个不被引擎处理。
    """
    out: list[str] = []
    for f in sorted(ROOT.glob("geo/*.json")):
        ad = f.stem
        if not (len(ad) == 6 and ad.isdigit() and ad.startswith(prefix)):
            continue
        if ad == f"{prefix}0000" or ad.endswith("0000"):
            continue
        if ad.endswith("00"):
            out.append(ad)

    prov_file = ROOT / "geo" / f"{prefix}0000.json"
    if prov_file.exists():
        try:
            feats = json.loads(prov_file.read_text(encoding="utf-8")).get("features", [])
        except Exception:
            feats = []
        for feat in feats:
            ad = str((feat.get("properties") or {}).get("adcode") or "").strip()
            if not (len(ad) == 6 and ad.isdigit() and ad != f"{prefix}0000"):
                continue
            if ad.endswith("00") or ad[2:4] >= "90" or prefix in DIRECT_ADMIN:
                out.append(ad)
    return sorted(set(out))


def is_overlay(p: pathlib.Path) -> bool:
    """判断一个 content 文件是不是**生成层**（只补人工层空着的字段）。

    人工层：content_13XX.py / content_13XXb.py（人工从语料提炼，整字段替换）
    生成层：content_13XX_gen.py（气候+非遗名录）、content_13XX_layout.py

    与 build_shanxi_city.py 的同名函数一字不差，两套引擎的层优先级因此一致。
    """
    return p.stem.endswith("_gen") or p.stem.endswith("_layout")


def load_content(prefix: str, city: str) -> dict:
    """合并该市全部 content_{adcode}*.py 的 CONTENT 字典。

    adcode 前 4 位 = 省 + 市，故 content_{city[:4]}*.py 恰好覆盖该市及其全部
    区县，不会串到邻市。区县字典未必与文件同名：如 content_441201.py 里装的是
    肇庆 441284（四会市）。所以按前 4 位取文件、按 CONTENT 的键取条目。

    **按字段**合并，不是整条替换：人工层先读、生成层只补人工层空着的字段
    （语义同 build_shanxi_city.py）。整条替换会让两个代理并行写的 a/b 文件
    互相清空——后读的那个把先读的 summary/history 整段丢掉。
    """
    merged: dict = {}
    paths = sorted(HERE.glob(f"content_{city[:4]}*.py"),
                   key=lambda p: is_overlay(p))          # 人工层在前
    for p in paths:
        overlay = is_overlay(p)
        spec = importlib.util.spec_from_file_location(p.stem, p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for ad, d in getattr(m, "CONTENT", {}).items():
            if ad not in merged:
                merged[ad] = dict(d)
                continue
            # `_climate_template` 在生成层字典里排在 climate 之前，而「该不该登记这份
            # 模板」要等 climate 合并完才知道，故先暂存、合并时再决定（见下）。
            pending_tmpl = None
            for k, v in d.items():
                if not overlay:
                    merged[ad][k] = v
                elif k == "_climate_template":
                    pending_tmpl = v
                elif k == "climate":
                    # climate 按**子键**合并，其余字段仍整字段替换：条目正文常只用文字
                    # 写气候（类型、四季特征、无霜期），数字在维基 {{Weather box}} 模板里。
                    # 整字段替换会让「写了文字就丢掉模板的一月均温/年降水量」——两者本可
                    # 共存，故人工层的同名子键优先，其余子键由生成层补上。
                    cur = merged[ad].get("climate")
                    if not isinstance(cur, dict):
                        cur = None
                    added = False
                    if cur is None:
                        merged[ad]["climate"] = dict(v)
                        added = bool(v)
                    else:
                        for ck, cv in v.items():
                            if ck not in cur:
                                cur[ck] = cv
                                added = True
                    # 生成层真的贡献了子键 → 这份模板是那些数字的来源，登记之；
                    # 一个子键都没用上（人工层已全覆盖）则不登记。
                    if added and pending_tmpl:
                        merged[ad]["_climate_template"] = pending_tmpl
                elif not merged[ad].get(k):
                    merged[ad][k] = v
    return merged


def build_one(prefix: str, adcode: str, nhi: dict, ich: dict, content: dict) -> dict:
    f = PLACES / f"{adcode}.json"
    o = json.loads(f.read_text(encoding="utf-8"))
    c = content.get(adcode, {})
    if SIMPLIFY:
        c = t2s(c)
    name = o["name"]
    title = TITLES.get(adcode, name)
    wiki_url = WIKI + title
    prov_name, list_title = PROV[prefix]
    # 空串 = 该省没有名录列表条目（港澳）：不落名录 sights，也不挂列表来源。
    LIST_URL = WIKI + list_title if list_title else ""

    # --- sights：名录文保 + 文章名胜 ---
    sights = []
    for r in nhi.get(adcode, []):
        lvl = "全国重点文物保护单位"
        if r.get("batch"):
            lvl += f"（{r['batch']}"
            if r.get("year"):
                lvl += f"，{r['year']}"
            lvl += "）"
        elif r.get("year"):
            lvl += f"（{r['year']}）"
        era = (r.get("era") or "").strip()
        cat = (r.get("category") or r.get("type") or "").strip()
        sights.append({
            "name": r["name"],
            "level": lvl,
            "where": r.get("where") or "",
            "desc": f"{era}；{cat}。" if (era or cat) else "",
            "source": LIST_URL,
        })
    for s in c.get("sights_extra", []):
        s = dict(s)
        s.setdefault("level", "")
        s.setdefault("where", "")
        s.setdefault("desc", "")
        s.setdefault("source", wiki_url)
        # 名录里已有的不重复收录（agents 偶尔把国保也写进 sights_extra）
        base = re.split(r"[（(]", s["name"])[0].strip()
        reg = {re.split(r"[（(]", r["name"])[0].strip() for r in nhi.get(adcode, [])}
        if base and (base in reg or s["name"] in reg):
            continue
        sights.append(s)

    # --- heritage：名录非遗 ---
    heritage = []
    for r in ich.get(adcode, []):
        ext = (r.get("cate") or "").strip() == "扩展项目"
        lvl = f"国家级{'扩展' if ext else ''}"
        if r.get("batch"):
            lvl += f"（{r['batch']}"
            if r.get("year"):
                lvl += f"，{r['year']}"
            lvl += "）"
        where = (r.get("where") or "").strip()
        unit = (r.get("unit") or "").strip()
        note = f"{r.get('type') or '传统'}类，项目编号 {r.get('num') or ''}，"
        if where:
            note += f"申报地区或单位：{where}"
            if unit:
                note += f"，保护单位：{unit}"
        elif unit:
            note += f"申报单位：{unit}"
        note += "。"
        heritage.append({"name": r["name"], "level": lvl, "note": note})

    # --- timeline / people：source 由引擎按条目维基 URL 补上 ---
    timeline = []
    for t in c.get("timeline", []):
        t = dict(t)
        t.setdefault("period", "")
        t.setdefault("event", "")
        t.setdefault("source", wiki_url)
        timeline.append(t)
    people = []
    for p in c.get("people", []):
        p = dict(p)
        p.setdefault("name", "")
        p.setdefault("era", "")
        p.setdefault("note", "")
        p.setdefault("source", wiki_url)
        people.append(p)

    # --- sources ---
    sources = [{
        "title": f"{name} — 维基百科",
        "url": wiki_url,
        "publisher": "维基百科（中文）",
        "accessed": ACCESSED,
        "tier": "S2",
    }]
    parent = o.get("parent", "")
    # 市条目有自己的 _full.json；叶子条目自身没有，引用父市的。
    # 不设下级的地级市（东莞/中山）DataV 也无 _full.json，回退省的。
    # 省条目直接引用本省 _full.json。
    geo = None
    if o.get("level") == "province":
        geo = adcode
    elif o.get("level") == "city":
        geo = adcode
        probe = ROOT / "geo" / f"{adcode}.json"
        try:
            feats = json.loads(probe.read_text(encoding="utf-8")).get("features", [])
            if len(feats) <= 1:      # 只有自身一个 feature → 无下级 → 无 _full.json
                geo = parent
        except Exception:
            geo = parent
    else:
        geo = parent
    if geo:
        sources.append({
            "title": f"{name}行政区划边界（DataV.GeoAtlas）",
            "url": f"https://geo.datav.aliyun.com/areas_v3/bound/{geo}_full.json",
            "publisher": "阿里云 DataV",
            "accessed": ACCESSED,
            "tier": "S0",
        })
    # 市域气候背景值：区县条目借用父市的气候数据时，来源必须落到父市条目，
    # 否则「市域值」三个字没有出处（河南基准的 410802 中站区就是这么做的）。
    # 港澳下级借用特区值，标注用词是「区域值」（澳门堂区）或「市域值」，一并匹配。
    # 福建式标注不带「值」字，但值里内嵌观测站名（如「11.4℃（福州(平均數據
    # 1991–2020 …)）」）——凡 climate 值里出现「（<站名>(平均數據」样式、且本条目
    # 不是该站名对应条目本身的，同样挂父市来源。
    # 只在本条目的 climate 值确实指向父市观测时才追加，不改变其他条目的来源表。
    cl = c.get("climate")
    cl = cl if isinstance(cl, dict) else {}
    station_climate = any(
        "市域值" in str(v) or "区域值" in str(v) or re.search(r"（[^（）]+\(平均數據", str(v))
        for v in cl.values()
    )
    # 「市域值」若来自生成层，出处是父市的 {{Weather box}} 模板页，由下面的
    # _climate_template 分支登记，这里不再重复挂一条父市条目；只有人工层自己
    # 写了「市域值」（没有模板可登记）时才需要这条兜底来源。
    if station_climate and parent \
            and not c.get("_climate_template"):
        pf = PLACES / f"{parent}.json"
        try:
            pname = json.loads(pf.read_text(encoding="utf-8")).get("name") or parent
        except Exception:
            pname = parent
        purl = WIKI + TITLES.get(parent, pname)
        if not any(s.get("url") == purl for s in sources):
            sources.append({
                "title": f"{pname} — 维基百科（气候数据来源）",
                "url": purl,
                "publisher": "维基百科（中文）",
                "accessed": ACCESSED,
                "tier": "S2",
            })
    # 气候数据取自条目 transclude 的 {{Weather box}} 模板；模板页即该表的数据源。
    # 没有这一步，生成层填进去的一月均温/年降水量就没有出处（AGENTS 硬规则 2：
    # 有实质内容的条目必须有非空 sources）。与 build_shanxi_city.py 同一做法。
    tmpl = c.get("_climate_template")
    if tmpl and cl:
        turl = WIKI + str(tmpl).replace(" ", "_")
        if not any(s.get("url") == turl for s in sources):
            sources.append({
                "title": f"{str(tmpl).replace('Template:', '')} — 维基百科模板",
                "url": turl,
                "publisher": "维基百科（中文）",
                "accessed": ACCESSED,
                "tier": "S2",
            })
    if sights and LIST_URL:
        sources.append({
            "title": f"{list_title} — 维基百科",
            "url": LIST_URL,
            "publisher": "维基百科（中文）",
            "accessed": ACCESSED,
            "tier": "S2",
        })
    if heritage:
        sources.append({
            "title": "国家级非物质文化遗产代表性项目名录",
            "url": IHCHINA,
            "publisher": IHCHINA_PUB,
            "accessed": ACCESSED,
            "tier": "S1",
        })

    # --- 合并（字段顺序与已建省份一致）---
    out = {
        "adcode": o["adcode"],
        "name": name,
        "alias": c.get("alias", o.get("alias", "")),
        "level": o["level"],
        "parent": parent,
        "center": o.get("center"),
        "status": "草稿",
        "summary": c.get("summary", ""),
        "stats": c.get("stats", {}),
        "climate": c.get("climate", {}),
        "admin": c.get("admin", ""),
        "history": c.get("history", ""),
        "timeline": timeline,
        "layout": c.get("layout", ""),
        "customs": c.get("customs", ""),
        "sights": sights,
        "people": people,
        "heritage": heritage,
        "foods": c.get("foods", []),
        "districts": o.get("districts", []),
        "images": o.get("images", []),
        "sources": sources,
        "updated": ACCESSED,
    }
    f.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def all_content_keys(prefix: str) -> dict[str, str]:
    """扫本省全部 content_*.py，返回 {adcode: 文件名}（只收非空条目）。

    用于「可达性核对」：字典里写了键、但该 adcode 没有 data/places 文件时，
    内容会静默丢失（四会 441284 曾因键写成 441281 而整条落空）。空字典
    `"320611": {}` 是已撤销政区（港闸区 2020 年并入崇川区）的有意占位，
    不产生内容，故不计入。
    """
    keys: dict[str, str] = {}
    for p in sorted(HERE.glob(f"content_{prefix}*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError as e:
            print(f"  ! 语法错误 {p.name}:{e.lineno} {e.msg}")
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CONTENT":
                for k, v in zip(n.value.keys, n.value.values):
                    if not isinstance(k, ast.Constant):
                        continue
                    if isinstance(v, ast.Dict) and not v.keys:
                        continue          # 空占位，无内容可丢
                    keys.setdefault(str(k.value), p.name)
    return keys


def _parent_index() -> dict[str, str]:
    """{adcode: parent}，扫一遍 data/places 建好缓存（避免每个市重扫全库）。"""
    global _PARENT_CACHE
    if _PARENT_CACHE is None:
        idx: dict[str, str] = {}
        for f in PLACES.glob("*.json"):
            if len(f.stem) != 6 or not f.stem.isdigit():
                continue
            try:
                idx[f.stem] = json.loads(f.read_text(encoding="utf-8")).get("parent", "")
            except Exception:
                idx[f.stem] = ""
        _PARENT_CACHE = idx
    return _PARENT_CACHE


_PARENT_CACHE: dict[str, str] | None = None


def _parent_of_entry(adcode: str) -> str:
    return _parent_index().get(adcode, "")


# 江苏 32 / 浙江 33 / 福建 35 / 广东 44 四省由山东 lane 的 build_shanxi_city.py 建成
# 并已提交。本引擎（25 省 lane）虽也能构建它们，但对这四省必须保持逐字节无操作：
# 它们的市条目**不并**下辖区县的国保，我若在这里改了口径，他们下次重跑就得到
# 一份和已提交内容不同的产物。故本引擎对四省一律跳过聚合。
NO_AGGREGATE = {"32", "33", "35", "44"}


def aggregate_nhi(nhi: dict, prefix: str) -> dict:
    """把下辖区县的全国重点文保并进**地级市**条目的桶。

    名录索引按文物**所在地**的县级 adcode 分桶（将台堡革命旧址 → 640422 西吉县），
    所以固原市 640400 的桶里只有 5 项，另 3 项挂在下辖县名下。而 `docs/数据规范.md`
    对 sights 的定义是「名胜」——西吉县的将台堡**在固原市境内**，市条目理应收录。
    条目的 `where` 字段本就是「西吉县」这样的县级地名，并上来不会误导读者。
    （河南参照系也是并的：洛阳 410300 的 23 项里带偃师区、洛龙区的条目。）

    三条边界，都由本函数自己守住：

      - **省条目不并**（`{prefix}0000`）：并进来会得到一个几百项的清单，
        河南/江苏参照系的省条目都只有跨市的那几项（6 / 9 项）。
      - **只并一层**：层级是 省→市→区县，区县不再有下级。按 parent 直接取子即可。
      - **按名称去重**：同一个项目若同时出现在市桶与子桶（名录里偶有重复登记），
        只保留市桶那条，不重复列出。

    **只并名录（nhi），不并 sights_extra**：后者是 agent 从条目正文提炼的名胜，属于
    各条目的编辑判断，并上来会在市页与县页各出现一次同样的描述。名录是机器数据，
    并上来才是可核对的「全市国保清单」。

    返回新字典，不改入参——调用方还要用原桶写区县。
    """
    if prefix in NO_AGGREGATE:
        # 见 NO_AGGREGATE：这四省已由山东 lane 的引擎建成并提交，本引擎对它们
        # 必须保持逐字节无操作，否则我一改规则他们的产物就变了。
        return nhi
    kids: dict[str, list[str]] = {}
    for ad in nhi:
        par = _parent_of_entry(ad)
        if par and par != ad:
            kids.setdefault(par, []).append(ad)
    # 遍历 nhi ∪ kids：**市桶本身可能不存在**。河北索引里没有 130100 这个键，
    # 石家庄的国保全挂在下辖区县桶下（130102 长安区…），只遍历 nhi 就会漏掉它，
    # 石家庄市条目于是 sights=0。所以要连「只有子桶、自己没有桶」的市一起遍历。
    out: dict[str, list] = {}
    for ad in set(nhi) | set(kids):
        rows = nhi.get(ad, [])
        if ad == f"{prefix}0000" or ad not in kids:
            out[ad] = rows
            continue
        merged, seen = [], set()
        for r in rows:
            seen.add(re.split(r"[（(]", r.get("name") or "")[0].strip())
            merged.append(r)
        for kid in sorted(kids[ad]):
            for r in nhi.get(kid, []):
                base = re.split(r"[（(]", r.get("name") or "")[0].strip()
                if base and base not in seen:
                    seen.add(base)
                    merged.append(r)
        out[ad] = merged
    return out


def run_prefix(prefix: str, only_city: str | None = None) -> int:
    nhi = json.loads((HERE / "_index" / f"{prefix}_nhi_by_county.json").read_text(encoding="utf-8"))
    ich = json.loads((HERE / "_index" / f"{prefix}_ich_by_county.json").read_text(encoding="utf-8"))
    nhi = aggregate_nhi(nhi, prefix)
    # 省条目（大运河跨省文保、省级非遗申报单位都落 {prefix}0000 桶）排最前
    city_list = [only_city] if only_city else [f"{prefix}0000"] + cities_of(prefix)
    # 先把整轮的执行计划算好，再逐条写。
    #
    # 不能边写边 `done` 去重：省条目那一轮会按 parent 命中省直辖县级行政区
    # （469001 五指山市的 parent 就是 460000）并把它们先写掉，随后这些单位
    # 自己那一轮就被跳过——于是它们再也读不到自己 content_469001.py 里的
    # 内容（海南因此只有 460000 被改动、其余 29 条丢失 city 级内容）。
    # 所以每个条目只在「它自己的那一轮」写，且只写一次。
    plan: list[tuple[str, list[str]]] = []
    covered: set[str] = set()
    for city in city_list:
        kids = sorted(
            f.stem for f in PLACES.glob("*.json")
            if len(f.stem) == 6 and f.stem.isdigit() and f.stem != city
            and _parent_of_entry(f.stem) == city
        )
        covered.add(city)
        plan.append((city, [city] + kids))

    # 省条目自己那一轮只写它本身；它的下级留给各自的轮次（见上）。
    # 若有条目不属于任何一轮（parent 不在 city_list），补写一次，避免漏条目。
    orphans = sorted(
        f.stem for f in PLACES.glob("*.json")
        if len(f.stem) == 6 and f.stem.isdigit() and f.stem.startswith(prefix)
        and f.stem not in covered
        and not any(f.stem in kids for _, kids in plan)
    )

    n = 0
    for city, targets in plan:
        content = load_content(prefix, city)
        if city == f"{prefix}0000":
            targets = [city]          # 省条目只写自身，下级各归其轮
        for adcode in targets:
            if not (PLACES / f"{adcode}.json").exists():
                continue
            build_one(prefix, adcode, nhi, ich, content)
            n += 1
    if orphans and only_city:
        # 单市重建（`build_province_city.py 440100`）时**必须跳过**这个兜底分支：
        # orphans 是按全省算的（132 个其它市的条目），而这里只能加载**单市**的
        # content 字典。原来的写法把这一份字典套到全部 132 条上，凡不在该字典里的
        # 条目都被按空字典重写——整条 summary/climate/customs/layout/sights 清空。
        # 单市重建本就只该管这个市；其余条目由各自的轮次处理。
        print(f"  ! {PROV[prefix][0]}: 单市重建模式，跳过 {len(orphans)} 个其它市条目"
              f"（整省重建 build_province_city.py {prefix} 会覆盖它们）")
    elif orphans:
        content = load_content(prefix, orphans[0])
        print(f"  ! {PROV[prefix][0]}: {len(orphans)} 个条目不属于任何市轮，单独写入")
        for adcode in orphans:
            build_one(prefix, adcode, nhi, ich, content)
            n += 1
    # 可达性核对：字典里的键必须都有对应条目文件，否则内容静默丢失
    orphan = [(k, f) for k, f in sorted(all_content_keys(prefix).items())
              if not (PLACES / f"{k}.json").exists()]
    if orphan:
        print(f"  ! {PROV[prefix][0]}: {len(orphan)} 个字典键无对应条目，内容会丢失：")
        for k, f in orphan:
            print(f"      {k} （{f}）")
    print(f"{PROV[prefix][0]}: {n} entries written")
    return 0


def main() -> int:
    global SIMPLIFY
    if "--simplify" in sys.argv:
        SIMPLIFY = True
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if "--all" in sys.argv:
        todo = list(PROV)
    elif args:
        todo = args
    else:
        raise SystemExit("usage: build_province_city.py <prefix|adcode> ... [--all]")
    for a in todo:
        if a in PROV:
            run_prefix(a)
        elif re.fullmatch(r"\d{6}", a):
            run_prefix(a[:2], a)
        else:
            raise SystemExit(f"unknown prefix/adcode: {a}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
