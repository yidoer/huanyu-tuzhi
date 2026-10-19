/* check_city3d.cjs — 城市 3D 子视图（#/{adcode}/3d）的真实浏览器测试
 *
 * 断言用户看得见的行为，不看任何内部标志（不读 draw-call 计数、实例数，
 * 也不碰 window 上的调试对象）：城市没画出来时，画布就是一张空白/纯色的图，
 * 而「自查标志」仍然可能是绿的。本仓库被同类坑咬过——字段名写成 file 而渲染方
 * 读 src，9 张图全是空 <img>，文件都在、字节数也对（见 check_lane_images.cjs）。
 * 所以「3D 到底画没画」以截图像素为准，不以日志/标志为准。
 *
 * 入口的判据是**一份索引** assets/city3d/index.json（见 docs/城市3D产物规范.md）：
 * 站点只读它，不逐个探 {ad}.meta.json——3299 个条目里只有极少数有产物，逐个探
 * 等于每次翻页往控制台丢一条 404，而本站的浏览器检查断言「无 console.error」。
 *
 * 断言清单（AD = 410100 郑州，测试城市；负例城市从 CANDS 里挑一个确实不在索引中的）：
 *   0. assets/city3d/index.json 存在、含 AD，且 {AD}.meta.json 真读得到。
 *      缺了的话下面整段都在测一个不存在的输入，先说清楚缺什么。
 *   1. #/{AD}：#btn-3d 存在、可见、aria-pressed=false、带 .ghost-btn 与文案「立体」，
 *      且 SVG 地图照常渲染（path.region > 0）。「可见」按 display / visibility /
 *      opacity / 尺寸 四项合判：本仓库的 [hidden] 被后写的
 *      .ghost-btn { display: inline-flex } 盖掉过（style.css 里已记两次同类事故：
 *      .map-status、.dl-dock），只看 attribute 会得到假绿。
 *   1b. 未进 3D 时按钮走「关」的样式（.is-off = 压暗 + 删除线），进了 3D 就没有——
 *      这一条按 computed style 判，不按类名判。
 *   2. 点 #btn-3d：#map 加 .is-3d、其中出现 <canvas>、SVG 不再可见（CSS 是
 *      .is-3d svg { display: none }），且画布后备缓冲尺寸 = 容器 CSS 尺寸 ×
 *      devicePixelRatio（留容差给小数取整）。「SVG 不再可见」除了算样式，
 *      还在地图中部做一次 elementFromPoint——「把 SVG 留在原地、只是被画布
 *      盖住」同样是用户看不见，但样式判据会漏掉这种实现。
 *   3. 画布不是一张空平面：截图里不同颜色数（5 bit/通道量化）与「非背景像素」
 *      占比都要够。注意这一条只能排除空白/纯色画布——地面贴图本身也是彩色的，
 *      所以另有 3c 的差分来证伪「只有地面、没有建筑」。
 *   3b. 署名条 .city3d-credit：3D 时在、退出后不在，且文案里**真的写出**估算栋数
 *      （与 meta 的 buildings.height_source.estimated 对得上）并带上 OSM/ODbL 署名。
 *      把估算当实测是本站硬红线（AGENTS.md 第 1 条），只写「含估算」而不给数字
 *      不算署明。
 *   3c.【差分】把 {AD}.buildings.bin 改写成 404 后冷启动同一深链，画面必须
 *      **明显不同**（像素确实来自建筑），而且仍然是一张**有内容**的画面
 *      （不是退化到空白——渲染方对缺件本来就是降级的，见 city3d.js 的
 *      degraded 分支）。拆成两条是为了分开诊断两种失败：建筑压根没画，
 *      与缺件时没降级。这是唯一能证伪「像素来自建筑」的断言。
 *   4. 相机听用户的：在画布上拖拽后画面明显变化；再滚轮缩放，再次明显变化。
 *      同时取一段等长的静止期做基线：拖拽造成的变化必须远大于静止期的变化，
 *      否则「画面变了」可能只是自转/动画，不等于相机响应了拖拽。
 *   4b. 3D 挂载时条目浮窗会自动展开（render3d 里 openPanel），盖住地图中央；
 *      像素与拖拽断言前必须先关掉它，否则截图与命中测试量到的是对话框而不是
 *      画布。断言的是「收得掉」——收不掉的话后面量到的就不是地图。
 *   5a.【反例·没有产物】把 index.json 改写成 {"adcodes": []}——是**有效但为空**的
 *      索引，不是 404：测的是「这城没有 3D」，不是「索引坏了」。此时 #/{AD} 必须是
 *      正常 SVG 图、#btn-3d 隐藏；深链 #/{AD}/3d 必须把地址栏纠正回 #/{AD} 并画出
 *      平面图——不留停在 /3d 的假地址、不留空画布。
 *   5b.【反例·索引说有、产物是坏的】用真实索引，把 {AD}.meta.json 改写成 404：
 *      深链 /3d 必须退回平面 SVG 图、hash 纠正掉 /3d，并且**给出可见的说明**
 *      （#map-status），而不是留一张空画布。与 5a 是两回事：一个是「没有 3D」，
 *      一个是「3D 没载入」。此时索引仍说有好，故按钮仍在（只是没进 3D）。
 *   5c.【反例·真实索引里没有的城市】索引里没有的 adcode 不进 3D、不显示按钮，
 *      地图照常画——按钮的出现真的由索引驱动，不是恒显示。
 *   5d.【反例·3D 引擎载不进来】把 three.js 的模块打成 404（等同于老机器 /
 *      关掉硬件加速）：必须退回平面图、纠正 hash，且**屏幕上留着**一句说明。
 *      这条走的是 mount 返回 !ok 的分支，与 5b 同源但成因不同。
 *   6.【边界】420×900：canvas 吃满页头与页脚之间的高度（上下各 ≤1 px），
 *      且页面没有横向滚动（scrollWidth ≤ 视口宽 + 1）。
 *   7. 面板/面包屑一致：3D 下 breadcrumb 末级仍是「郑州市」且链上有「河南」，
 *      #panel-body 仍是郑州的内容。3D 是同一地点的另一种画法，不是另一个导航面。
 *   8. 深链与历史：冷启动 #/{AD}/3d 直接进 3D；history.back() 回到 SVG 视图、
 *      forward() 再回 3D。hash 变了但 DOM 没换的话，用户按后退看着像「没反应」。
 *      再点一次 #btn-3d 退出时，canvas 与署名条都要撤走（否则它们会压在 SVG 上）。
 *   9. 全程无 pageerror / console.error。例外只有 5b 与 3c 里故意制造的 404：
 *      check_terrain.cjs 的做法是把那一页的 console 整个不接，这里改成按 URL
 *      忽略（白名单里只放那一条产物路径），其余错误照收——比整页静音严。
 *  10. 地势不回归：进出一次 3D 之后，#btn-terrain 与地势层的行为仍与
 *      check_terrain.cjs 断言的一致（省级视图两层 image、按钮开合生效）。
 *      3D 若把 SVG 渲染器留成半死状态，这一条会先红。
 *
 * 用法：node tools/check_city3d.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`；
 *   并需先跑 tools/build_city3d.py 产出 assets/city3d/{index.json,410100.*}。
 *   两条环境纪律（都是实测踩到的）：
 *   · 别让生成器在跑的时候重写产物。那一轮会读到写了一半的 .bin，
 *     差分与深链断言会假红。
 *   · 别和别的浏览器检查同时跑。`python -m http.server` 的 accept 队列只有 5，
 *     两个检查并发时页面偶发 ERR_CONNECTION_REFUSED，整轮会连着红一片
 *     （报出来的正是那条资源加载失败——不是断言写错了）。
 */
