import json, pathlib
P = pathlib.Path(r"C:\Users\34748\Documents\寰宇图志\data\places")
want = {
 "12": ["蓟州","宁河"],
 "15": ["鄂伦春","达尔罕","茂明安"],
 "22": ["扶余","前郭","长白"],
 "23": ["阿城","东宁","抚远","双城"],
 "62": ["肃南","华亭","华亭市"],
 "45": ["三江","富川","田阳","横州","横县"],
}
for p, keys in want.items():
    print(f"== {p}")
    for f in sorted(P.glob(f"{p}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if any(k in o["name"] for k in keys):
            print(f"   {o['adcode']} {o['name']}")
