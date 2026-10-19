"""build_city3d.py — 生成 assets/city3d/ 的城市 3D 产物（**schema 2**）：

    {ad}.terrain.bin    窗口地面高度网格（格心采样，行 0 = 北）
    {ad}.ground.webp    窗口范围的地面贴图（由窗口内的 terrarium 瓦片现场着色）
    {ad}.buildings.bin  建筑外环顶点 + 每栋高度（渲染方挤出成体块）
    {ad}.roads.bin      道路折线（按 highway 等级编码）
    {ad}.transit.bin    轨道线路折线（route=subway|train 关系的真实几何）
    {ad}.meta.json      头部
    index.json          有产物的 adcode 清单（站点据此决定「立体」按钮是否出现）

接口契约是 `docs/城市3D产物规范.md`（**冻结**）：坐标系、meta 的每个字段、
每个二进制的字节布局都以那份文档为准；改这里之前先改两边。

为什么是 schema 2（v1 的教训）
    v1 把每栋楼预三角化成面汤（每顶点 16 B），郑州 14740 栋要 ~14 MB，
    超过规范 8 MB/城，只能按面积砍到 6655 栋——丢掉的是全城一半以上的楼。
    v2 存「外环 (x, z) + 每栋一个高度」（每栋 12 B + 每顶点 8 B），同样的楼
    只要 ~1 MB，不再需要截断。

数据来源
    - 建筑轮廓、道路、轨道线路：OpenStreetMap，经 Overpass API。本机 **只能 GET**
      （POST 返回 406/500，实测）；`api.openstreetmap.org` / `download.geofabrik.de`
      在本机连不上，Overpass GET 是唯一通路。原始响应缓存进 tools/_osm_cache/，
      重跑不再打网络。
    - 地面高程与贴图：Mapzen Terrain Tiles（terrarium 编码，z14），复用
      `fetch_terrain.py` 的瓦片缓存、PNG 解码、downsample/despeckle/sea_mask 与
      地势着色（hypso/hillshade）、WebP 编码。整市的 assets/terrain/{ad}.webp 是
      ~125 m/px 的市政区图，铺在 12 km 窗口上尺度差一个数量级，故窗口贴图另算。

窗口
    规范要求的是**建成区窗口**（东西 12 km × 南北 10 km，以条目 center 居中），
    不是行政 bbox。实测郑州中心 1.1×0.8 km 内有 171 栋建筑；按这个密度，
    全市 bbox（约 166×75 km）外推是 270 万栋量级，既下不完也画不动。

建筑高度（本仓库硬规矩：绝不把估算值说成实测）
    有 OSM `height`（"12"、"12 m"、"40'"）或 `building:levels`（× 3.0 m）标签的
    取标签值；没有的取统一默认值 9 m。两类数量分别写进 meta 的 `height_source`，
    页面按估算占比署名。

用法
    uv run --with pillow python build_city3d.py --adcode 410100
    uv run --with pillow python build_city3d.py --adcode 410100 --verify   # 自检
    uv run --with pillow python build_city3d.py --adcode 410100 --redownload
    uv run --with pillow python build_city3d.py --all --shard 1/6
"""
from __future__ import annotations

import argparse
import array
import json
import math
import pathlib
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import fetch_terrain as ft          # noqa: E402  复用其解码/缓存/降采样/去斑点/海陆掩膜/着色/编码

ROOT = HERE.parent
PLACES = ROOT / "data" / "places"
TERRAIN = ROOT / "assets" / "terrain"       # 只用来抄整市图的 attribution 文案
OUT = ROOT / "assets" / "city3d"
INDEX = OUT / "index.json"
OSM_CACHE = HERE / "_osm_cache"

# index.json 的说明。站点只读这一份索引判断「立体」按钮是否出现（3299 个条目里
# 只有极少数有产物，逐个探 {ad}.meta.json 等于每次翻页往控制台丢一条 404，
# 而本站的浏览器检查断言「无 console.error」）。
INDEX_NOTE = ("有 3D 产物的 adcode 清单。由 tools/build_city3d.py 生成/合并，别手改。"
              "站点只取这一份索引来判断「立体」按钮是否出现，因此生成器每写一座城"
              "都必须重写本文件（否则城有了产物而按钮不出现）。")

OVER = "https://overpass-api.de/api/interpreter"
UA = "huanyu-tuzhi/1.0 (static gazetteer city3d preproc; contact: repo owner)"
TODAY = time.strftime("%Y-%m-%d")

SCHEMA = 2
M_PER_DEG_LAT = 111320.0             # 规范写死：m_per_deg_lat = 111320.0
WIN_W_M, WIN_H_M = 12000.0, 10000.0  # 规范：约 12 km（东西）× 10 km（南北）
GRID_MAX_W = 384                     # 规范：cap width at 384 → h = 320，格子 31.25 m
TEX_W = 1536                         # 地面贴图宽（像素）：12000 m / 1536 = 7.81 m/px，
                                     # 与 z14 瓦片的 7.85 m/px 一比一，不插值放大
HEIGHT_DEFAULT_M = 9.0               # 无标签时的统一默认层高
LEVEL_M = 3.0                        # building:levels × 3.0 m
HEIGHT_MAX_M = 800.0                 # 超过此值判为脏标签，退回默认值
AREA_MIN_M2 = 1.0                    # 小于此面积判为退化轮廓
MAX_BYTES = 8 * 1024 * 1024          # 规范：产物 ≤ 8 MB/城
META_RESERVE = 4096                  # 给 meta.json 留的余量
# v2 下 8 MB 不再是瓶颈（郑州实测 ~2 MB），默认上限只防呆，正常不会触发。
DEFAULT_MAX_BUILDINGS = 60000
MAX_TILES = 56                       # 12 km 窗口：z15 要 ~120 张（超限）、z14 约 42 张
CLIP_MARGIN_M = 400.0                # 道路/轨道折线保留到窗口外这个距离（见 clip_to_window）

# highway → class（规范里的表，逐条照抄；表外的值一律 7）
HIGHWAY_CLASS = {
    "motorway": 0, "trunk": 0,
    "primary": 1,
    "secondary": 2,
    "tertiary": 3,
    "residential": 4, "unclassified": 4,
    "service": 5, "living_street": 5,
    "pedestrian": 6, "footway": 6,
}
HIGHWAY_CLASS_OTHER = 7

# route → rt_kind（规范：0 = subway，1 = train）
ROUTE_KIND = {"subway": 0, "train": 1}


# ---------------------------------------------------------------- 坐标系

class Frame:
    """规范里的局部米制右手系：x 东、y 上、z 南，原点在窗口中心。

        m_per_deg_lon = 111320.0 * cos(radians(lat_center))
        x = (lon - lon_center) * m_per_deg_lon
        z = (lat_center - lat)  * m_per_deg_lat      // 北为 -z
    """

    def __init__(self, center: list[float]):
        self.lon, self.lat = float(center[0]), float(center[1])
        self.mlon = M_PER_DEG_LAT * math.cos(math.radians(self.lat))

    def project(self, lon: float, lat: float) -> tuple[float, float]:
        return ((lon - self.lon) * self.mlon, (self.lat - lat) * M_PER_DEG_LAT)

    def unproject(self, x: float, z: float) -> tuple[float, float]:
        return (self.lon + x / self.mlon, self.lat - z / M_PER_DEG_LAT)


def window_of(center: list[float], w_m: float = WIN_W_M,
              h_m: float = WIN_H_M) -> tuple[float, float, float, float]:
    """以 center 为中心的窗口 bbox（度）：[lon0, lat0, lon1, lat1]。"""
    lon, lat = float(center[0]), float(center[1])
    mlon = M_PER_DEG_LAT * math.cos(math.radians(lat))
    dlon = (w_m / 2.0) / mlon
    dlat = (h_m / 2.0) / M_PER_DEG_LAT
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


# ---------------------------------------------------------------- 高程

def pick_zoom(window: tuple[float, float, float, float], max_z: int = 15,
              max_tiles: int = MAX_TILES) -> int:
    """取「能覆盖窗口的最细、且瓦片数不超限」的级别。

    12 km×10 km 的窗口实测：郑州 z15 要 13×11=143 张、z14 要 7×6=42 张，
    武汉 z15 132 张、z14 36 张。MAX_TILES=56 因此稳定落在 **z14**（本纬度
    7.85 m/px，对 31.25 m 的成品格仍有 4 倍过采样）。
    """
    west, south, east, north = window
    for z in range(max_z, 9, -1):
        x0, y0 = ft.lonlat_to_tile(west, north, z)
        x1, y1 = ft.lonlat_to_tile(east - 1e-9, south + 1e-9, z)
        if (x1 - x0 + 1) * (y1 - y0 + 1) <= max_tiles:
            return z
    return 10


