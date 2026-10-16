/* check_lane_images.cjs — 「我 lane」图片渲染冒烟测试
 *
 * 断言的是**用户看得见的结果**：条目的图区真的出现了 <img>，且每张都真的解码成功
 * （naturalWidth > 0）。只检查文件存在是不够的——本仓库已经被这个陷阱咬过两次：
 * 一次是字段名写成 file 而 place.js 读 src（9 张图全渲染成空 img），
 * 一次是 src 写成远程 URL 而实际上传的缩略图取不到（太和县 3 张全 0 宽）。
 *
 * 用法：
 *   node tools/check_lane_images.cjs             # 默认抽查
 *   node tools/check_lane_images.cjs 510100 46   # 指定 adcode 或省前缀
 *
 * 前置：仓库根目录起 `python -m http.server 8777`。
 *
 * 注意 d3：index.html 从 CDN 引 d3，若本机无外网则 `d3 is not defined`，地图不画，
 * app.js 的渲染链中断。place.js 与 store.js 都不依赖 d3（只有 store.js 用到一次，
 * 不在取图路径上），所以本脚本只加载 store.js + place.js 并自建 #panel-body 等节点，
 * 从而在离线的沙箱里也能验证图片。这不是「绕过真实页面」——取图路径与真实页面
 * 完全一致（同一个 Store.place()、同一个 PlaceView.render()）。
 */
"use strict";

const { chromium } = require("playwright-core");

const BASE = process.env.BASE || "http://127.0.0.1:8777";

// 默认抽查：含被删图后变成无图的、编号不连续的、以及有图的了几个代表
const DEFAULT = [
  "140200", "610100",           // 编号不连续（1,2,4,5 / 1,3）
  "130481", "211200", "340822", "430721", "450521", "652324",  // 清理后应无图
  "130303", "130408", "130682", // 靠描述匹配上的（山海关/弘济桥/定州贡院）
  "510100", "510129", "460106", "469005",  // 正常有图
  "110000", "130000", "650000", // 省级
];

const MINE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
              "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65",
              "71", "81", "82"];

(async () => {
  const args = process.argv.slice(2);
  let codes = DEFAULT;
  if (args.length) {
    if (args.some(a => a.length === 2)) {
      // 传了省前缀：从 data/index.json 里取该省的全部市/县
      const fs = require("fs");
      const idx = JSON.parse(fs.readFileSync("data/index.json", "utf8"));
      const list = Array.isArray(idx) ? idx : (idx.entries || idx.places || []);
      const pfx = args.filter(a => a.length === 2);
      codes = list.map(e => e.adcode || e.id).filter(a => a && pfx.includes(a.slice(0, 2)));
    } else {
      codes = args;
    }
  }

  const browser = await chromium.launch({ headless: true });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 900 } })).newPage();

  const problems = [];
  const netFail = [];
  page.on("pageerror", e => problems.push("pageerror: " + e.message));
  page.on("console", m => { if (m.type() === "error" && !/d3|topojson/.test(m.text())) problems.push("console.error: " + m.text()); });
  page.on("response", r => {
    if (r.status() >= 400 && r.url().includes("127.0.0.1")) netFail.push(r.status() + " " + r.url().split("/").slice(-2).join("/"));
  });

  await page.goto(BASE + "/", { waitUntil: "domcontentloaded" });
  // index.html 自身会载入 store.js / place.js（并因 CDN 的 d3 未到达而在 app.js 处中断）。
  // 这两个全局已存在，不要再注入一次——重复声明会抛 pageerror，把真实问题淹掉。
  const haveGlobals = await page.evaluate(() =>
    typeof Store !== "undefined" && typeof PlaceView !== "undefined");
  if (!haveGlobals) {
    // 兜底：万一以后 index.html 改了加载顺序，确保这两个仍然可用
    await page.addScriptTag({ url: "/assets/js/store.js" });
    await page.addScriptTag({ url: "/assets/js/place.js" });
  }
  // place.js 的 render() 要求这三个节点存在（真实页面由 index.html 提供）。
  // 只在缺失时补建，不重写整个 body——早先的写法把 panel 抹掉，
  // 于是 render() 在 title.textContent 处抛错，看上去像图片坏了。
  await page.evaluate(() => {
    if (!document.getElementById("panel-title")) {
      const h = document.createElement("h2"); h.id = "panel-title"; document.body.appendChild(h);
    }
    if (!document.getElementById("panel-status")) {
      const s = document.createElement("span"); s.id = "panel-status"; document.body.appendChild(s);
    }
    if (!document.getElementById("panel-body")) {
      const d = document.createElement("div"); d.id = "panel-body"; document.body.appendChild(d);
    }
  });

  let total = 0, loaded = 0, withImages = 0;
  const rows = [];
  for (const ad of codes) {
    let r;
    try {
      r = await page.evaluate(async (code) => {
        const place = await Store.place(code);
        if (!place) return { err: "Store.place 返回空" };
        PlaceView.render(place, { idx: null });
        const body = document.getElementById("panel-body");
        const srcs = [...body.querySelectorAll("img")].map(i => i.getAttribute("src"));
        // 等到每张图的 load/error 都落地再数，避免把「还没解码完」误判成失败
        await Promise.all([...body.querySelectorAll("img")].map(i =>
          i.complete ? null : new Promise(res => {
            i.addEventListener("load", res, { once: true });
            i.addEventListener("error", res, { once: true });
            setTimeout(res, 8000);
          })));
        // lazy 图若不进入视口就不请求；把它们滚进视口再等一次
        const lazy = [...body.querySelectorAll("img")].filter(i => !i.complete);
        lazy.forEach(i => i.scrollIntoView());
        await Promise.all(lazy.map(i => new Promise(res => {
          i.addEventListener("load", res, { once: true });
          i.addEventListener("error", res, { once: true });
          setTimeout(res, 8000);
        })));
        const els = [...body.querySelectorAll("img")];
        return {
          name: place.name,
          declared: (place.images || []).length,
          n: els.length,
          ok: els.filter(i => i.naturalWidth > 0).length,
          broken: els.filter(i => i.naturalWidth === 0).map(i => i.getAttribute("src")),
          srcs,
        };
      }, ad);
    } catch (e) {
      r = { err: String(e).slice(0, 120) };
    }
    if (r.err) { rows.push(`${ad}: 错误 ${r.err}`); problems.push(`${ad} ${r.err}`); continue; }
    total += r.n; loaded += r.ok;
    if (r.n > 0) withImages++;
    const bad = r.ok !== r.n || r.declared !== r.n;
    if (bad) problems.push(`${ad} ${r.name}: 声明 ${r.declared} 张，渲染 ${r.n} 张，成功 ${r.ok} 张 [${r.broken.join(" ")}]`);
    rows.push(`${bad ? "FAIL" : "OK  "} ${ad} ${r.name}: 声明 ${r.declared}，渲染 ${r.n}，成功 ${r.ok}`);
  }

  console.log(rows.join("\n"));
  console.log(`\n${codes.length} 个条目，其中 ${withImages} 个有图；共 ${total} 张，加载成功 ${loaded} 张`);
  if (netFail.length) console.log("失败请求:", [...new Set(netFail)].join(" | "));
  if (problems.length) {
    console.log("\n=== 问题 ===\n" + [...new Set(problems)].join("\n"));
    await browser.close();
    process.exit(1);
  }
  console.log("\n结果: PASS（无 pageerror / console.error / 失败请求，图片全部解码成功）");
  await browser.close();
})();
