"""_tmp_hn_audit.py — 河南省 NHI 名录对账 v3（只读 data/ 与缓存，不写条目）。

v3：引号归一化；查漏 none 档做「全 sights 任意 level」宽松检索并分类；
包含匹配扩展到基名；2 字名允许后缀命中；heritage 段修复。
"""
from __future__ import annotations

import json
import pathlib
import random
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
REG = WIKI / "河南省境内的全国重点文物保护单位列表.wiki"

BATCH_YEAR = {"1": "1961", "2": "1982", "3": "1988", "4": "1996",
              "5": "2001", "6": "2006", "7": "2013", "8": "2019"}

# 条目常用名 -> 维基名录正式名（人工核对后登记；查错/查漏都过这一层）
ALIAS = {
    "郑州商城遗址": "郑州商代遗址",
    "西山古城遗址": "西山遗址",
    "二七纪念塔": "郑州二七罢工纪念塔和纪念堂",
    "古荥汉代冶铁遗址": "古荥冶铁遗址",
    "北宋皇陵（宋陵）": "宋陵",
    "唐恭陵": "恭陵",
    "汉魏洛阳城遗址": "汉魏洛阳故城",
    "隋唐洛阳城国家遗址公园": "隋唐洛阳城遗址",
    "二里头夏都遗址": "二里头遗址",
    "尸乡沟商城遗址（西亳商城遗址）": "尸乡沟商城遗址",
    "曹操高陵": "安阳高陵",
    "曹操高陵（安阳高陵）": "安阳高陵",
    "程颢、程颐墓（程园）": "程颐、程颢墓",
    "钧台钧窑遗址（宋钧官窑遗址）": "禹县钧窑址",
    "钧台钧官窑遗址": "禹县钧窑址",
    "受禅台与三绝碑": "受禅碑与受禅台",
    "受禅台与受禅碑": "受禅碑与受禅台",
    "马氏庄园景区": "西蒋村马氏庄园",
    "铁塔（祐国寺塔）": "祐国寺塔",
    "祐国寺塔（开封铁塔）": "祐国寺塔",
    "大相国寺": "相国寺",
    "辛村遗址（浚县辛村遗址／辛村卫国墓地）": "浚县辛村遗址",
    "文治阁": "浚县古城墙及文治阁",
    "浚县古城墙": "浚县古城墙及文治阁",
    "大观圣作之碑": "新乡文庙大观圣作之碑",
    "乾明寺": "襄城乾明寺",
    "函谷关": "新安函谷关",
    "大觉寺万寿塔": "延津大觉寺万寿塔",
    "朱载堉墓及郑藩乐府旧址": "朱载堉墓",
    "竹沟革命纪念馆（中共中央中原局旧址）": "中共中央中原局旧址",
    "城阳城址保护区": "城阳城址",
    "青龙山慈云寺（慈云寺石刻）": "慈云寺石刻",
    "潞王陵（潞简王墓）": "潞简王墓",
    "卧龙岗·南阳武侯祠": "南阳武侯祠",
    "香严寺": "仓房香严寺",
    "圣寿寺塔": "阎庄圣寿寺塔",
    "医圣祠（张仲景墓）": "张仲景墓及祠",
    "医圣祠（张仲景墓及祠）": "张仲景墓及祠",
    "法王寺塔、永泰寺塔": "法王寺塔",   # 两条合写，落库时补 alias 亦可
    "文峰塔（安阳天宁寺塔）": "安阳天宁寺塔",
    "天宁寺塔（文峰塔）": "安阳天宁寺塔",
    "延庆观": "北宋东京城遗址（含繁塔、延庆观）",
    "繁塔": "北宋东京城遗址（含繁塔、延庆观）",
    "巩县石窟寺": "巩县石窟",
    "登封观星台": "观星台",
    "文峰塔（许昌文峰塔）": "许昌文峰塔",  # 若名录无此名则留待人工
    "泗洲塔": "泗洲寺塔",   # 名录第6批唐河县为「泗洲寺塔」
    "伏羲太昊陵": "太昊陵庙",  # 名录第4批淮阳为「太昊陵庙」
    "百泉风景名胜区": "百泉",
    "平粮台": "平粮台古城遗址",
    "周定王陵": "明周王墓",
    "宏济桥（北关石桥）": "汝宁石桥",
    # 古荥汉代冶铁遗址（第5批）2006 年与古荥阳城合并并称「荥阳故城」
    "古荥汉代冶铁遗址": "荥阳故城",
}


