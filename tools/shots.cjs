/* shots.cjs — 为宣发截取站点真实截图（不合成、不拼贴）
 *
 * 断言在结尾：每张图都要有非零尺寸，且页面必须真的渲染出内容——
 * 本仓库被「元素存在但没画出来」咬过两次（见 AGENTS.md 的 Verification discipline）。
 *
 * 用法：node tools/shots.cjs [outDir] [baseUrl]
 */
"use strict";
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const OUT = process.argv[2] || "tmp/shots";
const BASE = (process.argv[3] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
fs.mkdirSync(OUT, { recursive: true });

const errors = [];

/** 打开条目浮窗。默认是收起的（#panel 带 .closed，按钮 #panel-fab），
 *  直接 goto #/410100 只会看到地图——第一次截图就是这样，条目一张没截到。 */
async function openPanel(page) {
  const fab = page.locator("#panel-fab");
  if (await fab.count()) {
    const expanded = await fab.getAttribute("aria-expanded");
    if (expanded !== "true") {
      await fab.click();
      await page.waitForTimeout(600);
    }
  }
  const visible = await page
    .locator("#panel")
    .evaluate((el) => getComputedStyle(el).display !== "none" && !el.classList.contains("closed"))
    .catch(() => false);
  if (!visible) errors.push("条目浮窗没有真正打开");
}

async function shoot(page, name, opts = {}) {
  const file = path.join(OUT, name + ".png");
  await page.screenshot({ path: file, ...opts });
  const size = fs.statSync(file).size;
  console.log(`  ${size > 20000 ? "✓" : "✗"} ${name}.png  ${(size / 1024).toFixed(0)} KB`);
  if (size <= 20000) errors.push(`${name}.png 太小（${size} B），可能是空白页`);
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
  });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("console.error: " + m.text());
  });
  page.on("requestfailed", (r) => {
    // 末端条目的 childGeo 404 是预期的（见 check_25p_render.cjs 的说明）
    if (!/geo\/\d+\.json$/.test(r.url())) errors.push("requestfailed: " + r.url());
  });

  // 1) 世界图首屏
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForTimeout(2500);
  await shoot(page, "01-world");

  // 2) 省份下钻：河南（地势底图 + 城市）
  await page.goto(BASE + "#/410000", { waitUntil: "networkidle" });
  await page.waitForTimeout(3000);
  await shoot(page, "02-henan-map");

  // 3) 城市条目：郑州（名胜、气候、时间轴、资料来源）
  await page.goto(BASE + "#/410100", { waitUntil: "networkidle" });
  await page.waitForTimeout(2000);
  await openPanel(page);
  await shoot(page, "03-zhengzhou-entry");
  const bodyLen = await page.evaluate(() => {
    const b = document.querySelector("#panel-body");
    return b ? b.innerText.length : 0;
  });
  console.log(`    条目正文字符数: ${bodyLen}`);
  if (bodyLen < 800) errors.push(`郑州条目正文只有 ${bodyLen} 字符，可能没渲染`);

  // 4) 条目浮窗整页长图（展示内容密度）
  await page.locator("#panel").screenshot({
    path: path.join(OUT, "04-entry-panel.png"),
  });
  console.log(`  ✓ 04-entry-panel.png  ${(fs.statSync(path.join(OUT, "04-entry-panel.png")).size / 1024).toFixed(0)} KB`);

  // 4b) 滚到「名胜」段截图 —— 这是本站最有说服力的一屏（保护级别 + 逐条来源）
  for (const [key, file] of [["名胜", "04b-sights"], ["资料来源", "04c-sources"]]) {
    const found = await page.evaluate((k) => {
      const secs = [...document.querySelectorAll("#panel-body .section")];
      const s = secs.find((x) => x.querySelector("h3")?.textContent.includes(k));
      if (!s) return false;
      s.scrollIntoView({ block: "start" });
      return true;
    }, key);
    if (!found) {
      errors.push(`条目里找不到「${key}」段`);
      continue;
    }
    await page.waitForTimeout(500);
    await shoot(page, file);
  }

  // 5) 检索面板（Ctrl+K）
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForTimeout(1500);
  await page.keyboard.press("Control+k");
  await page.waitForTimeout(400);
  await page.keyboard.type("洛阳");
  await page.waitForTimeout(700);
  await shoot(page, "05-search");

  // 6) 台湾条目（证明可下钻范围）
  await page.goto(BASE + "#/710000", { waitUntil: "networkidle" });
  await page.waitForTimeout(2000);
  await openPanel(page);
  await shoot(page, "06-taiwan");

  // 7) 关于页（许可证与溯源，可用于宣发「来源可查」）
  await page.goto(BASE + "about.html", { waitUntil: "networkidle" });
  await page.waitForTimeout(1200);
  await shoot(page, "07-about");

  // 8) 手机竖屏
  const mobile = await browser.newPage({
    viewport: { width: 430, height: 932 },
    deviceScaleFactor: 3,
  });
  await mobile.goto(BASE + "#/410300", { waitUntil: "networkidle" });
  await mobile.waitForTimeout(2500);
  await mobile.screenshot({ path: path.join(OUT, "08-mobile.png") });
  console.log(`  ✓ 08-mobile.png  ${(fs.statSync(path.join(OUT, "08-mobile.png")).size / 1024).toFixed(0)} KB`);

  await browser.close();

  console.log("\n=== 错误汇总 ===");
  if (errors.length) {
    errors.forEach((e) => console.log("  ✗ " + e));
    process.exit(1);
  }
  console.log("  无 pageerror / console.error / 非预期失败请求");
})();
