# assets/terrain — 地势底图

由 `tools/fetch_terrain.py` 预生成的山影 + 高程着色 PNG，一张对应一个省级
政区（{adcode}.png），配套 {adcode}.meta.json 记录 bbox/zoom/瓦片范围。

前端：`assets/js/map.js` 的 `map-terrain` 层在省/市级 mercator 视图下把它
垫在政区板块之下（`#btn-terrain` 可开关）。两层结构：全国 z7 底图铺满视口，
其上叠省级 z9 精图。

## meta 字段

- `bbox` — 政区边界的经纬度范围（[west, south, east, north]）
- `tileBbox` — **图片实际覆盖的完整瓦片范围**。前端必须按它定位：
  图片是整瓦拼接的，小政区（如澳门不足一瓦）与 `bbox` 差得很远，
  按 `bbox` 贴会拉伸变形、与政区边界错位。
- `zoom` / `tiles` / `size` — 瓦片级别、瓦片索引范围、成品像素尺寸

PNG 为 RGBA（colortype 6），省图边缘有 24px alpha 羽化，前端用
`feColorMatrix` 把 alpha 取反作底图遮罩，让两层不透明度平滑过渡、
不出现「两层都半透露出底色」的亮环。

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
uv run python tools/fetch_terrain.py --all          # 全国 + 34 省（有瓦片缓存，断点续跑）
uv run python tools/fetch_terrain.py --adcode 410000  # 单省
```

瓦片缓存在 `tools/_terrain_cache/`（gitignore）。参数：全国 z7、每省 z9、
2 倍降采样；改色带/浓度见 fetch_terrain.py 的 RAMP 与 style.css 的
`--terrain-strength`。
