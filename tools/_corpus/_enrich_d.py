# -*- coding: utf-8 -*-
"""Enrich 3410 (黄山市) / 3411 (滁州市) weak fields from the local Wikipedia corpus.

Fills only: alias / climate / customs / foods / people (+ sources, updated).
Does NOT touch sights / heritage / images / timeline / sights / districts.
Evidence: tools/_corpus/_corpus/wiki/<地名>.txt (S2). Person pages cited per item.
"""
import json
import os

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLACES = os.path.join(REPO, "data", "places")
WIKI = "https://zh.wikipedia.org/wiki/"

ZH = {"title": "", "url": "", "publisher": "维基百科（中文）", "accessed": "2026-10-13", "tier": "S2"}


def zh_src(name, url):
    s = dict(ZH)
    s["title"] = f"{name} — 维基百科"
    s["url"] = WIKI + url if not url.startswith("http") else url
    return s


def person(name, era, note):
    return {"name": name, "era": era, "note": note, "source": WIKI + name}


def food(name, note):
    return {"name": name, "note": note}


def add_sources(d, new):
    """Append source dicts whose url is not already present."""
    have = {s.get("url") for s in d["sources"]}
    for s in new:
        if s["url"] not in have:
            d["sources"].append(s)
            have.add(s["url"])


def load(ad):
    with open(os.path.join(PLACES, f"{ad}.json"), encoding="utf-8") as f:
        return json.load(f)


def save(d):
    path = os.path.join(PLACES, f"{d['adcode']}.json")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")


UPDATES = {
    "341000": {  # 黄山市
        "people": [
            person("程灵洗", "南朝梁陈",
                   "海宁黄墩（今屯溪篁墩）人，梁末侯景之乱时集黟、歙乡勇保卫地方，官至谯州刺史、领新安太守；归陈后封遂安县侯，官至中护军、都督郢州刺史。"),
            person("汪华", "隋唐",
                   "隋末歙县人，起兵占据歙、宣、杭、睦、婺、饶六州，号称吴王；唐武德四年（621 年）归附唐朝，被封为越国公。"),
            person("程大位", "明",
                   "休宁率口渠东（今屯溪前园村）人，明代数学家，著《算法统宗》十七卷；其故居为全国重点文物保护单位。"),
            person("戴震", "清",
                   "休宁隆阜（今屯溪）人，清代思想家、音韵训诂学家；屯溪市区建有戴震公园。"),
            person("陶行知", "近现代",
                   "中国近代教育家，歙县人，歙县志列其为历代名人。"),
        ],
        "add_sources": [
            zh_src("屯溪区", "屯溪区"), zh_src("歙县", "歙县"),
            zh_src("程灵洗", "程灵洗"), zh_src("汪华", "汪华"),
            zh_src("程大位", "程大位"), zh_src("戴震", "戴震"),
            zh_src("陶行知", "陶行知"),
        ],
    },
    "341002": {  # 屯溪区
        "alias": "旧称屯溪市",
    },
    "341023": {  # 黟县
        "people": [
            person("俞正燮", "清",
                   "清代学者，有《黟山竹枝词》吟咏黟县风土民情与山川形胜，如垦山与山居之状。"),
        ],
        "add_sources": [zh_src("俞正燮", "俞正燮")],
    },
    "341100": {  # 滁州市
        "foods_add": [food("小龙虾", "滁州盛产螯虾，俗称小龙虾。")],
        "people": [
            person("朱元璋", "明", "明太祖，出身凤阳（今滁州市凤阳县）。"),
            person("吴敬梓", "清", "《儒林外史》作者，全椒人。"),
        ],
        "add_sources": [
            zh_src("凤阳县", "凤阳县"), zh_src("全椒县", "全椒县"),
            zh_src("朱元璋", "朱元璋"), zh_src("吴敬梓", "吴敬梓"),
        ],
    },
    "341103": {  # 南谯区
        "customs": "南谯区通行江淮官话洪巢片南京小片。",
        "add_sources": [zh_src("南谯区", "南谯区")],
    },
    "341124": {  # 全椒县
        "people_add": [
            person("乐韶凤", "明",
                   "明朝开国功臣、兵部尚书，全椒人；相传全椒名点马厂酥笏牌即为他为辞兵权所创。"),
        ],
        "add_sources": [zh_src("乐韶凤", "乐韶凤")],
    },
    "341181": {  # 天长市
        "alias": "初名千秋县；古称卑梁、东阳",
        "climate": {
            "气候类型": "亚热带季风气候（地处北亚热带北部）",
            "年平均气温": "15.3℃",
            "年降水量": "1,073 毫米（1981—2010 年）",
        },
        "customs_append": "天长方言属江淮官话洪巢片扬州小片，保留中古入声，有阴平、阳平、上声、去声、入声五个单字声调。",
        "people": [
            person("何仿", "近现代",
                   "天长籍音乐家，1942 年从家乡搜集整理民歌《茉莉花》，1959 年经中国青年艺术团在维也纳第七届世界青年与学生联欢节上演唱，使该曲流传海内外。"),
        ],
        "add_sources": [zh_src("天长市", "天长市"), zh_src("何仿", "何仿")],
    },
    "341182": {  # 明光市
        "alias": "嘉山（旧县名）、睢陵（古称）",
        "customs": "明光市通行江淮官话洪巢片南京小片。有「明皇故里、生态酒乡」的美誉，被认为是明太祖朱元璋可能的出生地之一（存疑）。",
        "foods_add": [food("女山湖大闸蟹", "中国地理标志产品，产于境内女山湖。")],
        "add_sources": [zh_src("明光市", "明光市")],
    },
}


def main():
    for ad, up in UPDATES.items():
        d = load(ad)
        if "alias" in up:
            d["alias"] = up["alias"]
        if "climate" in up:
            d["climate"] = up["climate"]
        if "customs" in up:
            d["customs"] = up["customs"]
        if "customs_append" in up:
            base = (d.get("customs") or "").strip()
            d["customs"] = (base + "\n" if base else "") + up["customs_append"]
        if "people" in up:
            d["people"] = up["people"]
        if "people_add" in up:
            names = {p["name"] for p in d.get("people", [])}
            for p in up["people_add"]:
                if p["name"] not in names:
                    d.setdefault("people", []).append(p)
        if "foods_add" in up:
            names = {f["name"] for f in d.get("foods", [])}
            for fd in up["foods_add"]:
                if fd["name"] not in names:
                    d.setdefault("foods", []).append(fd)
        add_sources(d, up.get("add_sources", []))
        d["status"] = "草稿"
        d["updated"] = "2026-10-13"
        save(d)
        print(f"updated {ad} {d['name']}")


if __name__ == "__main__":
    main()
