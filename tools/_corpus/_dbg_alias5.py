import json, pathlib
P = pathlib.Path(r"C:\Users\34748\Documents\寰宇图志\data\places")
prov = {"61":("彬","华州","鄠邑","洛南","延长"), "36":("庐山","广丰","上饶","井冈山")}
for p, keys in prov.items():
    print(f"== {p}")
    for f in sorted(P.glob(f"{p}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if any(k in o["name"] for k in keys):
            print(f"   {o['adcode']} {o['name']}")