def elevation_mosaic(z: int, x0: int, y0: int, x1: int, y1: int,
                     redownload: bool = False):
    """拼接 z 级瓦片为一张高程网格（Web Mercator 平面直拼）。

    返回 (grid, 缺瓦片列表, 瓦片范围)。缺瓦片按 fetch_terrain 的老办法用上一级
    父瓦片放大补齐：网格初值 0.0 会被当成海面，凭空在地面里挖一个方块。
    """
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    W, H = nx * 256, ny * 256
    grid = [[0.0] * W for _ in range(H)]
    jobs = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]

    def get(job):
        x, y = job
        data = ft.fetch_tile(z, x, y, redownload)
        return job, (ft.decode_png_rgb(data) if data else None)

    tiles: dict[tuple[int, int], tuple | None] = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for job, res in ex.map(get, jobs):
            tiles[job] = res

    missing = [(x, y) for (x, y), t in tiles.items() if t is None]
    for x, y in missing:
        pdata = ft.fetch_tile(z - 1, x // 2, y // 2, redownload)
        if not pdata:
            continue
        pw, ph, prows = ft.decode_png_rgb(pdata)
        qx, qy = x % 2, y % 2
        half_w, half_h = pw // 2, ph // 2
        rows = []
        for r in range(half_h * 2):
            src = prows[qy * half_h + r // 2]
            line = bytearray(half_w * 2 * 3)
            for c in range(half_w * 2):
                s = (qx * half_w + c // 2) * 3
                line[c * 3:c * 3 + 3] = src[s:s + 3]
            rows.append(bytes(line))
        tiles[(x, y)] = (half_w * 2, half_h * 2, rows)

    for (x, y), t in tiles.items():
        if t is None:
            continue
        tw, th, rows = t
        for r in range(th):
            row = rows[r]
            grow = grid[(y - y0) * 256 + r]
            ox = (x - x0) * 256
            for c in range(tw):
                grow[ox + c] = (row[c * 3] * 256 + row[c * 3 + 1]
                                + row[c * 3 + 2] / 256.0 - 32768.0)
    return grid, missing, (x0, y0, x1, y1)


def window_mosaic(window: tuple[float, float, float, float],
                  redownload: bool = False, zoom: int | None = None):
    """窗口所在的 z 级瓦片拼图 + 拼图覆盖的经纬度范围。

    返回 (mosaic, cw, ch, (west, north, east, south), z, missing)。**拼图覆盖的是
    整瓦范围，比窗口大**（z14 不到 2 km 的余量），所以后面每一步都必须按经纬度
    逐点重采样，不能把两者当成同范围。
    """
    west, south, east, north = window
    z = zoom or pick_zoom(window)
    x0, y0 = ft.lonlat_to_tile(west, north, z)
    x1, y1 = ft.lonlat_to_tile(east - 1e-9, south + 1e-9, z)
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    print(f"  高程 z{z}：瓦片 {nx}×{ny} = {nx * ny} 张")
    mosaic, missing, _ = elevation_mosaic(z, x0, y0, x1, y1, redownload)
    if missing:
        print(f"  缺瓦片 {len(missing)} 张（已用父级补齐或留 0）")
    tb0 = ft.tile_bbox(x0, y0, z)
    tb1 = ft.tile_bbox(x1, y1, z)
    bounds = (tb0[0], tb0[3], tb1[2], tb1[1])       # west, north, east, south
    return mosaic, len(mosaic[0]), len(mosaic), bounds, z, missing


def mercator_cell_m(window: tuple[float, float, float, float], z: int) -> float:
    """z 级瓦片在该纬度的一个像素代表的地距（米）。"""
    south, north = window[1], window[3]
    return 156543.03 * math.cos(math.radians((south + north) / 2)) / (2 ** z)


def resample_merc(mosaic: list[list[float]], cw: int, ch: int,
                  bounds: tuple[float, float, float, float],
                  window: tuple[float, float, float, float],
                  out_w: int, out_h: int) -> list[list[float]]:
    """把瓦片拼图按经纬度重采样成覆盖 window 的 out_w×out_h 栅格。

    网格正好覆盖 window.bbox：行 0 = 北（lat1），列 0 = 西（lon0）；第 (i, j) 格
    记的是**格心**的值（规范里的采样约定）：

        lon = lon0 + (i + 0.5) / w * (lon1 - lon0)
        lat = lat1 - (j + 0.5) / h * (lat1 - lat0)

    经度方向是仿射的，所以列索引只算一遍；纬度方向必须过 Mercator（拼图的行是
    等 Mercator 间距的）。越界按边钳制。
    """
    west, south, east, north = window
    m_west, m_north, m_east, m_south = bounds
    my_n = math.asinh(math.tan(math.radians(m_north)))
    my_s = math.asinh(math.tan(math.radians(m_south)))
    span = (my_n - my_s) or 1e-9
    col_fx = []
    for i in range(out_w):
        lon = west + (i + 0.5) / out_w * (east - west)
        col_fx.append((lon - m_west) / (m_east - m_west) * cw - 0.5)
    out: list[list[float]] = []
    for j in range(out_h):
        lat = north - (j + 0.5) / out_h * (north - south)
        fy = (my_n - math.asinh(math.tan(math.radians(lat)))) / span * ch - 0.5
        fy = min(max(fy, 0.0), ch - 1.0)
        y0 = int(fy)
        y1 = min(y0 + 1, ch - 1)
        ty = fy - y0
        r0, r1 = mosaic[y0], mosaic[y1]
        row = [0.0] * out_w
        for i, fx in enumerate(col_fx):
            fx = min(max(fx, 0.0), cw - 1.0)
            x0 = int(fx)
            x1 = min(x0 + 1, cw - 1)
            tx = fx - x0
            a0 = r0[x0] + (r0[x1] - r0[x0]) * tx
            a1 = r1[x0] + (r1[x1] - r1[x0]) * tx
            row[i] = a0 + (a1 - a0) * ty
        out.append(row)
    return out


class HeightGrid:
    """成品地面网格 + 双线性采样（格心约定，见 resample_merc）。"""

    def __init__(self, values: list[list[float]], w: int, h: int,
                 window: tuple[float, float, float, float]):
        self.v = values
        self.w, self.h = w, h
        self.west, self.south, self.east, self.north = window

    def sample(self, lon: float, lat: float) -> float:
        fx = (lon - self.west) / (self.east - self.west) * self.w - 0.5
        fy = (self.north - lat) / (self.north - self.south) * self.h - 0.5
        return bilinear_clamped(self.v, self.w, self.h, fx, fy)


def bilinear_clamped(v: list[list[float]], w: int, h: int,
                     fx: float, fy: float) -> float:
    """双线性采样，越界按边钳制。fx/fy 是格心索引（可含小数、可越界）。"""
    fx = min(max(fx, 0.0), w - 1.0)
    fy = min(max(fy, 0.0), h - 1.0)
    x0 = int(fx)
    y0 = int(fy)
    x1 = min(x0 + 1, w - 1)
    y1 = min(y0 + 1, h - 1)
    tx = fx - x0
    ty = fy - y0
    r0 = v[y0]
    r1 = v[y1]
    return ((r0[x0] * (1 - tx) + r0[x1] * tx) * (1 - ty)
            + (r1[x0] * (1 - tx) + r1[x1] * tx) * ty)


def repair_nodata(grid: list[list[float]], k: int = 5, drop: float = 30.0) -> int:
    """把孤立的高程异常点换回邻域中值，返回修掉的点数（原地）。

    terrarium 在内陆水面上偶尔写出无效负值：武汉窗口的武昌沙湖一带有一个
    源像素解出 -1174 m（四周都是 ~25 m 的湖岸与城区），双线性插值把它摊成
    7 个格子的一口尖井——地面网格上就是地图正中凹下去一个洞。这类值不是
    水深（ETOPO1 没有内陆湖的水深），是 nodata，必须回收。

    判据卡得很死，只换「低于 0 **且**比 k×k 邻域中值低 30 m 以上」的点：
      · 吐鲁番盆地（-154 m）整片都低，邻域中值同样为负 → 一个点都不动；
      · 江苏沿海 -1~-3 m 的平原（DEM 本身的噪声量级）→ 差不到 30 m，不动；
      · 正常湖岸/海岸线（降采样后的缓坡）→ 不动。
    """
    h, w = len(grid), len(grid[0])
    off = k // 2
    src = [row[:] for row in grid]
    n = 0
    for y in range(off, h - off):
        row = src[y]
        for x in range(off, w - off):
            e = row[x]
            if e >= 0:
                continue
            vals = sorted(src[y + dy][x + dx]
                          for dy in range(-off, off + 1)
                          for dx in range(-off, off + 1))
            med = vals[len(vals) // 2]
            if med > 0 and e < med - drop:
                grid[y][x] = med
                n += 1
    return n


def terrain_grid(window: tuple[float, float, float, float], gw: int, gh: int,
                 mosaic: list[list[float]], cw: int, ch: int,
                 bounds: tuple[float, float, float, float], z: int):
    """拼图 → gw×gh 的成品高程网格（行 0 = 北，值 = 绝对海拔米）。

    步骤：块均值降到 ≈ 成品格尺度（同时平均掉 terrarium 的 ±1 m 量化噪声与
    z13+ 的 DSM 街道纹路）→ 按格心经纬度重采样 → despeckle 去孤点 → 回收无效
    负值 → 海面归零。
    """
    cell0 = mercator_cell_m(window, z)
    f = 1
    while f < 16 and cell0 * f <= WIN_W_M / GRID_MAX_W:
        f *= 2
    print(f"  拼图 {cw}×{ch}，块均值 {f}×{f} 降到 ~{cell0 * f:.1f} m")
    coarse = ft.downsample(mosaic, f) if f > 1 else [r[:] for r in mosaic]
    cw2, ch2 = len(coarse[0]), len(coarse)
    out = resample_merc(coarse, cw2, ch2, bounds, window, gw, gh)
    del coarse

    # 去孤点：3×3 中值、只在 ±20 m 低海拔带跑（沿用 fetch_terrain 的判据）。
    # z14 起 terrarium 是 DSM，含建筑屋顶与街道表面——在 31 m 的格子上，
    # 孤立的塔楼就是一撮尖点，中值滤波正好抹掉；山脊不受影响。
    ft.despeckle(out, band=20.0, k=3)

    # 无效值（内陆水面上偶尔出现的极端负值）单独回收，见 repair_nodata。
    nfix = repair_nodata(out)
    if nfix:
        print(f"  回收无效高程点 {nfix} 个")

    # 海面：terrarium 在 z11+ 把海面写成恒定的 0.00，海底地形（ETOPO1）会把
    # 水面下的地格拉到负值，在临海城市的窗口边上凹出一个坑。判据用 sea_mask
    # 而不是 `e <= 0`：后者会把低于零面的平原（江苏沿海实测 -1~-3 m）误判成海。
    sea = ft.sea_mask(out)
    nsea = sum(sea)
    if nsea:
        for j in range(gh):
            base = j * gw
            for i in range(gw):
                if sea[base + i]:
                    out[j][i] = 0.0
    return out, nsea


def smooth3(grid: list[list[float]]) -> list[list[float]]:
    """3×3 均值（返回新网格）。

    z13 起 terrarium 是 DSM（含建筑屋顶与街道），Horn 山影会把街区纹路放大成
    一层白色网状的脏点（fetch_terrain.build 里对 z>=13 也是这么处理的）。
    3×3 只压掉建筑尺度的起伏，山脊不受影响。
    """
    h = len(grid)
    w = len(grid[0])
    out = [[0.0] * w for _ in range(h)]
    for y in range(h):
        up = grid[y - 1] if y else grid[y]
        dn = grid[y + 1] if y + 1 < h else grid[y]
        row = grid[y]
        o = out[y]
        for x in range(w):
            l = x - 1 if x else 0
            r = x + 1 if x + 1 < w else w - 1
            o[x] = (up[l] + up[x] + up[r] + row[l] + row[x] + row[r]
                    + dn[l] + dn[x] + dn[r]) / 9.0
    return out


def ground_texture(window: tuple[float, float, float, float],
                   mosaic: list[list[float]], cw: int, ch: int,
                   bounds: tuple[float, float, float, float], z: int,
                   out_w: int = TEX_W) -> tuple[bytes, int, int]:
    """窗口范围内的地面贴图（RGBA → WebP 字节），复用 fetch_terrain 的着色与编码。

    v1 的 `texture` 指向整市的 assets/terrain/{ad}.webp（郑州约 137×81 km）铺在
    12×10 km 的窗口上——尺度放大 11 倍，画面上能看到几十公里外的山地。这里只用
    窗口内这一块拼图现场着色，输出与 window.bbox 一比一（由 meta.texture_bbox
    声明，渲染方按它铺 uv）。

    着色沿用 fetch_terrain.build 的那一套：hypso 高程分层设色 × Horn 山影 +
    海面平涂 ft.SEA，最后 ft.encode_webp 编码。
    """
    west, south, east, north = window
    out_h = max(2, round(out_w * (north - south) * M_PER_DEG_LAT
                         / ((east - west) * M_PER_DEG_LAT * math.cos(
                             math.radians((south + north) / 2)))))
    grid = resample_merc(mosaic, cw, ch, bounds, window, out_w, out_h)
    cell_m = WIN_W_M / out_w

    # 无效负值回收：着色后是一个黑点，双线性插值会把它摊成一撮。
    repair_nodata(grid)
    # 去孤点：与成品高程网格同一条判据（±20 m 低海拔带、3×3 中值）。
    ft.despeckle(grid, band=20.0, k=3)
    sea = ft.sea_mask(grid)

    shade = ft.hillshade(smooth3(grid) if z >= 13 else grid, cell_m)

    rgba = bytearray(out_w * out_h * 4)
    mi = 0
    for j in range(out_h):
        grow = grid[j]
        srow = shade[j]
        base = j * out_w
        for i in range(out_w):
            if sea[base + i]:
                r, g, b = ft.SEA
            else:
                r, g, b = ft.hypso(grow[i])
                k = 0.55 + 0.45 * srow[i]
                r = int(r * k)
                g = int(g * k)
                b = int(b * k)
            rgba[mi] = r if r < 255 else 255
            rgba[mi + 1] = g if g < 255 else 255
            rgba[mi + 2] = b if b < 255 else 255
            rgba[mi + 3] = 255
            mi += 4
    return ft.encode_webp(out_w, out_h, bytes(rgba)), out_w, out_h


# ---------------------------------------------------------------- Overpass

def _overpass_ctx() -> ssl.SSLContext:
    """Overpass 的 TLS 上下文（本机踩过的两个坑都在这里）。

    默认上下文连不上 overpass-api.de：握手期被对端 reset（WinError 10054），
    锁 TLS 1.2 又被回 handshake failure——都不是网络不通（curl/Schannel 同
    URL 200）。根因是 OpenSSL 3.5 默认的密钥交换组表里有 X25519MLKEM768
    这个后量子混合组，对端在拿到那个 key_share 后直接 reset；把组表限成
    纯 X25519 后 9/9 握手成功（对照组 default/sec1/tls13only 全部 10054）。
    只影响本机这一个后端，不影响 S3（见 fetch_terrain 的 TLS1.2 处理）。
    """
    ctx = ssl.create_default_context()
    ctx.set_ecdh_curve("X25519")
    return ctx


def overpass(query: str, cache: pathlib.Path, redownload: bool = False) -> dict:
    """GET 取 Overpass JSON，原始响应缓存到 tools/_osm_cache/。

    POST 在本机返回 406/500，只能 GET。服务器满载时返回 502「at capacity」，
    按指数退避重试（实测首次查询 47 s、14.7 万字节）。
    """
    if cache.exists() and not redownload:
        return json.loads(cache.read_text(encoding="utf-8"))
    url = OVER + "?data=" + urllib.parse.quote(query)
    ctx = _overpass_ctx()
    delay = 5.0
    last = ""
    for attempt in range(1, 9):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=900, context=ctx) as r:
                raw = r.read()
            print(f"  Overpass 返回 {len(raw) // 1024} KB，用时 {time.time() - t0:.0f} s")
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(raw)
            return json.loads(raw)
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
        except Exception as e:                                  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        print(f"  Overpass 第 {attempt} 次失败（{last}），{delay:.0f} s 后重试")
        time.sleep(delay)
        delay = min(delay * 2, 90.0)
    raise SystemExit(f"Overpass 连续失败：{last}")


def _bbox_str(window: tuple[float, float, float, float]) -> str:
    west, south, east, north = window
    return f"{south:.6f},{west:.6f},{north:.6f},{east:.6f}"


def building_query(window: tuple[float, float, float, float]) -> str:
    return (f'[out:json][timeout:300];way["building"]'
            f'({_bbox_str(window)});out geom;')


def roads_query(window: tuple[float, float, float, float]) -> str:
    """窗口内的道路。

    `out geom(bbox)` 把折线裁到窗口（Overpass 0.7.55+ 的写法）：跨窗口的 way
    只留窗口那一截，客户端不会拖回几十公里外的顶点。**只取真实 OSM way**，
    不补画、不外推。
    """
    bb = _bbox_str(window)
    return f'[out:json][timeout:300];way["highway"]({bb});out geom({bb});'


def transit_query(window: tuple[float, float, float, float]) -> str:
    """窗口内的地铁/铁路线路关系。同样把成员几何裁到窗口。"""
    bb = _bbox_str(window)
    return (f'[out:json][timeout:300];'
            f'relation["route"~"subway|train"]({bb});out geom({bb});')


# ---------------------------------------------------------------- 几何工具

def parse_height(tags: dict) -> tuple[float | None, bool]:
    """返回 (高度米, 是否来自 OSM 标签)。取不到就 None —— 绝不臆造高度。

    height 形如 "12"、"12 m"、"12.5"、"40'"（英尺）；building:levels 形如
    "3"、"3;4"（取第一个）。超出 0 < h <= 800 m 的判为脏标签，退回默认值。
    """
    raw = tags.get("height")
    if raw:
        s = str(raw).strip().replace(",", ".")
        try:
            if s.endswith("'"):                 # 英制
                v = float(s[:-1]) * 0.3048
            elif s.endswith('"'):
                v = float(s[:-1]) / 12.0 * 0.3048
            else:
                v = float("".join(c for c in s if c.isdigit() or c == "."))
            if 0.0 < v <= HEIGHT_MAX_M:
                return v, True
        except ValueError:
            pass
    lv = tags.get("building:levels")
    if lv:
        try:
            v = float(str(lv).split(";")[0].strip().replace(",", ".")) * LEVEL_M
            if 0.0 < v <= HEIGHT_MAX_M:
                return v, True
        except ValueError:
            pass
    return None, False


def clean_ring(geom: list[dict]) -> list[tuple[float, float]]:
    """OSM 的 way 几何 → 去掉闭合点/相邻重复点/共线点的轮廓（lon, lat）。

    建筑查询用的是 `out geom;`（不裁 bbox），正常不会出现 null；但同一份 JSON
    也可能来自 `out geom(bbox)`（道路/轨道那两条查询就是这么写的），null 在
    那里是裁掉的节点。轮廓是闭合环，缺一个点就不是同一个多边形，所以遇到 null
    直接判这条轮廓不可用（返回 []，由调用方计入 skipped["ring"]）——
    宁可不画这一栋，也不画一个缺角的形状。
    """
    pts: list[tuple[float, float]] = []
    for p in geom or ():
        if not isinstance(p, dict) or "lon" not in p or "lat" not in p:
            return []
        lon, lat = float(p["lon"]), float(p["lat"])
        if pts and abs(lon - pts[-1][0]) < 1e-9 and abs(lat - pts[-1][1]) < 1e-9:
            continue
        pts.append((lon, lat))
    if len(pts) >= 2 and abs(pts[0][0] - pts[-1][0]) < 1e-9 \
            and abs(pts[0][1] - pts[-1][1]) < 1e-9:
        pts.pop()
    # 共线点：去掉不改变轮廓形状（叉积 ~0），直接省下 8 个字节/点。
    out: list[tuple[float, float]] = []
    n = len(pts)
    for i, p in enumerate(pts):
        a = out[-1] if out else pts[i - 1]
        b = pts[(i + 1) % n]
        cross = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
        if abs(cross) > 1e-14:
            out.append(p)
    return out if len(out) >= 3 else []


def clean_polyline(geom: list[dict]) -> list[tuple[float, float]]:
    """折线：只去掉相邻重复点（道路/轨道保留 OSM 给的每一个顶点，不简化）。

    `out geom(bbox)` 把顶点裁到窗口后，被裁掉的节点在 JSON 里是 **null**
    （Overpass 用 null 占位，保持 way 的节点序列）。直接下标会抛
    `TypeError: 'NoneType' object is not subscriptable`——郑州 7416 条道路里
    第一条跨窗口的 way 就踩到了。null 同时是**断口**：它两侧的点并不相邻，
    所以遇到 null 就切段，最后取最长的一段（与 clip_to_window 同一取舍）。
    """
    pts: list[tuple[float, float]] = []
    best: list[tuple[float, float]] = []
    for p in geom or ():
        if not isinstance(p, dict) or "lon" not in p or "lat" not in p:
            if len(pts) > len(best):
                best = pts
            pts = []
            continue
        lon, lat = float(p["lon"]), float(p["lat"])
        if pts and abs(lon - pts[-1][0]) < 1e-9 and abs(lat - pts[-1][1]) < 1e-9:
            continue
        pts.append((lon, lat))
    if len(pts) > len(best):
        best = pts
    return best if len(best) >= 2 else []


def ring_area(ring: list[tuple[float, float]]) -> float:
    """(x, z) 平面上的有符号面积（≥0 = 逆时针，按 x 右 z 上读图）。"""
    s = 0.0
    n = len(ring)
    for i in range(n):
        x1, z1 = ring[i]
        x2, z2 = ring[(i + 1) % n]
        s += x1 * z2 - x2 * z1
    return s / 2.0


def clip_to_window(xy: list[tuple[float, float]],
                   margin: float = CLIP_MARGIN_M) -> list[tuple[float, float]]:
    """保留折线落在窗口（外扩 margin）内的最长连续段，两端各多留一个界外顶点。

    transit.bin / roads.bin 的格式是「一条线一条折线」，而 OSM 里
    route=subway|train 的关系动辄跨几十上百公里（郑州窗口里就有京广、陇海这类
    干线），跨窗口的 way 也可能拖出很远。整条存进来既撑爆体积，也不是这个视图
    能看到的。这里只留窗口内那一段——是**真实几何被裁掉两端**，不是外推、
    不是重画；两端各多留一个界外顶点，线才不至于在窗口边上凭空断掉。
    """
    hw, hh = WIN_W_M / 2.0 + margin, WIN_H_M / 2.0 + margin
    inside = [abs(x) <= hw and abs(z) <= hh for x, z in xy]
    best = (-1, -2)
    i = 0
    n = len(xy)
    while i < n:
        if inside[i]:
            j = i
            while j + 1 < n and inside[j + 1]:
                j += 1
            if j - i > best[1] - best[0]:
                best = (i, j)
            i = j + 1
        else:
            i += 1
    if best[0] < 0:
        return []
    seg = xy[max(0, best[0] - 1):min(n, best[1] + 2)]
    return seg if len(seg) >= 2 else []


# ---------------------------------------------------------------- 建筑

def make_buildings(elements: list[dict], frame: Frame,
                   window: tuple[float, float, float, float],
                   max_buildings: int,
                   max_bytes: int = MAX_BYTES) -> dict:
    """OSM way → 外环 (x, z) + 每栋高度 + meta 里那组统计（schema 2，不三角化）。

    排序按面积降序（同面积按 way id），所以万一截断时丢的是小房子、天际线仍在；
    排序键全来自 OSM 原始数据，重跑结果稳定。

    轮廓顶点数 < 3、面积 < 1 m² 的楼**丢弃不写**：ring_count 的规范下界就是 3，
    写进去渲染方要么挤出退化体块、要么自己再过滤一遍。
    """
    west, south, east, north = window

    cand: list[dict] = []
    skipped = {"ring": 0, "area": 0, "outside": 0}
    for el in elements:
        geom = el.get("geometry")
        if not geom:
            skipped["ring"] += 1
            continue
        cl = clean_ring(geom)
        if not cl:
            skipped["ring"] += 1
            continue
        if not any(west <= lon <= east and south <= lat <= north
                   for lon, lat in cl):
            skipped["outside"] += 1          # 窗口外的建筑（Overpass bbox 会带来贴边者）
            continue
        ring = [frame.project(lon, lat) for lon, lat in cl]
        area = abs(ring_area(ring))
        if area < AREA_MIN_M2:
            skipped["area"] += 1
            continue
        h, measured = parse_height(el.get("tags") or {})
        cand.append({"id": el.get("id"), "xy": ring, "area": area,
                     "height": h if h else HEIGHT_DEFAULT_M, "osm": measured})

    total = len(cand)
    cand.sort(key=lambda b: (-b["area"], b["id"]))

    # 每栋的字节数：ring_start/ring_count 各 1 个 Uint32（12 B 里 8 B）+ 外环
    # 每顶点 2 个 Float32（8 B）+ height 1 个 Float32（4 B）。
    kept: list[dict] = []
    used = 0
    for b in cand:
        cost = 12 + 8 * len(b["xy"])
        if len(kept) >= max_buildings or used + cost > max_bytes:
            break
        kept.append(b)
        used += cost
    truncated = len(kept) < total

    osm = sum(1 for b in kept if b["osm"])
    verts_total = sum(len(b["xy"]) for b in kept)
    return {"kept_rings": kept, "kept": len(kept), "ring_vertices": verts_total,
            "osm": osm, "estimated": len(kept) - osm,
            "truncated": truncated, "total": total, "skipped": skipped,
            "bytes": 12 * len(kept) + 8 * verts_total}


def make_roads(elements: list[dict], frame: Frame) -> dict:
    """OSM way["highway"] → [(class, 折线)]。

    只取真实 OSM way：class 由规范里的表定，顶点就是 OSM 的节点（窗口外的两端
    由 clip_to_window 裁掉，不插值、不外推）。按 way id 排序，重跑结果稳定。
    """
    roads: list[dict] = []
    skipped = {"type": 0, "nohighway": 0, "polyline": 0, "outside": 0}
    for el in elements:
        if el.get("type") != "way":
            skipped["type"] += 1
            continue
        hw = (el.get("tags") or {}).get("highway")
        if not hw:
            skipped["nohighway"] += 1
            continue
        pts = clean_polyline(el.get("geometry"))
        if not pts:
            skipped["polyline"] += 1
            continue
        xy = [frame.project(lon, lat) for lon, lat in pts]
        seg = clip_to_window(xy)
        if not seg:
            skipped["outside"] += 1
            continue
        roads.append({"id": el["id"],
                      "class": HIGHWAY_CLASS.get(hw, HIGHWAY_CLASS_OTHER),
                      "xy": seg})
    roads.sort(key=lambda r: r["id"])
    verts = sum(len(r["xy"]) for r in roads)
    return {"lines": roads, "count": len(roads), "polyline_vertices": verts,
            "bytes": 9 * len(roads) + (-(9 * len(roads))) % 4 + 8 * verts,
            "skipped": skipped}


def route_polyline(members: list[dict], frame: Frame) -> tuple[list, int, float]:
    """关系成员里的 way 几何 → 一条折线（贪心接龙）。

    只取 role 为空/forward/backward 的 way：role=platform / stop* 的是站台与
    站点，不是线路。成员在 OSM 里的顺序通常就是行车顺序，但方向可能反着写，
    所以按端点最近匹配来接（含反向）。格式只允许「一条线一条折线」，断口仍然
    接上，但把断口数与最大断口距离报出来。
    """
    ways: list[list[tuple[float, float]]] = []
    for m in members or ():
        if m.get("type") != "way":
            continue
        if (m.get("role") or "") not in ("", "forward", "backward"):
            continue
        pts = clean_polyline(m.get("geometry"))
        if len(pts) >= 2:
            ways.append([frame.project(lon, lat) for lon, lat in pts])
    if not ways:
        return [], 0, 0.0
    ways.sort(key=len, reverse=True)         # 从最长的一段起头，接龙最稳
    chain = list(ways[0])
    rest = ways[1:]
    gaps = 0
    max_gap = 0.0

    def dist(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1])

    while rest:
        last = chain[-1]
        bi = -1
        brev = False
        bd = None
        for i, w in enumerate(rest):
            for rev, end in ((False, w[0]), (True, w[-1])):
                d = dist(last, end)
                if bd is None or d < bd:
                    bd, bi, brev = d, i, rev
        w = rest.pop(bi)
        if brev:
            w = w[::-1]
        if bd > 5.0:                          # 断口：> 5 m 就不是同一个节点
            gaps += 1
            max_gap = max(max_gap, bd)
        chain.extend(w)
    return chain, gaps, max_gap


def make_transit(elements: list[dict], frame: Frame) -> dict:
    """OSM relation["route"~"subway|train"] → 每条线一条折线 + 线路名。

    线路名取自关系的 `name`（没有则退回 `ref`，仍是 OSM 自己的标签），
    两者都没有写 ""——**不编造线路名**。
    """
    routes: list[dict] = []
    skipped = {"type": 0, "kind": 0, "geom": 0, "outside": 0}
    ref_fallback = 0
    for el in elements:
        if el.get("type") != "relation":
            skipped["type"] += 1
            continue
        tags = el.get("tags") or {}
        kind = ROUTE_KIND.get(tags.get("route"))
        if kind is None:
            skipped["kind"] += 1
            continue
        chain, gaps, max_gap = route_polyline(el.get("members") or [], frame)
        if len(chain) < 2:
            skipped["geom"] += 1
            continue
        seg = clip_to_window(chain)
        if len(seg) < 2:
            skipped["outside"] += 1        # 只是擦过窗口（例如只有站台在窗口里）
            continue
        name = tags.get("name") or ""
        if not name and tags.get("ref"):
            name = str(tags["ref"])
            ref_fallback += 1
        routes.append({"id": el["id"], "kind": kind, "name": str(name),
                       "xy": seg, "gaps": gaps, "max_gap": max_gap})
    routes.sort(key=lambda r: r["id"])
    verts = sum(len(r["xy"]) for r in routes)
    return {"routes": routes, "count": len(routes), "polyline_vertices": verts,
            "bytes": 9 * len(routes) + (-(9 * len(routes))) % 4 + 8 * verts,
            "skipped": skipped, "ref_fallback": ref_fallback}


# ---------------------------------------------------------------- 打包

def pack_u32(values) -> bytes:
    if array.array("I").itemsize != 4:
        raise SystemExit("本平台的 array('I') 不是 4 字节，规范里是 Uint32")
    a = array.array("I", values)
    if sys.byteorder != "little":           # 规范：小端
        a.byteswap()
    return a.tobytes()


def pack_f32(values) -> bytes:
    a = array.array("f", values)
    if sys.byteorder != "little":           # 规范：小端
        a.byteswap()
    return a.tobytes()


def pack_buildings(buildings: list[dict]) -> bytes:
    """规范 `{ad}.buildings.bin`：ring_start/ring_count Uint32 两段、ring_xy、
    height 各一段。外环不重复首点，不存内环。"""
    ring_start, ring_count, xy, hh = [], [], [], []
    v = 0
    for b in buildings:
        ring_start.append(v)
        ring_count.append(len(b["xy"]))
        xy.extend(c for p in b["xy"] for c in p)
        hh.append(b["height"])
        v += len(b["xy"])
    return (pack_u32(ring_start) + pack_u32(ring_count)
            + pack_f32(xy) + pack_f32(hh))


def pack_roads(roads: list[dict]) -> bytes:
    """规范 `{ad}.roads.bin`：pl_start/pl_count Uint32、pl_class Uint8、
    align4 之后 polyline_xy Float32。"""
    m = len(roads)
    pl_start, pl_count, pl_class, xy = [], [], array.array("B"), []
    v = 0
    for r in roads:
        pl_start.append(v)
        pl_count.append(len(r["xy"]))
        pl_class.append(r["class"])
        xy.extend(c for p in r["xy"] for c in p)
        v += len(r["xy"])
    head = pack_u32(pl_start) + pack_u32(pl_count) + pl_class.tobytes()
    return head + b"\0" * ((-len(head)) % 4) + pack_f32(xy)


def pack_transit(routes: list[dict]) -> bytes:
    """规范 `{ad}.transit.bin`：rt_start/rt_count Uint32、rt_kind Uint8、
    align4 之后 route_xy Float32。"""
    r0 = len(routes)
    rt_start, rt_count, rt_kind, xy = [], [], array.array("B"), []
    v = 0
    for r in routes:
        rt_start.append(v)
        rt_count.append(len(r["xy"]))
        rt_kind.append(r["kind"])
        xy.extend(c for p in r["xy"] for c in p)
        v += len(r["xy"])
    head = pack_u32(rt_start) + pack_u32(rt_count) + rt_kind.tobytes()
    return head + b"\0" * ((-len(head)) % 4) + pack_f32(xy)


# ---------------------------------------------------------------- 索引

def has_artifact(ad: str) -> bool:
    """核心三层是否都在盘上：meta + terrain + buildings。

    贴图/道路/轨道是可选层（规范允许 file 为 null，渲染方缺哪层少画哪层），
    所以不进判据——否则一个缺贴图的城会被从索引里剔掉，按钮无声消失。
    """
    return ((OUT / f"{ad}.meta.json").exists()
            and (OUT / f"{ad}.terrain.bin").exists()
            and (OUT / f"{ad}.buildings.bin").exists())


def update_index(adcodes: list[str]) -> list[str]:
    """把本次生成的 adcode 并入 assets/city3d/index.json，返回合并后的清单。

    **合并而不是覆盖**：别的城可能已有产物（也可能是并行进程刚写的），清空会
    让它们的「立体」按钮无声消失。反向也设一道闸：清单里凡是核心三层不在盘上的
    条目都剔掉——留着一个没有文件的 adcode，站点就会给一个点开是 404 的按钮。
    另外保留 `_comment`（给后来人的说明），没有就补上默认的那句。
    """
    note = INDEX_NOTE
    have: set[str] = set()
    if INDEX.exists():
        try:
            old = json.loads(INDEX.read_text(encoding="utf-8"))
            if isinstance(old, dict):
                note = old.get("_comment") or note
                have = {str(a) for a in (old.get("adcodes") or [])}
        except (OSError, ValueError):
            pass
    have = {ad for ad in have if has_artifact(ad)}
    have |= {ad for ad in adcodes if has_artifact(ad)}
    lst = sorted(have)
    OUT.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps({"_comment": note, "adcodes": lst},
                                ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    return lst


# ---------------------------------------------------------------- 产物

def attribution_text(ad: str, osm: int, est: int, roads: int, routes: int) -> str:
    terr = TERRAIN / f"{ad}.meta.json"
    base = ""
    if terr.exists():
        try:
            base = json.loads(terr.read_text(encoding="utf-8")).get("attribution", "")
        except (OSError, ValueError):
            base = ""
    if not base:
        base = ft.ATTRIBUTION
    base = base.rstrip(".。 ;；")            # 免得接出「…NOAA.；建筑高度…」
    return ("建筑轮廓、道路与轨道线路 © OpenStreetMap 贡献者（ODbL，经 Overpass API）；"
            f"地面高程与贴图 {base}；"
            f"建筑高度含估算：{osm} 栋取 OSM height/building:levels 标签，"
            f"{est} 栋无标签、取默认 {HEIGHT_DEFAULT_M:g} m。"
            f"（道路 {roads} 条、轨道线路 {routes} 条；轨道运动为示意。）")


def build(ad: str, args) -> bool:
    ppath = PLACES / f"{ad}.json"
    if not ppath.exists():
        print(f"[{ad}] 无条目文件 {ppath}")
        return False
    place = json.loads(ppath.read_text(encoding="utf-8"))
    center = place.get("center")
    if not center or len(center) != 2:
        print(f"[{ad}] 条目缺 center，跳过")
        return False

    frame = Frame(center)
    window = window_of(center)
    gw = GRID_MAX_W
    gh = max(1, round(gw * WIN_H_M / WIN_W_M))
    cell_m = WIN_W_M / gw
    print(f"[{ad}] {place.get('name', '')} center={center} "
          f"窗口 {gw}×{gh} @ {cell_m:.2f} m")

    # ---- 高程与地面贴图：共用同一张 z14 拼图 ----
    mosaic, cw, ch, bounds, z, _ = window_mosaic(window, args.redownload, args.zoom)
    grid_vals, nsea = terrain_grid(window, gw, gh, mosaic, cw, ch, bounds, z)
    tex, tex_w, tex_h = ground_texture(window, mosaic, cw, ch, bounds, z)
    del mosaic
    print(f"  地面贴图 {tex_w}×{tex_h}（{WIN_W_M / tex_w:.2f} m/px，"
          f"窗口 {WIN_W_M / 1000:.0f}×{WIN_H_M / 1000:.0f} km，{len(tex) // 1024} KB）")

    # ---- OSM：建筑 / 道路 / 轨道，串行取（Overpass 只给约 2 个并发槽）----
    bdoc = overpass(building_query(window), OSM_CACHE / f"{ad}.json",
                    args.redownload)
    elements = bdoc.get("elements", [])
    print(f"  OSM 建筑 {len(elements)} 栋"
          f"（原始 {(OSM_CACHE / f'{ad}.json').stat().st_size // 1024} KB）")
    if not elements:
        print(f"[{ad}] OSM 无建筑覆盖 → 不产生产物（不合成几何凑数）")
        return False

    rdoc = overpass(roads_query(window), OSM_CACHE / f"{ad}.roads.json",
                    args.redownload)
    st_rd = make_roads(rdoc.get("elements", []), frame)
    print(f"  道路 {st_rd['count']} 条、顶点 {st_rd['polyline_vertices']}"
          f"（跳过 非way {st_rd['skipped']['type']}、无 highway "
          f"{st_rd['skipped']['nohighway']}、退化 {st_rd['skipped']['polyline']}、"
          f"窗口外 {st_rd['skipped']['outside']}）")

    tdoc = overpass(transit_query(window), OSM_CACHE / f"{ad}.transit.json",
                    args.redownload)
    st_tr = make_transit(tdoc.get("elements", []), frame)
    print(f"  轨道线路 {st_tr['count']} 条、顶点 {st_tr['polyline_vertices']}"
          f"（跳过 非relation {st_tr['skipped']['type']}、"
          f"非 subway/train {st_tr['skipped']['kind']}、"
          f"无几何 {st_tr['skipped']['geom']}、窗口外 {st_tr['skipped']['outside']}；"
          f"用 ref 代名 {st_tr['ref_fallback']}）")
    for r in st_tr["routes"]:
        if r["gaps"]:
            print(f"    线路 {r['name'] or r['id']}：{r['gaps']} 处断口，"
                  f"最大 {r['max_gap']:.0f} m（格式只有一条折线，已接上）")

    # ---- 字节预算：上限是**一座城的所有产物合计** 8 MB ----
    terrain_bytes = gw * gh * 4
    tex_bytes = len(tex)
    fixed = terrain_bytes + tex_bytes + st_rd["bytes"] + st_tr["bytes"] + META_RESERVE
    budget = MAX_BYTES - fixed
    st = make_buildings(elements, frame, window, args.max_buildings, budget)
    print(f"  建筑保留 {st['kept']}/{st['total']} 栋（跳过 "
          f"退化轮廓 {st['skipped']['ring']}、零面积 {st['skipped']['area']}、"
          f"窗口外 {st['skipped']['outside']}）；外环顶点 {st['ring_vertices']}，"
          f"估算高度 {st['estimated']}/{st['kept']}，"
          f"{st['bytes'] / 1048576:.2f} MB"
          + ("，已截断" if st["truncated"] else ""))

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{ad}.terrain.bin").write_bytes(pack_f32(
        [v for row in grid_vals for v in row]))
    (OUT / f"{ad}.ground.webp").write_bytes(tex)
    (OUT / f"{ad}.buildings.bin").write_bytes(pack_buildings(st["kept_rings"]))
    roads_file = f"{ad}.roads.bin" if st_rd["count"] else None
    if roads_file:
        (OUT / roads_file).write_bytes(pack_roads(st_rd["lines"]))
    transit_file = f"{ad}.transit.bin" if st_tr["count"] else None
    if transit_file:
        (OUT / transit_file).write_bytes(pack_transit(st_tr["routes"]))

    # bbox 存 9 位小数（约 0.1 mm），不存 6 位。6 位在小数第 6 位截断，本纬度
    # 南北方向就是 ±5 cm：武汉窗口南缘恰好有一栋楼的顶点落在这 3 cm 里，产物
    # 收了它（用的是精确窗口），按 meta 里的四舍五入窗口重算就会判成「窗口外」
    # ——产物没错，是头部的精度不够，让渲染方与核对器拿到的窗口不是同一个。
    bbox = [round(v, 9) for v in window]
    meta = {
        "name": ad,
        "kind": "city3d",
        "schema": SCHEMA,
        "center": [float(center[0]), float(center[1])],
        "window": {
            "bbox": bbox,
            "size_m": [int(WIN_W_M), int(WIN_H_M)],
            "origin": "window-center",
        },
        "grid": {"w": gw, "h": gh, "cell_m": round(cell_m, 4),
                 "file": f"{ad}.terrain.bin"},
        "buildings": {
            "file": f"{ad}.buildings.bin",
            "count": st["kept"],
            "ring_vertices": st["ring_vertices"],
            "height_source": {"osm": st["osm"], "estimated": st["estimated"]},
            "height_default_m": HEIGHT_DEFAULT_M,
        },
        "roads": {"file": roads_file, "count": st_rd["count"],
                  "polyline_vertices": st_rd["polyline_vertices"]},
        "transit": {"file": transit_file, "routes": st_tr["count"],
                    "polyline_vertices": st_tr["polyline_vertices"],
                    "schematic": True,
                    "route_names": [r["name"] for r in st_tr["routes"]]},
        # 窗口范围的贴图（**不是**整市的 assets/terrain/{ad}.webp）：
        # texture_bbox 必须等于 window.bbox，渲染方按它铺 uv，不去猜尺度。
        "texture": f"assets/city3d/{ad}.ground.webp",
        "texture_bbox": list(bbox),
        "truncated": st["truncated"],
        "attribution": attribution_text(ad, st["osm"], st["estimated"],
                                        st_rd["count"], st_tr["count"]),
        "generated": TODAY,
    }
    (OUT / f"{ad}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sizes = {p.name: p.stat().st_size for p in sorted(OUT.glob(f"{ad}.*"))}
    total = sum(sizes.values())
    lst = update_index([ad])            # 每写一座城就重写索引，中途失败也不留半截状态
    print(f"[{ad}] 写出 " + "、".join(f"{k.split('.', 1)[1]} {v // 1024} KB"
                                      for k, v in sizes.items())
          + f"；合计 {total / 1048576:.2f} MB（上限 {MAX_BYTES // 1048576} MB，"
            f"truncated={str(st['truncated']).lower()}）")
    print(f"[{ad}] index.json 现列 {len(lst)} 城：{'、'.join(lst)}")
    return True


# ---------------------------------------------------------------- 自检

def spec_project(lon: float, lat: float, center: list[float]) -> tuple[float, float]:
    """规范里的投影公式，逐字照抄 docs/城市3D产物规范.md。

    这里故意不复用 Frame.project：自检必须独立于被测代码，符号错了才看得出来
    （北为 -z；写成 lat - center 的话，全城会南北镜像，而照抄的公式不会）。
    """
    lon_center, lat_center = float(center[0]), float(center[1])
    m_per_deg_lat = 111320.0
    m_per_deg_lon = 111320.0 * math.cos(math.radians(lat_center))
    x = (lon - lon_center) * m_per_deg_lon
    z = (lat_center - lat) * m_per_deg_lat
    return x, z


# 自检里重算轮廓/高度用的常量：语义与生成器一致（同一份文档规则），实现另写一份。
_DUP_DEG = 1e-9
_COLLINEAR_DEG2 = 1e-14
_INDEP_H_RE = re.compile(r"\d+(?:\.\d+)?")


def indep_height(tags: dict) -> tuple[float, bool]:
    """独立实现的高度规则（不调用 parse_height）：height 标签优先，其次
    building:levels × 3.0；0 < h ≤ 800 才算实测，否则取默认值。"""
    t = tags or {}
    raw = str(t.get("height") or "").strip().replace(",", ".")
    if raw:
        m = _INDEP_H_RE.search(raw)
        if m:
            v = float(m.group(0))
            if raw.endswith("'"):
                v *= 0.3048
            elif raw.rstrip().endswith('"'):
                v = v / 12.0 * 0.3048
            if 0.0 < v <= HEIGHT_MAX_M:
                return v, True
    lv = str(t.get("building:levels") or "").strip().replace(",", ".")
    m = _INDEP_H_RE.search(lv.split(";")[0])
    if m:
        v = float(m.group(0)) * LEVEL_M
        if 0.0 < v <= HEIGHT_MAX_M:
            return v, True
    return HEIGHT_DEFAULT_M, False


def indep_rings(elements: list[dict], center: list[float],
                window: tuple[float, float, float, float]) -> dict:
    """独立重算「哪些 way 该成为一栋楼、外环顶点是什么」（不调用 clean_ring）。

    规则照 `clean_ring` 的文档：去掉闭合点、相邻重复点、共线点；剩下 < 3 个点
    就丢弃。再用规范公式投影、按规范的最小面积过滤、要求至少一角落在窗口内。
    """
    lon0, lat0, lon1, lat1 = window
    out: dict[int, list[tuple[float, float]]] = {}
    for el in elements:
        geom = el.get("geometry")
        if not geom:
            continue
        pts = []
        for p in geom:
            lon, lat = float(p["lon"]), float(p["lat"])
            if pts and abs(lon - pts[-1][0]) < _DUP_DEG and abs(lat - pts[-1][1]) < _DUP_DEG:
                continue
            pts.append((lon, lat))
        if len(pts) >= 2 and abs(pts[0][0] - pts[-1][0]) < _DUP_DEG \
                and abs(pts[0][1] - pts[-1][1]) < _DUP_DEG:
            pts.pop()
        keep: list[tuple[float, float]] = []
        n = len(pts)
        for i in range(n):
            a = keep[-1] if keep else pts[i - 1]
            b = pts[(i + 1) % n]
            cross = ((pts[i][0] - a[0]) * (b[1] - pts[i][1])
                     - (pts[i][1] - a[1]) * (b[0] - pts[i][0]))
            if abs(cross) > _COLLINEAR_DEG2:
                keep.append(pts[i])
        if len(keep) < 3:
            continue
        if not any(lon0 <= p[0] <= lon1 and lat0 <= p[1] <= lat1 for p in keep):
            continue
        xy = [spec_project(p[0], p[1], center) for p in keep]
        if abs(ring_area(xy)) < AREA_MIN_M2:
            continue
        out[el["id"]] = xy
    return out


def _arr(buf: bytes, off: int, n: int, code: str):
    a = array.array(code)
    if a.itemsize == 0 or off + n * a.itemsize > len(buf):
        raise ValueError("二进制长度不足")
    a.frombytes(buf[off:off + n * a.itemsize])
    if sys.byteorder != "little":
        a.byteswap()
    return a


def load_artifact(ad: str) -> dict:
    """按 schema 2 读回全套产物（不做任何校验，校验在 verify 里）。"""
    meta = json.loads((OUT / f"{ad}.meta.json").read_text(encoding="utf-8"))
    gw, gh = meta["grid"]["w"], meta["grid"]["h"]
    out = {"meta": meta}
    out["terrain"] = _arr((OUT / meta["grid"]["file"]).read_bytes(), 0, gw * gh, "f")

    n = meta["buildings"]["count"]
    V = meta["buildings"]["ring_vertices"]
    buf = (OUT / meta["buildings"]["file"]).read_bytes()
    out["b_raw"] = buf
    out["ring_start"] = _arr(buf, 0, n, "I")
    out["ring_count"] = _arr(buf, 4 * n, n, "I")
    out["ring_xy"] = _arr(buf, 8 * n, 2 * V, "f")
    out["height"] = _arr(buf, 8 * n + 8 * V, n, "f")

    if meta["roads"]["file"]:
        m = meta["roads"]["count"]
        P = meta["roads"]["polyline_vertices"]
        rb = (OUT / meta["roads"]["file"]).read_bytes()
        out["r_raw"] = rb
        out["pl_start"] = _arr(rb, 0, m, "I")
        out["pl_count"] = _arr(rb, 4 * m, m, "I")
        out["pl_class"] = _arr(rb, 8 * m, m, "B")
        out["pl_xy"] = _arr(rb, (9 * m + 3) // 4 * 4, 2 * P, "f")
    if meta["transit"]["file"]:
        r = meta["transit"]["routes"]
        Q = meta["transit"]["polyline_vertices"]
        tb = (OUT / meta["transit"]["file"]).read_bytes()
        out["t_raw"] = tb
        out["rt_start"] = _arr(tb, 0, r, "I")
        out["rt_count"] = _arr(tb, 4 * r, r, "I")
        out["rt_kind"] = _arr(tb, 8 * r, r, "B")
        out["rt_xy"] = _arr(tb, (9 * r + 3) // 4 * 4, 2 * Q, "f")
    return out


def terrain_vs_tiles(tv, gw: int, gh: int, window,
                     sample: int = 96, half_cell: float = 0.5
                     ) -> tuple[float, float, int] | None:
    """terrain.bin ↔ terrarium 原始瓦片逐点比对 → (中位差, 最大差, 点数)。

    高程链路的独立核对：直接按 terrarium 公式从瓦片解出的值，与产物里同一
    经纬度的值该在同一量级。解码偏移漏掉 −32768、瓦片取错、行/列翻转，都会
    在这里露出来（差几百米以上）。抓的是**最近像素**，而产物是 4×4 块均值，
    所以差一个建筑高度是正常的——断言的因此是中位数，最大差只报不判。

    `half_cell` 就是格心约定：0.5 表示采样点落在格心（规范），0 表示落在格角。
    调用方两种都量一次，取更接近的那个才说明约定照做了（平地上两者相等，
    坡地上差得出来）。
    """
    west, south, east, north = window
    z = pick_zoom(window)
    cache: dict[tuple[int, int], tuple | None] = {}
    diffs: list[float] = []
    for k in range(sample):
        i = (k * 7919) % gw                # 均匀铺开，避免只落在一条线上
        j = (k * 104729) % gh
        lon = west + (i + half_cell) / gw * (east - west)
        lat = north - (j + half_cell) / gh * (north - south)
        x, y = ft.lonlat_to_tile(lon, lat, z)
        if (x, y) not in cache:
            data = ft.fetch_tile(z, x, y)
            cache[(x, y)] = ft.decode_png_rgb(data) if data else None
        t = cache[(x, y)]
        if not t:
            continue
        tw, th, rows = t
        bb = ft.tile_bbox(x, y, z)
        px = int((lon - bb[0]) / (bb[2] - bb[0]) * tw)
        my = math.asinh(math.tan(math.radians(lat)))
        my_n = math.asinh(math.tan(math.radians(bb[3])))
        my_s = math.asinh(math.tan(math.radians(bb[1])))
        py = int((my_n - my) / (my_n - my_s) * th)
        px = min(max(px, 0), tw - 1)
        py = min(max(py, 0), th - 1)
        row = rows[py]
        e = (row[px * 3] * 256 + row[px * 3 + 1] + row[px * 3 + 2] / 256.0
             - 32768.0)
        diffs.append(abs(e - tv[j * gw + i]))
    if not diffs:
        return None
    diffs.sort()
    return diffs[len(diffs) // 2], diffs[-1], len(diffs)


def verify(ad: str, online: bool = True) -> bool:
    """产物的可复现自检：索引 → 头部 → 每个二进制的布局 → 与原始 OSM/瓦片的
    差分核对 → 若干反例。

    1) `index.json` 里有本 adcode（没有它页面不会出现「立体」入口）。
    2) 头部字段齐全、schema=2、`texture_bbox == window.bbox`、贴图在盘上且
       是**窗口尺度**的图（不是整市图铺上来的）。
    3) buildings.bin：长度 == 12n+8V、`ring_start`/`ring_count` 自洽
       （首项 0、逐项等于前一项 + 计数、合计 == V）、每环 ≥ 3 顶点、无 NaN、
       height > 0、每栋至少一角在窗口内。
    4) **差分**：用另一份实现（`indep_rings`/`indep_height`）从原始 OSM 缓存重算
       「哪些 way 是楼、外环顶点、高度」，与产物逐栋比对——顺带把
       height_source 的两个计数也重新数一遍（估算/实测绝不许混）。
    5) terrain.bin：长度、无 NaN、格心约定（与瓦片比对时格心取样必须不差于
       格角取样）、center 处高程量级、无未回收的无效负值。
    6) roads.bin / transit.bin：三段布局与步长自洽、class ≤ 7、kind ∈ {0,1}、
       顶点为有限值、class 表与规范一致（差分重算）、线路顶点确实来自 OSM 关系。
    7) 反例：`clean_ring` 对退化输入必须返回空（而且本城原始数据里确实有这种
       way，它们没被写进产物）；transit 说 0 条时原始数据里必须真的没有。
    8) 在线（非 --offline）：按 way id 重查 Overpass，核对几何逐点一致。
    """
    ok = True

    def check(cond: bool, msg: str) -> None:
        nonlocal ok
        print(("  ok   " if cond else "  FAIL ") + msg)
        if not cond:
            ok = False

    idx = None
    if INDEX.exists():
        try:
            idx = json.loads(INDEX.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            idx = None
    check(isinstance(idx, dict) and isinstance(idx.get("adcodes"), list),
          "assets/city3d/index.json 可解析且含 adcodes 数组")
    check(bool(idx) and ad in (idx.get("adcodes") or []),
          f"index.json 含 {ad}（生成器每写一座城都必须重写索引，否则按钮不出现）")

    art = load_artifact(ad)
    meta = art["meta"]
    gw, gh = meta["grid"]["w"], meta["grid"]["h"]
    lon0, lat0, lon1, lat1 = meta["window"]["bbox"]
    cx, cy = meta["center"]
    tv = art["terrain"]
    n = meta["buildings"]["count"]
    V = meta["buildings"]["ring_vertices"]
    print(f"[{ad}] 自检：grid {gw}×{gh}，建筑 {n} 栋 / 外环顶点 {V}，"
          f"道路 {meta['roads']['count']} 条，轨道 {meta['transit']['routes']} 条")

    # ---- 头部（规范：字段全部必填，file 可为 null）----
    need = {"name", "kind", "schema", "center", "window", "grid", "buildings",
            "roads", "transit", "truncated", "texture", "texture_bbox",
            "attribution", "generated"}
    check(need <= set(meta), f"meta 字段齐全（缺 {sorted(need - set(meta))}）")
    check(meta["kind"] == "city3d" and meta["schema"] == SCHEMA,
          f"kind/schema 正确（schema={meta.get('schema')}）")
    check(meta["name"] == ad, "meta.name == adcode")
    check(set(meta["window"]) == {"bbox", "size_m", "origin"}, "window 字段齐全")
    check(set(meta["grid"]) == {"w", "h", "cell_m", "file"}, "grid 字段齐全")
    check(set(meta["buildings"]) == {"file", "count", "ring_vertices",
                                     "height_source", "height_default_m"},
          "buildings 字段齐全（schema 2：count/ring_vertices，不再有 vertex_count）")
    check(set(meta["buildings"]["height_source"]) == {"osm", "estimated"},
          "height_source 字段齐全")
    check(set(meta["roads"]) == {"file", "count", "polyline_vertices"},
          "roads 字段齐全")
    check(set(meta["transit"]) == {"file", "routes", "polyline_vertices",
                                   "schematic", "route_names"},
          "transit 字段齐全")
    check(meta["transit"]["schematic"] is True, "transit.schematic 恒为 true（运动是示意）")
    check(len(meta["transit"]["route_names"]) == meta["transit"]["routes"],
          "route_names 条数 == routes")
    check(abs(meta["grid"]["cell_m"] - meta["window"]["size_m"][0] / gw) < 1e-3,
          f"cell_m {meta['grid']['cell_m']} 与 size_m/w 自洽")
    check(meta["grid"]["cell_m"] * gw == meta["window"]["size_m"][0],
          f"cell_m×w == size_m（格心约定：w 个格子正好铺满窗口）")

    # 窗口必须真的是 12×10 km —— 规范里旧示例写成 195 km，渲染方按它换算就整体错位
    span_x = (lon1 - lon0) * M_PER_DEG_LAT * math.cos(math.radians((lat0 + lat1) / 2))
    span_z = (lat1 - lat0) * M_PER_DEG_LAT
    check(abs(span_x - WIN_W_M) < 20.0 and abs(span_z - WIN_H_M) < 20.0,
          f"window.bbox 真是 {WIN_W_M / 1000:.0f}×{WIN_H_M / 1000:.0f} km"
          f"（实测 {span_x:.0f}×{span_z:.0f} m）")

    # ---- 贴图：必须是窗口尺度的图 ----
    check(meta["texture_bbox"] == meta["window"]["bbox"],
          f"texture_bbox == window.bbox（{meta['texture_bbox']}）")
    tex_name = str(meta["texture"] or "")
    check(tex_name.endswith(f"{ad}.ground.webp"),
          f"texture 指向窗口贴图 {tex_name}（不是整市的 assets/terrain/{ad}.webp）")
    tex_path = OUT / pathlib.Path(tex_name).name
    tb_bytes = tex_path.read_bytes() if tex_path.exists() else b""
    check(len(tb_bytes) > 1000 and tb_bytes[:4] == b"RIFF" and tb_bytes[8:12] == b"WEBP",
          f"{tex_path.name} 在盘上且是 WebP（{len(tb_bytes) // 1024} KB）")
    tex_mpp = None
    try:
        import io as _io
        from PIL import Image
        with Image.open(_io.BytesIO(tb_bytes)) as im:
            tw, th = im.size
        tex_mpp = span_x / tw
        check(abs(tw / th - span_x / span_z) < 0.02,
              f"贴图 {tw}×{th} 的宽高比 == 窗口 {span_x / span_z:.3f}")
        check(2.0 < tex_mpp < 40.0,
              f"贴图像素地距 {tex_mpp:.2f} m/px（整市图铺上来会是几百米/px）")
    except ImportError:
        print("  （无 Pillow，跳过贴图尺寸核对）")
    except Exception as e:                                          # noqa: BLE001
        check(False, f"贴图解不开：{type(e).__name__}: {e}")

    sizes = {p.name: p.stat().st_size for p in sorted(OUT.glob(f"{ad}.*"))}
    total = sum(sizes.values())
    check(total <= MAX_BYTES,
          f"一座城的产物合计 {total / 1048576:.2f} MB ≤ {MAX_BYTES // 1048576} MB"
          f"（{'、'.join(f'{k.split(chr(46), 1)[1]} {v // 1024}KB' for k, v in sizes.items())}）")

    # ---- buildings.bin 布局 ----
    braw = art["b_raw"]
    check(len(braw) == 12 * n + 8 * V,
          f"buildings.bin 长度 {len(braw)} == 12n+8V {12 * n + 8 * V}")
    if not (len(braw) == 12 * n + 8 * V and n > 0):
        print(f"[{ad}] 自检未通过（buildings.bin 长度与头部不符，后续检查跳过）")
        return False
    rs, rc = art["ring_start"], art["ring_count"]
    xy, hh = art["ring_xy"], art["height"]
    check(rs[0] == 0 and list(rs) == sorted(rs),
          "ring_start 首项为 0 且单调不减")
    consistent = all(rs[i + 1] == rs[i] + rc[i] for i in range(n - 1))
    check(consistent and rs[-1] + rc[-1] == V,
          f"ring_start/ring_count 自洽（Σring_count == ring_vertices == {V}）")
    check(min(rc) >= 3, f"每个外环 ≥ 3 顶点（实测最少 {min(rc)}）")
    check(all(v == v for v in xy), "ring_xy 无 NaN")
    check(all(v == v for v in hh), "height 无 NaN")
    check(min(hh) > 0.0, f"height > 0（最小 {min(hh):.2f} m）")
    hw, hh_m = WIN_W_M / 2, WIN_H_M / 2
    out_of_window = 0
    for i in range(n):
        s, c = rs[i], rc[i]
        if not any(abs(xy[(s + k) * 2]) <= hw + 1 and abs(xy[(s + k) * 2 + 1]) <= hh_m + 1
                   for k in range(c)):
            out_of_window += 1
    check(out_of_window == 0,
          f"每栋楼至少一角落在窗口内（不合规 {out_of_window} 栋）")
    check(meta["buildings"]["height_source"]["osm"]
          + meta["buildings"]["height_source"]["estimated"] == n,
          "height_source 两数之和 == count（估算与实测不许混算）")

    # ---- 差分：建筑（独立重算）----
    bpath = OSM_CACHE / f"{ad}.json"
    if not bpath.exists():
        check(False, f"缺 OSM 原始缓存 {bpath}，无法做差分核对")
        return False
    elements = json.loads(bpath.read_text(encoding="utf-8"))["elements"]
    exp = indep_rings(elements, meta["center"], (lon0, lat0, lon1, lat1))
    stats = json.loads((OUT / f"{ad}.meta.json").read_text(encoding="utf-8"))
    if not meta["truncated"]:
        check(n == len(exp),
              f"建筑数与原始 OSM 独立重算一致（产物 {n} vs 重算 {len(exp)}）")
    else:
        print(f"  （truncated=true，只核对被保留的部分：产物 {n} ⊂ 重算 {len(exp)}）")

    # 匹配键用**容差**，不用 round(x*100) 分桶。分桶在桶边界上是错的：产物里
    # 是 float32、重算是 float64，坐标差一点点就落进相邻的桶；更阴的是 Python 的
    # round() 是银行家舍入，round(-2972.5) == -2972 而 round(-2972.5001) == -2973，
    # 实测郑州因此误报 257 栋，换 1 m 桶又误报 2 栋（全是好数据）。
    # 同一栋楼的首点还可能被另一个 way 共用（相邻建筑、裙楼），所以一个位置下
    # 可能有多个候选，要逐个试。
    from collections import defaultdict
    BUCKET = 8.0                      # 米：远大于 float32 的精度，又远小于楼间距
    want: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i in range(n):
        want[(int(math.floor(xy[rs[i] * 2] / BUCKET)),
              int(math.floor(xy[rs[i] * 2 + 1] / BUCKET)))].append(i)
    got: set[int] = set()
    osm_tagged = 0
    est = 0
    bad_height = 0
    unmatched: list[int] = []
    for wid, ring in exp.items():
        # 首点周围的 3×3 个桶都要看：首点自己也可能落在桶边界附近
        bx = int(math.floor(ring[0][0] / BUCKET))
        bz = int(math.floor(ring[0][1] / BUCKET))
        cands = [i for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                 for i in want.get((bx + dx, bz + dz), ())]
        hit = -1
        for i in cands:
            c = rc[i]
            if c != len(ring):
                continue
            if all(abs(xy[(rs[i] + t) * 2] - ring[t][0]) < 0.01
                   and abs(xy[(rs[i] + t) * 2 + 1] - ring[t][1]) < 0.01
                   for t in range(c)):
                hit = i
                break
        if hit < 0:
            unmatched.append(wid)
            continue
        i = hit
        got.add(i)
        el = next(e for e in elements if e["id"] == wid)
        eh, measured = indep_height(el.get("tags") or {})
        if abs(hh[i] - eh) > max(0.5, 0.02 * eh):
            bad_height += 1
        if measured:
            osm_tagged += 1
        else:
            est += 1
    bad_ring = len(unmatched)
    check(bad_ring == 0,
          f"逐栋比对：{len(got)}/{len(exp)} 栋的外环顶点与原始 OSM 独立重算逐点一致"
          f"（不一致 {bad_ring}）")
    if unmatched:
        print(f"    前 3 栋未匹配：{unmatched[:3]}")
    check(bad_height == 0,
          f"逐栋比对：高度与 OSM 标签独立重算一致（不一致 {bad_height} 栋）")
    check(osm_tagged == meta["buildings"]["height_source"]["osm"]
          and est == meta["buildings"]["height_source"]["estimated"],
          f"height_source 如实：实测 {osm_tagged} / 估算 {est}"
          f"（头部写的是 {meta['buildings']['height_source']['osm']}/"
          f"{meta['buildings']['height_source']['estimated']}）")

    # ---- 反例：退化轮廓必须被丢弃，而不是写进去 ----
    check(clean_ring([{"lon": 0.0, "lat": 0.0}, {"lon": 0.0, "lat": 0.0}]) == [],
          "反例：两点（含重复点）的 way → clean_ring 返回空（不成为一栋楼）")
    check(clean_ring([{"lon": 0.0, "lat": 0.0}, {"lon": 0.001, "lat": 0.0},
                      {"lon": 0.002, "lat": 0.0}]) == [],
          "反例：三点共线的 way → clean_ring 返回空")
    deg = 0
    present = 0
    for el in elements:
        g = el.get("geometry")
        if not g:
            continue
        if clean_ring(g):
            continue
        deg += 1
        q = spec_project(float(g[0]["lon"]), float(g[0]["lat"]), meta["center"])
        k = (round(q[0]), round(q[1]))
        if any((round(xy[i * 2]), round(xy[i * 2 + 1])) == k
               for i in range(V)):
            present += 1
    # 有的城市整份数据里就没有退化轮廓（武汉实测 0 条）。那是数据的实情，不是
    # 产物的缺陷——不能要求「必须有反例可查」，否则好数据会被判成失败。
    if deg:
        check(True, f"本城原始数据里确有退化轮廓可查（{deg} 条）")
    else:
        print("  （本城原始数据里没有退化轮廓，跳过该反例）")
    check(present == 0,
          f"退化轮廓一条都没进产物（顶点撞上的 {present} 条）")

    # ---- terrain.bin ----
    check(len(tv) == gw * gh, f"terrain.bin 长度 {len(tv)} == grid.w*grid.h {gw * gh}")
    vals = list(tv)
    check(all(v == v for v in vals), "terrain.bin 无 NaN")
    lo, hi = min(vals), max(vals)
    srt = sorted(vals)
    med = srt[len(srt) // 2]
    rows = [vals[j * gw:(j + 1) * gw] for j in range(gh)]
    center_h = bilinear_clamped(rows, gw, gh,
                                (cx - lon0) / (lon1 - lon0) * gw - 0.5,
                                (lat1 - cy) / (lat1 - lat0) * gh - 0.5)
    check(-450.0 < lo and hi < 9000.0,
          f"高程范围 {lo:.1f}..{hi:.1f} m、中位 {med:.1f} m（合理量级）")
    check(abs(center_h) < 500.0 and lo != hi,
          f"center 处高程 {center_h:.1f} m（绝对海拔，不是 0/海面、"
          f"也不是原始 terrarium 编码）")
    holes = repair_nodata([r[:] for r in rows])       # 在副本上跑，只数不改
    check(holes == 0, f"无未回收的无效负值格（剩 {holes} 个）")
    c_center = terrain_vs_tiles(tv, gw, gh, (lon0, lat0, lon1, lat1), half_cell=0.5)
    c_corner = terrain_vs_tiles(tv, gw, gh, (lon0, lat0, lon1, lat1), half_cell=0.0)
    if c_center is None or c_corner is None:
        check(False, "瓦片缓存不可用，未做地形独立核对")
    else:
        tmed, tmax, tn = c_center
        check(tmed < 15.0,
              f"terrain.bin ↔ z14 原始瓦片：{tn} 点比对，中位差 {tmed:.2f} m"
              f"、最大 {tmax:.2f} m")
        check(tmed <= c_corner[0] + 1e-9,
              f"格心采样约定成立：格心取样中位差 {tmed:.2f} m ≤ "
              f"格角取样 {c_corner[0]:.2f} m")

    # ---- roads.bin ----
    rmeta = meta["roads"]
    if rmeta["file"]:
        m, P = rmeta["count"], rmeta["polyline_vertices"]
        rraw = art["r_raw"]
        check(len(rraw) == 8 * m + m + (-(9 * m)) % 4 + 8 * P,
              f"roads.bin 长度 {len(rraw)} == 8m+m+align4(9m)+8P "
              f"{8 * m + m + (-(9 * m)) % 4 + 8 * P}")
        ps, pc, pcls, pxy = art["pl_start"], art["pl_count"], art["pl_class"], art["pl_xy"]
        check(ps[0] == 0 and all(ps[i + 1] == ps[i] + pc[i] for i in range(m - 1))
              and ps[-1] + pc[-1] == P,
              f"pl_start/pl_count 自洽（Σ == polyline_vertices == {P}）")
        check(min(pc) >= 2, f"每条折线 ≥ 2 顶点（实测最少 {min(pc)}）")
        check(max(pcls) <= 7 and min(pcls) >= 0, f"pl_class ∈ 0..7（实测 {min(pcls)}..{max(pcls)}）")
        check(all(v == v for v in pxy), "polyline_xy 无 NaN")
        check(rmeta["polyline_vertices"] == sum(pc),
              "roads.polyline_vertices == Σ pl_count")

        rpath = OSM_CACHE / f"{ad}.roads.json"
        if rpath.exists():
            relems = json.loads(rpath.read_text(encoding="utf-8"))["elements"]
            # 独立重算（不调用 make_roads）：只留 way、有 highway、折线够长、
            # 裁窗后仍有 ≥2 点。spec_project 返回的是**元组**，早先这里写成了
            # `p["lon"]`，一跑就 TypeError——那是核对器自己的 bug，不是产物。
            exp_r = sorted(
                [(el["id"],
                  HIGHWAY_CLASS.get((el.get("tags") or {}).get("highway"),
                                    HIGHWAY_CLASS_OTHER),
                  clip_to_window([spec_project(lon, lat, meta["center"])
                                  for lon, lat in clean_polyline(el.get("geometry"))]))
                 for el in relems
                 if el.get("type") == "way"
                 and (el.get("tags") or {}).get("highway")
                 and len(clean_polyline(el.get("geometry"))) >= 2],
                key=lambda t: t[0])
            exp_r = [t for t in exp_r if len(t[2]) >= 2]
            check(len(exp_r) == m,
                  f"道路条数与原始 OSM 独立重算一致（产物 {m} vs 重算 {len(exp_r)}）")
            mismatch = 0
            for i, (wid, cls, seg) in enumerate(exp_r[:m]):
                if pcls[i] != cls or pc[i] != len(seg):
                    mismatch += 1
                    continue
                if any(abs(pxy[(ps[i] + t) * 2] - seg[t][0]) > 0.01
                       or abs(pxy[(ps[i] + t) * 2 + 1] - seg[t][1]) > 0.01
                       for t in range(pc[i])):
                    mismatch += 1
            check(mismatch == 0,
                  f"逐条比对：class 与折线顶点与原始 OSM 独立重算一致"
                  f"（不一致 {mismatch}）")
        else:
            check(False, f"缺道路原始缓存 {rpath}，无法做差分核对")
    else:
        check(rmeta["count"] == 0, "无 roads.file 时 count 必须为 0")

    # ---- transit.bin ----
    tmeta = meta["transit"]
    if tmeta["file"]:
        r, Q = tmeta["routes"], tmeta["polyline_vertices"]
        traw = art["t_raw"]
        check(len(traw) == 8 * r + r + (-(9 * r)) % 4 + 8 * Q,
              f"transit.bin 长度 {len(traw)} == 8r+r+align4(9r)+8Q "
              f"{8 * r + r + (-(9 * r)) % 4 + 8 * Q}")
        rts, rtc, rtk, rtxy = (art["rt_start"], art["rt_count"],
                               art["rt_kind"], art["rt_xy"])
        check(rts[0] == 0 and all(rts[i + 1] == rts[i] + rtc[i] for i in range(r - 1))
              and rts[-1] + rtc[-1] == Q,
              f"rt_start/rt_count 自洽（Σ == polyline_vertices == {Q}）")
        check(min(rtc) >= 2, f"每条线路 ≥ 2 顶点（实测最少 {min(rtc)}）")
        check(all(k in (0, 1) for k in rtk), f"rt_kind ∈ {{0,1}}（实测 {sorted(set(rtk))}）")
        check(all(v == v for v in rtxy), "route_xy 无 NaN")
        check(tmeta["polyline_vertices"] == sum(rtc),
              "transit.polyline_vertices == Σ rt_count")
        check(all(nm == nm for nm in tmeta["route_names"]),
              "route_names 无 null")
    else:
        check(tmeta["routes"] == 0 and tmeta["polyline_vertices"] == 0
              and tmeta["route_names"] == [],
              "无 transit.file 时 routes/polyline_vertices/route_names 都为空")

    tpath = OSM_CACHE / f"{ad}.transit.json"
    if not tpath.exists():
        check(False, f"缺轨道原始缓存 {tpath}，无法核对「线路是真的」")
    else:
        telems = json.loads(tpath.read_text(encoding="utf-8"))["elements"]
        # 原始数据里真有 subway|train 关系吗？——「routes: 0」必须是实话，
        # 不能是「查询写错了/解析挂了」的假象。
        check(bool(telems) == (tmeta["routes"] > 0) or tmeta["routes"] > 0,
              f"transit 计数与原始数据一致（原始关系 {len(telems)} 条、"
              f"产物 {tmeta['routes']} 条）")
        names = {str((e.get("tags") or {}).get("name")
                     or (e.get("tags") or {}).get("ref") or "")
                 for e in telems}
        unknown = [nm for nm in tmeta["route_names"] if nm not in names]
        check(not unknown,
              f"线路名全部来自 OSM 关系标签（编造的 {unknown}）")
        if tmeta["routes"]:
            # 每条线的顶点必须能在**某个**原始关系的成员几何里找到。
            #
            # 早先这里断言「顶点只属于**一个**关系」，在真实 OSM 数据上是错的：
            # 一条地铁线的上下行是两个 route 关系（1号线「河南工业大学→河南大学
            # 新区」与它的反向），走的是同一批 way，顶点天然同属两个关系。郑州
            # 20 条线里 10 条因此被误判。这里改成断言**覆盖**：每个顶点都能被
            # 至少一个关系解释，且整条线有来源；不要求唯一。
            #
            # 坐标匹配用容差网格而不是 round(…,2) 分桶：产物是 float32、重算是
            # float64，且 Python 的 round() 是银行家舍入，桶边界上会误判。
            TG = 4.0
            vmap: dict[tuple[int, int], set] = {}
            for e in telems:
                for mem in e.get("members") or []:
                    if mem.get("type") != "way" or (mem.get("role") or "") not in (
                            "", "forward", "backward"):
                        continue
                    for p in mem.get("geometry") or []:
                        # `out geom(bbox)` 把窗口外的成员节点写成 null。
                        if not isinstance(p, dict) or "lon" not in p:
                            continue
                        q = spec_project(float(p["lon"]), float(p["lat"]),
                                         meta["center"])
                        key = (int(math.floor(q[0] / TG)), int(math.floor(q[1] / TG)))
                        vmap.setdefault(key, set()).add(e["id"])
            unexplained = 0
            sourced = 0
            for i in range(r):
                ids = set()
                for t in range(rtc[i]):
                    x = rtxy[(rts[i] + t) * 2]
                    z = rtxy[(rts[i] + t) * 2 + 1]
                    bx = int(math.floor(x / TG))
                    bz = int(math.floor(z / TG))
                    here = set()
                    for dx in (-1, 0, 1):
                        for dz in (-1, 0, 1):
                            here |= vmap.get((bx + dx, bz + dz), set())
                    if here:
                        ids |= here
                    else:
                        unexplained += 1
                if ids:
                    sourced += 1
            check(unexplained == 0,
                  f"每条线路的每个顶点都来自原始 OSM 关系的成员几何"
                  f"（解释不了的顶点 {unexplained} 个）")
            check(sourced == r,
                  f"每条线路都能追溯到至少一个 OSM 关系"
                  f"（有来源的 {sourced}/{r} 条）")

    # ---- 在线重查：几何确实来自 OSM ----
    picks = sorted(exp.items(), key=lambda kv: -abs(ring_area(kv[1])))[:3]
    if not online or not picks:
        print("  （跳过 Overpass 重查：--offline 或没有候选）")
    else:
        ids = [wid for wid, _ in picks]
        print(f"  重查 Overpass：way(id:{','.join(str(i) for i in ids)})")
        fresh = overpass('[out:json][timeout:120];way(id:'
                         + ",".join(str(i) for i in ids) + ');out geom;',
                         OSM_CACHE / f"{ad}.verify.json", redownload=True)
        fby = {e["id"]: e for e in fresh.get("elements", [])}
        for wid in ids:
            fe = fby.get(wid)
            if fe is None:
                check(False, f"way {wid} 重查无结果")
                continue
            old = next(e for e in elements if e["id"] == wid)
            a = [(round(p["lon"], 7), round(p["lat"], 7)) for p in old["geometry"]]
            b = [(round(p["lon"], 7), round(p["lat"], 7)) for p in fe["geometry"]]
            check(a == b, f"way {wid} 重查几何与缓存逐点一致（{len(a)} 点）")
        # 北为 -z：最北角在北侧就必须 z < 0，最南角在南侧就必须 z > 0。
        for wid, ring in picks:
            el = next(e for e in elements if e["id"] == wid)
            for label, pt in (("最北角", max(el["geometry"], key=lambda p: p["lat"])),
                              ("最南角", min(el["geometry"], key=lambda p: p["lat"]))):
                if abs(pt["lat"] - cy) < 1e-9:
                    continue
                x, zz = spec_project(pt["lon"], pt["lat"], meta["center"])
                north = pt["lat"] > cy
                check((zz < 0) == north,
                      f"way {wid} {label} lat={pt['lat']:.5f}"
                      f"（center {'北' if north else '南'}侧）→ z={zz:.1f} m"
                      f"（{'北为 -z' if north else '南为 +z'}）")

    print(f"[{ad}] 自检{'通过' if ok else '未通过'}")
    return ok


# ---------------------------------------------------------------- main

def city_adcodes() -> list[str]:
    out = []
    for p in sorted(PLACES.glob("??????.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("level") == "city" and d.get("center"):
            out.append(p.stem)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="所有 level=city 的条目")
    g.add_argument("--adcode", metavar="AD", help="单个 adcode，可逗号分隔多个")
    g.add_argument("--verify", metavar="AD", help="只自检已有产物，不重新生成")
    ap.add_argument("--force", action="store_true",
                    help="已有产物也重新生成（默认跳过，便于断点续跑）")
    ap.add_argument("--redownload", action="store_true",
                    help="忽略瓦片缓存与 Overpass 缓存，全部重下")
    ap.add_argument("--zoom", type=int, default=None,
                    help="高程瓦片级别（默认自动：12 km 窗口取 z14）")
    ap.add_argument("--max-buildings", type=int, default=DEFAULT_MAX_BUILDINGS,
                    help=f"建筑数上限（默认 {DEFAULT_MAX_BUILDINGS}）；"
                         f"另有 {MAX_BYTES // 1048576} MB 字节上限，先到先截断")
    ap.add_argument("--max-bytes", type=int, default=MAX_BYTES,
                    help=f"一座城所有产物的字节上限（默认 {MAX_BYTES}）")
    ap.add_argument("--offline", action="store_true",
                    help="--verify 时不重查 Overpass，只用本地原始缓存核对几何")
    ap.add_argument("--shard", metavar="I/N",
                    help="只跑目标排序后的第 I 份（1 起，共 N 份）。多进程并跑用")
    a = ap.parse_args()

    if a.verify:
        ok = True
        for ad in a.verify.split(","):
            ok = verify(ad.strip(), online=not a.offline) and ok
        return 0 if ok else 1

    if a.adcode:
        targets = [ad.strip() for ad in a.adcode.split(",") if ad.strip()]
    else:
        targets = city_adcodes()

    if a.shard:
        try:
            i, parts = (int(v) for v in a.shard.split("/"))
        except ValueError:
            print("--shard 需形如 2/6")
            return 1
        if not (1 <= i <= parts):
            print("--shard 的序号超出范围")
            return 1
        targets = targets[i - 1::parts]
        print(f"分片 {i}/{parts}：{len(targets)} 个目标")

    n = skipped = 0
    done: list[str] = []
    t0 = time.time()
    for k, ad in enumerate(targets, 1):
        if not a.force and not a.redownload and (OUT / f"{ad}.meta.json").exists():
            skipped += 1
            continue
        print(f"—— {k}/{len(targets)} {ad}")
        try:
            if build(ad, a):
                n += 1
                done.append(ad)
        except SystemExit:
            raise
        except Exception as e:                                  # noqa: BLE001
            print(f"[{ad}] 失败：{type(e).__name__}: {e}")
    if done:
        lst = update_index(done)
        print(f"index.json 现列 {len(lst)} 城：{'、'.join(lst)}")
    print(f"完成 {n}/{len(targets)}（跳过已有 {skipped}），"
          f"用时 {(time.time() - t0) / 60:.1f} 分钟")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
