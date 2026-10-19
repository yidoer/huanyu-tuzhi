# -*- coding: utf-8 -*-
"""Extract infobox key=value pairs from the Shandong corpus files."""
import json, os, re, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
P = os.path.join(REPO, "data", "places")
W = os.path.join(os.path.dirname(__file__), "_corpus", "wiki")
W2 = os.path.join(os.path.dirname(__file__), "wiki2")

KEYS = ["area", "area_total", "population", "pop", "population_total", "census",
        "climate", "temperature", "temperature_mean", "precipitation", "dialect",
        "seat", "division", "town", "subdistrict", "usedname", "nameorigin",
        "web", "post", "GDP", "density", "language", "Belong", "Types", "county",
        "Pinyin", "founded", "admincode", "elevation", "image_city", "Photo"]

ids = sorted(f[:-5] for f in os.listdir(P) if f.startswith(("3705", "3706", "3707", "3708", "3709")))
for ad in ids:
    d = json.load(open(os.path.join(P, ad + ".json"), encoding="utf-8"))
    n = d["name"]
    p = os.path.join(W, n + ".txt")
    if not os.path.exists(p):
        print("####", ad, n, "(no wiki infobox)")
        continue
    t = open(p, encoding="utf-8").read()
    head = t[:6000]
    print("####", ad, n)
    for line in head.split("\n"):
        m = re.match(r"^\|\s*([A-Za-z_ ]+?)\s*=\s*(.*)$", line)
        if m and m.group(1).strip() in KEYS:
            v = re.sub(r"<ref.*?</ref>", "", m.group(2), flags=re.S)
            print("   ", m.group(1).strip(), "=", v.strip()[:160])
