# -*- coding: utf-8 -*-
"""_x_sh37e_claims.py — verify each planned alias/customs/foods claim is in the corpus."""
import io
import pathlib
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
from zhconv import convert as _zh

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"


def simp(s):
    return _zh(s, "zh-hans")


_c = {}


def corpus(name):
    if name in _c:
        return _c[name]
    t = ""
    for d in (WIKI, WIKI2):
        for ext in (".txt", ".md"):
            p = d / f"{name}{ext}"
            if p.exists():
                t = simp(p.read_text(encoding="utf-8", errors="replace"))
                break
        if t:
            break
    _c[name] = t
    return t


def names():
    out = {}
    for f in PLACES.glob("37*.json"):
        import json
        d = json.loads(f.read_text(encoding="utf-8"))
        out[d["adcode"]] = (d["name"], d.get("parent", ""))
    return out


N = names()
PAR = {}
for ad, (nm, pa) in N.items():
    PAR[ad] = corpus(N.get(pa, ("",))[0]) if pa else ""

# (adcode, field, [phrases that must ALL be found somewhere in own+parent])
CLAIMS = [
    ("371302", "alias", ["启阳", "开阳", "兰山"]),
    ("371302", "customs", ["鲁哀公", "启阳邑", "避汉景帝刘启讳", "开阳", "琅琊王", "刘京", "沂州", "临沂水", "兰山县"]),
    ("371323", "customs", ["东莞县", "沂水县", "殡葬", "全免"]),
    ("371325", "alias", ["鄪邑"]),
    ("371327", "customs", ["莒国", "大店镇", "山东省政府"]),
    ("371402", "foods", ["羊肠子", "撅腚豆腐", "德州西瓜"]),
    ("371403", "customs", ["京津门户", "九达天衢", "匡五县", "吴匡五"]),
    ("371422", "alias", ["胡苏", "临津", "宁津"]),
    ("371422", "customs", ["胡苏亭", "临津县", "卧牛岗", "金天会六年"]),
    ("371422", "foods", ["大柳面", "长官包子", "保店驴肉"]),
    ("371423", "alias", ["无棣", "西无棣", "庆云"]),
    ("371425", "alias", ["齐河", "金大定八年"]),
    ("371426", "foods", ["老豆腐"]),
    ("371427", "alias", ["齐晋会盟之要津"]),
    ("371427", "foods", ["布袋鸡", "宋楼火烧", "老豆腐"]),
    ("371428", "alias", ["武城"]),
    ("371428", "foods", ["煊饼"]),
    ("371482", "alias", ["祝柯", "祝阿", "禹息故城", "禹城"]),
    ("371482", "foods", ["功能糖"]),
    ("371503", "alias", ["茌山", "茌平"]),
    ("371503", "customs", ["水经", "应劭", "黄河冲积平原"]),
    ("371521", "alias", ["阳谷亭", "开皇十六年"]),
    ("371522", "alias", ["莘邑", "大业二年"]),
    ("371524", "alias", ["名柯", "东阿"]),
    ("371524", "foods", ["阿胶", "贡品"]),
    ("371525", "alias", ["冠氏县"]),
    ("371526", "alias", ["书画艺术之乡"]),
    ("371526", "foods", ["老豆腐"]),
    ("371581", "alias", ["古清河"]),
    ("371600", "foods", ["青阳宴席", "马蹄火烧", "杜桥豆腐皮", "邹平炸四鲜", "魏集烧鸡",
                         "大山烧鸡", "西董豆腐", "魏集驴肉", "佘家锅子饼", "西瓜豆瓣酱",
                         "赵氏扒鸡", "油煎锅贴", "咸鸭蛋", "千张粉皮", "烧羊排", "梨醋", "酸浆豆腐"]),
    ("371602", "people", ["杜受田"]),
    ("371602", "customs", ["杜受田故居", "三河湖", "秦皇台", "渤海革命纪念园"]),
    ("371603", "people", ["苏兆登", "苏敬衡", "张衍鲁", "张衍熙", "丁汝夔"]),
    ("371603", "alias", ["招安", "龚遂", "沾化"]),
    ("371603", "customs", ["富国村", "古城镇"]),
    ("371621", "people", ["东方朔", "胡旦", "李之芳", "李本楠", "陈三策", "陈西林",
                          "袁化中", "傅上瑞", "李师敏", "王继恩", "陈永玲", "陈喜庆",
                          "陈同海", "信长星", "魏炳波", "张广宁", "孙昌华"]),
    ("371621", "alias", ["厌次", "武定州", "惠民"]),
    ("371622", "alias", ["韩信", "笃河之阳"]),
    ("371625", "people", ["董永", "任恺", "蒋少游"]),
    ("371681", "foods", ["邹平炸四鲜"]),
    ("371702", "customs", ["牡丹之都", "书画之乡", "戏曲之乡", "曲艺之乡", "武术之乡", "民间艺术之乡"]),
    ("371703", "alias", ["范蠡", "陶"]),
    ("371703", "customs", ["鬷夷氏", "曹叔振铎", "558"]),
    ("371721", "alias", ["曹州", "曹县"]),
    ("371722", "alias", ["单父", "单卷"]),
    ("371722", "people", ["单卷"]),
    ("371723", "alias", ["郜国", "成武"]),
    ("371723", "people", ["孙期"]),
    ("371724", "alias", ["大野泽"]),
    ("371724", "customs", ["戏曲之乡", "农民绘画之乡", "麒麟", "巨野教案"]),
    ("371725", "alias", ["郓", "万安县"]),
    ("371726", "alias", ["鄄邑", "鄄城"]),
    ("371726", "people", ["吴隐之"]),
    ("371726", "customs", ["孙膑", "尧帝陵", "雷泽湖", "人发"]),
    ("371728", "alias", ["东昏", "东明"]),
    ("371728", "customs", ["煮枣", "樊哙", "东昏县"]),
]

for ad, fld, phrases in CLAIMS:
    nm = N.get(ad, ("?",))[0]
    hay = corpus(nm) + "\n" + PAR.get(ad, "")
    miss = [p for p in phrases if p not in hay]
    tag = "OK  " if not miss else "MISS"
    print(f"{tag} {ad} {nm:6} {fld:8} " + ("—" if not miss else "缺: " + ",".join(miss)))
