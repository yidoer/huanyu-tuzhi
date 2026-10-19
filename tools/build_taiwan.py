"""build_taiwan.py — 由 taiwan-atlas 的 TopoJSON 生成台湾 22 县市的边界与条目骨架。

DataV GeoAtlas 对 710000 返回 404，本站台湾的县市层因此一直缺失。本工具从
内政部「直轄市、縣（市）界線」（data.gov.tw 資料集 7442，1:10000）经
taiwan-atlas 重制的 TopoJSON 还原 GeoJSON，写入 geo/710000.json，并为 22 个
县市建立 data/places/ 骨架。

台湾地区现行区划只有两级：省（虚级化）之下直接是 22 个县市（6 直辖市、
3 市、13 县），没有地级市这一层。本站层级 world→country→province→city→county
中，这 22 个单位占 `city` 层——与香港 18 区、澳门 8 堂区同一处理。

adcode 无国标可依（GB/T 2260 不含台湾县市），按官方 5 位 COUNTYCODE 升序
自编 710001–710022，仅站内唯一，非官方编码。官方 COUNTYCODE 保留在要素
properties.countyCode 中。见 docs/数据规范.md。

用法（输入文件是下载来的外部数据，脚本在仓库内，路径作参数传入）：
    uv run --with zhconv python -I build_taiwan.py \
        --counties /path/to/counties-10t.json \
        --towns /path/to/towns-10t.json

    # 只重建边界，不碰已有条目
    uv run --with zhconv python -I build_taiwan.py --counties counties-10t.json --geo-only
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "geo"
PLACES = ROOT / "data" / "places"
PARENT = "710000"
ACCESSED = "2026-10-18"

SRC_BOUNDARY = {
    "title": "直轄市、縣（市）界線（TWD97 經緯度）— 政府資料開放平臺資料集 7442",
    "url": "https://data.gov.tw/dataset/7442",
    "publisher": "內政部（政府資料開放平臺）",
    "accessed": ACCESSED,
    "tier": "S0",
}
SRC_ATLAS = {
    "title": "taiwan-atlas — 內政部 shapefile 的 TopoJSON 重製（MIT）",
    "url": "https://github.com/dkaoster/taiwan-atlas",
    "publisher": "Daniel Kao",
    "accessed": ACCESSED,
    "tier": "S0",
}
SRC_TOWNS = {
    "title": "鄉鎮市區界線（TWD97 經緯度）— 政府資料開放平臺資料集 7441",
    "url": "https://data.gov.tw/dataset/7441",
    "publisher": "內政部（政府資料開放平臺）",
    "accessed": ACCESSED,
    "tier": "S0",
}


# ---------- TopoJSON ----------

def decode_arcs(topo: dict) -> list[list[list[float]]]:
    """把量化、增量编码的 arcs 还原成经纬度点列。

    TopoJSON 的 arcs 是 [Δx, Δy] 序列，逐点累加后再乘 scale、加 translate。
    共享端点在量化层完全相等，所以拼接时去掉重复点即可闭合环。
    """
    tr = topo.get("transform") or {}
    sx, sy = tr.get("scale", [1, 1])
    tx, ty = tr.get("translate", [0, 0])
    out = []
    for arc in topo["arcs"]:
        x = y = 0
        pts = []
        for dx, dy in arc:
            x += dx
            y += dy
            pts.append([x * sx + tx, y * sy + ty])
        out.append(pts)
    return out


def ring_points(arcs, indices) -> list[list[float]]:
    """按 arc 索引序列拼出一个环；负索引表示反向使用 ~i。"""
    pts: list[list[float]] = []
    for i in indices:
        seg = arcs[i] if i >= 0 else list(reversed(arcs[~i]))
        if pts and seg and pts[-1] == seg[0]:
            pts.extend(seg[1:])
        else:
            pts.extend(seg)
    if pts and pts[0] != pts[-1]:
        pts.append(pts[0][:])   # 量化误差可能留下未闭合环，补上首点
    return pts


def geometry(arcs, g) -> dict | None:
    if g["type"] == "Polygon":
        return {"type": "Polygon",
                "coordinates": [ring_points(arcs, r) for r in g["arcs"]]}
    if g["type"] == "MultiPolygon":
        return {"type": "MultiPolygon",
                "coordinates": [[ring_points(arcs, r) for r in poly]
                                for poly in g["arcs"]]}
    return None


# ---------- 几何量算 ----------

def ring_metrics(ring: list[list[float]]) -> tuple[float, float, float]:
    """平面环的有向面积与面积重心（经度跨度小，等距近似足够）。"""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a) < 1e-12:
        n = len(ring)
        return 0.0, sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
    a *= 0.5
    return abs(a), cx / (6 * a), cy / (6 * a)


def parts_of(geom: dict) -> list[list[list[list[float]]]]:
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    return geom["coordinates"]


def derive_center(geom: dict) -> tuple[list[float], list[float]]:
    """返回 (center, centroid)。

    center 取最大一块多边形的重心——它一定落在主要陆块上；跨海岛县
    （连江、澎湖）若用全域重心会落进海里。centroid 是各块按面积加权
    的重心，只作几何参考。二者都由边界推得，不代表政府驻地。
    """
    best = None
    total_a = 0.0
    gx = gy = 0.0
    for poly in parts_of(geom):
        area, cx, cy = ring_metrics(poly[0])
        total_a += area
        gx += cx * area
        gy += cy * area
        if best is None or area > best[0]:
            best = (area, cx, cy)
    if not best or total_a <= 0:
        raise ValueError("几何面积为 0，无法推出中心点")
    _, cx, cy = best
    return [round(cx, 6), round(cy, 6)], [round(gx / total_a, 6), round(gy / total_a, 6)]


# ---------- 名称与行政 ----------

TOWN_KIND = (("區", "区"), ("区", "区"), ("鄉", "乡"), ("乡", "乡"),
             ("鎮", "镇"), ("镇", "镇"), ("市", "市"))


def to_simplified(s: str) -> str:
    from zhconv import convert
    return convert(s, "zh-cn")


def kind_of(name: str) -> str:
    for suffix, kind in TOWN_KIND:
        if name.endswith(suffix):
            return kind
    return "其他"


# ---------- 主流程 ----------

def load_counties(path: Path) -> list[dict]:
    topo = json.loads(path.read_text(encoding="utf-8"))
    obj = topo["objects"]["counties"]
    arcs = decode_arcs(topo)
    rows = []
    for g in obj["geometries"]:
        p = g.get("properties") or {}
        geom = geometry(arcs, g)
        if not geom:
            continue
        center, centroid = derive_center(geom)
        rows.append({
            "countyCode": p["COUNTYCODE"],
            "countyId": p["COUNTYID"],
            "nameTrad": p["COUNTYNAME"],
            "name": to_simplified(p["COUNTYNAME"]),
            "nameEn": p.get("COUNTYENG", ""),
            "geometry": geom,
            "center": center,
            "centroid": centroid,
        })
    rows.sort(key=lambda r: r["countyCode"])
    return rows


def load_towns(path: Path) -> dict[str, list[dict]]:
    topo = json.loads(path.read_text(encoding="utf-8"))
    by_county: dict[str, list[dict]] = {}
    for g in topo["objects"]["towns"]["geometries"]:
        p = g.get("properties") or {}
        by_county.setdefault(p["COUNTYCODE"], []).append({
            "name": to_simplified(p["TOWNNAME"]),
            "nameTrad": p["TOWNNAME"],
            "kind": kind_of(p["TOWNNAME"]),
            "code": p["TOWNCODE"],
        })
    for v in by_county.values():
        v.sort(key=lambda t: t["code"])
    return by_county


def admin_text(towns: list[dict]) -> str:
    if not towns:
        return ""
    counts: dict[str, int] = {}
    for t in towns:
        counts[t["kind"]] = counts.get(t["kind"], 0) + 1
    order = ["区", "市", "镇", "乡", "其他"]
    names = "、".join(t["name"] for t in towns)
    if len(counts) == 1 and "区" in counts:
        return f"下辖 {len(towns)} 个区：{names}。"
    head = "、".join(f"{counts[k]} 个{k}" for k in order if k in counts)
    return f"下辖 {len(towns)} 个乡镇市区（{head}）：{names}。"


def write_geo(counties: list[dict], adcodes: dict[str, str]) -> Path:
    feats = []
    for i, r in enumerate(counties):
        feats.append({
            "type": "Feature",
            "properties": {
                "adcode": int(adcodes[r["countyCode"]]),
                "name": r["name"],
                "nameTrad": r["nameTrad"],
                "nameEn": r["nameEn"],
                "countyCode": r["countyCode"],
                "countyId": r["countyId"],
                "center": r["center"],
                "centroid": r["centroid"],
                "childrenNum": 0,
                "level": "district",
                "parent": {"adcode": int(PARENT)},
                "subFeatureIndex": i,
                "acroutes": [100000, int(PARENT)],
            },
            "geometry": r["geometry"],
        })
    out = GEO / f"{PARENT}.json"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                              ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  ✓ geo/{out.name}：{len(feats)} 个县市")
    return out


def write_entries(counties: list[dict], adcodes: dict[str, str],
                  towns: dict[str, list[dict]], force: bool) -> int:
    n = 0
    for r in counties:
        ad = adcodes[r["countyCode"]]
        f = PLACES / f"{ad}.json"
        if f.exists() and not force:
            print(f"  · {ad} {r['name']}（已存在）")
            continue
        tlist = towns.get(r["countyCode"], [])
        obj = {
            "adcode": ad,
            "name": r["name"],
            "alias": "",
            "level": "city",
            "parent": PARENT,
            "center": r["center"],
            "status": "待补充",
            "summary": "",
            "stats": {},
            "climate": {},
            "admin": admin_text(tlist),
            "history": "",
            "timeline": [],
            "layout": "",
            "customs": "",
            "sights": [],
            "people": [],
            "heritage": [],
            "foods": [],
            "districts": [],
            "images": [],
            "sources": [SRC_BOUNDARY, SRC_ATLAS] + ([SRC_TOWNS] if tlist else []),
            "updated": date.today().isoformat(),
        }
        PLACES.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        print(f"  ✓ {ad} {r['name']}")
        n += 1
    return n


def update_parent(counties: list[dict], adcodes: dict[str, str]) -> None:
    """把 22 个县市写进 710000 条目的 districts，并补一句分层说明。

    已有正文与来源一律不动，只在 admin 末尾追加，避免覆盖此前核对过的内容。
    """
    f = PLACES / f"{PARENT}.json"
    o = json.loads(f.read_text(encoding="utf-8"))
    o["districts"] = [{"adcode": adcodes[r["countyCode"]], "name": r["name"]}
                      for r in counties]
    line = (f"本站地图层按台湾地区现行 22 个县市划分（6 直辖市、3 市、13 县）；"
            f"adcode 710001–710022 为站内自编，非官方编码。")
    if "本站地图层" not in (o.get("admin") or ""):
        # 中文句末已有标点时不再加空格（「。 本站…」读起来是排版瑕疵）
        prev = (o.get("admin") or "").rstrip()
        o["admin"] = (prev + ("" if prev.endswith(("。", "；", "！", "？")) else " ")
                      + line).strip()
    srcs = o.setdefault("sources", [])
    if not any(s.get("url") == SRC_BOUNDARY["url"] for s in srcs):
        srcs.append(SRC_BOUNDARY)
    if not any(s.get("url") == SRC_ATLAS["url"] for s in srcs):
        srcs.append(SRC_ATLAS)
    o["updated"] = date.today().isoformat()
    f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  ✓ {PARENT} districts：{len(counties)} 项")


def main() -> int:
    ap = argparse.ArgumentParser(description="生成台湾 22 县市边界与条目")
    ap.add_argument("--counties", required=True, help="counties-10t.json 路径")
    ap.add_argument("--towns", help="towns-10t.json 路径（用于填 admin 的乡镇清单）")
    ap.add_argument("--geo-only", action="store_true", help="只写 geo，不建条目")
    ap.add_argument("--force", action="store_true", help="覆盖已有条目")
    ap.add_argument("--no-parent", action="store_true", help="不更新 710000 的 districts")
    a = ap.parse_args()

    counties = load_counties(Path(a.counties))
    print(f"读到 {len(counties)} 个县市")
    adcodes = {r["countyCode"]: f"71{i:04d}" for i, r in enumerate(counties, 1)}
    for r in counties:
        print(f"  {adcodes[r['countyCode']]}  {r['name']}  ({r['countyCode']})")

    write_geo(counties, adcodes)
    if a.geo_only:
        return 0

    towns = load_towns(Path(a.towns)) if a.towns else {}
    n = write_entries(counties, adcodes, towns, a.force)
    if not a.no_parent:
        update_parent(counties, adcodes)
    print(f"完成：新建 {n} 个条目")
    return 0


if __name__ == "__main__":
    sys.exit(main())
