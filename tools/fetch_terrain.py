"""fetch_terrain.py — 从 AWS Terrain Tiles（Mapzen/Tilezen，terrarium 编码）
生成各省 + 全国的山影 + 高程着色 PNG，供前端 D3 地图垫底。

数据源：https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
（AWS Open Data，匿名 GET）。中国境内源自 SRTM / GMTED2010（USGS，公有领域）
与 ETOPO1（NOAA，公有领域），派生图可再分发；attribution 见
assets/terrain/README.md。

纯 stdlib（urllib/zlib/struct），无 numpy/rasterio 依赖——与 tools/ 的
uv 零依赖原则一致。terrarium 解码：elev = R*256 + G + B/256 − 32768。

流程（每个目标一张成品图）：
1. 由 geo/{ad}.json 的边界 bbox 算 zoom 下所需瓦片范围（slippy-map 公式）；
2. 并发下载 terrarium PNG（缺瓦片跳过——海洋处 AWS 不一定有）；
3. 解码拼接成高程网格（Web Mercator 平面直接拼接，与前端 mercator 投影
   逐像素对齐，无需再投影）；
4. Horn 3×3 法算山影（azimuth 315°、altitude 45°），叠高程分层设色
   （干湿坡色带）；
5. 写 assets/terrain/{ad}.png + {ad}.meta.json（bbox/zoom/数据源/日期）。

用法：
    uv run python fetch_terrain.py --china              # 全国 z7
    uv run python fetch_terrain.py --adcode 410000      # 单省 z9
    uv run python fetch_terrain.py --all                # 全国 + 34 省
    uv run python fetch_terrain.py --all --redownload   # 忽略瓦片缓存
瓦片缓存到 tools/_terrain_cache/{z}/{x}/{y}.png，重跑只下缺的。
"""
from __future__ import annotations
import argparse, json, math, pathlib, struct, sys, time, zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
GEO = ROOT / "geo"
OUT = ROOT / "assets" / "terrain"
CACHE = HERE / "_terrain_cache"
UA = "huanyu-tuzhi/1.0 (static gazetteer terrain preproc; contact: repo owner)"
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ACCESSED = time.strftime("%Y-%m-%d")
ATTRIBUTION = ("Terrain data: Mapzen terrain tiles (AWS Open Data), "
               "containing SRTM/GMTED2010 courtesy of the U.S. Geological "
               "Survey and ETOPO1 courtesy of NOAA.")

# —— 高程分层设色（低→高）：与站点浅色主题协调的干湿坡色带 ——
# 每档 [上限海拔(米), (r, g, b)]
RAMP = [
    (0,    (198, 205, 191)),   # 近海/低地：灰绿
    (50,   (214, 219, 196)),   # 平原
    (200,  (225, 222, 189)),   # 台地
    (500,  (229, 214, 181)),   # 丘陵
    (1000, (226, 196, 158)),   # 低山
    (2000, (216, 173, 138)),   # 中山
    (3500, (203, 148, 118)),   # 高山
    (5000, (188, 124, 100)),   # 极高山
    (9000, (172, 104, 90)),    # 雪线之上（西部高原用）
]


def lonlat_to_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    r = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(r)) / math.pi) / 2.0 * n)
    return x, y


def tile_bbox(x: int, y: int, z: int) -> tuple[float, float, float, float]:
    """瓦片的 [west, south, east, north]（度）。"""
    n = 2 ** z
    west = x / n * 360.0 - 180.0
    east = (x + 1) / n * 360.0 - 180.0
    north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    return west, south, east, north


def fc_bbox(path: pathlib.Path) -> tuple[float, float, float, float]:
    d = json.loads(path.read_text(encoding="utf-8"))
    feats = d.get("features") or [d]
    west = south = east = north = None
    for f in feats:
        g = f.get("geometry") or {}
        polys = []
        if g.get("type") == "Polygon":
            polys = [g["coordinates"]]
        elif g.get("type") == "MultiPolygon":
            polys = g["coordinates"]
        for poly in polys:
            for ring in poly:
                for pt in ring:
                    lon, lat = pt[0], pt[1]
                    if west is None or lon < west: west = lon
                    if east is None or lon > east: east = lon
                    if south is None or lat < south: south = lat
                    if north is None or lat > north: north = lat
    return west, south, east, north


# ---------- 瓦片下载（含磁盘缓存） ----------

