"""量我 lane（25 省）每省的语料可用度：语料字节数分布、消歧义页占比、缺语料条目。

只读，不改任何文件。输出用于决定下一省先做哪个。
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
CORPUS = HERE / "_corpus" / "wiki_cn"

LANE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45", "46",
        "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]
NAME = {"11": "北京", "12": "天津", "13": "河北", "15": "内蒙古", "21": "辽宁",
        "22": "吉林", "23": "黑龙江", "31": "上海", "36": "江西", "43": "湖南",
        "45": "广西", "46": "海南", "50": "重庆", "51": "四川", "52": "贵州",
        "53": "云南", "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海",
        "64": "宁夏", "65": "新疆"}

DISAMBIG = re.compile(r"消歧义|可以指|可指")


def corpus_of(adcode: str, name: str) -> pathlib.Path | None:
    p = CORPUS / f"{adcode}_{name}.txt"
    if p.exists():
        return p
    hits = list(CORPUS.glob(f"{adcode}_*.txt"))
    return hits[0] if hits else None


def main() -> int:
    only = [a for a in sys.argv[1:] if a.isdigit()]
    todo = only or LANE
    print(f"{'省':<6}{'条目':>5}{'有料':>5}{'≥3K':>5}{'<3K':>5}{'无料':>5}{'歧义':>5}{'中位B':>8}")
    grand = [0, 0, 0, 0, 0, 0]
    for p in todo:
        ents = sorted(f for f in PLACES.glob(f"{p}*.json") if len(f.stem) == 6)
        n = have = big = small = none = dis = 0
        sizes = []
        for f in ents:
            o = json.loads(f.read_text(encoding="utf-8"))
            n += 1
            cp = corpus_of(f.stem, o.get("name") or "")
            if cp is None:
                none += 1
                continue
            t = cp.read_text(encoding="utf-8", errors="ignore")
            b = len(t.encode("utf-8"))
            sizes.append(b)
            have += 1
            if b >= 3000:
                big += 1
            else:
                small += 1
            if b < 3000 and DISAMBIG.search(t[:400]):
                dis += 1
        sizes.sort()
        med = sizes[len(sizes) // 2] if sizes else 0
        print(f"{NAME.get(p,p):<6}{n:>5}{have:>5}{big:>5}{small:>5}{none:>5}{dis:>5}{med:>8}")
        for i, v in enumerate((n, have, big, small, none, dis)):
            grand[i] += v
    print(f"{'合计':<6}{grand[0]:>5}{grand[1]:>5}{grand[2]:>5}{grand[3]:>5}{grand[4]:>5}{grand[5]:>5}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
