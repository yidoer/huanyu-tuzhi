"""build_europe.py — 欧洲各国二级政区（一级：州/大区/省 → 二级：市/县）的边界与条目生成。

数据源
------
边界：**geoBoundaries gbOpen**（William & Mary 的开放边界库，逐国采用各国官方测绘/统计
部门的原始数据，许可随国别不同但都是自由许可，见每国 meta 的 boundaryLicense）。
用它的理由是覆盖面：欧洲 45 国全有，且每国给出「本国实际行政层级」而不是统计区
（NUTS 之类）。代价是层级编号在各国之间**语义不一致**——德国 ADM2 是 38 个
Regierungsbezirke（只在 4 个州存在），Kreis 在 ADM3；意大利 ADM1 是 5 个统计大区，
大区在 ADM2、省在 ADM3。所以每国必须显式指定「哪一级当省、哪一级当市」，这份
映射就是下面的 TABLE，逐国写清理由。

中文名：Wikidata / 本地语维基的跨语言链接（批量 wbgetentities，一次 50 个标题）。
**只有本地语维基存在同名条目时才采用其中文名**；取不到就保留官方原名。这条纪律
来自本仓库的「绝不编造」：给一个德国 Kreis 硬翻一个中文名，等于凭空造一个地名。

adcode 方案（站内自编码，非任何官方编码）
------------------------------------------
  国家   ISO 3166-1 数字码，3 位，如 `276` 德国（与世界图、既有条目一致）
  一级   ISO 3166-2 码，如 `DE-BY` 巴伐利亚（geoBoundaries 的 shapeISO 直接给）
  二级   `{一级码}-{3 位序号}`，如 `DE-BY-014`
序号按官方原名排序后编号，并写入 `tools/_europe_manifest.json`；重建时**先读清单**
按原名复用既有 adcode，因此后续增删单位不会让已发布的链接漂移。

用法
----
    uv run python build_europe.py --fetch            # 只下载边界到 tools/_gb_cache/
    uv run python build_europe.py --names            # 只解析中文名（写缓存）
    uv run python build_europe.py --build            # 生成 geo/ 与 data/places/
    uv run python build_europe.py --build --only DEU,FRA
    uv run python build_europe.py --report           # 打印各国层级映射与单位数
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO = ROOT / "geo"
PLACES = ROOT / "data" / "places"
CACHE = ROOT / "tools" / "_gb_cache"
MANIFEST = ROOT / "tools" / "_europe_manifest.json"

PROXY = "http://127.0.0.1:7897"
UA = ("HuanyuTuzhiGazetteer/1.0 (https://huanyu-tuzhi-4z4.pages.dev; "
      "gazetteer data pipeline; contact: repository issues) python-urllib")

# ---------------------------------------------------------------------------
# 国别映射表
#
# 字段：
#   iso3    ISO 3166-1 alpha-3，geoBoundaries 的目录名
#   adcode  ISO 3166-1 数字码（与本站国家条目的 adcode 一致）
#   zh      简体中文国名
#   alpha2  ISO 3166-2 前缀
#   lang    本地语维基的语言代码，用于批量取中文名
#   prov    作为「一级政区」的 ADM 级号；None 表示该国不建一级层
#   city    作为「二级政区（市/县）」的 ADM 级号；None 表示不建二级层
#   note    为什么这样取（写进代码是为了让下一个人不必重猜）
# ---------------------------------------------------------------------------
TABLE = [
    # —— 一级与二级都齐的国家 ——
    dict(iso3="AUT", adcode="040", zh="奥地利", alpha2="AT", lang="de",
         prov=1, city=2, note="ADM1=9 州，ADM2=94 县（Bezirk）"),
    dict(iso3="BEL", adcode="056", zh="比利时", alpha2="BE", lang="nl",
         prov=1, city=2, note="ADM1=3 大区，ADM2=11 省；arrondissement 属统计层，不取"),
    dict(iso3="BGR", adcode="100", zh="保加利亚", alpha2="BG", lang="en",
         prov=1, city=2, note="ADM1=28 州，ADM2=265 市镇（община）"),
    dict(iso3="BLR", adcode="112", zh="白俄罗斯", alpha2="BY", lang="en",
         prov=1, city=2, note="ADM1=7（6 州 + 明斯克市），ADM2=118 区（раён）"),
    dict(iso3="CHE", adcode="756", zh="瑞士", alpha2="CH", lang="de",
         prov=1, city=2, note="ADM1=26 州，ADM2=169 区（Bezirk）；市镇 2286 个过细，不取"),
    dict(iso3="CZE", adcode="203", zh="捷克", alpha2="CZ", lang="cs",
         prov=1, city=2, note="ADM1=14 州，ADM2=77 县（okres）"),
    dict(iso3="DEU", adcode="276", zh="德国", alpha2="DE", lang="de",
         prov=1, city=3,
         note="ADM1=16 联邦州；ADM2 是 38 个 Regierungsbezirk（仅 4 州有），"
              "县级在 ADM3=428 个 Kreis/kreisfreie Stadt"),
    dict(iso3="DNK", adcode="208", zh="丹麦", alpha2="DK", lang="da",
         prov=1, city=2, note="ADM1=5 大区，ADM2=98 市（kommune）"),
    dict(iso3="ESP", adcode="724", zh="西班牙", alpha2="ES", lang="es",
         prov=1, city=2, note="ADM1=19（17 自治区 + 2 自治市），ADM2=52 省"),
    dict(iso3="FIN", adcode="246", zh="芬兰", alpha2="FI", lang="fi",
         prov=1, city=3,
         note="ADM1=19 区（maakunta）；ADM2 是 70 个统计小区，市镇在 ADM3=313"),
    dict(iso3="FRA", adcode="250", zh="法国", alpha2="FR", lang="fr",
         prov=1, city=2,
         note="ADM1=13 个本土大区（数据源不含海外大区），ADM2=96 个省；"
              "arrondissement 与 canton 不是行政实体，不取"),
    dict(iso3="GBR", adcode="826", zh="英国", alpha2="GB", lang="en",
         prov=1, city=2, note="ADM1=4 构成国，ADM2=216 郡/单一政区"),
    dict(iso3="HRV", adcode="191", zh="克罗地亚", alpha2="HR", lang="en",
         prov=1, city=2, note="ADM1=21 县，ADM2=560 市/镇"),
    dict(iso3="HUN", adcode="348", zh="匈牙利", alpha2="HU", lang="hu",
         prov=1, city=2, note="ADM1=20（19 州 + 布达佩斯），ADM2=198 区（járás）"),
    dict(iso3="IRL", adcode="372", zh="爱尔兰", alpha2="IE", lang="en",
         prov=1, city=2, note="ADM1=26 郡，ADM2=106 市政区/市议会"),
    dict(iso3="ISL", adcode="352", zh="冰岛", alpha2="IS", lang="is",
         prov=1, city=2, note="ADM1=8 地区，ADM2=74 市镇"),
    dict(iso3="ITA", adcode="380", zh="意大利", alpha2="IT", lang="it",
         prov=2, city=3,
         note="ADM1=5 个统计大区（非行政实体），大区在 ADM2=20，省在 ADM3=107"),
    dict(iso3="LUX", adcode="442", zh="卢森堡", alpha2="LU", lang="lb",
         prov=1, city=2, note="ADM1=12 州（canton），ADM2=102 市镇（commune）"),
    dict(iso3="NLD", adcode="528", zh="荷兰", alpha2="NL", lang="nl",
         prov=1, city=2, note="ADM1=12 省，ADM2=344 市镇"),
    dict(iso3="NOR", adcode="578", zh="挪威", alpha2="NO", lang="no",
         prov=1, city=2, note="ADM1=11 郡（fylke），ADM2=363 市镇（kommune）"),
    dict(iso3="POL", adcode="616", zh="波兰", alpha2="PL", lang="en",
         prov=1, city=2, note="ADM1=16 省，ADM2=380 县（powiat）；乡（gmina）过细，不取"),
    dict(iso3="PRT", adcode="620", zh="葡萄牙", alpha2="PT", lang="en",
         prov=1, city=2, note="ADM1=20（18 区 + 2 自治区），ADM2=311 市镇（concelho）"),
    dict(iso3="SVK", adcode="703", zh="斯洛伐克", alpha2="SK", lang="en",
         prov=1, city=2, note="ADM1=8 州，ADM2=79 县（okres）"),
    dict(iso3="SWE", adcode="752", zh="瑞典", alpha2="SE", lang="sv",
         prov=1, city=2, note="ADM1=21 省（län），ADM2=290 市镇（kommun）"),
    dict(iso3="GRC", adcode="300", zh="希腊", alpha2="GR", lang="en",
         prov=2, city=3,
         note="ADM1=8 个权力下放区（非行政实体），大区在 ADM2=14，市镇在 ADM3=326"),

    # —— 只有一级层的国家（二级不存在、已撤销或数据不可信）——
    dict(iso3="ALB", adcode="008", zh="阿尔巴尼亚", alpha2="AL", lang="sq",
         prov=1, city=None,
         note="ADM1=12 州；ADM2 是 2000 年已撤销的 37 个区（rreth），不取"),
    dict(iso3="AND", adcode="020", zh="安道尔", alpha2="AD", lang="ca",
         prov=1, city=None, note="ADM1=7 堂区（parròquia），无下级"),
    dict(iso3="BIH", adcode="070", zh="波斯尼亚和黑塞哥维那", alpha2="BA", lang="bs",
         prov=1, city=None,
         note="ADM1=3（2 实体 + 布尔奇科区）；ADM2 把实体与州混在同一级，不取"),
    dict(iso3="CYP", adcode="196", zh="塞浦路斯", alpha2="CY", lang="el",
         prov=1, city=None, note="ADM1=6 区；ADM2 是 2009 年的 612 个村社，过细且过期"),
    dict(iso3="EST", adcode="233", zh="爱沙尼亚", alpha2="EE", lang="et",
         prov=1, city=None,
         note="ADM1=15 县（maakond）；ADM2 是 2017 年行政改革前的 215 个市镇，不取"),
    dict(iso3="LTU", adcode="440", zh="立陶宛", alpha2="LT", lang="en",
         prov=1, city=None,
         note="ADM1=10 县；数据源缺 60 个市镇这一级（ADM3 是 544 个长老区）"),
    dict(iso3="LVA", adcode="428", zh="拉脱维亚", alpha2="LV", lang="lv",
         prov=1, city=None,
         note="2021 年改革后一级即 43 个市镇，数据源 ADM1=43 与之吻合"),
    dict(iso3="MCO", adcode="492", zh="摩纳哥", alpha2="MC", lang="fr",
         prov=2, city=None, note="ADM1 只有全国 1 个要素，ADM2=9 个城区（quartier）"),
    dict(iso3="MDA", adcode="498", zh="摩尔多瓦", alpha2="MD", lang="en",
         prov=1, city=None, note="ADM1=37 区；数据源无下级"),
    dict(iso3="MKD", adcode="807", zh="北马其顿", alpha2="MK", lang="en",
         prov=2, city=None,
         note="ADM1=8 个统计区（非行政实体），一级行政实体是 ADM2=84 个市镇"),
    dict(iso3="MLT", adcode="470", zh="马耳他", alpha2="MT", lang="mt",
         prov=1, city=None, note="ADM1=68 个地方议会，无下级"),
    dict(iso3="MNE", adcode="499", zh="黑山", alpha2="ME", lang="en",
         prov=1, city=None, note="ADM1=23 个市镇，无下级"),
    dict(iso3="ROU", adcode="642", zh="罗马尼亚", alpha2="RO", lang="en",
         prov=1, city=None, note="ADM1=42 县；ADM2 是 3235 个市镇，超出本站规模预算"),
    dict(iso3="RUS", adcode="643", zh="俄罗斯", alpha2="RU", lang="en",
         prov=1, city=None,
         note="ADM1=83 个联邦主体（数据源 2017 年版）；ADM2 是 2328 个区，超出规模预算"),
    dict(iso3="SMR", adcode="674", zh="圣马力诺", alpha2="SM", lang="it",
         prov=1, city=None, note="ADM1=9 个城堡（castello），无下级"),
    dict(iso3="SRB", adcode="688", zh="塞尔维亚", alpha2="RS", lang="en",
         prov=1, city=2,
         note="ADM1=25 个区（数据源 2017 年版，不含科索沃诸区），ADM2=145 个市镇"),
    dict(iso3="SVN", adcode="705", zh="斯洛文尼亚", alpha2="SI", lang="sl",
         prov=2, city=None,
         note="ADM1=2 个统计大区（非行政实体），一级行政实体是 ADM2=213 个市镇"),
    dict(iso3="UKR", adcode="804", zh="乌克兰", alpha2="UA", lang="en",
         prov=1, city=None,
         note="ADM1=27（24 州 + 克里米亚 + 2 直辖市）；ADM2 是 2006 年区划（495 区），"
              "2020 年已并为 136 个，数据过期故不取"),
    dict(iso3="LIE", adcode="438", zh="列支敦士登", alpha2="LI", lang="de",
         prov=1, city=None, note="ADM1=11 个市镇，无下级"),
]

# 站内暂无国家条目的欧洲国家，由本管线一并生成骨架（内容层由后续补齐）。
NEW_COUNTRY_SKELETON = {
    # adcode: (zh, center) —— center 取该国一级政区几何的加权重心
}

# ---------------------------------------------------------------------------
# 抓取
# ---------------------------------------------------------------------------


def _opener():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))


def http_get(url: str, timeout: int = 120, accept: str = "application/json") -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": accept,
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    last = None
    for attempt in range(4):
        try:
            with _opener().open(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(2 + 3 * attempt)
                continue
            raise
        except Exception as e:      # 超时/连接重置
            last = e
            time.sleep(2 + 3 * attempt)
    raise last  # type: ignore[misc]


def gb_meta(iso3: str, level: int) -> dict:
    """geoBoundaries 的边界元数据（含下载地址、许可、年份、单位数）。"""
    f = CACHE / f"{iso3}-ADM{level}.meta.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    url = f"https://www.geoboundaries.org/api/current/gbOpen/{iso3}/ADM{level}/"
    meta = json.loads(http_get(url))
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def gb_geojson(iso3: str, level: int) -> dict:
    """边界 GeoJSON（缓存到 tools/_gb_cache/，不入库）。"""
    f = CACHE / f"{iso3}-ADM{level}.geojson"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    meta = gb_meta(iso3, level)
    raw = http_get(meta["gjDownloadURL"], timeout=300)
    gj = json.loads(raw)
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_bytes(raw)
    return gj


# ---------------------------------------------------------------------------
# 几何：面积、重心、点在多边形内、抽稀
# ---------------------------------------------------------------------------


def ring_area(ring: list) -> float:
    """平面近似面积（平方度）。只用于排序与「最大环」判断，不是地理面积。"""
    s = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def rings_of(geom: dict) -> list[list]:
    """把 Polygon / MultiPolygon 统一成「环的列表」，外环在前。"""
    if not geom:
        return []
    t, c = geom.get("type"), geom.get("coordinates")
    if t == "Polygon":
        return list(c or [])
    if t == "MultiPolygon":
        out = []
        for poly in c or []:
            out.extend(poly)
        return out
    return []


def polygons_of(geom: dict) -> list[list[list]]:
    t, c = geom.get("type"), geom.get("coordinates")
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return list(c or [])
    return []


def bbox(geom: dict) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for ring in rings_of(geom):
        for p in ring:
            xs.append(p[0])
            ys.append(p[1])
    if not xs:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_ring(x: float, y: float, ring: list) -> bool:
    """射线法。ring 首尾相同，按开区间处理。"""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y):
            xint = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < xint:
                inside = not inside
        j = i
    return inside


def point_in_geom(x: float, y: float, geom: dict) -> bool:
    for poly in polygons_of(geom):
        if not poly:
            continue
        if point_in_ring(x, y, poly[0]):
            if any(point_in_ring(x, y, hole) for hole in poly[1:]):
                continue
            return True
    return False


def rep_point(geom: dict) -> tuple[float, float]:
    """代表点：面积加权重心；落在图形外时退回「最大环的顶点中离重心最近者」。"""
    polys = polygons_of(geom)
    if not polys:
        return (0.0, 0.0)
    ax = ay = at = 0.0
    for poly in polys:
        ring = poly[0]
        a = ring_area(ring)
        if a == 0:
            continue
        cx = cy = 0.0
        for i in range(len(ring) - 1):
            x1, y1 = ring[i][0], ring[i][1]
            x2, y2 = ring[i + 1][0], ring[i + 1][1]
            cross = x1 * y2 - x2 * y1
            cx += (x1 + x2) * cross
            cy += (y1 + y2) * cross
        cx /= 6 * a if a else 1
        cy /= 6 * a if a else 1
        ax += cx * a
        ay += cy * a
        at += a
    if at:
        gx, gy = ax / at, ay / at
        if point_in_geom(gx, gy, geom):
            return (gx, gy)
    else:
        gx = gy = 0.0
    # 退回：最大环上离重心最近的顶点（顶点必在边界上，可作为归属判定的锚点）
    biggest = max(rings_of(geom), key=ring_area, default=[])
    if not biggest:
        return (0.0, 0.0)
    best = min(biggest, key=lambda p: (p[0] - gx) ** 2 + (p[1] - gy) ** 2)
    return (best[0], best[1])


def dp_simplify(ring: list, tol: float) -> list:
    """Douglas-Peucker（迭代实现，避免深递归）。保留首尾点。"""
    if len(ring) <= 4:
        return ring
    keep = [False] * len(ring)
    keep[0] = keep[-1] = True
    stack = [(0, len(ring) - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        x0, y0 = ring[i0][0], ring[i0][1]
        x1, y1 = ring[i1][0], ring[i1][1]
        dx, dy = x1 - x0, y1 - y0
        norm = math.hypot(dx, dy)
        best_i, best_d = -1, -1.0
        for i in range(i0 + 1, i1):
            px, py = ring[i][0], ring[i][1]
            if norm == 0:
                d = math.hypot(px - x0, py - y0)
            else:
                d = abs(dy * px - dx * py + x1 * y0 - y1 * x0) / norm
            if d > best_d:
                best_i, best_d = i, d
        if best_d > tol:
            keep[best_i] = True
            stack.append((i0, best_i))
            stack.append((best_i, i1))
    return [p for p, k in zip(ring, keep) if k]


def auto_tol(geom: dict, base: float) -> float:
    """按图形自身大小缩放抽稀容差。

    固定容差对大面积政区合适，对小政区是灾难：摩纳哥的 9 个城区、汉堡的城区、
    下萨克森的 8 个小县，包围盒对角线只有 0.02–0.05 度，0.006 度的容差（约 660 米）
    会把整个多边形压成不到 4 个点，`simplify_geom` 返回 None，要素就不写进
    `geo/`——条目还在、下辖清单里也列着，但地图上画不出来、点不进去。
    实测就是这样：geo/492.json 只剩 1 个要素，而条目有 9 个。

    取「对角线 2%」与基准容差的较小值，并留 0.0002 度（约 22 米）的下限，
    保证小岛与微型国家不会被抹掉。
    """
    x0, y0, x1, y1 = bbox(geom)
    diag = math.hypot(x1 - x0, y1 - y0)
    return max(min(base, diag * 0.02), 0.0002)


def simplify_geom(geom: dict, tol: float, min_ring_pts: int = 4) -> dict | None:
    """抽稀 + 坐标降到 4 位小数（约 11 米）。返回 None 表示抽稀后图形不可用。"""
    polys = polygons_of(geom)
    out = []
    for poly in polys:
        new_poly = []
        for idx, ring in enumerate(poly):
            if len(ring) < 4:
                continue
            r = dp_simplify(ring, tol)
            r = [[round(p[0], 4), round(p[1], 4)] for p in r]
            # 去掉抽稀后可能出现的连续重复点
            dedup = [r[0]]
            for p in r[1:]:
                if p != dedup[-1]:
                    dedup.append(p)
            if len(dedup) < min_ring_pts:
                continue
            if dedup[0] != dedup[-1]:
                dedup.append(dedup[0])
            new_poly.append(dedup)
        if not new_poly:
            continue
        out.append(new_poly)
    if not out:
        return None
    if geom.get("type") == "Polygon":
        return {"type": "Polygon", "coordinates": out[0]}
    return {"type": "MultiPolygon", "coordinates": out}


# ---------------------------------------------------------------------------
# 中文名：批量取本地语维基条目的中文跨语言链接
# ---------------------------------------------------------------------------

WD_API = "https://www.wikidata.org/w/api.php"


def wd_entities_by_titles(titles: list[str], lang: str) -> dict:
    """{标题: {qid, zh, zhwiki}}。一次最多 50 个标题。"""
    if not titles:
        return {}
    # 注意两点，都是实测踩出来的：
    #  * 不能带 normalize=1。它与「多个 titles」互斥，整个请求会返回
    #    params-illegal（"Normalize is only allowed if exactly one site and one
    #    page have been given"），而错误体里没有 entities，于是整批 50 个标题
    #    全部静默落空——第一次跑德国时 444 个单位只解出 1 个中文名就是这个原因。
    #  * 必须带 sitefilter，否则每个实体都把 200 多个跨语言链接全带回来，
    #    50 个标题一次能有几十 MB。
    params = {
        "action": "wbgetentities", "format": "json", "sites": f"{lang}wiki",
        "titles": "|".join(titles[:50]), "props": "labels|sitelinks",
        "languages": "zh|zh-cn|zh-hans|zh-hant|zh-tw",
        "sitefilter": f"{lang}wiki|zhwiki",
    }
    url = WD_API + "?" + urllib.parse.urlencode(params)
    data = None
    for attempt in range(3):
        try:
            data = json.loads(http_get(url))
        except Exception:
            time.sleep(1 + 2 * attempt)
            continue
        if "error" in data:
            # 参数错误重试也没用，直接抛出，免得把整批「查不到」写进缓存
            raise RuntimeError(f"wikidata API error: {data['error'].get('info')}")
        break
    if data is None:
        raise RuntimeError("wikidata API 连续失败")
    out: dict[str, dict] = {}
    ents = data.get("entities") or {}
    for qid, ent in ents.items():
        if qid.startswith("-") or ent.get("missing") is not None:
            continue
        labels = ent.get("labels") or {}
        zh = None
        for key in ("zh-cn", "zh-hans", "zh", "zh-hant", "zh-tw"):
            if key in labels:
                zh = labels[key].get("value")
                break
        site = (ent.get("sitelinks") or {}).get(f"{lang}wiki") or {}
        title = site.get("title")
        if not title:
            continue
        out[title] = {
            "qid": qid,
            "zh": zh,
            "zhwiki": ((ent.get("sitelinks") or {}).get("zhwiki") or {}).get("title"),
        }
    return out


def name_cache_file(iso3: str) -> Path:
    return CACHE / f"{iso3}-names.json"


def resolve_names(iso3: str, lang: str, wanted: list[tuple[str, list[str]]]) -> dict:
    """wanted = [(source_name, [候选标题...])]。返回 {source_name: {zh, qid, title}}。

    缓存按国家存盘，重跑不会重复打网。命中缓存的国家整份跳过。
    """
    cache_f = name_cache_file(iso3)
    cache = {}
    if cache_f.exists():
        try:
            cache = json.loads(cache_f.read_text(encoding="utf-8"))
        except Exception:
            cache = {}
    todo = [(s, c) for s, c in wanted if s not in cache]
    if not todo:
        return cache

    # 按候选标题优先级分轮：第 0 轮把每个单位的第一候选一起查，命中即止。
    max_rounds = max(len(c) for _, c in todo)
    for rnd in range(max_rounds):
        pending = [(s, c[rnd]) for s, c in todo if len(c) > rnd and s not in cache]
        if not pending:
            continue
        title_to_src: dict[str, list[str]] = {}
        for src, title in pending:
            title_to_src.setdefault(title, []).append(src)
        titles = list(title_to_src.keys())
        for i in range(0, len(titles), 50):
            chunk = titles[i:i + 50]
            got = wd_entities_by_titles(chunk, lang)
            for title, info in got.items():
                for src in title_to_src.get(title, []):
                    cache[src] = {"zh": info.get("zh"), "qid": info.get("qid"),
                                  "title": title, "zhwiki": info.get("zhwiki")}
            time.sleep(0.15)
    # 未命中的记成空，避免下次重查
    for src, _ in todo:
        cache.setdefault(src, {"zh": None, "qid": None, "title": None, "zhwiki": None})
    cache_f.parent.mkdir(parents=True, exist_ok=True)
    cache_f.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return cache


# 逐国的「本地语维基标题」构造规则：数据源的名字往往带类型后缀或缺少类型词。
# 每条规则都是实测出来的：不加规则的裸名查询会**静默错配**到同名的城镇、河流或
# 历史上的同名县，而错配看起来和正确结果一模一样（都是中文名），所以宁可写成表。
TITLE_RULES: dict[tuple[str, int], list[str]] = {
    # 法国省：fr.wikipedia 的条目叫 "Dordogne (département)"，裸名 "Dordogne" 是河。
    ("FRA", 2): ["{base} (département)", "{name}", "{base}"],
    ("FRA", 1): ["{name}", "{base} (région)", "{base}"],
    # 西班牙省：es.wikipedia 的省条目叫 "Provincia de Ávila"，裸名是省会城市。
    ("ESP", 2): ["Provincia de {base}", "Provincia de {name}", "{name}", "{base}"],
    # 匈牙利：州是 "Veszprém vármegye"（裸名是城市；"Vas" 裸名甚至落到「铁」上），
    # 区是 "Békési járás"。
    ("HUN", 1): ["{base} vármegye", "{name}", "{base}"],
    ("HUN", 2): ["{base} járás", "{base}i járás", "{name}", "{base}"],
    # 瑞典：省 "Stockholms län"、市 "Stockholms kommun"。
    ("SWE", 1): ["{base} län", "{name}", "{base}"],
    ("SWE", 2): ["{base} kommun", "{name}", "{base}"],
    # 挪威：郡与市镇同名者多（Oslo 郡 == Oslo 市），先查 "X kommune" 再退回。
    ("NOR", 1): ["{base} fylke", "{name}", "{base}"],
    ("NOR", 2): ["{base} kommune", "{name}", "{base}"],
    # 荷兰：省 "Groningen (provincie)"，市镇裸名基本唯一。
    ("NLD", 1): ["{base} (provincie)", "{name}", "{base}"],
    ("NLD", 2): ["{name}", "{base}"],
    # 丹麦：市镇 dawiki 叫 "X Kommune"。
    ("DNK", 2): ["{base} Kommune", "{name}", "{base}"],
    # 葡萄牙：区是 "Distrito de Lisboa"，市镇裸名基本唯一。
    ("PRT", 1): ["Distrito de {base}", "{name}", "{base}"],
    ("PRT", 2): ["{name}", "{base}"],
    # 爱尔兰：郡是 "County Clare"。
    ("IRL", 1): ["County {base}", "{name}", "{base}"],
    # 奥地利：州的裸名唯一，县是 "Bezirk X"。
    ("AUT", 2): ["Bezirk {base}", "{name}", "{base}"],
    # 比利时：省 nlwiki 叫 "Antwerpen (provincie)"。
    ("BEL", 2): ["{base} (provincie)", "{name}", "{base}"],
    # 卢森堡：州是 "Kanton X"、市镇是 "Gemeng X"（lbwiki 用 "Gemeng"）。
    ("LUX", 1): ["Kanton {base}", "{name}", "{base}"],
    # 丹麦大区：dawiki 的条目叫 "Region Nordjylland"。
    ("DNK", 1): ["Region {base}", "{name}", "{base}"],
    # 法国大区：Occitanie 在 frwiki 叫 "Occitanie (région administrative)"。
    ("FRA", 1): ["{name}", "{base} (région administrative)", "{base} (région)", "{base}"],
    ("LUX", 2): ["Gemeng {base}", "{name}", "{base}"],
    # 冰岛：市镇条目名带 -bær/-borg/-hreppur 后缀，裸名多不命中，故不设规则。
    # 意大利省：本地语维基条目叫 "Provincia di Torino"。
    ("ITA", 3): ["Provincia di {base}", "{name}", "{base}", "Città metropolitana di {base}"],
    # 希腊大区：本地语维基条目叫 "Περιφέρεια Αττικής"。
    ("GRC", 2): ["Περιφέρεια {base}", "{name}", "{base}"],
    # 捷克/斯洛伐克 okres：本地语维基用 "Okres X"。
    ("CZE", 2): ["Okres {base}", "{name}", "{base}"],
    ("SVK", 2): ["Okres {base}", "{name}", "{base}"],
    # 波兰 powiat：本地语维基用 "Powiat X"。
    ("POL", 2): ["Powiat {base}", "{name}", "{base}"],
    # 芬兰市镇：本地语维基就是市镇名，无需变换（默认规则已覆盖）。
    # —— 以下国家的数据源用**英语他称**，条目名与 en.wikipedia 一致，故 lang 改成 en ——
    # 裸名不行的地方按英文维基的实际标题补类型词。
    ("POL", 1): ["{name}", "{base} Voivodeship"],
    ("BGR", 1): ["{base} Province", "{name}"],
    ("HRV", 1): ["{base} County", "{name}"],
    ("SVK", 1): ["{base} Region", "{name}"],
    ("PRT", 1): ["{base} District", "{base} (district)", "{name}"],
    ("LTU", 1): ["{base} County", "{name}"],
    ("MDA", 1): ["{base} District", "{name}"],
    ("BLR", 1): ["{base} Region", "{base} Voblast", "{name}"],
    ("ROU", 1): ["{base} County", "{name}"],
    ("MKD", 1): ["{base} Municipality", "{name}"],
    ("RUS", 1): ["{name}"],
    ("UKR", 1): ["{name}"],
    ("SRB", 1): ["{name}"],
    ("MNE", 1): ["{base} Municipality", "{name}"],
}

# 德国 Kreis 这一层的标题有三种写法，且**必须按类型分开排优先级**，否则会张冠李戴：
#   * 农村县在 de.wikipedia 上叫 "Landkreis X"，巴伐利亚、北威等州叫 "Kreis X"；
#   * 非县辖市（数据源写作 "Dortmund, Kreisfreie Stadt"）没有县条目，若先查
#     "Landkreis Dortmund" 会命中一个**历史上的县**（Q1258777，中文名"多特蒙德县"），
#     把一个市标成县——实测就是这么错的；
#   * 同名城镇条目几乎都存在（Böblingen 既是县也是镇），裸名必须排在最后。
DEU_CITY_MARKERS = ("stadtkreis", "kreisfreie stadt", "kreisfreie")

# 数据源的名字里常自带类型词（卢森堡的一级就叫 "Canton Echternach"）。拼标题前必须
# 先剥掉，否则会拼出 "Kanton Canton Echternach" 这种必然查不到的标题。
LEADING_TYPE_WORDS = (
    "Canton ", "County ", "District ", "Province ", "Municipality ", "Region ",
    "Opština ", "Općina ", "Bezirk ", "Kommun ", "Kreis ", "Landkreis ",
    "Powiat ", "Okres ", "Provincia di ", "Provincia de ", "Provincie ",
    "Grad ", "Stadt ", "Ciudad Autónoma de ", "Ciudad de ", "Region ",
    "Comunidad Foral de ", "Comunidad de ", "Principado de ", "Comunitat ", "Illes ",
    "of ",
)



def fix_mojibake(s: str) -> str:
    """修 geoBoundaries 里少量名称的乱码。

    葡萄牙的区名在源数据里被写成了「UTF-8 字节当成 Latin-1 解码」的样子
    （"BRAGANÃA" 其实是 "BRAGANÇA"），不修的话既拼不出可查的标题，界面上也是乱码。
    判定条件收紧到「含 Ã/Â 且能被 latin-1 编码」才尝试，避免误伤正常西里尔/希腊字母。
    """
    if not s or ("Ã" not in s and "Â" not in s):
        return s
    try:
        fixed = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    return fixed if fixed != s else s


def bare_name(name: str) -> str:
    """官方原名 → 裸名：去掉 "X, 类型词" 的后缀与开头的类型词。"""
    name = fix_mojibake(name)
    base = name.split(",")[0].strip()
    base = base.split("/")[0].strip()
    changed = True
    while changed:
        changed = False
        for pre in LEADING_TYPE_WORDS:
            if base.startswith(pre) and len(base) > len(pre):
                base = base[len(pre):].strip()
                changed = True
    for suf in (" vald", " linn", " maakond", " küla", " Stadtkreis", " Landkreis",
                " City", " Municipality", " District"):
        if base.endswith(suf):
            base = base[: -len(suf)].strip()
    # "Region of Banská Bystrica" 剥掉 "Region " 后还剩 "of …"，必须一并去掉，
    # 否则拼出 "of Banská Bystrica Region" 这种必然查不到的标题。
    if base.startswith("of ") and len(base) > 3:
        base = base[3:].strip()
    # 葡萄牙的数据源是全大写（"AVEIRO"），而维基标题是 "Aveiro District"，
    # 大小写敏感地拼标题就全军覆没（实测 20 个区 0 命中）。
    if len(base) > 3 and base.isupper():
        base = base.title()
    return base


def deu_kreis_titles(name: str) -> list[str]:
    base = bare_name(name)
    if any(m in name.lower() for m in DEU_CITY_MARKERS):
        return [base, name]
    return [f"Landkreis {base}", f"Kreis {base}", f"Stadt {base}", name, base]


def title_candidates(iso3: str, level: int, name: str) -> list[str]:
    if iso3 == "DEU" and level == 3:
        return dedup_titles(deu_kreis_titles(name))
    base = bare_name(name)
    rules = TITLE_RULES.get((iso3, level))
    cands = [r.format(name=name, base=base) for r in rules] if rules else []
    for c in (name, base):
        if c and c not in cands:
            cands.append(c)
    return dedup_titles(cands)


def dedup_titles(cands: list[str]) -> list[str]:
    seen, out = set(), []
    for c in cands:
        if c and c not in seen:
            seen.add(c)
            out.append(c)
    return out


# ---------------------------------------------------------------------------
# 归属：把二级要素分配到一级
# ---------------------------------------------------------------------------


def merge_same_name(rows: list[dict]) -> list[dict]:
    """把同名的多个要素并成一个（多边形合并为 MultiPolygon）。

    数据源里同一个政区被拆成多块的情况不少见：德国 ADM3 的不来梅、不来梅哈芬各有
    两块多边形（主城区 + 飞地），挪威、葡萄牙、保加利亚、瑞士、芬兰、希腊也有。
    不合并就会**同一实体出现两个条目**（不来梅 4 条、不来梅哈芬 4 条），而且两块
    几何还共用同一个 adcode，`geo/` 里出现重复要素、地图上画两遍。
    合并而不是丢弃：飞地也是该政区的辖域，丢了面积就不对了。
    """
    groups: dict[str, list[dict]] = {}
    order: list[str] = []
    for r in rows:
        if r["name"] not in groups:
            groups[r["name"]] = []
            order.append(r["name"])
        groups[r["name"]].append(r)
    out = []
    for name in order:
        arr = groups[name]
        if len(arr) == 1:
            out.append(arr[0])
            continue
        polys = []
        for r in arr:
            polys.extend(polygons_of(r["geometry"]))
        merged = {"type": "MultiPolygon", "coordinates": polys}
        out.append({**arr[0], "geometry": merged, "pt": rep_point(merged)})
    return out


def assign_parents(children: list[dict], parents: list[dict]) -> list[int]:
    """返回每个 child 的父级下标（-1 表示没找到）。点在多边形内优先，其次包围盒重叠。"""
    pb = [bbox(p["geometry"]) for p in parents]
    out = []
    for ch in children:
        cx, cy = ch["pt"]
        hit = -1
        for i, p in enumerate(parents):
            x0, y0, x1, y1 = pb[i]
            if not (x0 <= cx <= x1 and y0 <= cy <= y1):
                continue
            if point_in_geom(cx, cy, p["geometry"]):
                hit = i
                break
        if hit < 0:
            # 兜底：包围盒重叠面积最大者（代表点落在边界外的破碎几何会走到这里）
            cb = bbox(ch["geometry"])
            best, best_a = -1, 0.0
            for i, (x0, y0, x1, y1) in enumerate(pb):
                ox = min(cb[2], x1) - max(cb[0], x0)
                oy = min(cb[3], y1) - max(cb[1], y0)
                if ox > 0 and oy > 0 and ox * oy > best_a:
                    best, best_a = i, ox * oy
            hit = best
        out.append(hit)
    return out


# ---------------------------------------------------------------------------
# 清单：保证 adcode 稳定
# ---------------------------------------------------------------------------


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"countries": {}, "units": {}}


def save_manifest(m: dict) -> None:
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# 主构建
# ---------------------------------------------------------------------------


def place_skeleton(**kw) -> dict:
    o = {
        "adcode": kw["adcode"], "name": kw["name"], "alias": kw.get("alias", ""),
        "level": kw["level"], "parent": kw["parent"], "center": kw["center"],
        "status": kw.get("status", "待补充"),
        "summary": "", "stats": {}, "climate": {}, "admin": "",
        "history": "", "timeline": [], "layout": "", "customs": "",
        "sights": [], "people": [], "heritage": [], "foods": [],
        "districts": [], "images": [], "sources": kw.get("sources", []),
        "updated": kw.get("updated", date.today().isoformat()),
    }
    if kw.get("admin"):
        o["admin"] = kw["admin"]
    return o


def gb_source(meta: dict, level: int) -> dict:
    lic = meta.get("boundaryLicense") or ""
    src = meta.get("boundarySource") or ""
    year = meta.get("boundaryYear") or ""
    return {
        "title": f"geoBoundaries gbOpen {meta.get('boundaryISO')} ADM{level}"
                 f"（{src}，{year}；{lic}）",
        "url": f"https://www.geoboundaries.org/api/current/gbOpen/"
               f"{meta.get('boundaryISO')}/ADM{level}/",
        "publisher": "geoBoundaries（William & Mary geoLab）",
        "accessed": date.today().isoformat(),
        "tier": "S0",
    }


# 名字覆盖表：adcode → 中文名。
#
# 只收「自动解析拿不到、但中文名确实存在」的单位。每一条都用 zh.wikipedia 的
# API 验过该标题真实存在（不是凭印象写的），未验过的宁可保留官方原名。
# 三类来路：
#   * 希腊：数据源给的是罗马化希腊语（"Attikis"、"Kentrikis Makedonias"），
#     跨语言链接对不上，只能显式给出标准大区名；
#   * 葡萄牙：源数据里几个区名是 UTF-8/Latin-1 乱码（"BRAGANÃA"），
#     fix_mojibake 修好之后仍有几个拼不出条目，直接给名字；
#   * 匈牙利/保加利亚/捷克：同名或短名错配（"Vas" 落到「铁」上、
#     两个索菲亚、Praha 没译）。
NAME_FIX = {
    "GR-01": "阿索斯山", "GR-02": "东马其顿-色雷斯大区", "GR-03": "阿提卡大区",
    "GR-04": "西希腊大区", "GR-05": "西马其顿大区", "GR-06": "伊奥尼亚群岛大区",
    "GR-07": "伊庇鲁斯大区", "GR-08": "中马其顿大区", "GR-09": "克里特大区",
    "GR-10": "南爱琴海大区", "GR-11": "伯罗奔尼撒大区", "GR-12": "中希腊大区",
    "GR-13": "色萨利大区", "GR-14": "北爱琴海大区",
    "PT-04": "布拉干萨", "PT-07": "埃武拉", "PT-14": "圣塔伦区",
    "PT-15": "塞图巴尔", "PT-16": "维亚纳堡",
    "PT-20": "亚速尔自治区", "PT-30": "马德拉自治区",
    "HU-VA": "沃什州",
    "BG-22": "索菲亚市",
    "BY-HM": "明斯克市", "BY-MI": "明斯克州",
    "CZ-10": "布拉格",
    "MT-12": "格济拉", "MT-13": "艾因西莱姆", "MT-14": "阿尔卜",
    "MT-15": "加尔古尔", "MT-16": "阿斯里", "MT-17": "阿沙格",
    "MT-20": "森格莱阿",

    # 摩尔多瓦：数据源是罗马尼亚语原名，中文名用 zh.wikipedia 的实际标题
    # （13 个验过存在；叶金察/法莱什蒂/欣切什蒂/绍尔达内什蒂/什泰凡沃达 在中文
    #  维基没有条目，保留原名，不音译）。
    "MD-BA": "伯尔齐", "MD-BD": "宾杰里", "MD-CL": "克勒拉希区",
    "MD-CM": "奇米什利亚区", "MD-CS": "克乌谢尼区", "MD-CU": "基希讷乌",
    "MD-DO": "栋杜谢尼区", "MD-DU": "杜伯萨里区", "MD-FL": "弗洛雷什蒂区",
    "MD-OC": "奥克尼察区", "MD-RI": "勒什卡尼区", "MD-SI": "森杰雷区",
    "MD-ST": "斯特勒谢尼区", "MD-TE": "泰莱内什蒂区",

}


def final_name(code: str, resolved: str, official: str) -> str:
    """最终显示名：覆盖表 > 解析结果 > 官方原名。"""
    return NAME_FIX.get(code) or (resolved or official).strip()


def zh_of(info: dict) -> str:
    """解析结果 → 简体中文名。

    两个坑：Wikidata 的 `zh` 标签经常是**繁体**（丹麦市镇一批全是"阿爾貝特斯隆"），
    而本站正文一律简体；用 zhconv 归一，而不是另找条目。空值返回 ""。
    """
    if not info:
        return ""
    raw = (info.get("zh") or info.get("zhwiki") or "").strip()
    if not raw:
        return ""
    try:
        import zhconv
        return zhconv.convert(raw, "zh-cn").strip()
    except Exception:
        return raw


def build_country(spec: dict, manifest: dict, do_names: bool, tol: float,
                  dry: bool) -> dict:
    iso3, adcode, zh = spec["iso3"], spec["adcode"], spec["zh"]
    report = {"iso3": iso3, "zh": zh, "prov": 0, "city": 0, "no_parent": 0,
              "names_zh": 0, "geo_bytes": 0, "skip": ""}
    if spec.get("prov") is None:
        report["skip"] = "未配置一级层级"
        return report

    prov_gj = gb_geojson(iso3, spec["prov"])
    prov_meta = gb_meta(iso3, spec["prov"])
    provs = []
    for f in prov_gj["features"]:
        p = f.get("properties") or {}
        nm = (p.get("shapeName") or "").strip()
        if not nm:
            continue
        provs.append({"name": fix_mojibake(nm), "iso": (p.get("shapeISO") or "").strip(),
                      "geometry": f.get("geometry"), "pt": rep_point(f.get("geometry"))})
    provs = merge_same_name(provs)
    provs.sort(key=lambda d: d["name"])
    report["prov"] = len(provs)

    cities = []
    if spec.get("city"):
        city_gj = gb_geojson(iso3, spec["city"])
        city_meta = gb_meta(iso3, spec["city"])
        for f in city_gj["features"]:
            p = f.get("properties") or {}
            nm = (p.get("shapeName") or "").strip()
            if not nm:
                continue
            cities.append({"name": fix_mojibake(nm), "iso": (p.get("shapeISO") or "").strip(),
                           "geometry": f.get("geometry"),
                           "pt": rep_point(f.get("geometry"))})
        cities = merge_same_name(cities)
        cities.sort(key=lambda d: (d["name"]))
        report["city"] = len(cities)
    else:
        city_meta = None

    # —— 中文名 ——
    names: dict[str, dict] = {}
    if do_names:
        # 键带级号：同一个名字可能在两级各出现一次（巴黎既是"大区"也是"省"），
        # 只用原名做键会让两级的解析结果互相覆盖。
        wanted = [(f"{spec['prov']}|{p['name']}",
                   title_candidates(iso3, spec["prov"], p["name"])) for p in provs]
        if spec.get("city"):
            wanted += [(f"{spec['city']}|{c['name']}",
                        title_candidates(iso3, spec["city"], c["name"])) for c in cities]
        cache = resolve_names(iso3, spec["lang"], wanted)
        for lvl, arr in ((spec["prov"], provs), (spec.get("city"), cities)):
            if not lvl:
                continue
            for u in arr:
                info = cache.get(f"{lvl}|{u['name']}") or {}
                names[f"{lvl}|{u['name']}"] = info
                if zh_of(info):
                    report["names_zh"] += 1

    # —— adcode ——
    mkey = iso3
    prev = (manifest.get("countries") or {}).get(mkey) or {}
    prov_codes: dict[str, str] = prev.get("prov") or {}
    prov_ad: list[str] = []
    used = set()
    seen_names: dict[str, int] = {}
    new_prov_keys: dict[str, str] = {}
    for i, p in enumerate(provs):
        # 同名单位要用「名字#第几次出现」作清单键：斯洛文尼亚的 ADM2 里有两个
        # "Maribor"（市镇与城区各一块），只用名字作键会让后一个覆盖前一个，
        # 前一个的旧码就变成没有几何的孤儿条目（实测 SI-104 马里博尔）。
        n = seen_names.get(p["name"], 0)
        seen_names[p["name"]] = n + 1
        mkey_name = p["name"] if n == 0 else f"{p['name']}#{n}"
        code = prov_codes.get(mkey_name)
        if not code:
            iso = p["iso"]
            if iso and "-" in iso and iso.split("-")[0].upper() == spec["alpha2"]:
                code = iso.upper()
            else:
                code = f"{spec['alpha2']}-{i + 1:02d}"
        # 清洗放在**两条路径之后**：清单里可能已经存着上一次写进去的非法码
        # （波黑布尔奇科区在 ISO 3166-2 里叫 "BA-BRC*"，星号是 Windows 下的通配符，
        # 会抛 OSError Errno 22。只在新建分支清洗，复用旧码时仍会炸——实测）。
        code = "".join(ch for ch in code if ch.isascii() and (ch.isalnum() or ch == "-"))
        if len(code) < 3:
            code = f"{spec['alpha2']}-{i + 1:02d}"
        while code in used:
            code = f"{spec['alpha2']}-{i + 1:02d}-{len(used)}"
        used.add(code)
        prov_ad.append(code)
        new_prov_keys[mkey_name] = code
    new_prov_codes = dict(new_prov_keys)

    # 二级：按父级分组后编号，adcode = 父码-序号
    city_rows = []
    if cities:
        idx = assign_parents(cities, provs)
        groups: dict[int, list[dict]] = {}
        for ch, pi in zip(cities, idx):
            if pi < 0:
                report["no_parent"] += 1
                continue
            groups.setdefault(pi, []).append(ch)
        prev_city = prev.get("city") or {}
        for pi, arr in sorted(groups.items()):
            arr.sort(key=lambda d: d["name"])
            seen_c: dict[str, int] = {}
            for j, ch in enumerate(arr):
                k = seen_c.get(ch["name"], 0)
                seen_c[ch["name"]] = k + 1
                key = f"{prov_ad[pi]}|{ch['name']}" + ("" if k == 0 else f"#{k}")
                code = prev_city.get(key) or f"{prov_ad[pi]}-{j + 1:03d}"
                city_rows.append({"adcode": code, "name": ch["name"],
                                  "parent": prov_ad[pi], "parent_i": pi,
                                  "geometry": ch["geometry"], "pt": ch["pt"]})
        manifest.setdefault("countries", {})[mkey] = {
            "prov": new_prov_codes,
            "city": {f"{r['parent']}|{r['name']}": r["adcode"] for r in city_rows},
        }
    else:
        manifest.setdefault("countries", {})[mkey] = {"prov": new_prov_codes, "city": {}}

    # 清掉上一次建过、这一次没有几何的孤儿骨架（同名撞键、源数据修订都会产生）。
    prev_all = (set((prev.get("prov") or {}).values())
                | set((prev.get("city") or {}).values())
                | existing_children().get(adcode, set()))
    new_all = set(prov_ad) | {r["adcode"] for r in city_rows}
    report["pruned"] = prune_orphans(prev_all, new_all, f"{iso3} {zh}")

    if dry:
        return report

    # —— 写 geo/ ——
    prov_src = gb_source(prov_meta, spec["prov"])
    feats = []
    for p, code in zip(provs, prov_ad):
        info = names.get(f"{spec['prov']}|{p['name']}") or {}
        nm = final_name(code, zh_of(info), p["name"])
        g = simplify_geom(p["geometry"], auto_tol(p["geometry"], tol))
        if not g:
            continue
        feats.append({
            "type": "Feature", "id": code, "geometry": g,
            "properties": {"adcode": code, "name": nm, "center": [round(p["pt"][0], 4),
                                                                  round(p["pt"][1], 4)],
                           "level": "province", "sourceName": p["name"]},
        })
    out = {"type": "FeatureCollection", "features": feats}
    txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    (GEO / f"{adcode}.json").write_text(txt, encoding="utf-8")
    report["geo_bytes"] += len(txt.encode("utf-8"))

    # 每个一级的下级文件
    if city_rows:
        city_meta_src = gb_source(city_meta, spec["city"])
        by_parent: dict[str, list[dict]] = {}
        for r in city_rows:
            by_parent.setdefault(r["parent"], []).append(r)
        for pcode, arr in by_parent.items():
            cfeats = []
            for r in arr:
                info = names.get(f"{spec['city']}|{r['name']}") or {}
                nm = final_name(r["adcode"], zh_of(info), r["name"])
                g = simplify_geom(r["geometry"], auto_tol(r["geometry"], tol * 0.6))
                if not g:
                    continue
                cfeats.append({
                    "type": "Feature", "id": r["adcode"], "geometry": g,
                    "properties": {"adcode": r["adcode"], "name": nm,
                                   "center": [round(r["pt"][0], 4), round(r["pt"][1], 4)],
                                   "level": "city", "sourceName": r["name"]},
                })
            txt = json.dumps({"type": "FeatureCollection", "features": cfeats},
                             ensure_ascii=False, separators=(",", ":"))
            (GEO / f"{pcode}.json").write_text(txt, encoding="utf-8")
            report["geo_bytes"] += len(txt.encode("utf-8"))

    # —— 写 data/places/ ——
    today = date.today().isoformat()
    # 国家条目本身：站内还没有这个国家时补一条骨架，已有条目（内容层）绝不覆盖。
    # center 取一级政区代表点的加权重心——这是从边界数据算出来的位置，不是猜的。
    if provs:
        cx = sum(p["pt"][0] for p in provs) / len(provs)
        cy = sum(p["pt"][1] for p in provs) / len(provs)
        write_place(place_skeleton(
            adcode=adcode, name=zh, alias="", level="country", parent="world",
            center=[round(cx, 4), round(cy, 4)],
            sources=[prov_src], updated=today,
        ))
    for p, code in zip(provs, prov_ad):
        info = names.get(f"{spec['prov']}|{p['name']}") or {}
        nm = final_name(code, zh_of(info), p["name"])
        kids = [r for r in city_rows if r["parent"] == code]
        o = place_skeleton(
            adcode=code, name=nm, alias=p["name"] if nm != p["name"] else "",
            level="province", parent=adcode,
            center=[round(p["pt"][0], 4), round(p["pt"][1], 4)],
            sources=[prov_src] + ([gb_source(city_meta, spec["city"])] if kids else []),
            updated=today,
        )
        o["districts"] = [{"adcode": r["adcode"],
                           "name": final_name(r["adcode"], zh_of(names.get(f"{spec['city']}|{r['name']}")), r["name"])} for r in kids]
        write_place(o)
    for r in city_rows:
        info = names.get(f"{spec['city']}|{r['name']}") or {}
        nm = final_name(r["adcode"], zh_of(info), r["name"])
        o = place_skeleton(
            adcode=r["adcode"], name=nm, alias=r["name"] if nm != r["name"] else "",
            level="city", parent=r["parent"],
            center=[round(r["pt"][0], 4), round(r["pt"][1], 4)],
            sources=[gb_source(city_meta, spec["city"])], updated=today,
        )
        write_place(o)
    return report


_EXISTING_BY_PARENT: dict[str, set[str]] | None = None


def existing_children() -> dict[str, set[str]]:
    """{parent: {adcode}}，扫一遍 data/places/。只在首次调用时读盘。

    孤儿判定不能只看清单：清单里同名单位撞键时，被覆盖的那条记录已经从清单里消失，
    它留在盘上的条目就成了**清单查不到、几何也没有**的孤儿（斯洛文尼亚 SI-104
    马里博尔就是这样）。所以按「父级指向我、但我这次没有它的几何」来判。
    """
    global _EXISTING_BY_PARENT
    if _EXISTING_BY_PARENT is None:
        idx: dict[str, set[str]] = {}
        for f in PLACES.glob("*.json"):
            try:
                o = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            idx.setdefault(str(o.get("parent") or ""), set()).add(str(o.get("adcode") or f.stem))
        _EXISTING_BY_PARENT = idx
    return _EXISTING_BY_PARENT


def prune_orphans(prev_codes: set[str], new_codes: set[str], label: str) -> int:
    """删掉「上一次建过、这一次没有几何」的孤儿条目（仅限纯骨架）。

    典型来路：数据源里两个同名单位撞键、或源数据修订后某个单位消失。孤儿条目会
    出现在下辖清单里却点不开（它没有 geo 要素），浏览器检查里表现为「板块数 213
    但下辖条目 214」。**已有正文的条目不删**——那可能是内容层写的，宁可留一条
    指向不存在边界的条目，也不静默删掉别人的工作。
    """
    removed = 0
    for code in sorted(prev_codes - new_codes):
        f = PLACES / f"{code}.json"
        if not f.exists():
            continue
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if has_content(o):
            print(f"  ! {label} 孤儿条目 {code} 有正文，保留", file=sys.stderr)
            continue
        f.unlink()
        removed += 1
    return removed


def write_place(o: dict) -> None:
    """写骨架条目。两条纪律：

    * 已有条目**有内容**时绝不覆盖——内容层（子代理合并进来的正文）比骨架值钱；
    * 已有条目仍是纯骨架（status 待补充 且没有任何正文/列表）时，用新生成的
      名称与中心点刷新它。否则改进了中文名解析之后重跑，上一次留下的
      "Plovdiv" 会一直卡在那里（write_place 只认「文件存在」就跳过）。
    """
    f = PLACES / f"{o['adcode']}.json"
    if f.exists():
        try:
            old = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            old = None
        if old is not None and has_content(old):
            return
        if old is not None:
            o = {**old, "name": o["name"], "alias": o.get("alias", ""),
                 "center": o["center"], "level": o["level"], "parent": o["parent"],
                 "districts": o.get("districts", old.get("districts", [])),
                 "sources": o.get("sources") or old.get("sources") or []}
    PLACES.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def has_content(o: dict) -> bool:
    """与 validate.py 的 has_content 同一口径（这里不 import，避免路径耦合）。"""
    return bool(o.get("summary") or o.get("history") or o.get("layout") or o.get("customs")
                or o.get("stats") or o.get("climate")
                or any(o.get(k) for k in ("sights", "people", "heritage", "foods", "timeline")))


def main() -> int:
    ap = argparse.ArgumentParser(description="欧洲二级政区边界与条目生成")
    ap.add_argument("--fetch", action="store_true", help="只下载边界缓存")
    ap.add_argument("--names", action="store_true", help="只解析中文名")
    ap.add_argument("--build", action="store_true", help="生成 geo/ 与 data/places/")
    ap.add_argument("--report", action="store_true", help="打印映射表")
    ap.add_argument("--only", help="只处理这些 ISO3（逗号分隔）")
    ap.add_argument("--tol", type=float, default=0.006, help="一级几何抽稀容差（度）")
    ap.add_argument("--dry", action="store_true", help="不写文件")
    args = ap.parse_args()

    specs = TABLE
    if args.only:
        want = {s.strip().upper() for s in args.only.split(",")}
        specs = [s for s in specs if s["iso3"] in want]

    if args.report:
        for s in specs:
            print(f"{s['iso3']} {s['adcode']} {s['zh']:<10s} "
                  f"prov=ADM{s['prov']} city={('ADM' + str(s['city'])) if s['city'] else '—'}"
                  f"  {s['note']}")
        return 0

    if args.fetch:
        for s in specs:
            for lvl in (s["prov"], s["city"]):
                if not lvl:
                    continue
                m = gb_meta(s["iso3"], lvl)
                gb_geojson(s["iso3"], lvl)
                print(f"✓ {s['iso3']} ADM{lvl} {m.get('admUnitCount')} 单位 "
                      f"{int(m.get('gjDownloadSize') or 0) / 1e6:.1f}MB", flush=True)
        return 0

    manifest = load_manifest()
    tot = {"prov": 0, "city": 0, "no_parent": 0, "names_zh": 0, "geo_bytes": 0}
    for s in specs:
        try:
            r = build_country(s, manifest, do_names=(args.names or args.build),
                              tol=args.tol, dry=args.dry)
        except Exception as e:
            print(f"✗ {s['iso3']}: {type(e).__name__} {e}", file=sys.stderr)
            continue
        if r.get("skip"):
            print(f"– {s['iso3']} 跳过：{r['skip']}")
            continue
        for k in tot:
            tot[k] += r.get(k, 0)
        print(f"✓ {s['iso3']} {s['zh']}: 一级 {r['prov']} · 二级 {r['city']}"
              f" · 无父 {r['no_parent']} · 中文名 {r['names_zh']}"
              f" · geo {r['geo_bytes'] / 1e3:.0f}KB", flush=True)
    if not args.dry:
        save_manifest(manifest)
    print(f"\n合计：一级 {tot['prov']} · 二级 {tot['city']} · 归属失败 {tot['no_parent']}"
          f" · 中文名 {tot['names_zh']} · geo {tot['geo_bytes'] / 1e6:.1f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
