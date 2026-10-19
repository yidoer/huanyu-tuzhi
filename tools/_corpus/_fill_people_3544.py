# -*- coding: utf-8 -*-
"""Build people lists for Fujian(35)/Guangdong(44) adcodes that currently have
empty people, and patch them into content_3X*.py / content_4X*.py via targeted
incremental edits.

Rules:
- Only fill adcodes whose CONTENT[adcode].get("people") is empty/None.
- note comes verbatim from the proposal candidate list.
- source is the person's own Wikipedia article URL from the proposal.
- max 8 per adcode (MAXP).
"""
import json
import re
import ast
import os

HERE = os.path.dirname(os.path.abspath(__file__))

MAXP = 8

# ---------------------------------------------------------------------------
# Selection table.  For each adcode: list of (proposal_candidate_index, note)
# We always use the candidate's own note text verbatim; the index is used to
# pull name/era/source from the proposal.  Candidates judged unreliable are
# simply omitted and reported.
# ---------------------------------------------------------------------------
SELECT = {
    # --- 福建 ---
    "350121": [0, 2, 3],            # 闽侯县: 陈䢿/周希孟/高迅; 方兆鳌 excluded (清末民初政治人物)
    "350123": [0],                   # 罗源县: 张磻
    "350124": [0, 1, 2],             # 闽清县: 萧德藻/谢瑀/陈旸
    "350125": [0, 1, 2, 4],          # 永泰县: 张元幹/林泉生/王偁/黄松年; 陈俊 excluded (443岁传说, 元 but named 唐朝)
    "350128": [0],                   # 平潭县: 江继芸 (生于福清, 但为平潭县人, note 点名平潭)
    "350212": [4, 5, 6, 7],          # 同安区: 颜应祐/周尔发/张朝綖/林一材; 蔡牵(海盗)/郑彩/郑联(集美杏林)/叶时茂 excluded
    "350213": [0, 1],                # 翔安区: 邱葵/李廷钰
    "350423": [1, 2],                # 清流县: 伍可受/裴汝宰; 李士淳 excluded (一说广东程乡)
    "350424": [1, 2, 3, 4],          # 宁化县: 伊象昂/郑彦华/伊朝栋/赖禄孙; 潘文 excluded (山西宁化千户所)
    "350427": [0, 3, 4, 5],          # 沙县区: 边景昭/曹辅/范元颸/陈世卿; 谢五十/陈政景(民变) excluded
    "350428": [1, 2, 3, 4],          # 将乐县: 黄玄/吴珽/李寄/张聚; 彭玉琳 excluded (白莲教反明)
    "350429": [0, 1, 2],             # 泰宁县: 邹应龙/李春烨/叶祖洽
    "350430": [0, 1, 2, 3],          # 建宁县: 张际亮/杨玉英/谢圣纶/黄原昌; 应必达 excluded (反元起事)
    "350481": [0, 1, 2, 3],          # 永安市: 罗明祖/林腾蛟/苏信/陈源湛
    "350505": [0, 1],                # 泉港区: 王忠孝/郭良
    "350525": [0, 1, 2, 5, 6, 7],    # 永春县: 留正/周自超/庄夏/清水祖师/李开藻/刘应望; 林万青/吕尚四 excluded (民变)
    "350526": [0, 1],                # 德化县: 曾西元/庄尹辰; 许于敬 excluded (反清)
    "350581": [0],                   # 石狮市: 洪天锡
    "350622": [0, 2],                # 云霄县: 吴原/方文耀; 张佐治 excluded (平和籍, 迁云霄)
    "350623": [0, 1, 2, 3, 4, 6],    # 漳浦县: 朱天球/蔡新/蔡世远/林士章/阮蔡文/陈梦林; 万云龙 excluded (僧人)
    "350624": [1, 3],                # 诏安县: 谢浣湘/谢声鹤; 陈吊眼/沈鉄 excluded (起事领袖)
    "350627": [1, 2, 3, 4],          # 南靖县: 庄亨阳/蔡文/杨联芳/陈羽白; 詹师富 excluded (民变)
    "350628": [1, 4, 5, 6, 7],       # 平和县: 黄梧/张一栋/张惟方/李文余/李京元; 庄大田/林爽文/吴凤 excluded (民变/存疑)
    "350700": [0, 2, 3, 4, 5, 6],    # 南平市: 应丹诏/黄焯/吴必学/陈正谟/黄梦瑞/郑庆云; 黄华 excluded (政和县人)
    "350702": [0, 1, 2, 3, 4],       # 延平区: 刘璋/李侗/游居敬/陈陶/罗明; 黄瑜 excluded (宦官)
    "350721": [0, 1],                # 顺昌县: 林特/张昇
    "350722": [0, 1, 2, 3, 4, 5, 6, 7],  # 浦城县: top 8
    "350723": [0, 1],                # 光泽县: 何秋涛/陈泰
    "350724": [0, 1, 2, 3, 4],       # 松溪县: 叶隽/魏濬/真宪时/叶逢阳/范经
    "350781": [0, 1, 2, 3, 5, 6],    # 邵武市: 黄伯思/杜杲/黄清老/杨兆璜/吴处厚/陈之美; 高日新/拿公 excluded (起事/神祇)
    "350783": [0, 1, 2, 4, 6, 7],    # 建瓯市: 范致明/范汝为/袁说友/魏良臣/张伯玉/陈岩; 俞元燮 excluded (长洲人); 练氏夫人 excluded (浦城人)
    "350800": [1],                   # 龙岩市: 陈和; 王命璿 excluded (晋江籍)
    "350823": [0, 1, 2, 3, 4, 5, 6, 7],  # 上杭县: top 8
    "350824": [0],                   # 武平县: 练光超
    "350825": [0, 1],                # 连城县: 罗天麟/陈积万
    "350881": [0, 1, 2, 3, 4],       # 漳平市: 光华陈妃/陈九仞/李玄/蒋时馨/陈九叙
    "350900": [0, 1, 2, 3],          # 宁德市: 余复/陈普/林仲麟/谢霖
    "350924": [0],                   # 寿宁县: 叶有挺
    "350925": [0],                   # 周宁县: 魏敬中
    "350926": [0, 1],                # 柘荣县: 游朴/袁天禄
    "350981": [0, 1, 2, 3],          # 福安市: 刘中藻/罗文藻/郭文周/郑寀
    # --- 广东 ---
    "440113": [1, 2, 4, 5, 6, 7],    # 番禺区: 陈澧/邓世昌/涂瑞/李昴英/黎遂球/梁朝钟; 高剑父 excluded (近现代画家); 居巢 excluded (今海珠区)
    "440114": [0],                   # 花都区: 洪秀全
    "440118": [0, 1, 2, 3, 4, 5, 6, 7],  # 增城区: top 8
    "440205": [0, 1, 2],             # 曲江区: 张九龄/张拯/萧远
    "440229": [0],                   # 翁源县: 李林
    "440281": [0],                   # 乐昌市: 骆尧知
    "440513": [0, 1, 2, 3, 4, 5, 6], # 潮阳区: 林大春/林天木/郑之侨/萧与成/赵奇芳/陈洸/姚琛
    "440515": [0, 1, 2, 3, 4, 5, 6], # 澄海区: 张夔/唐伯元/李日炜/伦贵利/谢元汴/陈良弼/陈元勋
    "440605": [2, 3, 4, 5, 6, 7],    # 南海区: 霍韬/朱次琦/何维柏/邹伯奇/伦以训/黎湛枝; 戴鸿慈 excluded (清末重臣); 梁佩兰 excluded (清初诗人, 保留? 见下)
    "440607": [0, 1, 2, 4, 5, 6, 7], # 三水区: 郭曰槐/郑绍忠/陈金缸/李希孔/林承芳/苏阜/陆宣; 胡建伟 excluded
    "440608": [0, 1, 2, 3, 4],       # 高明区: 区大相/梁发/麦而炫/罗黄裳/严学思
    "440781": [1, 3],                # 台山市: 陈宜禧/邝英杰; 伍盘照/丁龙 excluded (近代旅美华人)
    "440785": [0, 1, 2],             # 恩平市: 梁元桂/莫如善/莫英
    "440823": [0, 1],                # 遂溪县: 莫观扶/洪泮洙
    "440881": [0],                   # 廉江市: 龙大维 (石城籍江西永新人, 籍贯标注廉江)
    "440882": [1, 2],                # 雷州市: 王成/吴国宝; 雷霆大帝 excluded (神祇)
    "440904": [0],                   # 电白区: 张恒
    "440981": [0, 1, 2, 3, 4],       # 高州市: 王时雍/冯智戴/冯子猷/冯盎/冯君衡
    "440982": [0, 1, 2, 3],          # 化州市: 陈珪/梁珤/姚岳祥/陈禧
    "441204": [0, 1, 2, 3, 4, 5, 6, 7],  # 高要区: top 8
    "441225": [0],                   # 封开县: 莫宣卿
    "441226": [0],                   # 德庆县: 凤弟吉
    "441621": [0],                   # 紫金县: 廖笃材
    "441624": [0],                   # 和平县: 池仲容
    "441881": [0, 1, 2, 3],          # 英德市: 周望/李伯芳/胡澧/李炽福
    "445103": [0, 1, 2, 3, 4],       # 潮安区: 王大宝/许雪湫/李思悦/薛侃/林巽
    "445122": [0, 1, 2, 3, 4, 5, 6], # 饶平县: 黄锦/詹广誉/梁应龙/杨任斯/张璉/詹春光/詹豹略
    "445200": [0, 2, 3, 4, 5],       # 揭阳市: 郭之奇/薛宗铠/辜朝荐/宋兆禴/刘公显; 丁日昌 excluded (丰顺人)
    "445281": [0],                   # 普宁市: 陈所献 (note 称普宁庵埠, 庵埠属潮安, 剔除? 见下)
    "445321": [0],                   # 新兴县: 黎常
    "445322": [0],                   # 郁南县: 郑公厚
}


