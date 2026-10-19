"""_scan42_cu2.py — 提取 42 缺 customs 条目语料中「民俗可写」的段落。

清洗：去 ref/footnote 模板、还原 [[链接]]、去表格与坐标模板，
只保留正文段落，并按小节标题归类，重点看 特产/文化/旅游/民族/宗教/方言/饮食。
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"

WANT = re.compile(r"特产|特產|饮食|飲食|小吃|美食|文化|旅游|旅遊|民族|宗教|方言|"
                  r"民俗|习俗|習俗|非遗|非遺|物产|物產|名产|名產")


def clean(t: str) -> str:
    t = re.sub(r"<ref[^>/]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{r\|[^}]*\}\}", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[([^]|]*)\|([^]]*)\]\]", r"\2", t)
    t = re.sub(r"\[\[([^]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"\[https?://\S+\s*([^]]*)\]", r"\1", t)
    t = re.sub(r"\[https?://\S+\]", "", t)
    return t


def main() -> int:
    out: dict[str, list[str]] = {}
    for f in sorted(PLACES.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("customs"):
            continue
        cf = list(WIKI.glob(f"{f.stem}_*.txt"))
        if not cf:
            continue
        raw = clean(cf[0].read_text(encoding="utf-8"))
        parts = re.split(r"^(=+[^=\n]+=+)$", raw, flags=re.M)
        blocks = []
        cur = "（导言）"
        for seg in parts:
            if re.match(r"^=+[^=\n]+=+$", seg.strip()):
                cur = seg.strip("= \t")
            else:
                body = " ".join(x.strip() for x in seg.split("\n") if x.strip())
                if body:
                    blocks.append((cur, body))
        keep = [(s, b) for s, b in blocks
                if WANT.search(s) or re.search(r"特产|特產|小吃|民俗|习俗|方言|非遗|"
                                               r"庙会|廟會|花鼓|皮影|戏曲|戲曲", b)]
        if keep:
            out[f.stem] = [f"[{s}] {b}" for s, b in keep]
            print(f"\n######## {f.stem} {o['name']}  ({len(raw.encode('utf-8'))}B)")
            for s, b in keep:
                print(f"  [{s}] {b[:600]}")
    (HERE / "_scan42_cu2.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(out)} 条有候选段落")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
