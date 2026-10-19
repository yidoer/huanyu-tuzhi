"""从 Category:<地名>人 成员构建湖北 people 提案（只提案，不写 data/）。

准入条件（与山东一役同）：本人条目首段点名该地、非近现代、非寄居/祖籍他处。
"""
import json, pathlib, re, urllib.parse, collections

HERE = pathlib.Path(__file__).resolve().parent
P = json.loads((HERE / "_hb_cat_people.json").read_text(encoding="utf-8"))
CM = json.loads((HERE / "_hb_cat_members.json").read_text(encoding="utf-8"))
MAXP = 8

DYN = {"漢": "汉", "汉": "汉", "秦": "秦", "春秋": "春秋", "戰國": "战国", "战国": "战国",
       "三國": "三国", "三国": "三国", "西晉": "西晋", "東晉": "东晋", "晉": "晋", "晋": "晋",
       "南北朝": "南北朝", "隋": "隋", "唐": "唐", "五代": "五代", "北宋": "北宋",
       "南宋": "南宋", "宋": "宋", "遼": "辽", "辽": "辽", "金": "金", "元": "元",
       "明": "明", "明末": "明末", "清": "清"}


def era_of(cats):
    names = {c[9:] for c in cats if c.startswith("Category:")}
    for n in names:
        if n in ("中華人民共和國", "中华人民共和国", "中华人民共和国政治人物"):
            return "中华人民共和国"
        if n in ("中華民國", "中华民国"):
            return "民国"
    for n in names:
        m = re.match(r"^([一-龥]{1,3}?)朝", n)
        if m and m.group(1) in DYN:
            return DYN[m.group(1)]
        if n in DYN:
            return DYN[n]
        if n.endswith("人物") or n.endswith("官員") or n.endswith("官员"):
            for d in ("漢", "唐", "宋", "元", "明", "清", "金", "遼", "隋", "晉", "秦"):
                if d in n:
                    return DYN.get(d, d)
    m = re.search(r"Category:(\d+)世紀", " ".join(cats))
    if m:
        c = int(m.group(1))
        for lo, hi, d in [(1, 2, "汉"), (3, 6, "魏晋南北朝"), (7, 9, "唐"), (10, 13, "宋"),
                          (14, 17, "元明"), (18, 19, "清"), (20, 21, "近现代")]:
            if lo <= c <= hi:
                return d
    return None


HIST = {"汉", "魏晋南北朝", "南北朝", "晋", "东晋", "西晋", "三国", "秦", "春秋", "战国",
        "唐", "五代", "宋", "北宋", "南宋", "辽", "金", "元", "元明", "明", "明末", "清"}

STRONG = ("状元", "榜眼", "探花", "宰相", "丞相", "尚書", "尚书", "皇帝", "皇后", "名將", "名将",
          "軍事家", "军事家", "思想家", "文學家", "文学家", "詩人", "诗人", "畫家", "画家",
          "書法家", "书法家", "醫學家", "医学家", "經學家", "经学家", "科學家", "科学家",
          "起義", "起义", "農民", "农民", "領袖", "领袖", "道教", "佛教", "高僧", "名醫", "名医",
          "學者", "学者", "教育家", "革命", "將領", "将领", "元帥", "元帅", "名臣", "大臣",
          "數學家", "数学家", "天文學家", "天文学家")


def stem_of(cat: str, place: str) -> str:
    """分类名 -> 该地简称，用于「本人条目首段是否点名该地」。"""
    s = cat[:-1] if cat.endswith("人") else cat
    s = re.sub(r"(土家族|苗族|侗族|回族|自治)+", "", s)
    s = re.sub(r"(市|区|县|自治县|自治州|林区|州)$", "", s)
    return s or place


def note_of(ex, name):
    s = re.sub(r"\s+", " ", ex).strip()
    for cand in {name}:
        if cand:
            s = re.sub(r"^" + re.escape(cand) + r"\s*[（(][^）)]*[）)]\s*[，,]?", "", s)
    s = re.sub(r"^[（(][^）)]*[）)]\s*[，,]?", "", s).strip("，,。 ")
    if len(s) > 140:
        s = s[:140].rsplit("。", 1)[0] + "。"
    return s


def foreign_jiguan(ex: str, stem: str, place: str) -> bool:
    """科举寄籍：籍在此地、本人却是外县/外省人。

    两种写法都要认（地名与「人」之间常有村名等几个字）：
      - 「<本地>籍，<他处>人」  如「竹山縣籍，江西南昌府南昌縣塘東人」
      - 「<他处>人（<本地>籍）」 如「四川夔州府萬縣人（建始縣籍）」
    只收「人」落在本地者。不用「要求本地+人」的正向规则——那会误杀
    「容美（今湖北省鹤峰县容美镇）土司」这类本地土官（地名后接的是「土司」不是「人」）。
    """
    TOK = r"[一-龥]{2,8}?(?:縣|县|府|州|市|鎮|镇|衛|卫)"
    for m in re.finditer(r"籍[，,、]?\s*[^。]{0,20}?(" + TOK + r")[一-龥]{0,4}人", ex):
        if stem not in m.group(1) and place not in m.group(1):
            return True
    for m in re.finditer(r"(" + TOK + r")[一-龥]{0,4}人[（(][^）)]{0,12}籍", ex):
        if stem not in m.group(1) and place not in m.group(1):
            return True
    return False


prop = {}
for place, v in CM.items():
    ad, cat = v["adcode"], v["cat"]
    stem = stem_of(cat, place)
    cand = []
    for m in v["members"]:
        p = P.get(m)
        if not p:
            continue
        if any("小作品" in c or "消歧義" in c or "消歧义" in c for c in p["cats"]):
            continue
        e = era_of(p["cats"])
        if not e or e not in HIST:
            continue
        ex = p["extract"]
        if stem not in ex and place not in ex:          # 本人条目必须自述籍贯
            continue
        if re.search(r"中华人民共和国|中華人民共和國|中国共产党|中國共產黨|中華民國|中华民国|民國"
                     r"|寄居|客居|寓居|流寓|徙居|迁居|遷居|祖籍|原籍|籍貫|籍贯", ex):
            continue
        if foreign_jiguan(ex, stem, place):
            continue
        if re.search(r"中华人民共和国|中華人民共和國|中国共产党|中國共產黨|中華民國|中华民国",
                     " ".join(p["cats"])):
            continue
        note = note_of(ex, m)
        strong = any(k in note for k in STRONG)
        cand.append({"name": m, "era": e, "note": note,
                     "source": "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(m),
                     "_s": 1 if strong else 0, "_c": len(p["cats"])})
    cand.sort(key=lambda x: (-x["_s"], -x["_c"], x["name"]))
    if cand:
        prop[ad] = {"place": place, "cat": cat, "cand": cand[:MAXP]}

(HERE / "_hb_cat_proposal.json").write_text(
    json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
print("提案条目", len(prop), "候选", sum(len(v["cand"]) for v in prop.values()))
for ad, v in sorted(prop.items()):
    print(f"\n{ad} {v['place']}（{v['cat']}）")
    for c in v["cand"]:
        print(f"    {c['name']:22} {c['era']:6} {c['note'][:60]}")
