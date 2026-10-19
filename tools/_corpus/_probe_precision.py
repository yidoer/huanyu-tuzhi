import json, pathlib, re
HERE = pathlib.Path("_corpus/_index")
ROOT = pathlib.Path("..")
PLACES = ROOT / "data" / "places"
PAREN = re.compile(r"[（(].*?[)）]")
ADMIN = re.compile(r"[市縣县區区州盟旗镇鄉乡街道]$")
def norm(s):
    return ADMIN.sub("", PAREN.sub("", s or "").replace("File:","").rsplit(".",1)[0])
TAIL = re.compile(r"(甲午战争纪念地|近现代建筑群|近代建筑群|古建筑群|建筑群|纪念地|遗址群|遗址|旧址|墓葬群|墓群|墓地|石刻|造像|石窟|碑刻|故居|纪念馆|旧居|教堂旧址|遗址公园|纪念塔|烈士祠|陵园|大院|庄园|城墙|牌坊|会馆|当铺|书院)$")
def core_of(s):
    c = TAIL.sub("", s or "")
    return c if len(c) >= 3 else (s or "")

for pfx in ["32","33","35","44","14"]:
    pool = json.loads((HERE / f"image_candidates_{pfx}.json").read_text(encoding="utf-8"))
    entries = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in PLACES.glob(f"{pfx}*.json")}
    tot = sel = 0
    for ad, v in pool.items():
        o = entries.get(ad)
        if not o: continue
        city_keys = set()
        for nm in (o.get("name",""), entries.get(o.get("parent",""),{}).get("name","")):
            for k in (nm, norm(nm)):
                if len(k) >= 2: city_keys.add(k)
        cores = [core_of(norm(s["name"])) for s in (o.get("sights") or []) if s.get("name")]
        cores = [c for c in cores if len(c) >= 3]
        for c in v["candidates"]:
            tot += 1
            nt = norm(c["title"])
            if any(core in nt and (len(core) >= 5 or any(k in nt for k in city_keys)) for core in cores):
                sel += 1
    print(f"{pfx}: candidates={tot:5d}  matched-by-pick_images-rule={sel:5d}  ({100*sel/tot if tot else 0:.1f}%)")
