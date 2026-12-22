/* check_terrain.cjs — 地势底图层的真实浏览器渲染测试
 *
 * 断言用户看得见的行为，而不是内部标志：
 *   1. #btn-terrain 存在且默认按下（aria-pressed=true）
 *   2. 进省级视图（河南 410000）：g.map-terrain 内出现两层 <image>——
 *      全国底图 terrain-backdrop（100000.webp，铺满视口）+ 省级精图
 *      （410000.webp，非 backdrop 类），都已定位到非零宽高；两层同在一个
 *      g.terrain-layer 里（浓度加在组上，见 8 的暗线说明）；
 *      另断言底图四边都不小于视口（最初的问题：左右各露约 20% 米色底）
 *   3. 图片实际加载成功（naturalWidth > 0 的等价 SVG 判定：
 *      getBBox 宽高为正 + fetch 该 URL 返回 200）
 *   4. 点击 #btn-terrain 后 image 隐藏；再点恢复
 *   5. 世界图（#/world）：map-terrain 内无 image（球体/世界不垫地势）
 *   6. 深链末端（#/410102，中原区）画的是父级市图：410100.webp 作为精图
 *      叠在底图之上，浓度与省级视图相同（都有自己的图）；把 410100 的
 *      meta 请求改写成 404 后，应退回省图并压低一档浓度——这是「市图缺失」
 *      时的真实回退路径
 *   7. 窄屏（420×900）下地图容器吃满页头与页脚之间的全部高度，不留白
 *   8. 海岸线不是虚线：香港（810000）与澳门（820000）成品图里，孤立的
 *      海色像素（四邻全是陆地）占比 < 0.05%。曾经的 bug 是近岸 ±1 m
 *      噪声被当成海，整条海岸碎成白色断续线；用块均值降采样 + 泛洪判海
 *      后降到 ~0%。澳门另有一层：z15 的 DSM 街道高程是 0 且通海，
 *      泛洪曾把整片填海街区判成海（白色网状碎块），掩膜改在粗尺度判。
 *   9. 台湾可下钻：#/710000 画出 22 个县市板块（geo/710000.json 由
 *      build_taiwan.py 从内政部边界生成），深链 #/710017 能高亮台北市
 *  10. 全程无 pageerror / console.error
 *
 * 用法：node tools/check_terrain.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");
// 站外请求闸门：任何第三方请求一律 abort，由本脚本的失败请求断言兜住。
const guard = require("./check_external.cjs");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
const errors = [];
let pass = 0, fail = 0, allOk = true;

function report(ok, label) {
  ok ? pass++ : fail++;
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}`);
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await guard.route(page);
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });

  // 1) 按钮
  await page.goto(BASE, { waitUntil: "networkidle" });
  const btn = page.locator("#btn-terrain");
  report(await btn.count() === 1, "#btn-terrain 存在");
  report(await btn.getAttribute("aria-pressed") === "true", "默认开启（aria-pressed=true）");

  // 2) 省级视图出现 image
  await page.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const img = page.locator(".map-terrain .terrain-layer > image:not(.terrain-backdrop)");
  report(await img.count() === 1, "河南省级视图：有省级精图 <image>");
  const href = await img.first().getAttribute("href");
  report(href === "assets/terrain/410000.webp", `省级精图 href 正确（${href}）`);
  const back = page.locator(".map-terrain .terrain-layer > image.terrain-backdrop");
  report(await back.count() === 1 &&
    (await back.getAttribute("href")) === "assets/terrain/100000.webp",
    "全国底图 backdrop 存在（100000.webp）");

  // 2b) 全国底图必须盖满视口（用户最初的问题：左右露米色底）
  const cover = await page.evaluate(() => {
    const svg = document.querySelector(".map-container svg");
    const [vx, vy, vw, vh] = svg.getAttribute("viewBox").split(",").map(Number);
    const b = document.querySelector(".map-terrain image.terrain-backdrop").getBBox();
    return { l: b.x - vx, r: (vx + vw) - (b.x + b.width),
             t: b.y - vy, bo: (vy + vh) - (b.y + b.height) };
  });
  report(cover.l <= 0 && cover.r <= 0 && cover.t <= 0 && cover.bo <= 0,
    `全国底图盖满视口（四边余量 ${Math.round(cover.l)}/${Math.round(cover.r)}/${Math.round(cover.t)}/${Math.round(cover.bo)}）`);

  // 3) 定位与尺寸：非零宽高 + WebP 可访问
  const bbox = await img.first().evaluate((el) => {
    try { const b = el.getBBox(); return { w: b.width, h: b.height }; }
    catch { return { w: 0, h: 0 }; }
  });
  report(bbox.w > 10 && bbox.h > 10, `省级精图已定位且非零尺寸（${Math.round(bbox.w)}×${Math.round(bbox.h)}）`);
  const webpOk = await page.evaluate(async () => {
    const r = await fetch("assets/terrain/410000.webp");
    return r.ok && (await r.blob()).size > 10000;
  });
  report(webpOk, "terrain WebP 可访问且非空");

  // 4) 开关切换
  await btn.click();
  await page.waitForTimeout(200);
  let hidden = await page.evaluate(() => {
    const g = document.querySelector(".map-terrain");
    return g && g.style.display === "none";
  });
  report(hidden === true, "点击后地势层隐藏");
  await btn.click();
  await page.waitForTimeout(200);
  hidden = await page.evaluate(() => {
    const g = document.querySelector(".map-terrain");
    return g && g.style.display === "none";
  });
  report(hidden === false, "再点后恢复显示");

  // 5) 世界图不垫
  await page.goto(BASE + "#/world", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const worldImgs = await page.locator(".map-terrain image").count();
  report(worldImgs === 0, "世界图无地势垫图");

  // 6) 深链末端：区县视图画的是父级市图，市图作为「自己的精图」全浓度叠加
  await page.goto(BASE + "#/410102", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const deepImgs = await page.locator(".map-terrain .terrain-layer > image").evaluateAll(
    (els) => els.map((e) => ({ href: e.getAttribute("href"), cls: e.getAttribute("class") || "" })));
  const deepSharp = deepImgs.filter((i) => !i.cls.includes("terrain-backdrop"));
  report(deepSharp.length === 1 && deepSharp[0].href === "assets/terrain/410100.webp",
    `区县视图叠加父级市图（${deepSharp.map((i) => i.href).join(", ") || "无"}）`);
  const deepBack = deepImgs.filter((i) => i.cls.includes("terrain-backdrop")).length;
  report(deepBack === 1, `区县视图仍垫全国底图（${deepBack} 张）`);

  const cityOpacity = await page.locator(".map-terrain .terrain-layer")
    .first().evaluate((el) => parseFloat(getComputedStyle(el).opacity));

  // 6b) 市图缺失时的回退：把 410100 的 meta 打成 404，应退回省图并压低浓度
  const missPage = await browser.newPage({ viewport: { width: 1400, height: 900 } });
  await guard.route(missPage);
  await missPage.route("**/assets/terrain/410100.meta.json",
    (r) => r.fulfill({ status: 404, body: "" }));
  // 这个页故意制造一次 404（见 6b），浏览器会把网络失败写进 console；
  // 只收集脚本错误，网络 404 属于预期。
  missPage.on("pageerror", (e) => errors.push("fallback pageerror: " + e.message));
  await missPage.goto(BASE + "#/410102", { waitUntil: "networkidle" });
  await missPage.waitForTimeout(800);
  const fbImgs = await missPage.locator(".map-terrain .terrain-layer > image").evaluateAll(
    (els) => els.map((e) => e.getAttribute("href")));
  report(fbImgs.length === 2 && fbImgs.includes("assets/terrain/410000.webp"),
    `市图缺失时退回省图（${fbImgs.join(", ")}）`);
  const fallbackOpacity = await missPage.locator(".map-terrain .terrain-layer")
    .first().evaluate((el) => parseFloat(getComputedStyle(el).opacity));
  const missCls = await missPage.evaluate(() =>
    document.querySelector(".map-container")?.classList.contains("has-sharp-terrain"));
  report(missCls === false && fallbackOpacity > 0 && fallbackOpacity < cityOpacity,
    `回退视图浓度更低（${fallbackOpacity.toFixed(3)} < ${cityOpacity.toFixed(3)}）`);
  await missPage.close();

  // 对比参照：省级视图的浓度
  await page.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const provOpacity = await page.locator(".map-terrain .terrain-layer")
    .first().evaluate((el) => parseFloat(getComputedStyle(el).opacity));
  report(Math.abs(cityOpacity - provOpacity) < 0.01,
    `有本级图的视图浓度一致（市/区县 ${cityOpacity.toFixed(3)} vs 省 ${provOpacity.toFixed(3)}）`);

  // 7) 窄屏不留白：竖屏下地图容器必须吃满页头与页脚之间的高度
  //    （曾经的 bug：容器按 --map-aspect 收拢，下方露出大半屏白）
  const tall = await browser.newPage({ viewport: { width: 420, height: 900 } });
  await guard.route(tall);
  tall.on("pageerror", (e) => errors.push("tall pageerror: " + e.message));
  tall.on("console", (m) => { if (m.type() === "error") errors.push("tall console: " + m.text()); });
  await tall.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await tall.waitForTimeout(900);
  const gaps = await tall.evaluate(() => {
    const head = document.querySelector(".site-header").getBoundingClientRect();
    const map = document.querySelector(".map-container").getBoundingClientRect();
    const foot = document.querySelector(".site-footer").getBoundingClientRect();
    return {
      above: Math.round(map.top - head.bottom),
      below: Math.round(foot.top - map.bottom),
      mapH: Math.round(map.height),
    };
  });
  report(Math.abs(gaps.above) <= 1 && Math.abs(gaps.below) <= 1 && gaps.mapH > 600,
    `竖屏地图吃满剩余高度（上 ${gaps.above}px / 下 ${gaps.below}px，高 ${gaps.mapH}px）`);
  await tall.close();

  // 8) 海岸线不是虚线：香港/澳门图里的孤立海色像素必须近乎为零
  //    WebP 是有损编码，海色会偏 ±1–2，判等要留容差；alpha 无损，
  //    因此仍可把「近海色且不透明」当作海。
  const coast = await page.evaluate(async () => {
    const SEA = [221, 231, 243];
    const out = [];
    for (const ad of ["810000", "820000"]) {
      const img = new Image();
      img.src = `assets/terrain/${ad}.webp`;
      await img.decode();
      const c = document.createElement("canvas");
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      const ctx = c.getContext("2d");
      ctx.drawImage(img, 0, 0);
      const { data, width, height } = ctx.getImageData(0, 0, c.width, c.height);
      // WebP q88 有损：海色会偏 ±3–6，判等留 8 的容差；alpha 无损，
      // 因此仍可把「近海色且不透明」当作海。陆地是赭褐/灰绿，离海色很远，
      // 容差放到 8 不会把海岸带误判成海。
      const isSea = (x, y) => {
        const o = (y * width + x) * 4;
        return data[o + 3] > 250
          && Math.abs(data[o] - SEA[0]) <= 8
          && Math.abs(data[o + 1] - SEA[1]) <= 8
          && Math.abs(data[o + 2] - SEA[2]) <= 8;
      };
      let sea = 0, isolated = 0;
      for (let y = 1; y < height - 1; y++) {
        for (let x = 1; x < width - 1; x++) {
          if (!isSea(x, y)) continue;
          sea++;
          if (!isSea(x - 1, y) && !isSea(x + 1, y) && !isSea(x, y - 1) && !isSea(x, y + 1)) isolated++;
        }
      }
      out.push({ ad, sea, isolated, ratio: sea ? isolated / sea : 1 });
    }
    return out;
  });
  for (const c of coast) {
    report(c.sea > 100000 && c.ratio < 0.0005,
      `${c.ad} 海岸线连续（孤立海像素 ${c.isolated}/${c.sea} = ${(c.ratio * 100).toFixed(4)}%）`);
  }

  // 9) 台湾可下钻：22 个县市板块 + 深链高亮
  await page.goto(BASE + "#/710000", { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const tw = await page.evaluate(() => ({
    regions: document.querySelectorAll("path.region").length,
    labels: [...document.querySelectorAll("text.map-label")].map((t) => t.textContent),
    crumb: document.getElementById("breadcrumb")?.textContent?.trim() || "",
  }));
  report(tw.regions === 22, `台湾视图画出 22 个县市板块（${tw.regions}）`);
  report(tw.labels.includes("台北市") && tw.labels.includes("高雄市") && tw.labels.includes("澎湖县"),
    `台湾县市标注齐全（${tw.labels.slice(0, 6).join("、")}…）`);
  await page.goto(BASE + "#/710017", { waitUntil: "networkidle" });
  await page.waitForTimeout(900);
  const twDeep = await page.evaluate(() => ({
    regions: document.querySelectorAll("path.region").length,
    active: document.querySelectorAll("path.region.active").length,
    crumb: document.getElementById("breadcrumb")?.textContent?.trim() || "",
  }));
  report(twDeep.regions === 22 && twDeep.active === 1 && twDeep.crumb.includes("台北市"),
    `深链台北市：父级 22 板块、1 块高亮、面包屑（${twDeep.crumb}）`);

  // 10) 无脚本错误
  report(errors.length === 0, errors.length ? `有错误: ${errors.slice(0, 3).join("; ")}` : "无 pageerror / console.error");

  await browser.close();
  console.log(`\n结果: ${allOk ? "PASS" : "FAIL"}（${pass} 通过 / ${fail} 失败）`);
  process.exit(allOk ? 0 : 1);
})();
