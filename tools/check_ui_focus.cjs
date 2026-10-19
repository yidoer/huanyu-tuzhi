// UI 细节回归：浮窗焦点管理 + 窄屏触控尺寸 + 面包屑 mask。
// 需要先起 python -m http.server 8777（已检测在跑）。
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    // 依赖已随仓库分发在 assets/vendor/，不再有「离线导致资源失败」这个例外；
    // 任何资源加载失败都应当让这轮检查红掉。
    errors.push("console.error: " + m.text());
  });

  await page.goto("http://127.0.0.1:8777/#/410000", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1500);

  // 1. 打开浮窗 → 焦点应落在关闭按钮上
  await page.click("#panel-fab");
  await page.waitForTimeout(400);
  const focusedId = await page.evaluate(() => document.activeElement && document.activeElement.id);
  if (focusedId !== "panel") throw new Error("openPanel 后焦点不在 dialog 本身，而在 #" + focusedId);

  // 2. Esc 关闭 → 焦点应回到 FAB
  await page.keyboard.press("Escape");
  await page.waitForTimeout(600);   // panel 关闭 transition 是 300ms，留足余量
  const focusedAfterEsc = await page.evaluate(() => document.activeElement && document.activeElement.id);
  if (focusedAfterEsc !== "panel-fab") throw new Error("Esc 关闭后焦点不在 FAB，而在 #" + focusedAfterEsc);

  // 3. 面板应真的不可见（computed display/opacity，不看 class）
  const panelOpacity = await page.evaluate(() => getComputedStyle(document.getElementById("panel")).opacity);
  if (parseFloat(panelOpacity) > 0.01) throw new Error("关闭后 panel opacity = " + panelOpacity);

  // 4. 窄屏：触控目标尺寸
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  const closeSize = await page.evaluate(() => {
    const r = document.getElementById("btn-close-panel").getBoundingClientRect();
    return { w: r.width, h: r.height };
  });
  if (closeSize.w < 36 || closeSize.h < 36) throw new Error("窄屏 panel-close 尺寸不足: " + JSON.stringify(closeSize));

  // 5. 面包屑 mask-image 已应用
  const mask = await page.evaluate(() => getComputedStyle(document.querySelector(".breadcrumb")).maskImage);
  if (!mask || mask === "none") throw new Error("breadcrumb mask-image 未生效");

  if (errors.length) throw new Error("浏览器报错:\n" + errors.join("\n"));
  console.log("OK: focus 管理 / Esc 焦点归还 / 面板隐藏 / 触控尺寸 / 面包屑 mask 全部通过");
  await browser.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
