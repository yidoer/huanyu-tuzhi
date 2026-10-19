"""_tmp_hn_sources.py — 河南省条目 sources 合规性只读审计（临时脚本，用完可删）

只读扫描 data/places/41*.json，不写任何文件。输出：
  1. status 分布（已核实/草稿/其他）
  2. sources 为空或缺失的条目（adcode+名称，并标注是否有实质内容）
  3. status=已核实 违规清单：sources 为空，或含非 S0/S1 域名的 URL（按域名独立判定，
     不信任条目里自报的 tier 字段，另报两者不一致处）
  4. sights/timeline/people/images 每项 source 缺失数（独立复核：覆盖省级条目与 images，
     qa_sources.py 不查这两处）
  5. 全部 source URL 域名 top10（粗略分级：gov.cn/ihchina.cn≈S1，datav≈S0，
     wikipedia/wikimedia≈S2，其余≈S3 需人工判）
  6. S0 边界引用模式分布：自身 {adcode}_full / 父 {parent}_full / 其他；
     无下辖（无 districts）的条目引用自身 _full = 死链（DataV 对无子区划 adcode 返回 404）
  7. --sample-only：打印 12 个抽样 URL（JSON 数组，含百分号编码形式），供 PowerShell 逐个 HEAD 验活。
     抽样总体 = 条目级 sources[].url + sights[].source，去重后 random.seed(41) 固定抽样。

用法（仓库根目录）：
    uv run --project tools python tools/_corpus/_tmp_hn_sources.py
    uv run --project tools python tools/_corpus/_tmp_hn_sources.py --sample-only
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent.parent.parent
PLACES = ROOT / "data" / "places"

# ---- 粗略分级（任务给定） -------------------------------------------------
S0_HOSTS = {"geo.datav.aliyun.com"}
S1_SUFFIX = ("gov.cn",)          # 含 ncha.gov.cn 等一切政府域名
S1_HOSTS = {"ihchina.cn"}        # 及其子域
S2_SUFFIX = ("wikipedia.org", "wikimedia.org")


def domain_of(url: str) -> str:
    try:
        netloc = urlsplit(url.strip()).netloc.lower()
    except ValueError:
        return "(无法解析)"
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[-1]
    if ":" in netloc:
        netloc = netloc.split(":", 1)[0]
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc or "(无域名)"


def tier_of(d: str) -> str:
    if d in S0_HOSTS:
        return "S0"
    if d == "ihchina.cn" or d.endswith(".ihchina.cn") or d.endswith(S1_SUFFIX):
        return "S1"
    if d.endswith(S2_SUFFIX):
        return "S2"
    return "S3?"


def has_content(o: dict) -> bool:
    if any(o.get(k) for k in ("summary", "history", "layout", "customs", "admin")):
        return True
    if o.get("stats") or o.get("climate"):
        return True
    return any(o.get(k) for k in ("sights", "people", "heritage", "foods",
                                  "timeline", "images"))


def collect_urls(o: dict):
    """(url, 来源描述) 列表：条目级 sources + 各逐项 source。"""
    out = []
    for s in o.get("sources") or []:
        if isinstance(s, dict) and s.get("url"):
            out.append((str(s["url"]), "条目sources"))
    for key in ("sights", "timeline", "people"):
        for it in o.get(key) or []:
            if isinstance(it, dict) and it.get("source"):
                out.append((str(it["source"]), key))
    for it in o.get("images") or []:
        if isinstance(it, dict) and it.get("source"):
            out.append((str(it["source"]), "images"))
    return out


def boundary_pattern(o: dict):
    """返回 (模式, url)；模式 ∈ 自身_full / 父_full / 其他_full / 无S0边界。"""
    adcode, parent = str(o.get("adcode", "")), str(o.get("parent", ""))
    for s in o.get("sources") or []:
        if not isinstance(s, dict):
            continue
        url = str(s.get("url", ""))
        if "_full" not in url and "datav" not in url.lower():
            continue
        if f"/{adcode}_full" in url:
            return "自身 _full", url
        if parent and f"/{parent}_full" in url:
            return "父 _full", url
        return "其他", url
    return "无 S0 边界", ""


def main() -> int:
    sample_only = "--sample-only" in sys.argv
    files = sorted(PLACES.glob("41*.json"))
    entries = []
    for f in files:
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:  # 只读，绝不改写
            print(f"[JSON非法] {f.name}: {e}")
            continue
        o["_file"] = f.name
        entries.append(o)

    # ---- 7. 抽样（固定种子，可复现） ----
    pool, seen = [], set()
    for o in entries:
        for url, src in collect_urls(o):
            if url not in seen:
                seen.add(url)
                pool.append((url, f"{o.get('adcode')} {o.get('name')} {src}"))
    random.seed(41)
    sample = random.sample(pool, min(12, len(pool)))
    if sample_only:
        arr = [{"i": i, "guess": tier_of(domain_of(u)), "from": frm,
                "url": u, "enc": quote(u, safe=":/?#[]@!$&'()*+,;=-._~%")}
               for i, (u, frm) in enumerate(sample, 1)]
        print(json.dumps(arr, ensure_ascii=False, indent=1))
        return 0

    n = len(entries)
    print(f"# 河南条目 sources 合规审计（41*.json，共 {n} 个）\n")

    # ---- 1. status 分布 ----
    st = Counter(str(o.get("status", "(缺字段)")) for o in entries)
    print("## 1. status 分布")
    for k, v in st.most_common():
        print(f"  {k}: {v}")
    lv = Counter(str(o.get("level", "?")) for o in entries)
    print("  （层级：" + "、".join(f"{k} {v}" for k, v in sorted(lv.items())) + "）\n")

    # ---- 2. sources 为空/缺失 ----
    print("## 2. sources 为空/缺失的条目")
    empty = [(o, has_content(o)) for o in entries if not (o.get("sources") or [])]
    if not empty:
        print("  无")
    for o, hc in empty:
        mark = "有实质内容→违规" if hc else "（无实质内容，暂可空）"
        print(f"  {o.get('adcode')} {o.get('name')} [{o.get('level')}] {mark}")
    print()

    # ---- 3. 已核实违规 ----
    print("## 3. status=已核实 违规清单（域名独立判定）")
    verified = [o for o in entries if o.get("status") == "已核实"]
    viol, tier_mismatch = [], []
    for o in verified:
        srcs = o.get("sources") or []
        bad = []
        if not srcs:
            bad.append("sources 为空")
        for s in srcs:
            if not isinstance(s, dict):
                bad.append("sources 项非对象")
                continue
            u = str(s.get("url", ""))
            d, g = domain_of(u), tier_of(domain_of(u))
            if g not in ("S0", "S1"):
                bad.append(f"{d}({g}) {u}")
            declared = str(s.get("tier", ""))
            if declared and declared != g:
                tier_mismatch.append(
                    f"  {o.get('adcode')} {o.get('name')}: 自报 {declared} vs 域名判 {g} — {d}")
        if bad:
            viol.append((o, bad))
    print(f"  已核实共 {len(verified)} 条，违规 {len(viol)} 条")
    for o, bad in viol:
        print(f"  [违规] {o.get('adcode')} {o.get('name')}: " + "; ".join(bad))
    print(f"  （自报 tier 与域名判定不一致 {len(tier_mismatch)} 处，仅供参考）")
    for m in tier_mismatch:
        print(m)
    print()

    # ---- 4. 逐项 source 缺失（独立复核，含省级与 images） ----
    print("## 4. 逐项 source 缺失复核（全部层级，含 images；qa_sources 不查省级与 images）")
    miss = {}
    for key in ("sights", "timeline", "people", "images"):
        total = miss_n = 0
        details = []
        for o in entries:
            for i, it in enumerate(o.get(key) or []):
                total += 1
                if not (isinstance(it, dict) and it.get("source")):
                    miss_n += 1
                    label = it.get("name") or it.get("event") or it.get("caption") or it.get("src", "") if isinstance(it, dict) else str(it)
                    details.append(f"{o.get('adcode')} {o.get('name')} {key}[{i}] {str(label)[:24]}")
        miss[key] = (total, miss_n, details)
        print(f"  {key:9s} 共 {total:4d} 项，缺 source {miss_n} 项")
    for key in ("sights", "timeline", "people", "images"):
        _, _, details = miss[key]
        for d in details[:15]:
            print(f"    - {d}")
        if len(details) > 15:
            print(f"    …（另 {len(details) - 15} 条略）")
    print()

    # ---- 5. 域名 top10 ----
    print("## 5. source URL 域名分布 top10（条目级 sources + 全部逐项 source）")
    dc = Counter()
    for o in entries:
        for u, _ in collect_urls(o):
            dc[domain_of(u)] += 1
    for i, (d, c) in enumerate(dc.most_common(10), 1):
        print(f"  {i:2d}. {d:32s} {c:5d}  ≈{tier_of(d)}")
    others = sum(v for _, v in dc.most_common()[10:])
    print(f"      其余 {len(dc) - 10} 个域名合计 {others} 次；域名总数 {len(dc)}\n")

    # ---- 6. S0 边界引用模式 ----
    print("## 6. S0 边界引用模式（_full.json；无下辖条目引用自身 _full = 死链）")
    pat = Counter()
    dead = []
    for o in entries:
        p, url = boundary_pattern(o)
        lvl = str(o.get("level", "?"))
        pat[f"{lvl}/{p}"] += 1
        if p == "自身 _full" and not (o.get("districts") or []):
            dead.append(f"{o.get('adcode')} {o.get('name')} [{lvl}] → {url}")
    for k in sorted(pat):
        print(f"  {k}: {pat[k]}")
    print(f"  死链候选（无下辖却引自身 _full，DataV 对其返回 404）：{len(dead)}")
    for d in dead:
        print(f"    [死链] {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
