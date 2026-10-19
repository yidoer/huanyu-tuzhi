"""分析 44 省缺口：哪些条目缺 summary/climate/customs；dict 与 JSON 是否一致。"""
from __future__ import annotations
import ast, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

def load_content(prefix):
    d = {}
    for p in sorted(HERE.glob(f"content_{prefix}*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "CONTENT":
                for k, v in zip(n.value.keys, n.value.values):
                    d.setdefault(str(k.value), {})
                    d[str(k.value)] = {"_file": p.name, "_keys": [kk.value for kk in v.keys] if isinstance(v, ast.Dict) else None}
    return d

cnt = load_content("44")
files = sorted(PLACES.glob("44*.json"))
print(f"条目 {len(files)}  字典 {len(cnt)}")
miss = {"summary": [], "climate": [], "customs": [], "layout": []}
json_only = []
for f in files:
    o = json.loads(f.read_text(encoding="utf-8"))
    ad = o["adcode"]
    for k in miss:
        if not o.get(k):
            miss[k].append(ad)
    c = cnt.get(ad)
    if c is None:
        json_only.append((ad, o["name"], "no dict entry"))
        continue
    for k in ("summary", "climate", "customs", "layout"):
        if o.get(k) and k not in (c["_keys"] or []):
            json_only.append((ad, o["name"], k))
for k, v in miss.items():
    print(f"\n缺 {k}: {len(v)}")
    print("  " + " ".join(v))
print(f"\n仅存在于 JSON、字典里没有 → 重建会丢: {len(json_only)}")
for x in json_only:
    print("  ", x)
