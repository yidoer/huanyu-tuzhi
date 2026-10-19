"""build_shanxi_city.py — 通用引擎：把名录索引 + 人工内容字典合并进山西市县条目。

机械与内容分离，两层各司其职：

  机械层（本文件，勿手改）：
    - 从 _index/shanxi_nhi_by_county.json 把全国重点文保逐项落进对应条目的
      sights（level 带批次与年份，desc 用名录的时代；类别，不添油加醋）；
    - 从 _index/shanxi_ich_by_county.json 把国家级非遗逐项落进对应条目的
      heritage（扩展项目标注「国家级扩展」），note 含类别/编号/申报/保护单位；
    - 统一组装 sources：该条目维基文章（S2）、DataV 边界（S0：市条目引用
      本市 _full.json，区县条目引用父市 _full.json——叶子条目自身没有
      _full.json）、文保列表文章（S2，有条目 sights 时）、ihchina（S1，
      有 heritage 时）；
    - 写 status 草稿 与 updated。

  内容层（content_14XX.py，每市一个可选文件）：
    人工从语料（_corpus/wiki/*.txt）提炼的内容字典，
        CONTENT = {"140201": {...}, "140202": {...}}
    每个条目的可用字段：summary, stats, climate, history, layout, customs,
    alias, admin（市条目用）, timeline[{period,event}], people[{name,era,note}],
    foods[{name,note}], sights_extra[{name,level,where,desc}]。
    timeline / people / sights_extra 的 source 由本引擎按该条目的维基 URL
    自动补上，内容字典里不用写。未出现在字典里的条目照常获得名录内容，
    文本字段留空——覆盖审计先行通过，内容随后增量补全，互不阻塞。

用法：
    uv run --project .. python -I build_shanxi_city.py 140200   # 大同市 + 其区县
    uv run --project .. python -I build_shanxi_city.py --all    # 山西全部 11 市

幂等：重复运行输出一致。只处理山西（14 开头）条目，不触碰其它省。
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

NHI = json.loads((HERE / "_index" / "shanxi_nhi_by_county.json").read_text(encoding="utf-8"))
ICH = json.loads((HERE / "_index" / "shanxi_ich_by_county.json").read_text(encoding="utf-8"))

ACCESSED = "2026-10-13"
WIKI = "https://zh.wikipedia.org/wiki/"
LIST_URL = WIKI + "山西省境内的全国重点文物保护单位列表"
IHCHINA = "https://www.ihchina.cn/project.html"
IHCHINA_PUB = "中国非物质文化遗产网·中国非物质文化遗产数字博物馆（文化和旅游部）"

# 条目名与维基文章标题不同的消歧义条目（维基 URL 用下划线代空格）
TITLES = {
    "140302": "城区_(阳泉市)",
    "140303": "矿区_(阳泉市)",
    "140311": "郊区_(阳泉市)",
    "140502": "城区_(晋城市)",
    "140404": "上党区_(长治市)",
}

SHANXI_CITIES = ["140100", "140200", "140300", "140400", "140500", "140600",
                 "140700", "140800", "140900", "141000", "141100"]

# 中文维语语料繁简混排，内容字典可能直录繁体字（師曠、衛周祚……）。
# 合并时按保守映射归一为简体——只收一一对应、无「乾/干」类歧义的常用字。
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
    "蹟": "迹", "鎮": "镇", "嶺": "岭", "澤": "泽", "淵": "渊", "瀋": "沈",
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
    """递归把内容字典里的字符串归一为简体（只映射一一对应的无歧义字）。"""
    if isinstance(v, str):
        return v.translate(T2S)
    if isinstance(v, list):
        return [t2s(x) for x in v]
    if isinstance(v, dict):
        return {k: t2s(x) for k, x in v.items()}
    return v


def is_overlay(p: pathlib.Path) -> bool:
    """判断一个 content 文件是不是**生成层**（只补人工层空着的字段）。

    人工层：content_14XX.py / content_14XXb.py（人工从语料提炼，整字段替换）
    生成层：content_14XX_gen.py（气候+非遗名录）、content_14XX_layout.py
            （逐条从该条目自己的维基条目抄写的聚落/地理格局）
    """
    return p.stem.endswith("_gen") or p.stem.endswith("_layout")


def load_content(city: str) -> dict:
    """合并 content_{city}*.py 的 CONTENT 字典。

    大市（临汾、运城…）可以拆成 content_141000.py 与 content_141000b.py
    由两个代理并行撰写，这里按键合并；同键时按文件名序，后者覆盖前者。

    层与层的优先级按**文件名**定（人工层先读，生成层只补人工层没写的字段），
    不看条目 JSON 里已有的值。所以生成层的数据可以放心重跑覆盖——它自己不覆盖
    人工层，而人工层一旦为某条写了同名字段，生成层就自动让位（连来源都不登记）。
    """
    merged: dict[str, dict] = {}
    paths = sorted(HERE.glob(f"content_{city}*.py"),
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
            for k, v in d.items():
                if not overlay:
                    merged[ad][k] = v
                elif k == "_climate_template":
                    # 人工层已经写了气候 → 这份模板不是该气候的数据源，不登记。
                    if not merged[ad].get("climate"):
                        merged[ad].setdefault(k, v)
                elif not merged[ad].get(k):
                    merged[ad][k] = v
    return merged


def build_one(adcode: str, content: dict) -> dict:
    f = PLACES / f"{adcode}.json"
    o = json.loads(f.read_text(encoding="utf-8"))
    c = t2s(content.get(adcode, {}))
    name = o["name"]
    title = TITLES.get(adcode, name)
    wiki_url = WIKI + title

    # --- sights：名录文保 + 文章名胜 ---
    sights = []
    for r in NHI.get(adcode, []):
        sights.append({
            "name": r["name"],
            "level": f"全国重点文物保护单位（{r['batch']}，{r['year']}）",
            "where": r.get("where") or "",
            "desc": f"{r.get('era') or ''}；{r.get('category') or ''}。",
            "source": LIST_URL,
        })
    for s in c.get("sights_extra", []):
        s = dict(s)
        s.setdefault("level", "")
        s.setdefault("where", "")
        s.setdefault("desc", "")
        s.setdefault("source", wiki_url)
        sights.append(s)

    # --- heritage：名录非遗 ---
    heritage = []
    for r in ICH.get(adcode, []):
        ext = (r.get("cate") or "").strip() == "扩展项目"
        lvl = f"国家级{'扩展' if ext else ''}（{r['batch']}，{r['year']}）"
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
    # 市条目有自己的 _full.json（fetch_geo --adcode 140100…141100 抓过）；
    # 叶子条目自身没有，引用父市的。
    geo = adcode if o.get("level") == "city" and adcode in SHANXI_CITIES else parent
    if geo:
        sources.append({
            "title": f"{name}行政区划边界（DataV.GeoAtlas）",
            "url": f"https://geo.datav.aliyun.com/areas_v3/bound/{geo}_full.json",
            "publisher": "阿里云 DataV",
            "accessed": ACCESSED,
            "tier": "S0",
        })
    if sights:
        sources.append({
            "title": "山西省境内的全国重点文物保护单位列表 — 维基百科",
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
    # 气候数据取自条目 transclude 的 {{Weather box}} 模板；模板页即该表的数据源。
    tmpl = c.get("_climate_template")
    if tmpl and c.get("climate"):
        turl = WIKI + tmpl.replace(" ", "_")
        if not any(s.get("url") == turl for s in sources):
            sources.append({
                "title": f"{tmpl.replace('Template:', '')} — 维基百科模板",
                "url": turl,
                "publisher": "维基百科（中文）",
                "accessed": ACCESSED,
                "tier": "S2",
            })

    # --- 合并（字段顺序与 140000.json 一致）---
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


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if "--all" in sys.argv:
        cities = SHANXI_CITIES
    else:
        cities = []
        for a in args:
            m = re.fullmatch(r"(14\d{2})(00)?", a)
            if m:
                cities.append(m.group(1) + "00")
        cities = [c for c in SHANXI_CITIES if c in cities]
    if not cities:
        print(__doc__)
        return 2

    total = 0
    for city in cities:
        content = load_content(city)
        city_json = json.loads((PLACES / f"{city}.json").read_text(encoding="utf-8"))
        children = [d["adcode"] for d in city_json.get("districts", [])]
        for adcode in [city] + children:
            out = build_one(adcode, content)
            n_content = sum(1 for k in ("summary", "history", "layout", "customs")
                            if out.get(k))
            print(f"  {out['adcode']} {out['name']}: 文本字段{n_content}/4, "
                  f"sights={len(out['sights'])}, heritage={len(out['heritage'])}, "
                  f"timeline={len(out['timeline'])}, people={len(out['people'])}, "
                  f"foods={len(out['foods'])}")
            total += 1
    print(f"\n共更新 {total} 个条目（{', '.join(cities)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
