"""fetch_world.py — 抓取世界国家边界（world-atlas TopoJSON）到 geo/。

用法：
    uv run python fetch_world.py            # 110m 低精度（108KB，默认）
    uv run python fetch_world.py --50m      # 50m 高精度（756KB）
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "geo"
URLS = {
    "110m": "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-110m.json",
    "50m": "https://cdn.jsdelivr.net/npm/world-atlas@2/countries-50m.json",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="抓取世界边界")
    ap.add_argument("--50m", action="store_true", help="使用 50m 高精度版")
    args = ap.parse_args()

    res = "50m" if args.50m else "110m"
    url = URLS[res]
    GEO.mkdir(parents=True, exist_ok=True)
    out = GEO / "world-110m.json"   # 站点固定读取此名

    req = urllib.request.Request(url, headers={"User-Agent": "huanyu-tuzhi/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    obj = json.loads(data)
    n = len(obj.get("objects", {}).get("countries", {}).get("geometries", []))
    out.write_bytes(data)
    print(f"✓ 世界边界（{res}，{n} 个国家/地区）→ {out}  {len(data)//1024}KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
