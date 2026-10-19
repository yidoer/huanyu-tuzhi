"""_recover_province_content.py — 从 HEAD 找回 22 个省级条目的正文。

背景（实测，非推测）：
    HEAD 里 11/12/…/65 共 22 个省级条目的 summary/stats/climate/history/
    timeline/layout/customs/people/foods 是完整的（071fa40、0d8e9b3 落库），
    但工作区这些字段是空的——某个时刻 build_province_city.py 在没有
    content_{prefix}0000.py 的情况下跑过，整条按空字典重写，正文就没了。
    （证据：`git diff` 全是删除；且 22 条恰好是省级条目，市/县条目未受影响。）

做法：
    不动 data/places/*.json，只把 HEAD 的正文**写成内容字典**
    content_{prefix}0000.py，再由引擎按正常路径重建。这样修好后是
    「引擎产物」，而不是手改的 JSON——下次重跑引擎不会再丢。

    HEAD 的 sights 里若含名录之外的名胜（工作区名录层里没有的），
    一并转成 sights_extra，免得修正文时把名胜也丢掉。

用法：python -I _recover_province_content.py [--apply]
      不加 --apply 只打印将要写的内容摘要。
"""
from __future__ import annotations

import json
import pathlib
import pprint
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "data" / "places"
HEAD = pathlib.Path("C:/Users/34748/AppData/Local/Temp/head_places/data/places")

PREFIXES = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43",
            "45", "46", "50", "51", "52", "53", "54", "61", "62", "63",
            "64", "65"]

# 引擎消费的正文字段；sources/updated/status/images/districts 由引擎负责，不写。
BODY = ["summary", "stats", "climate", "admin", "history", "timeline",
        "layout", "customs", "people", "foods", "alias"]


def strip_sources(items):
    """timeline/people 的 source 由引擎按条目维基 URL 补，这里只留内容字段。"""
    out = []
    for it in items or []:
        out.append({k: v for k, v in it.items() if k != "source"})
    return out


def main() -> int:
    apply = "--apply" in sys.argv
    report = []
    for p in PREFIXES:
        ad = f"{p}0000"
        hf, wf = HEAD / f"{ad}.json", WORK / f"{ad}.json"
        if not hf.exists():
            report.append((ad, "无 HEAD 版本", 0))
            continue
        h = json.loads(hf.read_text(encoding="utf-8"))
        w = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else {}
        c: dict = {}
        for k in BODY:
            v = h.get(k)
            if not v:
                continue
            if k in ("timeline", "people"):
                v = strip_sources(v)
                if not v:
                    continue
            c[k] = v
        # HEAD 有、工作区名录层没有的名胜 → sights_extra，避免修正文时丢名胜
        have = {s["name"] for s in (w.get("sights") or [])}
        extra = [{"name": s["name"], "level": s.get("level", ""),
                  "where": s.get("where", ""), "desc": s.get("desc", "")}
                 for s in (h.get("sights") or []) if s.get("name") not in have]
        if extra:
            c["sights_extra"] = extra
        if not c:
            report.append((ad, "HEAD 也没有正文", 0))
            continue
        # 用 pprint 生成字面量：它输出的是**合法 Python**（repr 转义），
        # 而 json.dumps 的缩进切片会把字符串首尾引号切掉，写出坏文件。
        src = (f"# content_{ad}.py — {h['name']}省级条目；正文自 HEAD 找回"
               f"（见 _recover_province_content.py 的文件头），引擎 build_province_city.py 消费\n"
               f"CONTENT = {pprint.pformat({ad: c}, width=110, sort_dicts=False)}\n")
        if apply:
            (HERE / f"content_{ad}.py").write_text(src, encoding="utf-8")
        report.append((ad, h["name"], len(c)))
    for ad, nm, n in report:
        print(f"  {ad} {nm:<14} 正文键 {n}")
    print(f"\n{'已写出' if apply else '（试运行，未写）'} {sum(1 for *_, n in report if n)} 个 content_*.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
