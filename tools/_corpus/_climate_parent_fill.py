"""_climate_parent_fill.py — 无自有气象源的区县，借父市/省的 climate 数值。

最后一批 climate 空白：本条目正文与气候模板都没有数字，但**父市条目**（或直辖市的
**省条目**）已有带数字的 climate。把那份数值借过来，每个值明标「（<父>域值）」，
不冒充本县实测——与 _lane_gen_content.py 的 mark_parent 同一约定。

只对**空的** climate 动手；值里没有数字的（纯 prose 气候描述）不借，那不是同一
口径的数据。省级条目（xx0000）不借（省的气候写省域，没有更上层的来源）。
来源表不新增条目：父市条目 URL 在「市域值」兜底逻辑里由引擎挂（若经引擎），
直接落库时这里补挂一条父市条目 URL（同 build_province_city.py:432 的写法）。

用法：python -I _climate_parent_fill.py [--dry-run]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = "https://zh.wikipedia.org/wiki/"
ACCESSED = "2026-10-15"
# 省下直接是区县、没有地级市层：退回省条目
DIRECT_ADMIN = {"11", "12", "31", "50"}
# 已带括号的值插域值标签时避免「）（」相接
# 算「有数字」的标准：出现带计量单位的数（℃/毫米/%），而不是正文里的日期天数
# ——蚌埠的 climate 全是 prose（"6 月下旬…20 天左右"），照样会被 \d 骗过。
KEYS_NUM = re.compile(r"-?\d+(?:\.\d+)?\s*(?:℃|°C|毫米|mm|%)")


def mark_parent(val: str, tag: str) -> str:
    i = val.find("（")
    if i < 0:
        return f"{val}（{tag}）"
    return f"{val[:i]}（{tag}；{val[i + 1:]}"


def numeric(cl) -> bool:
    return (isinstance(cl, dict)
            and bool(cl)
            and any(KEYS_NUM.search(str(v)) for v in cl.values()))


def main() -> int:
    dry = "--dry-run" in sys.argv
    n = 0
    for f in sorted(PLACES.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        ad = o["adcode"]
        if ad == "100000" or ad.endswith("0000") or o.get("climate"):
            continue
        # 来源：父市条目；直辖市/省直辖县级退省条目
        par = ad[:4] + "00"
        if par == ad or not (PLACES / f"{par}.json").exists():
            if ad[:2] in DIRECT_ADMIN:
                par = ad[:2] + "0000"
            else:
                continue
        try:
            po = json.loads((PLACES / f"{par}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        pcl = po.get("climate")
        if not numeric(pcl):
            continue
        tag = f"{po['name']}域值"
        cl = {k: mark_parent(str(v), tag) for k, v in pcl.items()}
        if dry:
            print(f"  [{ad}] {o['name']} ← {po['name']} {list(cl)}")
            n += 1
            continue
        o["climate"] = cl
        srcs = o.setdefault("sources", [])
        art_url = WIKI + po["name"]
        if not any(s.get("url") == art_url for s in srcs):
            srcs.append({
                "title": f"{po['name']} — 维基百科（气候数据来源）",
                "url": art_url,
                "publisher": "维基百科（中文）",
                "accessed": ACCESSED,
                "tier": "S2",
            })
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        n += 1
        print(f"  ✓ [{ad}] {o['name']} ← {po['name']}")
    print(f"父域气候：{n} 条补入" + ("（dry-run）" if dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