def fetch_tile(z: int, x: int, y: int, redownload: bool = False) -> bytes | None:
    """返回 PNG 字节；404/网络失败返回 None（海洋/边界瓦片属正常）。"""
    p = CACHE / str(z) / str(x) / f"{y}.png"
    if p.exists() and not redownload:
        return p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    for attempt in (0, 1, 2):
        try:
            req = Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
            data = urlopen(req, timeout=60).read()
            p.write_bytes(data)
            return data
        except HTTPError as e:
            if e.code == 404:
                return None          # 无数据瓦片（AWS 部分海洋/极地）
            time.sleep(1.5 * (attempt + 1))
        except (URLError, OSError):
            time.sleep(1.5 * (attempt + 1))
    return None


# ---------- 纯 stdlib PNG 解码（RGB 8bit，terrarium 均为此格式） ----------

def decode_png_rgb(data: bytes) -> tuple[int, int, list[bytes]]:
    pos = 8
    w = h = 0
    idat = b""
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", chunk[:10])
            if depth != 8 or ctype != 2:
                raise ValueError(f"不支持 PNG 类型: depth={depth} colortype={ctype}")
        elif typ == b"IDAT":
            idat += chunk
        pos += 12 + ln
    raw = zlib.decompress(idat)
    stride = w * 3
    rows: list[bytes] = []
    prev = bytearray(stride)
    i = 0
    for _ in range(h):
        f = raw[i]; i += 1
        line = bytearray(raw[i:i + stride]); i += stride
        if f == 1:
            for x in range(3, stride):
                line[x] = (line[x] + line[x - 3]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                a = line[x - 3] if x >= 3 else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - 3] if x >= 3 else 0
                b = prev[x]
                c = prev[x - 3] if x >= 3 else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        rows.append(bytes(line))
        prev = line
    return w, h, rows


def encode_png_rgba(w: int, h: int, rgba: bytes) -> bytes:
    """rgba（每像素 4 字节）→ PNG 字节（colortype 6，filter 0）。
    alpha 必须保留：省图靠边缘羽化渐隐到全国底图上，避免生硬接缝。"""
    stride = w * 4
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(typ: bytes, payload: bytes) -> bytes:
        c = struct.pack(">I", len(payload)) + typ + payload
        return c + struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------- 地形渲染 ----------

def hypso(elev: float) -> tuple[int, int, int]:
    for cap, rgb in RAMP:
        if elev < cap:
            return rgb
    return RAMP[-1][1]


def hillshade(grid: list[list[float]], cell_m: float,
              az: float = 315.0, alt: float = 45.0) -> list[list[float]]:
    """Horn 3×3：返回 0..1 光照值。cell_m 为该纬度像素代表的地距（米）。"""
    h = len(grid)
    w = len(grid[0]) if h else 0
    azr = math.radians(az)
    altr = math.radians(alt)
    sin_a, cos_a = math.sin(azr), math.cos(azr)
    tan_a = math.tan(altr)
    out = [[1.0] * w for _ in range(h)]
    for y in range(1, h - 1):
        gy = grid[y]
        up, dn = grid[y - 1], grid[y + 1]
        for x in range(1, w - 1):
            dzdx = ((up[x - 1] + 2 * gy[x - 1] + dn[x - 1])
                    - (up[x + 1] + 2 * gy[x + 1] + dn[x + 1])) / (8 * cell_m)
            dzdy = ((dn[x - 1] + 2 * dn[x] + dn[x + 1])
                    - (up[x - 1] + 2 * up[x] + up[x + 1])) / (8 * cell_m)
            slope = math.atan(math.hypot(dzdx, dzdy))
            aspect = math.atan2(dzdy, -dzdx)
            shade = (cos_a * math.sin(altr)
                     + sin_a * math.cos(altr) * math.cos(aspect - azr))
            out[y][x] = max(0.0, min(1.0, shade))
    return out


