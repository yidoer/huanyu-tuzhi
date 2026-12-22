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
  // 台湾（ISO 158）映射到 710000，但 isHiddenAdcode() 会把它从浏览层过滤掉。
  const WORLD_TO_ADCODE = {
    "156": "100000",   // China → 中国
    "158": "710000",   // Taiwan → 台湾省（中国）
  };

  /**
   * 不在站内地图、索引、下辖列表与检索中显示的地区：台湾省（710000）与其 22 个县市。
   * 数据文件与 geo 边界保留在仓库中（来源与许可记录仍在），只在浏览层过滤，
   * 避免以省级条目的形态出现在地图上引起歧义。
   */
  function isHiddenAdcode(adcode) {
    return String(adcode == null ? "" : adcode).startsWith("7100");
  }
  // 世界图上的国名（world-110m 的 ISO 3166-1 数字码 → 简体中文名）。
  // 数据集 world-countries（ccn3 + translations.zho）转简体后落成这张表，
  // 只补数据、不改几何：GeoJSON 自带的 properties.name 是英文（Fiji、Niger），
  // 悬停提示与球面标注都读它，中文站上会出现「Niger」这种名字。174 条对得上
  // 110m 全部板块，唯一例外是科索沃（该数据集没有它的 ISO 数字码，保留英文名）。
  const WORLD_NAME_ZH = {
    "004": "阿富汗",
    "008": "阿尔巴尼亚",
    "010": "南极洲",
    "012": "阿尔及利亚",
    "024": "安哥拉",
    "031": "阿塞拜疆",
    "032": "阿根廷",
    "036": "澳大利亚",
    "040": "奥地利",
    "044": "巴哈马",
    "050": "孟加拉国",
    "051": "亚美尼亚",
    "056": "比利时",
    "064": "不丹",
    "068": "玻利维亚",
    "070": "波斯尼亚和黑塞哥维那",
    "072": "博茨瓦纳",
    "076": "巴西",
    "084": "伯利兹",
    "090": "所罗门群岛",
    "096": "文莱",
    "100": "保加利亚",
    "104": "缅甸",
    "108": "布隆迪",
    "112": "白俄罗斯",
    "116": "柬埔寨",
    "120": "喀麦隆",
    "124": "加拿大",
    "140": "中非共和国",
    "144": "斯里兰卡",
    "148": "乍得",
    "152": "智利",
    "156": "中国",
    "158": "台湾",
    "170": "哥伦比亚",
    "178": "刚果共和国",
    "180": "刚果民主共和国",
    "188": "哥斯达黎加",
    "191": "克罗地亚",
    "192": "古巴",
    "196": "塞浦路斯",
    "203": "捷克",
    "204": "贝宁",
    "208": "丹麦",
    "214": "多米尼加",
    "218": "厄瓜多尔",
    "222": "萨尔瓦多",
    "226": "赤道几内亚",
    "231": "埃塞俄比亚",
    "232": "厄立特里亚",
    "233": "爱沙尼亚",
    "238": "福克兰群岛",
    "242": "斐济",
    "246": "芬兰",
    "250": "法国",
    "260": "法属南部和南极领地",
    "262": "吉布提",
    "266": "加蓬",
    "268": "格鲁吉亚",
    "270": "冈比亚",
    "275": "巴勒斯坦",
    "276": "德国",
    "288": "加纳",
    "300": "希腊",
    "304": "格陵兰",
    "320": "危地马拉",
    "324": "几内亚",
    "328": "圭亚那",
    "332": "海地",
    "340": "洪都拉斯",
    "348": "匈牙利",
    "352": "冰岛",
    "356": "印度",
    "360": "印度尼西亚",
    "364": "伊朗",
    "368": "伊拉克",
    "372": "爱尔兰",
    "376": "以色列",
    "380": "意大利",
    "384": "科特迪瓦",
    "388": "牙买加",
    "392": "日本",
    "398": "哈萨克斯坦",
    "400": "约旦",
    "404": "肯尼亚",
    "408": "朝鲜",
    "410": "韩国",
    "414": "科威特",
    "417": "吉尔吉斯斯坦",
    "418": "老挝",
    "422": "黎巴嫩",
    "426": "莱索托",
    "428": "拉脱维亚",
    "430": "利比里亚",
    "434": "利比亚",
    "440": "立陶宛",
    "442": "卢森堡",
    "450": "马达加斯加",
    "454": "马拉维",
    "458": "马来西亚",
    "466": "马里",
    "478": "毛里塔尼亚",
    "484": "墨西哥",
    "496": "蒙古",
    "498": "摩尔多瓦",
    "499": "黑山",
    "504": "摩洛哥",
    "508": "莫桑比克",
    "512": "阿曼",
    "516": "纳米比亚",
    "524": "尼泊尔",
    "528": "荷兰",
    "540": "新喀里多尼亚",
    "548": "瓦努阿图",
    "554": "新西兰",
    "558": "尼加拉瓜",
    "562": "尼日尔",
    "566": "尼日利亚",
    "578": "挪威",
    "586": "巴基斯坦",
    "591": "巴拿马",
    "598": "巴布亚新几内亚",
    "600": "巴拉圭",
    "604": "秘鲁",
    "608": "菲律宾",
    "616": "波兰",
    "620": "葡萄牙",
    "624": "几内亚比绍",
    "626": "东帝汶",
    "630": "波多黎各",
    "634": "卡塔尔",
    "642": "罗马尼亚",
    "643": "俄罗斯",
    "646": "卢旺达",
    "682": "沙特阿拉伯",
    "686": "塞内加尔",
    "688": "塞尔维亚",
    "694": "塞拉利昂",
    "703": "斯洛伐克",
    "704": "越南",
    "705": "斯洛文尼亚",
    "706": "索马里",
    "710": "南非",
    "716": "津巴布韦",
    "724": "西班牙",
    "728": "南苏丹",
    "729": "苏丹",
    "732": "西撒哈拉",
    "740": "苏里南",
    "748": "埃斯瓦蒂尼",
    "752": "瑞典",
    "756": "瑞士",
    "760": "叙利亚",
    "762": "塔吉克斯坦",
    "764": "泰国",
    "768": "多哥",
    "780": "特立尼达和多巴哥",
    "784": "阿拉伯联合酋长国",
    "788": "突尼斯",
    "792": "土耳其",
    "795": "土库曼斯坦",
    "800": "乌干达",
    "804": "乌克兰",
    "807": "北马其顿",
    "818": "埃及",
    "826": "英国",
    "834": "坦桑尼亚",
    "840": "美国",
    "854": "布基纳法索",
    "858": "乌拉圭",
    "860": "乌兹别克斯坦",
    "862": "委内瑞拉",
    "887": "也门",
    "894": "赞比亚",
  };

  // 曾有一个反向表 ADCODE_TO_WORLD，但世界图的标识方向只需要正向查
  // （见 worldIdToAdcode），反向表从未被读取，已删除以免它与正向表漂移。

  // 已知没有下级边界文件的 adcode（DataV 对无下级者返回 404），避免无谓请求
  const NO_CHILD = new Set([
    "419001",   // 济源市（省直辖县级市，无下级）
    "429004",   // 仙桃市（省直辖县级行政区，无下级）
    "429005",   // 潜江市
    "429006",   // 天门市
    "429021",   // 神农架林区
  ]);

  const geoCache = new Map();
  const terrainCache = new Map();
  const city3dCache = new Map();
  const geoMiss = new Set();   // 已确认无下级边界的 adcode
  const placeCache = new Map();
  // adcode → 上次失败的原因（HTTP status，0 表示网络层失败）。**只供文案用**：
  // place() 的契约仍是「拿不到就 null」，但 null 有两种含义——「这条目确实不
  // 存在」（404）与「这次没拿下来」（5xx/断网），页面上的措辞必须分开，否则
  // 一次服务端抖动会被说成「条目亦未建立」。
  const placeFail = new Map();
  // 同一 key 的并发请求共用同一个 Promise。没有它时，Promise.all 里
  // 5 次 place("410100") 会实打实发 5 个请求（实测）。
  const geoInflight = new Map();
  const terrainInflight = new Map();
  const city3dInflight = new Map();
  let city3dIdx = null;
  let city3dIdxInflight = null;
  const placeInflight = new Map();
  let index = null;
  let indexInflight = null;
  let searchIdx = null;
  let searchIdxInflight = null;

  async function getJSON(url, opts) {
    // geo 边界与地势 meta 内容稳定、文件大，交给浏览器 HTTP 缓存；
    // data/ 下的条目在开发期会反复改，保留 no-cache 以便刷新即生效。
    const cache = (opts && opts.cache) || "default";
    let res;
    try { res = await fetch(url, { cache }); }
    catch (err) {
      // 网络层失败（离线、连接被重置）没有 status，用 0 表示「暂时性」
      const e = new Error(`network — ${url}`);
      e.status = 0;
      e.cause = err;
      throw e;
    }
    if (!res.ok) {
      // 带上 status，调用方据此区分「确实不存在（404）」与「暂时失败（5xx）」
      const e = new Error(`${res.status} ${res.statusText} — ${url}`);
      e.status = res.status;
      throw e;
    }
    return res.json();
  }

  /** 加载边界数据。key 为 "world" 或 adcode 字符串。 */
  async function geo(key) {
    if (geoCache.has(key)) return geoCache.get(key);
    if (!geoInflight.has(key)) {
      const file = key === "world" ? "world-110m.json" : `${key}.json`;
      const p = getJSON(`geo/${file}`, { cache: "default" })
        .then((data) => { geoCache.set(key, data); return data; })
        .finally(() => geoInflight.delete(key));
      geoInflight.set(key, p);
    }
    return geoInflight.get(key);
  }

  /** 该 key 是否已有本地边界缓存（不发起网络请求）。 */
  function hasGeo(key) {
    return geoCache.has(key);
  }

  /** 加载条目索引（只含已建条目）。 */
  async function getIndex() {
    if (index) return index;
    if (!indexInflight) {
      indexInflight = getJSON("data/index.json", { cache: "no-cache" })
        .then((data) => {
          const places = (data.places || []).filter((p) => !isHiddenAdcode(p.adcode));
          index = { ...data, count: places.length, places };
          seedGeoMiss(index);
          return index;
        })
        .catch(() => null)
        .finally(() => { indexInflight = null; });
    }
    const got = await indexInflight;
    // 失败时返回空索引但**不写缓存**：旧实现把 {places: []} 永久存下，
    // 一次网络抖动就让整站停在「已收录 0 个条目」，只能刷新页面才能恢复。
    return got || { places: [] };
  }

  /**
   * 检索索引（data/search.json）。**只在用户真的要用检索时才取**——它是
   * 全站最大的一个 JSON（约 5 MB，gzip 后 1.6 MB），压在首屏上没有任何理由。
   *
   * 缓存纪律与 place() 一致：只有 404 是确定答案（这份索引确实不存在，可以
   * 记住），5xx / 断网不写负缓存——把「这次没拿到」记死，用户就得刷新页面
   * 才能再试检索。失败时返回 null，由调用方决定怎么说话。
   */
  async function searchIndex() {
    if (searchIdx) return searchIdx;
    if (!searchIdxInflight) {
      searchIdxInflight = getJSON("data/search.json", { cache: "default" })
        .then((d) => {
          if (!d || !Array.isArray(d.places)) {
            searchIdx = { places: [], items: [], prose: [] };
            return searchIdx;
          }
          const keep = (r) => !isHiddenAdcode(r && r[0]);
          searchIdx = {
            ...d,
            places: d.places.filter(keep),
            items: (d.items || []).filter(keep),
            prose: (d.prose || []).filter(keep),
          };
          return searchIdx;
        })
        .catch((err) => {
          if (err && err.status === 404) {
            searchIdx = { places: [], items: [], prose: [] };
            return searchIdx;
          }
          return null;   // 暂时性失败：不写缓存，下次检索再试
        })
        .finally(() => { searchIdxInflight = null; });
    }
    return searchIdxInflight;
  }

  /** 地势底图 meta（assets/terrain/{ad}.meta.json）。无文件返回 null。 */
  async function terrainMeta(ad) {
    if (terrainCache.has(ad)) return terrainCache.get(ad);
    if (!terrainInflight.has(ad)) {
      const p = getJSON(`assets/terrain/${ad}.meta.json`, { cache: "default" })
        .then((meta) => { terrainCache.set(ad, meta); return meta; })
        .catch((err) => {
          // 404 = 这张图就是没有，可以记住；5xx/网络错误不缓存，等下次再取
          if (err && err.status === 404) terrainCache.set(ad, null);
          return null;
        })
        .finally(() => terrainInflight.delete(ad));
      terrainInflight.set(ad, p);
    }
    return terrainInflight.get(ad);
  }

  /**
   * 有 3D 产物的 adcode 集合（assets/city3d/index.json）。
   *
   * 刻意不是「每个地点去探一次 {ad}.meta.json」：3299 个条目里只有极少数有产物，
   * 那样做等于每次翻页都往控制台丢一条 404，而本站的浏览器检查是断言
   * 「无 console.error」的（见 tools/check_terrain.cjs）。一次取回索引、
   * 全会话复用，既没有噪声也少 3000 个请求——与 data/index.json 同一个思路。
   */
  async function city3dIndex() {
    if (city3dIdx) return city3dIdx;
    if (!city3dIdxInflight) {
      city3dIdxInflight = getJSON("assets/city3d/index.json", { cache: "no-cache" })
        .then((d) => {
          // 404 是确定答案：这个站确实还没有任何 3D 产物，可以记住。
          city3dIdx = new Set(((d && d.adcodes) || []).map(String));
          return city3dIdx;
        })
        .catch((err) => {
          // 5xx / 断网是暂时的，不写缓存，下次再试（半张索引比没有更糟：
          // 一个有的城市会被判成「没有」，按钮就此消失）
          if (err && err.status === 404) city3dIdx = new Set();
          return city3dIdx || new Set();
        })
        .finally(() => { city3dIdxInflight = null; });
    }
    return city3dIdxInflight;
  }

  /**
   * 城市 3D 产物 meta（assets/city3d/{ad}.meta.json）。无文件返回 null。
   *
   * 只在 city3dIndex() 说这座城市有产物时才调用，因此正常路径下不会 404。
   * 缓存纪律与 terrainMeta 相同：只有 404 是确定答案，5xx / 断网绝不写负缓存。
   */
  async function city3dMeta(ad) {
    if (city3dCache.has(ad)) return city3dCache.get(ad);
    if (!city3dInflight.has(ad)) {
      const p = getJSON(`assets/city3d/${ad}.meta.json`, { cache: "default" })
        .then((meta) => { city3dCache.set(ad, meta); return meta; })
        .catch((err) => {
          if (err && err.status === 404) city3dCache.set(ad, null);
          return null;
        })
        .finally(() => city3dInflight.delete(ad));
      city3dInflight.set(ad, p);
    }
    return city3dInflight.get(ad);
  }

  /**
   * 由索引推导「没有自己的 geo 文件」的 adcode，预先填进 geoMiss。
   *
   * 原来是手维护的 NO_CHILD 白名单（济源、湖北 4 个省直辖县级行政区），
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
      // 国/省/市没有子条目 → 不可能有下级边界 → 预判为末端，不再发请求。
      // 外国国度与中国的省同属这一情形：本站还没有它们的省级边界，旧代码
      // 把 country 整个跳过，于是每点一个外国都要发一次必然 404 的 geo 请求。
      if (p.level === "country" || p.level === "province" || p.level === "city") {
        if (!hasChild.has(ad)) geoMiss.add(ad);
      }
    }
  }

  /** 加载单个条目，不存在返回 null。 */
  async function place(adcode) {
    if (placeCache.has(adcode)) return placeCache.get(adcode);
    if (!placeInflight.has(adcode)) {
      const p = getJSON(`data/places/${adcode}.json`, { cache: "no-cache" })
        .then((data) => { placeCache.set(adcode, data); placeFail.delete(adcode); return data; })
        .catch((err) => {
          const status = err && typeof err.status === "number" ? err.status : 0;
          // 只有 404 才说明「这个条目确实不存在」，可以永久记住；
          // 网络错误 / 5xx / JSON 解析失败都是暂时的，不能写负缓存——
          // 旧实现把 null 记死，一次抖动就让该条目在整个会话里永远为空。
          if (status === 404) placeCache.set(adcode, null);
          placeFail.set(adcode, status);
          return null;
        })
        .finally(() => placeInflight.delete(adcode));
      placeInflight.set(adcode, p);
    }
    return placeInflight.get(adcode);
  }

  /** 上次 place() 失败的原因：404 = 确实没有；0/5xx = 暂时没拿下来。 */
  function placeFailReason(adcode) {
    return placeFail.has(adcode) ? placeFail.get(adcode) : null;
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
    } catch (err) {
      // 只有 404 才是「确实没有下级边界」，可以永久跳过；
      // 网络/5xx 是暂时的，若也记进 geoMiss，这个地在本会话里就再也点不开了。
      if (err && err.status === 404) geoMiss.add(adcode);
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
   *  - 已确认无边界文件的（济源、湖北 4 个省直辖县级行政区）视为末端，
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

  /** 世界图板块的中文名。查不到返回 null，调用方再用 GeoJSON 的英文名兜底。 */
  function worldNameZh(id) {
    return WORLD_NAME_ZH[String(id)] || null;
  }

  return { geo, hasGeo, getIndex, searchIndex, place, placeFailReason, childGeo, isTerminal, canDrill, toFeatureCollection, worldIdToAdcode, worldNameZh, isHiddenAdcode, getJSON, terrainMeta, city3dIndex, city3dMeta };
})();
