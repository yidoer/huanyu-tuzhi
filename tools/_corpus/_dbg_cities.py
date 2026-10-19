import sys, pathlib
sys.path.insert(0, ".")
import importlib, build_province_city as B
importlib.reload(B)
for p in ["11","46","65","36","50"]:
    cs = B.cities_of(p)
    print(f"{p}: {len(cs)} cities -> {cs[:12]}{' ...' if len(cs)>12 else ''}")
