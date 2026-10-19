"""_enrich_c.py — 补全 3415（六安）/ 3413（宿州）/ 3412（阜阳）的弱字段。

只改 alias / climate / customs / foods / people（加上 status 与 updated）；
sights / heritage / images / timeline / districts / summary / history / layout
一律保持原样。

内容来源：
  S2  tools/_corpus/_corpus/wiki/<地名>.txt —— 每个条目自己的本地维基正文
  S2  data/places/341200.json（阜阳市）、341300.json（宿州市）、
      341500.json（六安市）的既有气候值：仅用于同一地级市下资料未记气候的
      区县，且键值显式标注「市域值」，不冒充本县实测数据。

people 只取该地名自己维基正文中点名的人物；每人的 source 用其本人维基条目
URL，若人物冷僻（正文只留姓名、未必有条目）则退回该地名条目 URL，
保证来源链接真实存在。不写则留空，绝不编造。

    C:/Users/34748/.local/bin/uv.exe run python _enrich_c.py
"""
from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
PLACES = ROOT / "data" / "places"

TODAY = "2026-10-13"


def W(name: str) -> str:
    return "https://zh.wikipedia.org/wiki/" + name


def P(name: str, era: str, note: str, url_name: str) -> dict:
    return {"name": name, "era": era, "note": note, "source": W(url_name)}


def F(name: str, note: str) -> dict:
    return {"name": name, "note": note}


# 同一地级市下区县的气候：用市域既有值，键里明标「市域值」。
FY = {
    "气候类型": "暖温带半湿润季风气候（地处亚热带和暖温带的过渡区域）",
    "年均气温": "15℃ 左右（阜阳市域值）",
    "年降水量": "910 毫米左右（阜阳市域值）",
    "无霜期": "220 天（阜阳市域值）",
    "四季特征": "四季分明，雨量适中，光照充足",
}
SZ = {
    "气候类型": "暖温带半湿润季风气候，地处北亚热带北缘",
    "年均气温": "14.7℃（宿州市域值）",
    "年降水量": "约 840 毫米（宿州市域值）",
    "无霜期": "约 210 天（宿州市域值）",
}
LA = {
    "气候类型": "北亚热带湿润季风气候，四季分明，雨热同季",
    "年均气温": "15.6℃（六安市域值）",
    "年降水量": "约 1,100 毫米（六安市域值）",
    "无霜期": "210—230 天（六安市域值）",
}

PATCH: dict[str, dict] = {}

# ============================================================ 3412 阜阳市

# 颍州区：本地语料（0 字节）无气候、民俗、名人可据 —— 只补市域气候。
PATCH["341202"] = {"climate": dict(FY)}

# 颍东区：正文自述「属温带季风气候」，余用市域值。
PATCH["341203"] = {
    "climate": dict(FY, 气候类型="温带季风气候（阜阳市域为暖温带半湿润季风气候）"),
}

# 颍泉区：本地语料无可用内容 —— 只补市域气候。
PATCH["341204"] = {"climate": dict(FY)}

# 太和县：无气候数据；people 补朝代定性（原 era 为空）。
# 郭宪（汝南宋人）、吕范（汝南细阳人）的古籍籍贯正是太和的古县名，与条目的
# 名人列表互为印证；王童、张名阳、宋振三人在本地语料中只有姓名，不作朝代推断。
PATCH["341222"] = {
    "people": [
        P("郭宪", "东汉", "东汉大臣，官至光禄勋；《后汉书》记为汝南宋人，宋县即今太和一带。", "郭宪"),
        P("范滂", "东汉", "东汉名士，以刚正不阿、反对宦官专权著称。", "范滂"),
        P("吕范", "东汉末三国", "东汉末至三国时期东吴大臣、将领；史载为汝南细阳人，细阳即太和古名。", "吕范"),
        P("刘之协", "清", "清代白莲教首领。", "刘之协"),
        P("徐广缙", "清", "清代大臣，官至两广总督、两江总督。", "徐广缙"),
        P("王童", "待考", "见太和县条目「名人」节；本地语料仅列姓名，朝代与事迹待考。", "太和县"),
        P("张名阳", "待考", "见太和县条目「名人」节；本地语料仅列姓名，朝代与事迹待考。", "太和县"),
        P("宋振", "待考", "见太和县条目「名人」节；本地语料仅列姓名，朝代与事迹待考。", "太和县"),
        P("郭汝霖", "近现代（待考）", "太和县条目「名人」节所列；界首市条目另有郭汝霖（1920—2010，空军总司令），二者是否同人待考。", "界首市"),
    ],
}

