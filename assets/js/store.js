/* store.js — 数据加载与缓存
 *
 * 职责：
 *  1. 加载 geo/ 下的边界数据（世界 TopoJSON / 中国·省·市 GeoJSON）
 *  2. 加载 data/places/{adcode}.json 条目
 *  3. 维护 adcode → 层级 的映射，供地图下钻决策
 *
 * 世界地图的特殊处理：world-atlas 用 ISO 3166-1 数字码（中国=156），
 * 而中国行政区划用 adcode（中国=100000）。这里做一次映射。
 */

const Store = (() => {
  // 世界地图中，可下钻到中国地图的国家/地区 → 对应 adcode
  // 台湾（ISO 158）是中国领土，映射到中国的省级条目 710000。
  const WORLD_TO_ADCODE = {
    "156": "100000",   // China → 中国
    "158": "710000",   // Taiwan → 台湾省（中国）
  };
  // 反向：adcode → 世界地图 id
  const ADCODE_TO_WORLD = { "100000": "156", "710000": "158" };

  // 已知没有下级边界文件的 adcode（DataV 对无下级者返回 404），避免无谓请求
  const NO_CHILD = new Set([
    "710000",   // 台湾省（无下级区划）
    "419001",   // 济源市（省直辖县级市，无下级）
    "429004",   // 仙桃市（省直辖县级行政区，无下级）
    "429005",   // 潜江市
    "429006",   // 天门市
    "429021",   // 神农架林区
  ]);

  const geoCache = new Map();
  const terrainCache = new Map();
  const geoMiss = new Set();   // 已确认无下级边界的 adcode
  const placeCache = new Map();
  let index = null;

  async function getJSON(url) {
    const res = await fetch(url, { cache: "no-cache" });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText} — ${url}`);
    return res.json();
  }

  /** 加载边界数据。key 为 "world" 或 adcode 字符串。 */
  async function geo(key) {
    if (geoCache.has(key)) return geoCache.get(key);
    const file = key === "world" ? "world-110m.json" : `${key}.json`;
    const data = await getJSON(`geo/${file}`);
    geoCache.set(key, data);
    return data;
  }

  /** 该 key 是否已有本地边界缓存（不发起网络请求）。 */
  function hasGeo(key) {
    return geoCache.has(key);
  }

  /** 加载条目索引（只含已建条目）。 */
  async function getIndex() {
    if (index) return index;
    try {
      index = await getJSON("data/index.json");
    } catch {
      index = { places: [] };
    }
    seedGeoMiss(index);
    return index;
  }

  /** 地势底图 meta（assets/terrain/{ad}.meta.json）。无文件返回 null。 */
  async function terrainMeta(ad) {
    if (terrainCache.has(ad)) return terrainCache.get(ad);
    let meta = null;
    try { meta = await getJSON(`assets/terrain/${ad}.meta.json`); }
    catch { meta = null; }
    terrainCache.set(ad, meta);
    return meta;
  }

  /**
   * 由索引推导「没有自己的 geo 文件」的 adcode，预先填进 geoMiss。
   *
   * 原来是手维护的 NO_CHILD 白名单（台湾、济源、湖北 4 个省直辖县级行政区），
   * 只在「县」这一级靠 canDrill 的 level==="county" 短路掉请求。本轮新增了
   * 144 个 level 为 city、但 DataV 没有下级边界的单位——北京/上海/天津/重庆
   * 下辖的区、以及海南 469xxx、新疆 659xxx 的省直辖县级行政区——它们既不是
   * county，就不在旧白名单里，于是每次进页面都实打实发一个必然 404 的请求。
   *
   * 判据取自索引本身：一个 city/province 条目若无任何子条目的 parent 指向它，
   * 就说明没有下级（省直辖县级行政区、直辖市下辖的区都是这种）。
   * 这样新增省份时不必再回来改这个文件。
   */
  function seedGeoMiss(idx) {
    const places = (idx && idx.places) || [];
    if (!places.length) return;
    const hasChild = new Set();
    for (const p of places) {
      if (p.parent) hasChild.add(String(p.parent));
    }
    for (const p of places) {
      const ad = String(p.adcode);
      if (p.level === "country") continue;
      // 省/市没有子条目 → 不可能有下级边界 → 预判为末端，不再发请求。
      if (p.level === "province" || p.level === "city") {
        if (!hasChild.has(ad)) geoMiss.add(ad);
      }
    }
  }

  /** 加载单个条目，不存在返回 null。 */
  async function place(adcode) {
    if (placeCache.has(adcode)) return placeCache.get(adcode);
    let data = null;
    try {
      data = await getJSON(`data/places/${adcode}.json`);
    } catch {
      data = null;
    }
    placeCache.set(adcode, data);
    return data;
  }

  /**
   * 尝试加载某 adcode 的「下级」边界（用于下钻）。
   * 世界 → 若该国有中国映射则返回中国；否则 null。
   * 中国 adcode → geo/{adcode}.json，404 则 null（区县无下级）。
   * 未命中的结果会缓存，避免每次点选末端区县都重复一次 404。
   */
  async function childGeo(adcode) {
    if (adcode === "world") return geo("world");
    const mapped = WORLD_TO_ADCODE[adcode];
    if (mapped) return geo(mapped);
    if (NO_CHILD.has(adcode) || geoMiss.has(adcode)) return null;
    try {
      return await geo(adcode);
    } catch {
      geoMiss.add(adcode);
      return null;
    }
  }

  /** 已知没有下级边界的 adcode（同步判断，不发请求）。 */
  function isTerminal(adcode) {
    return NO_CHILD.has(adcode) || geoMiss.has(adcode);
  }

  /**
   * 该条目是否还能往下钻。用于「点选即下钻」与「渲染成地图还是纯条目」两处，
   * 保证二者判断一致：
   *  - 只有 world/country/province/city 才可能有下级（county 一定是末端）；
   *  - 已确认无边界文件的（台湾省、济源、湖北 4 个省直辖县级行政区）视为末端，
   *    这样点它不会去请求一个必然 404 的 geo 文件、也不会清空地图。
   */
  function canDrill(adcode, item) {
    if (!item || item.level === "county") return false;
    return !isTerminal(adcode);
  }

  /**
   * DataV 的 GeoJSON 环向（winding）与 d3-geo 的球面约定相反：
   * d3 会把每个多边形当成「覆盖全球」，于是 fitExtent 缩到全世界、所有区域塌缩到中心、
   * 标签重叠成一团。这里按 d3 约定重绕环向——若某多边形所围 > 半球则整组环反转
   * （外环与孔洞一起反转，相对关系不变，故有孔洞也安全）。幂等。
   * 注意：world-atlas 走 topojson.feature()，其环向本就正确，不经过这里。
   */
  function rewindFC(fc) {
    const fixPoly = (coords) =>
      d3.geoArea({ type: "Polygon", coordinates: coords }) > 2 * Math.PI
        ? coords.map(r => r.slice().reverse())
        : coords;
    return {
      ...fc,
      features: (fc.features || []).map(f => {
        const g = f.geometry;
        if (!g || !g.coordinates) return f;
        const coordinates =
          g.type === "Polygon" ? fixPoly(g.coordinates)
          : g.type === "MultiPolygon" ? g.coordinates.map(fixPoly)
          : g.coordinates;
        return { ...f, geometry: { ...g, coordinates } };
      }),
    };
  }

  /** 归一化：TopoJSON → GeoJSON FeatureCollection；GeoJSON 重绕环向后返回。 */
  function toFeatureCollection(data) {
    if (!data) return null;
    if (data.type === "Topology") {
      const key = Object.keys(data.objects)[0];
      return topojson.feature(data, data.objects[key]);
    }
    if (data.type === "FeatureCollection") return rewindFC(data);
    if (data.type === "Feature") return rewindFC({ type: "FeatureCollection", features: [data] });
    return null;
  }

  /** 世界 Feature 的 id → adcode（若有）。 */
  function worldIdToAdcode(id) {
    return WORLD_TO_ADCODE[String(id)] || null;
  }

  return { geo, hasGeo, getIndex, place, childGeo, isTerminal, canDrill, toFeatureCollection, worldIdToAdcode, getJSON, terrainMeta };
})();
