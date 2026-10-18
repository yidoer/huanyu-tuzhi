/* daylight.js — 昼夜图层（世界地图上的太阳光）
 *
 * 叠在地图之上的一层：把「此刻处于黑夜」的区域压暗，
 * 并在昼夜交界处铺一条晨昏蒙影的渐变带。
 *
 * 关键点：昼夜边界是球面上的**大圆/小圆**，投影到等距圆柱图上是一条
 * 横跨全图的曲线，环会跨过 ±180° 经线。若把经纬度当平面坐标自己连线，
 * 跨经线处会被拉出一条假边、且多边形填充会翻到反面（昼区被压暗、
 * 夜区却亮着）。所以这里一律交给 d3.geoPath 去画——它按球面几何
 * 在反经线处裁剪，填充方向也是对的。
 */

const Daylight = (() => {
  const state = {
    el: null,        // <g class="daylight">
    night: null,     // 夜色层
    bands: [],       // 蒙影渐层
  };

  /** 建好图层骨架（幂等）。 */
  function ensure(parent) {
    if (state.el && state.el.parentNode === parent) return;
    if (state.el) state.el.remove();
    const NS = "http://www.w3.org/2000/svg";
    const g = document.createElementNS(NS, "g");
    g.setAttribute("class", "daylight");
    // 先铺夜半球（最浅），再自外向内叠 3 层更深的蒙影，得到交界处的渐变
    const layers = ["dl-night", "dl-band dl-band-0", "dl-band dl-band-1", "dl-band dl-band-2"];
    state.bands = layers.map((cls) => {
      const p = document.createElementNS(NS, "path");
      p.setAttribute("class", cls);
      g.appendChild(p);
      return p;
    });
    state.night = state.bands[0];
    parent.appendChild(g);
    state.el = g;
  }

  /**
   * 画一帧。
   * @param {object} opts
   *   parent  放置图层的 <g>
   *   path    d3.geoPath（与地图同一投影实例）
   *   time    当前时刻（Date）
   *   strength 夜色浓度 0–1（由 UI 控制）
   *   show    是否显示
   */
  function render(opts) {
    if (!opts.parent || !opts.path) return;
    ensure(opts.parent);

    const active = !!opts.show;
    state.el.style.display = active ? "" : "none";
    if (!active) return;

    const t = opts.time;
    const s = opts.strength == null ? 0.55 : opts.strength;
    state.el.style.setProperty("--dl-strength", String(s));

    // 夜半球（太阳高度角 ≤ 0）→ 最浅的一层
    state.night.setAttribute("d", opts.path(Sun.nightCap(t, 0)) || "");
    // 晨昏蒙影：-6 → -12 → -18，半径依次缩小，逐层加深。
    // 阈值取自 Sun.TWILIGHT，不要在这里另写一份字面量——否则改了一处、
    // 另一处仍是旧值，图层与天文定义会悄悄不一致。
    [Sun.TWILIGHT.civil, Sun.TWILIGHT.nautical, Sun.TWILIGHT.astronomical].forEach((a, i) => {
      const p = state.bands[i + 1];
      if (p) p.setAttribute("d", opts.path(Sun.nightCap(t, a)) || "");
    });
  }

  function clear() {
    if (state.el) state.el.remove();
    state.el = null; state.night = null; state.bands = [];
  }

  return { render, clear };
})();
