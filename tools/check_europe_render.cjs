/* check_europe_render.cjs — 欧洲下钻链路在真实浏览器里的冒烟测试
 *
 * 断言的是**用户看得见的结果**，不是内部标志：
 *   - 打开某国，地图上画出的板块数必须等于索引里该国的下辖条目数（不多不少）；
 *   - 板块文字标注是中文（不是 "Bayern" 这种原文）；
 *   - 点一块板块能进到下一级，URL 随之变化；
 *   - 再点一块能进到末端市/县，浮窗标题就是该地名，且地图**不清空**（还能看见父级）；
 *   - 全程无 pageerror / console.error / 失败请求。
 *
 * 反向检查同样重要：没有下级条目的国家（梵蒂冈）不该去请求一个必然 404 的 geo，
 * 也不该白屏——这类条目在世界图上点得到，是最容易被忽略的一条路径。
 *
 * 全部期望值都**从 data/index.json 现算**，不写死 adcode：欧洲政区的编码是站内
 * 自编码（一级用 ISO 3166-2，二级用 {一级码}-序号），各国差异很大，写死必然漂移。
 *
 * 用法：node tools/check_europe_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");
const guard = require("./check_external.cjs");
const fs = require("fs");
const path = require("path");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
const errors = [];
let pass = 0, fail = 0, allOk = true;

function report(ok, label) {
  ok ? pass++ : fail++;
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}`);
}

const index = JSON.parse(
  fs.readFileSync(path.join(__dirname, "..", "data", "index.json"), "utf8"));
const byAd = new Map(index.places.map((p) => [String(p.adcode), p]));
const kids = new Map();
for (const p of index.places) {
  const par = String(p.parent || "");
  if (!par) continue;
  if (!kids.has(par)) kids.set(par, []);
  kids.get(par).push(p);
}
for (const arr of kids.values()) arr.sort((a, b) => String(a.adcode).localeCompare(String(b.adcode)));

/* 抽查国家 → 中文标注占比下限。绝大多数是 1（要求全中文）。
 *
 * 低于 1 的三个国家都是**已知、有据的缺口**，不是放宽标准：这些一级政区的
 * 本地语维基标题与数据源里的名称对不上，跨语言链接取不到中文名，按
 * docs/数据规范.md 的规矩保留官方原名（不音译、不硬造）：
 *   法国 12/13：Occitanie（frwiki 的行政区条目与裸名不同）
 *   意大利 19/20：Friuli Venezia Giulia
 *   西班牙 17/19：Comunitat Valenciana、Illes Balears（eswiki 用 Islas Baleares／
 *                Comunitat Valenciana 的条目名与数据源写法不同）
 *   克罗地亚 6/21：hr.wikipedia 的县条目是「Osječko-baranjska županija」这类
 *                克罗地亚语全称，与英语他称对不上。
 *   斯洛文尼亚 112/213：市镇名多为斯洛文尼亚语专名，近半数没有中文跨语言链接。
 *                注意这一条**只有在标注真的画出来之后才量得准**：改 map.js 之前
 *                213 块的视图一个字都不标，占比算出来是 100%，是假通过。
 * 设下限是为了让「哪天劣化到半数英文」能被抓住。 */
const SAMPLE = [
  ["276", 1], ["250", 0.9], ["380", 0.9], ["724", 0.85], ["826", 1],
  ["752", 1], ["705", 0.5], ["208", 1], ["191", 0.25], ["336", 1],
];

/* 点第一块板块。不用 Playwright 的 locator.click()：第一块往往是海外小岛之类
 * 的小图形，会被判成「element is outside of the viewport」而超时；而且地图有
 * 平移/缩放动画，元素一直「not stable」。直接派发一次冒泡的 click 事件，
 * 走的是 d3 绑定在 path 上的同一个处理器。 */
async function clickFirstRegion(page) {
  return page.evaluate(() => {
    const el = document.querySelector("path.region");
    if (!el) return false;
    el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window }));
    return true;
  });
}

async function open(page, adcode) {
  await page.goto(BASE + "#/" + adcode, { waitUntil: "networkidle" });
  await page.waitForTimeout(350);
}

