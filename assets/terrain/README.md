# assets/terrain — 地势底图

由 `tools/fetch_terrain.py` 预生成的山影 + 高程着色图，一张对应一个政区
（`{adcode}.webp`），配套 `{adcode}.meta.json` 记录 `file`/bbox/zoom/瓦片范围。
覆盖全国（z6 宽幅底图）、34 个省级行政区、全部市级政区。

前端：`assets/js/map.js` 的 `map-terrain` 层在省/市级 mercator 视图下把它
垫在政区板块之下（`#btn-terrain` 可开关）。两层结构：全国 z6 底图铺满视口，
其上叠当前视图自己的精图（省图，或市/区县视图的市图）；某市缺图时才退回
省图，并把整组浓度压到 `--terrain-strength` 的 0.42 倍（`has-sharp-terrain`
类），放大的省图只当淡底纹。

全国底图的覆盖范围不是中国边界，而是 `NATIONAL_EXTENT`（东经 11.25°–180°、
北纬 20°S–70°N 的东亚与西太平洋；西缘取 z6 的瓦片边界）。`fitExtent` 把
中国铺满视口后，图幅之外左右各约 20% 是页面底色——即「白边」。底图取
宽幅后，1400–3440px（21:9）的视口都能铺满。z6 而非 z7：覆盖面积是原来的
4 倍多，z7 要 30 MB；z6 在视口里每屏像素约 4 km 地距，仍有约 1.8 倍过采样，
看不出模糊。

瓦片不能跨 180° 经线，图片到东经 180° 就结束。超宽屏上 180° 以东的那条
由 `.map-ocean` 矩形（海色）垫底——它现在在所有平面视图里都垫着，不只是
世界平面图。

AWS 偶尔会间歇性 5xx/reset（一次 660 张里失败 31 张，重跑即全部成功）。
缺瓦片用上一级父瓦片放大补齐（见下），不会在画面里留下方块。

## WebP 与体积

PNG 的 RGBA 压缩率约 1 B/px：省图 139 MB，331 张市图再要 380 MB，仓库放不下。
现统一为 WebP q88（Pillow `method=5`）：省图/全国 139 MB → 16 MB，市图整套
约 40 MB，`assets/terrain/` 合计仍在一百 MB 以内。alpha 通道无损（羽化边缘
逐像素不变），RGB 平均误差 1–2，肉眼不可辨。

- 编码 WebP **需要 Pillow**：`uv run --with pillow python tools/fetch_terrain.py ...`
- 纯 stdlib 仍可解码 terrarium 瓦片、算山影，只是出图必须带 Pillow。
- 文件名以 meta 的 `file` 字段为准，前端不拼扩展名（`map.js` 的
  `placeTerrainImage` 读 `meta.file`，缺失时退回 `{ad}.png`）。

## meta 字段

- `file` — 图片文件名（当前一律 `{adcode}.webp`）
- `bbox` — 政区边界的经纬度范围（[west, south, east, north]）
- `tileBbox` — **图片实际覆盖的完整瓦片范围**。前端必须按它定位：
  图片是整瓦拼接的，小政区（如澳门不足一瓦）与 `bbox` 差得很远，
  按 `bbox` 贴会拉伸变形、与政区边界错位。
- `zoom` / `tiles` / `size` — 瓦片级别、瓦片索引范围、成品像素尺寸

成品图**不裁切**到政区 bbox：实测 331 个市里 bbox+8% 已覆盖整幅瓦片范围的
过半，裁切只省几个百分点；而宽屏视口常比市域更宽，裁过的图会让两侧露底。
保留整瓦范围，宽屏上精图还能多盖住一些邻域。羽化 24px alpha 让图的四边
渐隐到全国底图，不出现硬边。

前端把两层（全国 z6 底图 + 本级精图）放进同一个 `<g class="terrain-layer">`，
先在全不透明下合成，再整组按 `--terrain-strength` 半透；精图靠自身的
alpha 羽化渐隐到底图上。

不能给两张图各设半透：过渡带里两层同时半透，合成覆盖率是
`1-(1-a)²`（a=0.62 时约 0.86），比两侧更实，画面上是一条暗线。

## 海面

高程 ≤ 0 **且与图边 4-连通** 的像素一律平涂 `#DDE7F3`（与 `.map-ocean`
同色），**不做山影**。terrarium 的负高程来自 ETOPO1 海底地形，z9 下放大
成一片灰绿噪点，海岸省份（海南尤其明显）整幅图会被搅浑。海面平涂后，
陆地与海洋一眼可分，也与世界平面图的海洋底色统一。

为什么不能只按高程判海：terrarium 把 0～1 米的平地截断成恰好 0，香港
新界、珠三角填海区的真实低地成片是 0 米；而近海平原与浅滩又有 ±1 m 的
逐像素噪声。只按 `e <= 0` 判，香港一幅图会多出 1827 个海色碎洞，江苏
整片平原被打成椒盐。所以从图片四边沿 `e <= 0` 泛洪，只有泛到的才算海；
吐鲁番盆地（-154 m）在内陆，不会被误判成海。

