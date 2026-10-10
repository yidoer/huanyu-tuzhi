/* map.js — D3 v7 地图渲染（通用层）
 *
 * 同一套代码渲染世界 / 中国 / 省 / 市，因为：
 *  - 数据先归一化为 GeoJSON FeatureCollection（TopoJSON 由 Store 转换）
 *  - 投影按 level 选择（世界用 Natural Earth，其余用 Mercator）
 *  - 每个区域绑定一个「标识」：中国行政区的 adcode，世界的 ISO 数字码
 */

const MapView = (() => {
  const state = {
    svg: null, g: null, path: null, zoom: null,
    el: null, onSelect: null, tooltip: null,
    currentKey: null,
  };

  const WORLD_LEVEL = "world";

  function ensureSvg(el) {
    if (state.svg && state.el === el) return;
    d3.select(el).selectAll("*").remove();
    state.el = el;

    const svg = d3.select(el).append("svg")
      .attr("preserveAspectRatio", "xMidYMid meet");
    const g = svg.append("g");
    const zoom = d3.zoom()
      .scaleExtent([1, 16])
      .on("zoom", (e) => g.attr("transform", e.transform));

    svg.call(zoom).on("dblclick.zoom", null);
    state.svg = svg; state.g = g; state.zoom = zoom;
  }

  /**
   * 渲染地图。
   * @param {HTMLElement} el 容器
   * @param {object} opts { fc, level, labelKey, idOf, onSelect, activeId, hasEntryOf }
   *   fc         FeatureCollection（已归一化）
   *   level      "world" | "province" | "city" | ...
   *   idOf(f)    从 feature 取标识（返回字符串或 null）
   *   labelOf(f) 从 feature 取显示名
   *   onSelect(id, feature)
   *   activeId   当前高亮的标识
   *   hasEntryOf(id) → bool，是否已有条目（用于视觉区分）
   */
  function render(el, opts) {
    ensureSvg(el);
    const { fc } = opts;
    const rect = el.getBoundingClientRect();
    const w = Math.max(rect.width, 320);
    const h = Math.max(rect.height, 320);

    state.svg.attr("viewBox", [0, 0, w, h]);

    const projection = (opts.level === WORLD_LEVEL
      ? d3.geoNaturalEarth1()
      : d3.geoMercator()
    ).fitExtent([[16, 16], [w - 16, h - 16]], fc);

    const path = d3.geoPath(projection);
    state.path = path;

    const idOf = opts.idOf || (f => String(f.properties.adcode || f.id));
    const labelOf = opts.labelOf || (f => f.properties.name || "");

    // 绘制区域
    const sel = state.g.selectAll("path.region")
      .data(fc.features, d => idOf(d) || Math.random())
      .join(
        enter => enter.append("path").attr("class", "region"),
        update => update,
        exit => exit.remove()
      )
      .attr("d", path)
      .classed("no-entry", d => opts.hasEntryOf ? !opts.hasEntryOf(idOf(d)) : false)
      .classed("active", d => String(idOf(d)) === String(opts.activeId))
      .on("mousemove", (event, d) => showTooltip(event, labelOf(d)))
      .on("mouseleave", hideTooltip)
      .on("click", (event, d) => {
        const id = idOf(d);
        if (!id) return;
        if (opts.onSelect) opts.onSelect(String(id), d);
      });

    sel.append("title").text(d => labelOf(d));

    // 标注：只在区域数量较少时显示，避免拥挤
    state.g.selectAll("text.map-label").remove();
    if (fc.features.length <= 40) {
      state.g.selectAll("text.map-label")
        .data(fc.features)
        .join("text")
        .attr("class", "map-label")
        .attr("x", d => { const c = path.centroid(d); return c[0]; })
        .attr("y", d => { const c = path.centroid(d); return c[1]; })
        .text(d => {
          const name = labelOf(d);
          return name.length > 6 ? name.slice(0, 6) : name;
        });
    }

    // 重置缩放
    state.svg.call(state.zoom.transform, d3.zoomIdentity);
    state.currentKey = opts.key || null;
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

  function clear() {
    if (state.g) state.g.selectAll("*").remove();
  }

  return { render, clear };
})();
