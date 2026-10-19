# -*- coding: utf-8 -*-
"""_sd_evidence.py — 为山东 customs/layout 缺口条目汇总「可核证据」。

三路证据：
  1. 条目自己的语料：信息框 dialect / 名称由来 / 民族，以及含民俗关键词的句子；
  2. 父市语料里点到本区县的句子（方言归属、非遗、特产、古镇等）；
  3. 国家级非遗名录（S1，_ih_shandong.json）里申报地区含本区县的项目。

只读，不写。用法： python -I _sd_evidence.py [adcode ...]
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(HERE, "_corpus", "wiki_cn")
PLACES = os.path.normpath(os.path.join(HERE, "..", "..", "data", "places"))
REG = os.path.join(HERE, "_ih_shandong.json")

CITY = {  # 前4位 -> 市 adcode
    "3701": "370100", "3702": "370200", "3703": "370300", "3704": "370400",
    "3705": "370500", "3706": "370600", "3707": "370700", "3708": "370800",
    "3709": "370900", "3710": "371000", "3711": "371100", "3713": "371300",
    "3714": "371400", "3715": "371500", "3716": "371600", "3717": "371700",
}

# 民俗 / 文化证据的关键词（分档，避免噪声）
STRONG = ("民俗", "风俗", "庙会", "灯会", "节庆", "传统节日", "非物质文化遗产", "非遗",
          "曲艺", "戏曲", "传说", "民歌", "秧歌", "武术", "拳", "剪纸", "年画",
          "泥塑", "刺绣", "柳编", "草编", "鼓", "风筝", "面塑", "工艺", "名吃",
          "小吃", "特产", "名产", "语言", "方言", "宗教", "民族", "信仰")


def strip_markup(s: str) -> str:
    s = re.sub(r"<ref[^>]*/>", "", s)
    s = re.sub(r"<ref.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    for _ in range(4):
        s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"\{\|.*?\|\}", "", s, flags=re.S)
    s = re.sub(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\[\]]*)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", "", s)
    s = re.sub(r"'''''|'''|''", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    return s


def infobox_field(raw: str, key: str) -> str:
    """信息框单行字段。注意用 [ \t] 而非 \\s——\\s 会跨行吞掉下一个字段。"""
    m = re.search(r"^[ \t]*\|[ \t]*" + re.escape(key) + r"[ \t]*=[ \t]*(.*?)[ \t]*\r?$",
                  raw, flags=re.M)
    if not m:
        return ""
    v = m.group(1).strip()
    # [[山东省]][[济南市]] -> 山东省济南市
    v = re.sub(r"\[\[[^\[\]|]*\|([^\[\]]*)\]\]", r"\1", v)
    v = re.sub(r"\[\[([^\[\]]*)\]\]", r"\1", v)
    v = v.lstrip("|").strip()
    return "" if v.lower() in ("post code", "phone code", "") else v


def sentences(text: str, words) -> list[str]:
    text = re.sub(r"\s+", " ", strip_markup(text))
    out = []
    for chunk in re.split(r"(?<=[。！？；])", text):
        chunk = chunk.strip()
        if 8 < len(chunk) < 400 and any(w in chunk for w in words):
            out.append(chunk)
    return out


def main():
    args = sys.argv[1:]
    rows = json.loads(open(REG, encoding="utf-8").read())
    if not args:
        for f in sorted(glob.glob(os.path.join(PLACES, "37*.json"))):
            d = json.load(open(f, encoding="utf-8"))
            if d.get("level") == "county" and (not d.get("customs") or not d.get("layout")):
                args.append(d["adcode"])
    for ad in args:
        hits = glob.glob(os.path.join(CORPUS, ad + "_*.txt"))
        d = json.load(open(os.path.join(PLACES, ad + ".json"), encoding="utf-8"))
        raw = open(hits[0], encoding="utf-8").read() if hits else ""
        city = CITY.get(ad[:4], "")
        cf = glob.glob(os.path.join(CORPUS, city + "_*.txt")) if city else []
        craw = open(cf[0], encoding="utf-8").read() if cf else ""

        print(f"\n{'='*78}\n{ad} {d['name']}  parent={city}  "
              f"customs={int(bool(d.get('customs')))} layout={int(bool(d.get('layout')))}")
        print(f"  level={d['level']} 现有 summary: {(d.get('summary') or '')[:90]}")
        for k in ("dialect", "nameorigin", "usedname", "types", "Belong", "division"):
            v = infobox_field(raw, k)
            if v:
                print(f"  [infobox {k}] {v!r}")
        # 名录（S1）
        stem = d["name"][:-1] if len(d["name"]) > 1 else d["name"]
        cand = {d["name"], stem + "区", stem + "县", stem + "市"}
        got = [r for r in rows
               if any(w in re.sub(r"\s+", "", r.get("province") or "") for w in cand)]
        if got:
            print("  [S1 名录] " + "；".join(
                f"{r['title']}（{r['type']}，{re.sub(r'</br>', '', r['rx_time'])}）" for r in got))
        # 本条目语料的民俗句
        own = sentences(raw, STRONG)
        if own:
            print("  [本条目语料]")
            for s in own[:14]:
                print("    ·", s[:300])
        # 父市语料点到本区县的句子
        if craw:
            names = [d["name"]] + ([stem + "区", stem + "县", stem + "市"]
                                   if len(d["name"]) > 2 else [])
            seen = set()
            out = []
            for n in names:
                for m in re.finditer(re.escape(n), strip_markup(craw)):
                    seg = strip_markup(craw)[max(0, m.start() - 150):m.start() + 200]
                    seg = re.sub(r"\s+", " ", seg)
                    for s in re.split(r"(?<=[。！？；])", seg):
                        s = s.strip()
                        if n in s and 8 < len(s) < 300 and s not in seen:
                            seen.add(s)
                            if any(w in s for w in STRONG) or "方言" in s or "語" in s:
                                out.append(s)
            if out:
                print("  [父市语料]")
                for s in out[:12]:
                    print("    ·", s[:300])


if __name__ == "__main__":
    main()
