import json, pathlib, re
P = pathlib.Path("..").resolve() / "data" / "places"
names = {}
for f in P.glob("*.json"):
    o = json.loads(f.read_text(encoding="utf-8"))
    names[o["name"]] = o["adcode"]
miss = {
 "50": ["大足县","酉阳县","潼南县","梁平县","开县"],
 "11": ["延庆县","密云县"],
 "21": ["新宾县","阜新县","喀喇沁左翼县","普兰店市","大洼县"],
 "51": ["马尔康县","隆昌县","新津县","罗江县","射洪县"],
 "36": ["宁冈县","波阳县","分宜县","于都县","金溪县"],
 "13": [], "61": [], "43": [], "62": [], "63": [],
}
for p, olds in miss.items():
    print(f"== {p}")
    for old in olds:
        cands = [n for n in names if n.startswith(old.rstrip("县市区")) ]
        print(f"   {old:<10} -> {cands[:6]}")
