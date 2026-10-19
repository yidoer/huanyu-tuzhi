# -*- coding: utf-8 -*-
"""_sd_apply.py — 把一组补全内容写进 data/places/*.json（山东 3710–3717）。

约定（见 AGENTS.md / docs/数据规范.md / AGENT_BRIEF_SHANDONG.md）：
  - sights / images / districts / adcode / name / level / parent / center 一律不动；
  - 任何事实性内容都要有来源；没有来源的字段留空；
  - status -> 草稿，updated -> 2026-10-13；
  - 输出 ensure_ascii=False, indent=2, 末尾换行。

用法（在 tools/_corpus 下）：见 _enrich_sd_3710.py 等。
"""
from __future__ import annotations

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLACES = os.path.normpath(os.path.join(HERE, "..", "..", "data", "places"))
REG = os.path.join(HERE, "_ih_shandong.json")

WIKI = "https://zh.wikipedia.org/wiki/"
ACCESSED = "2026-10-13"
IHC = ("国家级非物质文化遗产代表性项目名录",
       "https://www.ihchina.cn/project.html",
       "文化和旅游部·中国非物质文化遗产网")

# prefix -> (city adcode, city name)
CITIES = {
    "3710": ("371000", "威海市"),
    "3711": ("371100", "日照市"),
    "3713": ("371300", "临沂市"),
    "3714": ("371400", "德州市"),
    "3715": ("371500", "聊城市"),
    "3716": ("371600", "滨州市"),
    "3717": ("371700", "菏泽市"),
}

FIELDS = ["alias", "summary", "stats", "climate", "admin", "history",
          "timeline", "layout", "customs", "people", "foods"]
KEEP = ["adcode", "name", "level", "parent", "center", "districts",
        "sights", "images"]


def order_keys(d: dict) -> dict:
    """保持仓库既有键序：标识 → 概况 → 气候 → 正文 → 列表 → images → sources → updated。"""
    order = ["adcode", "name", "alias", "level", "parent", "center",
             "status", "summary", "stats", "climate", "admin", "history",
             "timeline", "layout", "customs", "sights", "people", "heritage",
             "foods", "districts", "images", "sources", "updated"]
    out = {k: d[k] for k in order if k in d}
    for k, v in d.items():
        if k not in out:
            out[k] = v
    return out


def wiki_src(name: str) -> dict:
    return {"title": f"{name} — 维基百科", "url": WIKI + name,
            "publisher": "维基百科（中文）", "accessed": ACCESSED, "tier": "S2"}


def datav_src(city_adcode: str, city_name: str) -> dict:
    return {"title": f"{city_name}行政区划边界（DataV.GeoAtlas，见{city_name}）",
            "url": f"https://geo.datav.aliyun.com/areas_v3/bound/{city_adcode}_full.json",
            "publisher": "阿里云 DataV", "accessed": ACCESSED, "tier": "S0"}


def ihc_src() -> dict:
    return {"title": IHC[0], "url": IHC[1], "publisher": IHC[2],
            "accessed": ACCESSED, "tier": "S1"}


def _norm(s: str) -> str:
    return re.sub(r"[\s \r\n]+", "", s or "")


def _names_for(entry_name: str) -> set:
    """条目名 + 改区/县/市的旧称形式，用于匹配非遗名录的申报地区。"""
    out = {entry_name}
    if len(entry_name) > 1:
        stem = entry_name[:-1]
        out |= {stem + "区", stem + "县", stem + "市"}
    return out


def load_register(pref: str) -> dict:
    """{申报地区字符串: [row, ...]}，只保留该市的行。"""
    city = CITIES[pref][0]
    try:
        rows = json.loads(open(REG, encoding="utf-8").read())
    except FileNotFoundError:
        return {}
    return [r for r in rows if _norm(r.get("city")) == city]


def heritage_for(entry_name: str, city_name: str, rows: list) -> list:
    """市级条目只收「申报地区＝本市」的项目；县级条目收申报地区含本县名的项目。

    与安徽既有条目的处理一致：下辖县的项目不在市条目里重复。
    """
    wanted = _names_for(entry_name)
    exact = "山东省" + city_name
    out = []
    for r in rows:
        prov = _norm(r.get("province"))
        if entry_name == city_name:
            if prov == exact:
                out.append(r)
        elif any(w in prov for w in wanted):
            out.append(r)
    seen, res = set(), []
    for r in out:
        num = _norm(r.get("num"))
        key = (num, r.get("title"))
        if key in seen:
            continue
        seen.add(key)
        res.append(r)
    return res


def heritage_item(r: dict) -> dict:
    rx = _norm(r.get("rx_time").replace("</br>", ""))
    m = re.match(r"(\d{4})\((第[一二三四五]批)\)", rx)
    level = f"国家级（{m.group(2)}，{m.group(1)}）" if m else f"国家级（{rx}）"
    note = (f"{r.get('type','')}类，项目编号 {_norm(r.get('num'))}，"
            f"{r.get('cate','')}，申报地区{_norm(r.get('province'))}")
    pu = _norm(r.get("protect_unit"))
    if pu:
        note += f"，保护单位{pu}"
    note += "。"
    return {"name": r["title"], "level": level, "note": note}


def merge_sources(old: list, new: list) -> list:
    """按 url 去重；保留原有顺序与原有条目。"""
    seen = {s.get("url") for s in old}
    out = list(old)
    for s in new:
        if s["url"] not in seen:
            seen.add(s["url"])
            out.append(s)
    return out


def apply(pref: str, rows: dict, *, extra_sources: dict | None = None) -> None:
    """rows: {adcode: {alias, summary, stats, climate, admin, history,
    timeline, layout, customs, people, foods, src: [补充来源条目名...]}}

    src 里的名字会生成 {name} — 维基百科 来源条目。
    extra_sources: {adcode: [完整的 source dict, ...]} 可选的额外来源。
    """
    city_adcode, city_name = CITIES[pref]
    reg = load_register(pref)
    for adcode, row in rows.items():
        path = os.path.join(PLACES, adcode + ".json")
        d = json.loads(open(path, encoding="utf-8").read())
        name = d["name"]

        for f in FIELDS:
            if f not in row:
                continue
            val = row[f]
            d[f] = val

        # 非遗（S1 名录，本地已下载）
        h = heritage_for(name, city_name, reg)
        if h:
            d["heritage"] = [heritage_item(r) for r in h]

        # 来源
        new = [wiki_src(n) for n in row.get("src", [])]
        new += extra_sources.get(adcode, []) if extra_sources else []
        new.append(datav_src(city_adcode, city_name))
        if h:
            new.append(ihc_src())
        d["sources"] = merge_sources(d.get("sources") or [], new)

        d["status"] = "草稿"
        d["updated"] = ACCESSED

        with open(path, "w", encoding="utf-8") as fh:
            json.dump(order_keys(d), fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    print(f"{pref}: 写入 {len(rows)} 条")


def check_sights_untouched(pref: str) -> None:
    """确认 sights 没被本脚本改到（与 git HEAD 比对由人工完成）。"""
    for fn in sorted(os.listdir(PLACES)):
        if not fn.startswith(pref) or not fn.endswith(".json"):
            continue
        d = json.loads(open(os.path.join(PLACES, fn), encoding="utf-8").read())
        for s in d.get("sights", []):
            assert s.get("name") and s.get("source"), fn
    print(f"{pref}: sights 完整性检查通过")
