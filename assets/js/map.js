/* map.js — D3 v7 地图渲染（通用层）
 *
 * 同一套代码渲染世界 / 中国 / 省 / 市，因为：
 *  - 数据先归一化为 GeoJSON FeatureCollection（TopoJSON 由 Store 转换）
 *  - 投影按 level 选择（世界用 Natural Earth，其余用 Mercator）
 *  - 每个区域绑定一个「标识」：中国行政区的 adcode，世界的 ISO 数字码
 *
 * 动效（遵循 prefers-reduced-motion，仅用 transform / opacity）：
 *  - 每个区域是一块独立「板块」，进入时自左而右依次轻抬翻起、微缩放，
 *    像一叠纸页被风翻过——丝滑连贯，而非一次性的整页翻动。
 *  - 选中某板块：地图平滑推近，把它放大充满画面；板块悬停时轻抬。
 */

const MapView = (() => {
  const state = {
    svg: null, root: null, plates: null, labels: null,
    path: null, zoom: null, el: null, currentKey: null, w: 0, h: 0,
  };

  const WORLD_LEVEL = "world";

  // 世界地图取「平坦矩形」：等距圆柱（plate carrée），并裁到 ±62° 纬度，
  // 使画面干净、与省/市级平面图一致，而不是似球非球的椭圆。
  const WORLD_FRAME = { type: "MultiPoint", coordinates: [[-180, 78], [180, -58]] };

  // 动效参数（毫秒）——单块 ≤400ms，整体错峰后仍在一拍之内
  const PLATE_MS     = 380;   // 单块板块翻起
  const STAGGER_MAX  = 26;    // 相邻板块最大间隔
  const STAGGER_SPAN = 620;   // 全部板块错峰铺开的总跨度
  const ROOT_FADE    = 300;   // 整图淡入
  const FLY_MS       = 620;   // 推近放大

  const prefersReduce = () =>
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function ensureSvg(el) {
    if (state.svg && state.el === el) return;
    d3.select(el).selectAll("*").remove();
    state.el = el;

    const svg = d3.select(el).append("svg")
      .attr("preserveAspectRatio", "xMidYMid meet");

    const root = svg.append("g").attr("class", "map-root");
    const plates = root.append("g").attr("class", "map-plates");
    const labels = root.append("g").attr("class", "map-labels");

    const zoom = d3.zoom()
      .scaleExtent([1, 16])
      .on("zoom", (e) => root.attr("transform", e.transform));

    svg.call(zoom).on("dblclick.zoom", null);

    Object.assign(state, { svg, root, plates, labels, zoom, el });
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
   * @param {object} opts { fc, level, idOf, labelOf, onSelect, activeId, hasEntryOf }
   */
  function render(el, opts) {
    ensureSvg(el);
    const { fc } = opts;
    const rect = el.getBoundingClientRect();
    const w = Math.max(rect.width, 320);
    const h = Math.max(rect.height, 320);

    state.svg.attr("viewBox", [0, 0, w, h]);

    const projection = (opts.level === WORLD_LEVEL
      ? d3.geoEquirectangular()
      : d3.geoMercator()
    ).fitExtent([[20, 20], [w - 20, h - 20]], opts.level === WORLD_LEVEL ? WORLD_FRAME : fc);

    const path = d3.geoPath(projection);
    state.path = path;
    state.w = w; state.h = h;

    const idOf = opts.idOf || (f => String(f.properties.adcode || f.id));
    const labelOf = opts.labelOf || (f => f.properties.name || "");

    const order = plateOrder(fc.features, path);
    const n = fc.features.length;
    const stagger = Math.min(STAGGER_MAX, STAGGER_SPAN / Math.max(n, 1));
    const reduce = prefersReduce();

    // ---- 板块 ----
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
      .on("mousemove", (event, d) => showTooltip(event, labelOf(d)))
      .on("mouseleave", hideTooltip)
      .on("click", (event, d) => {
        const id = idOf(d);
        if (!id) return;
        if (opts.onSelect) opts.onSelect(String(id), d);
      });

    // 原生 <title>：无障碍与浏览器默认提示
    sel.each(function (d) {
      let t = this.querySelector("title");
      if (!t) {
        t = document.createElementNS("http://www.w3.org/2000/svg", "title");
        this.appendChild(t);
      }
      t.textContent = labelOf(d);
    });

    sel.interrupt("plate-in");

    if (reduce) {
      sel.style("opacity", 1).style("transform", null);
    } else {
      // 翻页感：从左向右依次「抬起—落下」，起点带轻微透视与模糊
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
        // 动画结束后交还给 CSS，悬停「轻抬」由样式表接管
        .on("end", function () { d3.select(this).style("transform", null); });
    }

    // ---- 标注：仅区域较少时显示，随板块稍后浮现 ----
    state.labels.selectAll("text.map-label").remove();
    if (n <= 40) {
      const labs = state.labels.selectAll("text.map-label")
        .data(fc.features)
        .join("text")
        .attr("class", "map-label")
        .attr("x", d => path.centroid(d)[0])
        .attr("y", d => path.centroid(d)[1])
        .text(d => {
          const name = labelOf(d);
          return name.length > 6 ? name.slice(0, 6) : name;
        });

      if (reduce) {
        labs.style("opacity", 1);
      } else {
        labs.style("opacity", 0)
          .transition("label-in")
          .delay((d, i) => 160 + order[i] * stagger)
          .duration(320)
          .ease(d3.easeCubicOut)
          .style("opacity", 1);
      }
    }

    // 整图淡入（换页时的「揭晓」）
    if (!reduce) {
      state.root.interrupt("root-in")
        .style("opacity", 0)
        .transition("root-in").duration(ROOT_FADE).ease(d3.easeCubicOut)
        .style("opacity", 1);
    } else {
      state.root.style("opacity", 1);
    }

    // 重置缩放
    state.svg.call(state.zoom.transform, d3.zoomIdentity);
    state.currentKey = opts.key || null;
  }

  /**
   * 聚焦放大某个板块：把它平移到视口中心并放大到充满画面，
   * 像从地图上「抽出」一块板块细看。返回的 Promise 在动画结束时兑现。
   */
  function flyToRegion(feature, duration = FLY_MS) {
    if (!state.svg || !state.path || !feature) return Promise.resolve();
    if (prefersReduce()) return Promise.resolve();

    const b = state.path.bounds(feature);
    const x0 = b[0][0], y0 = b[0][1], x1 = b[1][0], y1 = b[1][1];
    const bw = Math.max(x1 - x0, 1);
    const bh = Math.max(y1 - y0, 1);
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const pad = 0.84;
    const k = Math.max(1, Math.min(8, Math.min(state.w / bw, state.h / bh) * pad));

    return new Promise((resolve) => {
      state.svg.transition("fly")
        .duration(duration)
        .ease(d3.easeCubicInOut)
        .call(
          state.zoom.transform,
          d3.zoomIdentity.translate(state.w / 2 - k * cx, state.h / 2 - k * cy).scale(k)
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
    el.style.left = (event.clientX - stage.left) + "px";
    el.style.top = (event.clientY - stage.top) + "px";
  }
  function hideTooltip() {
    const el = document.getElementById("map-tooltip");
    if (el) el.hidden = true;
  }

  /** 清空当前图面内容（保留 svg / 分组结构）。 */
  function clear() {
    if (state.plates) state.plates.selectAll("*").interrupt().remove();
    if (state.labels) state.labels.selectAll("*").interrupt().remove();
  }

  return { render, flyToRegion, markActive, clear };
})();
