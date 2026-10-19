# -*- coding: utf-8 -*-
"""_sd_prose.py — 打印缺口条目语料的**正文散文**（去信息框/行政区划/参考/外链）。

用法： python -I _sd_prose.py [adcode ...]    不给参数则打印全部缺口条目。
只读。目的是看这篇文章到底写没写「民俗」「聚落/地理格局」。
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

DROP_SECTIONS = ("行政区划", "参考文献", "外部链接", "参见", "注释", "人口",
                 "友好城市", "姊妹城市", "注釋", "外部連結", "参考資料")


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
    s = re.sub(r"^[#*:;].*$", "", s, flags=re.M)   # 去掉列表行
    s = re.sub(r"[ \t ]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()


def drop_template(raw: str, start_pat: str) -> str:
    """删掉从 start_pat 起的整个模板——花括号配平，嵌套模板（{{multiple image}}）也算在内。"""
    m = re.search(start_pat, raw)
    if not m:
        return raw
    i = raw.index("{{", m.start())
    depth = 0
    j = i
    while j < len(raw) - 1:
        if raw[j:j + 2] == "{{":
            depth += 1
            j += 2
            continue
        if raw[j:j + 2] == "}}":
            depth -= 1
            j += 2
            if depth == 0:
                break
            continue
        j += 1
    return raw[:i] + raw[j:]


def prose_of(path: str) -> str:
    raw = open(path, encoding="utf-8").read()
    raw = drop_template(raw, r"\{\{Infobox[ _]")
    raw = drop_template(raw, r"\{\{Infobox\b")
    raw = re.sub(r"\{\{PRC admin/children.*?\}\}", "", raw, flags=re.S)
    raw = re.sub(r"\{\{PAGENAMEBASE\}\}", "", raw)
    parts = re.split(r"\n(={2,4})\s*(.*?)\s*\1\s*\n", raw)
    out = []
    pre = strip_markup(parts[0])
    if pre:
        out.append(pre)
    i = 1
    while i + 2 <= len(parts):
        title, body = parts[i + 1], parts[i + 2]
        i += 3
        if any(t in title for t in DROP_SECTIONS):
            continue
        b = strip_markup(body)
        if len(b) < 15:
            continue
        out.append(f"== {title} ==\n{b}")
    return "\n\n".join(out)


def main():
    args = sys.argv[1:]
    if not args:
        for f in sorted(glob.glob(os.path.join(PLACES, "37*.json"))):
            d = json.load(open(f, encoding="utf-8"))
            if not d.get("customs") or not d.get("layout"):
                args.append(d["adcode"])
    for ad in args:
        hits = glob.glob(os.path.join(CORPUS, ad + "_*.txt"))
        if not hits:
            print(f"\n##### {ad} 无语料 #####")
            continue
        p = prose_of(hits[0])
        d = json.load(open(os.path.join(PLACES, ad + ".json"), encoding="utf-8"))
        flag = f"cust={int(bool(d.get('customs')))} lay={int(bool(d.get('layout')))}"
        print(f"\n##### {ad} {d['name']} {flag} prose={len(p)}B #####")
        print(p if p else "(无正文散文)")


if __name__ == "__main__":
    main()
