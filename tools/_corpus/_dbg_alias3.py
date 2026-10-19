import json, pathlib
P = pathlib.Path(r"C:\Users\34748\Documents\寰宇图志\data\places")
print("exists:", P.exists(), "count:", len(list(P.glob("*.json"))))
for p in ["50","11","21","51"]:
    ns = []
    for f in sorted(P.glob(f"{p}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        ns.append((o["adcode"], o["name"]))
    print(f"== {p} ({len(ns)} entries)")
    for a, n in ns:
        if any(k in n for k in ["大足","酉阳","潼南","梁平","开州","延庆","密云","新宾","阜新","喀喇沁","普兰店","大洼","马尔康","隆昌","新津","罗江","射洪"]):
            print(f"   {a} {n}")
