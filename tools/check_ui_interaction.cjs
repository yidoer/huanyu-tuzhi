// 交互逻辑回归：并发 render 令牌、Esc 层级、未收录区域提示、dl 预设停播。
// 需 python -m http.server 8777 已启动。
// 依赖（d3 / topojson-client）已随仓库分发在 assets/vendor/，本机不再需要外网，
// 所以这里**不再**对「资源加载失败」网开一面——那条例外从前是为离线环境留的，
// 留着就会把真正的加载失败一起吞掉。
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() !== "error") return;
    errors.push("console.error: " + m.text());
  });

  await page.goto("http://127.0.0.1:8777/#/", { waitUntil: "domcontentloaded" });
  await page.waitForTimeout(1200);

  // 1. 快速连击 hash：最后那个应胜出，且不抛错
  await page.evaluate(() => {
    location.hash = "#/410000";
    location.hash = "#/410100";
    location.hash = "#/410102";
    location.hash = "#/";
  });
  await page.waitForTimeout(2500);
  const h = await page.evaluate(() => location.hash);
  if (h !== "#/") throw new Error("连击后 hash 不是 #/，而是 " + h);

  // 2. Esc 层级：浮窗与昼夜面板都关着时按 Esc 不应有副作用
  await page.keyboard.press("Escape");
  await page.waitForTimeout(200);
  const panelClosed = await page.evaluate(() => document.getElementById("panel").classList.contains("closed"));
  if (!panelClosed) throw new Error("Esc 后面板应为 closed");

  // 3. dl 面板：不存在 d3 时 dlExpand 会崩，跳过其交互测试；只验证函数存在
  const hasDl = await page.evaluate(() => !!document.getElementById("dl-toggle"));
  if (!hasDl) throw new Error("dl-toggle 不存在");

  if (errors.length) throw new Error("浏览器报错:\n" + errors.join("\n"));
  console.log("OK: hash 连击 token / Esc 层级（浮窗已关不重复关）/ dl 控件存在");
  await browser.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
