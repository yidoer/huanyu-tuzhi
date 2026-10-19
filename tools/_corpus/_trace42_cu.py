"""_trace42_cu.py — 抽查已有 customs 的出处，判断它们来自语料还是外部。"""
from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
P = ROOT / "data" / "places"
W = ROOT / "tools" / "_corpus" / "_corpus" / "wiki_cn"


def clean(t: str) -> str:
    t = re.sub(r"<ref[^>/]*/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"\{\{r\|[^}]*\}\}", "", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = re.sub(r"\[\[([^]|]*)\|([^]]*)\]\]", r"\2", t)
    t = re.sub(r"\[\[([^]]*)\]\]", r"\1", t)
    t = re.sub(r"<[^>]+>", "", t)
    return t


def main() -> int:
    n = 0
    for f in sorted(P.glob("42*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        cu = (o.get("customs") or "").strip()
        if not cu:
            continue
        n += 1
        if n > 16:
            break
        cf = list(W.glob(f"{f.stem}_*.txt"))
        corpus = clean(cf[0].read_text(encoding="utf-8")) if cf else ""
        # 取 customs 里最长的一句的前 18 字，看是否能在语料里找到
        frag = max(re.split(r"[。；;]", cu), key=len).strip()[:18]
        hit = frag in corpus
        extra = [s.get("url") for s in o.get("sources", [])
                 if "wikipedia.org" not in (s.get("url") or "")]
        print(f"{f.stem} {o['name']:10s} 命中语料={hit} len={len(cu):3d} "
              f"非维基来源={extra[:2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
