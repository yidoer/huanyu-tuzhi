"""_enrich42_c.py — 补 42（湖北）缺 climate 的条目。

来源与写法（严格分级）：
  A. 条目**自身**的 {{Weather box}}（在语料正文里，如兴山县、利川市）→
     月份均温、年平均（各月算术平均）、年降水（各月合计）、record 极值。
     这是本县实测数据，最优先。
  B. 条目**自身**信息框的 |climate / |temperature_mean / |precipitation
     （如硚口区、东西湖区、宜都市）→ 直接照抄。
  C. 以上皆无的区县：中文维基湖北县级条目普遍**没有**气候数据（已实测：
     Template:<地名>气候数据 仅 21 个且全是市/少数县级市，条目正文亦无
     {{Weather box}}）。按河南基准的做法，用**父市市域气候值**补，
     且每个值后明标「（<父市>市域值）」，不冒充本县实测。
     来源登记为父市维基条目 URL。

只补空 climate；已有内容一律不动。
运行：uv run --project .. python -I _enrich42_c.py [--dry-run]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"
TODAY = "2026-10-14"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def W(name: str) -> str:
    return "https://zh.wikipedia.org/wiki/" + name


def num(s: str) -> float | None:
    s = s.replace("−", "-").replace("–", "-").strip()
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(m.group(0)) if m else None


def parse_box(raw: str) -> dict:
    """从条目正文内嵌的 {{Weather box}} 取字段（与 _climate_from_template.py 同规则）。"""
    out: dict = {"mean": {}, "precip": {}, "hi_rec": {}, "lo_rec": {},
                 "period": ""}
    m = re.search(r"\|\s*location\s*=\s*([^\n|]+)", raw)
    if m:
        out["period"] = m.group(1).strip()
    for line in raw.split("\n"):
        line = line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        k, _, v = line[1:].partition("=")
        mm = re.match(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(.*)$",
                      k.strip())
        if not mm:
            continue
        mon, field = mm.group(1), mm.group(2).strip().lower()
        x = num(v)
        if x is None:
            continue
        if field == "mean c":
            out["mean"][mon] = x
        elif field == "precipitation mm":
            out["precip"][mon] = x
        elif field == "record high c":
            out["hi_rec"][mon] = x
        elif field == "record low c":
            out["lo_rec"][mon] = x
    return out


def inline_weatherbox(ad: str) -> dict:
    """读该条目语料，若正文内嵌 {{Weather box}} 则算出气候字段。"""
    cf = list(WIKI.glob(f"{ad}_*.txt"))
    if not cf:
        return {}
    raw = cf[0].read_text(encoding="utf-8")
    i = raw.lower().find("weather box")
    if i < 0:
        return {}
    j = raw.find("\n}}", i)
    seg = raw[i:j if j > 0 else len(raw)]
    b = parse_box(seg)
    per = f"（{b['period']}）" if b["period"] else ""
    cl: dict = {}
    if len(b["mean"]) == 12:
        cl["一月均温"] = f"{b['mean']['Jan']:g}℃{per}"
        cl["七月均温"] = f"{b['mean']['Jul']:g}℃{per}"
        cl["年平均气温"] = (f"{sum(b['mean'].values()) / 12:.1f}℃{per}"
                            "（各月均温算术平均）")
    if len(b["precip"]) == 12:
        cl["年降水量"] = f"{sum(b['precip'].values()):g} 毫米{per}（各月合计）"
    if b["hi_rec"]:
        cl["极端最高气温"] = f"{max(b['hi_rec'].values()):g}℃{per}"
    if b["lo_rec"]:
        cl["极端最低气温"] = f"{min(b['lo_rec'].values()):g}℃{per}"
    return cl


# ---------- 信息框/正文直接写明的条目自有数据 ----------
# 硚口区：信息框 |climate = 亚热带季风气候；|Precipitation = 1300mm
# 东西湖区：信息框 |climate / |temperature_mean / |Precipitation / |Sunshine hrs
# 宜都市：信息框 |climate = 亚热带季风气候；正文「宜都市属亚热带季风气候，四季分明……」
INFOBOX: dict[str, dict] = {
    "420104": {
        "气候类型": "亚热带季风气候",
        "年降水量": "1300 毫米（区条目信息框）",
    },
    "420112": {
        "气候类型": "亚热带季风气候",
        "年平均气温": "17.3℃（区条目信息框）",
        "年降水量": "1107.3 毫米（区条目信息框）",
        "年日照时数": "1662.0 小时（区条目信息框）",
    },
    "420581": {
        "气候类型": "亚热带季风气候",
        "四季特征": "四季分明，气候温和，雨量充沛，光照充足，严冬酷暑时间短",
    },
}

# 利川市条目的维基标题带消歧义限定词
WIKI_TITLE = {"422802": "利川市 (湖北省)"}


def main() -> int:
    dry = "--dry-run" in sys.argv

    parent_cl: dict[str, dict] = {}
    parent_name: dict[str, str] = {}
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            parent_cl[f.stem] = o["climate"]
            parent_name[f.stem] = o["name"]

    n_real = n_city = 0
    skipped: list[str] = []
    for f in sorted(PLACES.glob("42*.json")):
        ad = f.stem
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            continue
        if ad.endswith("0000"):
            skipped.append(f"{ad} {o['name']}（省级，留给人工 prose）")
            continue
        p = o.get("parent")
        own = inline_weatherbox(ad)
        if own:
            cl = own
            src_tier, src_name = "own", WIKI_TITLE.get(ad, o["name"])
            n_real += 1
        elif ad in INFOBOX:
            cl = dict(INFOBOX[ad])
            src_tier, src_name = "own", WIKI_TITLE.get(ad, o["name"])
            n_real += 1
        elif p in parent_cl and parent_cl[p]:
            cname = parent_name[p]
            cl = {k: f"{v}（{cname}市域值）" for k, v in parent_cl[p].items()}
            src_tier, src_name = "parent", cname
            n_city += 1
        else:
            skipped.append(f"{ad} {o['name']}（父市无气候值）")
            continue

        if dry:
            print(f"[{ad}] {o['name']} <- {src_tier} {src_name} {list(cl)}")
            continue

        o["climate"] = cl
        url = W(src_name)
        srcs = o.setdefault("sources", [])
        if not any((s.get("url") or "") == url for s in srcs):
            title = (f"{src_name} — 维基百科（气候为本县条目数据）"
                     if src_tier == "own"
                     else f"{src_name} — 维基百科（气候为市域值）")
            srcs.append({"title": title, "url": url,
                         "publisher": "维基百科（中文）",
                         "accessed": TODAY, "tier": "S2"})
        o["status"] = "草稿"
        o["updated"] = TODAY
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        print(f"  ✓ [{ad}] {o['name']} {src_tier} {list(cl)}")

    print(f"\n本县实测/信息框 {n_real} 条；父市市域值 {n_city} 条")
    for s in skipped:
        print("  跳过:", s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