def build(name: str, bbox: tuple[float, float, float, float], z: int,
          redownload: bool = False) -> bool:
    west, south, east, north = bbox
    x0, y0 = lonlat_to_tile(west, north, z)
    x1, y1 = lonlat_to_tile(east, south, z)
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    print(f"[{name}] z{z} 瓦片 {nx}×{ny} = {nx * ny} 张 "
          f"bbox=({west:.2f},{south:.2f},{east:.2f},{north:.2f})")

    tiles: dict[tuple[int, int], tuple[int, int, list[bytes]] | None] = {}
    jobs = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def get(job):
        x, y = job
        data = fetch_tile(z, x, y, redownload)
        return job, (decode_png_rgb(data) if data else None)

    ok = fail = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for job, res in ex.map(get, jobs):
            tiles[job] = res
            if res: ok += 1
            else: fail += 1
    print(f"[{name}] 下载完成 {ok} 张，缺/失败 {fail} 张")
    if ok < len(jobs) * 0.3:
        print(f"[{name}] 有效瓦片太少（<30%），放弃生成")
        return False

    # 拼接高程网格（Web Mercator 平面直拼）
    W, H = nx * 256, ny * 256
    grid = [[0.0] * W for _ in range(H)]
    for (x, y), t in tiles.items():
        if t is None:
            continue
        tw, th, rows = t
        for r in range(th):
            row = rows[r]
            gy = (y - y0) * 256 + r
            grow = grid[gy]
            for c in range(tw):
                grow[(x - x0) * 256 + c] = (
                    row[c * 3] * 256 + row[c * 3 + 1] + row[c * 3 + 2] / 256.0
                    - 32768.0)

    # 像素地距：Web Mercator 在纬度 lat 处 ≈ 156543.03·cos(lat)/2^z 米/像素；
    # 用 bbox 中心纬度近似（省域跨度内误差可接受，山影只是明暗）。
    lat_c = (south + north) / 2
    cell_m = 156543.03 * math.cos(math.radians(lat_c)) / (2 ** z)

    shade = hillshade(grid, cell_m)

    # 渲染 RGBA：高程着色 × 山影 × 边缘羽化。2 倍降采样
    # （512→256 每瓦片视觉已足）：体积约减 4/5。省级图羽化 24px，
    # 渐隐到下层全国底图上，消除 z7/z9 分辨率差造成的生硬接缝；
    # 全国图自身铺满视口，保留 2px 微羽化防锯齿。
    SS = 2
    W2, H2 = W // SS, H // SS
    FEATHER = 24 if z > 7 else 2
    rgba = bytearray(W2 * H2 * 4)
    mi = 0
    for gy in range(0, H, SS):
        srow = shade[gy]
        for gx in range(0, W, SS):
            e = grid[gy][gx]
            r, g, b = hypso(e)
            s = srow[gx]
            # 明暗：山影把基色调深/调亮
            r = int(r * (0.55 + 0.45 * s))
            g = int(g * (0.55 + 0.45 * s))
            b = int(b * (0.55 + 0.45 * s))
            gx2, gy2 = gx // SS, gy // SS
            edge = min(gx2, gy2, W2 - 1 - gx2, H2 - 1 - gy2)
            if edge < FEATHER:
                alpha = 255 * (edge + 1) // (FEATHER + 1)
            else:
                alpha = 255
            rgba[mi] = min(255, r); rgba[mi + 1] = min(255, g)
            rgba[mi + 2] = min(255, b); rgba[mi + 3] = alpha
            mi += 4

    OUT.mkdir(parents=True, exist_ok=True)
    png = encode_png_rgba(W2, H2, bytes(rgba))
    (OUT / f"{name}.png").write_bytes(png)
    # 图片实际覆盖的是完整瓦片范围，不是政区 bbox——小政区（如澳门）
    # 不足一瓦时两者差得很远，前端必须按 tileBbox 定位才不会拉伸变形。
    tb = tile_bbox(x0, y0, z)
    te = tile_bbox(x1, y1, z)
    tile_bbox_out = [tb[0], te[1], te[2], tb[3]]
    meta = {
        "name": name,
        "bbox": [round(west, 4), round(south, 4), round(east, 4), round(north, 4)],
        "tileBbox": [round(v, 6) for v in tile_bbox_out],
        "zoom": z,
        "tiles": {"x": [x0, x1], "y": [y0, y1]},
        "size": [W2, H2],
        "attribution": ATTRIBUTION,
        "generated": ACCESSED,
    }
    (OUT / f"{name}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[{name}] 写出 {OUT / (name + '.png')}（{len(png) // 1024} KB）")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true")
    g.add_argument("--china", action="store_true")
    g.add_argument("--adcode", metavar="AD")
    ap.add_argument("--redownload", action="store_true")
    a = ap.parse_args()

    CACHE.mkdir(parents=True, exist_ok=True)
    targets: list[tuple[str, tuple, int]] = []
    if a.china or a.all:
        targets.append(("100000", fc_bbox(GEO / "100000.json"), 7))
    if a.adcode:
        p = GEO / f"{a.adcode}.json"
        if not p.exists():
            print(f"无边界文件 {p}"); return 1
        targets.append((a.adcode, fc_bbox(p), 9))
    if a.all:
        for p in sorted(GEO.glob("??????.json")):
            if p.stem.endswith("0000") and p.stem != "100000":
                targets.append((p.stem, fc_bbox(p), 9))

    n = 0
    for name, bbox, z in targets:
        if build(name, bbox, z, a.redownload):
            n += 1
    print(f"完成 {n}/{len(targets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
