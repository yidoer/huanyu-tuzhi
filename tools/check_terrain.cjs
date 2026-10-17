/* check_terrain.cjs — 地势底图层的真实浏览器渲染测试
 *
 * 断言用户看得见的行为，而不是内部标志：
 *   1. #btn-terrain 存在且默认按下（aria-pressed=true）
 *   2. 进省级视图（河南 410000）：g.map-terrain 内出现两层 <image>——
 *      全国底图 terrain-backdrop（100000.png，铺满视口）+ 省级精图
 *      （410000.png，非 backdrop 类），都已定位到非零宽高；两层同在一个
 *      g.terrain-layer 里（浓度加在组上，见 8 的暗线说明）；
 *      另断言底图四边都不小于视口（最初的问题：左右各露约 20% 米色底）
 *   3. 图片实际加载成功（naturalWidth > 0 的等价 SVG 判定：
 *      getBBox 宽高为正 + fetch 该 URL 返回 200）
 *   4. 点击 #btn-terrain 后 image 隐藏；再点恢复
 *   5. 世界图（#/world）：map-terrain 内无 image（球体/世界不垫地势）
 *   6. 深链末端（#/410102，中原区）画的是父级市图：市/县级只垫全国底图，
 *      不叠省级精图（z9 在市域尺度放大近 5 倍，成絮状马赛克），
 *      且底图浓度比省级视图更低
 *   7. 窄屏（420×900）下地图容器吃满页头与页脚之间的全部高度，不留白
 *   8. 海岸线不是虚线：香港（810000）与澳门（820000）成品图里，孤立的
 *      海色像素（四邻全是陆地）占比 < 0.05%。曾经的 bug 是近岸 ±1 m
 *      噪声被当成海，整条海岸碎成白色断续线；用块均值降采样 + 泛洪判海
 *      后降到 ~0%。澳门另有一层：z15 的 DSM 街道高程是 0 且通海，
 *      泛洪曾把整片填海街区判成海（白色网状碎块），掩膜改在粗尺度判。
 *   9. 全程无 pageerror / console.error
 *
 * 用法：node tools/check_terrain.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");
// 本机 jsDelivr 偶发不可达时用 tools/_cdn 的副本顶上；缺文件时退回真实 CDN。
const cdn = require("./route_cdn.cjs");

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
  await cdn.route(page);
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
  report(href === "assets/terrain/410000.png", `省级精图 href 正确（${href}）`);
  const back = page.locator(".map-terrain .terrain-layer > image.terrain-backdrop");
  report(await back.count() === 1 &&
    (await back.getAttribute("href")) === "assets/terrain/100000.png",
    "全国底图 backdrop 存在（100000.png）");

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

  // 3) 定位与尺寸：非零宽高 + PNG 可访问
  const bbox = await img.first().evaluate((el) => {
    try { const b = el.getBBox(); return { w: b.width, h: b.height }; }
    catch { return { w: 0, h: 0 }; }
  });
  report(bbox.w > 10 && bbox.h > 10, `省级精图已定位且非零尺寸（${Math.round(bbox.w)}×${Math.round(bbox.h)}）`);
  const pngOk = await page.evaluate(async () => {
    const r = await fetch("assets/terrain/410000.png");
    return r.ok && (await r.blob()).size > 10000;
  });
  report(pngOk, "terrain PNG 可访问且非空");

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

  // 6) 深链末端：市/县级视图只垫全国底图，不叠省级精图
  await page.goto(BASE + "#/410102", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const deepSharp = await page.locator(".map-terrain .terrain-layer > image:not(.terrain-backdrop)").count();
  report(deepSharp === 0, `市/县级视图不叠省级精图（${deepSharp} 张）`);
  const deepBack = await page.locator(".map-terrain .terrain-layer > image.terrain-backdrop").count();
  report(deepBack === 1, `市/县级视图仍垫全国底图（${deepBack} 张）`);

  // 底图浓度：市级应低于省级（CSS 里 --terrain-strength 再乘 .42）
  const cityOpacity = await page.locator(".map-terrain .terrain-layer")
    .first().evaluate((el) => parseFloat(getComputedStyle(el).opacity));
  await page.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const provOpacity = await page.locator(".map-terrain .terrain-layer")
    .first().evaluate((el) => parseFloat(getComputedStyle(el).opacity));
  report(cityOpacity > 0 && cityOpacity < provOpacity,
    `市级底图比省级更淡（${cityOpacity.toFixed(3)} < ${provOpacity.toFixed(3)}）`);

  // 7) 窄屏不留白：竖屏下地图容器必须吃满页头与页脚之间的高度
  //    （曾经的 bug：容器按 --map-aspect 收拢，下方露出大半屏白）
  const tall = await browser.newPage({ viewport: { width: 420, height: 900 } });
  await cdn.route(tall);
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
  //    （缺陷版香港实测 395 个孤立像素 / 43 万海像素 ≈ 0.09%，画面上是
  //    一条白色断续线；修复后为 1 个。澳门 z15 曾经整片填海街区被泛洪
  //    判成海，画面上是白色网状碎块）
  const coast = await page.evaluate(async () => {
    const SEA = [221, 231, 243];
    const out = [];
    for (const ad of ["810000", "820000"]) {
      const img = new Image();
      img.src = `assets/terrain/${ad}.png`;
      await img.decode();
      const c = document.createElement("canvas");
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      const ctx = c.getContext("2d");
      ctx.drawImage(img, 0, 0);
      const { data, width, height } = ctx.getImageData(0, 0, c.width, c.height);
      const isSea = (x, y) => {
        const o = (y * width + x) * 4;
        return data[o] === SEA[0] && data[o + 1] === SEA[1] && data[o + 2] === SEA[2];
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

  // 9) 无脚本错误
  report(errors.length === 0, errors.length ? `有错误: ${errors.slice(0, 3).join("; ")}` : "无 pageerror / console.error");

  await browser.close();
  console.log(`\n结果: ${allOk ? "PASS" : "FAIL"}（${pass} 通过 / ${fail} 失败）`);
  process.exit(allOk ? 0 : 1);
})();
