/* check_shanxi_render.cjs — 山西条目在真实浏览器里的渲染冒烟测试
 *
 * validate.py 只能证明 JSON 合法，证明不了页面真的把数据画了出来：路由断掉、
 * 字段名错位、或名录数据没接上，数据看着都对，页面却是空的。这里用真实浏览器
 * 打开有代表性的山西条目，断言**用户看得见的结果**而不是内部标志：
 *
 *   - 省级 140000：sights 含 云冈石窟/平遥古城/五台山，heritage 含 晋剧/
 *     琉璃烧制技艺/杨家将传说。
 *   - 市级 140200 大同市：sights 含 云冈石窟，stats 显示人口行，timeline 非空。
 *   - 县级 140728 平遥县：sights 含 平遥古城（世界文化遗产，来自 sights_extra）
 *     与名录文保（镇国寺/双林寺之一）。
 *   - 县级 140923 代县：sights 含 长城—雁门关 且不含重复的「雁门关」独立条目。
 *   - 全程无 pageerror / console.error / requestfailed。
 *
 * 用法：node tools/check_shanxi_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 *   退出码 0=通过，1=有断言失败。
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

  // 1) 省级 140000
  console.log("140000 山西省：");
  await open(page, "140000");
  const sxSights = await sightNames(page);
  for (const n of ["云冈石窟", "平遥古城", "五台山"]) {
    report(sxSights.some((s) => s.includes(n)), `sights 含「${n}」`);
  }
  const sxHerit = await sectionText(page, "非物质文化遗产");
  for (const n of ["晋剧", "琉璃烧制技艺", "杨家将传说"]) {
    report(sxHerit.includes(n), `heritage 含「${n}」`);
  }

  // 2) 市级 140200 大同市
  console.log("140200 大同市：");
  await open(page, "140200");
  const dtSights = await sightNames(page);
  report(dtSights.some((s) => s.includes("云冈石窟")), "sights 含「云冈石窟」");
  const body = await page.evaluate(() => document.body.innerText);
  report(body.includes("305.1") || body.includes("305 万"), "stats 人口可见");
  report(body.includes("北魏"), "history/timeline 北魏内容可见");

  // 3) 县级 140728 平遥县
  console.log("140728 平遥县：");
  await open(page, "140728");
  const pySights = await sightNames(page);
  report(pySights.some((s) => s.includes("平遥古城")), "sights 含「平遥古城」");
  report(pySights.some((s) => s.includes("镇国寺") || s.includes("双林寺")),
    "sights 含名录文保（镇国寺/双林寺）");

  // 4) 县级 140923 代县（雁门关去重断言）
  console.log("140923 代县：");
  await open(page, "140923");
  const dySights = await sightNames(page);
  report(dySights.some((s) => s.includes("雁门关")), "sights 含「雁门关」");
  const ym = dySights.filter((s) => s.includes("雁门关"));
  report(ym.length === 1, `雁门关只出现一次（实际 ${ym.length}）`);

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