"use strict";
const { chromium } = require("playwright-core");
// 站外请求闸门：任何第三方请求一律 abort（abort 会触发 requestfailed，
// 由本脚本的失败请求断言兜住）。three.js 与 d3 都随仓库分发，不该有站外请求。
const guard = require("./check_external.cjs");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
const AD = "410100";        // 郑州：测试城市（索引里应当有它）
const CANDS = ["410200", "410300", "410400", "411300", "411400"];   // 反例候选：索引里没有的城市
const errors = [];
let pass = 0, fail = 0, allOk = true;

function report(ok, label) {
  ok ? pass++ : fail++;
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}`);
}

/* 收集脚本错误。ignore 里是**故意**制造的 404 的 URL 片段（见 3c 与 5b）：
 * 浏览器会把 subresource 的 404 记成 console error，那是预期，不是缺陷；
 * 但只忽略命中这些 URL 的条目，其余错误照收——比「整页不接 console」严。
 * （fetch() 的 404 本身不会进 console，这层是兜底：渲染方若改用 <img>/<script>
 * 取产物，噪声还是要挡住，而真正的脚本错误不能被一起挡住。） */
function watch(page, tag, ignore = []) {
  page.on("pageerror", (e) => errors.push(`${tag} pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    const url = (m.location() && m.location().url) || "";
    if (ignore.some((s) => url.includes(s))) return;
    // 带上 URL。只写 m.text() 时，「Failed to load resource」这类消息完全看不出
    // 是哪个请求失败了——实测排查时会以为是地图脚本，实际可能是 CDN 或产物。
    errors.push(`${tag} console: ${m.text()}${url ? " @ " + url : ""}`);
  });
  page.on("requestfailed", (r) => {
    const url = r.url() || "";
    if (ignore.some((s) => url.includes(s))) return;
    errors.push(`${tag} requestfailed: ${url} ${(r.failure() || {}).errorText || ""}`);
  });
}

/* 元素「真的看得见」吗？四项都要过。缺元素返回 null（不存在 ≠ 不可见，
 * 有些断言要的正是「不存在」）。 */
async function visible(page, sel) {
  return page.evaluate((s) => {
    const el = document.querySelector(s);
    if (!el) return null;
    const st = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    return st.display !== "none" && st.visibility !== "hidden" &&
           parseFloat(st.opacity) > 0.05 && r.width > 0 && r.height > 0;
  }, sel);
}

/* 一次取齐 3D 相关的用户可见状态，免得在断言之间页面又动过。 */
async function state3d(page) {
  return page.evaluate(() => {
    const map = document.querySelector("#map");
    const cv = map ? map.querySelector("canvas") : null;
    const svg = document.querySelector(".map-container svg");
    const btn = document.getElementById("btn-3d");
    const vis = (el) => {
      if (!el) return false;
      const st = getComputedStyle(el), r = el.getBoundingClientRect();
      return st.display !== "none" && st.visibility !== "hidden" &&
             parseFloat(st.opacity) > 0.05 && r.width > 0 && r.height > 0;
    };
    let box = null;
    if (cv) {
      const r = cv.getBoundingClientRect();
      box = { bw: cv.width, bh: cv.height, cw: r.width, ch: r.height };
    }
    const credit = map ? map.querySelector(".city3d-credit") : null;
    return {
      is3d: !!(map && map.classList.contains("is-3d")),
      canvasCount: map ? map.querySelectorAll("canvas").length : -1,
      canvasVisible: vis(cv),
      box,
      svgVisible: vis(svg),
      btnVisible: vis(btn),
      btnPressed: btn ? btn.getAttribute("aria-pressed") : null,
      btnText: btn ? btn.textContent.trim() : null,
      btnClass: btn ? btn.className : "",
      btnDeco: btn ? getComputedStyle(btn).textDecorationLine : null,
      btnOpacity: btn ? parseFloat(getComputedStyle(btn).opacity) : null,
      credit: credit ? { text: credit.textContent, visible: vis(credit) } : null,
      regions: document.querySelectorAll("path.region").length,
      dpr: window.devicePixelRatio || 1,
      hash: location.hash,
    };
  });
}

async function snap(loc) {
  try { return await loc.screenshot({ type: "png" }); }
  catch { return null; }
}

/* 元素在就点，不在/不可点就返回 false——不让一次超时把整轮断言带走，
 * 后面的断言会自己说出问题在哪。 */
async function clickIfVisible(loc, ms = 6000) {
  try { await loc.click({ timeout: ms }); return true; }
  catch { return false; }
}

/* 截图 → 像素统计。PNG 交给浏览器自己解码（deflate + 解滤波不必在 Node 里
 * 重写一遍，也就不必引第三方依赖），只把统计结果带回 Node。
 * 分析在 200 px 宽的降采样图上做：相机一动像素几乎全变，原始分辨率对
 * 「变了多少」没有帮助，只会让传输变慢。 */