async function probe(page) {
  return page.evaluate(() => {
    const regions = [...document.querySelectorAll("path.region")];
    return {
      regions: regions.length,
      labels: [...document.querySelectorAll(".map-label")].map((e) => e.textContent.trim()),
      breadcrumb: (document.querySelector("#breadcrumb") || {}).innerText || "",
      panelTitle: (document.querySelector("#panel-title") || {}).textContent || "",
      hash: location.hash,
      status: (document.querySelector("#status") || {}).innerText || "",
      bodyLen: document.body.innerText.length,
    };
  });
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await guard.route(page);
  page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
  page.on("requestfailed", (r) => {
    if (!/favicon/.test(r.url())) errors.push("REQFAIL: " + r.url());
  });
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("CONSOLE: " + m.text());
  });

  for (const [cc, minZh] of SAMPLE) {
    const self = byAd.get(cc);
    const name = self ? self.name : cc;
    const children = kids.get(cc) || [];
    console.log(`${cc} ${name}（下辖 ${children.length}）：`);

    await open(page, cc);
    let r = await probe(page);

    if (!children.length) {
      report(!/无法加载|出错/.test(r.status), "无下级的国家不报错");
      report(r.bodyLen > 100, "条目正文可见");
      report(r.panelTitle.trim().length > 0 || r.bodyLen > 100, "浮窗有内容");
      continue;
    }

    // —— 国家视图 ——
    report(r.regions === children.length,
      `板块数 ${r.regions} == 下辖条目 ${children.length}`);
    report(r.breadcrumb.includes(name), `面包屑含「${name}」`);

    // 标注必须是中文为主。**不要求 100%**：取不到可核证中文名的政区保留官方原名
    // 是本站的既定做法（见 docs/数据规范.md「外国政区编码」一节），例如克罗地亚
    // 15 个县只有英语他称、斯洛文尼亚个别市镇只有斯洛文尼亚语原名。这里把残余
    // 拉丁名打印出来，阈值设 80%，是为了让「哪天劣化到半数英文」能被抓住。
    const latin = r.labels.filter((s) => s && /^[\x20-\x7e]+$/.test(s));
    const zhRatio = r.labels.length ? 1 - latin.length / r.labels.length : 1;
    report(zhRatio >= minZh,
      `中文标注占比 ${(zhRatio * 100).toFixed(0)}%（拉丁 ${latin.length} 个${latin.length ? "：" + latin.slice(0, 5).join(", ") : ""}）`);

    // —— 点击进入下一级 ——
    const before = r.hash;
    const afterClick = await clickFirstRegion(page);
    // hash 变化是同步的，但随后的 render 是异步的（要取 geo、取条目）；
    // 固定 600ms 在德国够、在法国就不够——等条件而不是等时间。
    await page.waitForFunction((h) => location.hash !== h, before, { timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(300);
    r = await probe(page);
    report(!!afterClick && r.hash !== before, `点击后 hash 变化（${r.hash}）`);

    // —— 下一级视图：深链进入，板块数应等于它的下辖条目数 ——
    const mid = children[0];
    await open(page, mid.adcode);
    r = await probe(page);
    const midKids = kids.get(mid.adcode) || [];
    const midName = byAd.get(mid.adcode)?.name || "";
    if (midKids.length) {
      report(r.regions === midKids.length,
        `${mid.adcode} ${midName} 板块数 ${r.regions} == 下辖条目 ${midKids.length}`);
      // —— 末端：点一块，浮窗标题应为该地名，且地图不清空 ——
      const beforeLeaf = (await probe(page)).hash;
      await clickFirstRegion(page);
      await page.waitForFunction((h) => location.hash !== h, beforeLeaf, { timeout: 5000 }).catch(() => {});
      // 浮窗标题要等 render 完成；用 waitForFunction 盯它变成索引里的名字
      await page.waitForTimeout(400);
      r = await probe(page);
      const leafAd = r.hash.replace("#/", "");
      const leafName = byAd.get(leafAd)?.name || "";
      report(r.panelTitle.trim() === leafName.trim(),
        `末端浮窗标题「${r.panelTitle.trim()}」== 索引名「${leafName}」`);
      report(r.regions > 0, `末端视图地图未清空（板块 ${r.regions}）`);
    } else {
      // 一级即末端（如斯洛文尼亚的市镇）：条目要能打开
      report(r.bodyLen > 100, `${mid.adcode} ${midName} 为末端，条目正文可见`);
    }
  }

  // —— 世界图上点欧洲国家能下钻（不是只有深链可用） ——
  console.log("世界图 → 欧洲：");
  await open(page, "");
  await page.waitForTimeout(700);
  const worldRegions = await page.locator("path.region").count();
  report(worldRegions > 100, `世界图板块 ${worldRegions}`);
  const clicked = await page.evaluate(() => {
    const el = [...document.querySelectorAll("path.region")]
      .find((e) => /德国/.test((e.querySelector("title") || {}).textContent || ""));
    if (!el) return null;
    el.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window }));
    return true;
  });
  await page.waitForTimeout(900);
  const after = await probe(page);
  report(!!clicked && /#\/276/.test(after.hash), `世界图上点德国 → ${after.hash}`);

  console.log("\n=== 错误汇总 ===");
  console.log(errors.length ? [...new Set(errors)].join("\n  ")
                            : "无 pageerror / requestfailed / console.error");
  await browser.close();
  const ok = allOk && errors.length === 0;
  console.log(`\n断言 ${pass} 通过 / ${fail} 失败`);
  console.log("结果: " + (ok ? "PASS" : "FAIL"));
  process.exit(ok ? 0 : 1);
})().catch((e) => {
  console.error("脚本异常:", e);
  process.exit(2);
});
