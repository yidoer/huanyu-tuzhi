"""fetch_terrain.py — 从 AWS Terrain Tiles（Mapzen/Tilezen，terrarium 编码）
生成全国 + 各省 + 各市的山影 + 高程着色图，供前端 D3 地图垫底。

数据源：https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png
（AWS Open Data，匿名 GET）。中国境内源自 SRTM / GMTED2010（USGS，公有领域）
与 ETOPO1（NOAA，公有领域），派生图可再分发；attribution 见
assets/terrain/README.md。

纯 stdlib（urllib/zlib/struct）可完整跑通；装了 Pillow（`uv run --with
pillow`）会显著加快瓦片解码，**WebP 编码则必须要有 Pillow**。PNG 的 RGBA
压缩率只有 ~1 B/px，331 张市图要 380 MB；同一画面 WebP q88 约 0.1 B/px，
整套降到 40 MB 上下。省图/全国图也已转成 WebP（139 MB → 16 MB）。

terrarium 解码：elev = R*256 + G + B/256 − 32768。

流程（每个目标一张成品图）：
1. 由 geo/{ad}.json 的边界 bbox 算 zoom 下所需瓦片范围（slippy-map 公式）；
2. 并发下载 terrarium PNG（缺瓦片跳过——海洋处 AWS 不一定有）；
3. 解码拼接成高程网格（Web Mercator 平面直接拼接，与前端 mercator 投影
   逐像素对齐，无需再投影）；
4. Horn 3×3 法算山影（azimuth 315°、altitude 45°），叠高程分层设色
   （干湿坡色带）；
5. 写 assets/terrain/{ad}.webp + {ad}.meta.json（file/bbox/tileBbox/zoom/数据源/日期）。

不裁图：成品保留整瓦范围。实测 331 个市里，bbox+8% 已覆盖整幅瓦片范围的
过半（中位裁切比例 1.00），裁切只省几个百分点，却要处理「宽屏视口比市域
更宽」时的露边——不值。整瓦范围还能让宽屏上的精图多盖住一些邻域。

用法：
    uv run --with pillow python fetch_terrain.py --china   # 全国 z6（东亚宽幅）
    uv run --with pillow python fetch_terrain.py --adcode 410000   # 单省
    uv run --with pillow python fetch_terrain.py --all     # 全国 + 34 省
    uv run --with pillow python fetch_terrain.py --cities  # 331 个市（可断点续跑）
    uv run --with pillow python fetch_terrain.py --all --redownload  # 忽略瓦片缓存
    uv run --with pillow python fetch_terrain.py --reencode  # 旧 PNG → WebP
瓦片缓存到 tools/_terrain_cache/{z}/{x}/{y}.png，重跑只下缺的。
"""
from __future__ import annotations
import argparse, io, json, math, pathlib, ssl, struct, sys, time, zlib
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


# ---------- PNG 解码（Pillow 优先，缺库时退回纯 stdlib） ----------

def decode_png_rgb(data: bytes) -> tuple[int, int, list[bytes]]:
    """terrarium PNG → (w, h, 每行 RGB bytes)。

    先试 Pillow：331 个市要解 ~4.5 万张瓦片，stdlib 逐行反滤波约 0.08 s/
    张（单核一小时），Pillow 约 0.016 s/张。Pillow 未安装时退回下面的
    纯 stdlib 解码器——结果逐字节相同（实测抽样比对），只是慢。
    """
    try:
        from PIL import Image
    except ImportError:
        Image = None
    if Image is not None:
        img = Image.open(io.BytesIO(data))
        if img.mode != "RGB":
            img = img.convert("RGB")
        w, h = img.size
        raw = img.tobytes()
        return w, h, [raw[y * w * 3:(y + 1) * w * 3] for y in range(h)]
    return decode_png_rgb_stdlib(data)


def decode_png_rgb_stdlib(data: bytes) -> tuple[int, int, list[bytes]]:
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