async function analyze(page, png, cols = 32, rows = 18) {
  return page.evaluate(async ({ b64, cols, rows }) => {
    const img = new Image();
    img.src = "data:image/png;base64," + b64;
    await img.decode();
    const W = 200, H = Math.max(1, Math.round(200 * img.naturalHeight / img.naturalWidth));
    const cv = document.createElement("canvas");
    cv.width = W; cv.height = H;
    const ctx = cv.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(img, 0, 0, W, H);
    const { data } = ctx.getImageData(0, 0, W, H);
    const at = (x, y) => (y * W + x) * 4;

    // 「背景/天空」＝画面最上面 4% 行的中位色。俯视倾角下画面顶端通常是天；
    // 没有天的时候是最远的地面——两种都符合「背景」的直觉，且都不含近处建筑。
    const band = Math.max(1, Math.round(H * 0.04));
    const ch = [[], [], []];
    for (let y = 0; y < band; y++) for (let x = 0; x < W; x++) {
      const o = at(x, y);
      ch[0].push(data[o]); ch[1].push(data[o + 1]); ch[2].push(data[o + 2]);
    }
    const med = (a) => { a.sort((p, q) => p - q); return a[a.length >> 1]; };
    const sky = ch.map(med);

    const colors = new Set();
    let nonSky = 0;
    const px = new Float32Array(W * H);
    const sum = new Array(cols * rows).fill(0), cnt = new Array(cols * rows).fill(0);
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const o = at(x, y);
      const r = data[o], g = data[o + 1], b = data[o + 2];
      // 5 bit/通道量化：抗住抗锯齿与贴图采样带来的 ±1 抖动，
      // 否则「不同颜色数」几乎等于像素数，这条断言就恒真了。
      colors.add(((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3));
      if (Math.max(Math.abs(r - sky[0]), Math.abs(g - sky[1]), Math.abs(b - sky[2])) > 24) nonSky++;
      const lum = 0.299 * r + 0.587 * g + 0.114 * b;
      px[y * W + x] = lum;
      const ci = Math.min(rows - 1, (y * rows / H) | 0) * cols + Math.min(cols - 1, (x * cols / W) | 0);
      sum[ci] += lum;
      cnt[ci]++;
    }
    const grid = sum.map((v, i) => (cnt[i] ? v / cnt[i] : 0));
    const gMean = grid.reduce((a, b) => a + b, 0) / grid.length;
    // 画面的明暗离散度。空白/纯色画布恒为 0；有内容就有起伏。
    const spread = Math.sqrt(grid.reduce((a, b) => a + (b - gMean) ** 2, 0) / grid.length);
    return {
      w: W, h: H,
      distinct: colors.size,
      nonSkyRatio: nonSky / (W * H),
      sky,
      spread,
      grid,
      // 逐像素亮度。格子均值（grid）在建筑差分上是钝的：每格 6×9 个像素做平均，
      // 一栋细长的楼被摊进地面里，实测「抽掉全部建筑」只有 11% 的格子越过 12，
      // 而逐像素是 6.6%——噪声底 0.12%，信噪比差 50 倍。
      px: Array.from(px),
    };
  }, { b64: png.toString("base64"), cols, rows });
}

/* 两张截图的差分。两种粒度都算，因为要拦的东西不同：
 *   grid  —— 每格均值亮度。适合判「整片画面挪了」（拖拽/缩放）。
 *   px    —— 逐像素亮度。适合判「细节层在不在」（抽掉建筑），
 *            细长目标在格子均值里会被周围地面稀释掉。
 * 尺寸对不上（画布在两次截图之间变了形）时返回全 0：那是「比不出来」，
 * 必须按「没动」处理——返回满值会让「相机响应了拖拽」在比不出来的情况下假绿。 */
function compare(a, b) {
  const none = { mean: 0, changedFrac: 0, pxMean: 0, pxChanged: 0 };
  if (!a || !b || a.grid.length !== b.grid.length) return none;
  let sum = 0, changed = 0;
  for (let i = 0; i < a.grid.length; i++) {
    const d = Math.abs(a.grid[i] - b.grid[i]);
    sum += d;
    if (d > 12) changed++;
  }
  let psum = 0, pchanged = 0;
  if (Array.isArray(a.px) && Array.isArray(b.px) && a.px.length === b.px.length) {
    for (let i = 0; i < a.px.length; i++) {
      const d = Math.abs(a.px[i] - b.px[i]);
      psum += d;
      if (d > 20) pchanged++;
    }
  }
  return {
    mean: sum / a.grid.length,
    changedFrac: changed / a.grid.length,
    pxMean: psum / (a.px.length || 1),
    pxChanged: pchanged / (a.px.length || 1),
  };
}

const fmt = (d) => `mean ${d.mean.toFixed(2)} / 变化格 ${(d.changedFrac * 100).toFixed(0)}%` +
  ` / 逐像素 ${d.pxMean.toFixed(2)} ${(d.pxChanged * 100).toFixed(2)}%`;
// 一次相机动作要改动多少才算「明显变了」。阈值偏松：这里要拦的是
// 「画面根本没动」，不是「动得够不够好看」。逐像素那一档才有分辨力——
// 实测同一静止画面隔 0.9 s 只差 0.12%，而一次滚轮缩放远高于此。
const MOVED = (d) => d.mean >= 4 && d.changedFrac >= 0.15;
const MOVED_PX = (d) => d.pxMean >= 1.0 && d.pxChanged >= 0.02;
// 「画面里有东西」的判据：颜色不单一，且明暗有起伏。空白/纯色画布两项都过不了
// （一个颜色、离散度 0）。刻意不用「非背景像素占比」——地面贴图本身就接近纸色，
// 抽掉建筑之后剩下大片地面，那个指标会把好画面判成空白（实测 20.9%）。
const SCENE = (a) => a.distinct >= 24 && a.spread >= 4;
const stats = (a) => `颜色 ${a.distinct}、离散度 ${a.spread.toFixed(1)}`;