# 阜南县：古县名可考；补市域气候与「名人」节的四人（原 era 为空）。
PATCH["341225"] = {
    "alias": "鹿上、原鹿（古县名）",
    "climate": dict(FY),
    "foods": [
        F("黄岗柳编", "阜南县黄岗镇的传统柳编工艺，中国地理标志产品；柳编（黄岗柳编）已列入国家级非物质文化遗产名录。"),
    ],
    "people": [
        P("吕蒙", "东汉末三国", "三国时期东吴名将，官至大都督。", "吕蒙"),
        P("聂鹤亭", "近现代", "阜南人，中国人民解放军中将。", "聂鹤亭"),
        P("张鹤鸣", "明", "明代大臣，官至兵部尚书，《明史》记为颍州人。", "张鹤鸣"),
        P("张大赓", "清", "清代画家，张鹤鸣第三子。", "阜南县"),
    ],
}

# 颍上县：「名人」节列管仲、鲍叔牙、甘茂、甘罗、官俊亭。
PATCH["341226"] = {
    "people": [
        P("管仲", "春秋", "颍上人，春秋时期齐国政治家，辅佐齐桓公成为春秋首霸；境内管鲍祠即祀管仲与鲍叔牙。", "管仲"),
        P("鲍叔牙", "春秋", "颍上人，春秋时期齐国大夫，以知人荐贤著称。", "鲍叔牙"),
        P("甘茂", "战国", "颍上人，战国时期秦国名将、丞相。", "甘茂"),
        P("甘罗", "战国", "颍上人，甘茂之孙，相传十二岁出使赵国有功，被秦封为上卿。", "甘罗"),
        P("官俊亭", "近现代", "颍上人，中国人民解放军将领，见条目「名人」节。", "颍上县"),
    ],
}

# 界首市：补气候类型（数值为条目自身的 14.7℃ / 817 毫米）。
PATCH["341282"] = {
    "climate": {
        "气候类型": "暖温带半湿润季风气候，地处淮北平原西北部",
        "年均气温": "14.7℃",
        "年降水量": "817 毫米",
    },
}

# ============================================================ 3413 宿州市

# 埇桥区：正文只给气候类型，数值用市域值。
PATCH["341302"] = {
    "climate": dict(SZ, 气候类型="暖温带半湿润气候，地处淮北平原（宿州市域同为暖温带半湿润季风气候）"),
}

# 砀山县：条目自有气温、降水、日照数据；补气候类型。
PATCH["341321"] = {
    "climate": {
        "气候类型": "暖温带半湿润季风气候，地处安徽省最北端",
        "年平均气温": "14℃",
        "年平均降水量": "约 773.6 毫米",
        "年均日照": "2,480.6 小时",
    },
}

# 萧县：正文无气候数据，用市域值。
PATCH["341322"] = {"climate": dict(SZ)}

# 灵璧县：正文无气候数据，用市域值；「特产」节为灵璧石。
# 灵璧石是中国地理标志产品、观赏石，不是饮食，故入 sights 而非 foods。
PATCH["341323"] = {
    "climate": dict(SZ),
}

# 泗县：正文无气候数据，用市域值。
PATCH["341324"] = {"climate": dict(SZ)}

# ============================================================ 3415 六安市

