"""fetch_geo.py — 从 DataV GeoAtlas 抓取行政区边界并缓存到 geo/。

用法：
    uv run python fetch_geo.py --adcode 410000
    uv run python fetch_geo.py --adcode 410000 410100 411500
    uv run python fetch_geo.py --henan          # 河南全省 + 18 市
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "geo"
BASE = "https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json"

# 河南 18 个地级市（含济源省直辖）
HENAN_CITIES = [
    "410100", "410200", "410300", "410400", "410500", "410600",
    "410700", "410800", "410900", "411000", "411100", "411200",
    "411300", "411400", "411500", "411600", "411700", "419001",
]
# 安徽 16 个地级市（无省直辖县级行政区；巢湖市 2011 年撤销，故无 341400）
ANHUI_CITIES = [
    "340100", "340200", "340300", "340400", "340500", "340600",
    "340700", "340800", "341000", "341100", "341200", "341300",
    "341500", "341600", "341700", "341800",
]
CHINA = "100000"
HENAN = "410000"
ANHUI = "340000"
SHANDONG = "370000"
SHANDONG_CITIES = [
    "370100", "370200", "370300", "370400", "370500", "370600",
    "370700", "370800", "370900", "371000", "371100", "371300",
    "371400", "371500", "371600", "371700",
]

# 全国 34 个省级行政区（23 省、5 自治区、4 直辖市、2 特别行政区）
PROVINCES = [
    "110000", "120000", "130000", "140000", "150000",          # 华北
    "210000", "220000", "230000",                                # 东北
    "310000", "320000", "330000", "340000", "350000", "360000",  # 华东
    "370000", "410000", "420000", "430000",                      # 华中华东
    "440000", "450000", "460000",                                # 华南
    "500000", "510000", "520000", "530000", "540000",            # 西南
    "610000", "620000", "630000", "640000", "650000",            # 西北
    "710000", "810000", "820000",                                # 台港澳
]


def fetch(adcode: str) -> bool:
    GEO.mkdir(parents=True, exist_ok=True)
    url = BASE.format(adcode=adcode)
    out = GEO / f"{adcode}.json"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "huanyu-tuzhi/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        # 校验是合法 JSON 且有 features
        obj = json.loads(data)
        n = len(obj.get("features", []))
        out.write_bytes(data)
        print(f"  ✓ {adcode}  ({n} 个下级)  {len(data)//1024}KB")
        return True
    except urllib.error.HTTPError as e:
        print(f"  ✗ {adcode}  HTTP {e.code}（区县通常无下级，属正常）")
    except Exception as e:
        print(f"  ✗ {adcode}  {e}")
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="抓取行政区边界到 geo/")
    ap.add_argument("--adcode", nargs="*", default=[], help="要抓取的 adcode")
    ap.add_argument("--henan", action="store_true", help="抓取河南全省及 18 市")
    ap.add_argument("--anhui", action="store_true", help="抓取安徽全省及 16 市")
    ap.add_argument("--shandong", action="store_true", help="抓取山东全省及 16 市")
    ap.add_argument("--provinces", action="store_true", help="抓取全国 34 个省级行政区边界")
    ap.add_argument("--china", action="store_true",
                    help="抓取中国 + 34 省 + 河南各市（全国下钻骨架）")
    args = ap.parse_args()

    targets = list(args.adcode)
    if args.henan:
        targets = [CHINA, HENAN] + HENAN_CITIES
    if args.anhui:
        targets = [CHINA, ANHUI] + ANHUI_CITIES
    if args.shandong:
        targets = [CHINA, SHANDONG] + SHANDONG_CITIES
    if args.provinces:
        targets = [CHINA] + PROVINCES
    if args.china:
        targets = [CHINA] + PROVINCES + HENAN_CITIES

    if not targets:
        ap.print_help()
        return 1

    print(f"抓取 {len(targets)} 个边界到 {GEO}")
    ok = sum(fetch(a) for a in targets)
    print(f"完成：{ok}/{len(targets)} 成功")
    return 0


if __name__ == "__main__":
    sys.exit(main())
