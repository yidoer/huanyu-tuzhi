# -*- coding: utf-8 -*-
"""Assert the protected keys are unchanged versus git HEAD for 3705-3709."""
import json, os, subprocess

REPO = r"C:\Users\34748\Documents\寰宇图志"
P = os.path.join(REPO, "data", "places")
PROT = ("adcode", "name", "level", "parent", "center", "districts", "sights", "images")

ids = sorted(f[:-5] for f in os.listdir(P) if f.endswith(".json")
             and f.startswith(("3705", "3706", "3707", "3708", "3709")))
bad = 0
for ad in ids:
    rel = "data/places/%s.json" % ad
    try:
        old = subprocess.run(["git", "-C", REPO, "show", "HEAD:" + rel],
                             capture_output=True, text=True, check=True).stdout
    except subprocess.CalledProcessError:
        continue  # new file, nothing to preserve
    o = json.loads(old)
    n = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    for k in PROT:
        if o.get(k) != n.get(k):
            bad += 1
            print("CHANGED", ad, k)
    if set(o) != set(n):
        print("KEY SET DIFF", ad, set(o) ^ set(n))
    if n["status"] != "草稿" or n["updated"] != "2026-10-13":
        bad += 1
        print("BAD status/updated", ad, n["status"], n["updated"])
    for s in n["sources"]:
        if s.get("url", "").startswith("http") and "accessed" not in s:
            print("SOURCE NO ACCESSED", ad, s.get("url"))
    for it in n["people"]:
        if not str(it.get("source", "")).startswith("https://zh.wikipedia.org/wiki/"):
            bad += 1
            print("BAD PEOPLE SRC", ad, it.get("name"), it.get("source"))
    for it in n["timeline"]:
        if not str(it.get("source", "")).startswith("http"):
            bad += 1
            print("BAD TL SRC", ad, it.get("period"))
print("checked", len(ids), "entries; problems:", bad)
