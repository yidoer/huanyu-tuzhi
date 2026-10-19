/* city3d.js — 城市 3D 视图（three.js 按需加载）
 *
 * 产物契约见 docs/城市3D产物规范.md（**schema 2**）：局部米制右手系，原点在窗口
 * 中心，x 东 / y 上（＝海拔）/ z 南。schema 2 存的是**外环 + 高度**，体块由本文件
 * 挤出（每边一面墙 + 一块耳切顶盖）。schema 1 那套预三角化面汤已废弃——它把每栋
 * 楼烘成约 74 个顶点，单城 7.9 MB、超限后丢掉一半以上的楼；按 v2 布局去读 v1 的
 * 字节只会得到一摊乱码，所以遇到 schema 1 的产物**只降级不解析**。
 *
 * 为什么是普通脚本（不是 ES 模块）：three 本体 ~720 KB，绝不能进首屏。
 * 所以这里只同步挂一个 window.CityView，真正的 import("three") 推迟到
 * 第一次 mount。也正因为脚本是 `app.js` 前面那个 <script>，求值时必须
 * 同步就有 window.CityView 可用（延迟的是 import，不是这个对象本身）。
 *
 * 两个依赖都走 import map 的**裸标识符**：普通脚本里的动态 import 按
 * **文档 URL** 解析，写相对路径（./vendor/…）会指向站点根而不是本文件
 * 所在目录，必然 404。
 *
 * 对外 API：
 *   isReady() → boolean            three 是否已 import
 *   load()    → Promise<void>      幂等加载 three + OrbitControls
 *   mount(el, opts) → Promise<{ok, reason?}>
 *       成功是 {ok:true}；软降级时附带 degraded，列出没画成的层，取值
 *       "grid" | "buildings" | "roads" | "transit"（产物没取到、长度不符，
 *       或那份产物还是 schema 1）。只有地面照常渲染，绝不整体失败。
 *       失败 reason ∈ "container" | "meta" | "load" | "webgl" | "superseded"。
 *   unmount() / resize() / isActive()
 */