def encode_webp(w: int, h: int, rgba: bytes, quality: int = 88) -> bytes:
    """rgba（每像素 4 字节）→ WebP 字节（无损 alpha）。

    为什么不用 PNG：成品是带山影的连续色阶，PNG 的 RGBA 压缩率只有
    ~1 B/px——331 张市图约 380 MB。WebP q88 实测 0.04–0.13 B/px：
    410100 46 KB、410000 224 KB、全国 1.4 MB，整套市图约 40 MB。
    alpha 是精确无损的（羽化边不糊），RGB 平均误差 1–2/255，肉眼无差。

    Pillow 只在这里用到——解码、拼接、山影仍是纯 stdlib。
    """
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "编码 WebP 需要 Pillow：uv run --with pillow python fetch_terrain.py ...")
    img = Image.frombytes("RGBA", (w, h), rgba)
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=quality, method=5)
    return buf.getvalue()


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


def bathymetry(west: float, south: float, east: float, north: float,
               out_w: int, out_h: int, max_z: int = 10) -> list[list[float]]:
    """粗网格参考高程，只取「还有水深」的倍级（默认 <= z10）。

    terrarium 在 z11 及以上把海面写成恒定的 0.00（实测东海一整块海域
    100% 都是 0.0），那里没有陆地/水域之分；再高的倍级只能借用 z10 的
    高程判断水下还是陆地。分辨率低一些无妨——它只用来回答「这里是不是
    真的在水下」，不需要对齐山影。

    返回 out_h×out_w 的嵌套列表，覆盖同一 tileBbox。
    """
    z = max_z
    x0, y0 = lonlat_to_tile(west, north, z)
    x1, y1 = lonlat_to_tile(east, south, z)
    nx, ny = x1 - x0 + 1, y1 - y0 + 1
    gw, gh = nx * 256, ny * 256
    g = [[0.0] * gw for _ in range(gh)]
    for tx in range(x0, x1 + 1):
        for ty in range(y0, y1 + 1):
            data = fetch_tile(z, tx, ty)
            if not data:
                continue
            tw, th, rows = decode_png_rgb(data)
            for r in range(th):
                gy = (ty - y0) * 256 + r
                if not (0 <= gy < gh):
                    continue
                grow = g[gy]
                row = rows[r]
                ox = (tx - x0) * 256
                for c in range(tw):
                    gx = ox + c
                    if 0 <= gx < gw:
                        grow[gx] = (row[c * 3] * 256 + row[c * 3 + 1]
                                    + row[c * 3 + 2] / 256.0 - 32768.0)
    out = [[0.0] * out_w for _ in range(out_h)]
    # 拼接网格覆盖的是 z10 整瓦片，比请求的 bbox 可能略大（z11 视图的
    # 瓦片边界与 z10 不对齐时，西/北会多出最多一整块 z10 瓦片）。必须
    # 按经纬度逐点重采样，不能把两者当成同一范围——错位一格参照高程就
    # 会把陆地判成水下，假海回收随之失效。
    tb0 = tile_bbox(x0, y0, z)
    tb1 = tile_bbox(x1, y1, z)
    gw_west, g_north, gw_east, g_south = tb0[0], tb0[3], tb1[2], tb1[1]
    g_my_n = math.asinh(math.tan(math.radians(g_north)))
    g_my_s = math.asinh(math.tan(math.radians(g_south)))
    g_span = (g_my_n - g_my_s) or 1e-9
    o_my_n = math.asinh(math.tan(math.radians(north)))
    o_my_s = math.asinh(math.tan(math.radians(south)))
    o_span = (o_my_n - o_my_s) or 1e-9
    for y in range(out_h):
        my_y = o_my_n - (y + 0.5) / out_h * o_span
        sy = min(gh - 1, max(0, int((g_my_n - my_y) / g_span * gh)))
        grow = g[sy]
        orow = out[y]
        for x in range(out_w):
            lon = west + (x + 0.5) / out_w * (east - west)
            sx = min(gw - 1, max(0, int((lon - gw_west) / (gw_east - gw_west) * gw)))
            orow[x] = grow[sx]
    return out


