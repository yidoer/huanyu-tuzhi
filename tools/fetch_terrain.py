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
    uv run python fetch_terrain.py --china              # 全国 z6（东亚宽幅）
    uv run python fetch_terrain.py --adcode 410000      # 单省 z9
    uv run python fetch_terrain.py --all                # 全国 + 34 省
    uv run python fetch_terrain.py --all --redownload   # 忽略瓦片缓存
瓦片缓存到 tools/_terrain_cache/{z}/{x}/{y}.png，重跑只下缺的。
"""
from __future__ import annotations
import argparse, json, math, pathlib, ssl, struct, sys, time, zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, build_opener, HTTPSHandler
from urllib.error import HTTPError, URLError

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
GEO = ROOT / "geo"
OUT = ROOT / "assets" / "terrain"
CACHE = HERE / "_terrain_cache"
UA = "huanyu-tuzhi/1.0 (static gazetteer terrain preproc; contact: repo owner)"
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ACCESSED = time.strftime("%Y-%m-%d")

# S3 的 TLS 1.3 握手在本机（Windows + OpenSSL 3.5）会被对端 reset
# （WinError 10054），curl 却正常。锁到 TLS 1.2 后 6/6 稳定成功。
_TLS_CTX = ssl.create_default_context()
_TLS_CTX.maximum_version = ssl.TLSVersion.TLSv1_2
_OPENER = build_opener(HTTPSHandler(context=_TLS_CTX))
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

# 海面：与前端 --map-ocean / 球体底色同色。海洋不做山影——
# terrarium 的负高程是海底地形（ETOPO1，1 角分），z9 下被放大成
# 一片灰绿噪点，海岸省份整幅图都会被搅浑。
SEA = (221, 231, 243)

# 全国底图的覆盖范围。不能用中国边界 bbox：fitExtent 把中国铺满视口后，
# 图幅之外（左右各约 20%）就露出页面底色，正是「白边」。这里取一张
# 覆盖东亚与西太平洋的宽幅底图。西缘定在 11.25°E（z6 的瓦片边界）：
# 1400–3440px 宽（21:9）的视口都能铺满——更窄的屏幕左右留白，更宽
# （32:9）的屏幕会重新露出两侧，那种宽高比下中国本身也只占中间一小条。
# z6 而非 z7：覆盖面积是原来的 4 倍多，z7 要 30 MB；z6 在视口里仍有
# 约 1.8 倍过采样（每屏像素约 4 km 地距），看不出模糊。
NATIONAL_EXTENT = (11.25, -20.0, 179.9, 70.0)
NATIONAL_ZOOM = 6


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
    """返回 PNG 字节；404/网络失败返回 None（海洋/边界瓦片属正常）。

    重试 6 次、指数退避：S3 在连续拉几千张后会开始 reset 连接
    （WinError 10054），实测 3 次、1.5s 起步不够——一次 --all 里
    上海/宁夏/香港/澳门就这样被判成「有效瓦片太少」而整省放弃。
    """
    p = CACHE / str(z) / str(x) / f"{y}.png"
    if p.exists() and not redownload:
        return p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        try:
            req = Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
            data = _OPENER.open(req, timeout=60).read()
            p.write_bytes(data)
            return data
        except HTTPError as e:
            if e.code == 404:
                return None          # 无数据瓦片（AWS 部分海洋/极地）
            time.sleep(min(2.0 * (attempt + 1), 10.0))
        except (URLError, OSError):
            time.sleep(min(2.0 * (attempt + 1), 10.0))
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


def downsample(grid: list[list[float]], ss: int = 2) -> list[list[float]]:
    """ss×ss 块均值降采样。

    必须取均值，不能隔点采样。terrarium 在近海平原与浅滩上有 ±1 m 的
    逐像素噪声（江苏沿海 DEM 实测 0 和 1 交替、夹杂 -3/-9 的孤点），
    隔点采样等于随机丢掉一半像素，噪声被原样搬进成品，海岸线碎成虚线
    （香港、江苏都这样）。块均值把噪声平均掉，同时保住了高程量级。
    """
    h, w = len(grid), len(grid[0])
    h2, w2 = h // ss, w // ss
    out = [[0.0] * w2 for _ in range(h2)]
    inv = 1.0 / (ss * ss)
    for y in range(h2):
        rows = grid[y * ss:(y + 1) * ss]
        srow = out[y]
        for x in range(w2):
            acc = 0.0
            for r in rows:
                base = x * ss
                for dx in range(ss):
                    acc += r[base + dx]
            srow[x] = acc * inv
    return out


def despeckle(grid: list[list[float]], band: float = 20.0,
              k: int = 5) -> None:
    """海岸带 k×k 中值滤波（原地）。

    terrarium 在近海平原/滩涂上不只有 ±1 m 的量化噪声，还有成片的
    假负值（江苏沿海 DEM 里 -3、-9 的孤点成串出现）。3×3 中值去不掉
    这种 2~3 像素宽的斑块，5×5 可以；而 5×5 只在 ±20 m 的低海拔带
    跑，内陆山地与深海原样保留，新疆/西藏几乎零成本。

    必须在降采样之后跑：先降采样已经把噪声压平了一半，再在成品尺度
    上滤波，才不会再被后面的隔点采样搬回去。
    """
    h, w = len(grid), len(grid[0])
    off = k // 2
    src = [row[:] for row in grid]          # 读旧写新，避免滤波结果互相污染
    for y in range(off, h - off):
        row = src[y]
        for x in range(off, w - off):
            if -band <= row[x] <= band:
                vals = [src[y + dy][x + dx]
                        for dy in range(-off, off + 1)
                        for dx in range(-off, off + 1)]
                vals.sort()
                grid[y][x] = vals[len(vals) // 2]


def sea_mask(grid: list[list[float]]) -> bytearray:
    """海洋掩膜：高程 <= 0 且与图边 4-连通。

    不能只看高程判海。terrarium 把 0~1 米的平地截断成恰好 0，香港新界、
    珠三角填海区成片的真实低地都是 0 米——直接按 `e <= 0` 涂海色，整幅
    图会出现上千个海色碎洞（实测香港 1827 个，全都不与图边连通）。

    真海在瓦片范围内必然连到图边，所以从四边出发沿 <= 0 的像素泛洪，
    只有泛到的才算海。顺带修掉一个反向 bug：吐鲁番盆地（-154 米）在
    内陆，泛洪到不了它，不会被涂成海。

    返回长度 W*H 的 bytearray，1 表示海。
    """
    h, w = len(grid), len(grid[0])
    sea = bytearray(h * w)
    stack: list[int] = []

    def seed(y: int, x: int) -> None:
        if grid[y][x] <= 0 and not sea[y * w + x]:
            sea[y * w + x] = 1
            stack.append(y * w + x)

    for x in range(w):
        seed(0, x)
        seed(h - 1, x)
    for y in range(h):
        seed(y, 0)
        seed(y, w - 1)

    while stack:
        i = stack.pop()
        y, x = divmod(i, w)
        if x > 0 and not sea[i - 1] and grid[y][x - 1] <= 0:
            sea[i - 1] = 1
            stack.append(i - 1)
        if x + 1 < w and not sea[i + 1] and grid[y][x + 1] <= 0:
            sea[i + 1] = 1
            stack.append(i + 1)
        if y > 0 and not sea[i - w] and grid[y - 1][x] <= 0:
            sea[i - w] = 1
            stack.append(i - w)
        if y + 1 < h and not sea[i + w] and grid[y + 1][x] <= 0:
            sea[i + w] = 1
            stack.append(i + w)
    return sea


def smooth_mask(sea: bytearray, w: int, h: int, passes: int = 1) -> None:
    """海陆掩膜的 3×3 多数表决（原地）。降采样后仍可能留下单像素的
    海色孤岛/陆色孤点（香港离岛一带），一次多数表决即可抹平，
    又不会像开运算那样吃掉真实的小岛。"""
    for _ in range(passes):
        src = sea[:]
        for y in range(1, h - 1):
            for x in range(1, w - 1):
                i = y * w + x
                n = (src[i - w - 1] + src[i - w] + src[i - w + 1]
                     + src[i - 1] + src[i] + src[i + 1]
                     + src[i + w - 1] + src[i + w] + src[i + w + 1])
                sea[i] = 1 if n >= 5 else 0



def hillshade(grid: list[list[float]], cell_m: float,
              az: float = 315.0, alt: float = 45.0,
              z_factor: float = 0.0) -> list[list[float]]:
    """Horn 3×3：返回 0..1 光照值。cell_m 为该纬度像素代表的地距（米）。

    z_factor 是垂直夸张（hillshade 的标准参数）。成品像素代表几百到
    两千米的地距，真实坡度只有几度，不夸张的话整幅图几乎看不出起伏——
    实测不夸张时明暗标准差只有 0.03（旧版错误公式是 0.35），地图糊成
    一片纯色。

    夸张必须随像素地距缩放：同一座山的坡度按「每像素」算，z6 的
    4300 m/px 会把坡度压到 z9（500 m/px）的八分之一。固定倍数只能
    让一种级别好看。基准取 8 倍 @ 500 m/px，即 z_factor = 8·cell_m/500：
    z9 约 8（省图山脊清楚、沟谷不死黑），z6 约 69（全国图的高原与
    盆地层次才出得来）。
    """
    if z_factor <= 0:
        z_factor = 8.0 * cell_m / 500.0
    h = len(grid)
    w = len(grid[0]) if h else 0
    azr = math.radians(az)
    altr = math.radians(alt)
    sin_alt, cos_alt = math.sin(altr), math.cos(altr)
    out = [[0.5] * w for _ in range(h)]
    for y in range(1, h - 1):
        gy = grid[y]
        up, dn = grid[y - 1], grid[y + 1]
        for x in range(1, w - 1):
            dzdx = z_factor * ((up[x - 1] + 2 * gy[x - 1] + dn[x - 1])
                               - (up[x + 1] + 2 * gy[x + 1] + dn[x + 1])) / (8 * cell_m)
            dzdy = z_factor * ((dn[x - 1] + 2 * dn[x] + dn[x + 1])
                               - (up[x - 1] + 2 * up[x] + up[x + 1])) / (8 * cell_m)
            slope = math.atan(math.hypot(dzdx, dzdy))
            aspect = math.atan2(dzdy, -dzdx)
            # 标准 Lambert 光照：sin(alt)·cos(slope) + cos(alt)·sin(slope)·cos(az−aspect)。
            # slope 必须真的参与——之前把它算出来却没用，公式里第一项写成了
            # cos(az)，于是任何非平地（哪怕 1 米高差）都拿到 0~1 的满幅明暗。
            shade = (sin_alt * math.cos(slope)
                     + cos_alt * math.sin(slope) * math.cos(aspect - azr))
            # 归一化让平地落在 0.5：除以 2·sin(alt)。旧（错误）公式的平均
            # 亮度恰好也是 0.5，这样全图平均明度不变，只是起伏终于来自
            # 真实坡度；不做这一步的话平地是 sin(45°)≈0.71，整幅图会发白。
            out[y][x] = max(0.0, min(1.0, shade / (2 * sin_alt)))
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

    # 缺瓦片不能留空：网格初值是 0.0，会被当成海面平涂成一块灰蓝矩形
    # （东亚底图 z6 有 12 张 AWS 无数据，画面左上角就露出一个方块）。
    # 用上一级父瓦片放大补齐——分辨率减半，但位置与色调正确。
    for (x, y), t in list(tiles.items()):
        if t is not None:
            continue
        pdata = fetch_tile(z - 1, x // 2, y // 2, redownload)
        if not pdata:
            continue
        pw, ph, prows = decode_png_rgb(pdata)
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
        print(f"[{name}] 缺瓦片 {z}/{x}/{y} 用父级 {z - 1}/{x // 2}/{y // 2} 补齐")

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

    # 2 倍降采样（512→256 每瓦片视觉已足，体积约减 4/5）必须在
    # 滤波与山影之前：所有分析都在成品尺度上做，才不会被点采样搬回噪声。
    SS = 2
    grid = downsample(grid, SS)
    W2, H2 = len(grid[0]), len(grid)
    cell_m *= SS                            # 成品像素代表的实际地距

    despeckle(grid)

    # 高倍级（z13 起，澳门 z14/z15）的海陆判定要在粗尺度上做：terrarium
    # 在这一级的数据含建筑与街道表面（DSM），填海区的街道高程恰好是 0，
    # 又与海连通，泛洪会把整片街区判成海，成品上是一层白色网状碎块。
    # 把掩膜降到 ~70 m 的块均值尺度（约两倍于 SRTM 30 m 原始分辨率）
    # 再判，街道被相邻陆地平均掉；掩膜上采样回成品尺寸，山影仍用全
    # 分辨率，起伏不受影响。
    mask_ss = 1
    if z >= 13:
        while mask_ss < 8 and cell_m * mask_ss < 60:
            mask_ss *= 2
    if mask_ss > 1:
        coarse = downsample(grid, mask_ss)
        cw = len(coarse[0])
        csea = sea_mask(coarse)
        smooth_mask(csea, cw, len(coarse))
        # 粗掩膜只回答「这一带是不是海」，海岸线仍按成品分辨率的高程收边：
        # 粗掩膜块内再要求 e <= 0，锯齿就回到真实岸线上，不至于留下
        # 8 像素见方的台阶（z15 一台阶 70 m，在澳门就是半个街区）。
        sea = bytearray(W2 * H2)
        for gy in range(H2):
            crow = csea[(gy // mask_ss) * cw:(gy // mask_ss + 1) * cw]
            grow = grid[gy]
            base = gy * W2
            for gx in range(W2):
                if crow[gx // mask_ss] and grow[gx] <= 0:
                    sea[base + gx] = 1
        smooth_mask(sea, W2, H2)
    else:
        sea = sea_mask(grid)
        smooth_mask(sea, W2, H2)

    # 山影用一份轻度平滑的高程：z13 起 terrarium 是 DSM（含建筑屋顶与
    # 街道），澳门这种几乎全平的地方，成品上会浮出一层街区纹路，像脏点。
    # 3×3 均值只压掉建筑尺度的起伏，山脊不受影响（省图 z9 根本不进这里）。
    hgrid = grid
    if z >= 13:
        hgrid = [[0.0] * W2 for _ in range(H2)]
        for gy in range(H2):
            up = grid[gy - 1] if gy else grid[gy]
            dn = grid[gy + 1] if gy + 1 < H2 else grid[gy]
            row = grid[gy]
            out = hgrid[gy]
            for gx in range(W2):
                l = gx - 1 if gx else 0
                r = gx + 1 if gx + 1 < W2 else W2 - 1
                out[gx] = (up[l] + up[gx] + up[r]
                           + row[l] + row[gx] + row[r]
                           + dn[l] + dn[gx] + dn[r]) / 9.0
    shade = hillshade(hgrid, cell_m)

    # 渲染 RGBA：高程着色 × 山影 × 边缘羽化。省级图羽化 24px，
    # 渐隐到下层全国底图上，消除 z6/z9 分辨率差造成的生硬接缝；
    # 全国图自身铺满视口，保留 2px 微羽化防锯齿。
    FEATHER = 24 if z > 7 else 2
    rgba = bytearray(W2 * H2 * 4)
    mi = 0
    for gy in range(H2):
        srow = shade[gy]
        grow = grid[gy]
        for gx in range(W2):
            e = grow[gx]
            edge = min(gx, gy, W2 - 1 - gx, H2 - 1 - gy)
            if edge < FEATHER:
                alpha = 255 * (edge + 1) // (FEATHER + 1)
            else:
                alpha = 255
            if sea[gy * W2 + gx]:
                # 海洋：平涂海色，不吃山影（海底地形在这个尺度只会是噪点）。
                # 判据见 sea_mask()：与图边连通且高程 <= 0，不是简单的高程判海。
                r, g, b = SEA
            else:
                r, g, b = hypso(e)
                s = srow[gx]
                # 明暗：山影把基色调深/调亮
                r = int(r * (0.55 + 0.45 * s))
                g = int(g * (0.55 + 0.45 * s))
                b = int(b * (0.55 + 0.45 * s))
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


def pick_zoom(bbox: tuple[float, float, float, float], base: int,
              target_px: int = 700, max_step: int = 6) -> int:
    """按政区跨度选瓦片级别，避免小政区被放大糊掉。

    固定 z9 对大省够用（新疆 5260px），但澳门在 z9 只有 13px，铺满
    1400px 视口要放大 100 倍，山影全成色块。成品宽度低于 target_px 时
    逐级加 zoom，最多加到 base+6（z15，也是 terrarium 的最高级别）：
    澳门 z15 成品 896px / 77 张瓦片，换来的是清晰的海岸线（z13 起
    另有 DSM 街道的判海处理，见 build()）。

    实测只有京津沪、港澳、宁夏六地会提升级别，其余 28 省保持 z9——
    所以 --all 重跑不会让仓库多出十倍瓦片量。
    """
    lon_span = bbox[2] - bbox[0]
    z = base
    while z < base + max_step and 128 * (2 ** z) * lon_span / 360 < target_px:
        z += 1
    return z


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
        targets.append(("100000", NATIONAL_EXTENT, NATIONAL_ZOOM))
    if a.adcode:
        p = GEO / f"{a.adcode}.json"
        if not p.exists():
            print(f"无边界文件 {p}"); return 1
        bb = fc_bbox(p)
        targets.append((a.adcode, bb, pick_zoom(bb, 9)))
    if a.all:
        for p in sorted(GEO.glob("??????.json")):
            if p.stem.endswith("0000") and p.stem != "100000":
                bb = fc_bbox(p)
                targets.append((p.stem, bb, pick_zoom(bb, 9)))

    n = 0
    for name, bbox, z in targets:
        if build(name, bbox, z, a.redownload):
            n += 1
    print(f"完成 {n}/{len(targets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
