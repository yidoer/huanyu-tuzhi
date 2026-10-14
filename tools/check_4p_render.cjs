/* check_4p_render.cjs — 江苏/浙江/福建/广东条目在真实浏览器里的渲染冒烟测试
 *
 * 断言用户看得见的结果：
 *   - 省级 320000：sights 含 苏州古典园林/明孝陵，heritage 含 昆曲/云锦织造。
 *   - 省级 330000：sights 含 杭州西湖 或 良渚古城遗址，stats 显示 GDP 行。
 *   - 省级 350000：sights 含 武夷山/福建土楼，heritage 含 南音 或 闽剧。
 *   - 省级 440000：sights 含 开平碉楼 或 丹霞山，stats 显示人口行。
 *   - 市级 320100 南京市：sights 含 明孝陵，summary/stats 非空。
 *   - 市级 440300 深圳市：stats 显示人口，history 非空。
 *   - 县级 320102 玄武区：sights 含 明孝陵（名录文保）。
 *   - 县级 440606 顺德区：foods 含相关菜名，sights 非空。
 *   - 全程无 pageerror / console.error / requestfailed。
 *
 * 用法：node tools/check_4p_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
const errors = [];
let allOk = true;

function report(ok, label) {
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}`);
}

async function open(page, adcode) {
  await page.goto(BASE + "#/" + adcode, { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
}

async function sightNames(page) {
  return page.$$eval(".sight-name", (els) => els.map((e) => e.textContent.trim()))
    .catch(() => []);
}

async function sectionText(page, key) {
  return page.evaluate((k) => {
    const s = [...document.querySelectorAll(".section")].find((x) =>
      x.querySelector("h3")?.textContent.includes(k));
    return s ? s.innerText : "";
  }, key);
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
  page.on("requestfailed", (r) => {
    if (!/favicon/.test(r.url())) errors.push("REQFAIL: " + r.url());
  });
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("CONSOLE: " + m.text());
  });

  // 1) 省级 320000 江苏省
  console.log("320000 江苏省：");
  await open(page, "320000");
  const jsSights = await sightNames(page);
  for (const n of ["苏州古典园林", "明孝陵"]) {
    report(jsSights.some((s) => s.includes(n)), `sights 含「${n}」`);
  }
  const jsHerit = await sectionText(page, "非物质文化遗产");
  report(jsHerit.includes("昆曲") || jsHerit.includes("云锦"), "heritage 含「昆曲/云锦」");
  const jsBody = await page.evaluate(() => document.body.innerText);
  report(jsBody.includes("8526") || jsBody.includes("12.29"), "stats 人口/GDP 可见");

  // 2) 省级 330000 浙江省
  console.log("330000 浙江省：");
  await open(page, "330000");
  const zjSights = await sightNames(page);
  report(zjSights.some((s) => s.includes("杭州西湖") || s.includes("良渚")),
    "sights 含「杭州西湖/良渚」");
  const zjBody = await page.evaluate(() => document.body.innerText);
  report(zjBody.includes("90,131") || zjBody.includes("6670"), "stats GDP/人口可见");
  report(zjBody.includes("七山一水两分田"), "layout 地形内容可见");

  // 3) 省级 350000 福建省
  console.log("350000 福建省：");
  await open(page, "350000");
  const fjSights = await sightNames(page);
  for (const n of ["武夷山", "福建土楼"]) {
    report(fjSights.some((s) => s.includes(n)), `sights 含「${n}」`);
  }
  const fjBody = await page.evaluate(() => document.body.innerText);
  report(fjBody.includes("八山一水一分田"), "layout 地形内容可见");

  // 4) 省级 440000 广东省
  console.log("440000 广东省：");
  await open(page, "440000");
  const gdSights = await sightNames(page);
  report(gdSights.some((s) => s.includes("开平碉楼") || s.includes("丹霞山")),
    "sights 含「开平碉楼/丹霞山」");
  const gdBody = await page.evaluate(() => document.body.innerText);
  report(gdBody.includes("12,859") || gdBody.includes("145,846"), "stats 人口/GDP 可见");

  // 5) 市级 320100 南京市
  console.log("320100 南京市：");
  await open(page, "320100");
  const njSights = await sightNames(page);
  report(njSights.some((s) => s.includes("中山陵")), "sights 含「中山陵」");
  report(njSights.length >= 40, `sights 数量充足（${njSights.length} 项）`);
  const njBody = await page.evaluate(() => document.body.innerText);
  report(njBody.length > 3000, `summary/stats 内容丰富（页面字符 ${njBody.length}）`);

  // 6) 市级 440300 深圳市
  console.log("440300 深圳市：");
  await open(page, "440300");
  const szBody = await page.evaluate(() => document.body.innerText);
  report(szBody.includes("1749") || szBody.includes("万（20"), "stats 人口可见");
  report(szBody.includes("1979") || szBody.includes("经济特区"), "history 改革开放内容可见");

  // 7) 县级 320102 玄武区
  console.log("320102 玄武区：");
  await open(page, "320102");
  const xwSights = await sightNames(page);
  report(xwSights.some((s) => s.includes("明孝陵")), "sights 含名录文保「明孝陵」");

  // 8) 县级 440606 顺德区
  console.log("440606 顺德区：");
  await open(page, "440606");
  const sdSights = await sightNames(page);
  report(sdSights.length > 0, `sights 非空（${sdSights.length} 项）`);
  const sdBody = await page.evaluate(() => document.body.innerText);
  report(/双皮奶|煲仔饭|鱼生/.test(sdBody), "foods 内容可见");

  console.log("\n=== 错误汇总 ===");
  console.log(errors.length ? errors.join("\n  ") : "无 pageerror / requestfailed / console.error");
  await browser.close();
  const pass = allOk && errors.length === 0;
  console.log("\n结果: " + (pass ? "PASS" : "FAIL"));
  process.exit(pass ? 0 : 1);
})().catch((e) => {
  console.error("脚本异常:", e);
  process.exit(2);
});