def reclaim_mask(sea: bytearray, land: bytearray,
                 elev: "list[list[float]]", w: int, h: int,
                 thr: float = -2.0, deep: float = -8.0,
                 enclosed: bool = False) -> int:
    """把并集内的「假海」收回成陆地（原地改 sea），返回收回的像素数。

    判据是**水深**，不是位置。z11 及以上 terrarium 的海面恒为 0.00，那里
    没有水深信息；本函数因此要求调用方传入「还有水深的那一级」的高程
    elev（z<=10 时就是本视图自己的网格，更高倍级用 z10 网格）。

    为什么不能一刀切：政区多边形并不都是纯陆地。上海浦东、崇明，舟山，
    澳门的边界本身就画在海上，polygon 内部的水是真水；江苏沿海各市则是
    纯陆地多边形。只按「在并集内」删，会把真海湾和太湖一起填成陆——实测
    上海长江口、杭州湾各有一片真水被误填。

    两条判据，各管一半：

    1. 逐像素浅收（thr = -2 m）：泛洪误判只发生在「平原高程 <= 0」的近岸
       低地——那里参考高程是 0 ~ -1 m 量级；真正的海、湖、河口至少有几米
       深。实测江苏 z9 并集内海像素：>0 m 4511、-1~0 m 360，而真水湖
       （太湖 -30 m）和上海长江口（z10 -6~-12 m）都远低于阈值。

    2. 整块深联收（deep = -8 m）：单靠浅收仍有漏网——江苏沿海平原在
       terrarium 里整片量化在 -2/-3/-4 m（实测盐城近岸 5 km 内海与平原
       同在 -1 m 量级），这些平原上的 -2 m 以下「台地」浅收够不着。但它们
       与真海有一个硬差别：**连不连得上深水**。真河道、真海湾（长江口
       -10~-30 m、近岸海 -13 m）必然与 <= -8 m 的像素连通；平原台地四周
       都是浅水，永远连不上。从所有深像素出发沿并集内海泛洪，泛不到的
       连通块整块收回。实测盐城 z11：孤立浅块 30,604 px 全收，长江口、
       上海河口只各损失 454 px 的浅缘。

    这只回收「海→陆」，不会新增海；并集外的真海一个像素都不动。

    第三条判据（enclosed，仅全国底图 z6 启用）：「整块被并集包住」。
    z6 一格 4 km，浅海与平原的高程差被降采样抹平——渤海湾浅滩只有
    -2~-9 m，与江苏假海同档，阈值再也分不开；而平原上的 DEM 噪声偶尔
    会掉到 -8 m 以下，反过来成了「深水种子」，把假海整块救活。这一级
    唯一还分得开的是**拓扑**：真海湾、河口、湖泊都必然与并集外的海相
    连（中国多边形的海岸线在那里开口），假海则整块封在陆地中间。实测
    全国图 316 个并集内海连通块里，封闭的只有 3 块、共 105 px，全部在
    盐城沿海；渤海、辽东、雷州、海南、港澳的真水全都 edge > 0。
    """
    n = 0
    ew = len(elev[0]) if elev else 0
    eh = len(elev) if elev else 0
    sx = max(1e-9, w / ew) if ew else 1.0
    sy = max(1e-9, h / eh) if eh else 1.0

    # 并集内海的参考高程行缓存
    def ref_row(y: int) -> "list[float] | None":
        return elev[min(eh - 1, int(y / sy))] if eh else None

    def ref_at(row, x: int) -> float:
        return row[min(ew - 1, int(x / sx))] if row else 0.0

    # 1) 逐像素：浅（平原高程）——泛洪灌错了，收回
    for y in range(h):
        row = ref_row(y)
        base = y * w
        for x in range(w):
            i = base + x
            if (sea[i] and land[i]) and ref_at(row, x) > thr:
                sea[i] = 0
                n += 1

    # 2) 整块：从深像素沿「并集内海」泛洪，泛不到的连通块全是平原台地
    if ew and eh:
        seen = bytearray(w * h)
        stack: list[int] = []
        for y in range(h):
            row = ref_row(y)
            base = y * w
            for x in range(w):
                i = base + x
                if (sea[i] and land[i] and not seen[i]
                        and ref_at(row, x) <= deep):
                    seen[i] = 1
                    stack.append(i)
        while stack:
            i = stack.pop()
            y, x = divmod(i, w)
            for k in ((i - 1 if x else -1), (i + 1 if x + 1 < w else -1),
                      (i - w if y else -1), (i + w if y + 1 < h else -1)):
                if k >= 0 and sea[k] and land[k] and not seen[k]:
                    seen[k] = 1
                    stack.append(k)
        for i in range(w * h):
            if sea[i] and land[i] and not seen[i]:
                sea[i] = 0
                n += 1

    # 3) 封闭块：完全不接触并集外的海 → 陆地中间的假海（仅 z6 启用）
    if enclosed:
        seen = bytearray(w * h)
        stack: list[int] = []
        for i in range(w * h):
            if sea[i] and land[i] and not seen[i]:
                seen[i] = 1
                stack.append(i)
                comp: list[int] = []
                open_edge = False
                while stack:
                    j = stack.pop()
                    comp.append(j)
                    y, x = divmod(j, w)
                    # 贴图像边的块看不到外面，不能断定是封闭的——按开放处理
                    if not (x and x + 1 < w and y and y + 1 < h):
                        open_edge = True
                    for k in ((j - 1 if x else -1), (j + 1 if x + 1 < w else -1),
                              (j - w if y else -1), (j + w if y + 1 < h else -1)):
                        if k < 0:
                            continue
                        if not land[k]:
                            open_edge = True
                        elif sea[k] and not seen[k]:
                            seen[k] = 1
                            stack.append(k)
                if not open_edge:
                    for j in comp:
                        sea[j] = 0
                        n += 1
    return n


