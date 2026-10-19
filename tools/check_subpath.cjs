/* check_subpath.cjs — 子路径部署演练（GitHub Pages project site）
 *
 * 为什么单独做这一轮：站点要么部署在域名根上，要么部署在 https://<user>.github.io/<repo>/
 * 这样的子路径下。后者会让任何一处 `/geo/...` 式的根相对路径变成 404——而
 * 「本地一切正常、推上去地图全空」正是这种故障的样子。全站已确认没有根相对
 * 引用，但那是一句断言；本脚本把它变成一次真实运行。
 *
 * 做法：把 HTTP 服务的根设成**仓库的上一级目录**，于是站点自然出现在
 * http://127.0.0.1:8788/<仓库目录名>/ —— 与 Pages 上的形状一致。
 * 服务由本脚本自己起、自己收，不需要事先准备。
 *
 * 用法：node tools/check_subpath.cjs
 */
"use strict";

const { spawn } = require("child_process");
const path = require("path");
const { chromium } = require("playwright-core");

const ROOT = path.resolve(__dirname, "..");
const PARENT = path.dirname(ROOT);
const SLUG = path.basename(ROOT);          // 仓库目录名 = Pages 上的路径段
const PORT = Number(process.env.SUBPATH_PORT || 8788);
const BASE = `http://127.0.0.1:${PORT}`;
const SITE = `${BASE}/${SLUG}`;

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

/** 轮询到服务真的能应答为止。python 的 http.server 起来要一点时间，
 * 固定 sleep 在慢机器上会偶发失败。 */
async function waitServer(deadlineMs) {
  const until = Date.now() + deadlineMs;
  while (Date.now() < until) {
    try {
      const r = await fetch(`${SITE}/index.html`);
      if (r.ok) return true;
    } catch (_) { /* 还没起来 */ }
    await new Promise((r) => setTimeout(r, 150));
  }
  return false;
}

(async () => {
  const server = spawn("python", ["-m", "http.server", String(PORT), "--bind", "127.0.0.1"],
    { cwd: PARENT, stdio: "ignore" });

  let browser = null;
  const done = (code) => {
    try { server.kill(); } catch (_) {}
    return code;
  };

  try {
    assert(await waitServer(15000),
      `服务没起来：${SITE}/index.html 取不到。上一级目录 = ${PARENT}`);

    browser = await chromium.launch();
    const page = await browser.newPage();
    const errors = [], external = [], failed = [], badStatus = [];
    page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
    page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
    page.on("response", (r) => {
      if (r.status() >= 400) badStatus.push(`${r.status()} ${r.url()}`);
    });
    page.on("requestfailed", (r) => {
      // ERR_ABORTED 是**页面主动取消**（换了图、切了路由），不是「取不到」。
      // 本脚本会在地势底图还没下完时切去另一个地点，那一下的取消是正常的；
      // 真正的路径错误表现为 404 —— 由上面的 response 监听抓，不能混为一谈。
      const why = r.failure()?.errorText || "";
      if (/ERR_ABORTED/.test(why)) return;
      failed.push(`${r.url()} — ${why}`);
    });
    page.on("request", (r) => {
      const u = r.url();
      if (!u.startsWith(BASE) && !u.startsWith("data:") && !u.startsWith("blob:")) external.push(u);
    });

    await page.goto(`${SITE}/index.html`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1500);

    // 1. 世界图真的画出来了（根相对路径一旦存在，这里就是 0）
    const regions = await page.evaluate(() => document.querySelectorAll("#map path.region").length);
    assert(regions > 100, `子路径下世界图没画出来，板块数 = ${regions}`);

    // 2. 条目数据取得到（data/places/ 的相对路径）
    await page.evaluate(() => { location.hash = "#/410100"; });
    await page.waitForFunction(
      () => document.getElementById("panel-title")?.textContent.trim() === "郑州市",
      null, { timeout: 8000 }
    );

    // 3. 地势底图取得到（assets/terrain/，路径由 meta.file 拼出，最容易漏）
    await page.waitForTimeout(1500);
    const terrainHref = await page.evaluate(() => {
      const img = document.querySelector("#map image");
      return img ? (img.getAttribute("href") || img.getAttribute("xlink:href")) : null;
    });
    assert(terrainHref, "子路径下地势底图没有贴上来（#map 里没有 <image>）");
    const terrainStatus = await page.evaluate(async (href) => {
      const r = await fetch(href, { method: "HEAD" });
      return r.status;
    }, terrainHref);
    assert(terrainStatus === 200, `地势底图 ${terrainHref} 取回 ${terrainStatus}`);

    // 4. 检索索引取得到（data/search.json，约 5 MB）
    await page.click("#btn-search");
    await page.waitForSelector(".search-palette.is-open", { timeout: 5000 });
    await page.fill("#search-input", "少林");
    await page.waitForSelector(".search-row", { timeout: 20000 });
    const rows = await page.$$eval(".search-row", (els) => els.map((e) => e.textContent));
    assert(rows.some((t) => t.includes("少林")), "子路径下检索没有结果");

    // 5. 从检索跳进条目，地图高亮
    const idx = await page.$$eval(".search-row", (els) =>
      els.findIndex((e) => /少林/.test(e.textContent) && /郑州市/.test(e.textContent)));
    assert(idx >= 0, "搜索结果里没有落在郑州市下的少林条目");
    await page.locator(".search-row").nth(idx).click();
    await page.waitForFunction(() => location.hash === "#/410185", null, { timeout: 5000 });
    // 地址栏是**立刻**变的，地图不是：render() 还要取父级边界再画。不等这一步
    // 就量高亮，量到的是「上一张图」或空图，会被误判成路径写错。
    await page.waitForFunction(
      () => document.getElementById("panel-title")?.textContent.trim() === "登封市",
      null, { timeout: 8000 }
    );
    const active = await page.evaluate(() => document.querySelectorAll("#map path.region.active").length);
    assert(active === 1, `子路径下跳转后地图高亮板块数 = ${active}`);

    assert(external.length === 0, "出现站外请求：\n" + external.join("\n"));
    assert(badStatus.length === 0, "有 4xx/5xx 响应（子路径下多半是根相对路径写错了）：\n" + badStatus.join("\n"));
    assert(failed.length === 0, "有失败请求：\n" + failed.join("\n"));
    assert(errors.length === 0, "浏览器报错:\n" + errors.join("\n"));

    console.log(`OK: 以 /${SLUG}/ 为根部署时，世界图 / 条目 / 地势底图 / 检索 / 跳转高亮 全部正常，零失败请求`);
    await browser.close();
    process.exit(done(0));
  } catch (e) {
    console.error("FAIL:", e.message);
    if (browser) await browser.close().catch(() => {});
    process.exit(done(1));
  }
})();
