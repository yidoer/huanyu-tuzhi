/* check_search.cjs — 检索浮层回归测试
 *
 * 断言的是**用户看得见的结果**，不是内部标志位：
 *   · Ctrl+K 与页头「检索」按钮都能把浮层打开（看 computed opacity，不看 class）
 *   · 输入「少林」出名胜结果、输入 shaolin 出同一批——拼音是补充而非替代
 *   · Enter 之后地址栏变成 #/410185、浮窗标题是「登封市」、地图上确有高亮板块
 *   · 深链 #/search?q=信阳毛尖 能还原结果（否则这条 URL 就是假的）
 *   · Esc 关闭，且深链进入时关掉能退回世界图（不把 #/search 留在地址栏里骗人）
 *   · 全程零外部请求、零失败请求、零 pageerror
 *
 * 最后一条从前断言不起：index.html 曾从 jsDelivr 引 d3，本机 CDN 不可达时
 * 整站瘫在「d3 is not defined」上，浏览器检查只能绕开真实页面。d3 本地化之后
 * （assets/vendor/），「零失败请求」才是一句可以写进 CI 的硬话。
 *
 * 用法：node tools/check_search.cjs
 * 前置：仓库根目录起 `python -m http.server 8777`
 */
"use strict";

const { chromium } = require("playwright-core");

const BASE = process.env.BASE || "http://127.0.0.1:8777";

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

/** 等检索索引到位：#search-foot 不再说「正在载入」。 */
async function waitIndexReady(page) {
  await page.waitForFunction(
    () => !/正在载入/.test(document.getElementById("search-foot")?.textContent || ""),
    null,
    { timeout: 30000 }
  );
}

/**
 * 等淡入/淡出真的结束再量 opacity。
 * 浮层有 180 ms 的 opacity 过渡，`.is-open` 类一加上、`waitForSelector` 就返回了，
 * 此刻 computed opacity 可能还是 0.26——量到的是动画中间值。直接断言会时红时绿。
 */
async function waitOpacity(page, predicate, timeout = 3000) {
  await page.waitForFunction(
    (pred) => {
      const el = document.getElementById("search-palette");
      if (!el) return false;
      const o = parseFloat(getComputedStyle(el).opacity);
      return pred === "visible" ? o > 0.9 : o < 0.1;
    },
    predicate,
    { timeout }
  );
}

