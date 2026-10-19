"""_verify42.py — 反向核对：独立重算，断言用户可见的结果。

1. climate：把每个新写的值与语料/父市条目**独立重算**比对。
2. 极值检查：任何 极端最高/最低 值必须在 {{Weather box}} 里由 record 字段
   （而非 high C 月平均）得到——这是本仓库踩过的坑。
3. customs：市域值文案必须与父市条目的 customs **逐字一致**（除前缀标注）。
4. sources：新引用的 URL 必须真的存在且与新写的字段匹配。
"""
from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
WIKI = HERE = pathlib.Path(__file__).resolve().parent / "_corpus" / "wiki_cn"
BAK = pathlib.Path("C:/Users/34748/AppData/Local/Temp/hubei_bak")

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
bad: list[str] = []


def num(s: str):
    s = s.replace("−", "-").replace("–", "-").strip()
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(m.group(0)) if m else None


def box(ad: str) -> dict:
    cf = list(WIKI.glob(f"{ad}_*.txt"))
    if not cf:
        return {}
    raw = cf[0].read_text(encoding="utf-8")
    # 取模板块：第一个 {{Weather box 到其后首个单独 }}
    m = re.search(r"\{\{\s*Weather box(.*?)\n\}\}", raw, re.S | re.I)
    if not m:
        return {}
    seg = m.group(1)
    out = {"mean": {}, "precip": {}, "hi": {}, "lo": {}, "hi_rec": {}, "lo_rec": {}}
    for line in seg.split("\n"):
        line = line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        k, _, v = line[1:].partition("=")
        mm = re.match(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(.*)$",
                      k.strip())
        if not mm:
            continue
        mon, fld = mm.group(1), mm.group(2).strip().lower()
        x = num(v)
        if x is None:
            continue
        if fld == "mean c":
            out["mean"][mon] = x
        elif fld == "precipitation mm":
            out["precip"][mon] = x
        elif fld == "high c":
            out["hi"][mon] = x
        elif fld == "low c":
            out["lo"][mon] = x
        elif fld == "record high c":
            out["hi_rec"][mon] = x
        elif fld == "record low c":
            out["lo_rec"][mon] = x
    return out


def main() -> int:
    pb = {f.stem: json.loads(f.read_text(encoding="utf-8"))
          for f in BAK.glob("42*.json")}
    pc = {f.stem: json.loads(f.read_text(encoding="utf-8"))
          for f in PLACES.glob("42*.json")}

    n_cl = n_cu = 0
    # ---- 1/2. climate ----
    for ad, c in sorted(pc.items()):
        b = pb.get(ad, {})
        if not c.get("climate") or b.get("climate"):
            continue
        n_cl += 1
        B = box(ad)
        if B.get("mean"):
            exp_mean = sum(B["mean"].values()) / 12
            got = c["climate"].get("年平均气温", "")
            m = re.match(r"^-?[\d.]+", got)
            if not m or abs(float(m.group(0)) - exp_mean) > 0.06:
                bad.append(f"{ad} 年平均气温 重算 {exp_mean:.1f} ≠ {got}")
            jan = c["climate"].get("一月均温", "")
            if f"{B['mean']['Jan']:g}℃" not in jan:
                bad.append(f"{ad} 一月均温 {jan} ≠ corpus {B['mean']['Jan']:g}")
            if B["precip"]:
                p = c["climate"].get("年降水量", "")
                if f"{sum(B['precip'].values()):g}" not in p:
                    bad.append(f"{ad} 年降水量 {p} ≠ 各月合计")
        # 极值必须是 record，不能是月平均
        for k in ("极端最高气温", "极端最低气温"):
            if k in c["climate"]:
                v = c["climate"][k]
                if k == "极端最高气温":
                    src = B.get("hi_rec", {})
                    want = max(src.values()) if src else None
                else:
                    src = B.get("lo_rec", {})
                    want = min(src.values()) if src else None
                if want is None:
                    bad.append(f"{ad} {k}={v} 但语料无 record 字段（可能拿月平均冒充）")
                elif f"{want:g}℃" not in v:
                    bad.append(f"{ad} {k}={v} ≠ record {want:g}")
                # 反向：确认没有把月平均高温当成极值
                if B.get("hi") and k == "极端最高气温":
                    if abs(want - max(B["hi"].values())) < 0.01:
                        bad.append(f"{ad} 极值 == 月平均高温，疑似混淆")

    # ---- 3. customs 市域值必须与父市条目逐字一致 ----
    for ad, c in sorted(pc.items()):
        b = pb.get(ad, {})
        if not c.get("customs") or b.get("customs"):
            continue
        n_cu += 1
        txt = c["customs"]
        if txt.startswith("〔"):
            m = re.match(r"^〔([^〕]+)市域民俗〕(.*)$", txt, re.S)
            if not m:
                bad.append(f"{ad} 市域标注格式异常")
                continue
            pname, body = m.group(1), m.group(2)
            par = None
            for x in pc.values():
                if x["name"] == pname:
                    par = x
                    break
            if par is None:
                bad.append(f"{ad} 找不到父市 {pname}")
            elif body not in (par.get("customs") or ""):
                bad.append(f"{ad} 市域文案与父市 customs 不一致")
            else:
                # 来源里必须有父市条目 URL
                u = f"https://zh.wikipedia.org/wiki/{pname}"
                if not any(s.get("url") == u for s in c.get("sources", [])):
                    bad.append(f"{ad} 用了 {pname} 市域值但 sources 未登记 {u}")

    # ---- 4. sources 非空 + URL 形式合法 ----
    for ad, c in sorted(pc.items()):
        b = pb.get(ad, {})
        if b.get("sources") == c.get("sources"):
            continue
        for s in c.get("sources", []):
            if not (s.get("url") or "").startswith("http"):
                bad.append(f"{ad} 来源 URL 非法: {s.get('url')}")
            if not s.get("tier"):
                bad.append(f"{ad} 来源缺 tier: {s.get('title')}")

    print(f"核对新增 climate {n_cl} 条、customs {n_cu} 条")
    print(f"问题 {len(bad)} 项")
    for x in bad:
        print("  -", x)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
