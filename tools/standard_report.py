"""standard_report.py — 以河南(41)为基准的四省落库完成度报表。

用法：python tools/standard_report.py
输出各指标与河南的差距，作为「全面落库以河南省成果为标准」的对齐依据。
"""
from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
PROVS = {
    "41": "河南（基准）", "14": "山西", "34": "安徽", "37": "山东",
    "42": "湖北", "32": "江苏", "33": "浙江", "35": "福建", "44": "广东",
    # 25 省 lane（11–65 去掉 14/34/37/42）
    "11": "北京", "12": "天津", "13": "河北", "15": "内蒙古", "21": "辽宁",
    "22": "吉林", "23": "黑龙江", "31": "上海", "36": "江西", "43": "湖南",
    "45": "广西", "46": "海南", "50": "重庆", "51": "四川", "52": "贵州",
    "53": "云南", "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海",
    "64": "宁夏", "65": "新疆",
}


def metrics(prefix: str) -> dict:
    files = sorted(PLACES.glob(f"{prefix}*.json"))
    n = len(files)
    m = {
        "n": n, "summary": 0, "climate": 0, "layout": 0, "customs": 0,
        "timeline_nz": 0, "people_nz": 0, "foods_nz": 0,
        "stats": [], "images": 0, "draft": 0,
    }
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("summary"):
            m["summary"] += 1
        if o.get("climate"):
            m["climate"] += 1
        if o.get("layout"):
            m["layout"] += 1
        if o.get("customs"):
            m["customs"] += 1
        if o.get("timeline"):
            m["timeline_nz"] += 1
        if o.get("people"):
            m["people_nz"] += 1
        if o.get("foods"):
            m["foods_nz"] += 1
        if o.get("images"):
            m["images"] += 1
        if o.get("status") == "草稿":
            m["draft"] += 1
        m["stats"].append(len(o.get("stats", {})))
    m["stats_avg"] = round(sum(m["stats"]) / n, 1) if n else 0
    return m


def main() -> int:
    base = metrics("41")
    print(f"基准 河南(41): {base['n']}条")
    print(f"  summary 100% | climate {100*base['climate']//base['n']}% | layout "
          f"{100*base['layout']//base['n']}% | customs {100*base['customs']//base['n']}% | "
          f"images {100*base['images']//base['n']}% | stats均值 {base['stats_avg']}")
    print()
    print(f"{'省':8} {'条数':>4} {'summary':>8} {'climate':>8} {'layout':>7} {'customs':>8} "
          f"{'timeline':>9} {'people':>7} {'foods':>6} {'images':>7} {'stats均':>6} 与基准差距")
    for p, name in PROVS.items():
        if p == "41":
            continue
        m = metrics(p)
        gaps = []
        for k, pct_base in [("summary", 100), ("climate", 98), ("layout", 100),
                            ("customs", 100)]:
            pct = 100 * m[k] // m["n"] if m["n"] else 0
            if pct < pct_base - 2:
                gaps.append(f"{k} {pct}%<{pct_base}%")
        if m["stats_avg"] < 5.5:
            gaps.append(f"stats均 {m['stats_avg']}<5.5")
        flag = " ".join(gaps) if gaps else "已达标"
        print(f"{name:8} {m['n']:>4} {100*m['summary']//m['n']:>7}% "
              f"{100*m['climate']//m['n']:>7}% {100*m['layout']//m['n']:>6}% "
              f"{100*m['customs']//m['n']:>7}% {100*m['timeline_nz']//m['n']:>8}% "
              f"{100*m['people_nz']//m['n']:>6}% {100*m['foods_nz']//m['n']:>5}% "
              f"{100*m['images']//m['n']:>6}% {m['stats_avg']:>6} {flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
