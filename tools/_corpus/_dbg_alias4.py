import json, pathlib
P = pathlib.Path(r"C:\Users\34748\Documents\寰宇图志\data\places")
want = {
 "61": ["子长","彬县","凤翔","华县","高陵","户县","南郑","神木","横山"],
 "63": ["乐都","民和","同仁","玉树","互助","循化","平安","湟中","大通"],
 "36": ["星子","赣县","广丰","上饶","新建","波阳","宁冈"],
 "43": ["宁乡","祁阳","望城","江华","邵东","新化","溆浦"],
 "45": ["邕宁","临桂","宜州","鹿寨","融水","恭城"],
}
for p, keys in want.items():
    print(f"== {p}")
    for f in sorted(P.glob(f"{p}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        if any(k in o["name"] for k in keys):
            print(f"   {o['adcode']} {o['name']}")
