"""qa_europe_summary.py — 复核生成层摘要的**归属正确性**

`build_europe_summary.py` 从维基导语里抽摘要，风险是抽到同名异地的条目：
马耳他两个「拉巴特」都被写成摩洛哥首都拉巴特，就是通名白名单一路放行的结果。
写盘时已经加了「必须出现国家名或父级名」的闸门，但在此之前写入的数据需要复核。

本脚本对每一条欧洲 summary 做同样的检查，把可疑的列出来：
  * 摘要里既没有所属国家名，也没有父级政区名 —— 可疑；
  * 摘要出现在「跨洲错配」的词（摩洛哥、法国、西班牙… 而所属国不是它）—— 高度可疑。

发现可疑就打印 adcode 与摘要，供人工判定；`--clear` 会把可疑条目的 summary
清空并恢复 `待补充`（只清 summary/stats，保留边界来源与名称）。

用法：
    uv run python qa_europe_summary.py
    uv run python qa_europe_summary.py --clear
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"

EUROPE = {
    "020", "040", "056", "070", "100", "112", "191", "196", "203", "208", "233",
    "246", "250", "276", "300", "336", "348", "352", "372", "380", "428", "438",
    "440", "442", "470", "492", "498", "499", "528", "578", "616", "620", "642",
    "643", "674", "688", "703", "705", "724", "752", "756", "804", "807", "826",
}

# 非欧洲国家/地区名：摘要里出现这些，而所属国又不是它，基本可以断定抽错了。
FOREIGN = ("摩洛哥", "阿尔及利亚", "突尼斯", "利比亚", "埃及", "以色列", "黎巴嫩",
           "土耳其", "伊朗", "伊拉克", "沙特", "印度", "巴基斯坦", "孟加拉",
           "日本", "韩国", "朝鲜", "越南", "泰国", "缅甸", "柬埔寨", "老挝",
           "印尼", "菲律宾", "马来西亚", "新加坡", "澳大利亚", "新西兰",
           "加拿大", "墨西哥", "巴西", "阿根廷", "智利", "秘鲁", "美国",
           "南非", "尼日利亚", "肯尼亚", "埃塞俄比亚", "加纳")

# 含上面某个国名做**子串**的地名，必须先剔掉再比。
# 「巴西利卡塔大区」（Basilicata）里就有「巴西」，实测被误判成跨洲错配、
# 连摘要一起清掉了——判「错配」这种事，宁可少报也不能误伤。
# 「多加纳」是圣马力诺的 Dogana，里面含「加纳」。
FALSE_FRIENDS = ("巴西利卡塔", "巴西南里奥", "新巴西", "巴西莱", "巴西安",
                 "加纳利", "加纳莱", "多加纳", "蒙大拿", "伊拉克利翁", "伊拉克里翁")

# 国名出现在这些语境里是**正常内容**，不是抽错条目：
#   「土耳其裔人口占比超过一半」——民族构成
#   「市镇名称源自土耳其语」——地名语源
#   「与美国隔白令海峡相望」——位置关系（由 _is_neighbor 判定）
FOREIGN_OK = ("土耳其裔", "土耳其语", "土耳其人", "土耳其族", "希腊裔", "希腊语",
              "阿拉伯裔", "阿拉伯语", "华裔", "华人", "意大利裔", "德语", "法语")


def main() -> int:
    ap = argparse.ArgumentParser(description="复核欧洲摘要归属")
    ap.add_argument("--clear", action="store_true", help="清空可疑条目的 summary")
    args = ap.parse_args()

    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    by = {str(p["adcode"]): p for p in idx["places"]}
    eu_prov = {a for a, p in by.items()
               if p.get("level") == "province" and str(p.get("parent")) in EUROPE}
    # 国家条目本身不参与「须提及所属国」的检查：它的摘要开头就是国名
    # （「安道尔是位于比利牛斯山脉…」），而 country/parent 对它没有意义。
    europe = eu_prov | {a for a, p in by.items()
                        if p.get("level") == "city" and str(p.get("parent")) in eu_prov}
    eu_city = {a for a, p in by.items()
               if p.get("level") == "city" and str(p.get("parent")) in eu_prov}

    bad_unnamed, bad_foreign = [], []
    for a in sorted(europe):
        f = PLACES / f"{a}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        summ = o.get("summary") or ""
        if not summ:
            continue
        # 所属国名
        p = by.get(a, {})
        country = by.get(str(p.get("parent")))
        while country and str(country.get("adcode")) not in EUROPE:
            country = by.get(str(country.get("parent")))
        parent = by.get(str(p.get("parent")))

        named = any(c and c.get("name") and c["name"] in summ
                    for c in (country, parent))
        if not named:
            # 也接受「历史/地理区域名」：捷克各州的导语写「位于波希米亚西北部」
            # 而不提「捷克」，阿拉贡写「位于伊比利亚半岛」而不提「西班牙」。
            # 这些是该国的地理区域，属于正常写法，不是错配。
            REGIONS = {
                "203": ("波希米亚", "摩拉维亚", "西里西亚", "捷克"),
                "724": ("伊比利亚半岛", "伊比利亚", "西班牙"),
                "380": ("意大利", "亚平宁", "西西里", "撒丁"),
                "300": ("希腊", "爱琴", "伯罗奔尼撒", "克里特"),
                "616": ("波兰", "西里西亚", "波美拉尼亚", "马佐夫舍"),
                "250": ("法国", "诺曼底", "布列塔尼", "普罗旺斯", "阿尔萨斯"),
                "276": ("德国", "巴伐利亚", "萨克森", "黑森", "施瓦本"),
                # 俄罗斯的条目导语习惯先写联邦管区／地理区，而不提「俄罗斯」。
                # 「属西伯利亚联邦管区」「位于东欧平原东部」「南接图瓦」都是正确表述。
                "643": ("俄罗斯", "联邦管区", "西伯利亚", "伏尔加", "乌拉尔",
                        "高加索", "远东", "东欧平原", "北冰洋", "里海", "叶尼塞",
                        "哈萨克斯坦", "蒙古国", "克里米亚"),
                # 乌克兰：塞瓦斯托波尔的导语写「位于克里米亚半岛西南岸」。
                "804": ("乌克兰", "克里米亚", "第聂伯", "黑海"),
                # 英国：苏格兰写「联合王国四个构成国之一」，威尔士写「英国威尔斯」。
                "826": ("英国", "联合王国", "大不列颠", "英格兰", "苏格兰",
                        "威尔士", "北爱尔兰", "不列颠"),
                # 马耳他：戈佐岛上的市镇导语只提「戈佐岛」。
                "470": ("马耳他", "戈佐", "科米诺"),
                # 克罗地亚：萨格勒布县环绕首都，导语只提「萨格勒布市」。
                "191": ("克罗地亚", "萨格勒布", "达尔马提亚", "斯拉沃尼亚", "伊斯特拉"),
                "688": ("塞尔维亚", "伏伊伏丁那", "科索沃", "舒马迪亚"),
                "100": ("保加利亚", "巴尔干", "色雷斯", "多布罗加", "罗多彼"),
                "642": ("罗马尼亚", "特兰西瓦尼亚", "瓦拉几亚", "摩尔达维亚", "多布罗加"),
            }
            cc = str((country or {}).get("adcode") or "")
            named = any(w in summ for w in REGIONS.get(cc, ()))
        if not named:
            bad_unnamed.append((a, o.get("name"), summ[:70]))
        own = (country.get("name") if country else "") or ""
        probe = summ
        for ff in FALSE_FRIENDS:
            probe = probe.replace(ff, "")
        # 「与X接壤」「隔X相望」「邻X」这类是**位置描述**，不是错配。
        # 楚科奇与美国隔白令海峡相望、滨海边疆区与朝鲜接壤，都是条目里正确的事实，
        # 把它们当作跨洲错配清掉，等于删掉真内容。
        import re as _re
        def _is_neighbor(text: str, word: str) -> bool:
            for m in _re.finditer(_re.escape(word), text):
                ctx = text[max(0, m.start() - 12): m.end() + 12]
                if _re.search(r"(接壤|相邻|邻国|边境|相望|隔海|隔[^，。]{0,6}海|以东|以西|以南|以北|南邻|北邻|东邻|西邻|南接|北接|东接|西接|毗邻|邻$|边界|支持)", ctx):
                    return True
            return False

        for w in FOREIGN:
            if w not in probe or w in own:
                continue
            if _is_neighbor(probe, w):
                continue
            # 语源／民族构成里的国名是正常内容（「名称源自土耳其语」「土耳其裔」）
            if any(ok in probe for ok in FOREIGN_OK):
                continue
            bad_foreign.append((a, o.get("name"), w, summ[:70]))
            break

    print(f"检查欧洲摘要 {len(europe)} 条范围")
    print(f"\n未提及所属国/父级的 {len(bad_unnamed)} 条：")
    for a, n, s in bad_unnamed[:30]:
        print(f"  {a} {n}: {s}")
    print(f"\n疑似跨洲错配的 {len(bad_foreign)} 条：")
    for a, n, w, s in bad_foreign[:30]:
        print(f"  {a} {n}（出现「{w}」）: {s}")

    if args.clear:
        target = {a for a, *_ in bad_unnamed} | {a for a, *_ in bad_foreign}
        n = 0
        for a in sorted(target):
            f = PLACES / f"{a}.json"
            o = json.loads(f.read_text(encoding="utf-8"))
            if not (o.get("summary") or o.get("stats")):
                continue
            o["summary"] = ""
            o["stats"] = {}
            o["sources"] = [s for s in (o.get("sources") or [])
                            if s.get("tier") == "S0"]
            o["status"] = "待补充"
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            n += 1
        print(f"\n已清空 {n} 条可疑摘要")
    return 1 if (bad_unnamed or bad_foreign) and not args.clear else 0


if __name__ == "__main__":
    sys.exit(main())
