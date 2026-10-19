"""_scan42_customs.py — 扫描 42 缺 customs 条目语料里的民俗/物产/饮食/节庆线索。"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"

KEY = re.compile(r"民俗|习俗|習俗|风情|風情|节庆|節慶|庙会|廟會|特产|特產|小吃|"
                 r"名吃|美食|饮食|飲食|物产|物產|非遗|非遺|花鼓|皮影|龙灯|龍燈|"
                 r"舞龙|祭|庙|廟|歌|曲|戏|戲|酒|茶|宴")


def main() -> int:
    gaps = []
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if not o.get("customs"):
            gaps.append((f.stem, o["name"]))
    print(f"customs 缺 {len(gaps)} 条\n")
    for ad, name in gaps:
        cf = list(WIKI.glob(f"{ad}_*.txt"))
        if not cf:
            print(f"### {ad} {name}: NO CORPUS")
            continue
        t = cf[0].read_text(encoding="utf-8")
        secs = re.findall(r"^=+([^=\n]+)=+", t, re.M)
        hits = []
        for m in KEY.finditer(t):
            a = max(0, m.start() - 40)
            hits.append(t[a:m.end() + 90].replace("\n", " ").strip())
        print(f"### {ad} {name}  ({len(t.encode('utf-8'))}B) 节: {secs}")
        for h in hits[:8]:
            print("    ·", h[:170])
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
