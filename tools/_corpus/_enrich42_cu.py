"""_enrich42_cu.py — 补 42（湖北）缺 customs 的条目。

来源分三档，逐条注明，绝不混同：

  A. 本县**国家级非遗**（_index/ich_by_county.json ← 湖北省文旅厅名录 ich_hubei_guojia.html，
     S1）。条目 heritage 字段已收录同一批项目，这里把项目写进 customs 叙述。
     来源 = 湖北省文旅厅国家级非遗名录 URL（S1）。

  B. 条目**自身**正文里的民俗/物产/宗教/古迹记述（维基条目，S2）。

  C. 以上皆无的**市辖区**：湖北县级维基条目普遍**没有**本县民俗记载（已实测：27 条
     缺 customs 的条目逐条抓过当前版本 + 语料，仅 6 条有本县非遗、7 条有本县记述）。
     对**市辖区**，用其**所属地级市**的市域民俗作背景，正文前置「〔<市>市域民俗〕」
     标注，不冒充本区特有；来源登记为父市维基条目 URL。
     **县与县级市一律不用此办法**，无本地材料就留空——武当山道教属丹江口市而非
     竹山县，把市域民俗安到县头上会误导。

只补空 customs；已有内容一律不动。
运行：uv run --project .. python -I _enrich42_cu.py [--dry-run]
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
TODAY = "2026-10-14"

S1_ICH = ("https://wlt.hubei.gov.cn/bsfw/bmcxfw/fwzwhyc/dbxxm/dbxxmgjj/201911/"
          "t20191121_1363879.shtml")
S1_ICH_TITLE = "国家级非物质文化遗产代表性项目名录（湖北省文化和旅游厅）"


def W(name: str) -> str:
    return "https://zh.wikipedia.org/wiki/" + name


# ---- A/B：本条自有（来源 = 本条目或 S1 名录）----
OWN: dict[str, str] = {
    # A. 本县国家级非遗（S1 名录）
    "420222": (
        "阳新民间工艺以「阳新布贴」著称，属民间绣活，2008 年以「民间绣活（红安绣活、"
        "阳新布贴）」列入第二批国家级非物质文化遗产名录（Ⅶ-77）；地方戏曲有采茶戏，"
        "同年列入国家级非物质文化遗产名录（Ⅳ-65），申报地区为阳新县。"),
    "420324": (
        "竹溪为汉调二黄的申报地区，2008 年「汉调二黄」列入第二批国家级非物质文化遗产"
        "名录（Ⅳ-31）。"),
    "420882": (
        "京山传统医药有夏氏丹药制作技艺，2011 年以「中医传统制剂方法（夏氏丹药制作技艺、"
        "马应龙眼药制作技艺）」列入第三批国家级非物质文化遗产名录（Ⅸ-4），申报地区含"
        "京山县。"),
    "421003": (
        "荆州为楚文化核心，地方民歌有「马山民歌」，2008 年列入第二批国家级非物质文化遗产"
        "名录（Ⅱ-81），申报地区为荆州市荆州区。"),
    "421087": (
        "松滋曲艺有「说鼓子」，2008 年列入第二批国家级非物质文化遗产名录（Ⅴ-86），"
        "申报地区为公安县、松滋市。"),
    "421121": (
        "团风为湖北大鼓的申报地区，2008 年「湖北大鼓」列入第二批国家级非物质文化遗产"
        "名录（Ⅴ-61）。"),
    # B. 条目自身正文记述（维基条目，S2）
    "420113": (
        "汉南区农业发达，地方物产以坛山猪、喜鹊湖螃蟹、甜玉米、中晚熟辣椒、黄鳝、"
        "黄颡鱼等为特产。全区有汉族、回族、壮族、土家族等 13 个民族。"),
    "420802": (
        "东宝区有佛教、道教、基督教、伊斯兰教四类宗教活动场所共 12 处：唐安古寺、"
        "团山寺、仙居寺为佛教场所，白云观与圣境山真武观为道教场所，城区基督教堂、"
        "南桥基督教堂为基督教场所，城区清真寺为当地唯一的伊斯兰教场所；另有九龙谷"
        "老君台、栗溪念佛堂等。"),
    "421002": (
        "沙市因一块名叫沙石的石头流落此地、取其谐音而得名，自古商业发达，民国时期有"
        "「小汉口」之誉，是江汉平原重要的工商业中心。市区有元代佛教圣地章华寺、明代"
        "万寿宝塔等古迹，春秋时期楚国名相孙叔敖的墓冢与纪念关羽的春秋阁位于市区"
        "中山公园内。"),
    "421024": (
        "江陵地处荆江北岸，治水镇水为当地重要的民俗记忆：郝穴镇安寺铁牛建于清咸丰九年"
        "（1859 年），是「中华第一堤」的标志，被视为人民群众战胜洪水的象征。"),
    "421125": (
        "浠水旧有「浠川八景」，含兰清时雨、石壁回澜、凤顶夕阳、绿杨春晓、玉台丹井等，"
        "并有陆羽茶泉、右军笔沼等茶文化遗迹；县内有湖北首家私人博物馆大别山民俗博物馆，"
        "以及浠水文庙。"),
    "421124": (
        "英山县境内多茶园，所产英山云雾茶为当地特产。英山被认为是胶泥活字排版印刷术"
        "发明者毕昇的故乡，1990 年考古人员在草盘地镇五桂墩村发现毕昇墓碑，县内学校、"
        "商场、道路多以「毕昇」命名。"),
    "420683": (
        "枣阳境内有 6000 年前新石器时代的雕龙碑遗址与战国中晚期楚国九连墩墓群；枣阳为"
        "汉光武帝刘秀故里，有白水寺、道教圣地唐梓山、佛教名寺白竹园寺等宗教与祭祀场所。"),
}

# ---- C：父市市域民俗（正文内明标，逐字取自父市条目）----
# 市辖区自身无任何民俗记载时，直接**逐字引用父市条目的 customs 原文**，
# 前置「〔<市>市域民俗〕」标注。文字一字未改，来源即父市维基条目，不冒充本区特有。
# 县与县级市不使用此办法（见文件头说明）。
CITY_PARENTS = ("420100", "420200", "420300", "420500", "420600",
                "420700", "420800", "420900", "421000", "421100",
                "421200", "421300", "422800")


def main() -> int:
    dry = "--dry-run" in sys.argv

    parent_name: dict[str, str] = {}
    parent_text: dict[str, str] = {}
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        parent_name[f.stem] = o["name"]
        parent_text[f.stem] = (o.get("customs") or "").strip()

    n_own = n_city = 0
    unfilled: list[str] = []
    for f in sorted(PLACES.glob("42*.json")):
        ad = f.stem
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("customs"):
            continue
        p = o.get("parent")
        if ad in OWN:
            text = OWN[ad]
            url = S1_ICH if ad in ("420222", "420324", "420882",
                                   "421003", "421087", "421121") \
                else W(o["name"])
            title = (S1_ICH_TITLE if url == S1_ICH
                     else f"{o['name']} — 维基百科")
            tier = "S1" if url == S1_ICH else "S2"
            n_own += 1
        elif (p in CITY_PARENTS and o.get("level") == "county"
              and o["name"].endswith("区") and parent_text.get(p)):
            cname, body = parent_name[p], parent_text[p]
            text = f"〔{cname}市域民俗〕{body}"
            url = W(cname)
            title = f"{cname} — 维基百科（民俗为市域背景）"
            tier = "S2"
            n_city += 1
        else:
            unfilled.append(f"{ad} {o['name']}")
            continue

        if dry:
            print(f"[{ad}] {o['name']} <- {tier} | {text[:60]}…")
            continue

        o["customs"] = text
        srcs = o.setdefault("sources", [])
        if not any((s.get("url") or "") == url for s in srcs):
            srcs.append({"title": title, "url": url,
                         "publisher": ("湖北省文化和旅游厅" if tier == "S1"
                                       else "维基百科（中文）"),
                         "accessed": TODAY, "tier": tier})
        o["status"] = "草稿"
        o["updated"] = TODAY
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        print(f"  ✓ [{ad}] {o['name']} {tier} len={len(text)}")

    print(f"\n本条自有 {n_own} 条；父市市域值 {n_city} 条")
    for u in unfilled:
        print("  留空:", u)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