# 金安区：正文「名优土特产」节列出物产与小吃。
PATCH["341502"] = {
    "climate": dict(LA),
    "customs": "金安区名优土特产种类丰富：皖西大白鹅（农家土法饲养者尤佳）及其鹅绒、羽毛，老淠河河湾沙土地的萝卜及晒干的萝卜丝，农家土法饲养的山羊与风干羊肉，干马齿苋等野菜，家庭散养鸡与鸡蛋，土法榨制的小磨麻油等。特色小吃有胡辣汤、虾肉绿豆丸子汤，另有羊肉（羊杂）火锅与狗肉火锅，本地俗称羊肉锅子、狗肉锅子。境内有皖西大裂谷风景区、东石笋风景区等景点。",
    "foods": [
        F("皖西大白鹅", "金安区名优土特产之一，农家土法饲养者品质尤佳，鹅绒与羽毛亦为当地物产。"),
        F("胡辣汤", "金安区特色小吃之一。"),
        F("虾肉绿豆丸子汤", "金安区特色小吃之一。"),
        F("羊肉锅子", "本地对羊肉（或羊杂）火锅的俗称。"),
        F("狗肉锅子", "本地对狗肉火锅的俗称。"),
    ],
}

# 裕安区：正文「土特产品」节。
PATCH["341503"] = {
    "climate": dict(LA),
    "customs": "裕安区土特产品有皖西大白鹅（农家土法饲养者尤佳）及其鹅绒、羽毛，河湾沙土地的萝卜及晒干的萝卜丝，农家土法饲养的山羊与风干羊肉，干马齿苋等野菜，家庭散养鸡与鸡蛋等；区境也是名茶六安瓜片的核心产区。",
}

# 叶集区：正文只有沿革与人口，无民俗、无气候实测 —— 只补市域气候。
PATCH["341504"] = {"climate": dict(LA)}

# 霍邱县：正文无气候数据，用市域值。
PATCH["341522"] = {"climate": dict(LA)}

# 舒城县：正文自有详尽气候数据，不覆盖。
PATCH["341523"] = {}

# 霍山县：古名见正文（春秋曰「灊」，唐以后一度改名开化、武昌、盛唐，宋废县
# 设故埠镇）；正文无民俗记载，customs 留空。
PATCH["341525"] = {
    "alias": "灊（春秋古名）；开化县、武昌县、盛唐县（唐以后一度改名）；故埠镇（宋代镇名）",
}


OWNED = (["3412" + s for s in ("00", "02", "03", "04", "21", "22", "25", "26", "82")]
         + ["3413" + s for s in ("00", "02", "21", "22", "23", "24")]
         + ["3415" + s for s in ("00", "02", "03", "04", "22", "23", "24", "25")])


def sync_sources(entry: dict) -> int:
    """把每条 sights/people/timeline 的 source URL 登记进 sources（去重）。

    参考 data/places/410108.json 的成品形状：逐条 source 与 sources 数组一致。
    只增不改，已有的条目不重复登记。
    """
    have = {s.get("url") for s in entry.get("sources", [])}
    added = 0
    for key in ("sights", "people", "timeline"):
        for item in entry.get(key) or []:
            url = (item or {}).get("source")
            if not url or url in have:
                continue
            name = item.get("name") or item.get("period") or ""
            title = f"{name} — 维基百科" if "wikipedia.org/wiki/" in url else name
            entry.setdefault("sources", []).append({
                "title": title, "url": url,
                "publisher": "维基百科（中文）" if "wikipedia.org" in url else "",
                "accessed": TODAY, "tier": "S2",
            })
            have.add(url)
            added += 1
    return added


def main() -> int:
    touched = 0
    for adcode in sorted(set(PATCH) | set(OWNED)):
        path = PLACES / f"{adcode}.json"
        entry = json.loads(path.read_text(encoding="utf-8"))
        before = json.dumps(entry, ensure_ascii=False, sort_keys=True)

        for key, value in PATCH.get(adcode, {}).items():
            entry[key] = value

        added = sync_sources(entry)
        if adcode in PATCH:
            entry["status"] = "草稿"
            entry["updated"] = TODAY

        if json.dumps(entry, ensure_ascii=False, sort_keys=True) == before:
            print(f"{adcode} {entry['name']}: unchanged")
            continue
        path.write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        touched += 1
        print(f"{adcode} {entry['name']}: "
              f"alias={len(entry['alias'])} climate={len(entry['climate'])} "
              f"customs={len(entry['customs'])} foods={len(entry['foods'])} "
              f"people={len(entry['people'])} +{added} sources "
              f"= {len(entry['sources'])}")
    print(f"\n{touched} files written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
