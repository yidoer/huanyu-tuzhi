"""audit_new_provinces.py — 25 个新省的**双向**名录审计（覆盖 + 真实）。

已有的 audit_ich_coverage.py / audit_heritage.py 是针对湖北那一个 HTML 页写的，
方向相反、缺一不可：前者查漏（名录有、条目无），后者查错（条目有、名录无）。
本脚本把两个方向都做一遍，但数据源换成各省的共享索引
_index/{p}_nhi_by_county.json 与 {p}_ich_by_county.json——那是 build_index_nhi_cn /
build_index_ich_cn 从 S1/S2 名录解析出来的，与引擎落库时用的是同一份，
所以「引擎有没有漏落」能被直接检出来。

只查长度，不查措辞：条目的 heritage.note / sights.desc 是中文描述，逐字比对
会大量假阳，这里只比对**名称**（去掉括注后比对，因为名录写
「狮舞（白纸坊太狮）」而条目可能只写「狮舞」或反之）。

用法：
    uv run --project .. python -I audit_new_provinces.py            # 全部 22 省
    uv run --project .. python -I audit_new_provinces.py 36         # 只看江西
    uv run --project .. python -I audit_new_provinces.py 36 43      # 多看几个
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
INDEX = HERE / "_index"

# 本 lane 有名录的 22 省（71/81/82 不在这两套名录体系内）
MINE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]


def norm(s: str) -> str:
    """比对用归一：去空白、全角括号、间隔号。"""
    return re.sub(r"[\s（）()·、，,．.]", "", s or "")


def base(s: str) -> str:
    """'狮舞（白纸坊太狮）' -> '狮舞'；'大运河 * 河北段' -> '大运河'。"""
    t = re.split(r"[（(]", s or "")[0]
    t = t.split("*")[0]
    return re.sub(r"[\s·]", "", t)


def load(p: pathlib.Path) -> dict:
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def audit_prefix(prefix: str) -> tuple[int, int]:
    """返回 (漏检数, 错检数)。"""
    nhi = load(INDEX / f"{prefix}_nhi_by_county.json")
    ich = load(INDEX / f"{prefix}_ich_by_county.json")

    entries: dict[str, dict] = {}
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        entries[o["adcode"]] = o

    missing: list[str] = []      # 名录有、条目无
    spurious: list[str] = []     # 条目有、名录无

    # ---- 方向一：名录 → 条目（查漏）----
    for code, rows in nhi.items():
        o = entries.get(code)
        if not o:
            missing.append(f"{code} 条目不存在，名录 {len(rows)} 项无处可落")
            continue
        have = set()
        for s in o.get("sights", []):
            have.add(norm(s.get("name")))
            have.add(base(s.get("name")))
        for r in rows:
            if norm(r["name"]) in have or base(r["name"]) in have:
                continue
            missing.append(f"{code} {o['name']:<10} 国保漏落 | {r['name']}")

    for code, rows in ich.items():
        o = entries.get(code)
        if not o:
            missing.append(f"{code} 条目不存在，非遗 {len(rows)} 项无处可落")
            continue
        have = set()
        for h in o.get("heritage", []):
            have.add(norm(h.get("name")))
            have.add(base(h.get("name")))
        for r in rows:
            if norm(r["name"]) in have or base(r["name"]) in have:
                continue
            missing.append(f"{code} {o['name']:<10} 非遗漏落 | {r['name']}")

    # ---- 方向二：条目 → 名录（查错）----
    # 条目的 sights 里，凡自称「全国重点文物保护单位」的，名称必须在名录里。
    #
    # **判据必须与引擎写成时用的同一条规则**：引擎把下辖区县的国保并进了市条目
    # （aggregate_nhi），若这里仍按该市自己的桶比对，河北一次就报 288 项假阳
    # （石家庄 40 项国保里 35 项来自正定/赵县等）。所以直接调引擎那个函数，
    # 不另写一份口径——两处一旦分叉，审计就只会制造噪声。
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "_bpc_audit", HERE / "build_province_city.py")
        _bpc = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_bpc)
        nhi = _bpc.aggregate_nhi(dict(nhi), prefix)
    except Exception as e:                       # 引擎改了签名也不能让审计崩掉
        print(f"  ! {prefix}: 未能载入 aggregate_nhi（{e}），按原桶比对，可能假阳")
    nhi_names: dict[str, set[str]] = {}
    for code, rows in nhi.items():
        nhi_names[code] = {norm(r["name"]) for r in rows} | {base(r["name"]) for r in rows}
    # 省级桶：跨省项目（大运河/茶马古道/长城…）落在 {p}0000，名称可能带「* 河北段」
    # 省条目的「名录范围」是**全省**：省级条目写的 sights_extra 常是本省最有名的几处
    # （310000 豫园、460000 五公祠、500000 重庆古城墙、540000 布达拉宫），它们确实在
    # 名录里，只是落在所在区县的桶（豫园→310101 黄浦区）。按「本桶」比对会把这类
    # 正确内容报成「自称国保但名录无」。故省条目比对本省全部桶的并集；
    # 市/区县仍严格按自己的桶（+ 上级市桶）比对，不放宽。
    prov_all = set()
    for rows in nhi.values():
        for r in rows:
            prov_all.add(norm(r["name"]))
            prov_all.add(base(r["name"]))
    for code, o in entries.items():
        allowed = nhi_names.get(code, set())
        prov_allowed = nhi_names.get(f"{prefix}0000", set())
        if code == f"{prefix}0000":
            allowed = allowed | prov_all
        for s in o.get("sights", []):
            lvl = s.get("level") or ""
            if "全国重点文物保护单位" not in lvl:
                continue
            n = norm(s.get("name"))
            b = base(s.get("name"))
            if n in allowed or b in allowed or n in prov_allowed or b in prov_allowed:
                continue
            spurious.append(
                f"{code} {o['name']:<10} 自称国保但名录无 | {s['name']} | {lvl}")

    if missing:
        print(f"\n== {prefix} 漏落（名录有、条目无）{len(missing)} 项")
        for x in missing[:40]:
            print("   " + x)
        if len(missing) > 40:
            print(f"   …另有 {len(missing)-40} 项")
    if spurious:
        print(f"\n== {prefix} 可疑（条目自称国保、名录无）{len(spurious)} 项")
        for x in spurious[:40]:
            print("   " + x)
        if len(spurious) > 40:
            print(f"   …另有 {len(spurious)-40} 项")
    if not missing and not spurious:
        print(f"== {prefix}: 名录与条目双向一致")
    return len(missing), len(spurious)


def main() -> int:
    todo = [a for a in sys.argv[1:] if not a.startswith("-")] or MINE
    tm = ts = 0
    for p in todo:
        if p not in MINE:
            print(f"跳过 {p}：不在本脚本覆盖的 22 省内")
            continue
        m, s = audit_prefix(p)
        tm += m
        ts += s
    print(f"\n合计：漏落 {tm} 项，可疑 {ts} 项")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
