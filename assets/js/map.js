/* map.js — D3 v7 地图渲染（通用层）
 *
 * 同一套代码渲染世界 / 中国 / 省 / 市，因为：
 *  - 数据先归一化为 GeoJSON FeatureCollection（TopoJSON 由 Store 转换）
 *  - 投影按层级与视图选择：世界可用**球体**（正射）或平面（等距圆柱），
 *    其余层级一律用 Mercator
 *  - 每个区域绑定一个「标识」：中国行政区的 adcode，世界的 ISO 数字码
 *
 * 为什么世界图默认球体：昼夜界线是球面上的大圆，投影到平面图上会被
 * 拉成一条横贯全图的波浪带，既不好看也不直观；放在球上，它就是
 * 光照半球与阴影半球之间那条干净的圆。拖动旋转也符合对地球的直觉。
 *
 * 动效（遵循 prefers-reduced-motion，仅用 transform / opacity）：
 *  - 平面视图：每个区域是一块独立「板块」，进入时自左而右依次轻抬翻起，
 *    像一叠纸页被风翻过。
 *  - 球体视图：整球淡入，缓慢自转；一旦交互即停。
 */

const MapView = (() => {
  const state = {
    svg: null, root: null, plates: null, labels: null, daylight: null,
    sphere: null, grat: null, gratData: null,
    path: null, proj: null, zoom: null, drag: null, el: null,
    currentKey: null, w: 0, h: 0,
    globe: true,                 // 世界图是否用球体
    // 初始朝向中国（本站以中国为起点）。注意 geoOrthographic 的 rotate([λ,φ])
    // 把可见半球的中心放在 **(-λ,-φ)**：想正对东经 105°、北纬 35°，
    // 就要 rotate([-105,-35])，写成正数会转到美洲那一面去。
    rotation: [-105, -35, 0],
    globeZoom: 1,                // 球体缩放倍率
    spin: null,                  // 自转 timer
    spun: false,                 // 是否已因交互停转
    level: null,
  };

  const WORLD_LEVEL = "world";

  // 平面世界图取「平坦矩形」：等距圆柱（plate carrée），并裁到 ±62° 纬度，
  // 使画面干净、与省/市级平面图一致，而不是似球非球的椭圆。
  const WORLD_FRAME = { type: "MultiPoint", coordinates: [[-180, 78], [180, -58]] };

  // 动效参数（毫秒）
  const PLATE_MS     = 380;
  const STAGGER_MAX  = 26;
  const STAGGER_SPAN = 620;
  const ROOT_FADE    = 300;
  const FLY_MS       = 620;
  const GLOBE_PAD    = 10;     // 球体外缘留白（像素）
  const SPIN_DEG_PER_SEC = 3;  // 自转角速度

  const prefersReduce = () =>
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- versor：把屏幕上的拖动换算成球体旋转（Mike Bostock 的标准解法） ---------- */
  const D2R = Math.PI / 180, R2D = 180 / Math.PI;
  const cross = (a, b) => [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]];
  const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];

  function versor(e) {
    const l = e[0] * D2R / 2, sl = Math.sin(l), cl = Math.cos(l);
    const p = e[1] * D2R / 2, sp = Math.sin(p), cp = Math.cos(p);
    const h = e[2] * D2R / 2, sh = Math.sin(h), ch = Math.cos(h);
    return [cl*cp*ch + sl*sp*sh, sl*cp*ch - cl*sp*sh, cl*sp*ch + sl*cp*sh, cl*cp*sh - sl*sp*ch];
  }
  versor.cartesian = (e) => {
    const l = e[0] * D2R, p = e[1] * D2R;
    return [Math.cos(l)*Math.cos(p), Math.sin(l)*Math.cos(p), Math.sin(p)];
  };
  versor.rotation = (q) => [
    Math.atan2(2*(q[0]*q[1] + q[2]*q[3]), 1 - 2*(q[1]*q[1] + q[2]*q[2])) * R2D,
    Math.asin(Math.max(-1, Math.min(1, 2*(q[0]*q[2] - q[3]*q[1])))) * R2D,
    Math.atan2(2*(q[0]*q[3] + q[1]*q[2]), 1 - 2*(q[2]*q[2] + q[3]*q[3])) * R2D,
  ];
  versor.delta = (v0, v1) => {
    const w = cross(v0, v1), l = Math.sqrt(dot(w, w));
    if (l < 1e-6) return [1, 0, 0, 0];
    const t = Math.acos(Math.max(-1, Math.min(1, dot(v0, v1)))) / 2, s = Math.sin(t) / l;
    return [Math.cos(t), w[2]*s, -w[1]*s, w[0]*s];
  };
  versor.multiply = (q0, q1) => [
    q0[0]*q1[0] - q0[1]*q1[1] - q0[2]*q1[2] - q0[3]*q1[3],
    q0[0]*q1[1] + q0[1]*q1[0] + q0[2]*q1[3] - q0[3]*q1[2],
    q0[0]*q1[2] - q0[1]*q1[3] + q0[2]*q1[0] + q0[3]*q1[1],
    q0[0]*q1[3] + q0[1]*q1[2] - q0[2]*q1[1] + q0[3]*q1[0],
  ];

  /* ---------- 画布骨架 ---------- */
  function ensureSvg(el) {
    if (state.svg && state.el === el) return;
    d3.select(el).selectAll("*").remove();
    state.el = el;

    const svg = d3.select(el).append("svg")
      .attr("preserveAspectRatio", "xMidYMid meet");

    // 层序：海洋底（svg 直接子节点，不吃缩放）→ root 内的球面 → 经纬网
    // → 地势底图 → 陆块 → 昼夜 → 标注。
    // 海洋底不能放进 root：root 吃 zoom 的 transform，平移/缩放时底色会
    // 跟着走，边缘又露出页面米色。它铺的是 viewBox，与缩放无关。
    const ocean = svg.append("rect").attr("class", "map-ocean");
    const root = svg.append("g").attr("class", "map-root");
    const sphere = root.append("path").attr("class", "globe-sphere");
    const grat = root.append("path").attr("class", "globe-graticule");
    const terrain = root.append("g").attr("class", "map-terrain");
    const plates = root.append("g").attr("class", "map-plates");
    const daylight = root.append("g").attr("class", "map-daylight");
    const labels = root.append("g").attr("class", "map-labels");

    // 平面视图用 zoom（平移+缩放）；球体视图改用 drag 旋转 + wheel 缩放，
    // 二者按 mode 在 bindInteraction() 里切换。
    const zoom = d3.zoom()
      .scaleExtent([1, 16])
      .on("zoom", (e) => { if (!state.globe) root.attr("transform", e.transform); });

    const drag = d3.drag()
      .on("start", dragStart)
      .on("drag", dragMove)
      .on("end", dragEnd);

    svg.call(zoom).on("dblclick.zoom", null);

    Object.assign(state, {
      svg, root, ocean, sphere, grat, terrain, plates, daylight, labels, zoom, drag, el,
      gratData: d3.geoGraticule10(),
      terrainOn: true,          // 地势底图默认开（app.js 的按钮可切换）
    });
  }

  /* ---------- 球体拖动 ---------- */
  let v0 = null, q0 = null, r0 = null;

  /**
   * 把鼠标的屏幕坐标换算成 SVG 的 viewBox 坐标。
   * d3.drag 的 event.x/y 是相对元素的**屏幕像素**，而投影用的是 viewBox 单位，
   * 两者差一个缩放系数（viewBox 会随内容收窄）。不换算的话旋转会明显跟不上手。
   */
  function toLocal(event) {
    const node = state.svg.node();
    const src = event.sourceEvent || event;
    // 触摸事件没有 clientX/Y；退回 d3.drag 给的元素内坐标（不完美，但不至于抛错）
    if (src.clientX == null) return [event.x, event.y];
    const pt = node.createSVGPoint();
    pt.x = src.clientX; pt.y = src.clientY;
    const m = node.getScreenCTM();
    if (!m) return [event.x, event.y];
    const p = pt.matrixTransform(m.inverse());
    return [p.x, p.y];
  }

  /** 该点是否落在球面上（含缩放后的球缘）。球外是空白，不是地球。 */
  function onGlobe(p) {
    if (!state.proj) return false;
    const t = state.proj.translate();
    return Math.hypot(p[0] - t[0], p[1] - t[1]) <= state.proj.scale();
  }

  function dragStart(event) {
    if (!state.globe) { v0 = null; return; }
    const p = toLocal(event);
    // 空白处起手不旋转。地球恒在屏幕中央（applyProjection 固定 translate），
    // 球外的拖动没有「平移」可做——旧行为把它也当成旋转，因为
    // proj.invert() 在球外照样返回有限的经纬度，于是拖着空白地球也跟着转，
    // 手感像是「抓空了还在动」。旋转只认落在球面上的起手点。
    if (!onGlobe(p)) { v0 = null; return; }
    stopSpin();
    // 拖动开始即收起悬停提示：拖过之后它停在旧位置、指着一个地方，
    // 而地球已经转到别处，读起来是错的
    hideTooltip();
    v0 = versor.cartesian(state.proj.invert(p));
    r0 = state.proj.rotate();
    q0 = versor(r0);
    if (state.el) state.el.classList.add("is-grabbing");
  }
  function dragMove(event) {
    if (!state.globe || !v0) return;
    const v1 = versor.cartesian(state.proj.rotate(r0).invert(toLocal(event)));
    const q1 = versor.multiply(q0, versor.delta(v0, v1));
    state.proj.rotate(versor.rotation(q1));
    state.rotation = state.proj.rotate();
    redraw();
  }
  function dragEnd() {
    v0 = null;
    if (state.el) state.el.classList.remove("is-grabbing");
  }

  function onWheel(event) {
    if (!state.globe) return;
    event.preventDefault();
    stopSpin();
    const k = Math.pow(1.0016, -event.deltaY);
    state.globeZoom = Math.max(0.7, Math.min(9, state.globeZoom * k));
    applyProjection();
    redraw();
  }
  /** 按当前模式绑定/解绑交互。
   *
   * 注意：解绑 zoom 必须用 `.on(".zoom", null)`，不能用 `.on("zoom", null)`。
   * 后者只摘掉 zoom 的**事件回调**，d3-zoom 自己的 `mousedown.zoom` 监听仍在，
   * 而它会 stopImmediatePropagation —— 于是 drag 的 mousedown 永远收不到事件，
   * 球体就完全拖不动了。必须把 zoom 那一族监听整体摘掉。
   */
  function bindInteraction() {
    const svg = state.svg;
    if (state.globe) {
      svg.on(".zoom", null);                          // 摘掉 zoom 的全部监听（含 mousedown.zoom）
      svg.call(state.drag);
      svg.on("wheel", onWheel, { passive: false });
    } else {
      svg.on(".drag", null);                          // 同理，摘掉 drag 的全部监听
      svg.on("wheel", null);
      svg.call(state.zoom);
    }
  }

  /* ---------- 投影 ---------- */
  function applyProjection() {
    if (state.globe) {
      const r = Math.min(state.w, state.h) / 2 - GLOBE_PAD;
      state.proj
        .rotate(state.rotation)
        .scale(Math.max(r, 1) * state.globeZoom)
        .translate([state.w / 2, state.h / 2]);
    }
  }

  /** 该点当前是否在球体可见半球上（平面视图恒为真）。 */
  function isVisible(lonlat) {
    if (!state.globe) return true;
    const c = state.proj.rotate();
    return d3.geoDistance(lonlat, [-c[0], -c[1]]) < Math.PI / 2 - 0.02;
  }

  /** 板块进入次序：自左而右扫过（像翻页），同列内自上而下。 */
  function plateOrder(features, path) {
    const items = features.map((f, i) => {
      const c = path.centroid(f);
      return { i, x: c[0], y: c[1] };
    });
    items.sort((a, b) => (Math.round(a.x / 150) - Math.round(b.x / 150)) || (a.y - b.y));
    const order = new Array(features.length);
    items.forEach((d, k) => { order[d.i] = k; });
    return order;
  }

  /**
   * 渲染地图。
   * @param {HTMLElement} el 容器
   * @param {object} opts { fc, level, globe, idOf, labelOf, hideLabelOf, onSelect, activeId, hasEntryOf }
   */
  function render(el, opts) {
    ensureSvg(el);
    const { fc } = opts;
    const rect = el.getBoundingClientRect();
    const w = Math.max(rect.width, 320);
    const h = Math.max(rect.height, 320);

    // 世界图可用球体；其余层级一律平面
    state.globe = !!opts.globe && opts.level === WORLD_LEVEL;
    state.level = opts.level || null;
    // 换了图才把「用户已接管自转」的闸复位：同一个视图里重绘（切地势、
    // 改窗口大小）不该把读者刚拖停的地球又转起来，而从省图返回世界图
    // 是一次新视图，自转该重新起手。旧代码只有一个永不复位的 state.spun，
    // 于是只要下钻过一次，世界图的自动旋转就再也不出现。
    if ((opts.key || null) !== state.currentKey) state.spun = false;
    // 当前正在渲染的图 key。drawTerrain 用它判断手上的地形图属于哪一级：
    // app.js 是「先 render，再 await meta 并 setTerrain，最后 renderTerrain」，
    // 所以 render 期间的 state.terrainAd 还是**上一张图**的；不先更新 key
    // 就会把上一座城市的地形图按新投影贴上来（实测慢网下停留数秒）。
    state.currentKey = opts.key || null;
    // 让样式能区分球体/平面（球体上陆地需要更高的对比度才看得清）
    el.classList.toggle("is-globe", state.globe);
    el.classList.remove("is-grabbing");

    let projection;
    if (state.globe) {
      projection = d3.geoOrthographic().clipAngle(90).precision(0.5);
    } else if (opts.level === WORLD_LEVEL) {
      // 世界平面图：等距圆柱的世界框是 2.65:1（裁到 ±62° 左右），
      // 宽屏容器约 1.75:1，fitExtent 保比例适配后上下必然留带。
      // 留带由 .map-ocean 矩形铺成海色（见 style.css），不露页面底色；
      // 不用非等比拉伸填满——那会把陆地压扁，轮廓失真。
      projection = d3.geoEquirectangular()
        .fitExtent([[0, 0], [w, h]], WORLD_FRAME);
    } else {
      // fitExtent 只留小边距（不再 20px）：viewBox 已是全视口，
      // 大边距会让省份在画面里缩成一小块
      projection = d3.geoMercator()
        .fitExtent([[10, 10], [w - 10, h - 10]], fc);
    }
    state.proj = projection;

    const path = d3.geoPath(projection);
    state.path = path;

    // 球体视图：先按容器尺寸把投影摆好（半径取短边的一半），再据实算 viewBox。
    // 顺序很要紧——若先取 bounds 再定投影，viewBox 会按投影的默认
    // translate([480,250]) 落位，球心却已被移到 [w/2,h/2]，球就偏出画面。
    if (state.globe) {
      state.w = w; state.h = h;
      applyProjection();
    }

    // viewBox 一律取**整个容器矩形**（再收 1px 防止边缘裁切），让地图铺满
    // 视口——不做「按内容收窄」：那会把宽屏上的省图挤成居中一小块，
    // 四周全是留白。球体视图以正球外接方形为准（图幅恒 1:1）。
    // 平面图填不满的部分（如省界之外）由地势底图层垫满，见 drawTerrain。
    const PAD = state.globe ? 2 : 1;
    const bounds = state.globe
      ? path.bounds({ type: "Sphere" })
      : [[0, 0], [w, h]];
    const vx = bounds[0][0] - PAD;
    const vy = bounds[0][1] - PAD;
    const vw = Math.max(bounds[1][0] - bounds[0][0] + PAD * 2, 1);
    const vh = Math.max(bounds[1][1] - bounds[0][1] + PAD * 2, 1);
    state.svg.attr("viewBox", [vx, vy, vw, vh]);
    state.vb = [vx, vy, vw, vh];
    // 平面视图的 w/h 即容器尺寸（fitExtent 已按它摆好投影）；
    // 球体视图仍以容器尺寸为准
    if (!state.globe) { state.w = w; state.h = h; }

    const idOf = opts.idOf || (f => String(f.properties.adcode || f.id));
    const labelOf = opts.labelOf || (f => f.properties.name || "");

    // 预存球面重心，供球体旋转时重排标注
    fc.features.forEach(f => { f.__c = d3.geoCentroid(f); });

    const reduce = prefersReduce();

    // ---- 海洋底 / 球面 / 经纬网 ----
    // 平面视图统一垫一层海色：世界图上下留带、超宽屏（21:9）上全国底图
    // 过不了 180° 经线的那一条，都靠它收边，不会露出页面米色底。
    state.ocean
      .attr("x", vx).attr("y", vy).attr("width", vw).attr("height", vh)
      .style("display", state.globe ? "none" : "");
    state.sphere.style("display", state.globe ? "" : "none")
      .attr("d", state.globe ? path({ type: "Sphere" }) : null);
    state.grat.style("display", state.globe ? "" : "none")
      .attr("d", state.globe ? path(state.gratData) : null);

    // ---- 地势底图（仅省/市级 mercator 平面视图）----
    // 由 fetch_terrain.py 预生成：图片文件名记在 meta.file，bbox/tileBbox
    // 在同名 meta.json，这里按当前投影把图贴到对应位置。球体/世界图不显示。
    drawTerrain();

    // ---- 板块 ----
    // 注意：九段线这一类的要素 properties 是 {adchar:"JD", adcode:"100000_JD",
    // name:""}——它没有条目、也不该被点开。无名要素若照绑交互，悬停会弹出
    // 一个**空白提示框**、点击会报「「100000_JD」尚未收录。」。装饰照画，
    // 只是 mousemove/click/<title> 三处都跳过（见下）。
    const named = (d) => !!labelOf(d);
    const sel = state.plates.selectAll("path.region")
      .data(fc.features, d => idOf(d) || Math.random())
      .join(
        enter => enter.append("path").attr("class", "region"),
        update => update,
        exit => exit.remove()
      )
      .attr("d", path)
      .classed("no-entry", d => opts.hasEntryOf ? !opts.hasEntryOf(idOf(d)) : false)
      .classed("active", d => String(idOf(d)) === String(opts.activeId))
      .each(function (d) { this.__id = String(idOf(d)); })
      .on("mousemove", (event, d) => {
        const label = labelOf(d);
        if (label) showTooltip(event, label); else hideTooltip();
      })
      .on("mouseleave", hideTooltip)
      .on("click", (event, d) => {
        const id = idOf(d);
        if (!id || !named(d)) return;       // 无名装饰不触发下钻/提示
        if (opts.onSelect) opts.onSelect(String(id), d);
      });

    // 原生 <title>：无障碍与浏览器默认提示（无名装饰不加空提示）
    sel.each(function (d) {
      let t = this.querySelector("title");
      const label = labelOf(d);
      if (!label) { if (t) t.remove(); return; }
      if (!t) {
        t = document.createElementNS("http://www.w3.org/2000/svg", "title");
        this.appendChild(t);
      }
      t.textContent = label;
    });

    sel.interrupt("plate-in");

    if (reduce || state.globe) {
      // 球体视图不做逐块翻页：那套隐喻属于平面纸页
      sel.style("opacity", null).style("transform", null);
    } else {
      const order = plateOrder(fc.features, path);
      const n = fc.features.length;
      const stagger = Math.min(STAGGER_MAX, STAGGER_SPAN / Math.max(n, 1));
      sel
        .style("opacity", 0)
        .style("transform", "translateY(10px) scale(.972)")
        .style("transform-origin", "center")
        .style("transform-box", "fill-box")
        .transition("plate-in")
        .delay((d, i) => order[i] * stagger)
        .duration(PLATE_MS)
        .ease(d3.easeCubicOut)
        .style("opacity", 1)
        .style("transform", "translateY(0px) scale(1)")
        // 动画结束后交还给 CSS：transform 交给悬停「轻抬」，
        // opacity 必须一并清掉——否则内联的 1 会盖住 .region.no-entry 的 .13。
        .on("end", function () {
          d3.select(this).style("transform", null).style("opacity", null);
        });
    }

    // ---- 标注 ----
    drawLabels(fc, labelOf, reduce, opts.hasEntryOf, idOf, opts.hideLabelOf);

    // 整图淡入
    if (!reduce) {
      state.root.interrupt("root-in")
        .style("opacity", 0)
        .transition("root-in").duration(ROOT_FADE).ease(d3.easeCubicOut)
        .style("opacity", 1);
    } else {
      state.root.style("opacity", 1);
    }

    bindInteraction();

    // 平面视图重置缩放；球体视图按需启动自转
    if (state.globe) {
      state.globeZoom = 1;
      applyProjection();
      maybeSpin();
    } else {
      state.svg.call(state.zoom.transform, d3.zoomIdentity);
      pauseSpin();
    }
    // currentKey 已在函数开头设好（地形图层要靠它判断新旧），此处不再重复
  }

  /** 画/更新标注。
   *
   * 平面图上区域少，全部标注并做去重叠。
   * 球体上国家有 177 个，全标会糊成一团，所以只标「本站有条目」的少数几个——
   * 读者才知道哪里可以点进去；其余靠悬停 tooltip 提示。
   *
   * hideLabel 只压掉**画出来的那行字**：悬停提示、<title> 与点击下钻仍用
   * labelOf，所以一块地可以「不标注但照样能点」。用于避免把某个板块标成
   * 与邻块平级的实体（例如世界图上的台湾，见 app.js 的 WORLD_HIDE_LABEL）。
   */
  function drawLabels(fc, labelOf, reduce, hasEntry, idOf, hideLabel) {
    state.labels.selectAll("text.map-label").remove();
    const n = fc.features.length;

    let feats = fc.features;
    if (n > 40) {
      // 区域太多时不能全标（会糊成一团），但也不能一个都不标。
      //
      // 原先是「平面图上多于 40 块就 return，一个字都不画」——那是按世界图
      // （177 国）写的规则。欧洲二级政区接进来以后这条规则撞上了新场景：
      // 巴伐利亚 96 个县、斯洛文尼亚 213 个市镇，整页地图没有一个地名，
      // 只剩悬停才知道是什么（实测截图确认）。
      //
      // 现在的做法：先筛出「本站有条目」的块（点了能进得去，世界图上尤其
      // 重要），再按**投影面积**从大到小取前 MAX_LABELS 个、且面积够放字的。
      // 读者能认出主要几块，小块的名称仍可从悬停、浮窗里看。
      const MAX_LABELS = 30;
      const MIN_AREA_PX = 600;          // 约 25×24 px，够放 2–3 个汉字
      let cand = fc.features;
      if (hasEntry && idOf) cand = cand.filter(f => hasEntry(idOf(f)));
      feats = cand
        .map(f => ({ f, a: Math.abs(state.path.area(f)) }))
        .filter(o => o.a >= MIN_AREA_PX)
        .sort((x, y) => y.a - x.a)
        .slice(0, MAX_LABELS)
        .map(o => o.f);
      if (!feats.length) return;
    }
    // 明确不标注的板块先摘掉：它们不落字、也不参与去重叠
    if (hideLabel) feats = feats.filter(f => !hideLabel(f));
    // 无名要素（九段线）不生成标注：空 <text> 会以 0 尺寸参与去重叠，
    // 既占一个位次又可能挡住旁边真名的标注
    feats = feats.filter(f => labelOf(f));

    const labs = state.labels.selectAll("text.map-label")
      .data(feats)
      .join("text")
      .attr("class", "map-label")
      .attr("x", d => labelPos(d)[0])
      .attr("y", d => labelPos(d)[1])
      // 只压缩「自治县/自治州」这类长后缀，不要从中间截断
      .text(d => labelOf(d).replace(/土家族苗族自治州$/, "州")
                             .replace(/土家族自治县$/, "县")
                             .replace(/自治县$/, "县"));

    if (state.globe) {
      labs.style("opacity", reduce ? 1 : 0)
        .style("display", d => isVisible(d.__c || d3.geoCentroid(d)) ? null : "none");
      if (!reduce) {
        labs.transition("label-in").duration(320).ease(d3.easeCubicOut).style("opacity", 1);
      }
    } else if (reduce) {
      labs.style("opacity", 1);
    } else {
      const order = plateOrder(feats, state.path);
      const stagger = Math.min(STAGGER_MAX, STAGGER_SPAN / Math.max(feats.length, 1));
      labs.style("opacity", 0)
        .transition("label-in")
        .delay((d, i) => 160 + order[i] * stagger)
        .duration(320)
        .ease(d3.easeCubicOut)
        .style("opacity", 1);
    }

    // 标注去重叠：按区域面积从大到小依次落位，与已落位者相撞的隐藏。
    const nodes = labs.nodes();
    const byArea = feats
      .map((f, i) => ({ i, a: state.path.area(f) }))
      .sort((x, y) => y.a - x.a);
    const placed = [];
    for (const { i } of byArea) {
      const node = nodes[i];
      if (!node) continue;
      if (state.globe && node.style.display === "none") continue;   // 背面已隐藏
      const bb = node.getBBox();
      const gap = 2;
      const clash = placed.some(p =>
        !(bb.x + bb.width + gap < p.x || p.x + p.width + gap < bb.x ||
          bb.y + bb.height + gap < p.y || p.y + p.height + gap < bb.y));
      if (clash) node.style.display = "none";
      else placed.push(bb);
    }
  }

  /** 标注的屏幕位置（平面用 path.centroid，球体用投影重心）。 */
  function labelPos(d) {
    if (state.globe) {
      const p = state.proj(d.__c || d3.geoCentroid(d));
      return p || [-9999, -9999];
    }
    return state.path.centroid(d);
  }

  /* ---------- 地势底图 ---------- */
  /**
   * 把预生成地形图贴进 mercator 视图。图片自身是 Web Mercator 平面
   * 渲染（fetch_terrain.py 直拼），所以只需把瓦片 bbox 四角经投影定位即可。
   * 球体/世界图不贴；加载失败静默（地图仍可看）。
   *
   * 两层：全国 z6 底图（100000，覆盖东亚与西太平洋）垫满整个视口，
   * 其上叠当前视图自己的精图——省图（z9 起）或市图（z9–z12）。
   *
   * 市图是后加的一层：以前市级只垫全国底图，因为省图在市域尺度被放大
   * 4~5 倍，山影退化成马赛克格子。现在每个市都有自己的成品图，省图不再
   * 跨级使用；市图缺失时才退回省图并压低浓度（见 style.css 的
   * has-sharp-terrain）。
   */
  function drawTerrain() {
    if (!state.terrain) return;
    state.terrain.selectAll("*").remove();
    const ad = state.terrainAd;
    const meta = state.terrainMeta;
    if (!meta || state.globe || state.level === WORLD_LEVEL) return;
    if (!state.terrainOn) return;
    // 两层先在全不透明下合成，再整组半透：底图铺满，精图按自身 alpha
    // 羽化盖上去。这样整幅图的不透明度处处相同。
    //
    // 曾经的做法是两层各自 0.62 半透、底图再用精图 alpha 取反做遮罩——
    // 过渡带里两层同时半透，合成覆盖率 1-(1-.62)²≈0.86，比两侧更实，
    // 画面上是一条暗线（实测跨缝 190→188→199）。整组半透没有这个问题。
    const g = state.terrain.append("g").attr("class", "terrain-layer");
    placeTerrainImage("100000", true, g);             // 全国底图（铺满视口）
    // 当前视图自己的精图；全国视图两层是同一张图，没必要叠。
    // sharp=false（退回省图）时仍然画，靠 has-sharp-terrain 缺省把整组
    // 浓度压到 .42 倍——放大的省图只当淡底纹，不参与清晰度。
    // 只画属于**当前 key** 的那张：setTerrain 尚未被 app.js 调用时，
    // state.terrainMeta 还是上一级的，贴上来就是错位的地形（全国底图
    // 与视图无关，仍可先垫上）。
    const stale = state.terrainKey != null && state.terrainKey !== state.currentKey;
    if (!stale && ad && ad !== "100000") {
      placeTerrainImage(ad, false, g);
    }
  }

  /** 按投影贴一张地形图；meta 缺失时异步取回再画（仅全国底图需要）。 */
  function placeTerrainImage(ad, isBackdrop, parent) {
    const meta = isBackdrop ? (state.terrainBackdropMeta || null) : state.terrainMeta;
    if (!meta) {
      // 全国底图的 meta 由 setTerrainBackdrop 异步带入；拿到后重画一次
      if (isBackdrop && !state.terrainBackdropPending) {
        state.terrainBackdropPending = true;
        setTerrainBackdrop();
      }
      return null;
    }
    // 图片覆盖完整瓦片范围（meta.tileBbox），不是政区 bbox——按 tileBbox
    // 定位才与投影逐像素对齐；按政区 bbox 会拉伸错位（小政区尤其明显）。
    const b = meta.tileBbox || meta.bbox;      // [west, south, east, north]
    const p = [[b[0], b[3]], [b[2], b[3]], [b[2], b[1]], [b[0], b[1]]].map(
      c => state.proj(c));
    if (p.some(c => !c || isNaN(c[0]) || isNaN(c[1]))) return null;
    // mercator 下 bbox 投影即矩形：取左上角 + 宽高
    const xs = p.map(c => c[0]), ys = p.map(c => c[1]);
    const x = Math.min(...xs), y = Math.min(...ys);
    const w = Math.max(...xs) - x, h = Math.max(...ys) - y;
    if (w <= 0 || h <= 0) return null;
    // 只用 meta.file。曾有一条 `assets/terrain/${ad}.png` 的兜底，是 PNG→WebP
    // 迁移期留下的；迁移早已完成（366 个 meta 全带 file，目录里 0 个 PNG），
    // 那条兜底只可能拼出一个必然 404 的地址，让「meta 缺字段」表现为
    // 一张静默破图。缺字段就不画，宁可什么都不垫。
    if (!meta.file) return null;
    return (parent || state.terrain).append("image")
      .attr("href", `assets/terrain/${meta.file}`)
      .attr("x", x).attr("y", y).attr("width", w).attr("height", h)
      .attr("preserveAspectRatio", "none")
      .attr("class", isBackdrop ? "terrain-backdrop" : null);
  }

  /** 取全国地形 meta 并重画底图（一次；404 时静默不垫）。 */
  async function setTerrainBackdrop() {
    let meta = null;
    try { meta = await Store.terrainMeta("100000"); } catch (_) { meta = null; }
    state.terrainBackdropMeta = meta || null;
    state.terrainBackdropPending = false;
    if (meta && state.terrainOn && !state.globe && state.level !== WORLD_LEVEL) {
      drawTerrain();
    }
  }

  /** app.js：传入当前视图自己的地形 adcode 与 meta。调用次序是
   *  render → （await meta）→ setTerrain → renderTerrain，所以 render 期间的
   *  地形状态属于上一张图；drawTerrain 靠 terrainKey/currentKey 这一对把它挡住。
   *  sharp=false 表示没有与本视图同级的成品图（如某市缺图、退回省图），
   *  此时只垫全国底图并压低浓度（见 style.css 的 has-sharp-terrain）。 */
  function setTerrain(ad, meta, sharp = true) {
    state.terrainAd = ad || null;
    state.terrainMeta = meta || null;
    state.terrainSharp = sharp !== false;
    // 记下这套地形属于哪张图，供 drawTerrain 识别「render 期间手里还是上一张」
    state.terrainKey = state.currentKey;
    // 样式钩子：当前视图有自己的精图（省图或市图）时用全浓度，
    // 只有全国底图时压低一档（见 style.css 的 has-sharp-terrain）。
    // 必须在这里设——app.js 是先 render 再 setTerrain，放在 render 里会慢一拍。
    if (state.el) {
      state.el.classList.toggle("has-sharp-terrain",
        !state.globe && state.level !== WORLD_LEVEL && state.terrainSharp);
    }
  }
  /** 地势开关（默认开）。返回切换后的状态。 */
  function toggleTerrain() {
    state.terrainOn = !state.terrainOn;
    if (state.terrain) {
      state.terrain.style("display", state.terrainOn ? null : "none");
      // 关着的时候 drawTerrain 会把图层清空并直接返回（见其 !terrainOn 分支），
      // 所以「关掉 → 切到别的层级 → 再打开」时必须补画一次，
      // 否则图层虽然 display 回来了却空无一物（实测：terrChildren=0）。
      if (state.terrainOn) drawTerrain();
    }
    return state.terrainOn;
  }
  function isTerrainOn() { return !!state.terrainOn; }

  /** 球体旋转/缩放后重绘所有依赖投影的图元。 */
  function redraw() {
    if (!state.path) return;
    state.sphere.attr("d", state.path({ type: "Sphere" }));
    state.grat.attr("d", state.path(state.gratData));
    state.plates.selectAll("path.region").attr("d", state.path);
    state.labels.selectAll("text.map-label")
      .attr("x", d => labelPos(d)[0])
      .attr("y", d => labelPos(d)[1])
      .style("display", d => isVisible(d.__c || d3.geoCentroid(d)) ? null : "none");
    // 昼夜层跟着一起转（由 app.js 通过 daylightHost 提供的回调重画）
    if (state.redrawDaylight) state.redrawDaylight();
  }

  /* ---------- 自转 ---------- */
  function maybeSpin() {
    if (state.spun || prefersReduce() || state.spin) return;
    let last = null;
    state.spin = d3.timer((t) => {
      if (!state.globe) { pauseSpin(); return; }
      if (last == null) { last = t; return; }
      const dt = (t - last) / 1000; last = t;
      state.rotation = [state.rotation[0] + SPIN_DEG_PER_SEC * dt, state.rotation[1], state.rotation[2]];
      state.proj.rotate(state.rotation);
      redraw();
    });
  }
  /** 只停计时器，不下「用户已接管」的闸。换图、飞行动画、清空用这个。 */
  function pauseSpin() {
    if (state.spin) { state.spin.stop(); state.spin = null; }
  }
  /** 用户拖动/缩放之后才算接管：本视图内不再自动转。 */
  function stopSpin() {
    state.spun = true;
    pauseSpin();
  }

  /* ---------- 聚焦 ---------- */
  /**
   * 聚焦某区域：平面视图平移放大把它充满画面；球体视图旋转到正对。
   * 返回的 Promise 在动画结束时兑现。
   */
  function flyToRegion(feature, duration = FLY_MS) {
    if (!state.svg || !state.path || !feature) return Promise.resolve();
    if (prefersReduce()) return Promise.resolve();

    if (state.globe) {
      pauseSpin();
      const c = d3.geoCentroid(feature);
      const from = state.proj.rotate();
      const fromCenter = [-from[0], -from[1]];
      const interp = d3.geoInterpolate(fromCenter, c);
      return new Promise((resolve) => {
        const t0 = performance.now();
        const tick = (now) => {
          const k = Math.min(1, (now - t0) / duration);
          const e = d3.easeCubicInOut(k);
          const p = interp(e);
          state.rotation = [-p[0], -p[1], 0];
          state.proj.rotate(state.rotation);
          redraw();
          if (k < 1) requestAnimationFrame(tick); else resolve();
        };
        requestAnimationFrame(tick);
      });
    }

    const b = state.path.bounds(feature);
    const x0 = b[0][0], y0 = b[0][1], x1 = b[1][0], y1 = b[1][1];
    const bw = Math.max(x1 - x0, 1);
    const bh = Math.max(y1 - y0, 1);
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const pad = 0.84;
    const [vx, vy, vw, vh] = state.vb || [0, 0, state.w, state.h];
    const k = Math.max(1, Math.min(8, Math.min(vw / bw, vh / bh) * pad));

    return new Promise((resolve) => {
      state.svg.transition("fly")
        .duration(duration)
        .ease(d3.easeCubicInOut)
        .call(
          state.zoom.transform,
          d3.zoomIdentity.translate(vx + vw / 2 - k * cx, vy + vh / 2 - k * cy).scale(k)
        )
        .on("end interrupt", () => resolve());
    });
  }

  /** 高亮某块板块（末端区县被选中后「钉住」视觉），传 null 清除。 */
  function markActive(id) {
    if (!state.plates) return;
    state.plates.selectAll("path.region")
      .classed("active", function () { return id != null && this.__id === String(id); });
  }

  function showTooltip(event, text) {
    const el = document.getElementById("map-tooltip");
    if (!el) return;
    el.hidden = false;
    el.textContent = text;
    const stage = el.parentElement.getBoundingClientRect();
    // 提示框的 transform 是 translate(-50%, -140%)，即渲染后的左上角在
    // (left - w/2, top - 1.4h)。板块贴近画布上缘时这个位置会落到画布外，而
    // .site-main 是 overflow:hidden——整块提示被裁掉（河南 410500 实测顶边
    // 37px vs 画布 52px，越靠上裁得越多）。故先按渲染后位置取夹，再反算回
    // left/top；极端位置提示会离开光标一点，但不会消失。
    const w = el.offsetWidth, h = el.offsetHeight, pad = 4;
    const x = event.clientX - stage.left, y = event.clientY - stage.top;
    const left = Math.min(Math.max(x - w / 2, pad), Math.max(pad, stage.width - w - pad));
    const top = Math.min(Math.max(y - h * 1.4, pad), Math.max(pad, stage.height - h - pad));
    el.style.left = (left + w / 2) + "px";
    el.style.top = (top + h * 1.4) + "px";
  }
  function hideTooltip() {
    const el = document.getElementById("map-tooltip");
    if (el) el.hidden = true;
  }

  /** 清空当前图面内容（保留 svg / 分组结构）。 */
  function clear() {
    pauseSpin();
    if (state.plates) state.plates.selectAll("*").interrupt().remove();
    if (state.labels) state.labels.selectAll("*").interrupt().remove();
    if (state.daylight) state.daylight.selectAll("*").remove();
    if (state.terrain) state.terrain.selectAll("*").remove();
    if (state.sphere) state.sphere.attr("d", null).style("display", "none");
    if (state.grat) state.grat.attr("d", null).style("display", "none");
  }

  /**
   * 昼夜图层的接入点。返回投影与放置图层的 <g>，
   * 并登记一个重绘回调，供球体旋转时刷新光罩。
   */
  function daylightHost(onRedraw) {
    if (!state.daylight) return null;
    state.redrawDaylight = onRedraw || null;
    return { parent: state.daylight.node(), path: state.path, globe: state.globe };
  }

  /** 图面上是否已有板块。 */
  function hasContent() {
    return !!(state.plates && state.plates.selectAll("path.region").size());
  }

  /** 当前画的是哪张图（opts.key），供 app.js 判断是否需要重画父级。 */
  function currentMapKey() {
    return state.currentKey || null;
  }

  /** 当前是否为球体视图（供 UI 同步按钮状态）。 */
  function isGlobe() { return !!state.globe; }

  return { render, flyToRegion, markActive, clear, hasContent, daylightHost, isGlobe,
           setTerrain, toggleTerrain, isTerrainOn, renderTerrain: drawTerrain,
           currentMapKey };
})();
