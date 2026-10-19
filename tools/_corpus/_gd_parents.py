from __future__ import annotations
import json, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
for ad in """440100 440200 440300 440400 440500 440600 440700 440800 440900 441200 441300
441400 441500 441600 441700 441800 441900 442000 445100 445200 445300 440000""".split():
    o = json.loads((PLACES/f"{ad}.json").read_text(encoding="utf-8"))
    print(f"\n{ad} {o['name']}")
    for k, v in (o.get("climate") or {}).items():
        print(f"   {k}: {v}")
