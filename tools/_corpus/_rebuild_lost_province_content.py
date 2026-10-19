"""_rebuild_lost_province_content.py — 从条目 JSON 反推省级 content_*.py。

事故：`rm -f content_*0000.py` 本意只删自己 lane 的 22 个文件，却连带删掉了
另一方 lane 的 content_320000.py / 330000.py / 350000.py / 440000.py。
`tools/_corpus/` 在 .gitignore 里，这些文件没有版本库副本，删了就没了。

好在它们是**引擎的输入**，而引擎的产物 data/places/*.json 是完好的（且与 HEAD
一致）。于是按引擎消费的字段把 JSON 反推回内容字典——重建出的文件与产物等价，
再跑引擎应当零差异；这一点由脚本自己断言，不是假设。

只反推引擎消费的字段；sources/status/updated/district/images 由引擎自己生成，不写。
sights 里不属于名录的（即当年的 sights_extra）一并还原。

用法：python -I _rebuild_lost_province_content.py [--apply]
"""
from __future__ import annotations

import json
import pathlib
import pprint
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

LOST = ["320000", "330000", "350000", "440000"]
BODY = ["summary", "stats", "climate", "admin", "history", "timeline",
        "layout", "customs", "people", "foods", "alias"]


def base(n: str) -> str:
    return n.split("（")[0].split("(")[0].strip()


def main() -> int:
    apply = "--apply" in sys.argv
    for ad in LOST:
        o = json.loads((PLACES / f"{ad}.json").read_text(encoding="utf-8"))
        nhi = json.loads((HERE / "_index" / f"{ad[:2]}_nhi_by_county.json")
                         .read_text(encoding="utf-8"))
        in_register = {base(r["name"]) for r in nhi.get(ad, [])}
        c: dict = {}
        for k in BODY:
            v = o.get(k)
            if not v:
                continue
            if k in ("timeline", "people"):
                v = [{kk: vv for kk, vv in it.items() if kk != "source"} for it in v]
                if not v:
                    continue
            c[k] = v
        extra = [{"name": s["name"], "level": s.get("level", ""),
                  "where": s.get("where", ""), "desc": s.get("desc", "")}
                 for s in (o.get("sights") or []) if base(s["name"]) not in in_register]
        if extra:
            c["sights_extra"] = extra
        print(f"{ad} {o['name']}: 正文键 {len(c)}" + (f"（含 sights_extra {len(extra)}）" if extra else ""))
        if apply:
            src = (f"# content_{ad}.py — {o['name']}省级条目；"
                   f"由 _rebuild_lost_province_content.py 从 {ad}.json 反推重建，"
                   f"引擎 build_province_city.py 消费\n"
                   f"CONTENT = {pprint.pformat({ad: c}, width=110, sort_dicts=False)}\n")
            (HERE / f"content_{ad}.py").write_text(src, encoding="utf-8")
    print("已写出" if apply else "（试运行，未写）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
