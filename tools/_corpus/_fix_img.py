import json, pathlib
p = pathlib.Path("../../data/places/341600.json")
d = json.loads(p.read_text(encoding="utf-8"))
im = d["images"][1]
assert im["src"].startswith("http"), im["src"]
im["origin"] = im["src"]
im["src"] = "assets/img/341600-2.jpg"
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("fixed", d["images"][1])