## 降采样与海岸线

所有分析都在成品尺度上做：先 2×2 **块均值**降采样，再做 5×5 中值滤波
（只作用于 ±20 m 的低海拔带）、海陆泛洪、一次 3×3 多数表决、Horn 山影。

隔点采样是不行的：噪声逐像素存在，隔点等于随机丢掉一半像素，海岸线会
碎成虚线（香港、江苏沿海实测）。块均值把噪声平均掉，又保住高程量级。

山影用标准 Lambert 公式
`sin(alt)·cos(slope) + cos(alt)·sin(slope)·cos(az−aspect)`，再归一化到
0..1（平地 0.5）。曾经把第一项误写成 `cos(az)`、算出的 slope 根本没用，
任何非平地都拿到满幅明暗，海岸 0/1 交替就被打成椒盐。

山影还要按像素地距做垂直夸张：成品像素在 z6 代表约 4300 m、z7 约 2150 m、
z9 约 500 m，真实坡度只有几度，不夸张的话整幅图是一片纯色（实测明暗
标准差 0.03）。`z_factor = 8·cell_m/500`——z6 约 69、z7 约 34、z9 约 8、
z12 约 1。固定倍数只能让一种级别好看：8 在 z9 合适，放到 z6 就只有八分
之一强度，全国图糊成一片。

## 高倍级（z13 以上）

z13 起 terrarium 的数据是 DSM，含建筑屋顶与街道。澳门 z15（8.9 m/px）
的填海区街道高程恰好是 0 且与海连通，按成品分辨率泛洪会把整片街区判成
海，画面上是一层白色网状碎块。所以海陆掩膜先在约 60–70 m 的块均值尺度
上判（街道被相邻陆地平均掉），再按成品分辨率的 `e <= 0` 收边，海岸线
不会退化成 8 像素见方的台阶。山影另用 3×3 均值后的高程，避免建筑尺度的
起伏在平地上浮成一层脏纹路。

## zoom 选择

- 全国底图 z6（东亚宽幅，成品 3840×2816）
- 省级：z9 起，成品宽度不足 700px 时逐级提级：京津 z10/z11、上海 z11、
  宁夏 z10、香港 z12、澳门 z15。不提级的话澳门 z9 只有 128px，铺满
  1400px 视口要放大 11 倍。
- 市级：目标宽 900（省是 700）。市域会被 `fitExtent` 铺满视口宽，900px
  的成品在 1400px 视口只放大 1.5 倍，山影仍是平滑过渡；再低就开始看出
  插值糊。实测 331 市分布 z9×6、z10×29、z11×106、z12×32、z13×2，
  单张中位 140 KB。

AWS 偶尔会间歇性 5xx / 连接 reset（一次 660 张里失败 31 张，重跑即全部
成功）。缺瓦片不能留空：网格初值是 0.0，会被当成海面平涂成一块灰蓝矩形。
`build()` 用上一级父瓦片放大补齐——分辨率减半，但位置与色调正确。

## 数据来源与许可

- 数据：Mapzen Terrain Tiles（AWS Open Data）
  https://registry.opendata.aws/terrain-tiles/
  terrarium 编码 PNG，`elev = R*256 + G + B/256 − 32768`
- 中国境内源数据：SRTM 与 GMTED2010（USGS，公有领域）、ETOPO1
  （NOAA，公有领域）——均为美国联邦政府作品，派生图可再分发
- 页脚 attribution 已在 index.html；本文件为完整记录：
  > Terrain data: Mapzen terrain tiles (AWS Open Data), containing
  > SRTM/GMTED2010 courtesy of the U.S. Geological Survey and ETOPO1
  > courtesy of NOAA.

## 再生成

```bash
# 全部省级（全国 + 34 省），有缓存，断点续跑
uv run --with pillow python tools/fetch_terrain.py --all
# 全部市级（331 个），已生成者跳过
uv run --with pillow python tools/fetch_terrain.py --cities
# 单个政区（省或市都行）
uv run --with pillow python tools/fetch_terrain.py --adcode 410100
# 旧的 PNG 一次性转 WebP（就地替换，删 PNG）
uv run --with pillow python tools/fetch_terrain.py --reencode
```

`--cities` 很吃时间（44,733 张瓦片，单进程约 1 小时）。多进程并跑用
`--shard I/N` 切分目标，如 6 个进程各跑 `--cities --shard 1/6` … `6/6`；
输出互不重叠，瓦片缓存允许并发写（极小概率写坏一张，重跑该政区即可）。

瓦片缓存在 `tools/_terrain_cache/`（gitignore）。改色带/浓度见 fetch_terrain.py
的 `RAMP` 与 style.css 的 `--terrain-strength`。
