# -*- coding: utf-8 -*-
"""_clim_probe_35.py — 为福建 21 个缺 climate 的区县提取气候数据（只提案，不写 data/）。

与 _climate_from_template.py 的口径一致（该文件顶层 import crawl4ai，故此处自带
解析）。不同点：维基 {{Weather box}} 里常有**一行写两个字段**
（如 `|Jul record high C = 36.9 |Jul record low C = 22.0`），逐行 partition("=")
会漏掉第二个，改用正则逐字段抓，避免把 record 值漏掉、也避免取错。

数据来源优先级：
  1) 该条目自己的语料含 {{Weather box}}（350128 平潭县 → 平潭站本站数据）
  2) 父市语料的 {{Weather box}}（3501/3502/3503/3504/3505/3509 为内联；
     3506 漳州市只有 {{漳州市气候数据}} 模板 → 需联网，另案处理）
"""
from __future__ import annotations
import json, pathlib, re

HERE = pathlib.Path(__file__).resolve().parent
W = HERE / "_corpus" / "wiki_cn"
MON = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
FIELD = re.compile(r"\|\s*" + MON + r"\s+([A-Za-z ]+?)\s*=\s*(−?-?[\d.]+)")
LOCATION = re.compile(r"\|\s*location\s*=\s*([^\n|]+)")

# 只认这些字段名；其余（record high/low 之外的度量）忽略
ALIAS = {
    "mean c": "mean", "high c": "hi_avg", "low c": "lo_avg",
    "record high c": "hi_rec", "record low c": "lo_rec",
    "precipitation mm": "precip",
}


def parse_box(raw):
    out = {"mean": {}, "precip": {}, "hi_avg": {}, "lo_avg": {},
           "hi_rec": {}, "lo_rec": {}, "period": ""}
    m = LOCATION.search(raw)
    if m:
        out["period"] = m.group(1).strip()
    for mon, field, val in FIELD.findall(raw):
        key = ALIAS.get(field.strip().lower())
        if not key:
            continue
        out[key][mon] = float(val.replace("−", "-"))
    return out


def build_climate(box):
    """只写模板里直接写明的量：月均温/月降水/极值。缺则不写。"""
    cl = {}
    per = f"（{box['period']}）" if box["period"] else ""
    if len(box["mean"]) == 12:
        cl["一月均温"] = f"{box['mean']['Jan']:g}℃{per}"
        cl["七月均温"] = f"{box['mean']['Jul']:g}℃{per}"
        cl["年平均气温"] = f"{sum(box['mean'].values()) / 12:.1f}℃{per}（各月均温算术平均）"
    if len(box["precip"]) == 12:
        cl["年降水量"] = f"{sum(box['precip'].values()):g} 毫米{per}（各月合计）"
    # 极值必须来自 record 字段；没有 record 就宁缺，绝不用月平均冒充
    if len(box["hi_rec"]) == 12:
        cl["极端最高气温"] = f"{max(box['hi_rec'].values()):g}℃{per}"
    if len(box["lo_rec"]) == 12:
        cl["极端最低气温"] = f"{min(box['lo_rec'].values()):g}℃{per}"
    return cl


PARENT = {
 "350103":"350100","350104":"350100","350105":"350100","350128":"350100",
 "350203":"350200","350205":"350200","350206":"350200","350211":"350200","350213":"350200",
 "350302":"350300","350303":"350300",
 "350403":"350400","350428":"350400",
 "350502":"350500","350503":"350500","350505":"350500","350581":"350500","350582":"350500",
 "350602":"350600","350603":"350600",
 "350902":"350900",
}


def text_of(ad):
    fs = list(W.glob(ad + "_*.txt"))
    return (fs[0].read_text(encoding="utf-8"), fs[0].name[7:-4]) if fs else ("", "")


def wb_of(t):
    i = t.find("{{Weather box")
    if i < 0:
        i = t.lower().find("{{weather box")
    if i < 0:
        return ""
    j = t.find("\n}}", i)
    return t[i:(j if j > 0 else len(t))]


def main():
    prop = {}
    for ad, par in PARENT.items():
        st, sn = text_of(ad)
        pt, pn = text_of(par)
        if "Weather box" in st:
            src, sname, t, kind = ad, sn, st, "本条目"
        else:
            src, sname, t, kind = par, pn, pt, "父市"
        wb = wb_of(t)
        box = parse_box(wb) if wb else {"mean": {}, "precip": {}, "hi_avg": {},
                                        "lo_avg": {}, "hi_rec": {}, "lo_rec": {}, "period": ""}
        cl = build_climate(box)
        prop[ad] = {"name": sn, "parent": par, "parent_name": pn,
                    "from": sname, "kind": kind, "climate": cl,
                    "n_hi_rec": len(box.get("hi_rec", {})),
                    "n_precip": len(box.get("precip", {}))}
        print(ad, sn, "|", kind, sname, "| keys", list(cl))
    (HERE / "_climate_prop_35.json").write_text(
        json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→ _climate_prop_35.json", len(prop))


if __name__ == "__main__":
    main()
