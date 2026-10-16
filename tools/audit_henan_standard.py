"""audit_henan_standard.py — 以河南(41)为基准，审计各省市县「各类数据」是否缺失。

回答的问题：**哪些数据没落库**——包括
  (a) 根本没爬过（无语料）；
  (b) 爬了但没落库（语料/名录在 tools/_corpus/ 里，data/places/*.json 却是空的）。

基准「河南标准」来自 data/places/41*.json 的实测覆盖（见 memory/henan-standard-alignment.md）：
    summary 100%  climate 98%  layout 99%  customs 96%
    history 99%  timeline 98%  people 90%  foods 87%
    heritage 85%  images 90%  stats均值 ≥5.7

数据层（每层是「一类数据」）：
  L0 骨架     adcode/name/level/parent/center —— 应 100%
  R1 国保名录  sights 含「全国重点文物保护单位」—— _index/{p}_nhi_by_county.json
  R2 非遗名录  heritage 含「国家级」           —— _index/{p}_ich_by_county.json
  C1 维基语料  _corpus/wiki_cn/{adcode}_{name}.txt
  C2 正文七字段 summary/history/layout/customs/climate/timeline/foods/people
  IM 图片      images[].src 指向本地且文件存在

用法：
    uv run python audit_henan_standard.py              # 全部省
    uv run python audit_henan_standard.py 13 51        # 只看某些省前缀
    uv run python audit_henan_standard.py --unlanded   # 只列「爬了没落库」
    uv run python audit_henan_standard.py --json       # 机器可读
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"
CORPUS = HERE / "_corpus"
WIKI_CN = CORPUS / "_corpus" / "wiki_cn"
REG_INDEX = CORPUS / "_index"

PROV = {
    "11": "北京", "12": "天津", "13": "河北", "14": "山西", "15": "内蒙古",
    "21": "辽宁", "22": "吉林", "23": "黑龙江", "31": "上海", "32": "江苏",
    "33": "浙江", "34": "安徽", "35": "福建", "36": "江西", "37": "山东",
    "41": "河南", "42": "湖北", "43": "湖南", "44": "广东", "45": "广西",
    "46": "海南", "50": "重庆", "51": "四川", "52": "贵州", "53": "云南",
    "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海", "64": "宁夏",
    "65": "新疆", "71": "台湾", "81": "香港", "82": "澳门",
}

# 河南基准（实测，见 report_standard()）
BASE = {
    "summary": 100, "climate": 98, "layout": 99, "customs": 96,
    "history": 99, "timeline": 98, "people": 90, "foods": 87,
    "heritage": 85, "images": 90,
}

DISAMBIG = re.compile(r"消歧义|可以指|可指")


def norm(s: str) -> str:
    """比对用归一：去空白、全角括号、间隔号，并统一引号与 HTML 残留。"""
    t = re.sub(r"<[^>]+>", "", s or "")          # 名录名里混过 <br><small>…
    t = t.replace("“", "「").replace("”", "」")   # 引号风格不一，统一
    t = t.replace("‘", "「").replace("’", "」")
    return re.sub(r"[\s（）()·、，,．.]", "", t)


def nbase(s: str) -> str:
    """'狮舞（白纸坊太狮）' -> '狮舞'；'大运河 * 河北段' -> '大运河'。"""
    t = re.split(r"[（(]", s or "")[0]
    t = t.split("*")[0]
    return re.sub(r"[\s·]", "", t)

# 正文字段（任一非空 = 有正文）
PROSE = ["summary", "history", "layout", "customs"]
PROSE_LIST = ["climate", "timeline", "foods", "people"]


def load_places() -> dict[str, dict]:
    out = {}
    for f in sorted(PLACES.glob("*.json")):
        out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    return out


def load_meta() -> dict[str, dict]:
    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    return {str(p["adcode"]): p for p in idx["places"]}


def corpus_path(adcode: str, name: str) -> Path | None:
    p = WIKI_CN / f"{adcode}_{name}.txt"
    if p.exists():
        return p
    hits = sorted(WIKI_CN.glob(f"{adcode}_*.txt"))
    return hits[0] if hits else None


# 名录索引的命名不统一：25 省 lane 用 {prefix}_*，四省 lane 用英文省名，
# 河南/湖北用裸名（裸名实测属 42 湖北，见 _index 校验）。
REG_ALIAS = {
    "14": "shanxi", "34": "anhui", "37": "shandong", "42": "",
    "41": "",  # 河南（基准）无名录索引：基准本就按条目实测，不需要
}


def register(prefix: str, kind: str) -> dict[str, list] | None:
    """kind: 'ich' (非遗) / 'nhi' (国保). 返回 None 表示该省没有索引文件。"""
    if prefix in REG_ALIAS:
        stem = f"{REG_ALIAS[prefix]}_{kind}_by_county" if REG_ALIAS[prefix] \
            else f"{kind}_by_county"
    else:
        stem = f"{prefix}_{kind}_by_county"
    f = REG_INDEX / f"{stem}.json"
    if not f.exists():
        f = REG_INDEX / f"{prefix}_{kind}_by_county.json"
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return None
    # 裸名文件若实际不属于本省（前缀不符），视为没有
    if d and not all(k.startswith(prefix) for k in list(d)[:50]):
        return None
    return d


def is_leaf(meta: dict) -> bool:
    return meta.get("level") in ("city", "county")


def audit_province(prefix: str, places: dict, meta: dict) -> dict:
    codes = sorted(c for c in places if c.startswith(prefix) and is_leaf(meta.get(c, {})))
    # 省份条目本身（如 410000）也算一类数据（省级 summary/history）
    prov_code = f"{prefix}0000"

    r = {
        "prefix": prefix, "name": PROV.get(prefix, prefix),
        "n": len(codes),
        "landed": {k: 0 for k in BASE},
        "prose": 0,
        "stats_sum": 0,
        "corpus_have": 0, "corpus_big": 0, "corpus_disambig": 0, "corpus_none": 0,
        "reg_ich_have": 0, "reg_ich_missing": 0, "reg_nhi_have": 0, "reg_nhi_missing": 0,
        "unlanded": [],       # 有语料、无正文
        "no_corpus": [],      # 无语料、无正文
        "reg_unlanded": [],   # 名录有、条目无
        "img_broken": [],
    }

    for c in codes:
        o = places[c]
        for k in BASE:
            if o.get(k):
                r["landed"][k] += 1
        # 「有正文」严格定义：正文七字段任一（不含 sights/heritage —— 那是名录层）
        body = any(o.get(k) for k in PROSE) or any(o.get(k) for k in PROSE_LIST) \
            or bool(o.get("stats"))
        if body:
            r["prose"] += 1
        r["stats_sum"] += len(o.get("stats") or {})

        # C1 语料
        cp = corpus_path(c, o.get("name") or "")
        csize = 0
        if cp is not None:
            txt = cp.read_text(encoding="utf-8", errors="ignore")
            csize = len(txt.encode("utf-8"))
            r["corpus_have"] += 1
            if csize >= 3000:
                r["corpus_big"] += 1
            elif DISAMBIG.search(txt[:400]):
                r["corpus_disambig"] += 1
        else:
            r["corpus_none"] += 1

        # 「爬了没落库」= 有 ≥3KB 语料，但正文七字段全空
        if not body:
            if csize >= 3000:
                r["unlanded"].append((c, o.get("name", ""), csize))
            else:
                r["no_corpus"].append((c, o.get("name", ""), csize))

        # R1/R2 名录
        for kind, key_have, key_miss in (("ich", "reg_ich_have", "reg_ich_missing"),
                                          ("nhi", "reg_nhi_have", "reg_nhi_missing")):
            reg = register(prefix, kind)
            if reg is None:
                continue
            items = reg.get(c) or reg.get(str(c)) or []
            if not items:
                continue
            field = "heritage" if kind == "ich" else "sights"
            have = set()
            for x in (o.get(field) or []):
                have.add(norm(str(x.get("name", ""))))
                have.add(nbase(str(x.get("name", ""))))
            missing = [x for x in items
                       if norm(str(x.get("name", ""))) not in have
                       and nbase(str(x.get("name", ""))) not in have]
            if missing:
                r[key_miss] += 1
                for x in missing:
                    r["reg_unlanded"].append((c, o.get("name", ""), kind,
                                              str(x.get("name", "")).strip()))
            else:
                r[key_have] += 1

        # IM 图片：src 指向本地文件是否存在
        for im in o.get("images") or []:
            src = im.get("src") or ""
            if re.match(r"^https?://", src):
                r["img_broken"].append((c, o.get("name", ""), src, "remote"))
            elif src and not (ROOT / src).exists():
                r["img_broken"].append((c, o.get("name", ""), src, "missing"))

    n = max(r["n"], 1)
    r["pct"] = {k: 100 * r["landed"][k] // n for k in BASE}
    r["prose_pct"] = 100 * r["prose"] // n
    r["stats_avg"] = round(r["stats_sum"] / n, 1)
    r["corpus_pct"] = 100 * r["corpus_have"] // n
    # 规范里的省条目
    po = places.get(prov_code)
    r["province_entry"] = bool(po and (po.get("summary") or po.get("history")))
    return r


def gaps(r: dict) -> list[str]:
    out = []
    for k, target in BASE.items():
        if r["pct"][k] < target - 2:
            out.append(f"{k} {r['pct'][k]}%<{target}%")
    if r["stats_avg"] < 5.5:
        out.append(f"stats均 {r['stats_avg']}<5.5")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="河南标准：各省市县数据缺失审计")
    ap.add_argument("prefixes", nargs="*", help="省 adcode 前缀，默认全部")
    ap.add_argument("--unlanded", action="store_true", help="只列爬了没落库")
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--limit", type=int, default=8, help="每类明细最多列几行")
    args = ap.parse_args()

    places = load_places()
    meta = load_meta()
    todo = args.prefixes or sorted(PROV)
    todo = [p for p in todo if any(c.startswith(p) for c in places)]

    rows = [audit_province(p, places, meta) for p in todo]

    if args.as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0

    if args.unlanded:
        print("=== 爬了没落库（语料 ≥3KB，正文七字段全空）===")
        tot = 0
        for r in rows:
            if r["unlanded"]:
                print(f"\n{r['name']}({r['prefix']}) {len(r['unlanded'])} 条")
                for c, nm, sz in r["unlanded"][:args.limit]:
                    print(f"    {c} {nm:<12} 语料 {sz/1024:.1f}KB")
                tot += len(r["unlanded"])
        print(f"\n合计 {tot} 条可立即落库")
        print("\n=== 名录有、条目无（爬了没落库）===")
        tot2 = 0
        for r in rows:
            if r["reg_unlanded"]:
                ich = sum(1 for x in r["reg_unlanded"] if x[2] == "ich")
                nhi = sum(1 for x in r["reg_unlanded"] if x[2] == "nhi")
                print(f"  {r['name']:<8} 非遗缺 {ich:>4}  国保缺 {nhi:>4}")
                tot2 += len(r["reg_unlanded"])
        print(f"\n合计 {tot2} 条名录项未落到条目")
        return 1 if (tot or tot2) else 0

    hdr = f"{'省':<7}{'条数':>5}{'正文':>6}{'summary':>8}{'climate':>8}{'layout':>7}"
    hdr += f"{'customs':>8}{'history':>8}{'people':>7}{'foods':>6}{'imgs':>6}{'stats':>6}{'语料':>6} 缺失"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        g = gaps(r)
        print(f"{r['name']:<7}{r['n']:>5}{r['prose_pct']:>5}%"
              f"{r['pct']['summary']:>7}%{r['pct']['climate']:>7}%{r['pct']['layout']:>6}%"
              f"{r['pct']['customs']:>7}%{r['pct']['history']:>7}%{r['pct']['people']:>6}%"
              f"{r['pct']['foods']:>5}%{r['pct']['images']:>5}%{r['stats_avg']:>6}"
              f"{r['corpus_pct']:>5}% "
              + (" ".join(g) if g else "已达标"))

    print("\n=== 汇总 ===")
    print(f"条目合计 {sum(r['n'] for r in rows)}")
    print(f"有正文   {sum(r['prose'] for r in rows)}")
    unl = sum(len(r["unlanded"]) for r in rows)
    noc = sum(len(r["no_corpus"]) for r in rows)
    print(f"爬了没落库（有语料无正文）{unl}")
    print(f"无正文且无可用语料        {noc}")
    print(f"名录未落条目              {sum(len(r['reg_unlanded']) for r in rows)}")
    print(f"图片 src 有问题           {sum(len(r['img_broken']) for r in rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
