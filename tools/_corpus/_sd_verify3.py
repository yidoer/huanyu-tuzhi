# -*- coding: utf-8 -*-
"""信息框类断言直接核原文件（norm 会剥掉模板，故单独核）。"""
import glob, os, re
import zhconv
HERE = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(HERE, "_corpus", "wiki_cn")

def raw(ad):
    h = glob.glob(os.path.join(C, ad + "_*.txt"))
    return open(h[0], encoding="utf-8").read() if h else ""

def ib(ad, key):
    r = raw(ad)
    m = re.search(r"^[ \t]*\|[ \t]*" + key + r"[ \t]*=[ \t]*(.*?)[ \t]*\r?$", r, flags=re.M)
    return m.group(1).strip() if m else ""

for ad, key, want in [("370725","nameorigin","昌盛安乐"),
                      ("370105","dialect","冀鲁官话"),
                      ("370613","dialect","胶辽官话"),
                      ("371424","dialect","黄乐小片"),
                      ("371623","dialect","无棣"),
                      ("370213","nameorigin","李村镇"),
                      ("371503","nameorigin","茌山之平"),
                      ("370283","nameorigin","")]:
    v = ib(ad, key)
    ok = zhconv.convert(want,"zh-cn") in zhconv.convert(v,"zh-cn") if want else bool(v)
    print(f"{'ok ' if ok else '!! '}{ad} {key} = {v!r}")
