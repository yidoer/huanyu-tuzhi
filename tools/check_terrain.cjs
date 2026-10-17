/* check_terrain.cjs — 地势底图层的真实浏览器渲染测试
 *
 * 断言用户看得见的行为，而不是内部标志：
 *   1. #btn-terrain 存在且默认按下（aria-pressed=true）
 *   2. 进省级视图（河南 410000）：g.map-terrain 内出现两层 <image>——
 *      全国底图 terrain-backdrop（100000.png，铺满视口）+ 省级精图
 *      （410000.png，非 backdrop 类），都已定位到非零宽高
 *   3. 图片实际加载成功（naturalWidth > 0 的等价 SVG 判定：
 *      getBBox 宽高为正 + fetch 该 URL 返回 200）
 *   4. 点击 #btn-terrain 后 image 隐藏；再点恢复
 *   5. 世界图（#/world）：map-terrain 内无 image（球体/世界不垫地势）
 *   6. 深链末端（#/410102，中原区）：画父级省图时也垫 410000 的地势
 *   7. 全程无 pageerror / console.error
 *
 * 用法：node tools/check_terrain.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");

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
  // 注意:cutBackdropUnder 在 <defs> 里放了一张遮罩用 <image>,不可渲染,
  // 用直接子选择器排除之——只数真正显示的图。
  const img = page.locator(".map-terrain > image:not(.terrain-backdrop)");
  report(await img.count() === 1, "河南省级视图：有省级精图 <image>");
  const href = await img.first().getAttribute("href");
  report(href === "assets/terrain/410000.png", `省级精图 href 正确（${href}）`);
  const back = page.locator(".map-terrain > image.terrain-backdrop");
  report(await back.count() === 1 &&
    (await back.getAttribute("href")) === "assets/terrain/100000.png",
    "全国底图 backdrop 存在（100000.png）");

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

  // 6) 深链末端：父级省图垫地势（省级精图）
  await page.goto(BASE + "#/410102", { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  const deepHref = await page
    .locator(".map-terrain > image:not(.terrain-backdrop)")
    .first().getAttribute("href").catch(() => null);
  report(deepHref === "assets/terrain/410000.png", `深链末端垫父级地势（${deepHref}）`);

  // 7) 无脚本错误
  report(errors.length === 0, errors.length ? `有错误: ${errors.slice(0, 3).join("; ")}` : "无 pageerror / console.error");

  await browser.close();
  console.log(`\n结果: ${allOk ? "PASS" : "FAIL"}（${pass} 通过 / ${fail} 失败）`);
  process.exit(allOk ? 0 : 1);
})();