def land_mask(geo_path: pathlib.Path,
              west: float, south: float, east: float, north: float,
              w: int, h: int, ss: int = 2) -> bytearray:
    """矢量陆地掩膜：该政区多边形并集在成品像素上的覆盖（1 = 陆地）。

    terrarium 是「地表高程」而非水深：近海平原若低于它的零面（江苏沿海
    实测 -1~-3 m），`e <= 0` 的泛洪会顺着平原一路灌进内陆，把整片海岸
    平原涂成海色（z9 江苏 1.9 万像素，盐城一带最宽处约 15 km）。高程本身
    分不开「平原」与「浅海」——两者都在 -1~-3 m——唯一的权威海岸线就是
    地图上画的那条：本视图 geo/{ad}.json 的多边形并集。

    这里只在下游用于「把并集内的假海收回成陆地」，不拿来判海：政区多边形
    包含大片水域（三沙 96%、舟山诸水道），反向使用会把海峡填成陆地。

    扫描线按 nonzero 绕数填充：同一视图中相邻区县的公共边会被两个环各
    经过一次、方向相反，绕数抵消，不会漏填或重填。每行在 ss 倍超采样下
    统计覆盖，>= 50% 记为陆地（与山的轮廓对齐到半像素）。
    """
    data = json.loads(geo_path.read_text(encoding="utf-8"))
    feats = data.get("features") or [data]
    SW, SH = w * ss, h * ss
    my_s = math.asinh(math.tan(math.radians(south)))
    my_n = math.asinh(math.tan(math.radians(north)))
    span = (east - west) or 1e-9
    vspan = (my_n - my_s) or 1e-9

    def px(lon: float) -> float:
        return (lon - west) / span * SW

    def py(lat: float) -> float:
        return (my_n - math.asinh(math.tan(math.radians(lat)))) / vspan * SH

    rows: list[list[tuple[float, int]]] = [[] for _ in range(SH)]
    for f in feats:
        props = f.get("properties") or {}
        if str(props.get("adcode", "")).endswith("_JD"):
            continue                       # 九段线只是示意线，不是陆地
        g = f.get("geometry") or {}
        if g.get("type") == "Polygon":
            polys = [g["coordinates"]]
        elif g.get("type") == "MultiPolygon":
            polys = g["coordinates"]
        else:
            continue
        for poly in polys:
            for ring in poly:
                k = len(ring)
                for i in range(k):
                    lon1, lat1 = ring[i][0], ring[i][1]
                    lon2, lat2 = ring[(i + 1) % k][0], ring[(i + 1) % k][1]
                    if lat1 == lat2:
                        continue
                    xa, ya = px(lon1), py(lat1)
                    xb, yb = px(lon2), py(lat2)
                    d = 1 if yb > ya else -1
                    if ya > yb:
                        xa, ya, xb, yb = xb, yb, xa, ya
                    r0 = max(0, int(math.ceil(ya - 0.5)))
                    r1 = min(SH - 1, int(math.ceil(yb - 0.5)) - 1)
                    if r1 < r0:
                        continue
                    dx = (xb - xa) / (yb - ya)
                    for r in range(r0, r1 + 1):
                        rows[r].append((xa + (r + 0.5 - ya) * dx, d))

    raw = bytearray(SW * SH)
    for r in range(SH):
        ev = rows[r]
        if not ev:
            continue
        ev.sort()
        wind = 0
        prev = None
        base = r * SW
        for x, d in ev:
            if wind and prev is not None:
                a = max(0, int(math.ceil(prev - 0.5)))
                b = min(SW - 1, int(math.ceil(x - 0.5)) - 1)
                if b >= a:
                    raw[base + a:base + b + 1] = b"\x01" * (b - a + 1)
            wind += d
            prev = x

    half = ss * ss / 2.0
    cov = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            n = 0
            for dy in range(ss):
                b0 = (y * ss + dy) * SW + x * ss
                n += sum(raw[b0:b0 + ss])
            if n >= half:
                cov[y * w + x] = 1
    return cov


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

    # 假海收回：terrarium 的零面在江苏沿海平原之上，泛洪会把平原当海。
    # 只在「本视图的矢量并集内」动手，而且只收回**浅**的那部分——判据用
    # 还有水深的参考高程（见 reclaim_mask / bathymetry）：平原 0~-1 m，
    # 真海/湖/河口至少几米深。一刀切会把长江口、杭州湾、太湖一起填成陆。
    #
    # 全国底图（z6）也要做。它曾按「跨国误删风险」排除，结果江苏沿海的
    # 假海楔形（119.44-120.81E, 33.17-34.67N）一直留在全国图上，比省级
    # 视图显眼得多。z6 两级判据分得比任何省级视图都开：楔形区高程
    # -0.2 ~ -4.5 m，开放海域 -47 ~ -91 m，实测收回 1,133 px。
    # 并集只取 100000 中国多边形，境外的海一个像素都不动。
    gpath = GEO / f"{name}.json"
    if gpath.exists():
        tb = tile_bbox(x0, y0, z)
        te = tile_bbox(x1, y1, z)
        land = land_mask(gpath, tb[0], te[1], te[2], tb[3], W2, H2)
        if z <= 10:
            ref = grid                 # 本级就有水深
        else:
            # z11+ 的海面在 terrarium 里恒为 0，借 z10 的高程判断
            ref = bathymetry(tb[0], te[1], te[2], tb[3],
                             max(1, W2 // 2), max(1, H2 // 2))
        # 浅收阈值随网格尺度走。z9 一格 0.5 km 时江苏沿海平原的 DEM 读
        # -1~-2 m，与近岸浅海都卡在 -2 m 阈值附近，默认阈值够用；z6 一格
        # 4 km，同一片平原被量化到 -1~-7 m，与近岸真海同档——盐城沿海因此
        # 留下 159 px 连通块，成品上是一道深入内陆约 60 km 的白色缺口。
        # 实测江苏窗口：thr=-2 收 352 px、-4 收 529 px、-6 再只多 24 px；
        # 120.06E,33.78N / 120.16E,33.72N 两块假海在 -4 时全部变陆，
        # 再往下收的是灌河口、海州湾一类真水。故 z6 用 -4 m。
        thr = -4.0 if z <= 6 else -2.0
        n = reclaim_mask(sea, land, ref, W2, H2, thr=thr, enclosed=(z <= 6))
        if n:
            print(f"[{name}] 并集内收回假海 {n} px")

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
    webp = encode_webp(W2, H2, bytes(rgba))
    fname = f"{name}.webp"
    (OUT / fname).write_bytes(webp)
    # 图片实际覆盖的是完整瓦片范围，不是政区 bbox——小政区（如澳门）
    # 不足一瓦时两者差得很远，前端必须按 tileBbox 定位才不会拉伸变形。
    tb = tile_bbox(x0, y0, z)
    te = tile_bbox(x1, y1, z)
    tile_bbox_out = [tb[0], te[1], te[2], tb[3]]
    meta = {
        "name": name,
        # 前端按 meta.file 取图，不再自己拼扩展名（PNG→WebP 时老缓存不易出错）
        "file": fname,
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
    print(f"[{name}] 写出 {OUT / fname}（{len(webp) // 1024} KB）")
    return True


def reencode(name: str) -> bool:
    """旧 PNG → WebP，不改像素、不改 meta 的 tileBbox。

    早期的图是 RGBA PNG（~1 B/px）；前端已改用 meta.file，仓库里不必再留
    两份。png 读完即删——体积是 WebP 的 10 倍，留着只会让 clone 变慢。
    """
    png = OUT / f"{name}.png"
    mp = OUT / f"{name}.meta.json"
    if not png.exists() or not mp.exists():
        print(f"[{name}] 缺 PNG 或 meta，跳过")
        return False
    meta = json.loads(mp.read_text(encoding="utf-8"))
    w, h = meta["size"]
    try:
        from PIL import Image
    except ImportError:
        raise SystemExit(
            "编码 WebP 需要 Pillow：uv run --with pillow python fetch_terrain.py --reencode")
    img = Image.open(png).convert("RGBA")
    if img.size != (w, h):
        raise ValueError(f"[{name}] PNG 尺寸 {img.size} 与 meta {w},{h} 不符")
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=88, method=5)
    data = buf.getvalue()
    before = png.stat().st_size
    fname = f"{name}.webp"
    (OUT / fname).write_bytes(data)
    meta["file"] = fname
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                  encoding="utf-8")
    png.unlink()
    print(f"[{name}] PNG {before // 1024} KB → WebP {len(data) // 1024} KB")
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
    g.add_argument("--cities", action="store_true",
                   help="所有市级 geo 文件（331 个）；已生成者跳过，可断点续跑")
    g.add_argument("--reencode", action="store_true",
                   help="把已有的 {ad}.png 转成 {ad}.webp 并删掉 PNG")
    g.add_argument("--adcode", metavar="AD")
    ap.add_argument("--redownload", action="store_true")
    ap.add_argument("--force", action="store_true",
                    help="已有成品也重新生成（默认跳过，便于断点续跑）")
    ap.add_argument("--shard", metavar="I/N",
                    help="只跑目标排序后的第 I 份（1 起，共 N 份）。"
                         "多进程并跑用，如 --cities --shard 2/6")
    a = ap.parse_args()

    CACHE.mkdir(parents=True, exist_ok=True)
    if a.reencode:
        n = 0
        pngs = sorted(OUT.glob("??????.png"))
        for p in pngs:
            if reencode(p.stem):
                n += 1
        print(f"完成 {n}/{len(pngs)}")
        return 0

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
    if a.cities:
        seen = {t[0] for t in targets}
        for p in sorted(GEO.glob("??????.json")):
            if p.stem.endswith("0000") or p.stem in seen:
                continue
            bb = fc_bbox(p)
            # 目标宽 900 而非省的 700：市域会被 fitExtent 铺满视口宽，
            # 900px 的成品只放大 1.5 倍，山影仍是平滑过渡；再低就开始
            # 看出插值糊。代价是少数小市要 z12/z13——只有 5 个市到 z13。
            targets.append((p.stem, bb, pick_zoom(bb, 9, 900)))

    n = skipped = 0
    t0 = time.time()
    if a.shard:
        try:
            i, parts = (int(v) for v in a.shard.split("/"))
        except ValueError:
            print("--shard 需形如 2/6"); return 1
        if not (1 <= i <= parts):
            print("--shard 的序号超出范围"); return 1
        targets = targets[i - 1::parts]
        print(f"分片 {i}/{parts}：{len(targets)} 个目标")
    for k, (name, bbox, z) in enumerate(targets, 1):
        if not a.force and not a.redownload and (OUT / f"{name}.webp").exists():
            skipped += 1
            continue
        print(f"—— {k}/{len(targets)} {name}")
        if build(name, bbox, z, a.redownload):
            n += 1
        if k % 10 == 0 or k == len(targets):
            el = time.time() - t0
            print(f"进度 {k}/{len(targets)}，已生成 {n}，跳过 {skipped}，"
                  f"用时 {el / 60:.1f} 分钟")
    print(f"完成 {n}/{len(targets)}（跳过已有 {skipped}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