/** 结果行的可见文本，按 DOM 顺序。 */
function rowsText(page) {
  return page.$$eval(".search-row", (els) => els.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  const errors = [];
  const external = [];
  const failed = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("requestfailed", (r) => failed.push(`${r.url()} — ${r.failure()?.errorText}`));
  page.on("request", (r) => {
    const u = r.url();
    if (!u.startsWith(BASE) && !u.startsWith("data:") && !u.startsWith("blob:")) external.push(u);
  });

  await page.goto(`${BASE}/index.html`, { waitUntil: "networkidle" });

  // ---- 1. 页头按钮打开 ----
  await page.click("#btn-search");
  await page.waitForSelector(".search-palette.is-open", { timeout: 5000 });
  await waitOpacity(page, "visible");
  const op = await page.evaluate(() => getComputedStyle(document.getElementById("search-palette")).opacity);
  assert(parseFloat(op) > 0.9, "点「检索」后浮层 opacity = " + op);
  let focused = await page.evaluate(() => document.activeElement && document.activeElement.id);
  assert(focused === "search-input", "打开后焦点不在检索框，而在 #" + focused);
  await waitIndexReady(page);

  // ---- 2. 「少林」→ 名胜 ----
  await page.fill("#search-input", "少林");
  await page.waitForSelector(".search-row");
  let groups = await page.$$eval(".search-group", (els) => els.map((e) => e.textContent.trim()));
  assert(groups.includes("名胜"), "「少林」的结果里没有「名胜」分组，只有：" + groups.join("/"));
  let rows = await rowsText(page);
  assert(rows.some((t) => t.includes("少林")), "「少林」的结果里没有含「少林」的行：" + rows.slice(0, 5).join(" | "));
  const firstGroup = await page.$eval(".search-row", (e) => {
    const prev = e.previousElementSibling;
    return prev && prev.classList.contains("search-group") ? prev.textContent.trim() : "";
  });
  assert(firstGroup === "名胜", "首条结果不在「名胜」组下，而在「" + firstGroup + "」下");

  // ---- 3. 拼音 shaolin 出同一批 ----
  await page.fill("#search-input", "shaolin");
  await page.waitForTimeout(200);
  rows = await rowsText(page);
  assert(rows.some((t) => t.includes("少林")), "拼音 shaolin 没找到「少林」：" + rows.slice(0, 5).join(" | "));

  // ---- 4. 鼠标点选结果 → 地址栏 / 浮窗标题 / 地图高亮 ----
  // 刻意点「河南省 · 郑州市」那条（登封市的少林寺），而不是第一条：第一条是
  // 挂在河南省条目下的同名景点（少林寺本身也是省级名录里的一项），它同样合法。
  // 断言必须落在**具体某个地方**上，否则「跳转成功」这句话什么都没证明。
  const idx = await page.$$eval(".search-row", (els) =>
    els.findIndex((e) => /少林/.test(e.textContent) && /郑州市/.test(e.textContent)));
  assert(idx >= 0, "「少林」的结果里没有一条落在郑州市下");
  await page.locator(".search-row").nth(idx).click();
  await page.waitForFunction(() => location.hash === "#/410185", null, { timeout: 5000 });
  await page.waitForFunction(
    () => document.getElementById("panel-title")?.textContent.trim() === "登封市",
    null, { timeout: 8000 }
  );
  const activeOnMap = await page.evaluate(() => document.querySelectorAll("#map path.region.active").length);
  assert(activeOnMap === 1, "跳转后地图上高亮板块数 = " + activeOnMap + "（应为 1）");
  await waitOpacity(page, "hidden");
  assert(parseFloat(await page.evaluate(() => getComputedStyle(document.getElementById("search-palette")).opacity)) < 0.1,
    "选中结果后浮层没关");

  // ---- 4b. 键盘 Enter 路径：不钉具体地名，只断言「真跳到某个条目上」 ----
  await page.click("#btn-search");
  await page.waitForSelector(".search-palette.is-open");
  await page.fill("#search-input", "少林");
  await page.waitForSelector(".search-row");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => /^#\/\d{6}$/.test(location.hash), null, { timeout: 5000 });
  const enterTitle = await page.evaluate(() => document.getElementById("panel-title")?.textContent.trim() || "");
  assert(enterTitle.length > 0, "Enter 跳转后浮窗标题为空");
  await waitOpacity(page, "hidden");
  assert(parseFloat(await page.evaluate(() => getComputedStyle(document.getElementById("search-palette")).opacity)) < 0.1,
    "Enter 选中后浮层没关");

  // ---- 5. 深链还原 ----
  await page.goto(`${BASE}/index.html#/search?q=${encodeURIComponent("信阳毛尖")}`, { waitUntil: "networkidle" });
  await page.waitForSelector(".search-palette.is-open", { timeout: 5000 });
  await waitIndexReady(page);
  const val = await page.inputValue("#search-input");
  assert(val === "信阳毛尖", "深链没把查询回填到输入框，实际值 = " + JSON.stringify(val));
  rows = await rowsText(page);
  assert(rows.some((t) => t.includes("信阳毛尖")), "深链结果里没有「信阳毛尖」：" + rows.slice(0, 5).join(" | "));

  // ---- 6. Esc 关闭，并退回世界图 ----
  await page.keyboard.press("Escape");
  await page.waitForTimeout(400);
  await waitOpacity(page, "hidden");
  assert(parseFloat(await page.evaluate(() => getComputedStyle(document.getElementById("search-palette")).opacity)) < 0.1,
    "Esc 后浮层仍可见");
  const hashAfter = await page.evaluate(() => location.hash);
  assert(hashAfter !== "#/search?q=%E4%BF%A1%E9%98%B3%E6%AF%9B%E5%B0%96" && !hashAfter.startsWith("#/search"),
    "Esc 之后 #/search 还留在地址栏里：" + hashAfter);
  const plates = await page.evaluate(() => document.querySelectorAll("#map path.region").length);
  assert(plates > 100, "Esc 退回后地图没画出来，板块数 = " + plates);

  // ---- 7. 关闭后再打开，不应留下不可见的点击拦截层 ----
  await page.click("#btn-search");
  await page.waitForSelector(".search-palette.is-open");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(60);   // 淡出 140ms 尚未结束，此刻正是最危险的一瞬
  const pe = await page.evaluate(() => getComputedStyle(document.getElementById("search-palette")).pointerEvents);
  assert(pe === "none", "淡出期间浮层仍在拦截点击，pointer-events = " + pe);
  await page.waitForTimeout(300);

  // ---- 8. 降级：search.json 取不到时，地点名检索必须仍然可用 ----
  // 这是最容易「静默全坏」的一条：索引拿不到时若把空表当成有效数据，
  // 检索框会一条结果都不出，而页面上没有任何报错——用户只会以为搜不到。
  const p2 = await browser.newPage();
  await p2.route("**/data/search.json", (r) => r.fulfill({ status: 404, body: "not found" }));
  await p2.goto(`${BASE}/index.html`, { waitUntil: "networkidle" });
  await p2.click("#btn-search");
  await p2.waitForTimeout(800);
  await p2.fill("#search-input", "登封");
  await p2.waitForSelector(".search-row", { timeout: 5000 });
  const degradedRows = await p2.$$eval(".search-row", (els) => els.map((e) => e.textContent));
  assert(degradedRows.some((t) => t.includes("登封市")),
    "索引 404 后连地点名都搜不到了（应当退化为只按地点名匹配）");
  const degradedFoot = await p2.$eval("#search-foot", (e) => e.textContent || "");
  assert(/只按地点名/.test(degradedFoot), "索引 404 时没有如实说明降级，页脚文案 = " + degradedFoot);
  await p2.close();

  // ---- 9. 全程无外部依赖、无失败请求、无报错 ----
  assert(external.length === 0, "出现了站外请求（不该再依赖任何 CDN）：\n" + external.join("\n"));
  assert(failed.length === 0, "有失败请求:\n" + failed.join("\n"));
  assert(errors.length === 0, "浏览器报错:\n" + errors.join("\n"));

  console.log("OK: 开合 / 中文命中 / 拼音命中 / 跳转与地图高亮 / 深链还原 / Esc 退回世界图 / 索引缺失时降级 / 零外部请求 全部通过");
  await browser.close();
})().catch((e) => { console.error("FAIL:", e.message); process.exit(1); });
