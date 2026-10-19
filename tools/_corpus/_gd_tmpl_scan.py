"""扫 44 语料里的气候模板引用 + 正文里的气候散文线索。"""
from __future__ import annotations
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"
TMPL = re.compile(r"\{\{\s*([^{}|]*?(?:气候数据|氣候數據))\s*\}\}")
CLIM = re.compile(r"气候|氣候")
for f in sorted(WIKI.glob("44*.txt")):
    t = f.read_text(encoding="utf-8")
    m = TMPL.search(t)
    has = len(CLIM.findall(t))
    print(f"{f.name[:6]} {f.name[7:-4]:10s} tmpl={m.group(1) if m else '-':28s} 气候提及={has}  size={len(t)}")