window.CityView = (() => {
  "use strict";

  const THREE_SPEC = "three";
  const CONTROLS_SPEC = "three/addons/controls/OrbitControls.js";

  const DEG = Math.PI / 180;
  const M_PER_DEG_LAT = 111320.0;        // 规范里的等距圆柱常数，两边必须一致
  const FALLBACK_WINDOW_M = [12000, 10000];
  const FOV = 45;
  const POLAR0 = 55 * DEG;               // 初始俯视倾角：离天顶 55°
  // 留 0.12 rad（约 7°）不让相机压到地平：maxPolarAngle 顶到 90° 时相机
  // 与目标同高，稍一拉近就埋进山里。
  const POLAR_MAX = Math.PI / 2 - 0.12;
  const FIT_MARGIN = 1.06;
  // 初视角框住多大一块地。整个窗口是 12×10 km，全框进来时一栋 30 m 的楼在千像素
  // 宽的画布上只有两三个像素——那是「城市肌理」不是「楼」。mini-tokyo-3d 的默认
  // 视角大约就是这个量级，也大致是这层数据的精度所及（terrarium 到 z15 约 3.9 m/px）。
  const DEFAULT_VIEW_M = 2600;
  const SKY_FALLBACK = 0xEAE3D3;         // 取不到 --bg-deep 时的纸色天
  const GROUND_FALLBACK = 0xE7DFCB;      // 没有贴图时的地面
  const BLD_LOW = 0xD3C7AC;              // 低矮建筑：暖石色
  const BLD_HIGH = 0xC2603C;             // 高层：--accent 赭红
  const SUN = [-0.55, 0.72, -0.42];      // 固定光：西北偏上（北是 -z、东是 +x）
  // 高度着色的参考高度取分位数而不是最大值：一栋 300 m 的地标会把其余全部压到
  // 色标的低端，整城糊成一片浅色。参考高度也不低于 20 m，否则一城平房里
  // 9 m 的默认高度就顶到最红的档。
  const HEIGHT_Q = 0.97;
  const HEIGHT_REF_MIN = 20;
  // 道路 class 表（规范里那张表的搬运）：宽度米 + 颜色。色比地面深、偏暖，
  // 在纸色地面上读得出是线而不是纹理。
  const ROAD_CLASS = [
    { w: 24, c: 0x8A6E4B },   // 0 motorway / trunk
    { w: 16, c: 0x9A7C58 },   // 1 primary
    { w: 12, c: 0xA88B67 },   // 2 secondary
    { w: 9, c: 0xB29776 },    // 3 tertiary
    { w: 6, c: 0xBCA488 },    // 4 residential / unclassified
    { w: 4, c: 0xC4AF95 },    // 5 service / living_street
    { w: 2, c: 0xCCB9A1 },    // 6 pedestrian / footway
    { w: 3, c: 0xC0A98C },    // 7 其它
  ];
  // 条带整体抬离地面：地面网格是 31 m 一格的线性插值，双线性采样的点落在格内
  // 可能会比方格面低一点点（曲面被三角形切掉的那点矢高），不抬起来就斑驳闪烁。
  const ROAD_LIFT = 1.2;
  const TRANSIT_LIFT = 2.6;              // 轨道线压在道路之上，交会处不吃掉
  const TRANSIT_WIDTH = 7;
  // 车厢标记。速度是**常量**，只为了让「有一条线在动」看得见，不代表真实
  // 车速、班次或间隔（规范：运动是示意，不编造班次）。
  // 尺度按真实车辆取（6 节编组地铁约 120 m × 3 m × 4 m），但默认机位框住约
  // 2.6 km，3 m 宽在这里只有 1.5 px——照实画等于看不见。所以往「一眼能认出是辆车」
  // 的方向放大到 100×10×9 m：仍明显比旁边的楼窄（郑州这批楼多数 20–60 m 宽），
  // 不会像先前 54 m 宽 × 40 m 高 × 190 m 长那样读成「一排深色建筑」。
  const TRANSIT_SPEED = 24;              // m/s
  const TRANSIT_LEN = 140, TRANSIT_W = 22, TRANSIT_H = 16;
  const TRANSIT_LINE = 0x3B7186;         // 线路：偏冷的青，与暖色建筑分得开
  const TRANSIT_MARK = 0x14323C;         // 车厢：近黑，在纸色地面上最跳

  let importing = null;                  // load() 的幂等缓存
  let THREE = null;
  let OrbitControls = null;
  // 每次 mount/unmount 自增。await 回来发现代次变了，说明这次 mount 已被
  // 后来者（或 unmount）顶掉，必须原地放弃，不能再碰 state。
  let gen = 0;
  let updaters = [];                     // 逐帧回调（轨道标记），unmount 时清空
  let lastT = 0;

  const state = {
    renderer: null, scene: null, camera: null, controls: null,
    canvas: null, el: null, raf: 0, ro: null, onWinResize: null,
  };

  /* ---------- 加载 ---------- */

  function isReady() { return !!THREE; }

  /** 幂等地把 three + OrbitControls 拉进来。失败不写缓存，下次 mount 可重试。 */
  function load() {
    if (importing) return importing;
    importing = (async () => {
      const core = await import(THREE_SPEC);
      const addon = await import(CONTROLS_SPEC);
      THREE = core;
      OrbitControls = addon.OrbitControls;
    })().catch((err) => { importing = null; throw err; });
    return importing;
  }

  /** 站内产物路径一律按文档基准解析：hash 路由下文档 URL 就是站点根，
   *  用 baseURI 是为了子目录部署或 <base> 时也不跑偏。 */
  function assetUrl(p) {
    try { return new URL(p, document.baseURI).href; } catch (e) { return p; }
  }

  async function fetchBin(url) {
    const res = await fetch(url);
    if (!res.ok) throw new Error("HTTP " + res.status);
    return res.arrayBuffer();
  }

  /* ---------- 窗口与采样 ---------- */

  /** 窗口的米制尺寸。以规范里的等距圆柱为准（bbox → 米）：建筑体块的坐标
   *  就是按这套公式生成的，地面只有同样算才能与它们对齐。size_m 仅在
   *  bbox 缺失时兜底——两者不一致时，可信的是能与建筑对上的那个。 */
  function windowExtent(meta) {
    const win = meta.window || {};
    const bb = Array.isArray(win.bbox) && win.bbox.length === 4 ? win.bbox.map(Number) : null;
    const ok = bb && bb.every(Number.isFinite) && bb[2] > bb[0] && bb[3] > bb[1];
    if (ok) {
      const lat0 = (bb[1] + bb[3]) / 2;
      const mPerLon = M_PER_DEG_LAT * Math.cos(lat0 * DEG);
      return { x: (bb[2] - bb[0]) * mPerLon, z: (bb[3] - bb[1]) * M_PER_DEG_LAT };
    }
    const size = Array.isArray(win.size_m) && win.size_m.length === 2
      ? win.size_m.map(Number) : FALLBACK_WINDOW_M;
    return { x: size[0] || FALLBACK_WINDOW_M[0], z: size[1] || FALLBACK_WINDOW_M[1] };
  }

  /**
   * 贴图 uv 的基准矩形（局部米）。规范要求 `texture_bbox` **必须等于窗口 bbox**：
   * 贴图是**窗口范围**的图，不是整市的图——把郑州那张 137×81 km 的整市图铺在
   * 12 km 窗口上，等于把尺度放大 11 倍，画面上会看到几十公里外的山地。所以 uv
   * 按 `texture_bbox` 算，不去猜窗口范围；缺失才退回「铺满窗口」。
   */
  function textureRect(meta, span) {
    const full = { x0: -span.x / 2, x1: span.x / 2, z0: -span.z / 2, z1: span.z / 2 };
    const tb = meta.texture_bbox;
    if (!Array.isArray(tb) || tb.length !== 4) return full;
    const v = tb.map(Number);
    if (!v.every(Number.isFinite) || !(v[2] > v[0]) || !(v[3] > v[1])) return full;
    const win = meta.window && meta.window.bbox;
    const okWin = Array.isArray(win) && win.length === 4 && win.slice(0, 4).every(Number.isFinite);
    const lonC = okWin ? (Number(win[0]) + Number(win[2])) / 2 : (v[0] + v[2]) / 2;
    const latC = okWin ? (Number(win[1]) + Number(win[3])) / 2 : (v[1] + v[3]) / 2;
    const mPerLon = M_PER_DEG_LAT * Math.cos(latC * DEG);
    return {
      x0: (v[0] - lonC) * mPerLon,
      x1: (v[2] - lonC) * mPerLon,
      z0: (latC - v[3]) * M_PER_DEG_LAT,   // 北边（lat1）→ 最小 z
      z1: (latC - v[1]) * M_PER_DEG_LAT,
    };
  }

  /**
   * 双线性采样地面高程。权重按规范的格心约定：
   * `fx = (lon − lon0)/(lon1 − lon0)·w − 0.5`，也就是 `(x + hx)/cellX − 0.5`；
   * 行号同理（行 0 在北，z 向南增，两者同向）。
   * 采样点落到窗口外时按边缘格心钳制——外推没有数据，钳制只是把边上的高度
   * 延出去一点，窗口边缘那圈本来也是这个值。
   */
  function makeSampler(grid, data, span) {
    if (!data || !grid) return () => 0;
    const w = grid.w, h = grid.h;
    const hx = span.x / 2, hz = span.z / 2;
    const cellX = span.x / w, cellZ = span.z / h;
    const clampI = (i, n) => (i < 0 ? 0 : i > n - 1 ? n - 1 : i);
    return function sample(x, z) {
      const fx = (x + hx) / cellX - 0.5;
      const fz = (z + hz) / cellZ - 0.5;
      let i0 = Math.floor(fx), j0 = Math.floor(fz);
      const tx = fx - i0, tz = fz - j0;
      i0 = clampI(i0, w); j0 = clampI(j0, h);
      const i1 = clampI(i0 + 1, w), j1 = clampI(j0 + 1, h);
      const r0 = j0 * w, r1 = j1 * w;
      const top = data[r0 + i0] * (1 - tx) + data[r0 + i1] * tx;
      const bot = data[r1 + i0] * (1 - tx) + data[r1 + i1] * tx;
      return top * (1 - tz) + bot * tz;
    };
  }

  /**
   * 把 w×h 个高度采样铺成一块地面网格。行 0 是北（bbox 的 lat1）、列 0 是西。
   *
   * **采样约定必须与生成器一致，而且是生成器那一套**：`build_city3d.py` 把采样点
   * 放在**格心**（`lon = lon0 + (i+0.5)/w·Δ`），于是 `cell_m = size_m / w` 恰好成立、
   * w 个格子正好铺满窗口。渲染这边若按「采样点落在窗口四角之间」（`c/(w−1)`）铺，
   * 网格会被拉长 w/(w−1)，且在 384 格的窗口里让地面与建筑横向错开最多半格
   * （15.6 m）——郑州一带地势平缓，量不出差别，坡地上就是整片楼浮在地面之上。
   *
   * 所以这里按格心定位，并在四边各补一圈**贴着窗口边缘**的顶点（值取最近一列
   * 的格心值），网格才仍然铺满窗口而不是向内缩半格。uv 也一并按「窗口左缘=0、
   * 右缘=1」算，纹理才和地面严丝合缝。
   * data 为 null 时得到同样大小的一块平面——无 grid 的城市走这条路径，
   * 不必另写一套平面的代码。
   */
  function buildGround(w, h, data, span, tex) {
    if (!(w > 1) || !(h > 1)) { w = 2; h = 2; data = null; }
    const W = w + 2, H = h + 2;               // 四周各加一圈贴边顶点
    const hx = span.x / 2, hz = span.z / 2;
    const cellX = span.x / w, cellZ = span.z / h;
    const colX = (c) => (c === 0 ? -hx : c === W - 1 ? hx : -hx + (c - 0.5) * cellX);
    const rowZ = (r) => (r === 0 ? -hz : r === H - 1 ? hz : -hz + (r - 0.5) * cellZ);
    const pos = new Float32Array(W * H * 3);
    const uv = new Float32Array(W * H * 2);
    let minY = Infinity, maxY = -Infinity, sumY = 0;
    for (let r = 0; r < H; r++) {
      const sr = Math.min(Math.max(r - 1, 0), h - 1);   // 贴边那圈取最近的格心行
      for (let c = 0; c < W; c++) {
        const i = r * W + c, i3 = i * 3;
        const sc = Math.min(Math.max(c - 1, 0), w - 1);
        const y = data ? data[sr * w + sc] : 0;
        const x = colX(c), z = rowZ(r);
        pos[i3] = x;
        pos[i3 + 1] = y;
        pos[i3 + 2] = z;
        // three 的 v=1 在图像上边缘（north）＝窗口北缘，故 v 与行号反向
        uv[i * 2] = (x - tex.x0) / (tex.x1 - tex.x0);
        uv[i * 2 + 1] = (tex.z1 - z) / (tex.z1 - tex.z0);
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
        sumY += y;
      }
    }
    // 绕序：行号向南增、列号向东增，故朝上的三角形是 (a, a+W, a+1)——
    // 反过来写就成背面，从上看地面会整个消失。
    const idx = new Uint32Array((W - 1) * (H - 1) * 6);
    let k = 0;
    for (let r = 0; r < H - 1; r++) {
      for (let c = 0; c < W - 1; c++) {
        const a = r * W + c, b = a + W, d = a + 1, e = b + 1;
        idx[k++] = a; idx[k++] = b; idx[k++] = d;
        idx[k++] = d; idx[k++] = b; idx[k++] = e;
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    geo.setIndex(new THREE.BufferAttribute(idx, 1));
    return { geo, minY, maxY, meanY: sumY / (W * H) };
  }

  /* ---------- 建筑：由外环挤出体块 ---------- */

  const TRI = new Float32Array(9);          // 一个三角形的三个角（复用，避免每栋楼开数组）
  const QUAD = new Float32Array(12);        // 一面墙的四个角

  /** 环在 (x, z) 平面上的有向面积 ×2。符号＝绕序：负＝顺时针（俯视顺时针）。 */
  function ringArea2(r, m) {
    let a = 0;
    for (let j = 0; j < m; j++) {
      const j2 = j + 1 === m ? 0 : j + 1;
      a += r[j * 2] * r[j2 * 2 + 1] - r[j2 * 2] * r[j * 2 + 1];
    }
    return a;
  }

  /**
   * 建筑体块：schema 2 的产物只给**外环 + 高度**，体块在这里挤出来。
   *
   * 布局（规范 {ad}.buildings.bin，n = count、V = ring_vertices）：
   *   0        Uint32 × n    ring_start
   *   4n       Uint32 × n    ring_count
   *   8n       Float32 × 2V  ring_xy
   *   8n + 8V  Float32 × n   height
   * 三段偏移都是 4 的倍数，可以直接在 ArrayBuffer 上开视图，不必把产物复制一份
   * （v2 郑州约 1.0 MB，v1 的面汤是 7.9 MB——复制一次就是白占一份内存）。
   *
   * 顶盖用 `ShapeUtils.triangulateShape` 做耳切：质心扇形在 L 形、凹形轮廓上会把
   * 三角形摊到轮廓外面（面积对不上，还有一半法线朝下），俯视角一眼就能看出来。
   * OSM way 的方向**不保证绕序**，所以每个三角形的朝向都按它在 (x,z) 投影上的
   * 有向面积现判现翻（法线的 y 分量只与 x、z 有关，与高度无关，所以地形起伏不
   * 影响判定）；墙面的外法线同理，由整个外环的绕序定。
   *
   * 底边逐顶点双线性采样地形（坡地上楼群跟着地形走），顶边 = 底 + height。
   * 整城合并成**一个**非索引 BufferGeometry：一次绘制。
   */
  function buildBuildings(buf, decl, sample) {
    const n = Math.floor(Number(decl && decl.count) || 0);
    const V = Math.floor(Number(decl && decl.ring_vertices) || 0);
    if (!(n > 0) || !(V >= 3)) return null;
    const hOff = 8 * n + 8 * V;                       // 高度段的偏移（已 4 字节对齐）
    if (buf.byteLength < hOff + 4 * n) return null;
    const start = new Uint32Array(buf, 0, n);
    const count = new Uint32Array(buf, 4 * n, n);
    const xy = new Float32Array(buf, 8 * n, 2 * V);
    const height = new Float32Array(buf, hOff, n);

    // 单栋的顶点数上限：用来开一块复用的暂存环
    let maxRing = 3;
    for (let i = 0; i < n; i++) {
      const k = count[i];
      if (k > maxRing && k <= V) maxRing = k;
    }
    const ring = new Float32Array(2 * maxRing);

    /** 第 i 栋的外环去重后写进 ring，返回点数（0 = 这栋丢掉）。 */
    function ringOf(i) {
      const s = start[i], k = count[i];
      if (!(k >= 3) || k > maxRing || s + k > V) return 0;
      let m = 0;
      for (let j = 0; j < k; j++) {
        const x = xy[(s + j) * 2], z = xy[(s + j) * 2 + 1];
        if (!Number.isFinite(x) || !Number.isFinite(z)) return 0;
        if (m > 0) {
          const px = ring[(m - 1) * 2], pz = ring[(m - 1) * 2 + 1];
          if (Math.abs(px - x) < 1e-4 && Math.abs(pz - z) < 1e-4) continue;
        }
        ring[m * 2] = x; ring[m * 2 + 1] = z; m++;
      }
      // 规范说不重复首点；真重复了也去掉，否则会多出一面零宽的墙
      while (m >= 2 && Math.abs(ring[0] - ring[(m - 1) * 2]) < 1e-4
        && Math.abs(ring[1] - ring[(m - 1) * 2 + 1]) < 1e-4) m--;
      return m >= 3 ? m : 0;
    }

    // 第一遍：数出总量（非索引，每栋 2m 个墙三角 + (m−2) 个顶盖三角）
    const hs = new Float32Array(n);
    let hn = 0, verts = 0;
    for (let i = 0; i < n; i++) {
      const m = ringOf(i);
      if (m < 3) continue;
      const h = height[i];
      if (!Number.isFinite(h) || h <= 0) continue;
      if (Math.abs(ringArea2(ring, m)) < 1e-6) continue;     // 零面积：画不出体块
      hs[hn++] = h;
      verts += 9 * m - 6;
    }
    if (!hn || verts < 3) return null;
    const refH = Math.max(HEIGHT_REF_MIN, quantile(hs, hn, HEIGHT_Q));

    const pos = new Float32Array(verts * 3);
    const nrm = new Float32Array(verts * 3);
    const hgt = new Uint8Array(verts);            // 归一化高度，1 字节够（着色是连续的）
    let vi = 0;

    function emit(nx, ny, nz, hv) {
      if (vi + 3 > verts) return;
      for (let k = 0; k < 3; k++) {
        const s = k * 3, d = (vi + k) * 3;
        pos[d] = TRI[s]; pos[d + 1] = TRI[s + 1]; pos[d + 2] = TRI[s + 2];
        nrm[d] = nx; nrm[d + 1] = ny; nrm[d + 2] = nz;
      }
      hgt[vi] = hv; hgt[vi + 1] = hv; hgt[vi + 2] = hv;
      vi += 3;
    }

    // 第四角在前（QUAD 的 12 个数），rev 时反过来连——绕序与法线必须一致
    function emitQuad(nx, ny, nz, hv, rev) {
      const q = QUAD;
      if (rev) {
        TRI[0] = q[0]; TRI[1] = q[1]; TRI[2] = q[2];
        TRI[3] = q[6]; TRI[4] = q[7]; TRI[5] = q[8];
        TRI[6] = q[3]; TRI[7] = q[4]; TRI[8] = q[5];
        emit(nx, ny, nz, hv);
        TRI[0] = q[0]; TRI[1] = q[1]; TRI[2] = q[2];
        TRI[3] = q[9]; TRI[4] = q[10]; TRI[5] = q[11];
        TRI[6] = q[6]; TRI[7] = q[7]; TRI[8] = q[8];
        emit(nx, ny, nz, hv);
      } else {
        TRI[0] = q[0]; TRI[1] = q[1]; TRI[2] = q[2];
        TRI[3] = q[3]; TRI[4] = q[4]; TRI[5] = q[5];
        TRI[6] = q[6]; TRI[7] = q[7]; TRI[8] = q[8];
        emit(nx, ny, nz, hv);
        TRI[0] = q[0]; TRI[1] = q[1]; TRI[2] = q[2];
        TRI[3] = q[6]; TRI[4] = q[7]; TRI[5] = q[8];
        TRI[6] = q[9]; TRI[7] = q[10]; TRI[8] = q[11];
        emit(nx, ny, nz, hv);
      }
    }

    // Vector2 池：耳切要的是 Vector2[]，但每栋楼重新 new 一遍就是几十万个对象
    const pool = [];
    const atV2 = (j) => { if (!pool[j]) pool[j] = new THREE.Vector2(); return pool[j]; };

    for (let i = 0; i < n; i++) {
      const m = ringOf(i);
      if (m < 3) continue;
      const h = height[i];
      if (!Number.isFinite(h) || h <= 0) continue;
      const a2 = ringArea2(ring, m);
      if (Math.abs(a2) < 1e-6) continue;
      // 环在 (x,z) 上是逆时针（a2 > 0）时，按环的顺序连出来的墙法线朝内
      const flip = a2 > 0;
      const hv = Math.round(Math.min(1, Math.max(0, h / refH)) * 255);

      // 墙面：每边一块四边形，底边贴地、顶边 = 底 + height
      for (let j = 0; j < m; j++) {
        const j2 = j + 1 === m ? 0 : j + 1;
        const ax = ring[j * 2], az = ring[j * 2 + 1];
        const bx = ring[j2 * 2], bz = ring[j2 * 2 + 1];
        if (ax === bx && az === bz) continue;
        const ay = sample(ax, az), by = sample(bx, bz);
        let dx = bx - ax, dz = bz - az;
        const L = Math.hypot(dx, dz) || 1;
        dx /= L; dz /= L;
        // 顺时针环（a2 < 0）时外法线是 (−dz, 0, dx)；逆时针时取反
        const nx = flip ? dz : -dz, nz = flip ? -dx : dx;
        QUAD[0] = ax; QUAD[1] = ay; QUAD[2] = az;
        QUAD[3] = bx; QUAD[4] = by; QUAD[5] = bz;
        QUAD[6] = bx; QUAD[7] = by + h; QUAD[8] = bz;
        QUAD[9] = ax; QUAD[10] = ay + h; QUAD[11] = az;
        emitQuad(nx, 0, nz, hv, flip);
      }

      // 顶盖：耳切。contour 是浅拷贝（复用 Vector2 对象），因为 triangulateShape
      // 会就地 pop 掉与首点重合的末点，共享同一个数组会串味。
      const contour = pool.slice(0, m);
      for (let j = 0; j < m; j++) atV2(j).set(ring[j * 2], ring[j * 2 + 1]);
      const faces = THREE.ShapeUtils.triangulateShape(contour, []);
      for (let f = 0; f < faces.length; f++) {
        const tri = faces[f];
        let i0 = tri[0], i1 = tri[1], i2 = tri[2];
        let p = contour[i1], q = contour[i2];
        // 法线的 y 分量只看 x、z：cross(b−a, c−a).y = (bz−az)(cx−ax) − (bx−ax)(cz−az)
        const cy = (p.y - contour[i0].y) * (q.x - contour[i0].x)
          - (p.x - contour[i0].x) * (q.y - contour[i0].y);
        if (cy < 0) { const t = i1; i1 = i2; i2 = t; p = contour[i1]; q = contour[i2]; }
        const ax = contour[i0].x, az = contour[i0].y;
        const bx = p.x, bz = p.y;
        const cx = q.x, cz = q.y;
        const ay = sample(ax, az) + h, by = sample(bx, bz) + h, cyy = sample(cx, cz) + h;
        // 非平面的顶盖（坡地上的楼）也照实算法线，别一律朝上
        const ux = bx - ax, uy = by - ay, uz = bz - az;
        const vx = cx - ax, vy = cyy - ay, vz = cz - az;
        let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
        const nl = Math.hypot(nx, ny, nz) || 1;
        nx /= nl; ny /= nl; nz /= nl;
        TRI[0] = ax; TRI[1] = ay; TRI[2] = az;
        TRI[3] = bx; TRI[4] = by; TRI[5] = bz;
        TRI[6] = cx; TRI[7] = cyy; TRI[8] = cz;
        emit(nx, ny, nz, hv);
      }
    }
    if (vi < 3) return null;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("normal", new THREE.BufferAttribute(nrm, 3));
    geo.setAttribute("aHeight", new THREE.BufferAttribute(hgt, 1, true));   // 归一化 Uint8
    geo.computeBoundingSphere();
    return { geo, buildings: hn, verts: vi, refH };
  }

  /** 第 q 分位数。hs 只填了前 cnt 个。 */
  function quantile(hs, cnt, q) {
    const s = hs.slice(0, cnt).sort();          // TypedArray.sort 是数值序
    return s[Math.min(cnt - 1, Math.max(0, Math.floor(cnt * q)))];
  }

  /* ---------- 折线条带：道路与轨道共用 ---------- */

  /**
   * 折线产物（roads.bin / transit.bin 共用同一套头部）：
   *   0            Uint32 × m   start
   *   4m           Uint32 × m   count
   *   8m           Uint8  × m   class（transit 里是 kind）
   *   align4(9m)   Float32 × 2P xy
   * 三段偏移都能直接开视图（第 3 段按规范对齐到 4 字节）。
   */
  function readPolylines(buf, m, P) {
    if (!(m > 0) || !(P >= 2)) return null;
    const off = (9 * m + 3) & ~3;
    if (buf.byteLength < off + 8 * P) return null;
    return {
      start: new Uint32Array(buf, 0, m),
      count: new Uint32Array(buf, 4 * m, m),
      cls: new Uint8Array(buf, 8 * m, m),
      xy: new Float32Array(buf, off, 2 * P),
    };
  }

  /**
   * 把折线做成贴地的条带。接头用角平分 miter：折点处取相邻两段的角平分方向，
   * 长度 = 半宽 / cos(半角)。转急弯时 cos 趋近 0，会甩出很长的尖，按 3 倍半宽
   * 截断（宁可缺个角，也不要一根扎到隔壁街区去的针）。
   *
   * 每个顶点**各自**双线性采样地形再整体抬高 lift 米：条带宽 24 m 而地形格
   * 31 m，只按中心线采一遍的话宽路会一边陷进地里。
   *
   * 材质用 DoubleSide：OSM way 的方向是随机的，条带朝上的绕序取决于折线走向，
   * 单面剔除会让一半的路直接消失。
   */
  function buildRibbon(buf, decl, sample, lift, widthOf, useClass, onStrip) {
    // 条数在两种产物里的**字段名不同**：规范 `roads` 用 `count`，`transit` 用
    // `routes`（transit 的每一条是「一条线」，不是「一段路」）。这里只认 `count`
    // 的话，轨道那层会数出 m=0、readPolylines 直接返回 null，整层静默降级——
    // 实测就是这么丢掉动画的。两个字段都认。
    const m = Math.floor(Number(decl && (decl.count != null ? decl.count : decl.routes)) || 0);
    const P = Math.floor(Number(decl && decl.polyline_vertices) || 0);
    const d = readPolylines(buf, m, P);
    if (!d) return null;

    let maxN = 2;
    for (let i = 0; i < m; i++) {
      const c = d.count[i];
      if (c > maxN && c <= P) maxN = c;
    }
    const pts = new Float32Array(2 * maxN);

    /** 第 i 条折线去重后写进 pts，返回点数（0 = 丢掉）。 */
    function stripOf(i) {
      const s = d.start[i], k = d.count[i];
      if (!(k >= 2) || k > maxN || s + k > P) return 0;
      let n = 0;
      for (let j = 0; j < k; j++) {
        const x = d.xy[(s + j) * 2], z = d.xy[(s + j) * 2 + 1];
        if (!Number.isFinite(x) || !Number.isFinite(z)) return 0;
        if (n > 0 && Math.abs(pts[(n - 1) * 2] - x) < 1e-4
          && Math.abs(pts[(n - 1) * 2 + 1] - z) < 1e-4) continue;
        pts[n * 2] = x; pts[n * 2 + 1] = z; n++;
      }
      return n >= 2 ? n : 0;
    }

    let verts = 0, strips = 0;
    for (let i = 0; i < m; i++) {
      const n = stripOf(i);
      if (!n) continue;
      strips++;
      verts += 6 * (n - 1);                       // 每段两个三角，非索引
    }
    if (!strips || verts < 6) return null;

    const pos = new Float32Array(verts * 3);
    const cls = useClass ? new Uint8Array(verts) : null;
    let vi = 0;
    const off = new Float32Array(2 * maxN);       // 每点两侧的偏移（半宽已含 miter）

    for (let i = 0; i < m; i++) {
      const n = stripOf(i);
      if (!n) continue;
      const half = widthOf(i) / 2;
      for (let j = 0; j < n; j++) {
        let ix, iz, ox, oz;
        const x = pts[j * 2], z = pts[j * 2 + 1];
        if (j > 0) {
          ix = x - pts[(j - 1) * 2]; iz = z - pts[(j - 1) * 2 + 1];
          const l = Math.hypot(ix, iz) || 1; ix /= l; iz /= l;
        } else { ix = 0; iz = 0; }
        if (j < n - 1) {
          ox = pts[(j + 1) * 2] - x; oz = pts[(j + 1) * 2 + 1] - z;
          const l = Math.hypot(ox, oz) || 1; ox /= l; oz /= l;
        } else { ox = 0; oz = 0; }
        if (!ix && !iz) { ix = ox; iz = oz; }
        if (!ox && !oz) { ox = ix; oz = iz; }
        // 两条边的左法线（(−dz, dx)）相加再归一化就是角平分线
        const nix = -iz, niz = ix, nox = -oz, noz = ox;
        let mx = nix + nox, mz = niz + noz;
        const ml = Math.hypot(mx, mz);
        let k = 1;
        if (ml > 1e-6) {
          mx /= ml; mz /= ml;
          const cos = mx * nix + mz * niz;         // = cos(半角)
          if (cos > 1e-3) k = Math.min(3, 1 / cos); // 急弯截断，别甩出尖
        } else { mx = nix; mz = niz; }
        off[j * 2] = mx * half * k;
        off[j * 2 + 1] = mz * half * k;
      }
      const cv = useClass ? d.cls[i] : 0;
      for (let j = 0; j < n - 1; j++) {
        const ax = pts[j * 2] + off[j * 2], az = pts[j * 2 + 1] + off[j * 2 + 1];
        const bx = pts[j * 2] - off[j * 2], bz = pts[j * 2 + 1] - off[j * 2 + 1];
        const j2 = j + 1;
        const cx = pts[j2 * 2] + off[j2 * 2], cz = pts[j2 * 2 + 1] + off[j2 * 2 + 1];
        const dx = pts[j2 * 2] - off[j2 * 2], dz = pts[j2 * 2 + 1] - off[j2 * 2 + 1];
        const ay = sample(ax, az) + lift, by = sample(bx, bz) + lift;
        const cy = sample(cx, cz) + lift, dy = sample(dx, dz) + lift;
        if (vi + 6 > verts) break;
        const put = (px, py, pz) => {
          pos[vi * 3] = px; pos[vi * 3 + 1] = py; pos[vi * 3 + 2] = pz;
          if (cls) cls[vi] = cv;
          vi++;
        };
        put(ax, ay, az); put(bx, by, bz); put(dx, dy, dz);
        put(ax, ay, az); put(dx, dy, dz); put(cx, cy, cz);
      }
      if (onStrip) onStrip(i, pts, n);
    }
    if (vi < 6) return null;
    const geo = new THREE.BufferGeometry();
    // 顶点数按估计开好，实际用得少时切一刀，免得把整块空白也交给 GPU
    geo.setAttribute("position", new THREE.BufferAttribute(pos.subarray(0, vi * 3), 3));
    if (cls) geo.setAttribute("aClass", new THREE.BufferAttribute(cls.subarray(0, vi), 1));
    geo.computeBoundingSphere();
    return { geo, strips, verts: vi };
  }

  /* ---------- 着色器 ---------- */

  const BUILDING_VS = `
    attribute float aHeight;
    varying float vHeight;
    varying vec3 vN;
    void main() {
      vHeight = aHeight;
      vN = normal;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }`;

  // 体块是封闭的（四面墙 + 顶盖 + 没有底板，但相机被压在水平面之上，看不到底），
  // 所以只画正面就够，省一半的片元。
  //
  // **输出色彩空间必须自己声明**：`new THREE.Color(0xD3C7AC)` 会把 sRGB 十六进制
  // 转成线性工作空间，而自定义 ShaderMaterial 不会像内置材质那样在最后做
  // linear → sRGB 编码。不写这一行，线性值会被当成 sRGB 直接写进画布：实测
  // 楼顶落成 rgb(144,88,59)，而调色板上要的是 rgb(190,142,114)——整城发暗发红，
  // 「暖石色」看着像锈铁。片段着色器末尾的 #include 由 three 注入这段转换。
  const BUILDING_FS = `
    uniform vec3 uLow;
    uniform vec3 uHigh;
    uniform vec3 uSun;
    varying float vHeight;
    varying vec3 vN;
    void main() {
      vec3 n = normalize(vN);
      float lam = max(dot(n, normalize(uSun)), 0.0);
      vec3 base = mix(uLow, uHigh, clamp(vHeight, 0.0, 1.0));
      gl_FragColor = vec4(base * (0.58 + 0.5 * lam), 1.0);
      #include <colorspace_fragment>
    }`;

  // 道路按 class 取色。uRoad 是常量下标访问（GLSL 里数组下标的变量索引有版本坑），
  // 所以写成一条比较链；只有 8 档，片元上的开销可以忽略。
  const ROAD_VS = `
    attribute float aClass;
    varying float vClass;
    void main() {
      vClass = aClass;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }`;

  const ROAD_FS = `
    uniform vec3 uRoad[8];
    varying float vClass;
    void main() {
      vec3 c = uRoad[7];
      if (vClass < 0.5) c = uRoad[0];
      else if (vClass < 1.5) c = uRoad[1];
      else if (vClass < 2.5) c = uRoad[2];
      else if (vClass < 3.5) c = uRoad[3];
      else if (vClass < 4.5) c = uRoad[4];
      else if (vClass < 5.5) c = uRoad[5];
      else if (vClass < 6.5) c = uRoad[6];
      gl_FragColor = vec4(c, 1.0);
      #include <colorspace_fragment>
    }`;

  /* ---------- 相机 ---------- */

  /**
   * 让 sx × sz 这么大一块地入画需要多远。相机方位由俯视角定死，只解「距离」一个未知数：
   * 沿视线方向的平移不改变角点在相机系里的 x/y，只改变它到相机的前向深度
   * （深度 = d − 角点在视线上的投影），于是每个角点给出一个**下界**
   * d ≥ 投影 + |横向偏移| / tan(半视角)，取所有角点的最大值即可——
   * 比拿包围球估要贴边，容器很宽或很窄时也不会把城市切掉。
   */
  function fitDistance(sx, sz, yLo, yHi, aspect) {
    const yMid = (yLo + yHi) / 2;
    const e3 = new THREE.Vector3(0, Math.cos(POLAR0), Math.sin(POLAR0));
    const e1 = new THREE.Vector3(1, 0, 0);
    const e2 = new THREE.Vector3().crossVectors(e3, e1);
    const halfV = Math.tan(FOV * DEG / 2);
    const halfH = halfV * aspect;
    const p = new THREE.Vector3();
    let d = -Infinity;
    for (let sx2 = -1; sx2 <= 1; sx2 += 2) {
      for (let sz2 = -1; sz2 <= 1; sz2 += 2) {
        for (let i = 0; i < 2; i++) {
          p.set(sx2 * sx / 2, (i ? yHi : yLo) - yMid, sz2 * sz / 2);
          const depth = p.dot(e3);
          d = Math.max(d,
            depth + Math.abs(p.dot(e1)) / halfH,
            depth + Math.abs(p.dot(e2)) / halfV);
        }
      }
    }
    return Math.max(d, 200);
  }

  /**
   * 定初视角。默认**不**把整个 12×10 km 窗口一口气框进来：那样 30 m 的楼在千像素
   * 宽的画布上只剩两三个像素，看到的是一片城市肌理、不是一栋栋楼，也就没有
   * mini-tokyo-3d 那个观感。改成只框住中间约 DEFAULT_VIEW_M 见方，往外滚仍能
   * 回到整窗（maxDistance 按整窗的拟合距离给）——近处看楼、远处看全城，两者都要。
   */
  function frameCamera(camera, controls, span, yLo, yHi, aspect) {
    const target = new THREE.Vector3(0, (yLo + yHi) / 2, 0);
    const e3 = new THREE.Vector3(0, Math.cos(POLAR0), Math.sin(POLAR0));
    const dFull = fitDistance(span.x, span.z, yLo, yHi, aspect) * FIT_MARGIN;
    const k = Math.min(1, DEFAULT_VIEW_M / Math.min(span.x, span.z));
    const d = (k < 1 ? fitDistance(span.x * k, span.z * k, yLo, yHi, aspect) : dFull / FIT_MARGIN) * FIT_MARGIN;
    camera.near = Math.max(1, d / 400);
    camera.far = dFull * 8 + 40000;
    camera.position.copy(target).addScaledVector(e3, d);
    camera.updateProjectionMatrix();
    controls.target.copy(target);
    // 拉近到街面、拉远到整窗：上限按整窗拟合距离给，别让读者在近处看完
    // 就再也退不出来（原来的 d*4 是相对初视角的，缩进后上限跟着变小）。
    controls.minDistance = Math.max(30, d * 0.05);
    controls.maxDistance = Math.max(d * 2, dFull * 1.15);
    controls.update();
  }

  /* ---------- 场景拆卸 ---------- */

  function disposeScene() {
    const s = state.scene;
    if (!s) return;
    s.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      const m = o.material;
      if (!m) return;
      for (const one of (Array.isArray(m) ? m : [m])) {
        if (one.map) one.map.dispose();
        one.dispose();
      }
    });
    state.scene = null;
  }

  function unmount() {
    gen++;
    if (state.raf) { cancelAnimationFrame(state.raf); state.raf = 0; }
    if (state.ro) { state.ro.disconnect(); state.ro = null; }
    if (state.onWinResize) {
      window.removeEventListener("resize", state.onWinResize);
      state.onWinResize = null;
    }
    if (state.controls) { state.controls.dispose(); state.controls = null; }
    updaters = [];
    lastT = 0;
    disposeScene();
    if (state.renderer) {
      state.renderer.dispose();
      // 一个页面同时存活的 WebGL 上下文有上限（Chrome 是 16 个），
      // 反复进出 3D 视图只 dispose 不释放上下文，迟早把新场景挤掉。
      if (state.renderer.forceContextLoss) state.renderer.forceContextLoss();
      state.renderer = null;
    }
    if (state.canvas && state.canvas.parentNode) {
      state.canvas.parentNode.removeChild(state.canvas);
    }
    state.canvas = null;
    state.camera = null;
    state.el = null;
  }

  function isActive() { return !!state.renderer; }

  /** 按容器实际尺寸重新配画布与相机。尺寸为 0（视图刚隐藏）时跳过，
   *  否则 aspect 会算成 0/1，投影矩阵坏掉且再也不会自己恢复。 */
  function resize() {
    if (!state.renderer || !state.camera || !state.el) return;
    const r = state.el.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width));
    const h = Math.max(1, Math.round(r.height));
    state.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    state.renderer.setSize(w, h);
    state.camera.aspect = w / h;
    state.camera.updateProjectionMatrix();
  }

  /* ---------- 挂载 ---------- */

  function loop(now) {
    state.raf = requestAnimationFrame(loop);
    if (!state.renderer) return;
    const t = typeof now === "number" ? now : performance.now();
    // 标签页切回来时 now 会跳很大一截，不夹住的话轨道标记会瞬移
    const dt = lastT ? Math.min(0.1, Math.max(0, (t - lastT) / 1000)) : 0;
    lastT = t;
    for (let i = 0; i < updaters.length; i++) updaters[i](dt, t / 1000);
    state.controls.update();   // 开了阻尼就必须逐帧 update，否则松手后不会收敛
    state.renderer.render(state.scene, state.camera);
  }

  /** schema 2 才按新布局解析。schema 1 的面汤读进来只会是一摊乱码，
   *  所以那一层直接降级——少画一层是允许的，画错不行。 */
  function isSchema2(meta) {
    return Number(meta && meta.schema) === 2;
  }

  async function mount(el, opts) {
    if (!el || typeof el.appendChild !== "function") return { ok: false, reason: "container" };
    unmount();                                  // 反复 mount 必须整套换掉
    const my = ++gen;

    try {
      await load();
    } catch (e) {
      return { ok: false, reason: "load" };
    }
    if (my !== gen) return { ok: false, reason: "superseded" };

    const meta = opts && opts.meta;
    if (!meta || typeof meta !== "object") return { ok: false, reason: "meta" };

    const opts3 = opts || {};
    const span = windowExtent(meta);
    const schema2 = isSchema2(meta);

    // 先建渲染器：它是唯一可能因环境而失败的一步，失败时页面上还没有
    // 任何我们插入的节点，直接返回即可（不留下半张 canvas）。
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (e) {
      return { ok: false, reason: "webgl" };
    }

    const canvas = renderer.domElement;
    canvas.style.display = "block";
    if (opts3.adcode != null) canvas.dataset.adcode = String(opts3.adcode);
    el.appendChild(canvas);

    // 从这里开始 state 指着本次挂载，之后的 await 若被顶掉，由新的
    // mount/unmount 负责收拾（它们各自会调 unmount）。
    state.renderer = renderer;
    state.canvas = canvas;
    state.el = el;
    state.scene = new THREE.Scene();
    state.scene.background = cssColor(el, "--bg-deep", SKY_FALLBACK);

    const degraded = [];
    let grid = meta.grid && meta.grid.file ? meta.grid : null;

    // 地面高度：行主序 Float32Array，小端（本机字节序即小端，直接开视图）
    let heights = null;
    if (grid) {
      try {
        const gw = Math.floor(grid.w), gh = Math.floor(grid.h);
        const buf = await fetchBin(assetUrl("assets/city3d/" + grid.file));
        if (my !== gen) return { ok: false, reason: "superseded" };
        const n = gw * gh;
        const arr = new Float32Array(buf, 0, Math.floor(buf.byteLength / 4));
        if (gw > 1 && gh > 1 && arr.length >= n) heights = arr.subarray(0, n);
        else degraded.push("grid");
        grid = gw > 1 && gh > 1 ? { w: gw, h: gh } : null;
      } catch (e) {
        grid = null;
        degraded.push("grid");
      }
    }

    const sample = makeSampler(grid, heights, span);
    const tex = textureRect(meta, span);
    const ground = buildGround(grid ? grid.w : 2, grid ? grid.h : 2,
      heights, span, tex);

    const groundMat = new THREE.MeshBasicMaterial(
      meta.texture ? {} : { color: GROUND_FALLBACK });
    state.scene.add(new THREE.Mesh(ground.geo, groundMat));

    // 贴图不 await：一张 200 KB 的图晚半秒到是正常的，3D 不该为它卡住首帧。
    if (meta.texture) {
      const tl = new THREE.TextureLoader().load(assetUrl(meta.texture),
        undefined, undefined,
        () => {   // 图挂了就退回单色地面，不该因为贴图让整块 3D 一起失败
          groundMat.map = null;
          groundMat.color.set(GROUND_FALLBACK);
          groundMat.needsUpdate = true;
        });
      tl.colorSpace = THREE.SRGBColorSpace;
      tl.anisotropy = renderer.capabilities.getMaxAnisotropy();
      groundMat.map = tl;
      groundMat.needsUpdate = true;
    }

    // 建筑：一次绘制
    const bld = (meta.buildings && meta.buildings.file) ? meta.buildings : null;
    if (bld && (schema2 || bld.ring_vertices != null)) {
      try {
        const buf = await fetchBin(assetUrl("assets/city3d/" + bld.file));
        if (my !== gen) return { ok: false, reason: "superseded" };
        const built = buildBuildings(buf, bld, sample);
        if (!built) {
          degraded.push("buildings");
        } else {
          const mat = new THREE.ShaderMaterial({
            uniforms: {
              uLow: { value: new THREE.Color(BLD_LOW) },
              uHigh: { value: new THREE.Color(BLD_HIGH) },
              uSun: { value: new THREE.Vector3(SUN[0], SUN[1], SUN[2]).normalize() },
            },
            vertexShader: BUILDING_VS,
            fragmentShader: BUILDING_FS,
          });
          state.scene.add(new THREE.Mesh(built.geo, mat));
        }
      } catch (e) {
        degraded.push("buildings");
      }
    } else if (bld) {
      degraded.push("buildings");            // 有产物但不是 schema 2，不猜
    }

    // 道路：合并成一条几何，按 class 取宽与色
    const road = (meta.roads && meta.roads.file) ? meta.roads : null;
    if (road && schema2) {
      try {
        const buf = await fetchBin(assetUrl("assets/city3d/" + road.file));
        if (my !== gen) return { ok: false, reason: "superseded" };
        const built = buildRibbon(buf, road, sample, ROAD_LIFT,
          (i) => ROAD_CLASS[Math.min(ROAD_CLASS.length - 1, clsOf(buf, road, i))].w, true, null);
        if (!built) {
          degraded.push("roads");
        } else {
          const mat = new THREE.ShaderMaterial({
            uniforms: { uRoad: { value: ROAD_CLASS.map((r) => new THREE.Color(r.c)) } },
            vertexShader: ROAD_VS,
            fragmentShader: ROAD_FS,
            side: THREE.DoubleSide,
          });
          state.scene.add(new THREE.Mesh(built.geo, mat));
        }
      } catch (e) {
        degraded.push("roads");
      }
    } else if (road) {
      degraded.push("roads");
    }

    // 轨道：线 + 一个匀速行驶的标记（示意，不代表班次）
    const tr = (meta.transit && meta.transit.file) ? meta.transit : null;
    if (tr && schema2 && Math.floor(Number(tr.routes) || 0) > 0) {
      try {
        const buf = await fetchBin(assetUrl("assets/city3d/" + tr.file));
        if (my !== gen) return { ok: false, reason: "superseded" };
        const paths = [];
        const line = buildRibbon(buf, tr, sample, TRANSIT_LIFT,
          () => TRANSIT_WIDTH, false,
          (i, pts, n) => paths.push(makePath(pts, n, i)));
        if (!line || !paths.length) {
          degraded.push("transit");
        } else {
          state.scene.add(new THREE.Mesh(line.geo, new THREE.MeshBasicMaterial({
            color: TRANSIT_LINE, side: THREE.DoubleSide,
          })));
          const mgeo = new THREE.BoxGeometry(1, 1, 1);
          const mmat = new THREE.MeshBasicMaterial({ color: TRANSIT_MARK });
          const p = { x: 0, z: 0, tx: 0, tz: 1 };
          for (const path of paths) {
            const mesh = new THREE.Mesh(mgeo, mmat);
            mesh.scale.set(TRANSIT_W, TRANSIT_H, TRANSIT_LEN);
            state.scene.add(mesh);
            const step = (dt) => {
              path.s += TRANSIT_SPEED * dt;
              const s = (path.s + path.phase) % path.total;
              // 匀速＝沿弧长线性推进（折线顶点密，段内线性插值足够）
              path.at(s, p);
              mesh.position.set(p.x, sample(p.x, p.z) + TRANSIT_LIFT + TRANSIT_H / 2, p.z);
              mesh.rotation.y = Math.atan2(p.tx, p.tz);   // 车头朝切线方向
            };
            step(0);
            updaters.push(step);
          }
        }
      } catch (e) {
        degraded.push("transit");
      }
    } else if (tr) {
      degraded.push("transit");
    }

    if (my !== gen) return { ok: false, reason: "superseded" };

    const rect = el.getBoundingClientRect();
    const aspect = Math.max(1, Math.round(rect.width)) / Math.max(1, Math.round(rect.height));
    const camera = new THREE.PerspectiveCamera(FOV, aspect, 1, 400000);
    state.camera = camera;
    const controls = new OrbitControls(camera, canvas);
    state.controls = controls;
    controls.enableDamping = true;         // 拖拽松手后缓停，转动才有手感
    controls.dampingFactor = 0.07;
    controls.minPolarAngle = 0.05;         // 不许翻到天顶的退化位（那里方位角无意义）
    controls.maxPolarAngle = POLAR_MAX;    // 不许钻到地面以下
    controls.screenSpacePanning = false;   // 平移跟着地面走，像拖动地图

    frameCamera(camera, controls, span,
      heights ? ground.minY : 0, heights ? ground.maxY : 0, aspect);
    resize();
    lastT = 0;
    loop();

    // 容器尺寸变化（侧栏开合、窗口缩放）与 DPR 变化都在这里收敛
    state.onWinResize = resize;
    window.addEventListener("resize", state.onWinResize);
    if (typeof ResizeObserver !== "undefined") {
      state.ro = new ResizeObserver(resize);
      state.ro.observe(el);
    }

    return degraded.length ? { ok: true, degraded } : { ok: true };
  }

  /** 道路 class 字节。单独取出来是因为 buildRibbon 只把 class 数组喂给着色器
   *  用的属性，拿宽度时还得再读一次同一个头部。 */
  function clsOf(buf, decl, i) {
    const m = Math.floor(Number(decl.count) || 0);
    const off = 8 * m + i;
    if (off >= buf.byteLength) return 7;
    return new Uint8Array(buf)[off];
  }

  /**
   * 一条轨道折线的弧长参数化。`pts` 是 ribbon 那边复用的暂存数组，
   * 必须拷一份——否则下一条折线会把它覆盖掉。
   */
  function makePath(pts, n, i) {
    const xy = pts.slice(0, n * 2);
    const cum = new Float32Array(n);
    for (let j = 1; j < n; j++) {
      cum[j] = cum[j - 1]
        + Math.hypot(xy[j * 2] - xy[(j - 1) * 2], xy[j * 2 + 1] - xy[(j - 1) * 2 + 1]);
    }
    const total = cum[n - 1] > 1e-3 ? cum[n - 1] : 1;
    return {
      total,
      s: 0,
      // 每条线错开一个相位，否则所有车厢从各自起点一起出发，看着像被谁推了一把
      phase: (i * 0.37 % 1) * total,
      at(s, out) {
        let lo = 0, hi = n - 1;
        while (hi - lo > 1) {
          const mid = (lo + hi) >> 1;
          if (cum[mid] <= s) lo = mid; else hi = mid;
        }
        const seg = cum[hi] - cum[lo] || 1;
        const f = Math.min(1, Math.max(0, (s - cum[lo]) / seg));
        out.x = xy[lo * 2] + (xy[hi * 2] - xy[lo * 2]) * f;
        out.z = xy[lo * 2 + 1] + (xy[hi * 2 + 1] - xy[lo * 2 + 1]) * f;
        const dx = xy[hi * 2] - xy[lo * 2], dz = xy[hi * 2 + 1] - xy[lo * 2 + 1];
        const l = Math.hypot(dx, dz) || 1;
        out.tx = dx / l; out.tz = dz / l;
      },
    };
  }

  /** 天空取站点的 CSS 变量，缺了或不是颜色字面量就退回常量——
   *  3D 视图不能是黑底，那会在纸色界面里开一个洞。 */
  function cssColor(el, name, fallback) {
    try {
      const v = getComputedStyle(el).getPropertyValue(name).trim();
      if (v) return new THREE.Color(v);
    } catch (e) { /* 变量缺失或值不可解析 */ }
    return new THREE.Color(fallback);
  }

  return { isReady, load, mount, unmount, resize, isActive };
})();