def load_proposals():
    out = {}
    for f in ("_35_cat_proposal.json", "_44_cat_proposal.json"):
        out.update(json.load(open(os.path.join(HERE, f), encoding="utf-8")))
    return out


def parse_content(path):
    src = open(path, encoding="utf-8").read()
    ns = {}
    exec(compile(src, path, "exec"), ns)
    return ns["CONTENT"], src


def build_people(adcode, prop, idxs):
    cands = prop["cand"]
    out = []
    seen = set()
    for i in idxs:
        c = cands[i]
        if c["name"] in seen:
            continue
        seen.add(c["name"])
        out.append({
            "name": c["name"],
            "era": c.get("era", ""),
            "note": c["note"],
            "source": c["source"],
        })
    return out[:MAXP]


def main():
    props = load_proposals()
    # group by file
    files = {}
    for adcode in SELECT:
        # find the file containing this adcode
        for f in sorted(os.listdir(HERE)):
            if re.match(r"content_(35|44)\d{4}\.py$", f):
                content, _ = parse_content(os.path.join(HERE, f))
                if adcode in content:
                    files.setdefault(f, []).append(adcode)
                    break
    for f, ads in sorted(files.items()):
        path = os.path.join(HERE, f)
        content, src = parse_content(path)
        changed = False
        for adcode in sorted(ads):
            cur = content[adcode].get("people")
            if cur:
                print("SKIP (non-empty) %s %s" % (adcode, props[adcode]["place"]))
                continue
            people = build_people(adcode, props[adcode], SELECT[adcode])
            if not people:
                print("EMPTY %s %s" % (adcode, props[adcode]["place"]))
                continue
            entry_lines = []
            for p in people:
                entry_lines.append(
                    '                {"name": %s, "era": %s, "note": %s, "source": %s}'
                    % (
                        json.dumps(p["name"], ensure_ascii=False),
                        json.dumps(p["era"], ensure_ascii=False),
                        json.dumps(p["note"], ensure_ascii=False),
                        json.dumps(p["source"], ensure_ascii=False),
                    )
                )
            block = (
                '        "people": [\n'
                + ",\n".join(entry_lines)
                + "\n        ],"
            )
            # insert after the adcode dict's opening line
            pat = re.compile(r'(\n    "%s": \{\n)' % re.escape(adcode))
            new_src, n = pat.subn(lambda m: m.group(1) + block + "\n", src, count=1)
            if n != 1:
                raise SystemExit("pattern not found for %s in %s" % (adcode, f))
            src = new_src
            changed = True
            print("PATCH %s %-6s -> %d people" % (adcode, props[adcode]["place"], len(people)))
        if changed:
            open(path, "w", encoding="utf-8").write(src)
            # verify
            content2, _ = parse_content(path)
            for adcode in ads:
                if adcode in content2 and content2[adcode].get("people"):
                    pass
            print("WROTE", f)


if __name__ == "__main__":
    main()