def clean(cell: str) -> str:
    t = re.sub(r"<!--.*?-->", "", cell, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    for _ in range(4):
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"style=\"[^\"]*\"", "", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", "", t).strip()


def row_cells(chunk: str) -> list[str]:
    out: list[str] = []
    for ln in re.findall(r"^[!|](.*)$", chunk, re.M):
        out.extend(clean(c) for c in re.split(r"\|\|", ln))
    return out


def base(s: str) -> str:
    return re.split(r"[（(]", s or "")[0]


def norm(s: str) -> str:
    return re.sub(r"[\s（）()·、〕\[］\[\]「」“”‘’〖〗『』／/]", "", s or "")


def register() -> list[dict]:
    s = REG.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\{\|.*?\n\|\}", s, re.S)
    if not m:
        raise SystemExit("main table not found")
    chunks = re.split(r"^\|-.*$", m.group(0), flags=re.M)
    rows = []
    for ch in chunks[1:]:
        c = row_cells(ch)
        if len(c) < 6 or not re.fullmatch(r"\d+", c[1]):
            continue  # 表头/异形行
        rows.append({"name": c[0], "batch": c[1], "code": c[2],
                     "category": c[3], "where": c[4], "era": c[5]})
    return rows


def canon(name: str) -> str:
    return norm(ALIAS.get(name, name))


def keys(name: str) -> set[str]:
    n = canon(name)
    return {k for k in (n, norm(base(name))) if k}


def contains(a: str, b: str) -> bool:
    s, l = (a, b) if len(a) <= len(b) else (b, a)
    if len(s) >= 3 and s in l:
        return True
    return len(s) == 2 and l.endswith(s)


def match(n: str, pool_full: set[str], pool_keys: set[str]) -> str:
    """n: 已 canon 的名。返回档位：exact/base/contains/none。"""
    ks = keys(n) if n not in ALIAS else {canon(n), norm(base(n))}
    ks = {canon(n)} | {norm(base(n))}
    if canon(n) in pool_full:
        return "exact"
    if ks & pool_keys:
        return "base"
    if any(contains(canon(n), p) or contains(p, canon(n)) for p in pool_full):
        return "contains"
    if any(contains(k, p) or contains(p, k) for k in ks for p in pool_full):
        return "contains"
    return "none"


def main() -> int:
    rows = register()
    print(f"register data rows: {len(rows)}")
    per_batch: dict[str, int] = {}
    for r in rows:
        per_batch[r["batch"]] = per_batch.get(r["batch"], 0) + 1
    print("per batch:", dict(sorted(per_batch.items(), key=lambda x: int(x[0]))))

    files = sorted(PLACES.glob("41*.json"))
    nhi, heritage_nat, all_sights = [], [], []
    ad_of_name = {}
    for f in files:
        j = json.loads(f.read_text(encoding="utf-8"))
        ad_of_name[j["name"]] = j["adcode"]
        for s_ in j.get("sights", []):
            rec = {"ad": j["adcode"], "pl": j["name"],
                   **{k: s_.get(k, "") for k in ("name", "level", "where")}}
            all_sights.append(rec)
            if "全国重点文物保护单位" in (s_.get("level") or ""):
                nhi.append(rec)
        for h in j.get("heritage", []):
            if "国家级" in (h.get("level") or ""):
                heritage_nat.append({"ad": j["adcode"], "pl": j["name"],
                                     **{k: h.get(k, "") for k in ("name", "level", "note")}})

    reg_names = {canon(r["name"]) for r in rows}
    reg_keys: set[str] = set()
    for r in rows:
        reg_keys |= keys(r["name"])
    for v in ALIAS.values():
        reg_keys |= {norm(v), norm(base(v))}

    uniq = {norm(x["name"]): x for x in nhi}
    print(f"\n41* entries: {len(files)}; NHI-level sight claims: {len(nhi)} "
          f"(unique names {len(uniq)}); 国家级 heritage claims: {len(heritage_nat)}")

    def all_sight_keys() -> set[str]:
        ks: set[str] = set()
        for x in all_sights:
            ks |= keys(x["name"])
        return ks

    allk = all_sight_keys()
    allfull = {norm(x["name"]) for x in all_sights}

    # ---- 查漏 ----
    tiers = {"exact": [], "base": [], "contains": [], "none": []}
    for r in rows:
        t = match(r["name"], set(uniq), set())
        # uniq 侧也要过 ALIAS：把 uniq 键池建好
        t = "none"
        rk = keys(r["name"])
        for n in (x["name"] for x in uniq.values()):
            if canon(n) == canon(r["name"]):
                t = "exact"
                break
        if t == "none":
            sk = set()
            for x in uniq.values():
                sk |= keys(x["name"])
            if rk & sk:
                t = "base"
        if t == "none":
            if any(contains(canon(r["name"]), canon(n)) or contains(canon(n), canon(r["name"]))
                   for n in uniq):
                t = "contains"
        tiers[t].append(r)

    print("\n== 查漏分档（名录 %d 行，落库=NHI level 的 sight）==" % len(rows))
    for t in ("exact", "base", "contains", "none"):
        print(f"  {t:9s}: {len(tiers[t])}")

    print("\n-- base/contains 档（异写或部分对应）--")
    for r in tiers["base"] + tiers["contains"]:
        print(f"  {r['name']} | 第{r['batch']}批 | {r['where']}")

    print("\n-- none 档分类 --")
    absent, weak = [], []
    for r in tiers["none"]:
        n = canon(r["name"])
        rk = keys(r["name"])
        hit = None
        if n in allfull or rk & allk:
            hit = "有同名/异写 sight"
        elif any(contains(n, a) or contains(a, n) for a in allfull):
            hit = "含包含关系 sight"
        if hit:
            weak.append((r, hit))
        else:
            absent.append(r)
    print(f"  A. 条目里 sight 存在但 level 未标/异写 NHI（{len(weak)}）:")
    for r, how in weak:
        print(f"    {r['name']} | 第{r['batch']}批 | {r['where']} -> {how}")
    print(f"  B. 全库任何 sight 均无（真查漏，{len(absent)}）:")
    for r in absent:
        where = r["where"]
        target = next((nm for nm in ad_of_name if nm and (nm == where or where.endswith(nm) or nm.endswith(where))), "")
        tgt = f"应落 {target}({ad_of_name[target]})" if target else "所在县无条目/跨省"
        print(f"    {r['name']} | 第{r['batch']}批({BATCH_YEAR.get(r['batch'], '?')}) "
              f"| {r['category']} | {where} | {tgt}")

    # ---- 查错 ----
    rev = {"exact": [], "base": [], "contains": [], "none": []}
    for n0, x in uniq.items():
        t = match(x["name"], reg_names, reg_keys)
        rev[t].append(x)
    print("\n== 查错分档（落库 NHI sight %d 个唯一名）==" % len(uniq))
    for t in ("exact", "base", "contains", "none"):
        print(f"  {t:9s}: {len(rev[t])}")
    print("\n-- contains 档 --")
    for x in rev["contains"]:
        print(f"  {x['ad']} {x['pl']}: {x['name']} [{x['level']}]")
    print("\n-- none 档（对不上名录，需人工裁决）--")
    for x in rev["none"]:
        print(f"  {x['ad']} {x['pl']}: {x['name']} [{x['level']}] where={x['where']}")

    # ---- 批次年份一致性（exact/base 档内）----
    bad_year = []
    cn = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5", "六": "6", "七": "7", "八": "8"}
    reg_by_name = {canon(r["name"]): r for r in rows}
    for x in rev["exact"] + rev["base"]:
        r = reg_by_name.get(canon(x["name"]))
        if not r:
            continue
        m = re.search(r"第([一二三四五六七八]+)批", x["level"] or "")
        if m and cn.get(m.group(1), "") != r["batch"]:
            bad_year.append((x, r))
    print(f"\n批次序号不一致（写了批次的落库项 vs 名录）: {len(bad_year)}")
    for x, r in bad_year:
        print(f"  {x['ad']} {x['pl']}: {x['name']} [{x['level']}] vs 名录第{r['batch']}批")

    # ---- 抽查 5 个落库项字段 ----
    pool = rev["exact"] + rev["base"]
    pick = random.Random(7).sample(pool, min(5, len(pool)))
    print("\n== 抽查 5 个落库项 vs 名录 ==")
    for x in pick:
        r = reg_by_name.get(canon(x["name"]))
        if not r:
            for nm, rr in reg_by_name.items():
                if contains(canon(x["name"]), canon(nm)) or contains(canon(nm), canon(x["name"])):
                    r = rr
                    break
        ok_w = (x["where"] and (x["where"] in r["where"] or r["where"].endswith(x["where"])
                                or x["where"].endswith(r["where"])))
        print(f"  名录: {r['name']} 第{r['batch']}批({BATCH_YEAR.get(r['batch'], '?')}) "
              f"{r['category']} 所在={r['where']} || 条目[{x['ad']} {x['pl']}] "
              f"level={x['level']!r} where={x['where']!r} 所在{'一致' if ok_w else '人工看'}")

    # ---- 随机 15 条国家级 heritage ----
    print("\n== 随机 15 条国家级 heritage（NHI 名录核对，应全为 ICH 不命中）==")
    for h in random.Random(42).sample(heritage_nat, min(15, len(heritage_nat))):
        k = keys(h["name"])
        in_nhi = bool(k & reg_keys) or any(
            contains(canon(h["name"]), rn) for rn in reg_names)
        yrs = re.findall(r"(19\d\d|20\d\d)", h.get("note", "") or "")
        print(f"  {h['ad']} {h['pl']}: {h['name']} [{h['level']}] note年份={yrs[:2]} "
              f"NHI名录{'命中!' if in_nhi else '无(ICH属正常)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
