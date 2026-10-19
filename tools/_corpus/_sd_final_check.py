# -*- coding: utf-8 -*-
"""终检（收敛版）：只看**本次新写入**的 customs/layout 句子。

对每个被改条目，取当前 customs/layout 里「备份中没有的」句子（即我写的），
核其 3-gram 是否落在 own / city / reg 证据池。未命中即报告。
保留数字（不做 0-9 剥离），避免把年份误判成无据。
"""
import glob, json, os, re
import zhconv

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "_corpus", "wiki_cn")
PLACES = os.path.normpath(os.path.join(HERE, "..", "..", "data", "places"))
BAK = os.path.join(HERE, "_bak_37_20261014")
CITY = {"3701": "370100", "3702": "370200", "3703": "370300", "3704": "370400",
        "3705": "370500", "3706": "370600", "3707": "370700", "3708": "370800",
        "3709": "370900", "3710": "371000", "3711": "371100", "3713": "371300",
        "3714": "371400", "3715": "371500", "3716": "371600", "3717": "371700"}


def nm(s, keep_digit=False):
    s = zhconv.convert(s, "zh-cn")
    s = s.replace("[[", "").replace("]]", "")
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    pat = r"[。，、；：（）()\s·「」『』\-—–…！？,\.'\"]"
    if not keep_digit:
        pat += r"0-9"
    return re.sub(pat, "", s)


def raw(ad):
    h = glob.glob(os.path.join(CORPUS, ad + "_*.txt"))
    return open(h[0], encoding="utf-8").read() if h else ""


REG = nm("\n".join(json.dumps(r, ensure_ascii=False)
                   for r in json.loads(open(os.path.join(HERE, "_ih_shandong.json"),
                                            encoding="utf-8").read())), keep_digit=True)

STOP = set("的在与及和了为是被由至从等也其此这那所年月中人地市区县市域值方言属"
           "中国传统全国非物质文化遗项目名录国家级省市镇村境内有一二三")

flagged = []
for bf in sorted(glob.glob(os.path.join(BAK, "*.json"))):
    ad = os.path.basename(bf)[:-5]
    a = json.load(open(bf, encoding="utf-8"))
    b = json.load(open(os.path.join(PLACES, ad + ".json"), encoding="utf-8"))
    old = (a.get("customs") or "") + "。" + (a.get("layout") or "")
    new = (b.get("customs") or "") + "。" + (b.get("layout") or "")
    if new == old:
        continue
    own = nm(raw(ad), keep_digit=True)
    city = nm(raw(CITY.get(ad[:4], "")), keep_digit=True)
    pool = own + city + REG
    for seg in re.split(r"[。；]", new):
        seg = seg.strip()
        if seg in old or len(seg) < 12:
            continue
        core = nm(seg, keep_digit=True)
        grams = [core[i:i+3] for i in range(len(core) - 2)
                 if not set(core[i:i+3]) & STOP]
        if grams and not any(g in pool for g in grams):
            flagged.append((ad, b["name"], seg))

print(f"新写入句子中无证据支撑者 {len(flagged)} 句：")
for ad, name, seg in flagged:
    print(f"  ! {ad} {name}: {seg}")