async function fetchJson(page, url) {
  return page.evaluate(async (u) => {
    try {
      const r = await fetch(u, { cache: "no-store" });
      return r.ok ? await r.json() : null;
    } catch { return null; }
  }, url);
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const page = await ctx.newPage();
  await guard.route(page);
  const pageIgnore = [];            // 主页上故意制造的 404（3c）
  watch(page, "主页", pageIgnore);

  // ---------- 0) 索引与产物先到位 ----------
  // 缺了的话下面整段都是在测一个不存在的输入；与其让每条断言各红一次，
  // 不如第一行就说清楚缺什么、要跑哪条命令。
  await page.goto(BASE, { waitUntil: "networkidle" });
  const idx = await fetchJson(page, "assets/city3d/index.json");
  const adcodes = new Set(((idx && idx.adcodes) || []).map(String));
  report(!!idx && Array.isArray(idx.adcodes) && adcodes.has(AD),
    `assets/city3d/index.json 存在且含 ${AD}（当前 ${adcodes.size} 城）` +
    `——缺则先跑 tools/build_city3d.py --adcode ${AD}`);
  const meta = await fetchJson(page, `assets/city3d/${AD}.meta.json`);
  report(!!meta,
    `产物头部可读（assets/city3d/${AD}.meta.json）`);
  // schema 2 是这一版的要害：v1 把每栋楼烘成面汤，超 8 MB 后丢掉全城一半以上的楼
  // （郑州 6655/14740），而按 v2 布局去读 v1 的字节只会得到一摊乱码。头部说不是 2，
  // 下面几条断言量的东西就都不是它该有的样子了。
  report(Number(meta && meta.schema) === 2,
    `产物是 schema 2（当前 ${meta && meta.schema}）——v1 的面汤丢过半城，且与渲染方不兼容`);
  // 道路与轨道是 M3/M4 的交付物、也是 mini-tokyo-3d 的标志性观感。产物在不在要
  // 单独查：渲染方的降级是「安静地少画一层」，只看画面会把它当成画得淡。
  const nRoad = Number(meta && meta.roads && meta.roads.count) || 0;
  const nRoute = Number(meta && meta.transit && meta.transit.routes) || 0;
  report(!!(meta && meta.roads && meta.roads.file) && nRoad > 0,
    `道路产物在（${(meta && meta.roads && meta.roads.file) || "null"}，${nRoad} 条）`);
  report(!!(meta && meta.transit && meta.transit.file) && nRoute > 0,
    `轨道产物在（${(meta && meta.transit && meta.transit.file) || "null"}，${nRoute} 条线）`);
  // 贴图必须是**窗口范围**的图。整市那张是 ~137×81 km，铺在 12 km 窗口上等于把
  // 尺度放大 11 倍——画面上会看到几十公里外的山地（上一版就是这么错的）。
  // 判据用 texture_bbox 与 window.bbox 相等，比看路径可靠。
  const texBb = meta && meta.texture_bbox, winBb = meta && meta.window && meta.window.bbox;
  report(Array.isArray(texBb) && Array.isArray(winBb) && texBb.length === 4 &&
    texBb.every((v, i) => Math.abs(Number(v) - Number(winBb[i])) < 1e-9),
    `贴图是窗口范围的图：texture_bbox 与 window.bbox 相等 ` +
    `(${JSON.stringify(texBb)} vs ${JSON.stringify(winBb)})`);
  report(!!(meta && typeof meta.texture === "string" &&
    !/assets\/terrain\//.test(meta.texture)),
    `贴图不是整市的 assets/terrain/{ad}.webp（${meta && meta.texture}）`);

  // ---------- 1) 入口：有产物才有按钮，且此时仍是 SVG 视图 ----------
  await page.goto(BASE + "#/" + AD, { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  let s = await state3d(page);
  report(await page.locator("#btn-3d").count() === 1, "#btn-3d 存在");
  report(s.btnVisible === true, `有产物的城市：#btn-3d 可见（aria-pressed=${s.btnPressed}）`);
  report(s.btnPressed === "false", "未进入 3D 时 aria-pressed=false");
  report(/\bghost-btn\b/.test(s.btnClass) && s.btnText === "立体",
    `按钮标记符合约定（class="${s.btnClass}"，文案「${s.btnText}」）`);
  report(/line-through/.test(s.btnDeco || "") && s.btnOpacity < 0.9,
    `未进 3D 走「关」的样式（${s.btnDeco} / opacity ${s.btnOpacity}）`);
  report(s.regions > 0, `SVG 地图照常渲染（path.region ${s.regions} 块）`);
  report(s.canvasCount === 0 && s.is3d === false && s.svgVisible === true,
    `未进入 3D：#map 无 canvas、无 .is-3d、SVG 可见（canvas ${s.canvasCount}）`);

  // ---------- 2) 点按钮进 3D ----------
  report(await clickIfVisible(page.locator("#btn-3d")), "点击 #btn-3d 成功");
  await page.waitForSelector("#map canvas", { timeout: 25000 }).catch(() => {});
  // 署名条与条目浮窗都在 mount 返回之后才挂上：等它们到齐再开始量画面，
  // 否则下面量到的是「刚挂上、还没收尾」的一帧。
  await page.waitForSelector(".city3d-credit", { timeout: 12000 }).catch(() => {});
  await page.waitForTimeout(1500);        // three.js 首帧稳定
  s = await state3d(page);
  report(s.is3d === true, "#map 带上 .is-3d");
  report(s.canvasCount >= 1 && s.canvasVisible === true,
    `#map 内出现可见的 <canvas>（${s.canvasCount} 个）`);
  report(s.btnPressed === "true" && !/line-through/.test(s.btnDeco || ""),
    `进入 3D 后按钮转为「开」（aria-pressed=${s.btnPressed}，${s.btnDeco}）`);
  report(s.svgVisible === false, "SVG 地图不再可见（样式四项合判，非 attribute）");
  if (s.box) {
    const tolW = Math.max(2, s.box.cw * s.dpr * 0.02);
    const tolH = Math.max(2, s.box.ch * s.dpr * 0.02);
    report(Math.abs(s.box.bw - s.box.cw * s.dpr) <= tolW &&
           Math.abs(s.box.bh - s.box.ch * s.dpr) <= tolH,
      `画布后备缓冲 = 容器 CSS 尺寸 × dpr（${s.box.bw}×${s.box.bh} vs ` +
      `${Math.round(s.box.cw * s.dpr)}×${Math.round(s.box.ch * s.dpr)}，dpr ${s.dpr}）`);
  } else {
    report(false, "画布后备缓冲尺寸：无 canvas 可量");
  }

  // ---------- 4b) 3D 不替读者展开条目浮窗 ----------
  // 浮窗居中、720px 宽，正好压在画面中央；而且打开时会把 #map 置为 inert。
  // 3D 是要用鼠标转、用滚轮推的视图，一进来就压一层模态等于把刚要看的东西
  // 挡住、把指针全吃掉。所以进 3D 默认**不展开**（与平面图同一条规矩）。
  // 反过来也要能开：点「条目」FAB 必须打得开。
  // 浮窗有 0.3 s 的 opacity/transform 过渡（style.css .place-panel），固定 sleep
  // 容易正好停在淡入的中途——等的是「真的不透明了」，不是「过了一段时间」。
  const waitPanel = (want, ms = 4000) => page.waitForFunction((w) => {
    const el = document.getElementById("panel");
    if (!el) return false;
    const st = getComputedStyle(el);
    const shown = parseFloat(st.opacity) > 0.05 && st.visibility !== "hidden"
      && st.display !== "none";
    return w ? shown : !shown;
  }, want, { timeout: ms }).catch(() => {});

  const panelOpenNow = () => page.evaluate(() => {
    const el = document.getElementById("panel");
    if (!el) return false;
    const st = getComputedStyle(el);
    return parseFloat(st.opacity) > 0.05 && st.visibility !== "hidden" && st.display !== "none";
  });
  report((await panelOpenNow()) === false,
    "进 3D 不自动展开条目浮窗（浮窗会压住画面并把 #map 置为 inert）");
  // FAB 在激活后会把**自己**淡出（aria-expanded=true → opacity:0），
  // Playwright 的 click() 在点完要复核可见性，会卡在那次淡出上超时。
  // 这不是应用缺陷：直接派发一次可信的点击事件，再按浮窗样式判结果。
  await page.locator("#panel-fab").dispatchEvent("click");
  await waitPanel(true);
  report((await panelOpenNow()) === true,
    "3D 下点「条目」能把浮窗打开（按样式判，不按 .closed 类判）");
  // 15 s 不是随手放宽的：headless Chromium 在这里用 SwiftShader 软件渲染 WebGL，
  // 3D 视图只有约 3 帧/秒，主线程被逐帧 render 占满，Playwright 每次 CDP 往返
  // （可见/稳定检查、scrollIntoView、点击后收尾）都要几百毫秒。实测同一个
  // 关闭按钮：2D 视图点一次 20–30 ms，3D 视图 2.6–6.0 s——6 s 的默认值正好
  // 压在线上，约一半次数超时。用 page.mouse.click 或 dispatchEvent 都 6/6 成功，
  // 真人点击不受影响，所以这是测试环境的时延，不是按钮点不动。
  await clickIfVisible(page.locator("#btn-close-panel"), 15000);
  await waitPanel(false);
  const panelGone = (await panelOpenNow()) === false;
  report(panelGone === true,
    "浮窗关得掉（关掉后画面中央才量得到画布与拖拽）");

  // 「SVG 没了」在用户眼里还包括「被画布整片盖住」这种实现：在画布中部做一次
  // 命中测试，最上层必须落在 canvas 内（浮窗、提示、署名条都不在这一点上）。
  const hit = await page.evaluate(() => {
    const map = document.querySelector("#map");
    if (!map) return { tag: null, inCanvas: false };
    const r = map.getBoundingClientRect();
    const el = document.elementFromPoint(r.left + r.width * 0.35, r.top + r.height * 0.45);
    return { tag: el ? el.tagName.toLowerCase() : null, inCanvas: !!(el && el.closest("#map canvas")) };
  });
  report(hit.inCanvas === true, `地图中部最上层是 3D 画布（elementFromPoint → ${hit.tag}）`);

  // ---------- 3) 画布里有东西，不是一张空平面 ----------
  const canvasLoc = page.locator("#map canvas").first();
  const png0 = await snap(canvasLoc);
  let a0 = null;
  if (!png0) {
    report(false, "画布像素检查：截图失败（看不到画布就无法断言画了什么）");
  } else {
    a0 = await analyze(page, png0);
    report(a0.distinct >= 24,
      `不是空白/单色画布：不同颜色数 ${a0.distinct}（空白/纯色画布通常 < 5）`);
    report(a0.nonSkyRatio >= 0.30,
      `画面被前景占据：非背景像素占比 ${(a0.nonSkyRatio * 100).toFixed(1)}% ` +
      `（背景色 rgb(${a0.sky.join(",")})）`);
  }

  // ---------- 3b) 署名条：在、且真的写出估算栋数 ----------
  const est = meta && meta.buildings && meta.buildings.height_source
    ? Number(meta.buildings.height_source.estimated) : NaN;
  const cred = s.credit;
  report(!!cred && cred.visible === true, "3D 下有可见的署名条 .city3d-credit");
  const credText = (cred && cred.text) || "";
  report(/OpenStreetMap/.test(credText) && /ODbL/i.test(credText),
    `署名条写明 OSM / ODbL（${credText.slice(0, 48)}…）`);
  report(Number.isFinite(est) && credText.replace(/[,\s]/g, "").includes(String(est)),
    `署名条写明估算栋数 ${est}（估算不得当作实测，必须给数字）`);

  // ---------- 4) 相机听用户的：拖拽 + 滚轮 ----------
  const cvBox = await canvasLoc.boundingBox({ timeout: 6000 }).catch(() => null);
  if (cvBox && a0) {
    const cx = cvBox.x + cvBox.width * 0.45, cy = cvBox.y + cvBox.height * 0.5;
    // 静止基线：等同样的时长，画面不该自己变（自转/动画会让下面那条失真）
    await page.waitForTimeout(700);
    const aIdle = await analyze(page, (await snap(canvasLoc)) || png0);
    const idle = compare(a0, aIdle);
    // 拖拽（OrbitControls 要按住后连续移动，一步到位不算拖）
    await page.mouse.move(cx, cy);
    await page.mouse.down();
    for (let i = 1; i <= 12; i++) {
      await page.mouse.move(cx + (cvBox.width * 0.22) * i / 12, cy + (cvBox.height * 0.12) * i / 12);
    }
    await page.mouse.up();
    await page.waitForTimeout(700);
    const aDrag = await analyze(page, (await snap(canvasLoc)) || png0);
    const drag = compare(aIdle, aDrag);
    report(MOVED(drag) && drag.mean > idle.mean * 3,
      `拖拽真的转动了相机（${fmt(drag)}；静止基线 ${fmt(idle)}）`);
    // 滚轮缩放（先把指针放回画布上）
    await page.mouse.move(cx, cy);
    await page.mouse.wheel(0, -400);
    await page.waitForTimeout(700);
    const aZoom = await analyze(page, (await snap(canvasLoc)) || png0);
    const zoom = compare(aDrag, aZoom);
    report(MOVED_PX(zoom), `滚轮真的拉近了相机（${fmt(zoom)}）`);
  } else {
    report(false, "拖拽/滚轮：无画布可交互");
    report(false, "滚轮缩放：无画布可交互");
  }

  // ---------- 4b) 轨道动画真的在动 ----------
  // 这一条是补上的窟窿：在这之前整份检查里**没有一条断言要求画面自己会动**，
  // 于是 `buildRibbon` 读错字段（transit 的条数叫 routes，不叫 count）导致轨道层
  // 静默降级时，63 条断言照样全绿——画面看着只是「画得淡」。
  // 判据用**连续三个间隔的最小值**，不是某一次的差：提示条淡出、相机阻尼收尾
  // 这类一次性过渡只落在其中一格，会被最小值筛掉。实测有 transit 每格 0.13%、
  // 无 transit 每格 0.00%，两者之间没有中间态。
  {
    const frames = [];
    for (let i = 0; i < 4; i++) {
      frames.push(await analyze(page, (await snap(canvasLoc)) || png0));
      if (i < 3) await page.waitForTimeout(1000);
    }
    const steps = [0, 1, 2].map((i) => compare(frames[i], frames[i + 1]).pxChanged);
    const least = Math.min(...steps);
    report(least >= 0.0005,
      `轨道动画在走：连续 3 个 1 s 间隔都有像素变化（${steps.map((v) =>
        (v * 100).toFixed(2) + "%").join(" / ")}，最小 ${(least * 100).toFixed(2)}%）` +
      `——全为 0 说明 transit 层静默降级了`);
  }

  // ---------- 7) 3D 是同一地点，不是另一个导航面 ----------
  const crumb = await page.evaluate(() =>
    (document.getElementById("breadcrumb") || {}).innerText || "");
  const curCrumb = await page.evaluate(() => {
    const el = document.querySelector("#breadcrumb .cur");
    return el ? el.textContent.trim() : "";
  });
  report(/河南/.test(crumb) && curCrumb === "郑州市",
    `3D 下面包屑仍是同一地点（${crumb.replace(/\s+/g, " ").trim()}）`);
  const panelText = await page.evaluate(() =>
    (document.getElementById("panel-body") || {}).innerText || "");
  report(panelText.includes("郑州") && panelText.length > 100,
    `3D 下条目浮窗渲染的仍是郑州（${panelText.length} 字）`);
  if (!(await visible(page, "#panel"))) {
    // FAB 是**开关**（app.js：panelOpen() ? closePanel() : openPanel()），
    // 只在浮窗关着时才点它。上面 4b 已经开过一次又关掉，这里若不加判断，
    // 一次点击会把浮窗又关上——断言就成了「点了之后必须是开的」，
    // 那是把开关当成单向按钮用。
    // 另外 FAB 激活后自己淡出（aria-expanded=true → opacity:0），
    // Playwright 的 click() 复核可见性时会超时，所以派发事件。
    await page.locator("#panel-fab").dispatchEvent("click");
    await waitPanel(true);
  }
  report((await visible(page, "#panel")) === true,
    "3D 下条目浮窗看得见（点「条目」能展开；按样式判，不按 .closed 类判）");
  await clickIfVisible(page.locator("#btn-close-panel"));
  await page.waitForTimeout(400);

  // ---------- 8) 深链 + 浏览器后退/前进 ----------
  const hctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const hp = await hctx.newPage();
  await guard.route(hp);
  watch(hp, "历史页");
  await hp.goto(BASE + "#/" + AD, { waitUntil: "networkidle" });
  await hp.waitForTimeout(900);
  const h0 = await state3d(hp);
  report(h0.is3d === false && h0.canvasCount === 0 && h0.regions > 0,
    `#/{ad} 走的是 SVG 视图（region ${h0.regions} 块）`);
  await hp.evaluate((ad) => { location.hash = `#/${ad}/3d`; }, AD);
  await hp.waitForFunction(() => document.querySelector("#map")?.classList.contains("is-3d"),
    null, { timeout: 25000 }).catch(() => {});
  await hp.waitForTimeout(600);
  const h1 = await state3d(hp);
  report(h1.is3d === true && h1.canvasCount >= 1, "hash 进 #/{ad}/3d 后是 3D 视图");
  await hp.evaluate(() => history.back());
  await hp.waitForFunction(() => !document.querySelector("#map")?.classList.contains("is-3d"),
    null, { timeout: 25000 }).catch(() => {});
  await hp.waitForTimeout(400);
  const h2 = await state3d(hp);
  report(h2.is3d === false && h2.canvasCount === 0 && h2.svgVisible === true && h2.regions > 0,
    `后退回到 SVG 视图（hash ${h2.hash}，canvas ${h2.canvasCount}）`);
  await hp.evaluate(() => history.forward());
  await hp.waitForFunction(() => document.querySelector("#map")?.classList.contains("is-3d"),
    null, { timeout: 25000 }).catch(() => {});
  await hp.waitForTimeout(600);
  const h3 = await state3d(hp);
  report(h3.is3d === true && h3.canvasCount >= 1, `前进又回到 3D 视图（hash ${h3.hash}）`);
  await hctx.close();

  // 8b) 冷启动深链：直接把 #/{AD}/3d 敲进地址栏
  const dctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const dp = await dctx.newPage();
  await guard.route(dp);
  watch(dp, "深链页");
  await dp.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await dp.waitForSelector("#map canvas", { timeout: 25000 }).catch(() => {});
  await dp.waitForTimeout(1200);
  const d1 = await state3d(dp);
  report(d1.is3d === true && d1.canvasCount >= 1 && d1.btnPressed === "true" && !!d1.credit,
    `冷启动 #/{ad}/3d 直接进 3D（canvas ${d1.canvasCount}，aria-pressed=${d1.btnPressed}）`);
  await dctx.close();

  // 退出 3D：按钮再点一次。canvas 与署名条都要撤走，SVG 要回来——
  // 否则它们会压在平面图上，用户看到的是「退了但还是没有地图」。
  await clickIfVisible(page.locator("#btn-3d"));
  await page.waitForTimeout(900);
  s = await state3d(page);
  report(s.is3d === false && s.canvasCount === 0 && s.svgVisible === true &&
         s.btnPressed === "false" && s.regions > 0,
    `再点 #btn-3d 退出 3D：canvas 撤走、SVG 复现（region ${s.regions} 块）`);
  report(s.credit === null, "退出 3D 后署名条撤走（否则它压在 SVG 上）");

  // ---------- 3c) 差分：抽掉建筑，画面必须变 ----------
  // 同一页、同一深链、同一台默认相机（reload 后回到默认机位），
  // 只有 buildings.bin 被打成 404。画面若纹丝不动，说明像素本来就不是建筑画的。
  pageIgnore.push("assets/city3d/");        // 这一步之后主页会有一次预期的 404
  await page.route("**/assets/city3d/*.buildings.bin",
    (r) => r.fulfill({ status: 404, body: "" }));
  await page.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await page.waitForSelector("#map canvas", { timeout: 25000 }).catch(() => {});
  await page.waitForTimeout(1800);          // 缺件走 degraded 分支，不抛错
  const nbPng = await snap(page.locator("#map canvas").first());
  if (!png0 || !nbPng) {
    report(false, "差分（抽掉 buildings.bin）：截图失败，无法比较");
    report(false, "差分（抽掉 buildings.bin）：截图失败，无法比较内容");
  } else {
    const aNo = await analyze(page, nbPng);
    const diff = compare(a0, aNo);
    // 判据用逐像素、不用格子均值：每格 6×9 个像素做平均，细长的楼被摊进地面里，
    // 实测「抽掉全部 14740 栋」只让 11% 的格子越过 12（阈值要 15%），而画面其实
    // 从满城楼顶变成了空地。逐像素同一对图是 6.6%，同一静止画面隔 0.9 s 是 0.12%。
    report(MOVED_PX(diff),
      `抽掉 buildings.bin 后画面明显不同——像素确实来自建筑（${fmt(diff)}）`);
    report(SCENE(aNo),
      `抽掉 buildings.bin 后画面仍有内容，没退化到空白（${stats(aNo)}）`);
    // 少画一层必须在**同一行可见文字**里说出来。署名条这时仍写着
    // 「建筑 14740 栋，其中 14281 栋高度为估算」——若不说建筑层没画出来，
    // 读者对着空地和这行字只能得出「这城没楼」的错结论，那是署名条在误导。
    const nbCredit = await page.evaluate(() =>
      (document.querySelector(".city3d-credit") || {}).textContent || "");
    report(/未画出/.test(nbCredit) && /建筑/.test(nbCredit),
      `某一层没画成时署名条照实说明（「${nbCredit.slice(-46)}」）`);
  }

  // ---------- 5a) 反例：索引为空 —— 这城没有 3D ----------
  // 满足的是**有效但为空**的索引，不是 404：测「没有 3D」，不是「索引坏了」。
  // 用独立 context，免得浏览器缓存里的真索引把这次改写顶掉。
  const actx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const ap = await actx.newPage();
  await guard.route(ap);
  watch(ap, "空索引页");
  await ap.route("**/assets/city3d/index.json", (r) => r.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ adcodes: [] }),
  }));
  await ap.goto(BASE + "#/" + AD, { waitUntil: "networkidle" });
  await ap.waitForTimeout(1000);
  const a1 = await state3d(ap);
  report(a1.btnVisible === false,
    `索引说没有 3D：#btn-3d 隐藏（可见性 ${a1.btnVisible}）`);
  report(a1.regions > 0 && a1.canvasCount === 0 && a1.svgVisible === true,
    `索引说没有 3D：平面 SVG 图照常（region ${a1.regions} 块，canvas ${a1.canvasCount}）`);
  await ap.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await ap.waitForTimeout(1000);
  const a2 = await state3d(ap);
  report(a2.hash === "#/" + AD,
    `深链 /3d 但索引说没有 3D：地址栏纠正回 #/${AD}（实际 ${a2.hash}）`);
  report(a2.canvasCount === 0 && a2.is3d === false && a2.svgVisible === true && a2.regions > 0,
    `没有停在空画布上（canvas ${a2.canvasCount}，region ${a2.regions} 块）`);
  await actx.close();

  // ---------- 5b) 反例：索引说有、产物坏了 ----------
  // 与 5a 是两回事：5a 是「没有 3D」，这里是「3D 没能载入」，必须给一句说明。
  const bctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const bp = await bctx.newPage();
  await guard.route(bp);
  watch(bp, "坏产物页", [`assets/city3d/${AD}.meta.json`]);
  await bp.route(`**/assets/city3d/${AD}.meta.json`,
    (r) => r.fulfill({ status: 404, body: "" }));
  await bp.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await bp.waitForTimeout(1200);
  const b1 = await state3d(bp);
  report(b1.hash === "#/" + AD,
    `产物读不到：地址栏纠正回 #/${AD}（实际 ${b1.hash}）`);
  report(b1.canvasCount === 0 && b1.is3d === false && b1.svgVisible === true && b1.regions > 0,
    `产物读不到：退回平面 SVG 图（canvas ${b1.canvasCount}，region ${b1.regions} 块）`);
  const statusText = await bp.evaluate(() => {
    const el = document.getElementById("map-status");
    if (!el) return null;
    const st = getComputedStyle(el), r = el.getBoundingClientRect();
    const vis = st.display !== "none" && st.visibility !== "hidden" &&
                parseFloat(st.opacity) > 0.05 && r.width > 0 && r.height > 0;
    return { vis, text: el.textContent.trim() };
  });
  report(!!statusText && statusText.vis && /立体|3D/.test(statusText.text),
    `产物读不到：页面给出了可见的说明（「${(statusText && statusText.text) || "无"}」）`);
  report(b1.btnVisible === true && b1.btnPressed === "false",
    `产物读不到：索引仍说有好，按钮仍在、但必须显示为「关」` +
    `（visible ${b1.btnVisible}，aria-pressed ${b1.btnPressed}，${b1.btnDeco}）`);
  await bctx.close();

  // ---------- 5c) 反例：真实索引里没有的城市 ----------
  // 按钮的出现真的由索引驱动，不是恒显示。候选里挑一个确实不在索引里的：
  // 生成器将来多产几座城不该让这条变成假红。
  const negAd = CANDS.find((a) => !adcodes.has(a));
  if (negAd) {
    await page.goto(BASE + "#/" + negAd, { waitUntil: "networkidle" });
    await page.waitForTimeout(900);
    const n1 = await state3d(page);
    report(n1.btnVisible === false && n1.regions > 0 && n1.canvasCount === 0,
      `索引里没有的 ${negAd}：没有入口、地图照常画（region ${n1.regions} 块）`);
  } else {
    console.log(`  · 跳过 5c：候选 ${CANDS.join("/")} 全都进了索引，请换一批候选`);
  }

  // ---------- 5d) 反例：3D 引擎本身载不进来 ----------
  // 与 5b 同一条分支（mount 返回 !ok），但成因不同：老机器 / 关掉硬件加速 /
  // 模块被挡。把 three.js 的模块打成 404 就能走到这里，不必真去关 GPU。
  // 应用自己的注释写着「不留在一个空画布上，退回平面图并说明原因」——
  // 这一条断言的就是那句「说明」真的停在屏幕上。
  const ectx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
  const ep = await ectx.newPage();
  await guard.route(ep);
  watch(ep, "引擎失败页", ["assets/vendor/"]);
  await ep.route("**/assets/vendor/three.module.min.js",
    (r) => r.fulfill({ status: 404, body: "" }));
  await ep.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await ep.waitForTimeout(1800);
  const e1 = await state3d(ep);
  report(e1.canvasCount === 0 && e1.is3d === false && e1.hash === "#/" + AD && e1.regions > 0,
    `引擎载不进来：退回平面图并纠正地址栏（canvas ${e1.canvasCount}，hash ${e1.hash}）`);
  const eMsg = await ep.evaluate(() => {
    const el = document.getElementById("map-status");
    if (!el) return null;
    const st = getComputedStyle(el), r = el.getBoundingClientRect();
    const vis = st.display !== "none" && st.visibility !== "hidden" &&
                parseFloat(st.opacity) > 0.05 && r.width > 0 && r.height > 0;
    return { vis, text: el.textContent.trim() };
  });
  report(!!eMsg && eMsg.vis && /立体|3D|WebGL/.test(eMsg.text),
    `引擎载不进来：屏幕上留有可见说明（「${(eMsg && eMsg.text) || "无"}」）`);
  await ectx.close();

  // ---------- 6) 边界：420×900 ----------
  const tctx = await browser.newContext({ viewport: { width: 420, height: 900 } });
  const tall = await tctx.newPage();
  await guard.route(tall);
  watch(tall, "窄屏页");
  await tall.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await tall.waitForSelector("#map canvas", { timeout: 25000 }).catch(() => {});
  await tall.waitForTimeout(1500);
  const tb = await tall.evaluate(() => {
    const head = document.querySelector(".site-header").getBoundingClientRect();
    const foot = document.querySelector(".site-footer").getBoundingClientRect();
    const cv = document.querySelector("#map canvas");
    if (!cv) return null;
    const c = cv.getBoundingClientRect();
    return {
      above: Math.round(c.top - head.bottom),
      below: Math.round(foot.top - c.bottom),
      w: Math.round(c.width), h: Math.round(c.height),
      scrollW: document.documentElement.scrollWidth,
      winW: window.innerWidth,
    };
  });
  if (tb) {
    report(Math.abs(tb.above) <= 1 && Math.abs(tb.below) <= 1 && tb.h > 600,
      `竖屏 3D 画布吃满页头与页脚之间的高度（上 ${tb.above}px / 下 ${tb.below}px，` +
      `${tb.w}×${tb.h}）`);
    report(tb.scrollW <= tb.winW + 1,
      `窄屏无横向滚动（scrollWidth ${tb.scrollW} ≤ 视口 ${tb.winW} + 1）`);
  } else {
    report(false, "竖屏 3D：无画布可量");
    report(false, "窄屏无横向滚动：无画布可量");
  }
  await tctx.close();

  // ---------- 2c) 高 dpr 下后备缓冲要跟着翻倍 ----------
  // dpr=1 时「后备缓冲 = 容器 × dpr」是句废话（两边相等），
  // 只有真的把 dpr 拉到 2，才判得出渲染器有没有按 dpr 设 canvas.width——
  // 没设的话高分成屏幕上画面是糊的。
  const d2ctx = await browser.newContext({
    viewport: { width: 1000, height: 720 }, deviceScaleFactor: 2,
  });
  const dp2 = await d2ctx.newPage();
  await guard.route(dp2);
  watch(dp2, "dpr2 页");
  await dp2.goto(BASE + "#/" + AD + "/3d", { waitUntil: "networkidle" });
  await dp2.waitForSelector("#map canvas", { timeout: 25000 }).catch(() => {});
  await dp2.waitForTimeout(1500);
  const d2 = await state3d(dp2);
  report(!!d2.box && d2.dpr === 2 &&
         Math.abs(d2.box.bw - d2.box.cw * 2) <= Math.max(2, d2.box.cw * 0.04) &&
         Math.abs(d2.box.bh - d2.box.ch * 2) <= Math.max(2, d2.box.ch * 0.04),
    `dpr=2 时后备缓冲翻倍（${d2.box ? `${d2.box.bw}×${d2.box.bh} vs ` +
      `CSS ${Math.round(d2.box.cw)}×${Math.round(d2.box.ch)}，dpr ${d2.dpr}` : "无 canvas"}）`);
  await d2ctx.close();

  // ---------- 10) 地势不回归 ----------
  // 3D 动过 SVG 的显隐与容器尺寸；回到原来的省视图，地势层必须和
  // check_terrain.cjs 断言的一样：按钮在、省级精图 + 全国底图两层、开合有效。
  await page.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  const tbtn = page.locator("#btn-terrain");
  report(await tbtn.count() === 1 && (await tbtn.getAttribute("aria-pressed")) === "true",
    "进出 3D 之后 #btn-terrain 仍在且默认按下");
  const tImgs = await page.locator(".map-terrain .terrain-layer > image").evaluateAll(
    (els) => els.map((e) => ({ href: e.getAttribute("href"), cls: e.getAttribute("class") || "" })));
  const sharp = tImgs.filter((i) => !i.cls.includes("terrain-backdrop"));
  const back = tImgs.filter((i) => i.cls.includes("terrain-backdrop"));
  report(sharp.length === 1 && sharp[0].href === "assets/terrain/410000.webp" && back.length === 1 &&
         back[0].href === "assets/terrain/100000.webp",
    `地势层仍是两层（精图 ${sharp.map((i) => i.href).join(",") || "无"} + ` +
    `底图 ${back.map((i) => i.href).join(",") || "无"}）`);
  const terrainBox = await page.evaluate(() => {
    const im = document.querySelector(".map-terrain .terrain-layer > image:not(.terrain-backdrop)");
    if (!im) return null;
    const b = im.getBBox();
    return { w: b.width, h: b.height };
  });
  report(!!terrainBox && terrainBox.w > 10 && terrainBox.h > 10,
    `地势精图已定位且非零尺寸（${terrainBox ? `${Math.round(terrainBox.w)}×${Math.round(terrainBox.h)}` : "无"}）`);
  await clickIfVisible(tbtn);
  await page.waitForTimeout(400);
  report(await page.evaluate(() => document.querySelector(".map-terrain")?.style.display === "none"),
    "地势按钮仍能关掉地势层");
  await clickIfVisible(tbtn);
  await page.waitForTimeout(400);
  report(await page.evaluate(() => document.querySelector(".map-terrain")?.style.display !== "none"),
    "再点仍能恢复");

  // ---------- 9) 无脚本错误 ----------
  report(errors.length === 0,
    errors.length ? `有错误: ${errors.slice(0, 3).join("; ")}` : "无 pageerror / console.error");

  await browser.close();
  console.log(`\n结果: ${allOk ? "PASS" : "FAIL"}（${pass} 通过 / ${fail} 失败）`);
  process.exit(allOk ? 0 : 1);
})().catch((e) => {
  console.error("脚本异常:", e);
  process.exit(2);
});
